# Optimal dispenser layouts, 5x5 Crimson, 1-10 dispensers, 1-5 cycles

Files

- `optimal_layouts_5x5_crimson.png` (200 dpi) and `.svg`: the main figure, 10 rows (dispensers) by 5 columns (cycles).
- `optimal_score_vs_dispensers.png` / `.svg`: optimal fungi against dispenser count, one line per cycle count.
- `optimal_layouts.csv`: every layout (cells in firing order as `(row;col)`, 0-based from the top-left, fungi, net bone meal, status, solver, seconds, tie counts).

## Settings

Everything is the app's default except where stated.

- 5x5 Crimson platform, no blocked blocks, no cleared dispensers, no locked dispensers.
- Solver Kirkwood (the app default), y+1 wart occlusion ON, root popping ON, post-round growth unlimited (`post_growth_cycles=None`).
- Objective: maximise Crimson fungi per run of K cycles (`total_des_fungi` from `calculate_fungus_distribution`, the "Crimson Fungi" output). No Net Bone Meal minimum (`min_net_bm=None`), so the search does not depend on blast chamber efficiency at all.
- Net bone meal shown in the figure uses blast chamber efficiency 65 %, default foliage collection efficiency, and the app's formula: wart blocks / (137/17) minus `bm_total`. Self-sustaining means net bone meal >= 0 (the app colours it green when >= 0 and red below). The CSV also holds the values at 100 % (`*_bce100`): at 100 % every one of the 50 layouts is self-sustaining.
- Ties: each tile is one representative. All proven cells have exactly one distinct geometry up to rotation/reflection (`tied_distinct_geometries` = 1); firing-order variants with an equal score exist for some cells (`tied_ordered_layouts`, counted including the 8 board symmetries).

## Method and what is proven

- M = 1..7, all K: Branch-and-Bound, Kirkwood, native kernel, 5 worker processes. These 35 cells are **proven optimal**. Time: 3035 s in total, almost all of it M=7 (108, 253, 644, 921, 987 s for K=1..5).
- M = 8, 9, 10 (15 cells): **best found, not proven**. Branch-and-Bound at M=8 is estimated at about 26 min (K=1) up to 3.6 h (K=5) and M=9/10 much longer, so these were annealed instead: 45 s annealing runs from random starts, from the best M-1 layout plus one dispenser, and from the best layouts of the other K at the same M, then a one-move hill climb (relocate one dispenser or swap two firing slots). Each round of runs and the polish ended on the same layout for every M and K, but that is evidence, not proof. The GPU was not used.
- Check of the annealer on solved cases: the same annealing code, with shorter 20 s runs and no seeding, reproduced the proven optimum value for every cell at M=5 and M=6 and for K=1..5 at M=7 (round 1; run finished early for the report).

## Validation

1. **Branch-and-Bound vs Brute Force (Kirkwood, M=1..5, all K, 25 cells): no disagreement.** Same optimal value (difference 0 to 1e-12) and the same optimal geometry in all 25. The tie lists agree on distinct geometries (1 each). The count of ordered tied layouts found by the alternate-layout search differs in a few cells (M=4 K=2,3,4: 7/3, 5/1, 3/1; M=5 K=5: 8/5), a limit of that search's time budget, not of the optimum.
2. **Kirkwood vs Exact Tracking (M=1..5, all K, 25 cells; Exact BnB with the same options).** The optimal value agrees to 1e-9 or better in 24 of 25 cells. The one real disagreement is **M=5, K=3**: the Kirkwood optimum scores 2.308246504 under Exact, the Exact optimum is 2.308486322, a loss of 2.4e-4 (0.01 %); same cells, different firing order. In 9 more cells (M=4 K=3,4,5; M=5 K=2,4,5) the same cells fire in a different order, but the Kirkwood layout scores the Exact optimum within 1e-15 (an Exact-tie), and the Exact layout is worse under Kirkwood by at most 4e-7 (M=4 K=5) and 2.9e-5 (M=5 K=3). Exact was not run at M>=6 (estimated 4 to 12 min for M=6 on one core per cell, 1.6+ h at M=7).
3. **Light vs Kirkwood (Light BnB, M=1..6).** Light finds the same layout in most cells, but not all: M=4 K=5, M=6 K=1,2,3 pick different cells, and the Light optimum loses up to 0.0156 fungi under Kirkwood (M=6 K=2), 0.0055 (M=5 K=1), 0.0023 (M=4 K=5), 0.0009 (M=4 K=1). Light is not interchangeable with Kirkwood here.

## Patterns

- The layouts are very stable across K: M=1, 2, 3 and 5 use the same cells for every K (M=5 only reorders the firing); M=4 and M=7 have two cell sets, M=6 three.
- For K=1 the best layouts stay spread out; adding cycles moves dispensers into the diagonal chains seen at M>=6.
- Fungi per dispenser fall steadily (about 0.81 for one dispenser to 2.20 for ten at K=1) and gains per extra cycle shrink quickly.
- Net bone meal at 65 % efficiency: 20 of 50 layouts are self-sustaining: every 1-3 dispenser layout, plus 4 dispensers at K=1 and K=5 and 5, 6, 7 dispensers at K=1 only. Every other layout, including all best-found 8-10 dispenser ones, is negative.
