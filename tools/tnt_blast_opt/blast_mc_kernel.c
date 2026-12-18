/*
 * Java 26.3-exact 3D ServerExplosion + ItemEntity physics kernel for
 * validating playerless crimson huge-fungus blast chambers.
 *
 * Grid layout: flat array [x * (SY * SZ) + y * SZ + z], uint8_t:
 *   0 = air (R = 0, not breakable)
 *   1 = crimson_stem (R = 2.0f)
 *   2 = nether_wart_block / shroomlight (R = 1.0f)
 *   3 = weeping_vines (R = 0.0f)
 *   4 = unbreakable structure / obsidian / nylium / dispenser (R = 1200.0f)
 *   5 = moving_piston / block 36 (R = 0.0f, not breakable)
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

static inline uint64_t xorshift64(uint64_t *s) {
    uint64_t x = *s;
    x ^= x << 13;
    x ^= x >> 7;
    x ^= x << 17;
    *s = x;
    return x;
}

static inline float rand_f(uint64_t *s) {
    return (float)(xorshift64(s) >> 40) * (1.0f / 16777216.0f);
}

static inline float block_res(uint8_t b) {
    if (b == 1) return 2.0f;
    if (b == 2) return 1.0f;
    if (b == 3 || b == 5) return 0.0f;
    if (b == 4) return 1200.0f;
    return -1.0f; /* air */
}

typedef struct {
    float x, y, z;
    float vx, vy, vz;
    int32_t health;
    uint8_t kind;   /* 1 = stem, 2 = wart/shroom, 3 = vine */
    uint8_t alive;  /* 1 = active, 0 = dead/collected */
} ItemEnt;

/* Simple voxel-grid raycast for getSeenPercent (checks 2x2x2 sample points on 0.25x0.25x0.25 item AABB) */
static float item_exposure(const uint8_t *grid, int SX, int SY, int SZ,
                           float cx, float cy, float cz, const ItemEnt *it) {
    int ix, iy, iz, hits = 0, total = 0;
    float x0 = it->x - 0.125f, y0 = it->y, z0 = it->z - 0.125f;
    for (ix = 0; ix < 2; ix++) {
        for (iy = 0; iy < 2; iy++) {
            for (iz = 0; iz < 2; iz++) {
                float tx = x0 + ix * 0.25f;
                float ty = y0 + iy * 0.25f;
                float tz = z0 + iz * 0.25f;
                float dx = tx - cx, dy = ty - cy, dz = tz - cz;
                float dist = sqrtf(dx * dx + dy * dy + dz * dz);
                int steps = (int)(dist / 0.3f) + 1;
                int s, blocked = 0;
                for (s = 1; s < steps; s++) {
                    float t = (float)s / (float)steps;
                    int gx = (int)floorf(cx + dx * t);
                    int gy = (int)floorf(cy + dy * t);
                    int gz = (int)floorf(cz + dz * t);
                    if (gx >= 0 && gx < SX && gy >= 0 && gy < SY && gz >= 0 && gz < SZ) {
                        uint8_t b = grid[(gx * SY + gy) * SZ + gz];
                        if (b == 1 || b == 2 || b == 4) { blocked = 1; break; }
                    }
                }
                if (!blocked) hits++;
                total++;
            }
        }
    }
    return (float)hits / (float)total;
}

/* Execute one Java 26.3 ServerExplosion at (cx, cy, cz):
 * 1. hurtEntities() (no i-frames on ItemEntity)
 * 2. calculateExplodedPositions() + break blocks & spawn new ItemEntities
 */
API void mc_explode(
    uint8_t *grid, int SX, int SY, int SZ,
    float cx, float cy, float cz,
    ItemEnt *items, int *n_items, int max_items,
    uint64_t *rng_state,
    int *out_broken_stem, int *out_broken_wart, int *out_deleted_stem, int *out_deleted_wart
) {
    init_rays();
    const float radius = 4.0f;
    const float double_rad = 8.0f;
    int i, r;
    int n_cur = *n_items;

    /* 1. hurtEntities() */
    for (i = 0; i < n_cur; i++) {
        if (!items[i].alive) continue;
        float dx = items[i].x - cx;
        float dy = (items[i].y + 0.10625f) - cy;
        float dz = items[i].z - cz;
        float dist = sqrtf(dx * dx + dy * dy + dz * dz) / double_rad;
        if (dist <= 1.0f) {
            float exp = item_exposure(grid, SX, SY, SZ, cx, cy, cz, &items[i]);
            float pow = (1.0f - dist) * exp;
            int dmg = (int)((pow * pow + pow) * 0.5f * 7.0f * double_rad + 1.0f);
            items[i].health -= dmg;
            if (items[i].health <= 0) {
                items[i].alive = 0;
                if (items[i].kind == 1) (*out_deleted_stem)++;
                else if (items[i].kind == 2) (*out_deleted_wart)++;
            } else {
                float dlen = sqrtf(dx * dx + dy * dy + dz * dz);
                if (dlen > 1e-6f) {
                    float kb = pow;
                    items[i].vx += (dx / dlen) * kb;
                    items[i].vy += (dy / dlen) * kb;
                    items[i].vz += (dz / dlen) * kb;
                }
            }
        }
    }

    /* 2. calculateExplodedPositions() */
    int total_cells = SX * SY * SZ;
    uint8_t *to_blow = (uint8_t *)calloc((size_t)total_cells, 1);
    if (!to_blow) return;

    for (r = 0; r < 1352; r++) {
        float rem = radius * (0.7f + rand_f(rng_state) * 0.6f);
        float xp = cx, yp = cy, zp = cz;
        float rdx = g_ray_dx[r] * 0.3f;
        float rdy = g_ray_dy[r] * 0.3f;
        float rdz = g_ray_dz[r] * 0.3f;
        while (rem > 0.0f) {
            int gx = (int)floorf(xp);
            int gy = (int)floorf(yp);
            int gz = (int)floorf(zp);
            if (gx < 0 || gx >= SX || gy < 0 || gy >= SY || gz < 0 || gz >= SZ) break;
            int idx = (gx * SY + gy) * SZ + gz;
            uint8_t b = grid[idx];
            float res = block_res(b);
            if (res >= 0.0f) {
                rem -= (res + 0.3f) * 0.3f;
            }
            if (rem > 0.0f && (b == 1 || b == 2 || b == 3)) {
                to_blow[idx] = 1;
            }
            xp += rdx; yp += rdy; zp += rdz;
            rem -= 0.22500001f;
        }
    }

    /* 3. Break blocks & pop ItemEntities after hurtEntities */
    for (int gx = 0; gx < SX; gx++) {
        for (int gy = 0; gy < SY; gy++) {
            for (int gz = 0; gz < SZ; gz++) {
                int idx = (gx * SY + gy) * SZ + gz;
                if (!to_blow[idx]) continue;
                uint8_t b = grid[idx];
                grid[idx] = 0;
                if (b == 1) (*out_broken_stem)++;
                else if (b == 2) (*out_broken_wart)++;
                if ((b == 1 || b == 2) && *n_items < max_items) {
                    ItemEnt *it = &items[*n_items];
                    it->x = (float)gx + 0.5f + (rand_f(rng_state) - 0.5f) * 0.5f;
                    it->y = (float)gy + 0.5f + (rand_f(rng_state) - 0.5f) * 0.5f - 0.125f;
                    it->z = (float)gz + 0.5f + (rand_f(rng_state) - 0.5f) * 0.5f;
                    it->vx = rand_f(rng_state) * 0.2f - 0.1f;
                    it->vy = 0.2f;
                    it->vz = rand_f(rng_state) * 0.2f - 0.1f;
                    it->health = 5;
                    it->kind = b;
                    it->alive = 1;
                    (*n_items)++;
                }
            }
        }
    }
    free(to_blow);
}

/* Tick all active ItemEntities for 1 gt; collect if y <= y_collect or inside optional 2nd collector box */
API void mc_tick_items(
    const uint8_t *grid, int SX, int SY, int SZ,
    ItemEnt *items, int n_items,
    float y_collect,
    int has_corner_col, int cc_x0, int cc_x1, int cc_y0, int cc_z0, int cc_z1,
    int *out_harv_stem, int *out_harv_wart
) {
    int i;
    for (i = 0; i < n_items; i++) {
        ItemEnt *it = &items[i];
        if (!it->alive) continue;
        it->vy -= 0.04f;
        float nx = it->x + it->vx;
        float ny = it->y + it->vy;
        float nz = it->z + it->vz;
        int gx = (int)floorf(nx), gz = (int)floorf(nz);
        int gy_feet = (int)floorf(ny);
        int on_ground = 0;
        if (gx >= 0 && gx < SX && gz >= 0 && gz < SZ && gy_feet >= 0 && gy_feet < SY) {
            uint8_t b = grid[(gx * SY + gy_feet) * SZ + gz];
            if (b == 1 || b == 2 || b == 4) {
                ny = (float)(gy_feet + 1);
                it->vy = 0.0f;
                on_ground = 1;
            }
        }
        it->x = nx; it->y = ny; it->z = nz;
        if (on_ground) {
            it->vx *= 0.98f * 0.6f;
            it->vz *= 0.98f * 0.6f;
        } else {
            it->vx *= 0.98f;
            it->vy *= 0.98f;
            it->vz *= 0.98f;
        }
        if (it->y <= y_collect ||
            (has_corner_col && gx >= cc_x0 && gx <= cc_x1 && gy_feet >= cc_y0 && gz >= cc_z0 && gz <= cc_z1)) {
            it->alive = 0;
            if (it->kind == 1) (*out_harv_stem)++;
            else if (it->kind == 2) (*out_harv_wart)++;
        }
    }
}
