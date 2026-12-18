# Where optimisation time goes (Kirkwood, Crimson)

**Settings (all runs):** 5x5 platform, Kirkwood, Crimson, 3 cycles, 5 dispensers, 2 blocked blocks (2,2) and (0,4), no pins, wart occlusion and root popping on (defaults), 3D wart-block Net BM check on, wb per fungus 1,000,000, blast chamber efficiency 1.0, native C kernel built (`native.available()` True), 6-core machine.
Net BM minimum 1.0 (the default) unless "off". BnB: `optimise_bnb(workers=1)` under cProfile, search run to completion unless capped. Annealing: `start_optimisation(seed=1, max_iterations=20000, restarts=1, solver_type="kirkwood")`. "Cleared" = include-cleared search on. Capped runs stop at 150 s; their shares are for that 150 s window only. Fallback = `STEMLIGHT_NO_NATIVE=1` (NumPy engines).

Time is cProfile own-time (tottime), assigned to a category by walking up the call graph; C time shows up in the wrapper that calls it (`native.score_sets_y1` = scoring all firing orders, `native.eval_order_y1` = evaluating one order, `native.wart_blocks_3d` = 3D wart check). cProfile inflates Python-heavy parts, so profiled totals exceed real time (unprofiled single-worker: BnB 17.8 s vs 21.0 s profiled; SA 3.7 s vs 5.1 s with Net BM 1.0, 1.1 s vs 1.7 s off).

## Native kernel (current build), seconds (share)

| Scenario | Total | Firing-order scoring | 3D wart check | Bounds/pruning | Move gen | Subset enum | Python glue | Bookkeeping/other |
|---|---|---|---|---|---|---|---|---|
| BnB, Net BM 1.0 | 21.0 s (full, 16,897 subsets) | 14.7 (70%) | 0.01 (0%) | 3.7 (18%) | - | 0.15 (1%) | 0.8 (4%) | 1.6 (8%) |
| BnB, Net BM off (extra) | 20.1 s | 14.3 (71%) | 0.0 | 3.6 (18%) | - | 0.16 (1%) | 0.8 (4%) | 1.3 (7%) |
| BnB + cleared, Net BM 1.0 | 150 s (capped, 3,282 subsets) | 95.8 (64%) | 0.03 (0%) | 37.9 (25%) | - | 0.7 (0.5%) | 5.5 (4%) | 10.1 (7%) |
| SA, Net BM 1.0, 20k steps | 5.1 s | 1.1 (21%) | 2.6 (52%) | - | 0.6 (12%) | - | 0.25 (5%) | 0.5 (10%) |
| SA, Net BM off, 20k steps | 1.7 s | 0.8 (44%) | - | - | 0.5 (28%) | - | 0.1 (7%) | 0.4 (21%) |

## NumPy fallback (STEMLIGHT_NO_NATIVE=1), seconds (share)

| Scenario | Total | Firing-order scoring | 3D wart check | Bounds/pruning | Other |
|---|---|---|---|---|---|
| BnB, Net BM 1.0 | 129.0 s (full) | 123.8 (96%) | 0.04 | 3.7 (3%) | 1.3 (1%) |
| BnB, Net BM off (extra) | 129.9 s | 124.8 (96%) | - | 3.7 (3%) | 1.2 |
| BnB + cleared | 150 s (capped, only 479 subsets) | 143.0 (95%) | 0.13 | 5.3 (4%) | 1.6 (1%) |
| SA, Net BM 1.0 | 73.2 s | 53.3 (73%) | 17.3 (24%) | - | 2.6 (3%) |
| SA, Net BM off | 50.3 s | 48.7 (97%) | - | - | 1.7 (3%) |

Native vs NumPy (profiled): BnB 6.1x, BnB cleared 6.9x subsets per second (3,282 vs 479 in 150 s), SA with Net BM 14x, SA without 28x.

## Wall time with all cores (default workers)

BnB Net BM 1.0: 5.2 s. BnB with cleared search: 145 s (completed, 16,897 subsets; the same job single-process would take roughly 13 minutes, extrapolated). Both found the same optimum as the single-process runs (2.105 and 2.452 fungi).

## Reading

With the native kernel, Branch-and-Bound is still dominated by scoring every firing order of each candidate set (64-70%), then by the bounds and prune checks (18-25%, growing with the cleared search); the exact per-order rescoring, the 3D wart check and subset enumeration are each around 1% or less, because the exact check only runs on the few orders that beat the incumbent. Annealing is different: with a Net BM minimum on, the 3D wart-block check is now the biggest single part (about half the time), ahead of scoring (about a fifth), and with the minimum off the time is spread across scoring, move generation and Python overhead. The kernel took scoring from 96% of the NumPy-only run to 64-70% of a run that is 6-7x shorter (14-28x for annealing). The y+1 hat/canopy step is inside the kernel and can't be separated here. Next to optimise: the per-set scoring kernel itself (fewer orders scored per set, or a cheaper last cycle), then the bound computations for cleared search (`fast_1box_tail_tight`, `y1_decay_blocks`), and for annealing a faster 3D wart check (the 2.3x speedup is done; it still costs about 130 microseconds per step) plus trimming per-step Python overhead (Dispenser rebuilds, thread-count lookup via `os.cpu_count` on every kernel call, which alone is about 2-3% of BnB).
