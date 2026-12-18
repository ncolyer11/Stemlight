# Two-cycle row tail and Kirkwood set bounds in the C kernel

Request: implement `prop:two_cycle_tail` and a batched Kirkwood Stage-1 set bound (`tight_y1_bounds_and_por.tex`) in the
kernel, keep only what is measurably faster. Result: **the Kirkwood set bound is kept, the two-cycle row tail is dropped.**

Setup: Pairs + Kirkwood or Light, Crimson, 3 cycles, wart occlusion and root popping on unless stated, one Branch-and-Bound
worker (`workers=1`), native threads at their default, median of 3 repeats (min in brackets), same optimum and same
layout before and after in every row. Machine: 6 cores, another job was using about 1.2 cores in the background, so the
multi-process numbers are noisy (short runs are mostly process start-up) and the single-worker numbers are the ones to trust.

## 1. Batched Kirkwood set bound (`sl_kirkwood_set_bounds`) - kept

Per uncleared set: Stage 1 of `_KirkwoodGridEngine.fast_1box_tail_tight` over the whole set (prefix 0: `q_mul` / `q_sub`,
`Q^U` from `P_end^L`, the pair rows' contraction, `m9` products), the same cycle boundary as `cycle_boundary` / `_y1_pairs`
(hat chances, walls, roots), and on top what Light's kernel bound already had: conservation of the foliage on a block
(`G_{<=c}`), `W_c^{mid,U}`, `g_c^L > 0` (so `sigma^U < 1` and the roots decay), the lifted `Q_pop^L`, and Abel summation
of the cycles. The Light subset DP and the `Q_start (1 - Phi)` terms are Light-only and are not used. The static case
(no wart / root options) is the plain `(1 - Q^L) / 9` after Stage 1 and matches the NumPy `run_1box_ub` to 1e-15.
Wired in `bnb._with_set_bounds` next to the Light one (same `_BoundGate`, same 1e-12 prune slack, uncleared sets,
no Net BM pruner); with `STEMLIGHT_NO_NATIVE=1` the old per-set path runs.

| Board, M | Options on: before | after | speedup | Options off: before | after | speedup |
|---|---:|---:|---:|---:|---:|---:|
| 6x6, 4 | 1.78 s | 1.15 s | 1.55x | 1.18 s | 0.23 s | 5.2x |
| 7x7, 4 | 6.57 s | 3.72 s (min 2.70) | 1.8x (2.4x min) | 4.44 s | 0.56 s | 8.0x |
| 8x8, 4 | 26.1 s | 5.64 s | 4.6x | 12.4 s | 1.70 s | 7.3x |
| 9x4, 4 | 3.66 s | 2.49 s | 1.47x | 2.25 s | 0.69 s | 3.3x |
| 5x5, 4 | 0.35 s | 0.34 s | 1.03x | 0.26 s | 0.20 s | 1.28x |
| 4x4, 5 | 0.32 s | 0.28 s | 1.15x | 0.21 s | 0.18 s | 1.15x |
| 5x5, 5 | 4.56 s | 4.54 s | 1.01x | 2.82 s | 2.79 s | 1.01x |
| 6x6, 5 | 36.4 s | 35.0 s | 1.04x | 19.2 s | 11.5 s | 1.67x |

With the default process pool the same runs are 1.4x (6x6, M4), 1.1-1.2x (7x7, 6x6 M5), 1.4x (9x4) and 1.2x (9x9, M4); the pool
already prunes harder from its seeded incumbent and a 2-3 s run is mostly start-up. Where the board is crowded (5x5 at 5
dispensers) the bound prunes next to nothing (the old Stage-1 bound ruled out 0.5% of the sets against the final optimum) and the
`_BoundGate` keeps its cost small, so nothing is lost there. How tight it is, against the best order's exact score on random
sets: mean gap 0.34-0.7 fungi with the options (Light's kernel bound: about 0.11), because Kirkwood has no per-block subset DP
(the pair box only knows the state at the start of the cycle). A DP for the correlated model would be the next step.

Estimator: the Kirkwood Branch-and-Bound time estimate is multiplied by an interpolated 1 / speedup of the table above
(`KIRKWOOD_BOUND_KEPT`, `KIRKWOOD_BOUND_KEPT_STATIC` in `estimates.py`, by crowding, 1 from 20%); no other table changed.

### Verification

- Dominance (bound >= best exact order of the set, tolerance 1e-12): 4,500 random sets over 4x4 to 7x7, 2x8, 3x6, 7x3, blocked
  blocks, M = 1..5, K = 1..5, every wart / root combination, post-round growth 0 and 2, and no options: **0 violations**;
  plus 72 sets with 6 and 7 dispensers (5x5 to 9x4, K 2-4): 0 violations. Smallest gap -4e-16 (rounding, a bound that is exact).
- Mutation: Q^L raised by 1e-6 (flag 32): caught on 151-162 of 1,500 sets per seed (the tight ones, m = 1 and K = 1);
  W^{mid,U} halved (flag 4): 88-116 of ~700; g^L doubled (flag 16) is rarely caught on Kirkwood (1-7 of ~700).
- Branch-and-Bound equals Brute Force (value and every alternate layout) on 4x4, M = 4, K = 3, options on and off, with the
  gate forced on for every set; Light and Kirkwood, wart / root on and off, are also covered by the existing
  `test_scoring_every_order_at_once...`, `test_bnb_matches_brute_force` and the Light set bound tests.
- `STEMLIGHT_NO_NATIVE=1` against the kernel: the same layouts, values equal to the last bit or two (1e-16).
- Light's kernel set bound is bit-identical to before (40 sets x 12 configurations compared).

## 2. Two-cycle row tail at c = K - 3 - dropped

Implemented in the kernel as asked: in `eval_one`, after the boundary of cycle K - 3 (K >= 3, uncleared sets, a finite floor),
a bound on the row's fungi from its exact state (Q, waiting fungi, standing roots, and for Kirkwood the exact pair rows)
over the last two cycles: the set bound's machinery (Light: subset DP; Kirkwood: pair box; then conservation with the
accumulators restarted from the exact state, popped roots, Abel), added to the fungi of the cycles already done; skip both
cycles when it is under the floor less 1e-9 + 1e-12 relative. It was sound (0 violations on 5,952 (set, order) rows, 6 board / K
shapes, all four option combinations, Light and Kirkwood, mean gap 0.0003-0.016 fungi, so it is tight) but
**slower everywhere**: the bound costs about as much as the two cycles it can skip.

| Case (one worker, options on) | without | with | |
|---|---:|---:|---:|
| Light 5x5, M5, K3 | 1.05 s | 4.13 s | 0.25x |
| Light 4x4, M5, K3 | 0.12 s | 0.68 s | 0.18x |
| Light 6x6, M4, K3 | 0.18 s | 0.18 s | 1.00x (sets are pruned before any row) |
| Kirkwood 5x5, M5, K3 | 3.86 s | 7.34 s | 0.53x |
| Kirkwood 4x4, M5, K3 | 0.24 s | 0.45 s | 0.53x |
| Kirkwood 6x6, M4, K3 | 1.08 s | 1.55 s | 0.70x |
| Kirkwood 7x7, M4, K3 | 2.54 s | 3.93 s | 0.65x |

Same story as `last_cycle_bound` on Light (5-10% slower for one cycle): an exact Light cycle is `m` window updates, the
bound needs the hats (`n` x 24 per call, four calls a cycle), the DP or the pair rows and the conservation, and Kirkwood's
exact cycle is already SSE-vectorised. The paper's 1.0368x total ratio is for the NumPy path, where a cycle is far dearer
than the bound. Removed from the code (the `tail2` option field, the workspace and the restart terms of the conservation).
Kept in the notes only: the restart needs `Q_{K-2,start}` in place of 1, `R_in` in place of 0 and `W_pre 0.6^c` in
`W^{mid,U}` for the conservation identities, or the bound is unsound (found by the first dominance run).

## ABI

`SL_ABI` 5 -> 6 (new export `sl_kirkwood_set_bounds`; `sl_light_set_bounds` unchanged; `sl_opts` / `sl_plat` unchanged). The
loader still refuses a library whose `sl_abi()` differs. Rebuild with `python -m src.model.native.build`.
