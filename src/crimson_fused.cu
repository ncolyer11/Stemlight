// One crimson layout per thread: the layout's whole foliage grid lives in the thread's own memory
// and every firing of every cycle is done there, so the GPU only reads the dispenser positions
// and writes two numbers per layout. The maths is the same as _crimson_foliage_grid.
//
// Compile-time settings (passed as -D options): REAL (float or double), PL and PW (the padded
// grid's rows and columns, platform size + 4), FOLIAGE_PER_BM.
// CPU_TEST builds it as plain C so the same code can be checked without a GPU.

#ifdef CPU_TEST
#define DEVICE
#define GLOBAL
#else
#define DEVICE __device__
#define GLOBAL __global__
#endif

#define PAD 2
#define WIN 5

DEVICE static void eval_layout(const int* rows, const int* cols, const unsigned char* cleared,
                               int num_disps, int cycles, const unsigned char* allowed,
                               const REAL* sel, REAL* out_fung, REAL* out_bm) {
    REAL grid[PL * PW];
    for (int k = 0; k < PL * PW; k++) grid[k] = 0;

    REAL bm_for_prod = 0;
    for (int cycle = 0; cycle < cycles; cycle++) {
        for (int m = 0; m < num_disps; m++) {
            int r = rows[m] + PAD, c = cols[m] + PAD;
            REAL disp_chance = 1 - grid[r * PW + c];
            bm_for_prod += disp_chance;

            for (int i = 0; i < WIN; i++) {
                for (int j = 0; j < WIN; j++) {
                    int idx = (r - PAD + i) * PW + (c - PAD + j);
                    REAL window_sel = sel[i * WIN + j] * (REAL)allowed[idx];
                    // Don't double multiply the air chance above a selected dispenser
                    REAL new_foliage = (i == PAD && j == PAD) ? window_sel : window_sel * disp_chance;
                    grid[idx] += (1 - grid[idx]) * new_foliage;
                }
            }
        }
        // Replicate triggering pistons to clear foliage on top of selected dispensers
        for (int m = 0; m < num_disps; m++) {
            if (cleared[m]) grid[(rows[m] + PAD) * PW + cols[m] + PAD] = 0;
        }
    }

    REAL total = 0;
    for (int k = 0; k < PL * PW; k++) total += grid[k];  // padding stays 0
    *out_fung = total / 9;
    *out_bm = bm_for_prod - ((REAL)8 / 9 * total) / (REAL)FOLIAGE_PER_BM;
}

#ifdef CPU_TEST
void run_all(const int* rows, const int* cols, const unsigned char* cleared, int batch,
             int num_disps, int cycles, const unsigned char* allowed, const REAL* sel,
             REAL* out_fung, REAL* out_bm) {
    for (int b = 0; b < batch; b++)
        eval_layout(rows + b * num_disps, cols + b * num_disps, cleared + b * num_disps, num_disps,
                    cycles, allowed, sel, out_fung + b, out_bm + b);
}
#else
extern "C" GLOBAL void crimson_fused(const int* rows, const int* cols, const unsigned char* cleared,
                                     int batch, int num_disps, int cycles,
                                     const unsigned char* allowed, const REAL* sel,
                                     REAL* out_fung, REAL* out_bm) {
    int b = blockIdx.x * blockDim.x + threadIdx.x;
    if (b >= batch) return;
    eval_layout(rows + b * num_disps, cols + b * num_disps, cleared + b * num_disps, num_disps,
                cycles, allowed, sel, out_fung + b, out_bm + b);
}
#endif
