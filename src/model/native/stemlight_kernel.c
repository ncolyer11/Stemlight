/*
 * Stemlight native kernel: the per-order Light / Pairs + Kirkwood foliage evaluation with the y+1 options
 * (wart occlusion, root popping), finite post-round growth, cleared dispensers and blocked blocks.
 *
 * It is an optional speed-up: src/model/native/__init__.py loads it with ctypes and every caller falls back to
 * the NumPy code (which is the reference) when it is missing. The arithmetic follows
 * src/model/batch_orders_y1.py operation by operation (no fused multiply-add, no fast-math), for ONE firing order
 * of ONE layout, so results agree with the NumPy code to rounding error (~1e-15 relative).
 *
 * Plain C99, no dependencies besides libc (+ pthreads on Linux, Win32 threads on Windows). No global mutable
 * state: every call works on memory it owns, so several threads may call in at once.
 */
#include <math.h>
#include <stdlib.h>
#include <string.h>

#ifdef _WIN32
#include <windows.h>
#define SL_EXPORT __declspec(dllexport)
#else
#include <pthread.h>
#define SL_EXPORT __attribute__((visibility("default")))
#endif

#define SL_ABI 8
#define SL_MAX_M 255
#define SL_MAX_N 4096
#define SL_MAX_THREADS 64

typedef struct {
    int n, length, width, kirkwood;
    const double *s_cell;         /* n*n   s_d(x) */
    const double *m9_self;        /* n*n   Kirkwood only */
    const double *m9_pair;        /* n*n   Kirkwood only */
    const double *alpha;          /* n*n*n Kirkwood only, [td][te][x] */
    const double *cleared_growth; /* n */
    double one_m_sdiag;
    const int *win_off, *win_idx; /* CSR: the blocks with s_d(x) != 0 */
    const int *nb_off, *nb_z, *nb_ring; /* CSR: for each block, the blocks whose fungi's hats reach it (offset order) */
} sl_plat;

typedef struct {
    int cycles, wart, pop, has_chances;
    const double *chances;        /* per cycle, when has_chances */
    double crms, roots_chance, growth, p_low, p_ring2, p_ring2_air;
} sl_opts;

typedef struct {
    double *q, *q0, *qs, *roots, *waiting, *grown, *sg, *sigma, *pop, *chance, *oldown, *clrmask, *p, *a, *buf;
    double *u, *both; /* Kirkwood with cleared dispensers: u[d*n+x] block x empty and d not jammed, both[d*m+e] neither jammed */
    int *cell;
    unsigned char *clr;
    int n, m;
    void *mem;
} sl_ws;

static int ws_alloc(sl_ws *W, int n, int m) {
    size_t nd = (size_t)n * 13 + (size_t)m * (size_t)n * 2 + (size_t)m * (size_t)m + (size_t)m + (size_t)n;
    size_t bytes = nd * sizeof(double) + (size_t)m * sizeof(int) + (size_t)m;
    char *mem = (char *)calloc(1, bytes + 16);
    double *d;
    if (!mem) return -3;
    W->mem = mem;
    d = (double *)mem;
    W->q = d; d += n;
    W->q0 = d; d += n;
    W->qs = d; d += n;
    W->roots = d; d += n;
    W->waiting = d; d += n;
    W->grown = d; d += n;
    W->sg = d; d += n;
    W->sigma = d; d += n;
    W->pop = d; d += n;
    W->chance = d; d += n;
    W->oldown = d; d += n;
    W->clrmask = d; d += n;
    W->buf = d; d += n;
    W->a = d; d += m;
    W->p = d; d += (size_t)m * (size_t)n;
    W->u = d; d += (size_t)m * (size_t)n;
    W->both = d; d += (size_t)m * (size_t)m;
    W->cell = (int *)d;
    W->clr = (unsigned char *)(W->cell + m);
    W->n = n;
    W->m = m;
    return 0;
}

static void ws_free(sl_ws *W) { free(W->mem); W->mem = NULL; }

typedef double sl_v2 __attribute__((vector_size(16), aligned(8), may_alias));
typedef long long sl_m2 __attribute__((vector_size(16)));
/* lane-wise a > b ? a : b and a < b ? a : b, like the scalar fmax2/fmin2 (the second operand wins on ties and NaN) */
static inline sl_v2 vsel(sl_m2 m, sl_v2 a, sl_v2 b) { return (sl_v2)(((sl_m2)a & m) | ((sl_m2)b & ~m)); }
#if defined(__SSE2__) && !defined(SL_NO_SSE2)
#include <emmintrin.h>
static inline sl_v2 vmax(sl_v2 a, sl_v2 b) { return (sl_v2)_mm_max_pd((__m128d)a, (__m128d)b); } /* a > b ? a : b */
static inline sl_v2 vmin(sl_v2 a, sl_v2 b) { return (sl_v2)_mm_min_pd((__m128d)a, (__m128d)b); } /* a < b ? a : b */
#else
static inline sl_v2 vmax(sl_v2 a, sl_v2 b) { return vsel(a > b, a, b); }
static inline sl_v2 vmin(sl_v2 a, sl_v2 b) { return vsel(a < b, a, b); }
#endif
static double fmax2(double a, double b) { return a > b ? a : b; }
static double fmin2(double a, double b) { return a < b ? a : b; }

/* the chance block x is emptied by the fungi that grew: sigma (no wart block lands) and pop (hat pops roots) */
static void hats(const sl_plat *P, const sl_opts *O, const double *grown, double *sigma, double *pop) {
    int y, k, n = P->n;
    double p1 = O->p_low, p2 = O->wart ? O->p_ring2_air : O->p_low;
    for (y = 0; y < n; y++) {
        double miss = 1.0, sg = 1.0;
        for (k = P->nb_off[y]; k < P->nb_off[y + 1]; k++) {
            double g = grown[P->nb_z[k]];
            int ring = P->nb_ring[k];
            if (O->pop) miss *= (ring == 1) ? (1.0 - g * p1) : (1.0 - g * p2);
            if (O->wart && ring == 2) sg *= (1.0 - g * O->p_ring2);
        }
        sigma[y] = sg;
        pop[y] = 1.0 - miss;
    }
}

/* one firing of the dispenser at firing position h (its block td) */
static void fire(const sl_plat *P, sl_ws *W, int h, int last, double *bm) {
    int n = P->n, m = W->m, td = W->cell[h], i, e, x;
    double qtd = W->q[td];
    const double *s = P->s_cell + (size_t)td * n;
    *bm += qtd;
    if (!P->kirkwood) { /* [P1 Eq. 2] Q'(x) = Q(x)(1 - s_d(x) Q(t_d)); Q'(t_d) = (1 - s_0) Q(t_d) */
        for (i = P->win_off[td]; i < P->win_off[td + 1]; i++) {
            x = P->win_idx[i];
            W->q[x] = W->q[x] * (1.0 - s[x] * qtd);
        }
        W->q[td] = qtd * P->one_m_sdiag;
        return;
    }
    {
        double *q = W->q, *q0 = W->q0, *own = W->p + (size_t)h * n, *old = W->oldown;
        int count = last ? (m - h - 1) : (m - 1);
        double t;
        memcpy(q0, q, (size_t)n * sizeof(double));
        memcpy(old, own, (size_t)n * sizeof(double));
        for (i = P->win_off[td]; i < P->win_off[td + 1]; i++) { /* [P1 Eq. 8] Q' = Q - s_d P_d */
            x = P->win_idx[i];
            q[x] = q0[x] - s[x] * old[x];
        }
        if (!count && last) return;
        if (!last) { /* [P1 Eq. 9] P_d'(x) = m_d({x, t_d}) P_d(x), P_d'(t_d) = Q'(t_d) */
            const double *m9 = P->m9_self + (size_t)td * n;
            for (x = 0; x < n; x++) own[x] = m9[x] * old[x];
            own[td] = q[td];
        }
        t = 0.0;
        for (e = last ? h + 1 : 0; e < m; e++) {
            double *pe, qed, qte, q1te;
            const double *al;
            int te;
            if (e == h) continue;
            te = W->cell[e];
            pe = W->p + (size_t)e * n;
            qed = pe[td];
            qte = q0[te];
            q1te = q[te];
            t = qte * qtd;
            al = P->alpha + ((size_t)td * n + te) * n;
            x = 0;
            { /* two blocks at a time (same operations in the same order as the scalar tail; alpha = 0 gives pe - 0 * kap = pe) */
                sl_v2 vqed = {qed, qed}, vqte = {qte, qte}, vqtd = {qtd, qtd}, vt = {t, t}, vz = {0.0, 0.0}, veps = {1e-15, 1e-15};
                for (; x + 1 < n; x += 2) {
                    sl_v2 qxe, qxd, qx, a, denom, raw, low, hi, kap;
                    if (al[x] == 0.0 && al[x + 1] == 0.0) continue; /* both alpha = 0: nothing changes */
                    qxe = *(const sl_v2 *)(pe + x);
                    qxd = *(const sl_v2 *)(old + x);
                    qx = *(const sl_v2 *)(q0 + x);
                    a = *(const sl_v2 *)(al + x);
                    denom = qx * vt;
                    raw = vsel(denom > veps, (qxe * qxd * vqed) / denom, vz);
                    low = vmax(vz, vmax(qxe + qxd - qx, vmax(qxe + vqed - vqte, qxd + vqed - vqtd)));
                    hi = vmin(qxe, vmin(qxd, vqed));
                    kap = vmin(vmax(raw, low), hi);
                    *(sl_v2 *)(pe + x) = qxe - a * kap;
                }
            }
            for (; x < n; x++) {
                double qxe, qxd, qx, denom, raw, low, hi, kap;
                if (al[x] == 0.0) continue; /* alpha = 0 exactly: P_e'(x) = P_e(x) */
                qxe = pe[x];
                qxd = old[x];
                qx = q0[x];
                denom = qx * t;
                raw = denom > 1e-15 ? (qxe * qxd * qed) / denom : 0.0;
                low = fmax2(0.0, fmax2(qxe + qxd - qx, fmax2(qxe + qed - qte, qxd + qed - qtd)));
                hi = fmin2(qxe, fmin2(qxd, qed));
                kap = fmin2(fmax2(raw, low), hi);
                pe[x] = qxe - al[x] * kap;
            }
            pe[td] = P->m9_pair[(size_t)td * n + te] * qed; /* [P1 Eq. 10] */
            pe[te] = q1te;
        }
    }
}

/* the jam rows of the cleared dispensers after the firing at position h (batch_orders.Unjammed.fire); q0 and oldown
 * still hold the values before it */
static void fire_jams(const sl_plat *P, sl_ws *W, int h) {
    int n = P->n, m = W->m, td = W->cell[h], i, d, x;
    const double *s = P->s_cell + (size_t)td * n, *q0 = W->q0, *old = W->oldown;
    double qtd = q0[td];
    for (d = 0; d < m; d++) {
        double *u = W->u + (size_t)d * n, a = W->a[d], qed = u[td];
        if (!W->clr[d]) continue;
        for (i = P->win_off[td]; i < P->win_off[td + 1]; i++) {
            double ux, qxd, qx, denom, raw, low, hi;
            x = P->win_idx[i];
            ux = u[x]; qxd = old[x]; qx = q0[x];
            if (d == h) { u[x] = ux - s[x] * qxd; continue; } /* exact: it only fires when it isn't jammed */
            denom = qx * (a * qtd);
            raw = denom > 1e-15 ? (ux * qxd * qed) / denom : 0.0;
            low = fmax2(0.0, fmax2(ux + qxd - qx, fmax2(ux + qed - a, qxd + qed - qtd)));
            hi = fmin2(ux, fmin2(qxd, qed));
            u[x] = ux - s[x] * fmin2(fmax2(raw, low), hi);
        }
        if (d != h) u[td] = qed * (1.0 - s[td]);
        u[W->cell[d]] = W->q[W->cell[d]]; /* an empty block's dispenser isn't jammed */
    }
}

/* start the jam rows (first = 1), then keep them within what's possible and no higher than if jams and empty blocks
 * were independent (batch_orders.Unjammed.limit) */
static void limit_jams(const sl_plat *P, sl_ws *W, int first) {
    int n = P->n, m = W->m, d, e, x;
    const double *q = W->q;
    for (d = 0; d < m; d++) {
        double *u = W->u + (size_t)d * n, *both = W->both + (size_t)d * m, a = W->a[d];
        const double *p = W->p + (size_t)d * n;
        if (!W->clr[d]) continue;
        if (first) {
            memcpy(u, q, (size_t)n * sizeof(double));
            for (e = 0; e < m; e++) both[e] = 1.0;
        }
        for (x = 0; x < n; x++)
            u[x] = fmin2(fmax2(u[x], fmax2(p[x], q[x] + a - 1.0)), fmax2(p[x], a * q[x]));
        for (e = 0; e < m; e++) {
            double pr = p[W->cell[e]];
            both[e] = fmin2(fmax2(both[e], fmax2(pr, a + W->a[e] - 1.0)), fmax2(pr, a * W->a[e]));
        }
    }
}

/* [P1 sec. 10.3] clear the dispenser at firing position d after a cycle (batch_orders.clear_pairs) */
static void clear_slot(const sl_plat *P, sl_ws *W, int d, int hats_on) {
    int n = P->n, m = W->m, td = W->cell[d], x, e;
    double lam = P->cleared_growth[td], a_k = W->a[d], qtd = W->q[td];
    double occupied = fmax2(0.0, a_k - qtd);
    double new_a = qtd + (1.0 - lam) * occupied;
    if (P->kirkwood) {
        double *own = W->p + (size_t)d * n, *u = W->u + (size_t)d * n;
        for (x = 0; x < n; x++) own[x] = own[x] + (1.0 - lam) * (u[x] - own[x]);
        own[td] = new_a;
        for (e = 0; e < m; e++) {
            double *ue = W->u + (size_t)e * n;
            if (e == d) continue;
            W->p[(size_t)e * n + td] = own[W->cell[e]];
            if (!W->clr[e]) continue;
            ue[td] = ue[td] + (1.0 - lam) * (W->both[(size_t)d * m + e] - ue[td]);
            W->both[(size_t)d * m + e] = ue[td];
            W->both[(size_t)e * m + d] = ue[td];
        }
        memcpy(u, own, (size_t)n * sizeof(double));
    }
    W->q[td] = new_a;
    W->a[d] = new_a;
    if (hats_on) W->sg[td] += lam * occupied;
}

/* the fungi grown during the harvest, between two cycles (batch_orders_y1._between_cycles) */
static void between(const sl_plat *P, const sl_opts *O, sl_ws *W, int clearing_any, int state_on) {
    int n = P->n, m = W->m, x, k;
    double *q = W->q, *grown = W->buf;
    for (x = 0; x < n; x++) {
        grown[x] = O->growth * W->waiting[x];
        W->waiting[x] = W->waiting[x] - grown[x];
    }
    if (state_on)
        for (x = 0; x < n; x++) { grown[x] = grown[x] + W->sg[x]; W->sg[x] = 0.0; }
    if (clearing_any)
        for (x = 0; x < n; x++) W->roots[x] = W->roots[x] * (1.0 - W->clrmask[x]);
    hats(P, O, grown, W->sigma, W->pop);
    if (O->pop) {
        double *chance = W->chance;
        for (x = 0; x < n; x++) {
            double occupied = fmax2(1.0 - q[x], 1e-300);
            double c = W->pop[x] * W->roots[x] / occupied;
            chance[x] = fmin2(fmax2(c, 0.0), 1.0);
            W->roots[x] = W->roots[x] * (1.0 - W->pop[x]);
        }
        if (P->kirkwood)
            for (k = 0; k < m; k++) {
                double *pe = W->p + (size_t)k * n, ct = chance[W->cell[k]], qt = q[W->cell[k]];
                for (x = 0; x < n; x++) {
                    double cx = chance[x];
                    pe[x] = cx * ct + cx * (1.0 - ct) * qt + (1.0 - cx) * ct * q[x] + (1.0 - cx) * (1.0 - ct) * pe[x];
                }
            }
        for (x = 0; x < n; x++) q[x] = chance[x] + (1.0 - chance[x]) * q[x];
        if (P->kirkwood && state_on)
            for (k = 0; k < m; k++) if (W->clr[k]) {
                double *u = W->u + (size_t)k * n;
                for (x = 0; x < n; x++) u[x] = chance[x] * W->a[k] + (1.0 - chance[x]) * u[x];
            }
    }
    if (O->wart) {
        for (x = 0; x < n; x++) q[x] = q[x] * W->sigma[x];
        for (k = 0; k < m; k++) {
            double st = W->sigma[W->cell[k]];
            if (P->kirkwood) {
                double *pe = W->p + (size_t)k * n;
                for (x = 0; x < n; x++) { pe[x] = pe[x] * W->sigma[x]; pe[x] = pe[x] * st; }
            }
            if (state_on) W->a[k] = W->a[k] * st;
            if (P->kirkwood && state_on && W->clr[k]) {
                double *u = W->u + (size_t)k * n, *both = W->both + (size_t)k * m;
                for (x = 0; x < n; x++) u[x] = u[x] * (W->sigma[x] * st);
                for (x = 0; x < m; x++) both[x] = both[x] * (st * W->sigma[W->cell[x]]);
            }
        }
    }
    if (P->kirkwood)
        for (k = 0; k < m; k++) {
            W->p[(size_t)k * n + W->cell[k]] = q[W->cell[k]];
            if (state_on && W->clr[k]) W->u[(size_t)k * n + W->cell[k]] = q[W->cell[k]];
        }
}

/* Upper bound on the fungi of the order once the last cycle is done, from the exact state when that cycle starts
 * (batch_orders_y1._last_cycle_bound): the foliage the cycle puts on block x is at most
 * G(x) = min(Q(x), sum_d s_d(x) P_d(x)) with every term taken at the start of the cycle (Light: Q(x) Q(t_d); the
 * target takes s_0 Q(t_d)), worth `weight` fungi per unit (the cycle's chance, lambda on a cleared block). */
static double last_cycle_bound(const sl_plat *P, sl_ws *W, double fungi_so_far, double chance) {
    int n = P->n, m = W->m, h, i, x;
    double *g = W->buf, total = fungi_so_far;
    for (x = 0; x < n; x++) g[x] = 0.0;
    if (!P->kirkwood) {
        double s_diag = 1.0 - P->one_m_sdiag;
        for (h = 0; h < m; h++) {
            int td = W->cell[h];
            double qtd = W->q[td];
            const double *s = P->s_cell + (size_t)td * n;
            for (i = P->win_off[td]; i < P->win_off[td + 1]; i++) {
                x = P->win_idx[i];
                if (x != td) g[x] += s[x] * qtd;
            }
        }
        for (x = 0; x < n; x++) g[x] *= W->q[x];
        for (h = 0; h < m; h++) { int td = W->cell[h]; g[td] += s_diag * W->q[td]; }
    } else {
        for (h = 0; h < m; h++) {
            int td = W->cell[h];
            const double *s = P->s_cell + (size_t)td * n, *own = W->p + (size_t)h * n;
            for (i = P->win_off[td]; i < P->win_off[td + 1]; i++) { x = P->win_idx[i]; g[x] += s[x] * own[x]; }
        }
    }
    for (x = 0; x < n; x++) {
        double w = W->clrmask[x] != 0.0 ? P->cleared_growth[x] : chance;
        total += w * fmin2(W->q[x], g[x]);
    }
    return total;
}

/* One firing order of one layout. cell[h] / clr[h]: the block and cleared flag of the dispenser firing h-th.
 * res = {fungi, raw bone meal, compost}; grid (n doubles or NULL) = fungi expected on each block.
 * beat: a score the order must still be able to reach. When the last cycle is about to start and the bound above
 * (less a 1e-9 absolute + 1e-12 relative slack, as the NumPy path) is under it, the cycle is skipped: res = {-inf, 0, 0}
 * and 1 is returned. beat = -inf (or NaN) never prunes, nor does a Light order (see the call). */
static int eval_one(const sl_plat *P, const sl_opts *O, sl_ws *W, double *res, double *grid, double beat) {
    int n = P->n, m = W->m, cycles = O->cycles, c, h, x, d;
    int clearing_any = 0, hats_on, track, state_on = 0;
    double bm = 0.0, fungi = 0.0, total = 0.0;
    for (d = 0; d < m; d++) if (W->clr[d]) clearing_any = 1;
    hats_on = (O->wart || O->pop) && cycles >= 2;
    track = hats_on || O->has_chances || clearing_any;
    for (x = 0; x < n; x++) {
        W->q[x] = 1.0; W->qs[x] = 1.0; W->roots[x] = 0.0; W->waiting[x] = 0.0; W->sg[x] = 0.0; W->clrmask[x] = 0.0;
        if (grid) grid[x] = 0.0;
    }
    if (P->kirkwood) for (x = 0; x < m * n; x++) W->p[x] = 1.0;
    for (d = 0; d < m; d++) { W->a[d] = 1.0; if (W->clr[d]) W->clrmask[W->cell[d]] = 1.0; }
    for (c = 0; c < cycles; c++) {
        int last = (c == cycles - 1);
        if (last && c > 0 && P->kirkwood && beat > -HUGE_VAL) { /* Light: the bound costs as much as the cycle it would skip (measured 5-10% slower) */
            double chance = O->has_chances ? O->chances[c] : O->crms, so_far = fungi;
            if (!track) { so_far = 0.0; for (x = 0; x < n; x++) so_far += 1.0 - W->q[x]; so_far *= O->crms; }
            if (last_cycle_bound(P, W, so_far, chance) < (isinf(beat) ? beat : beat - 1e-9 - 1e-12 * fabs(beat))) {
                res[0] = -HUGE_VAL; res[1] = 0.0; res[2] = 0.0;
                return 1;
            }
        }
        for (h = 0; h < m; h++) {
            fire(P, W, h, last, &bm);
            if (P->kirkwood && clearing_any && c > 0 && !last) fire_jams(P, W, h);
        }
        if (!track) continue;
        {
            double chance = O->has_chances ? O->chances[c] : O->crms, total_c = 0.0, on_sum = 0.0, on_lam = 0.0, fungi_c;
            double *put = W->buf;
            for (x = 0; x < n; x++) { put[x] = W->qs[x] - W->q[x]; total_c += put[x]; }
            if (clearing_any) {
                for (d = 0; d < m; d++) if (W->clr[d]) {
                    double on = put[W->cell[d]];
                    on_sum += on;
                    on_lam += on * P->cleared_growth[W->cell[d]];
                }
                fungi_c = chance * (total_c - on_sum) + on_lam;
            } else fungi_c = chance * total_c;
            if (grid) {
                for (x = 0; x < n; x++) grid[x] += (W->clrmask[x] != 0.0 ? P->cleared_growth[x] : chance) * put[x];
            }
            fungi += fungi_c;
            total += total_c;
            if (c < cycles - 1) {
                if (hats_on) {
                    for (x = 0; x < n; x++) {
                        W->roots[x] += O->roots_chance * put[x];
                        W->waiting[x] += O->crms * put[x] * (1.0 - W->clrmask[x]);
                    }
                }
                if (clearing_any) {
                    state_on = hats_on;
                    if (P->kirkwood) limit_jams(P, W, c == 0);
                    for (d = 0; d < m; d++) if (W->clr[d]) clear_slot(P, W, d, hats_on);
                }
                if (hats_on) between(P, O, W, clearing_any, state_on);
            }
        }
        memcpy(W->qs, W->q, (size_t)n * sizeof(double));
    }
    if (!track) {
        for (x = 0; x < n; x++) total += 1.0 - W->q[x];
        fungi = total * O->crms;
        if (grid) for (x = 0; x < n; x++) grid[x] = (1.0 - W->q[x]) * O->crms;
    }
    res[0] = fungi;
    res[1] = bm;
    res[2] = total - fungi;
    return 0;
}

static int check(const sl_plat *P, const sl_opts *O, int m) {
    if (!P || !O) return -1;
    if (P->n < 1 || P->n > SL_MAX_N || m < 1 || m > SL_MAX_M || O->cycles < 1 || O->cycles > 1000000) return -1;
    if (P->kirkwood && (!P->alpha || !P->m9_self || !P->m9_pair)) return -1;
    if (!P->s_cell || !P->cleared_growth || !P->win_off || !P->win_idx || !P->nb_off) return -1;
    if (O->has_chances && !O->chances) return -1;
    return 0;
}

SL_EXPORT int sl_abi(void) { return SL_ABI; }

/* one order: cells[m] (blocks in firing order), clr[m]; res[3]; grid[n] or NULL */
SL_EXPORT int sl_eval_order(const sl_plat *P, const sl_opts *O, int m, const int *cells, const unsigned char *clr,
                            double *res, double *grid) {
    sl_ws W;
    int i, rc = check(P, O, m);
    if (rc) return rc;
    for (i = 0; i < m; i++) if (cells[i] < 0 || cells[i] >= P->n) return -2;
    if ((rc = ws_alloc(&W, P->n, m))) return rc;
    memcpy(W.cell, cells, (size_t)m * sizeof(int));
    memcpy(W.clr, clr, (size_t)m);
    rc = eval_one(P, O, &W, res, grid, -HUGE_VAL);
    ws_free(&W);
    return rc;
}

typedef struct {
    const sl_plat *P; const sl_opts *O;
    int m, nsets, nord, nthreads, tid, err;
    const int *cells, *orders;
    const unsigned char *clr;
    double *of, *ob, *oc;
    double beat;
} sl_job;

static void run_job(sl_job *J) {
    sl_ws W;
    long task, tasks = (long)J->nsets * J->nord;
    int h;
    if (ws_alloc(&W, J->P->n, J->m)) { J->err = -3; return; }
    for (task = J->tid; task < tasks; task += J->nthreads) {
        long s = task / J->nord, o = task % J->nord;
        double res[3];
        for (h = 0; h < J->m; h++) {
            int pos = J->orders[o * J->m + h];
            W.cell[h] = J->cells[s * J->m + pos];
            W.clr[h] = J->clr[s * J->m + pos];
        }
        eval_one(J->P, J->O, &W, res, NULL, J->beat);
        J->of[task] = res[0]; J->ob[task] = res[1]; J->oc[task] = res[2];
    }
    ws_free(&W);
}

#ifdef _WIN32
static DWORD WINAPI thread_main(LPVOID arg) { run_job((sl_job *)arg); return 0; }
#else
static void *thread_main(void *arg) { run_job((sl_job *)arg); return NULL; }
#endif

/* every order in `orders` (nord x m, positions into a set's m cells) of nsets sets (cells nsets x m, clr nsets x m);
 * outputs are nsets x nord. */
SL_EXPORT int sl_score_sets(const sl_plat *P, const sl_opts *O, int m, int nsets, int nord, const int *cells,
                            const unsigned char *clr, const int *orders, double *of, double *ob, double *oc,
                            int nthreads, double beat) {
    int i, t, rc = check(P, O, m);
    long k;
    sl_job jobs[SL_MAX_THREADS];
    int started[SL_MAX_THREADS];
#ifdef _WIN32
    HANDLE th[SL_MAX_THREADS];
#else
    pthread_t th[SL_MAX_THREADS];
#endif
    if (rc) return rc;
    if (nsets < 0 || nord < 0) return -1;
    if (nsets == 0 || nord == 0) return 0;
    for (k = 0; k < (long)nsets * m; k++) if (cells[k] < 0 || cells[k] >= P->n) return -2;
    for (k = 0; k < (long)nord * m; k++) if (orders[k] < 0 || orders[k] >= m) return -2;
    if (nthreads < 1) nthreads = 1;
    if (nthreads > SL_MAX_THREADS) nthreads = SL_MAX_THREADS;
    if ((long)nthreads > (long)nsets * nord) nthreads = (int)((long)nsets * nord);
    for (t = 0; t < nthreads; t++) {
        jobs[t].P = P; jobs[t].O = O; jobs[t].m = m; jobs[t].nsets = nsets; jobs[t].nord = nord;
        jobs[t].nthreads = nthreads; jobs[t].tid = t; jobs[t].err = 0; jobs[t].cells = cells;
        jobs[t].orders = orders; jobs[t].clr = clr; jobs[t].beat = beat; jobs[t].of = of; jobs[t].ob = ob; jobs[t].oc = oc;
        started[t] = 0;
    }
    for (t = 1; t < nthreads; t++) {
#ifdef _WIN32
        th[t] = CreateThread(NULL, 0, thread_main, &jobs[t], 0, NULL);
        started[t] = th[t] != NULL;
#else
        started[t] = pthread_create(&th[t], NULL, thread_main, &jobs[t]) == 0;
#endif
        if (!started[t]) run_job(&jobs[t]); /* could not start a thread: do its share here */
    }
    run_job(&jobs[0]);
    for (t = 1; t < nthreads; t++) {
        if (!started[t]) continue;
#ifdef _WIN32
        WaitForSingleObject(th[t], INFINITE);
        CloseHandle(th[t]);
#else
        pthread_join(th[t], NULL);
#endif
    }
    for (i = 0; i < nthreads; i++) if (jobs[i].err) return jobs[i].err;
    return 0;
}

/* ---- Light set bound -------------------------------------------------------------------------------------------------
 * A sound upper bound on the best score (over every firing order) of one UNCLEARED Light set with the y+1 options: the
 * root 1-box bound of the Python engines, tightened by
 *   - the per-block subset DP of a cycle (mask-aware lower and upper bounds of Q_end / Q_start from the 2^|S(x)| orders of
 *     the (up to 6) dispensers that hit a block, S_6(x) the 6 with the largest s_d(x), the rest folded in one-box fashion),
 *   - the conservation identity of an uncleared block, G_{<=c} = (1 - Q_end) + P_pop,<c - W_wall,<c, which bounds the
 *     fungi waiting to grow (W_c^mid, both sides) and so lower bounds the hats' chance alpha^L and the walls (sigma^U),
 *   - the lifted lower bound of Q after popped roots (Q_pop^L) and the walls built (W_wall^L),
 *   - Abel summation of the cycles' foliage (sum_c gamma_c G_c = gamma_{K-1} G_{<=K-1} + sum (gamma_c - gamma_{c+1}) G_{<=c}).
 * Same arithmetic as the Python prototype checked against every order of thousands of sets (see tests). */
#define SL_LB_FLAG_Y1 1   /* the y+1 tracking is on (else only the static Light bound, with the DP) */
#define SL_LB_FLAG_DP_LATER 2 /* the subset DP in every cycle, not just the first */
/* test-only switches that make the bound UNSOUND on purpose, so the tests can check the dominance oracle catches it */
#define SL_LB_MUT_WMID 4  /* W_c^{mid,U} halved */
#define SL_LB_MUT_QMIN 8  /* q_min,e^L(A) taken as the whole start lower bound (ignores the dispensers fired before e) */
#define SL_LB_MUT_GL 16   /* g_c^L doubled */
#define SL_LB_MUT_KQL 32  /* Kirkwood: Q_end^L raised by 1e-6 on every block */

typedef struct {
    double *QsL, *QsU, *QeL, *QeU, *phiL, *phiU, *qmin, *wpreU, *wpreL, *RinU, *RinL, *PpopU, *PpopL, *WwU, *WwL,
        *GsumU, *GsumL, *GU, *GL, *gU, *gL, *aU, *aL, *sL, *sU, *rise, *QpopU, *QpopL, *RmidU, *RmidL, *tmp,
        *GLs, *GsumUs, *bqu, *bql, *st, *fac;
    int *T, *hit;
    unsigned char *in6;
    int n, m, K;
    void *mem;
} sl_lb_ws;

static int lb_alloc(sl_lb_ws *W, int n, int m, int K) {
    size_t nd = (size_t)n * 32 + (size_t)K * n * 2 + (size_t)m * 3 + (size_t)m * m * 2;
    size_t bytes = nd * sizeof(double) + (size_t)(m + m) * sizeof(int) + (size_t)m + 64;
    char *mem = (char *)calloc(1, bytes);
    double *d;
    if (!mem) return -3;
    W->mem = mem;
    d = (double *)mem;
#define LB_TAKE(f, cnt) do { W->f = d; d += (cnt); } while (0)
    LB_TAKE(QsL, n); LB_TAKE(QsU, n); LB_TAKE(QeL, n); LB_TAKE(QeU, n); LB_TAKE(phiL, n); LB_TAKE(phiU, n);
    LB_TAKE(wpreU, n); LB_TAKE(wpreL, n); LB_TAKE(RinU, n); LB_TAKE(RinL, n); LB_TAKE(PpopU, n); LB_TAKE(PpopL, n);
    LB_TAKE(WwU, n); LB_TAKE(WwL, n); LB_TAKE(GsumU, n); LB_TAKE(GsumL, n); LB_TAKE(GU, n); LB_TAKE(GL, n);
    LB_TAKE(gU, n); LB_TAKE(gL, n); LB_TAKE(aU, n); LB_TAKE(aL, n); LB_TAKE(sL, n); LB_TAKE(sU, n); LB_TAKE(rise, n);
    LB_TAKE(QpopU, n); LB_TAKE(QpopL, n); LB_TAKE(RmidU, n); LB_TAKE(RmidL, n); LB_TAKE(tmp, n);
    LB_TAKE(GLs, (size_t)K * n); LB_TAKE(GsumUs, (size_t)K * n);
    LB_TAKE(qmin, m); LB_TAKE(bqu, m); LB_TAKE(bql, m);
    LB_TAKE(st, (size_t)m * m); LB_TAKE(fac, (size_t)m * m);
#undef LB_TAKE
    W->T = (int *)d;
    W->hit = W->T + m;
    W->in6 = (unsigned char *)(W->hit + m);
    W->n = n; W->m = m; W->K = K;
    return 0;
}

/* the subset DP of one cycle: tightens phiL / phiU (the ratios Q_end / Q_start of every block). env (NULL for a whole set):
 * per block the product over the dispensers still to come (a prefix's unknown R) of the least they can take off a Q^L, which
 * goes into every lower bound of a dispenser's Q (qA, Lw) so the DP only claims what holds with them in the set. */
static void lb_dp(const sl_plat *P, sl_lb_ws *W, double omd, int flags, const double *env) {
    const int n = W->n, m = W->m;
    const int *T = W->T;
    int x;
    for (x = 0; x < n; x++) {
        int nh = 0, d, i, j, k, A, full;
        int s6[6];
        double prodO[6], fac6[6][6], st6[6][6], phL[64], phU[64], qA[6], l, u;
        for (d = 0; d < m; d++) if (P->s_cell[(size_t)T[d] * n + x] > 0.0) W->hit[nh++] = d;
        if (!nh) continue;
        /* the hitters by s_d(x), largest first (stable) */
        for (i = 1; i < nh; i++) {
            int v = W->hit[i];
            double sv = P->s_cell[(size_t)T[v] * n + x];
            j = i - 1;
            while (j >= 0 && P->s_cell[(size_t)T[W->hit[j]] * n + x] < sv) { W->hit[j + 1] = W->hit[j]; j--; }
            W->hit[j + 1] = v;
        }
        k = nh < 6 ? nh : 6;
        memset(W->in6, 0, (size_t)m);
        for (i = 0; i < k; i++) { s6[i] = W->hit[i]; W->in6[s6[i]] = 1; }
        for (i = 0; i < k; i++) {
            double pr = 1.0;
            for (d = 0; d < m; d++) if (!W->in6[d]) pr *= W->fac[(size_t)d * m + s6[i]];
            prodO[i] = pr;
            for (j = 0; j < k; j++) {
                fac6[j][i] = W->fac[(size_t)s6[j] * m + s6[i]];
                st6[j][i] = W->st[(size_t)s6[j] * m + s6[i]];
            }
        }
        full = 1 << k;
        phL[0] = phU[0] = 1.0;
        for (A = 1; A < full; A++) { phL[A] = HUGE_VAL; phU[A] = -HUGE_VAL; }
        for (A = 0; A < full; A++) {
            for (i = 0; i < k; i++) {
                if (!(A >> i & 1)) continue;
                {
                    double pr = prodO[i];
                    for (j = 0; j < k; j++) if ((A >> j & 1) && j != i) pr *= fac6[j][i];
                    qA[i] = fmax2(W->qmin[s6[i]], W->bql[s6[i]] * pr * (env ? env[T[s6[i]]] : 1.0));
                    if (flags & SL_LB_MUT_QMIN) qA[i] = W->bql[s6[i]];
                }
            }
            for (i = 0; i < k; i++) {
                double fl, fu;
                int B;
                if (A >> i & 1) continue;
                d = s6[i];
                if (T[d] == x) {
                    fl = fu = omd;
                } else {
                    double U = W->bqu[d], Lw = W->bql[d] * prodO[i] * (env ? env[T[d]] : 1.0), sdx = P->s_cell[(size_t)T[d] * n + x];
                    for (j = 0; j < k; j++) {
                        if (!(A >> j & 1)) continue;
                        U *= 1.0 - st6[j][i] * qA[j];
                        Lw *= fac6[j][i];
                    }
                    fl = 1.0 - sdx * U;
                    fu = 1.0 - sdx * Lw;
                }
                B = A | (1 << i);
                if (phL[A] * fl < phL[B]) phL[B] = phL[A] * fl;
                if (phU[A] * fu > phU[B]) phU[B] = phU[A] * fu;
            }
        }
        l = phL[full - 1];
        u = phU[full - 1];
        for (i = k; i < nh; i++) {
            d = W->hit[i];
            if (T[d] == x) { l *= omd; u *= omd; }
            else {
                double sdx = P->s_cell[(size_t)T[d] * n + x];
                l *= 1.0 - sdx * W->bqu[d];
                u *= 1.0 - sdx * W->qmin[d];
            }
        }
        W->phiL[x] = fmax2(W->phiL[x], l);
        W->phiU[x] = fmin2(W->phiU[x], u);
    }
}

/* ratio of the hats on every block: 1 - prod over the hats' sources (1 - g[z] p) */
static void lb_hats(const sl_plat *P, const sl_opts *O, const double *g, double *alpha, double *sigma) {
    const int n = P->n;
    int y, a;
    const double p2 = O->wart ? O->p_ring2_air : O->p_low;
    for (y = 0; y < n; y++) {
        double miss = 1.0, sg = 1.0;
        for (a = P->nb_off[y]; a < P->nb_off[y + 1]; a++) {
            const int z = P->nb_z[a];
            const int r2 = P->nb_ring[a] == 2;
            if (alpha) miss *= 1.0 - g[z] * (r2 ? p2 : O->p_low);
            if (sigma && r2) sg *= 1.0 - g[z] * O->p_ring2;
        }
        if (alpha) alpha[y] = 1.0 - miss;
        if (sigma) sigma[y] = sg;
    }
}

/* ---- Kirkwood pair box (the set bound of a Pairs + Kirkwood set, bnb._KirkwoodGridEngine.fast_1box_tail_tight) -------------
 * Per set: the interval box [P^L, P^U] of the pairs (one row per dispenser) next to Q's, and Stage 1 of the 1-box tail of
 * an unordered tail (the whole set, no prefix): Q'^L = max(q_mul, q_sub), Q'^U subtracts s_d P_end,d^L, and the pair rows
 * contract by their Kirkwood factors. The conservation / Abel part of the Light bound then runs on these Q^L, Q^U. */
typedef struct {
    double *pL, *pU, *npL, *npU, *pend, *m9t, *prodall, *bqL, *bqU, *qm, *qs, *qu, *pu, *cpop;
    void *mem;
} sl_kb_ws;

static int kb_alloc(sl_kb_ws *B, int n, int m) {
    size_t nd = (size_t)m * n * 6 + (size_t)n * 9;
    double *d = (double *)calloc(nd, sizeof(double));
    if (!d) return -3;
    B->mem = d;
    B->pL = d; d += (size_t)m * n; B->pU = d; d += (size_t)m * n; B->npL = d; d += (size_t)m * n;
    B->npU = d; d += (size_t)m * n; B->pend = d; d += (size_t)m * n; B->m9t = d; d += (size_t)m * n;
    B->prodall = d; d += n; B->bqL = d; d += n; B->bqU = d; d += n; B->qm = d; d += n; B->qs = d; d += n;
    B->qu = d; d += n; B->pu = d; d += n; B->cpop = d; d += n;
    return 0;
}

/* P = 1, and the products over the set that don't change from cycle to cycle */
static void kb_init(const sl_plat *P, const sl_lb_ws *W, sl_kb_ws *B) {
    const int n = W->n, m = W->m, *T = W->T;
    int d, e, x;
    for (x = 0; x < m * n; x++) B->pL[x] = B->pU[x] = 1.0;
    for (x = 0; x < n; x++) {
        double pr = 1.0;
        for (d = 0; d < m; d++) pr *= 1.0 - P->s_cell[(size_t)T[d] * n + x];
        B->prodall[x] = pr;
    }
    for (e = 0; e < m; e++)
        for (x = 0; x < n; x++) {
            double pr = 1.0;
            for (d = 0; d < m; d++) pr *= 1.0 - P->alpha[((size_t)T[d] * n + T[e]) * n + x];
            B->m9t[(size_t)e * n + x] = pr;
        }
}

/* Stage 1 of one cycle: QeL, QeU of every block from the box at the start of the cycle (QsL, QsU, pL, pU); the pair
 * rows at its end replace pL, pU (not on the last cycle, whose pairs nothing reads) */
static void kb_stage1(const sl_plat *P, sl_lb_ws *W, sl_kb_ws *B, int last, int flags) {
    const int n = W->n, m = W->m, *T = W->T;
    const double omd = P->one_m_sdiag;
    int d, e, i, x;
    memcpy(B->bqL, W->QsL, (size_t)n * sizeof(double));
    memcpy(B->bqU, W->QsU, (size_t)n * sizeof(double));
    memcpy(B->qm, W->QsL, (size_t)n * sizeof(double));
    memcpy(B->qs, W->QsL, (size_t)n * sizeof(double));
    memcpy(B->qu, W->QsU, (size_t)n * sizeof(double));
    if (!last) for (x = 0; x < m * n; x++) B->pend[x] = B->pL[x] * B->m9t[x];
    if (!last) for (d = 0; d < m; d++) B->qu[T[d]] *= omd;
    for (d = 0; d < m; d++) {
        const int sd = T[d];
        const double *s = P->s_cell + (size_t)sd * n;
        B->qm[sd] *= omd;
        for (i = P->win_off[sd]; i < P->win_off[sd + 1]; i++) {
            double sx, excl, qex, cub, pu;
            x = P->win_idx[i];
            if (x == sd) continue;
            sx = s[x];
            excl = B->prodall[x] / (1.0 - sx);
            qex = B->bqL[x] * excl;
            pu = B->pU[(size_t)d * n + x];
            cub = qex > 1e-15 ? fmin2(1.0, pu / qex) : 1.0;
            B->qm[x] *= 1.0 - sx * cub;
            B->qs[x] -= sx * pu;
            if (!last) B->qu[x] -= sx * B->pend[(size_t)d * n + x];
        }
    }
    for (d = 0; d < m; d++) B->qs[T[d]] *= omd;
    for (x = 0; x < n; x++) W->QeL[x] = fmax2(B->qm[x], B->qs[x]) + ((flags & SL_LB_MUT_KQL) ? 1e-6 : 0.0);
    if (last) return;
    for (x = 0; x < n; x++) W->QeU[x] = fmax2(W->QeL[x], B->qu[x]);
    for (e = 0; e < m; e++) {
        const int te = T[e];
        const double *pl = B->pend + (size_t)e * n, *pe = B->pU + (size_t)e * n;
        const double qteU = B->bqU[te];
        double *pu = B->pu;
        memcpy(pu, pe, (size_t)n * sizeof(double));
        for (d = 0; d < m; d++) {
            const int td = T[d];
            const double *al = P->alpha + ((size_t)td * n + te) * n;
            if (d == e) continue;
            for (x = 0; x < n; x++) {
                double denom, rval, rsafe;
                int pos;
                if (x == td || !(al[x] > 0.0)) continue;
                denom = B->bqU[x] * (qteU * B->bqU[td]);
                pos = (W->QeL[x] * (W->QeL[te] * W->QeL[td]) > 1e-15) && (denom > 1e-15);
                rval = pos ? (B->pend[(size_t)d * n + x] * B->pend[(size_t)e * n + td]) / denom : 0.0;
                rsafe = fmin2(rval, 1.0 / fmax2(al[x], 1e-15));
                if (pos && rsafe * pe[x] <= fmin2(B->pend[(size_t)d * n + x], B->pend[(size_t)e * n + td]))
                    pu[x] *= fmax2(1.0 - al[x], 1.0 - al[x] * rsafe);
            }
            pu[td] *= P->m9_pair[(size_t)td * n + te];
        }
        for (x = 0; x < n; x++) {
            double cap;
            pu[x] *= P->m9_self[(size_t)te * n + x];
            cap = fmin2(pu[x], fmin2(W->QeU[x], W->QeU[te]));
            B->npU[(size_t)e * n + x] = cap;
            B->npL[(size_t)e * n + x] = fmin2(pl[x], cap);
        }
        B->npL[(size_t)e * n + te] = W->QeL[te];
        B->npU[(size_t)e * n + te] = W->QeU[te];
    }
    { double *t = B->pL; B->pL = B->npL; B->npL = t; t = B->pU; B->pU = B->npU; B->npU = t; }
}

/* the pairs through a cycle boundary (bnb._KirkwoodGridEngine._y1_pairs): a block emptied with chance c: P' = c_y c_t +
 * c_y (1 - c_t) Q_t + (1 - c_y) c_t Q_y + (1 - c_y)(1 - c_t) P, then walled up (sigma_y sigma_t, the upper walls for P^U
 * and the lower for P^L); P^U stays under the new Q^U, and a dispenser's own pair is its Q. QeU = Q^U before the boundary. */
static void kb_pairs(sl_lb_ws *W, sl_kb_ws *B) {
    const int n = W->n, m = W->m, *T = W->T;
    int e, x;
    for (e = 0; e < m; e++) {
        const int t = T[e];
        const double ct = B->cpop[t], qt = W->QeU[t];
        for (x = 0; x < n; x++) {
            double cy = B->cpop[x], hi, *pu = B->pU + (size_t)e * n + x, *pl = B->pL + (size_t)e * n + x;
            hi = cy * ct + cy * (1.0 - ct) * qt + (1.0 - cy) * ct * W->QeU[x] + (1.0 - cy) * (1.0 - ct) * *pu;
            hi = hi * (W->sU[x] * W->sU[t]);
            *pu = fmin2(hi, fmin2(W->QsU[x], W->QsU[t]));
            *pl = *pl * (W->sL[x] * W->sL[t]);
        }
        B->pL[(size_t)e * n + t] = W->QsL[t];
        B->pU[(size_t)e * n + t] = W->QsU[t];
    }
}

static double lb_one(const sl_plat *P, const sl_opts *O, sl_lb_ws *W, int flags, sl_kb_ws *KB) {
    const int n = P->n, m = W->m, K = O->cycles;
    const int *T = W->T;
    const int y1 = flags & SL_LB_FLAG_Y1;
    const double s0 = 1.0 - P->one_m_sdiag, omd = P->one_m_sdiag, RC = O->roots_chance, FC = O->crms, GR = O->growth;
    const int wart = y1 && O->wart, pop = y1 && O->pop;
    int c, d, e, x, nG = 0;
    (void)s0;
    for (x = 0; x < n; x++) {
        W->QsL[x] = W->QsU[x] = 1.0;
        W->wpreU[x] = W->wpreL[x] = W->RinU[x] = W->RinL[x] = W->PpopU[x] = W->PpopL[x] = 0.0;
        W->WwU[x] = W->WwL[x] = W->GsumU[x] = W->GsumL[x] = 0.0;
    }
    for (d = 0; d < m; d++) for (e = 0; e < m; e++) W->st[(size_t)d * m + e] = P->s_cell[(size_t)T[d] * n + T[e]];
    if (KB) kb_init(P, W, KB);
    for (c = 0; c < K; c++) {
        const int last = c == K - 1;
        for (d = 0; d < m; d++) { W->bqu[d] = W->QsU[T[d]]; W->bql[d] = W->QsL[T[d]]; }
        if (KB) kb_stage1(P, W, KB, last, flags);
        else {
        for (x = 0; x < n; x++) {
            double pl = 1.0;
            for (d = 0; d < m; d++) pl *= T[d] == x ? omd : 1.0 - P->s_cell[(size_t)T[d] * n + x] * W->bqu[d];
            W->phiL[x] = pl;
        }
        for (d = 0; d < m; d++) W->qmin[d] = fmin2(W->bql[d], W->QsL[T[d]] * W->phiL[T[d]] / omd);
        for (x = 0; x < n; x++) {
            double pu = 1.0;
            for (d = 0; d < m; d++) pu *= T[d] == x ? omd : 1.0 - P->s_cell[(size_t)T[d] * n + x] * W->qmin[d];
            W->phiU[x] = pu;
        }
        if (c == 0 || (flags & SL_LB_FLAG_DP_LATER)) {
            for (d = 0; d < m; d++) for (e = 0; e < m; e++) W->fac[(size_t)d * m + e] = 1.0 - W->st[(size_t)d * m + e] * W->bqu[d];
            lb_dp(P, W, omd, flags, NULL);
        }
        }
        if (!KB) for (x = 0; x < n; x++) { W->QeL[x] = W->QsL[x] * W->phiL[x]; W->QeU[x] = W->QsU[x] * W->phiU[x]; }
        if (!y1) {
            memcpy(W->QsL, W->QeL, (size_t)n * sizeof(double));
            memcpy(W->QsU, W->QeU, (size_t)n * sizeof(double));
            continue;
        }
        /* the foliage the cycle puts on each block, both sides */
        for (x = 0; x < n; x++) {
            double reach = 0.0, gu, gl = 0.0;
            for (d = 0; d < m; d++) reach += P->s_cell[(size_t)T[d] * n + x] * fmin2(W->bqu[d], W->QsU[x]);
            gu = fmin2(reach, fmax2(0.0, W->QsU[x] - W->QeL[x]));
            if (!KB) gu = fmin2(gu, W->QsU[x] * (1.0 - W->phiL[x]));
            if (!last) {
                gl = fmax2(0.0, W->QsL[x] - W->QeU[x]);
                if (!KB) gl = fmax2(gl, W->QsL[x] * (1.0 - W->phiU[x]));
            }
            W->GU[x] = gu;
            W->GL[x] = gl;
            W->GsumU[x] = fmin2(W->GsumU[x] + gu, fmax2(0.0, 1.0 - W->QeL[x] + W->PpopU[x] - W->WwL[x]));
            W->GsumUs[(size_t)c * n + x] = W->GsumU[x];
        }
        nG = c + 1;
        if (last) break;
        for (x = 0; x < n; x++) {
            double wmu, wml, sub = 0.0, rmu, rml;
            int r;
            W->GsumL[x] = fmax2(0.0, fmax2(W->GsumL[x] + W->GL[x], 1.0 - W->QeU[x] + W->PpopL[x] - W->WwU[x]));
            W->GLs[(size_t)c * n + x] = W->GL[x];
            wmu = W->wpreU[x] + W->GU[x] * FC;
            for (r = 0; r < c; r++) sub += (1.0 - pow(1.0 - GR, (double)(c - r))) * W->GLs[(size_t)r * n + x];
            wmu = fmin2(wmu, fmax2(0.0, W->GsumU[x] - sub) * FC);
            if (flags & SL_LB_MUT_WMID) wmu *= 0.5;
            wml = fmax2(W->wpreL[x] + W->GL[x] * FC, pow(1.0 - GR, (double)c) * FC * fmax2(0.0, W->GsumL[x]));
            W->gU[x] = GR * wmu;
            W->gL[x] = GR * wml;
            if (flags & SL_LB_MUT_GL) W->gL[x] *= 2.0;
            W->wpreU[x] = (1.0 - GR) * wmu;
            W->wpreL[x] = (1.0 - GR) * wml;
            rmu = fmin2(W->RinU[x] + RC * W->GU[x], fmax2(0.0, RC * (1.0 - W->QeL[x] - W->WwL[x]) - (1.0 - RC) * W->PpopL[x]));
            rml = fmax2(0.0, W->RinL[x] + RC * W->GL[x]);
            W->RmidU[x] = rmu;
            W->RmidL[x] = rml;
        }
        if (pop) {
            lb_hats(P, O, W->gU, W->aU, NULL);
            lb_hats(P, O, W->gL, W->aL, NULL);
        } else {
            for (x = 0; x < n; x++) W->aU[x] = W->aL[x] = 0.0;
        }
        if (wart) {
            lb_hats(P, O, W->gU, NULL, W->sL);
            lb_hats(P, O, W->gL, NULL, W->sU);
        } else {
            for (x = 0; x < n; x++) W->sL[x] = W->sU[x] = 1.0;
        }
        for (x = 0; x < n; x++) {
            double cpop = RC * W->aU[x], rise, riseL, qpU, qpL;
            if (KB) KB->cpop[x] = cpop;
            rise = pop ? W->aU[x] * fmin2(W->RmidU[x], RC * (1.0 - W->QeL[x])) : 0.0;
            riseL = pop ? W->aL[x] * W->RmidL[x] : 0.0;
            qpU = fmin2(1.0, fmin2(cpop + (1.0 - cpop) * W->QeU[x], W->QeU[x] + rise));
            qpL = W->QeL[x];
            if (pop) {
                double f = W->aL[x] * W->RinL[x] + RC * W->aL[x] * W->QsL[x] + (1.0 - RC * W->aL[x]) * W->QeL[x];
                qpL = fmax2(qpL, f);
            }
            W->PpopU[x] += rise;
            W->PpopL[x] += riseL;
            W->WwL[x] += (1.0 - W->sU[x]) * qpL;
            W->WwU[x] += (1.0 - W->sL[x]) * qpU;
            W->RinU[x] = (1.0 - W->aL[x]) * W->RmidU[x];
            W->RinL[x] = (1.0 - W->aU[x]) * W->RmidL[x];
            W->QsL[x] = W->sL[x] * qpL;
            W->QsU[x] = W->sU[x] * qpU;
        }
        if (KB) kb_pairs(W, KB);
    }
    if (!y1) {
        double tot = 0.0;
        for (x = 0; x < n; x++) tot += 1.0 - W->QsL[x];
        return tot / 9.0;
    }
    {
        /* Abel: gamma_{K-1} G_{<=K-1}^U + sum (gamma_c - gamma_{c+1}) G_{<=c}^U, G_{<=c}^U swept down to the later ones */
        double tot = 0.0;
        for (c = nG - 2; c >= 0; c--)
            for (x = 0; x < n; x++) {
                double a = W->GsumUs[(size_t)c * n + x], b = W->GsumUs[(size_t)(c + 1) * n + x];
                W->GsumUs[(size_t)c * n + x] = a < b ? a : b;
            }
        for (x = 0; x < n; x++) {
            double t, gl = O->has_chances ? O->chances[nG - 1] / O->crms : 1.0;
            t = gl * W->GsumUs[(size_t)(nG - 1) * n + x];
            for (c = 0; c < nG - 1; c++) {
                double gc = O->has_chances ? O->chances[c] / O->crms : 1.0;
                double gn = O->has_chances ? O->chances[c + 1] / O->crms : 1.0;
                t += (gc - gn) * W->GsumUs[(size_t)c * n + x];
            }
            tot += t;
        }
        return FC * tot;
    }
}

typedef struct {
    const sl_plat *P; const sl_opts *O;
    int m, nsets, nthreads, tid, err, flags, kirk;
    const int *cells;
    double *out;
} sl_lbjob;

static void lb_run_job(sl_lbjob *J) {
    sl_lb_ws W;
    sl_kb_ws B;
    long s;
    int d;
    memset(&B, 0, sizeof(B));
    if (lb_alloc(&W, J->P->n, J->m, J->O->cycles)) { J->err = -3; return; }
    if (J->kirk && kb_alloc(&B, J->P->n, J->m)) { free(W.mem); J->err = -3; return; }
    for (s = J->tid; s < J->nsets; s += J->nthreads) {
        for (d = 0; d < J->m; d++) W.T[d] = J->cells[s * J->m + d];
        J->out[s] = lb_one(J->P, J->O, &W, J->flags, J->kirk ? &B : NULL);
    }
    free(B.mem);
    free(W.mem);
}

#ifdef _WIN32
static DWORD WINAPI lb_thread_main(LPVOID arg) { lb_run_job((sl_lbjob *)arg); return 0; }
#else
static void *lb_thread_main(void *arg) { lb_run_job((sl_lbjob *)arg); return NULL; }
#endif

/* The bound of nsets uncleared Light sets (cells nsets x m, engine cell numbers, no repeats), out[nsets]. The
 * options' cycles, wart, pop and chances (gamma_c = chances[c] / crms) are used; flags as above. */
static int set_bounds(const sl_plat *P, const sl_opts *O, int m, int nsets, const int *cells, double *out,
                      int nthreads, int flags, int kirk) {
    int t, rc = check(P, O, m);
    long k;
    sl_lbjob jobs[SL_MAX_THREADS];
    int started[SL_MAX_THREADS];
#ifdef _WIN32
    HANDLE th[SL_MAX_THREADS];
#else
    pthread_t th[SL_MAX_THREADS];
#endif
    if (rc) return rc;
    if (!!P->kirkwood != !!kirk || !P->nb_off || !P->nb_z || !P->nb_ring || O->cycles > 4096) return -1;
    if (nsets < 0) return -1;
    if (nsets == 0) return 0;
    for (k = 0; k < (long)nsets * m; k++) if (cells[k] < 0 || cells[k] >= P->n) return -2;
    if (nthreads < 1) nthreads = 1;
    if (nthreads > SL_MAX_THREADS) nthreads = SL_MAX_THREADS;
    if (nthreads > nsets) nthreads = nsets;
    for (t = 0; t < nthreads; t++) {
        jobs[t].P = P; jobs[t].O = O; jobs[t].m = m; jobs[t].nsets = nsets; jobs[t].nthreads = nthreads;
        jobs[t].tid = t; jobs[t].err = 0; jobs[t].flags = flags; jobs[t].kirk = kirk; jobs[t].cells = cells; jobs[t].out = out;
        started[t] = 0;
    }
    for (t = 1; t < nthreads; t++) {
#ifdef _WIN32
        th[t] = CreateThread(NULL, 0, lb_thread_main, &jobs[t], 0, NULL);
        started[t] = th[t] != NULL;
#else
        started[t] = pthread_create(&th[t], NULL, lb_thread_main, &jobs[t]) == 0;
#endif
        if (!started[t]) lb_run_job(&jobs[t]);
    }
    lb_run_job(&jobs[0]);
    for (t = 1; t < nthreads; t++) {
        if (!started[t]) continue;
#ifdef _WIN32
        WaitForSingleObject(th[t], INFINITE);
        CloseHandle(th[t]);
#else
        pthread_join(th[t], NULL);
#endif
    }
    for (t = 0; t < nthreads; t++) if (jobs[t].err) return jobs[t].err;
    return 0;
}

SL_EXPORT int sl_light_set_bounds(const sl_plat *P, const sl_opts *O, int m, int nsets, const int *cells, double *out,
                                  int nthreads, int flags) {
    return set_bounds(P, O, m, nsets, cells, out, nthreads, flags, 0);
}

/* The same for uncleared Pairs + Kirkwood sets: Stage 1 of Kirkwood's 1-box tail over the whole set (the pair box,
 * kb_stage1) in place of the Light subset DP, then the same conservation, popped roots and Abel summation. */
SL_EXPORT int sl_kirkwood_set_bounds(const sl_plat *P, const sl_opts *O, int m, int nsets, const int *cells, double *out,
                                     int nthreads, int flags) {
    return set_bounds(P, O, m, nsets, cells, out, nthreads, flags, 1);
}

/* ---- Light prefix bound ----------------------------------------------------------------------------------------------
 * U_prefix(P, r): a sound upper bound on the best score (over every firing order) of EVERY uncleared Light set P u R, R
 * any r cells that are active, not in P and numbered above max(P) (engine cell numbers, ascending = grid order).
 * ("avail" is exactly that set, the cells y > max(P); the theory note's A_avail is all non-P cells, but the completions
 * a sorted prefix has are only these, and fewer candidates only tighten the envelopes and the gains, so it is sound
 * for every set whose sorted first k cells are P. NOT sound for completions with a cell below max(P).)
 *
 * The proof goes through the enclosure that sl_light_set_bounds (lb_one) builds for ONE set T: every line of it
 * deduces an enclosure of a true quantity of the process of T from enclosures of earlier ones, and only five things
 * depend on T: the products phiL / phiU (hits on a block per cycle), the sum `reach`, the subset DP and the per-
 * dispenser Q^U / Q^L at the start of a cycle. Here the whole chain is run once for P with the part R could add
 * replaced by something valid for every R:
 *   - phi^L_all(x) = phi^L_P(x) prod_{j<=r} m_j(x), the r smallest m_c(y->x) = 1 - s_y(x) Qself_c(y) (omd for y = x) over
 *     avail y: any R has prod_{y in R} m_c(y->x) >= that (all m in [0,1]). Q_end^L = Q_start^L phi^L_all.
 *   - qmin_d (P's dispensers only) = min(Q_start^L(t_d), Q_start^L phi^L_all(t_d) / omd), a lower bound on the chance d
 *     fires whatever R is, so phi^U_P(x) = prod_{d in P} (1 - s_d(x) qmin_d) >= the true ratio (the factors of R are <= 1).
 *   - Qself_c(y), y in avail: the start-of-cycle Q^U of a block y that IS in R: Qself_0 = 1, Qself_{c+1} = sigma^U min(1,
 *     cpop + (1 - cpop) Qe, Qe + rise) with Qe = Qself_c phi^U_P(y) omd (it fires and hits itself with chance 1 - omd).
 *     It is the only place the extra dispensers' own firing is bounded, and it feeds the m_c above.
 *   - growth: G_c(x) <= min(reachP + sum_{y in R} h_{c,y,x}, cap_c(x)), h_{c,y,x} = s_y(x) min(Qself_c(y), Q^U_start(x)) and
 *     cap_c(x) = min(Q^U_start - Q^L_end, Q^U_start (1 - phi^L_all)). The "envelope" chain adds the r LARGEST h of x
 *     (what any R can add to x, cell by cell) and drives the hats (walls, popped roots, growth lower bounds) and Q^U.
 *   - the conservation cap G_{<=c}(x) <= 1 - Qe^L + Ppop^U - Wwall^L of the envelope chain holds for every R.
 * With Gs'_c = min(Gs'_{c-1} + gu_c, cons_c) and min(a, b + t) <= min(a, b) + t, a set's foliage on x satisfies (Abel
 * summation, weights w_c = gamma_c - gamma_{c+1} >= 0, sum = gamma_0)
 *     tot_x(R) <= min( totE_x ,  totB_x + gamma_0 sum_{y in R} H_{y,x} ),   H_{y,x} = sum_c h_{c,y,x},
 * totE the Abel total of the envelope chain (reach + r largest h) and totB the same with reachP only. With cap_x =
 * max(0, totE_x - totB_x) and gain_{y,x} = gamma_0 H_{y,x}:
 *     U = FC ( sum_x totB_x + max_{R, |R|=r} sum_x min(cap_x, sum_{y in R} gain_{y,x}) ).
 * r = 1: the max over y. r = 2: the max over pairs (exact: min(cap, g1 + g2) <= min(cap, g1) + min(cap, g2), so a pair is
 * the sum of its two singles less the overlap, searched with that pruning). r >= 3: min(cap, S) <= (1 - lam) cap + lam S
 * for any lam in [0,1], so U <= sum (1 - lam_x) cap_x + the r largest sum_x lam_x gain_{y,x}; projected subgradient on lam
 * (any lam is valid, the minimum over the lam actually evaluated is taken).
 * Without the y+1 options (flag SL_LB_FLAG_Y1 off) the static bound (1/9) sum (1 - Q_K^L): Q_K >= Phi_P prod_{y in R} M_y with
 * Phi_P = prod_c phi^L_P,c and M_y(x) = prod_c m_c(y->x), and 1 - Phi prod M <= (1 - Phi) + Phi sum (1 - M_y) (Weierstrass),
 * so base_x = 1 - Phi_P, gain_{y,x} = Phi_P (1 - M_y(x)), the cap 1 - Q_K^L(env).
 * Anything the proof does not cover (cleared sets never reach here; gammas that increase, r above SL_PB_MAXR, fewer avail
 * cells than r) gives +inf = never prune (or, for no completion at all, +inf as well). The result carries 1e-9 slack. */
#define SL_PB_MAXR 8
#define SL_PB_MUT_ENV 64   /* test-only, UNSOUND on purpose: the envelope of the r-1 smallest m (not r) */
#define SL_PB_MUT_SELF 128 /* Qself halved every cycle (over-decayed self chain) */
#define SL_PB_MUT_GAIN 256 /* the extra foliage R adds is dropped from the envelope chain and the gains are halved */
#define SL_PB_MUT_QMIN 512 /* qmin_d := Q_start^L(t_d), as if R never fired first */
#define SL_PB_MUT_PICK 1024 /* the best r-1 cells instead of r */
#define SL_PB_MUT_DPENV 2048 /* the subset DP without R in its lower bounds of the dispensers' Q */
#define SL_PB_MUT_QMINP 4096 /* qmin_d from phi^L_P (R's hits on the dispenser left out) */
#define SL_PB_MUT_CONS 8192  /* the conservation cap from Q_end^L without the envelope of R */
/* test-only switches that leave the bound sound: no pair skip (the pair search then evaluates every pair), and the exact
 * max over the r-sets (r <= 3, y+1 on or off) of the relaxation in place of the bound (what the Lagrangian must dominate) */
#define SL_PB_TEST_NOSKIP 16384
#define SL_PB_TEST_EXACT 32768

typedef struct {
    double *QsL, *QsU, *QeL, *QeU, *phiLP, *phiLA, *phiU, *Qself, *wpreU, *wpreL, *RinU, *RinL, *PpopU, *PpopL, *WwU,
        *WwL, *GsumE, *GsumL, *GU, *GL, *gU, *gL, *aU, *aL, *sL, *sU, *RmidU, *RmidL, *basex, *ceilx, *PhiP,
        *capx, *lam, *sg, *av, *envE, *GLs, *GsumUsE, *RP, *QU, *PL, *QS, *CONS, *tmpK, *hacc, *gain, *qmin, *bqu, *bql;
    double *dbg; /* test-only: per cycle Q^U, Q^L at its start and phi^U, 3 x n each (NULL: off) */
    int *T;
    void *mem;
    int n, k, K;
    size_t nwin;
} sl_pb_ws;

static int pb_alloc(sl_pb_ws *W, int n, int k, int K, size_t nwin) {
    size_t nd = (size_t)n * 41 + (size_t)K * n * 7 + (size_t)K + nwin * 2 + (size_t)k * 3;
    size_t bytes = nd * sizeof(double) + (size_t)k * sizeof(int) + 64;
    char *mem = (char *)calloc(1, bytes);
    double *d;
    if (!mem) return -3;
    W->mem = mem;
    d = (double *)mem;
#define PB_TAKE(f, cnt) do { W->f = d; d += (cnt); } while (0)
    PB_TAKE(QsL, n); PB_TAKE(QsU, n); PB_TAKE(QeL, n); PB_TAKE(QeU, n); PB_TAKE(phiLP, n); PB_TAKE(phiLA, n);
    PB_TAKE(phiU, n); PB_TAKE(Qself, n); PB_TAKE(wpreU, n); PB_TAKE(wpreL, n); PB_TAKE(RinU, n); PB_TAKE(RinL, n);
    PB_TAKE(PpopU, n); PB_TAKE(PpopL, n); PB_TAKE(WwU, n); PB_TAKE(WwL, n); PB_TAKE(GsumE, n);
    PB_TAKE(GsumL, n); PB_TAKE(GU, n); PB_TAKE(GL, n); PB_TAKE(gU, n); PB_TAKE(gL, n); PB_TAKE(aU, n); PB_TAKE(aL, n);
    PB_TAKE(sL, n); PB_TAKE(sU, n); PB_TAKE(RmidU, n); PB_TAKE(RmidL, n); PB_TAKE(basex, n); PB_TAKE(ceilx, n);
    PB_TAKE(PhiP, n); PB_TAKE(capx, n); PB_TAKE(lam, n); PB_TAKE(sg, n); PB_TAKE(av, n); PB_TAKE(envE, n);
    PB_TAKE(GLs, (size_t)K * n); PB_TAKE(GsumUsE, (size_t)K * n); PB_TAKE(RP, (size_t)K * n); PB_TAKE(QU, (size_t)K * n);
    PB_TAKE(PL, (size_t)K * n); PB_TAKE(QS, (size_t)K * n); PB_TAKE(CONS, (size_t)K * n); PB_TAKE(tmpK, K);
    PB_TAKE(hacc, nwin); PB_TAKE(gain, nwin);
    PB_TAKE(qmin, k); PB_TAKE(bqu, k); PB_TAKE(bql, k);
#undef PB_TAKE
    W->T = (int *)d;
    W->n = n; W->k = k; W->K = K; W->nwin = nwin; W->dbg = NULL;
    return 0;
}

/* the r smallest of m_c(y->x) over avail y in x's window, multiplied (r' of them) */
static double pb_envelope(const sl_plat *P, const double *Qself, int x, int maxP, int r, double omd) {
    const int n = P->n;
    double best[SL_PB_MAXR], prod = 1.0;
    int i, j;
    for (j = 0; j < r; j++) best[j] = 1.0;
    if (r < 1) return 1.0;
    for (i = P->win_off[x]; i < P->win_off[x + 1]; i++) {
        const int y = P->win_idx[i];
        double mv;
        if (y <= maxP) continue;
        mv = y == x ? omd : 1.0 - P->s_cell[(size_t)y * n + x] * Qself[y];
        if (mv < best[r - 1]) {
            j = r - 1;
            while (j > 0 && best[j - 1] > mv) { best[j] = best[j - 1]; j--; }
            best[j] = mv;
        }
    }
    for (j = 0; j < r; j++) prod *= best[j];
    return prod;
}

/* the sum of the r largest h_y(x) = s_y(x) min(Qself[y], qsx) over avail y in x's window */
static double pb_top_gain(const sl_plat *P, const double *Qself, int x, int maxP, int r, double qsx, double phiLP) {
    const int n = P->n;
    double best[SL_PB_MAXR], sum = 0.0;
    int i, j;
    for (j = 0; j < r; j++) best[j] = 0.0;
    if (r < 1) return 0.0;
    for (i = P->win_off[x]; i < P->win_off[x + 1]; i++) {
        const int y = P->win_idx[i];
        double h;
        if (y <= maxP) continue;
        h = P->s_cell[(size_t)y * n + x] * (y == x ? fmax2(fmin2(Qself[y], qsx), qsx * phiLP) : fmin2(Qself[y], qsx));
        if (h > best[r - 1]) {
            j = r - 1;
            while (j > 0 && best[j - 1] < h) { best[j] = best[j - 1]; j--; }
            best[j] = h;
        }
    }
    for (j = 0; j < r; j++) sum += best[j];
    return sum;
}

/* Submodularity (what 'a set adds at most the sum of its singles' needs; concave + nondecreasing is NOT enough): per cycle
 * gu = min(A, B), A = reachP + sum_y a_y (modular), B = Q^U (1 - phi_P prod_y m_y) (submodular, its increments
 * q phi_P prod_S m (1 - m_y) fall as S grows). min(A, B) is submodular when a_y >= b_y(empty) = q phi_P (1 - m_y): for a
 * foreign y a_y = s_y min(Qself, q) >= q s_y Qself >= b_y; for the block's own hit (y = x) b = q phi_P s_0 but min(Qself, q)
 * can be under it, so that term is lifted to max(min(Qself, q), q phi_P) (still an upper bound of the hit, as it only grows).
 * The truncation by the conservation cap, the backward running min and the Abel sum (weights >= 0) keep submodularity.
 * one block's bound on the foliage it holds (Abel total over the cycles) when R = ys[0..ny) (ny 0..2) is added, from what the
 * envelope chain stored per cycle: reach of P, Q^U_start, phi^L_P, Qself and the conservation cap. The cycle's growth is
 * min(reachP + sum h, Q^U (1 - phi^L_P prod m)) (G_c <= Q^U_start - Q_end^L and Q_end^L = Q^L_start phi^L, Q^L <= Q^U). */
static double pb_cell_y1(const sl_plat *P, const sl_opts *O, const sl_pb_ws *W, int x, int ny, const int *ys, double omd) {
    const int n = W->n, K = W->K;
    double Gs = 0.0, tot;
    int c, j;
    for (c = 0; c < K; c++) {
        const double qsu = W->QU[(size_t)c * n + x];
        double X = 0.0, Phi = W->PL[(size_t)c * n + x], gu;
        for (j = 0; j < ny; j++) {
            const int y = ys[j];
            const double qs = W->QS[(size_t)c * n + y], sy = P->s_cell[(size_t)y * n + x];
            /* a block's own hit: its factor omd in Phi does not depend on Qself, so the term is lifted to at least what the
             * cap gives it (qsu phi^L_P s_0): that keeps a_y >= b_y(empty), which is what makes min(A, B) submodular */
            X += y == x ? sy * fmax2(fmin2(qs, qsu), qsu * W->PL[(size_t)c * n + x]) : sy * fmin2(qs, qsu);
            Phi *= y == x ? omd : 1.0 - sy * qs;
        }
        gu = fmin2(W->RP[(size_t)c * n + x] + X, qsu * (1.0 - Phi));
        Gs = fmin2(Gs + gu, W->CONS[(size_t)c * n + x]);
        W->tmpK[c] = Gs;
    }
    for (c = K - 2; c >= 0; c--) if (W->tmpK[c + 1] < W->tmpK[c]) W->tmpK[c] = W->tmpK[c + 1];
    tot = (O->has_chances ? O->chances[K - 1] / O->crms : 1.0) * W->tmpK[K - 1];
    for (c = 0; c < K - 1; c++)
        tot += (O->has_chances ? (O->chances[c] - O->chances[c + 1]) / O->crms : 0.0) * W->tmpK[c];
    return tot;
}

/* the exact value of a cell with y and y2 both added (static bound: 1 - Phi_P M_y M_y2) */
static double pb_cell_pair(const sl_plat *P, const sl_opts *O, const sl_pb_ws *W, int x, int y, int y2, double m1, double m2,
                           int y1on, double omd) {
    int ys[2];
    if (!y1on) return 1.0 - W->PhiP[x] * m1 * m2;
    ys[0] = y; ys[1] = y2;
    return pb_cell_y1(P, O, W, x, 2, ys, omd);
}

/* the sum over y's cells of the foliage it alone adds (the slots gain[]) bounded by cap */
static double pb_single(const sl_pb_ws *W, const sl_plat *P, int y, int capped) {
    double s = 0.0;
    int i;
    for (i = P->win_off[y]; i < P->win_off[y + 1]; i++) s += capped ? fmin2(W->capx[P->win_idx[i]], W->gain[i]) : W->gain[i];
    return s;
}

/* max over R of the foliage R adds: r = 1 the best single; r = 2 the best pair (a pair adds at most the sum of its two
 * singles, SUBMODULARITY of the per-block chain in R (see pb_cell_y1), less what they overlap on: the shared blocks are evaluated with both);
 * r >= 3 the Lagrangian relaxation of sum_x min(cap_x, sum_{y in R} gain_{y,x}) (a set adds at most the sum of its singles, by submodularity) */
static double pb_pick(sl_pb_ws *W, const sl_plat *P, const sl_opts *O, int maxP, int r, int flags, int y1on, double omd) {
    const int n = P->n;
    int y, y2, i, j, t, it;
    double best = 0.0;
    if (flags & SL_PB_MUT_PICK) r--;
    if (r < 1) return 0.0;
    if ((flags & SL_PB_TEST_EXACT) && r <= 3) { /* every r-set, every block: f_x(R) - base_x summed */
        int ys[3], a, b, c3, x;
        for (a = maxP + 1; a < n; a++)
            for (b = r > 1 ? a + 1 : n; b < n; b++)
                for (c3 = r > 2 ? b + 1 : n; c3 < n; c3++) {
                    double v = 0.0;
                    ys[0] = a; ys[1] = b; ys[2] = c3;
                    for (x = 0; x < n; x++) {
                        int ny = 0, q, j2, hit[3];
                        double f;
                        for (q = 0; q < r; q++) {
                            for (j2 = P->win_off[ys[q]]; j2 < P->win_off[ys[q] + 1] && P->win_idx[j2] < x; j2++) ;
                            if (j2 < P->win_off[ys[q] + 1] && P->win_idx[j2] == x) hit[ny++] = j2;
                        }
                        if (!ny) continue;
                        if (y1on) {
                            int ys2[3], q2 = 0;
                            for (q = 0; q < r; q++) {
                                int jj;
                                for (jj = P->win_off[ys[q]]; jj < P->win_off[ys[q] + 1]; jj++) if (P->win_idx[jj] == x) ys2[q2++] = ys[q];
                            }
                            f = pb_cell_y1(P, O, W, x, q2, ys2, omd);
                        } else {
                            f = W->PhiP[x];
                            for (q = 0; q < ny; q++) f *= W->hacc[hit[q]];
                            f = 1.0 - f;
                        }
                        v += f - W->basex[x];
                    }
                    if (v > best) best = v;
                }
        return best;
    }
    for (y = maxP + 1; y < n; y++) W->av[y] = pb_single(W, P, y, r >= 3);
    if (r == 1) {
        for (y = maxP + 1; y < n; y++) if (W->av[y] > best) best = W->av[y];
        return best;
    }
    if (r == 2) {
        for (y = maxP + 1; y < n; y++) {
            for (y2 = y + 1; y2 < n; y2++) {
                double v = W->av[y] + W->av[y2];
                int a, b, ea, eb;
                if (!(flags & SL_PB_TEST_NOSKIP) && v <= best) continue;
                a = P->win_off[y]; ea = P->win_off[y + 1]; b = P->win_off[y2]; eb = P->win_off[y2 + 1];
                while (a < ea && b < eb) { /* the blocks both reach (sorted windows) */
                    const int xa = P->win_idx[a], xb = P->win_idx[b];
                    if (xa < xb) a++;
                    else if (xb < xa) b++;
                    else {
                        double f2 = pb_cell_pair(P, O, W, xa, y, y2, W->hacc[a], W->hacc[b], y1on, omd);
                        v += f2 - W->basex[xa] - W->gain[a] - W->gain[b];
                        a++; b++;
                    }
                }
                if (v > best) best = v;
            }
        }
        return best;
    }
    {   /* Lagrangian: min over the evaluated lam of sum (1 - lam) cap + the r largest sum_x lam_x gain_{y,x} */
        double sumcap = 0.0, bestL = HUGE_VAL, step = 0.5;
        int chosen[SL_PB_MAXR];
        for (i = 0; i < n; i++) { sumcap += W->capx[i]; W->lam[i] = 0.5; }
        bestL = sumcap; /* lam = 0 */
        for (it = 0; it < 12; it++) {
            double L = 0.0, norm = 0.0, top[SL_PB_MAXR];
            int nsel = 0;
            for (i = 0; i < n; i++) L += (1.0 - W->lam[i]) * W->capx[i];
            for (j = 0; j < r; j++) { top[j] = -1.0; chosen[j] = -1; }
            for (y = maxP + 1; y < n; y++) {
                double v = 0.0;
                for (i = P->win_off[y]; i < P->win_off[y + 1]; i++) v += W->lam[P->win_idx[i]] * W->gain[i];
                if (v > top[r - 1]) {
                    j = r - 1;
                    while (j > 0 && top[j - 1] < v) { top[j] = top[j - 1]; chosen[j] = chosen[j - 1]; j--; }
                    top[j] = v; chosen[j] = y;
                }
            }
            for (j = 0; j < r; j++) if (chosen[j] >= 0) { L += top[j]; nsel++; }
            if (nsel == r && L < bestL) bestL = L;
            for (i = 0; i < n; i++) W->sg[i] = -W->capx[i];
            for (j = 0; j < r; j++) {
                if (chosen[j] < 0) continue;
                for (i = P->win_off[chosen[j]]; i < P->win_off[chosen[j] + 1]; i++) W->sg[P->win_idx[i]] += W->gain[i];
            }
            for (i = 0; i < n; i++) norm += W->sg[i] * W->sg[i];
            if (norm <= 0.0) break;
            norm = sqrt(norm);
            for (i = 0; i < n; i++) {
                double l = W->lam[i] - step * W->sg[i] / norm;
                W->lam[i] = l < 0.0 ? 0.0 : (l > 1.0 ? 1.0 : l);
            }
            step *= 0.75;
        }
        {   /* lam = 1 */
            double top[SL_PB_MAXR], L = 0.0;
            for (j = 0; j < r; j++) top[j] = -1.0;
            for (y = maxP + 1; y < n; y++) {
                double v = 0.0;
                for (i = P->win_off[y]; i < P->win_off[y + 1]; i++) v += W->gain[i];
                if (v > top[r - 1]) {
                    j = r - 1;
                    while (j > 0 && top[j - 1] < v) { top[j] = top[j - 1]; j--; }
                    top[j] = v;
                }
            }
            for (t = 0; t < r; t++) L += top[t] > 0.0 ? top[t] : 0.0;
            if (L < bestL) bestL = L;
        }
        return bestL;
    }
}

static double pb_one(const sl_plat *P, const sl_opts *O, sl_pb_ws *W, sl_lb_ws *D, int r, int flags) {
    const int n = P->n, k = W->k, K = O->cycles, y1 = flags & SL_LB_FLAG_Y1;
    const int *T = W->T;
    const double omd = P->one_m_sdiag, RC = O->roots_chance, FC = O->crms, GR = O->growth;
    const int wart = y1 && O->wart, pop = y1 && O->pop;
    int maxP = -1, c, d, x, y, i;
    double bsum = 0.0, extra;
    for (d = 0; d < k; d++) if (T[d] > maxP) maxP = T[d];
    if (r < 1 || r > SL_PB_MAXR || n - 1 - maxP < r) return HUGE_VAL;
    if (y1 && O->has_chances) {
        for (c = 0; c + 1 < K; c++) if (O->chances[c] < O->chances[c + 1]) return HUGE_VAL;
    }
    for (x = 0; x < n; x++) {
        W->QsL[x] = W->QsU[x] = W->Qself[x] = 1.0;
        W->PhiP[x] = 1.0;
        W->wpreU[x] = W->wpreL[x] = W->RinU[x] = W->RinL[x] = W->PpopU[x] = W->PpopL[x] = 0.0;
        W->WwU[x] = W->WwL[x] = W->GsumE[x] = W->GsumL[x] = 0.0;
    }
    for (i = 0; i < (int)W->nwin; i++) W->hacc[i] = y1 ? 0.0 : 1.0;
    for (c = 0; c < K; c++) {
        const int last = c == K - 1;
        const int renv = (flags & SL_PB_MUT_ENV) ? r - 1 : r;
        for (d = 0; d < k; d++) { W->bqu[d] = W->QsU[T[d]]; W->bql[d] = W->QsL[T[d]]; }
        for (x = 0; x < n; x++) {
            double pl = 1.0;
            for (d = 0; d < k; d++) pl *= T[d] == x ? omd : 1.0 - P->s_cell[(size_t)T[d] * n + x] * W->bqu[d];
            W->envE[x] = pb_envelope(P, W->Qself, x, maxP, renv, omd);
            W->phiLP[x] = pl;
            W->phiLA[x] = pl * W->envE[x];
        }
        for (d = 0; d < k; d++) {
            W->qmin[d] = fmin2(W->bql[d], W->QsL[T[d]] * ((flags & SL_PB_MUT_QMINP) ? W->phiLP[T[d]] : W->phiLA[T[d]]) / omd);
            if (flags & SL_PB_MUT_QMIN) W->qmin[d] = W->bql[d];
        }
        for (x = 0; x < n; x++) {
            double pu = 1.0;
            for (d = 0; d < k; d++) pu *= T[d] == x ? omd : 1.0 - P->s_cell[(size_t)T[d] * n + x] * W->qmin[d];
            W->phiU[x] = pu;
        }
        if (c == 0 || (flags & SL_LB_FLAG_DP_LATER)) { /* the per-block subset DP on P's dispensers, R in its Q^L's */
            for (d = 0; d < k; d++) for (i = 0; i < k; i++) D->fac[(size_t)d * k + i] = 1.0 - D->st[(size_t)d * k + i] * W->bqu[d];
            lb_dp(P, D, omd, flags, (flags & SL_PB_MUT_DPENV) ? NULL : W->envE);
            for (x = 0; x < n; x++) W->phiLA[x] = W->phiLP[x] * W->envE[x];
        }
        for (x = 0; x < n; x++) {
            W->QeL[x] = W->QsL[x] * W->phiLA[x];
            W->QeU[x] = W->QsU[x] * W->phiU[x];
            if (W->dbg) { W->dbg[((size_t)c * 3) * n + x] = W->QsU[x]; W->dbg[((size_t)c * 3 + 1) * n + x] = W->QsL[x]; W->dbg[((size_t)c * 3 + 2) * n + x] = W->phiU[x]; }
        }
        if (!y1) {
            for (x = 0; x < n; x++) W->PhiP[x] *= W->phiLP[x];
            for (y = maxP + 1; y < n; y++)
                for (i = P->win_off[y]; i < P->win_off[y + 1]; i++)
                    W->hacc[i] *= y == P->win_idx[i] ? omd : 1.0 - P->s_cell[(size_t)y * n + P->win_idx[i]] * W->Qself[y];
            for (y = maxP + 1; y < n; y++) W->Qself[y] *= W->phiU[y] * omd * ((flags & SL_PB_MUT_SELF) ? 0.5 : 1.0);
            memcpy(W->QsL, W->QeL, (size_t)n * sizeof(double));
            memcpy(W->QsU, W->QeU, (size_t)n * sizeof(double));
            continue;
        }
        /* the foliage of the cycle: the envelope chain (reach + the r largest h) and the base (reach of P) */
        for (x = 0; x < n; x++) {
            double reach = 0.0, capg, guE, gl = 0.0, cons, ex;
            for (d = 0; d < k; d++) reach += P->s_cell[(size_t)T[d] * n + x] * fmin2(W->bqu[d], W->QsU[x]);
            ex = (flags & SL_PB_MUT_GAIN) ? 0.0 : pb_top_gain(P, W->Qself, x, maxP, r, W->QsU[x], W->phiLP[x]);
            capg = fmin2(fmax2(0.0, W->QsU[x] - W->QeL[x]), W->QsU[x] * (1.0 - W->phiLA[x]));
            guE = fmin2(reach + ex, capg);
            if (!last) gl = fmax2(0.0, fmax2(W->QsL[x] - W->QeU[x], W->QsL[x] * (1.0 - W->phiU[x])));
            cons = fmax2(0.0, 1.0 - ((flags & SL_PB_MUT_CONS) ? W->QsL[x] * W->phiLP[x] : W->QeL[x]) + W->PpopU[x] - W->WwL[x]);
            W->GsumE[x] = fmin2(W->GsumE[x] + guE, cons);
            W->GsumUsE[(size_t)c * n + x] = W->GsumE[x];
            W->RP[(size_t)c * n + x] = reach;
            W->QU[(size_t)c * n + x] = W->QsU[x];
            W->PL[(size_t)c * n + x] = W->phiLP[x];
            W->QS[(size_t)c * n + x] = W->Qself[x];
            W->CONS[(size_t)c * n + x] = cons;
            W->GU[x] = guE;
            W->GL[x] = gl;
        }
        for (y = maxP + 1; y < n; y++)
            for (i = P->win_off[y]; i < P->win_off[y + 1]; i++)
                W->hacc[i] += P->s_cell[(size_t)y * n + P->win_idx[i]] * fmin2(W->Qself[y], W->QsU[P->win_idx[i]]);
        if (last) break;
        for (x = 0; x < n; x++) {
            double wmu, wml, sub = 0.0, rmu, rml;
            int rr;
            W->GsumL[x] = fmax2(0.0, fmax2(W->GsumL[x] + W->GL[x], 1.0 - W->QeU[x] + W->PpopL[x] - W->WwU[x]));
            W->GLs[(size_t)c * n + x] = W->GL[x];
            wmu = W->wpreU[x] + W->GU[x] * FC;
            for (rr = 0; rr < c; rr++) sub += (1.0 - pow(1.0 - GR, (double)(c - rr))) * W->GLs[(size_t)rr * n + x];
            wmu = fmin2(wmu, fmax2(0.0, W->GsumE[x] - sub) * FC);
            wml = fmax2(W->wpreL[x] + W->GL[x] * FC, pow(1.0 - GR, (double)c) * FC * fmax2(0.0, W->GsumL[x]));
            W->gU[x] = GR * wmu;
            W->gL[x] = GR * wml;
            W->wpreU[x] = (1.0 - GR) * wmu;
            W->wpreL[x] = (1.0 - GR) * wml;
            rmu = fmin2(W->RinU[x] + RC * W->GU[x], fmax2(0.0, RC * (1.0 - W->QeL[x] - W->WwL[x]) - (1.0 - RC) * W->PpopL[x]));
            rml = fmax2(0.0, W->RinL[x] + RC * W->GL[x]);
            W->RmidU[x] = rmu;
            W->RmidL[x] = rml;
        }
        if (pop) {
            lb_hats(P, O, W->gU, W->aU, NULL);
            lb_hats(P, O, W->gL, W->aL, NULL);
        } else {
            for (x = 0; x < n; x++) W->aU[x] = W->aL[x] = 0.0;
        }
        if (wart) {
            lb_hats(P, O, W->gU, NULL, W->sL);
            lb_hats(P, O, W->gL, NULL, W->sU);
        } else {
            for (x = 0; x < n; x++) W->sL[x] = W->sU[x] = 1.0;
        }
        for (x = 0; x < n; x++) {
            double cpop = RC * W->aU[x], rise, riseL, qpU, qpL;
            rise = pop ? W->aU[x] * fmin2(W->RmidU[x], RC * (1.0 - W->QeL[x])) : 0.0;
            riseL = pop ? W->aL[x] * W->RmidL[x] : 0.0;
            qpU = fmin2(1.0, fmin2(cpop + (1.0 - cpop) * W->QeU[x], W->QeU[x] + rise));
            qpL = W->QeL[x];
            if (pop) {
                double f = W->aL[x] * W->RinL[x] + RC * W->aL[x] * W->QsL[x] + (1.0 - RC * W->aL[x]) * W->QeL[x];
                qpL = fmax2(qpL, f);
            }
            if (x > maxP) { /* the block as a dispenser of R: it fires and hits itself, then the same boundary */
                double qe = W->Qself[x] * W->phiU[x] * omd, qs;
                if (flags & SL_PB_MUT_SELF) qe *= 0.5;
                qs = W->sU[x] * fmin2(1.0, fmin2(cpop + (1.0 - cpop) * qe, qe + rise));
                W->Qself[x] = fmin2(qs, W->sU[x] * qpU);
            }
            W->PpopU[x] += rise;
            W->PpopL[x] += riseL;
            W->WwL[x] += (1.0 - W->sU[x]) * qpL;
            W->WwU[x] += (1.0 - W->sL[x]) * qpU;
            W->RinU[x] = (1.0 - W->aL[x]) * W->RmidU[x];
            W->RinL[x] = (1.0 - W->aU[x]) * W->RmidL[x];
            W->QsL[x] = W->sL[x] * qpL;
            W->QsU[x] = W->sU[x] * qpU;
        }
    }
    if (y1) {
        int cc;
        for (cc = K - 2; cc >= 0; cc--)
            for (x = 0; x < n; x++) {
                double a = W->GsumUsE[(size_t)cc * n + x], b = W->GsumUsE[(size_t)(cc + 1) * n + x];
                W->GsumUsE[(size_t)cc * n + x] = a < b ? a : b;
            }
        for (x = 0; x < n; x++) {
            double tE = (O->has_chances ? O->chances[K - 1] / O->crms : 1.0) * W->GsumUsE[(size_t)(K - 1) * n + x];
            for (c = 0; c < K - 1; c++)
                tE += (O->has_chances ? (O->chances[c] - O->chances[c + 1]) / O->crms : 0.0) * W->GsumUsE[(size_t)c * n + x];
            W->ceilx[x] = tE;
            W->basex[x] = pb_cell_y1(P, O, W, x, 0, NULL, omd);
        }
        for (y = maxP + 1; y < n; y++)
            for (i = P->win_off[y]; i < P->win_off[y + 1]; i++) {
                const int ys = y;
                const double f = pb_cell_y1(P, O, W, P->win_idx[i], 1, &ys, omd) - W->basex[P->win_idx[i]];
                W->gain[i] = fmax2(0.0, f) * ((flags & SL_PB_MUT_GAIN) ? 0.5 : 1.0);
            }
    } else {
        for (x = 0; x < n; x++) {
            W->ceilx[x] = 1.0 - W->QsL[x];
            W->basex[x] = 1.0 - W->PhiP[x];
        }
        for (y = maxP + 1; y < n; y++)
            for (i = P->win_off[y]; i < P->win_off[y + 1]; i++)
                W->gain[i] = W->PhiP[P->win_idx[i]] * (1.0 - W->hacc[i]) * ((flags & SL_PB_MUT_GAIN) ? 0.5 : 1.0);
    }
    for (x = 0; x < n; x++) {
        W->capx[x] = fmax2(0.0, W->ceilx[x] - W->basex[x]);
        bsum += W->basex[x];
    }
    extra = pb_pick(W, P, O, maxP, r, flags, y1, omd);
    return (bsum + extra) * (y1 ? FC : 1.0 / 9.0) * (1.0 + 1e-9) + 1e-13;
}

typedef struct {
    const sl_plat *P; const sl_opts *O;
    int k, r, npref, nthreads, tid, err, flags;
    const int *cells;
    double *out;
} sl_pbjob;

static void pb_run_job(sl_pbjob *J) {
    sl_pb_ws W;
    sl_lb_ws D;
    const int n = J->P->n, k = J->k;
    long s;
    int d, e;
    if (pb_alloc(&W, n, k, J->O->cycles, (size_t)J->P->win_off[n])) { J->err = -3; return; }
    if (lb_alloc(&D, n, k, 1)) { free(W.mem); J->err = -3; return; }
    D.T = W.T; D.bqu = W.bqu; D.bql = W.bql; D.qmin = W.qmin; D.phiL = W.phiLP; D.phiU = W.phiU; /* the DP works in place */
    for (s = J->tid; s < J->npref; s += J->nthreads) {
        for (d = 0; d < k; d++) W.T[d] = J->cells[s * k + d];
        for (d = 0; d < k; d++) for (e = 0; e < k; e++) D.st[(size_t)d * k + e] = J->P->s_cell[(size_t)W.T[d] * n + W.T[e]];
        J->out[s] = pb_one(J->P, J->O, &W, &D, J->r, J->flags);
    }
    free(D.mem);
    free(W.mem);
}

#ifdef _WIN32
static DWORD WINAPI pb_thread_main(LPVOID arg) { pb_run_job((sl_pbjob *)arg); return 0; }
#else
static void *pb_thread_main(void *arg) { pb_run_job((sl_pbjob *)arg); return NULL; }
#endif

/* test-only: the per-cycle Q^U, Q^L (start of the cycle) and phi^U of every block for ONE prefix, out[K][3][n] */
SL_EXPORT int sl_light_prefix_debug(const sl_plat *P, const sl_opts *O, int k, int r, const int *cells, double *out, int flags) {
    sl_pb_ws W;
    sl_lb_ws D;
    const int n = P ? P->n : 0;
    int d, e, rc = check(P, O, k);
    if (rc) return rc;
    if (P->kirkwood || O->cycles > 4096 || r < 1 || r > SL_PB_MAXR) return -1;
    for (d = 0; d < k; d++) if (cells[d] < 0 || cells[d] >= n) return -2;
    if (pb_alloc(&W, n, k, O->cycles, (size_t)P->win_off[n])) return -3;
    if (lb_alloc(&D, n, k, 1)) { free(W.mem); return -3; }
    D.T = W.T; D.bqu = W.bqu; D.bql = W.bql; D.qmin = W.qmin; D.phiL = W.phiLP; D.phiU = W.phiU;
    for (d = 0; d < k; d++) W.T[d] = cells[d];
    for (d = 0; d < k; d++) for (e = 0; e < k; e++) D.st[(size_t)d * k + e] = P->s_cell[(size_t)W.T[d] * n + W.T[e]];
    W.dbg = out;
    memset(out, 0, sizeof(double) * (size_t)O->cycles * 3 * n);
    pb_one(P, O, &W, &D, r, flags);
    free(D.mem);
    free(W.mem);
    return 0;
}

/* Upper bounds on the best score of every uncleared Light set P u R, |R| = r, R above max(P): npref prefixes of k cells
 * (engine cell numbers, no repeats), out[npref]. +inf where the bound does not apply. flags as sl_light_set_bounds. */
SL_EXPORT int sl_light_prefix_bounds(const sl_plat *P, const sl_opts *O, int k, int r, int npref, const int *cells,
                                     double *out, int nthreads, int flags) {
    int t, rc = check(P, O, k);
    long q;
    sl_pbjob jobs[SL_MAX_THREADS];
    int started[SL_MAX_THREADS];
#ifdef _WIN32
    HANDLE th[SL_MAX_THREADS];
#else
    pthread_t th[SL_MAX_THREADS];
#endif
    if (rc) return rc;
    if (P->kirkwood || !P->nb_off || !P->nb_z || !P->nb_ring || O->cycles > 4096 || r < 1 || r > SL_PB_MAXR) return -1;
    if (npref < 0) return -1;
    if (npref == 0) return 0;
    for (q = 0; q < (long)npref * k; q++) if (cells[q] < 0 || cells[q] >= P->n) return -2;
    for (q = 0; q < npref; q++) {
        int a, b;
        for (a = 0; a < k; a++) for (b = a + 1; b < k; b++) if (cells[q * k + a] == cells[q * k + b]) return -2;
    }
    if (nthreads < 1) nthreads = 1;
    if (nthreads > SL_MAX_THREADS) nthreads = SL_MAX_THREADS;
    if (nthreads > npref) nthreads = npref;
    for (t = 0; t < nthreads; t++) {
        jobs[t].P = P; jobs[t].O = O; jobs[t].k = k; jobs[t].r = r; jobs[t].npref = npref; jobs[t].nthreads = nthreads;
        jobs[t].tid = t; jobs[t].err = 0; jobs[t].flags = flags; jobs[t].cells = cells; jobs[t].out = out;
        started[t] = 0;
    }
    for (t = 1; t < nthreads; t++) {
#ifdef _WIN32
        th[t] = CreateThread(NULL, 0, pb_thread_main, &jobs[t], 0, NULL);
        started[t] = th[t] != NULL;
#else
        started[t] = pthread_create(&th[t], NULL, pb_thread_main, &jobs[t]) == 0;
#endif
        if (!started[t]) pb_run_job(&jobs[t]);
    }
    pb_run_job(&jobs[0]);
    for (t = 1; t < nthreads; t++) {
        if (!started[t]) continue;
#ifdef _WIN32
        WaitForSingleObject(th[t], INFINITE);
        CloseHandle(th[t]);
#else
        pthread_join(th[t], NULL);
#endif
    }
    for (t = 0; t < nthreads; t++) if (jobs[t].err) return jobs[t].err;
    return 0;
}

/* Expected wart blocks of the 3D overlapping heatmap (heatmaps._random_order_generation with wart_total_only), from the
 * fungi grid (length x width, row-major). The Gauss-Legendre nodes, the kernel offsets (flat shift, column) and the
 * kernel columns per layer come from the NumPy module, so both use the same tables.
 * Nodes arrive in chunks of SL_WCHUNK nodes of ONE layer (tt, ww: n_chunks * SL_WCHUNK, padded with weight 0, t 0), so the
 * arithmetic runs over a chunk's nodes at once. Per node and voxel the work is the product over the fungi in reach of
 * (1 - t a) and the sum of c W / (1 - t a) over them: each voxel gets the list of (fungus, kernel column) pairs that reach
 * it (rebuilt only when the layer's set of non-zero kernel columns changes) and runs down it with its product and sum in
 * registers. Voxels no fungus reaches hold nothing and are skipped.
 * row = width + 6 is the voxel row length; static_free is (length + 6) * row x 3: 0 where a piston or overhead block
 * is in layer y = 0..2. Products stand in for exp(sum(log)); the result agrees to ~1e-15. */
#define SL_WCHUNK 4
/* two doubles at once (GCC/Clang vector extension: SSE2 or NEON); loads may be unaligned */

SL_EXPORT int sl_wart_blocks(int length, int width, const double *chances, int row, int n_chunks, const int *layer_of,
                             const double *tt, const double *ww, int n_off, const int *off_start, const int *off_col,
                             int n_layers, int n_cols, const double *col_all, const double *col_wart,
                             const double *static_free, double *out) {
    const int CH = SL_WCHUNK;
    long cells = (long)length * width, k, j, nz = 0, nbox, nv = 0, i;
    int o, q, r, c, r0 = length, r1 = -1, c0 = width, c1 = -1;
    long bw = width + 6, ob[49];
    unsigned last_mask = 0xffffffffu;
    double *keepq, *invq, *cap, *cw, *mem, total = 0.0;
    int *fr, *fc, *pl, *vstart, *vidx, *cnt, *cur;
    if (length < 1 || width < 1 || row < width + 6 || n_cols < 1 || n_cols > 16 || (long)(length + 6) * row > (1L << 22)
        || n_chunks < 0 || n_off > 49 || !chances || !layer_of || !tt || !ww || !off_start || !off_col || !col_all
        || !col_wart || !static_free || !out)
        return -1;
    *out = 0.0;
    for (k = 0; k < cells; k++) {
        double v = chances[k];
        if (!(v - v == 0.0)) return -4; /* NaN or infinite */
        if (v != 0.0) nz++;
    }
    if (!nz) return 0;
    for (o = 0; o < n_off; o++)
        if (off_col[o] < 0 || off_col[o] >= n_cols || off_start[o] < 0 || off_start[o] > (6 * row + 6)
            || off_start[o] % row > 6 || off_start[o] / row > 6) return -2;
    for (o = 0; o < n_off; o++) ob[o] = (off_start[o] / row) * bw + off_start[o] % row;
    for (k = 0; k < n_chunks; k++) if (layer_of[k] < 0 || layer_of[k] >= n_layers) return -2;
    nbox = (long)(length + 6) * (width + 6);
    mem = (double *)malloc(sizeof(double) * (2 * (size_t)CH * n_cols * nz + 2 * (size_t)nz));
    fr = (int *)malloc(sizeof(int) * (2 * (size_t)nz + 49 * (size_t)nz + 4 * (size_t)nbox + 4));
    if (!mem || !fr) { free(mem); free(fr); return -3; }
    keepq = mem;
    invq = keepq + (size_t)CH * n_cols * nz;
    cap = invq + (size_t)CH * n_cols * nz;
    cw = cap + nz;
    fc = fr + nz;
    pl = fc + nz;
    cnt = pl + 49 * (size_t)nz;
    cur = cnt + nbox + 1;
    vstart = cur + nbox + 1;
    vidx = vstart + nbox + 1;
    for (j = 0, r = 0; r < length; r++)
        for (c = 0; c < width; c++) {
            double v = chances[(long)r * width + c];
            if (v != 0.0) {
                fr[j] = r; fc[j] = c;
                cw[j] = v;
                cap[j] = v < 1.0 ? v : 1.0;
                j++;
                if (r < r0) r0 = r;
                if (r > r1) r1 = r;
                if (c < c0) c0 = c;
                if (c > c1) c1 = c;
            }
        }
    r1 += 6; c1 += 6; /* voxels any fungus reaches */
    for (k = 0; k < n_chunks; k++) {
        int y = layer_of[k];
        const double *tk = tt + k * CH, *wk = ww + k * CH;
        unsigned mask = 0;
        sl_v2 acc0 = {0.0, 0.0}, acc1 = {0.0, 0.0};
        for (q = 0; q < n_cols; q++) if (col_all[q * n_layers + y] != 0.0) mask |= 1u << q;
        if (mask != last_mask) { /* the (fungus, column) pairs that reach each voxel in this layer, by counting sort */
            last_mask = mask;
            memset(cnt, 0, sizeof(int) * (size_t)(nbox + 1));
            for (j = 0; j < nz; j++)
                for (o = 0; o < n_off; o++)
                    if ((mask >> off_col[o]) & 1u) cnt[fr[j] * bw + fc[j] + ob[o] + 1]++;
            for (i = 0; i < nbox; i++) { cnt[i + 1] += cnt[i]; cur[i] = cnt[i]; }
            for (j = 0; j < nz; j++)
                for (o = 0; o < n_off; o++)
                    if ((mask >> off_col[o]) & 1u)
                        pl[cur[fr[j] * bw + fc[j] + ob[o]]++] = (int)((j * (long)n_cols + off_col[o]) * CH);
            for (nv = 0, i = 0; i < nbox; i++)
                if (cnt[i + 1] > cnt[i]) { vstart[nv] = cnt[i]; vidx[nv] = (int)((i / bw) * row + i % bw); nv++; }
            vstart[nv] = cnt[nbox];
        }
        /* per fungus and active kernel column: 1 - t a, and the weight w_k c W / (1 - t a) that the fungus adds to the blocks it reaches */
        {
            sl_v2 t0 = *(const sl_v2 *)tk, t1 = *(const sl_v2 *)(tk + 2), w0 = *(const sl_v2 *)wk, w1 = *(const sl_v2 *)(wk + 2);
            for (q = 0; q < n_cols; q++) {
                double kall, wq;
                sl_v2 kt0, kt1;
                if (!((mask >> q) & 1u)) continue;
                kall = col_all[q * n_layers + y]; wq = col_wart[q * n_layers + y];
                kt0 = kall * t0; kt1 = kall * t1;
                for (j = 0; j < nz; j++) {
                    double *kp = keepq + ((size_t)j * n_cols + q) * CH, *ip = invq + ((size_t)j * n_cols + q) * CH;
                    sl_v2 kv0 = 1.0 - cap[j] * kt0, kv1 = 1.0 - cap[j] * kt1, f = {cw[j] * wq, cw[j] * wq};
                    *(sl_v2 *)kp = kv0; *(sl_v2 *)(kp + 2) = kv1;
                    *(sl_v2 *)ip = (w0 * f) / kv0; *(sl_v2 *)(ip + 2) = (w1 * f) / kv1;
                }
            }
        }
        for (i = 0; i < nv; i++) {
            long s = vstart[i], e = vstart[i + 1], x;
            sl_v2 pa0 = {1.0, 1.0}, pa1 = pa0, pb0 = pa0, pb1 = pa0, ps0 = {0.0, 0.0}, ps1 = ps0, pt0 = ps0, pt1 = ps0; /* two chains */
            for (x = s; x + 1 < e; x += 2) {
                const double *kp = keepq + pl[x], *ip = invq + pl[x], *kp2 = keepq + pl[x + 1], *ip2 = invq + pl[x + 1];
                pa0 *= *(const sl_v2 *)kp; pa1 *= *(const sl_v2 *)(kp + 2);
                ps0 += *(const sl_v2 *)ip; ps1 += *(const sl_v2 *)(ip + 2);
                pb0 *= *(const sl_v2 *)kp2; pb1 *= *(const sl_v2 *)(kp2 + 2);
                pt0 += *(const sl_v2 *)ip2; pt1 += *(const sl_v2 *)(ip2 + 2);
            }
            if (x < e) {
                const double *kp = keepq + pl[x], *ip = invq + pl[x];
                pa0 *= *(const sl_v2 *)kp; pa1 *= *(const sl_v2 *)(kp + 2);
                ps0 += *(const sl_v2 *)ip; ps1 += *(const sl_v2 *)(ip + 2);
            }
            pa0 = (pa0 * pb0) * (ps0 + pt0);
            pa1 = (pa1 * pb1) * (ps1 + pt1);
            if (y < 3) {
                double sf = static_free[(long)vidx[i] * 3 + y];
                pa0 *= sf; pa1 *= sf;
            }
            acc0 += pa0; acc1 += pa1;
        }
        total += (acc0[0] + acc0[1]) + (acc1[0] + acc1[1]);
    }
    free(mem);
    free(fr);
    *out = total;
    return 0;
}

/* ------------------------------------------------------------------------------------------------------------
 * Exact Tracking (foliage_grid._crimson_exact_grid): per connected component the 2^k subset tables q_t[jam][S]
 * and q_c[x][jam][S], fired in place on bit-split halves, cleared dispensers with jam bits, and the mid-harvest
 * hats (wart occlusion, root popping) acting mean-field on them. Same steps in the same order as the NumPy code;
 * only (1 - p)^9 is four multiplications instead of pow (agrees to ~1e-16 relative).
 * ------------------------------------------------------------------------------------------------------------ */

typedef struct {
    int nu, k, nnt, n_jam, n_cleared, nd;
    size_t n_mask;
    int *ur, *uc;        /* nu: block rows / columns, row-major order */
    int *t_u;            /* k: u index of target j */
    int *nt_u;           /* nnt: u indices of the non-target blocks */
    int *disp;           /* nd: original dispenser numbers, ascending */
    int *dbit;           /* nd: bit of each dispenser's target */
    int *cl_bit, *cl_dr, *cl_dc, *cl_own, *cl_u; /* cleared dispensers in firing order */
    double *cl_lam, *cl_items;
    double *qt, *qc, *qmarg;
} ex_comp;

static double pw9(double x) { double x2 = x * x, x4 = x2 * x2, x8 = x4 * x4; return x8 * x; }

/* x[S] -= a[S] x[S + db] on a row of 2^k entries, the gather S -> S | db read before it changes */
static void ex_fire_row(double *row, const double *a, size_t n_mask, size_t db) {
    size_t base, i;
    if (db == 0) {
        for (i = 0; i < n_mask; i++) row[i] -= a[i] * row[i];
        return;
    }
    for (base = 0; base < n_mask; base += 2 * db) {
        double *r0 = row + base, *r1 = row + base + db;
        const double *a0 = a + base, *a1 = a + base + db;
        for (i = 0; i < db; i++) {
            double x1 = r1[i];
            r0[i] -= a0[i] * x1;
            r1[i] = x1 - a1[i] * x1;
        }
    }
}

static void ex_marginals(const ex_comp *C, double *out) {
    int j, x, u;
    for (j = 0; j < C->k; j++) {
        double s = 0.0;
        for (u = 0; u < C->n_jam; u++) s += C->qt[(size_t)u * C->n_mask + ((size_t)1 << j)];
        out[C->t_u[j]] = s;
    }
    for (x = 0; x < C->nnt; x++) {
        double s = 0.0;
        for (u = 0; u < C->n_jam; u++) s += C->qc[((size_t)x * C->n_jam + u) * C->n_mask];
        out[C->nt_u[x]] = s;
    }
}

static double ex_occupied_unjammed(const ex_comp *C, int bit, int own) {
    double s = 0.0;
    int j;
    for (j = 0; j < C->n_jam; j++) {
        if (j & own) continue;
        s += C->qt[(size_t)j * C->n_mask] - C->qt[(size_t)j * C->n_mask + (size_t)bit];
    }
    return s;
}

/* [P1 Eq. 16] clear the cleared dispensers' blocks after a cycle; cg[block] = fungi grown there */
static void ex_clear(ex_comp *C, int length, int width, double *cg, int track) {
    int i, j, x;
    size_t m0;
    for (i = 0; i < C->n_cleared; i++) {
        int bit = C->cl_bit[i], own = C->cl_own[i];
        double lam = C->cl_lam[i], occupied = ex_occupied_unjammed(C, bit, own);
        int jam = own && lam > 0.0;
        C->cl_items[i] += occupied;
        if (lam > 0.0) cg[C->cl_dr[i] * width + C->cl_dc[i]] = lam * occupied;
        for (j = 0; j < C->n_jam; j++) {
            if (j & own) continue;
            for (x = -1; x < C->nnt; x++) { /* -1: q_t, then each block of q_c */
                double *row = x < 0 ? C->qt + (size_t)j * C->n_mask : C->qc + ((size_t)x * C->n_jam + j) * C->n_mask;
                double *jr = !jam ? NULL : (x < 0 ? C->qt + (size_t)(j | own) * C->n_mask : C->qc + ((size_t)x * C->n_jam + (j | own)) * C->n_mask);
                for (m0 = 0; m0 < C->n_mask; m0++) {
                    double a, b, jm;
                    if (m0 & (size_t)bit) continue;
                    a = row[m0];
                    b = row[m0 | (size_t)bit];
                    if (jr) {
                        jm = lam * (a - b);
                        jr[m0] += jm;
                        row[m0] = a - jm;
                        row[m0 | (size_t)bit] = a - jm;
                    } else row[m0 | (size_t)bit] = a;
                }
            }
        }
        if (track) {
            double s = 0.0;
            int idx = C->cl_u[i];
            for (j = 0; j < C->n_jam; j++) s += C->qt[(size_t)j * C->n_mask + (size_t)bit];
            C->qmarg[idx] = s;
        }
    }
    (void)length;
}

/* a wart block lands on an empty cleared block with `chance`: it can't be cleared, so it jams for good */
static void ex_wall_up(ex_comp *C, int bit, int own, double chance) {
    int j, x;
    size_t m0;
    for (j = 0; j < C->n_jam; j++) {
        if (j & own) continue;
        for (x = -1; x < C->nnt; x++) {
            double *row = x < 0 ? C->qt + (size_t)j * C->n_mask : C->qc + ((size_t)x * C->n_jam + j) * C->n_mask;
            double *jr = x < 0 ? C->qt + (size_t)(j | own) * C->n_mask : C->qc + ((size_t)x * C->n_jam + (j | own)) * C->n_mask;
            for (m0 = 0; m0 < C->n_mask; m0++) {
                double w;
                if (m0 & (size_t)bit) continue;
                w = chance * row[m0 | (size_t)bit];
                jr[m0] += w;
                row[m0] -= w;
                row[m0 | (size_t)bit] -= w;
            }
        }
    }
}

typedef struct {
    int length, width, wart, pop;
    double *generated, *roots, *waiting, *can_wait;
} ex_canopy;

/* Q'(S + y) = c Q(S) + (1 - c) Q(S + y) for a block y of bit `bit` */
static void ex_mix(double *r, size_t n_mask, size_t bit, double cj) {
    size_t base, i;
    for (base = 0; base < n_mask; base += 2 * bit)
        for (i = 0; i < bit; i++) r[base + bit + i] = cj * r[base + i] + (1.0 - cj) * r[base + bit + i];
}

static void ex_apply_canopies(ex_comp *C, const ex_canopy *K, const double *sigma, const double *pop, const double *cst, double *tmp) {
    int j, x, u;
    size_t rows_c = (size_t)C->nnt * C->n_jam, mk;
    int width = K->width;
    if (K->pop) {
        double *c = tmp; /* per block of the component */
        ex_marginals(C, c);
        for (u = 0; u < C->nu; u++) {
            int cell = C->ur[u] * width + C->uc[u];
            double p = pop[cell], roots = K->roots[cell], occupied = 1.0 - c[u], ch;
            if (occupied < 1e-300) occupied = 1e-300;
            ch = p * roots / occupied;
            K->roots[cell] = roots * (1.0 - p);
            c[u] = ch < 0.0 ? 0.0 : (ch > 1.0 ? 1.0 : ch);
        }
        for (j = 0; j < C->k; j++) {
            double cj = c[C->t_u[j]];
            size_t bit = (size_t)1 << j;
            if (cj <= 0.0) continue;
            for (u = 0; u < C->n_jam; u++) ex_mix(C->qt + (size_t)u * C->n_mask, C->n_mask, bit, cj);
            for (u = 0; u < (int)rows_c; u++) ex_mix(C->qc + (size_t)u * C->n_mask, C->n_mask, bit, cj);
        }
        for (x = 0; x < C->nnt; x++) {
            double cx = c[C->nt_u[x]];
            for (u = 0; u < C->n_jam; u++) {
                double *r = C->qc + ((size_t)x * C->n_jam + u) * C->n_mask;
                const double *t = C->qt + (size_t)u * C->n_mask;
                for (mk = 0; mk < C->n_mask; mk++) r[mk] *= 1.0 - cx;
                for (mk = 0; mk < C->n_mask; mk++) r[mk] += cx * t[mk];
            }
        }
    }
    if (K->wart) {
        double *factor = tmp;
        size_t mask, nr = C->n_mask;
        factor[0] = 1.0;
        for (j = 0; j < C->k; j++) { /* the factor of the targets that can't jam; walls first, in target order */
            int bit = 1 << j, ci = -1, i;
            double s = sigma[C->ur[C->t_u[j]] * width + C->uc[C->t_u[j]]];
            for (i = 0; i < C->n_cleared; i++) if (C->cl_bit[i] == bit) ci = i;
            if (ci >= 0 && s < 1.0) ex_wall_up(C, bit, C->cl_own[ci], 1.0 - s);
        }
        for (mask = 1; mask < nr; mask++) {
            int hb = 0, ci = -1, i;
            double s;
            while (((size_t)2 << hb) <= mask) hb++;
            for (i = 0; i < C->n_cleared; i++) if (C->cl_bit[i] == (1 << hb)) ci = i;
            s = sigma[C->ur[C->t_u[hb]] * width + C->uc[C->t_u[hb]]];
            factor[mask] = ci >= 0 ? factor[mask ^ ((size_t)1 << hb)] : factor[mask ^ ((size_t)1 << hb)] * s;
        }
        for (u = 0; u < C->n_jam; u++) {
            double *r = C->qt + (size_t)u * nr;
            for (mask = 0; mask < nr; mask++) r[mask] *= factor[mask];
        }
        for (x = 0; x < C->nnt; x++) {
            double sg = sigma[C->ur[C->nt_u[x]] * width + C->uc[C->nt_u[x]]];
            for (u = 0; u < C->n_jam; u++) {
                double *r = C->qc + ((size_t)x * C->n_jam + u) * nr;
                for (mask = 0; mask < nr; mask++) r[mask] *= factor[mask];
                for (mask = 0; mask < nr; mask++) r[mask] *= sg;
            }
        }
    }
    (void)cst;
    ex_marginals(C, C->qmarg);
}

static int ex_find(int *parent, int a) {
    while (parent[a] != a) { parent[a] = parent[parent[a]]; a = parent[a]; }
    return a;
}

static void ex_free(ex_comp *C) {
    free(C->ur); free(C->uc); free(C->t_u); free(C->nt_u); free(C->disp); free(C->dbit);
    free(C->cl_bit); free(C->cl_dr); free(C->cl_dc); free(C->cl_own); free(C->cl_u);
    free(C->cl_lam); free(C->cl_items); free(C->qt); free(C->qc); free(C->qmarg);
    memset(C, 0, sizeof(*C));
}

/* [P1 Eq. 7] one firing of dispenser d (at row dr, col dc) on a component */
static void ex_step(ex_comp *C, int dr, int dc, int tbit, double *p_t, double *alpha, double *bm_step) {
    size_t nm = C->n_mask, db = (size_t)1 << tbit;
    int j, x, u;
    double s = 0.0, ptj[32];
    for (j = 0; j < C->k; j++) {
        int adr = abs(dr - C->ur[C->t_u[j]]), adc = abs(dc - C->uc[C->t_u[j]]);
        ptj[j] = (adr <= 2 && adc <= 2) ? (double)((3 - adr) * (3 - adc)) / 81.0 : 0.0;
    }
    p_t[0] = 0.0;
    for (j = 0; j < C->k; j++) { /* p_t[S] = sum over the bits of S in ascending order */
        size_t lo = (size_t)1 << j, i;
        for (i = 0; i < lo; i++) p_t[lo + i] = ptj[j] == 0.0 ? p_t[i] : p_t[i] + ptj[j];
    }
    for (u = 0; u < C->n_jam; u++) s += C->qt[(size_t)u * nm + db];
    *bm_step = s;
    {
        size_t mk;
        for (mk = 0; mk < nm; mk++) alpha[mk] = 1.0 - pw9(1.0 - p_t[mk]);
    }
    for (u = 0; u < C->n_jam; u++) ex_fire_row(C->qt + (size_t)u * nm, alpha, nm, db);
    for (x = 0; x < C->nnt; x++) {
        int adr = abs(dr - C->ur[C->nt_u[x]]), adc = abs(dc - C->uc[C->nt_u[x]]);
        double *rows = C->qc + (size_t)x * C->n_jam * nm;
        if (adr <= 2 && adc <= 2) {
            double px = (double)((3 - adr) * (3 - adc)) / 81.0;
            size_t mk;
            double *al = alpha + nm; /* second half of the scratch: alpha_in */
            for (mk = 0; mk < nm; mk++) al[mk] = 1.0 - pw9(1.0 - (px + p_t[mk]));
            for (u = 0; u < C->n_jam; u++) ex_fire_row(rows + (size_t)u * nm, al, nm, db);
        } else {
            for (u = 0; u < C->n_jam; u++) ex_fire_row(rows + (size_t)u * nm, alpha, nm, db);
        }
    }
}

/* Returns 0, -1 bad arguments, -2 too many overlapping dispensers that can jam, -3 out of memory / too large. */
SL_EXPORT int sl_exact(
    int length, int width, int m, const int *disp_rc, const unsigned char *cleared, const double *lam_in,
    const unsigned char *blocked, int cycles, int wart, int pop, const double *cst, int max_state_bits,
    int per_step, double *foliage, double *bm_out, double *per_step_out)
{
    int nc = length * width, d, c, i, ncomp = 0, cyc, status = 0, u, r, cc;
    int *parent = NULL, *owner = NULL, *comp_of = NULL, *tb = NULL, *uidx = NULL, *sizes = NULL;
    ex_comp *comps = NULL;
    ex_canopy K;
    double *cg = NULL, *sigma = NULL, *popg = NULL, *grown = NULL, *miss = NULL, *scr = NULL, *qm = NULL, *delta = NULL;
    double roots_chance = cst[0], crms = cst[1], growth = cst[2], p_low = cst[3], p_ring2 = cst[4], p_ring2_air = cst[5];
    int track = per_step || wart || pop;
    size_t scr_n = 0;
    double bm = 0.0;

    memset(&K, 0, sizeof(K));
    if (length <= 0 || width <= 0 || m <= 0 || cycles <= 0 || m > SL_MAX_M) return -1;
    parent = (int *)malloc((size_t)m * sizeof(int));
    owner = (int *)malloc((size_t)nc * sizeof(int));
    comp_of = (int *)malloc((size_t)m * sizeof(int));
    tb = (int *)malloc((size_t)nc * sizeof(int));
    uidx = (int *)malloc((size_t)nc * sizeof(int));
    sizes = (int *)calloc((size_t)m, sizeof(int));
    cg = (double *)calloc((size_t)nc, sizeof(double));
    sigma = (double *)malloc((size_t)nc * sizeof(double));
    popg = (double *)malloc((size_t)nc * sizeof(double));
    grown = (double *)malloc((size_t)nc * sizeof(double));
    miss = (double *)malloc((size_t)nc * sizeof(double));
    K.generated = (double *)calloc((size_t)nc, sizeof(double));
    K.roots = (double *)calloc((size_t)nc, sizeof(double));
    K.waiting = (double *)calloc((size_t)nc, sizeof(double));
    K.can_wait = (double *)malloc((size_t)nc * sizeof(double));
    comps = (ex_comp *)calloc((size_t)m, sizeof(ex_comp));
    delta = (double *)malloc((size_t)nc * sizeof(double));
    qm = (double *)malloc((size_t)nc * sizeof(double));
    if (!parent || !owner || !comp_of || !tb || !uidx || !sizes || !cg || !sigma || !popg || !grown || !miss ||
        !K.generated || !K.roots || !K.waiting || !K.can_wait || !comps || !delta || !qm) { status = -3; goto done; }
    K.length = length; K.width = width; K.wart = wart; K.pop = pop;
    for (i = 0; i < nc; i++) { owner[i] = -1; K.can_wait[i] = blocked[i] ? 0.0 : 1.0; }
    for (d = 0; d < m; d++) {
        parent[d] = d;
        if (disp_rc[2 * d] < 0 || disp_rc[2 * d] >= length || disp_rc[2 * d + 1] < 0 || disp_rc[2 * d + 1] >= width) { status = -1; goto done; }
        if (cleared[d]) K.can_wait[disp_rc[2 * d] * width + disp_rc[2 * d + 1]] = 0.0;
    }
    /* components: dispensers whose unblocked 5x5 windows share a block */
    for (d = 0; d < m; d++) {
        int dr = disp_rc[2 * d], dc = disp_rc[2 * d + 1];
        for (r = dr - 2 > 0 ? dr - 2 : 0; r < (dr + 3 < length ? dr + 3 : length); r++)
            for (cc = dc - 2 > 0 ? dc - 2 : 0; cc < (dc + 3 < width ? dc + 3 : width); cc++) {
                int cell = r * width + cc;
                if (blocked[cell]) continue;
                if (owner[cell] < 0) owner[cell] = d;
                else {
                    int ra = ex_find(parent, owner[cell]), rb = ex_find(parent, d);
                    if (ra != rb) parent[rb] = ra;
                }
            }
    }
    for (d = 0; d < m; d++) comp_of[d] = -1;
    for (d = 0; d < m; d++) { /* components in order of their first dispenser */
        int root = ex_find(parent, d);
        if (comp_of[root] < 0) comp_of[root] = ncomp++;
        sizes[comp_of[root]]++;
    }
    for (c = 0; c < ncomp; c++) {
        comps[c].disp = (int *)malloc((size_t)sizes[c] * sizeof(int));
        if (!comps[c].disp) { status = -3; goto done; }
    }
    for (d = 0; d < m; d++) { ex_comp *C = &comps[comp_of[ex_find(parent, d)]]; C->disp[C->nd++] = d; }

    for (c = 0; c < ncomp; c++) {
        ex_comp *C = &comps[c];
        int jam_bits = 0, nnt;
        size_t cells_nm, total;
        for (i = 0; i < nc; i++) { uidx[i] = -1; tb[i] = -1; }
        C->nu = 0;
        for (i = 0; i < C->nd; i++) { /* mark the windows */
            int dr = disp_rc[2 * C->disp[i]], dc = disp_rc[2 * C->disp[i] + 1];
            for (r = dr - 2 > 0 ? dr - 2 : 0; r < (dr + 3 < length ? dr + 3 : length); r++)
                for (cc = dc - 2 > 0 ? dc - 2 : 0; cc < (dc + 3 < width ? dc + 3 : width); cc++)
                    if (!blocked[r * width + cc]) uidx[r * width + cc] = 0;
        }
        for (i = 0; i < nc; i++) if (uidx[i] == 0) C->nu++;
        C->ur = (int *)malloc((size_t)C->nu * sizeof(int));
        C->uc = (int *)malloc((size_t)C->nu * sizeof(int));
        C->t_u = (int *)malloc((size_t)(C->nd + 1) * sizeof(int));
        C->nt_u = (int *)malloc((size_t)(C->nu + 1) * sizeof(int));
        C->cl_bit = (int *)malloc((size_t)(C->nd + 1) * sizeof(int));
        C->cl_dr = (int *)malloc((size_t)(C->nd + 1) * sizeof(int));
        C->cl_dc = (int *)malloc((size_t)(C->nd + 1) * sizeof(int));
        C->cl_own = (int *)malloc((size_t)(C->nd + 1) * sizeof(int));
        C->cl_u = (int *)malloc((size_t)(C->nd + 1) * sizeof(int));
        C->cl_lam = (double *)malloc((size_t)(C->nd + 1) * sizeof(double));
        C->cl_items = (double *)calloc((size_t)(C->nd + 1), sizeof(double));
        C->qmarg = (double *)malloc((size_t)(C->nu + 1) * sizeof(double));
        C->dbit = (int *)malloc((size_t)(C->nd + 1) * sizeof(int));
        if (!C->ur || !C->uc || !C->t_u || !C->nt_u || !C->cl_bit || !C->cl_dr || !C->cl_dc || !C->cl_own || !C->cl_u ||
            !C->cl_lam || !C->cl_items || !C->qmarg || !C->dbit) { status = -3; goto done; }
        u = 0;
        for (i = 0; i < nc; i++) if (uidx[i] == 0) { uidx[i] = u; C->ur[u] = i / width; C->uc[u] = i % width; u++; }
        C->k = 0;
        for (i = 0; i < C->nd; i++) { /* unique targets, in dispenser order */
            int cell = disp_rc[2 * C->disp[i]] * width + disp_rc[2 * C->disp[i] + 1];
            if (tb[cell] < 0) { tb[cell] = C->k; C->t_u[C->k++] = uidx[cell]; }
        }
        for (i = 0; i < C->nd; i++) C->dbit[i] = tb[disp_rc[2 * C->disp[i]] * width + disp_rc[2 * C->disp[i] + 1]];
        nnt = 0;
        for (u = 0; u < C->nu; u++) if (tb[C->ur[u] * width + C->uc[u]] < 0) C->nt_u[nnt++] = u;
        C->nnt = nnt;
        for (i = 0; i < C->nd; i++) {
            int dd = C->disp[i], dr = disp_rc[2 * dd], dc = disp_rc[2 * dd + 1];
            if (cleared[dd]) {
                double lam = lam_in[dd];
                int can_jam = lam > 0.0 || wart;
                int n = C->n_cleared++;
                C->cl_bit[n] = 1 << tb[dr * width + dc]; C->cl_lam[n] = lam; C->cl_dr[n] = dr; C->cl_dc[n] = dc;
                C->cl_u[n] = uidx[dr * width + dc];
                C->cl_own[n] = can_jam ? 1 << jam_bits : 0;
                jam_bits += can_jam;
            }
        }
        if (jam_bits && C->k + jam_bits > max_state_bits) { status = -2; goto done; }
        if (C->k + jam_bits > 28) { status = -3; goto done; }
        C->n_jam = 1 << jam_bits;
        C->n_mask = (size_t)1 << C->k;
        cells_nm = C->n_mask * (size_t)C->n_jam;
        total = cells_nm * (size_t)(1 + nnt);
        if (total > ((size_t)1 << 29)) { status = -3; goto done; } /* 4 GiB of doubles */
        C->qt = (double *)malloc(cells_nm * sizeof(double));
        C->qc = (double *)malloc((total - cells_nm + 1) * sizeof(double));
        if (!C->qt || !C->qc) { status = -3; goto done; }
        for (i = 0; i < C->n_jam; i++) { size_t mk; for (mk = 0; mk < C->n_mask; mk++) C->qt[(size_t)i * C->n_mask + mk] = i == 0 ? 1.0 : 0.0; }
        for (i = 0; i < nnt; i++) {
            int j2;
            for (j2 = 0; j2 < C->n_jam; j2++) {
                size_t mk;
                double *row = C->qc + ((size_t)i * C->n_jam + j2) * C->n_mask;
                for (mk = 0; mk < C->n_mask; mk++) row[mk] = j2 == 0 ? 1.0 : 0.0;
            }
        }
        for (u = 0; u < C->nu; u++) C->qmarg[u] = 1.0;
        if ((size_t)C->nu > scr_n) scr_n = (size_t)C->nu;
        if (C->n_mask > scr_n) scr_n = C->n_mask;
    }
    {
        size_t need = 0;
        for (c = 0; c < ncomp; c++) if (comps[c].n_mask * 2 > need) need = comps[c].n_mask * 2;
        if (scr_n > need) need = scr_n;
        scr = (double *)malloc((need + 8) * sizeof(double));
        if (!scr) { status = -3; goto done; }
    }
    {
        double *p_t = (double *)malloc((scr_n + 8) * sizeof(double));
        double *disp_bm = (double *)calloc((size_t)m, sizeof(double));
        if (!p_t || !disp_bm) { free(p_t); free(disp_bm); status = -3; goto done; }
        memset(foliage, 0, (size_t)nc * sizeof(double));
        if (per_step) memset(per_step_out, 0, (size_t)m * (size_t)cycles * (size_t)nc * sizeof(double));
        for (cyc = 0; cyc < cycles; cyc++) {
            for (c = 0; c < ncomp; c++) {
                ex_comp *C = &comps[c];
                for (i = 0; i < C->nd; i++) {
                    int dd = C->disp[i];
                    double step_bm;
                    ex_step(C, disp_rc[2 * dd], disp_rc[2 * dd + 1], C->dbit[i], p_t, scr, &step_bm);
                    disp_bm[dd] += step_bm;
                    bm += step_bm;
                    if (track) {
                        ex_marginals(C, qm);
                        for (u = 0; u < C->nu; u++) {
                            double dl = C->qmarg[u] - qm[u];
                            int cell = C->ur[u] * width + C->uc[u];
                            if (per_step) per_step_out[((size_t)dd * (size_t)cycles + (size_t)cyc) * (size_t)nc + (size_t)cell] = dl;
                            if (wart || pop) {
                                K.generated[cell] += dl;
                                K.roots[cell] += roots_chance * dl;
                                K.waiting[cell] += crms * dl * K.can_wait[cell];
                            }
                            C->qmarg[u] = qm[u];
                        }
                    }
                }
            }
            if (cyc < cycles - 1) {
                memset(cg, 0, (size_t)nc * sizeof(double));
                for (c = 0; c < ncomp; c++) ex_clear(&comps[c], length, width, cg, track);
                if (wart || pop) {
                    int y;
                    for (d = 0; d < m; d++) if (cleared[d]) K.roots[disp_rc[2 * d] * width + disp_rc[2 * d + 1]] = 0.0;
                    for (i = 0; i < nc; i++) {
                        grown[i] = growth * K.waiting[i];
                        K.waiting[i] -= grown[i];
                        grown[i] += cg[i];
                        sigma[i] = 1.0;
                        miss[i] = 1.0;
                    }
                    for (y = 0; y < nc; y++) {
                        int yr = y / width, yc = y % width, dr, dc;
                        for (dr = -2; dr <= 2; dr++)
                            for (dc = -2; dc <= 2; dc++) {
                                int zr = yr - dr, zc = yc - dc, ring = abs(dr) > abs(dc) ? abs(dr) : abs(dc);
                                double g;
                                if (!ring || zr < 0 || zr >= length || zc < 0 || zc >= width) continue;
                                g = grown[zr * width + zc];
                                if (pop) miss[y] *= 1.0 - g * (ring == 1 ? p_low : (wart ? p_ring2_air : p_low));
                                if (wart && ring == 2) sigma[y] *= 1.0 - g * p_ring2;
                            }
                    }
                    for (i = 0; i < nc; i++) popg[i] = 1.0 - miss[i];
                    for (c = 0; c < ncomp; c++) ex_apply_canopies(&comps[c], &K, sigma, popg, NULL, scr);
                }
            }
        }
        for (c = 0; c < ncomp; c++) {
            ex_comp *C = &comps[c];
            if (wart || pop) {
                for (u = 0; u < C->nu; u++) foliage[C->ur[u] * width + C->uc[u]] = K.generated[C->ur[u] * width + C->uc[u]];
                continue;
            }
            for (i = 0; i < C->k; i++) {
                double s = 0.0;
                int jj;
                for (jj = 0; jj < C->n_jam; jj++) s += C->qt[(size_t)jj * C->n_mask + ((size_t)1 << i)];
                foliage[C->ur[C->t_u[i]] * width + C->uc[C->t_u[i]]] = 1.0 - s;
            }
            for (i = 0; i < C->nnt; i++) {
                double s = 0.0;
                int jj;
                for (jj = 0; jj < C->n_jam; jj++) s += C->qc[((size_t)i * C->n_jam + jj) * C->n_mask];
                foliage[C->ur[C->nt_u[i]] * width + C->uc[C->nt_u[i]]] = 1.0 - s;
            }
            for (i = 0; i < C->n_cleared; i++)
                foliage[C->cl_dr[i] * width + C->cl_dc[i]] = C->cl_items[i] + ex_occupied_unjammed(C, C->cl_bit[i], C->cl_own[i]);
        }
        bm_out[0] = bm;
        for (d = 0; d < m; d++) bm_out[1 + d] = disp_bm[d];
        free(p_t);
        free(disp_bm);
    }
done:
    if (comps) for (c = 0; c < m; c++) ex_free(&comps[c]);
    free(parent); free(owner); free(comp_of); free(tb); free(uidx); free(sizes); free(cg); free(sigma); free(popg);
    free(grown); free(miss); free(K.generated); free(K.roots); free(K.waiting); free(K.can_wait); free(comps);
    free(delta); free(qm); free(scr);
    return status;
}
