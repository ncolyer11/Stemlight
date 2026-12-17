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

#define SL_ABI 2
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
    int *cell;
    unsigned char *clr;
    int n, m;
    void *mem;
} sl_ws;

static int ws_alloc(sl_ws *W, int n, int m) {
    size_t nd = (size_t)n * 13 + (size_t)m * (size_t)n + (size_t)m + (size_t)n;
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
    W->cell = (int *)d;
    W->clr = (unsigned char *)(W->cell + m);
    W->n = n;
    W->m = m;
    return 0;
}

static void ws_free(sl_ws *W) { free(W->mem); W->mem = NULL; }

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
            for (x = 0; x < n; x++) {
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

/* [P1 sec. 10.3] clear the dispenser at firing position d after a cycle (batch_orders_y1._clear_slot) */
static void clear_slot(const sl_plat *P, const sl_opts *O, sl_ws *W, int d, int hats_on) {
    int n = P->n, m = W->m, td = W->cell[d], x, e;
    double lam = P->cleared_growth[td], a_k = W->a[d], qtd = W->q[td];
    double occupied = fmax2(0.0, a_k - qtd);
    double new_a = qtd + (1.0 - lam) * occupied;
    (void)O;
    if (P->kirkwood) {
        double *own = W->p + (size_t)d * n, *q = W->q;
        for (x = 0; x < n; x++) {
            double unj = fmin2(fmax2(a_k * q[x], own[x]), q[x]);
            own[x] = fmax2(0.0, fmin2(own[x] + (1.0 - lam) * (unj - own[x]), fmin2(q[x], new_a)));
        }
        own[td] = new_a;
        for (e = 0; e < m; e++)
            if (e != d) W->p[(size_t)e * n + td] = own[W->cell[e]];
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
        }
    }
    if (P->kirkwood)
        for (k = 0; k < m; k++) W->p[(size_t)k * n + W->cell[k]] = q[W->cell[k]];
}

/* One firing order of one layout. cell[h] / clr[h]: the block and cleared flag of the dispenser firing h-th.
 * res = {fungi, raw bone meal, compost}; grid (n doubles or NULL) = fungi expected on each block. */
static int eval_one(const sl_plat *P, const sl_opts *O, sl_ws *W, double *res, double *grid) {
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
        for (h = 0; h < m; h++) fire(P, W, h, last, &bm);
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
                    for (d = 0; d < m; d++) if (W->clr[d]) clear_slot(P, O, W, d, hats_on);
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
    rc = eval_one(P, O, &W, res, grid);
    ws_free(&W);
    return rc;
}

typedef struct {
    const sl_plat *P; const sl_opts *O;
    int m, nsets, nord, nthreads, tid, err;
    const int *cells, *orders;
    const unsigned char *clr;
    double *of, *ob, *oc;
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
        eval_one(J->P, J->O, &W, res, NULL);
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
                            int nthreads) {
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
        jobs[t].orders = orders; jobs[t].clr = clr; jobs[t].of = of; jobs[t].ob = ob; jobs[t].oc = oc;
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
typedef double sl_v2 __attribute__((vector_size(16), aligned(8), may_alias));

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
