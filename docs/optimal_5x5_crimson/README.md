# Optimal dispenser layouts, 5x5 Crimson, 1-10 dispensers, 1-5 cycles

Every fungi and net bone meal number here is computed with **Exact Tracking** (solver `exact`), not Kirkwood.

## Files

- `optimal_layouts_5x5_crimson.png` (200 dpi) / `.svg`: main figure, the layout with the most Exact-scored fungi for each dispenser count (rows) and cycle count (columns), no Net BM minimum.
- `optimal_layouts_5x5_crimson_self_sustaining.png` / `.svg`: the same grid, but for each cell the layout with the most Exact fungi among layouts that are self-sustaining (Exact net bone meal >= 0).
- `optimal_score_vs_dispensers.png` / `.svg`: the main figure's fungi against dispenser count, one line per cycle count.
- `optimal_layouts.csv`: main figure data. Exact columns first, then the Kirkwood optimum for comparison (its layout, its Kirkwood score and net BM, and that layout scored by Exact), and the Exact gain over the Kirkwood layout. 9-digit precision.
- `optimal_layouts_self_sustaining.csv`: second figure data.

Cells are `(row;col)`, 0-based from the top-left, listed in firing order.

## Settings

App defaults except where stated: 5x5 Crimson, no blocked blocks, no cleared dispensers, no locks, y+1 wart occlusion ON, root popping ON, unlimited post-round growth, default foliage collection. The net bone meal uses blast chamber efficiency **65 %**, and is the app's own number (`calc_net_bm`, which equals the Net Bone Meal row: wart blocks / (137/17) minus `bm_total`). Self-sustaining means net bone meal >= 0 (green in the app).

Objective of the main figure: maximise Crimson fungi, no Min Net BM, so the layouts do not depend on blast chamber efficiency. Only the net bone meal and the green/red outline do.

## Main figure: what is proven

- **1 to 5 dispensers (25 cells): proven optimal under Exact Tracking**, by Exact Branch-and-Bound (single core, 590 s in total).
- **6 to 10 dispensers (25 cells): best found, not proven.** An Exact proof is too slow there. Each cell started from the Kirkwood optimum (proven for 6-7, annealed for 8-10) and the layouts of the other cycle counts, and was improved under Exact scoring by climbing to a fixed point of every single-dispenser relocation, every firing-order swap and every two-dispenser relocation, followed by many random kicks of 2-4 dispensers, each re-climbed. A second 110 s per cell pass for 8-10 dispensers improved nothing. Under Exact the search never found a better layout than the Kirkwood one in any of these 25 cells.
- Cells where the Exact layout differs from the Kirkwood one (all with 4-5 dispensers):
  - **5 dispensers, 3 cycles**: the Exact optimum has 2.308486322 fungi (net BM -0.5342 at 65 %); the Kirkwood optimum scores 2.308246504 under Exact, so it is worse by 0.000239819 fungi. Same cells, different firing order.
  - 4 dispensers (3, 4, 5 cycles) and 5 dispensers (2, 4, 5 cycles): the Exact and Kirkwood layouts use the same cells in a different firing order and have the identical Exact value to double-precision rounding (difference below 1e-15). The figure shows the order Exact Branch-and-Bound returned.
- 20 of the 50 main-figure layouts are self-sustaining at 65 %: every 1 to 3 dispenser layout, 4 dispensers at 1 and 5 cycles, and 5, 6, 7 dispensers at 1 cycle. Scoring by Exact instead of Kirkwood did not change any cell's green/red status. At 100 % efficiency every layout is self-sustaining.

## Self-sustaining figure

For each cell: the highest Exact fungi among layouts with Exact net bone meal >= 0 at 65 % efficiency. The app's own Min Net BM constraint is exactly this: a layout is accepted when its net bone meal (`calc_net_bm`, 3D wart blocks) is >= the threshold, so it was set to **0.0**. Note the slider default is 1.0, which asks for net bone meal >= 1.

Method: Branch-and-Bound with `min_net_bm = 0` (65 % efficiency) under Kirkwood for 1-6 dispensers and 7 dispensers at 1 and 2 cycles, then everything re-scored by Exact and its constraint re-checked under Exact (only candidates with Exact net bone meal >= 0 are kept). For 1-5 dispensers also Exact Branch-and-Bound with the constraint (644 s). For 6-10 dispensers an Exact-scored climb with random kicks (fungi minus 5 times the net bone meal deficit as the walk score; every layout visited that was self-sustaining under Exact was recorded). Kirkwood Branch-and-Bound with the constraint was stopped after 7 dispensers 2 cycles (about 25 min of the 7-dispenser run), so 7 dispensers 3-5 cycles are search-only.

- **1 to 5 dispensers: proven optimal under Exact** for the constraint (25 cells).
- **6 to 10 dispensers: best found (Exact), not proven.**
- 44 of 50 cells have a self-sustaining layout. **Six cells found none** (dashed grey tile, faint layout and the best net bone meal seen): 8 disp. 5 cycles (-0.2870), 9 disp. 4 cycles (-0.3150), 9 disp. 5 cycles (-0.6980), 10 disp. 3, 4, 5 cycles (-0.2449, -0.7770, -1.2207). These are "not found, not proven": the search maximised net bone meal as well as fungi.
- 20 cells have the same Exact fungi as the main figure (the unconstrained optimum is already self-sustaining); the amber note marks them. In the other 24 cells the self-sustaining layout has fewer fungi, by 0.004 (8 disp. 1 cycle) up to 0.311 (8 disp. 4 cycles); the full list is in the CSV (`unconstrained_exact_fungi`).
- The cost of self-sustaining shrinks with fewer cycles and more spread layouts; from 6 dispensers up the self-sustaining optimum has a cross or plus shape that packs dispensers in the middle.
- The margin is thin in many cells (net bone meal within 0.01 of zero in 11 of them), so the verdict depends on the model: it was checked under Exact only.

## Branch-and-Bound vs Brute Force, Kirkwood vs Exact vs Light (from the first version)

Kirkwood Branch-and-Bound agreed with Kirkwood Brute Force in all 25 cells with 1 to 5 dispensers (value difference at most 1e-12, same geometry); Kirkwood vs Exact is described above (only 5 dispensers 3 cycles differs in value); Light picks different cells than Kirkwood at 4 dispensers 5 cycles and 6 dispensers 1-3 cycles and loses up to 0.0156 fungi under Kirkwood (6 dispensers 2 cycles). Kirkwood Branch-and-Bound proved 1-7 dispensers in 3035 s on 5 worker processes (the 8-10 dispenser Kirkwood layouts were annealed).

## 4 dispensers, 4 cycles: corner layout vs diamond

Exact, wart occlusion and root popping on, 65 %:

| Layout | Exact fungi | Exact net BM |
|---|---|---|
| (0;0) (0;3) (3;1) (3;4), corner-like, unconstrained optimum | 2.2034318719 | -0.6043 |
| (2;3) (2;0) (0;2) (4;2), diamond | 2.1913753768 | +0.2834 |

The corner layout has 0.0120564951 more fungi and wins in every combination of model (Light, Kirkwood, Exact) and wart occlusion / root popping on or off. The diamond wins when: (a) **Min Net BM is set to 0 or a small positive value** at 65 % blast chamber efficiency (the diamond is the proven Exact optimum for net bone meal >= 0; with Min Net BM = 1.0 the optimum is the straight line (3;2) (2;2) (1;2) (0;2) at 2.0152 under Kirkwood, and with 2.0 nothing qualifies); at 100 % efficiency the corner layout is already self-sustaining and wins even with a Min Net BM of 2.0; or (b) **"Include cleared in search" is on**: Kirkwood Branch-and-Bound then picks the diamond cells with all four dispensers cleared, (0;2) (2;4) (4;2) (2;0), at 2.9386 fungi, a different model (cleared dispensers) from the one in the figures.

## Runtimes

Exact Branch-and-Bound 1-5 dispensers 590 s (one core); Exact-constrained Branch-and-Bound 644 s; Kirkwood-constrained Branch-and-Bound 1497 s (4 workers, shared with other jobs); Exact local search roughly 45-110 s per cell for 6-10 dispensers on 2 processes, about 45 minutes for the main figure and 25 for the self-sustaining one.
