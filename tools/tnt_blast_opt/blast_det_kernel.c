/*
 * Fast deterministic 3D ServerExplosion + steady-state voxel density + item-survival kernel
 * for Simulated Annealing co-optimization of (core layout + TNT schedule).
 */
#include <math.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>

#ifdef _WIN32
#define API __declspec(dllexport)
#else
#define API __attribute__((visibility("default")))
#endif

static float g_ray_dx[1352];
static float g_ray_dy[1352];
static float g_ray_dz[1352];
static int g_rays_init = 0;

static void init_rays(void) {
    int xx, yy, zz, idx = 0;
    if (g_rays_init) return;
    for (xx = 0; xx < 16; xx++) {
        for (yy = 0; yy < 16; yy++) {
            for (zz = 0; zz < 16; zz++) {
                if (xx == 0 || xx == 15 || yy == 0 || yy == 15 || zz == 0 || zz == 15) {
                    float xd = (float)xx / 15.0f * 2.0f - 1.0f;
                    float yd = (float)yy / 15.0f * 2.0f - 1.0f;
                    float zd = (float)zz / 15.0f * 2.0f - 1.0f;
                    float len = sqrtf(xd * xd + yd * yd + zd * zd);
                    g_ray_dx[idx] = xd / len;
                    g_ray_dy[idx] = yd / len;
                    g_ray_dz[idx] = zd / len;
                    idx++;
                }
            }
        }
    }
    g_rays_init = 1;
}

/* Compute deterministic break probability p_break[idx] for one TNT blast at (cx, cy, cz)
 * given current voxel densities q_stem[idx], q_wart[idx], and static solid[idx]. */
API void det_blast_probs(
    const float *q_stem, const float *q_wart, const uint8_t *solid,
    int SX, int SY, int SZ,
    float cx, float cy, float cz,
    float *out_p_miss
) {
    init_rays();
    int total = SX * SY * SZ;
    int i, r;
    for (i = 0; i < total; i++) out_p_miss[i] = 1.0f;

    for (r = 0; r < 1352; r++) {
        float xp = cx, yp = cy, zp = cz;
        float rdx = g_ray_dx[r] * 0.3f;
        float rdy = g_ray_dy[r] * 0.3f;
        float rdz = g_ray_dz[r] * 0.3f;
        float mu = 0.0f;
        int prev_idx = -1;
        for (int step = 0; step < 18; step++) {
            int gx = (int)floorf(xp);
            int gy = (int)floorf(yp);
            int gz = (int)floorf(zp);
            if (gx < 0 || gx >= SX || gy < 0 || gy >= SY || gz < 0 || gz >= SZ) break;
            int idx = (gx * SY + gy) * SZ + gz;
            if (solid[idx]) break;
            float qs = q_stem[idx], qw = q_wart[idx];
            /* Step attenuation: 0.315 air + 0.60*qw + 0.90*qs */
            mu += 0.09f + 0.6f * qw + 0.3f * (qs * 2.0f);
            if (mu >= 5.2f) break;
            if (idx != prev_idx) {
                /* P0 ~ Uniform(2.8, 5.2) => P(P0 > mu) = clip((5.2 - mu) / 2.4, 0, 1) */
                float p_hit = (5.2f - mu) * (1.0f / 2.4f);
                if (p_hit > 1.0f) p_hit = 1.0f;
                if (p_hit > 0.0f) {
                    out_p_miss[idx] *= (1.0f - p_hit);
                }
                prev_idx = idx;
            }
            xp += rdx; yp += rdy; zp += rdz;
            mu += 0.22500001f;
            if (mu >= 5.2f) break;
        }
    }
}

/* Deterministic steady-state simulation over n_ticks (e.g. lcm/superperiod of TNT & round_ticks):
 * - Spawns dq_stem, dq_wart once per round (at t % round_ticks == spawn_tick)
 * - Runs det_blast_probs at each scheduled TNT detonation
 * - Computes harvested stems & warts with deterministic item-survival factor
 */
API void det_eval_schedule(
    const float *dq_stem, const float *dq_wart, const uint8_t *solid,
    int SX, int SY, int SZ,
    int round_ticks, int spawn_tick, int n_sim_ticks,
    const float *tnt_x, const float *tnt_y, const float *tnt_z,
    const int *tnt_period, const int *tnt_phase, int n_tnt,
    int ox0, int L, int oz0, int W, int oy_roof,
    float *out_harv_stem_per_tick, float *out_harv_wart_per_tick
) {
    int total = SX * SY * SZ;
    float *qs = (float *)calloc((size_t)total, sizeof(float));
    float *qw = (float *)calloc((size_t)total, sizeof(float));
    float *p_miss = (float *)malloc((size_t)total * sizeof(float));
    if (!qs || !qw || !p_miss) {
        free(qs); free(qw); free(p_miss);
        return;
    }

    double sum_hs = 0.0, sum_hw = 0.0;
    int warmup = n_sim_ticks / 3;
    int t, d, i;

    for (t = 0; t < n_sim_ticks; t++) {
        if (t % round_ticks == spawn_tick) {
            for (i = 0; i < total; i++) {
                if (solid[i]) continue;
                /* Independent union with remaining un-cleared blocks */
                qs[i] = qs[i] + dq_stem[i] * (1.0f - qs[i] - qw[i] > 0.0f ? (1.0f - qs[i] - qw[i]) : 0.0f);
                if (qs[i] > 1.0f) qs[i] = 1.0f;
                float free_sp = 1.0f - qs[i] - qw[i];
                if (free_sp > 0.0f) qw[i] += dq_wart[i] * free_sp;
                if (qs[i] + qw[i] > 1.0f) qw[i] = 1.0f - qs[i];
            }
        }
        for (d = 0; d < n_tnt; d++) {
            if ((t - tnt_phase[d]) % tnt_period[d] == 0) {
                det_blast_probs(qs, qw, solid, SX, SY, SZ, tnt_x[d], tnt_y[d], tnt_z[d], p_miss);
                float bx = tnt_x[d], by = tnt_y[d], bz = tnt_z[d];
                for (int gx = 0; gx < SX; gx++) {
                    for (int gy = 0; gy < SY; gy++) {
                        for (int gz = 0; gz < SZ; gz++) {
                            int idx = (gx * SY + gy) * SZ + gz;
                            float pb = 1.0f - p_miss[idx];
                            if (pb <= 1e-6f) continue;
                            float bs = qs[idx] * pb;
                            float bw = qw[idx] * pb;
                            qs[idx] -= bs;
                            qw[idx] -= bw;
                            if (t >= warmup && (bs > 0.0f || bw > 0.0f)) {
                                /* Item survival proxy: check remaining density below (gx, gy, gz)
                                 * and distance to blast (higher density below = slower fall = more blasts endured) */
                                float col_occ = 0.0f;
                                int y_stop = (gx >= ox0 && gx < ox0 + L && gz >= oz0 && gz < oz0 + W) ? oy_roof + 1 : 2;
                                for (int yy = gy - 1; yy >= y_stop; yy--) {
                                    int cidx = (gx * SY + yy) * SZ + gz;
                                    col_occ += qs[cidx] + qw[cidx];
                                }
                                /* Fall time ~ sqrt(2*h/0.04) + 14*col_occ; blasts endured ~ fall_time / period */
                                float h = (float)(gy - y_stop);
                                if (h < 1.0f) h = 1.0f;
                                float fall_gt = sqrtf(2.0f * h / 0.04f) + 14.0f * col_occ;
                                /* Expected damage per blast while falling past (bx, by, bz) */
                                float dx_b = (float)gx + 0.5f - bx;
                                float dz_b = (float)gz + 0.5f - bz;
                                float y_mid = 0.5f * ((float)gy + (float)y_stop);
                                float dy_b = y_mid - by;
                                float d_mid = sqrtf(dx_b * dx_b + dy_b * dy_b + dz_b * dz_b);
                                float pow_mid = (d_mid < 8.0f) ? (1.0f - d_mid / 8.0f) * 0.65f : 0.0f;
                                float dmg_per_hit = (d_mid < 8.0f) ? ((pow_mid * pow_mid + pow_mid) * 0.5f * 7.0f * 8.0f + 1.0f) : 0.0f;
                                float hits = fall_gt / (float)tnt_period[d];
                                float total_dmg = hits * dmg_per_hit;
                                /* Smooth 5-HP item survival */
                                float surv = expf(-powf(total_dmg * 0.21f, 2.4f));
                                sum_hs += (double)bs * (double)surv;
                                sum_hw += (double)bw * (double)surv;
                            }
                        }
                    }
                }
            }
        }
    }

    double active_ticks = (double)(n_sim_ticks - warmup);
    *out_harv_stem_per_tick = (float)(sum_hs / active_ticks);
    *out_harv_wart_per_tick = (float)(sum_hw / active_ticks);

    free(qs); free(qw); free(p_miss);
}
