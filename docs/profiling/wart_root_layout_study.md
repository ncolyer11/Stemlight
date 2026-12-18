# Do wart occlusion and root popping change the optimal layout?

Read-only study, no source changes. Scripts live in the session scratchpad; per-case results are in
`wart_root_layout_study_cases.csv` (one row per analysed parameter set, seed 777, regrets are fractions).
Every run is `optimise_bnb(workers=1, use_gpu=False)` with the native kernel, Crimson (Warped has no y+1 options:
`y1_unavailable_reasons` rejects it, and Branch-and-Bound is Crimson only), otherwise the real code path.

## Short answer

* **Root popping is the option that changes layouts, wart occlusion practically never does.** Searching with root
  popping on and wart occlusion off ("root only") finds the same cell set as the full model in 98.1% of cases, with a
  worst-case loss of 0.034% of the objective (mean 0.0003%). Searching with both off, or wart only, picks a different
  cell set in 18.7% of cases and loses up to 1.38% (mean 0.07%).
* **Neither option matters at K=1** (58 cases: identical layouts, identical numbers). From K=2 they matter: K=2 16.5% of
  layouts differ (max loss 0.65%), K=3 25.7% (max 1.03%), K=4 35.3% (max 1.38%).
* **The speed gain from switching them off is small.** Across the study, total Branch-and-Bound time was 509 s with both
  off, 570 s wart only, 613 s root only, 618 s both on: both-off is 18% less time (median per-case ratio on/off 1.18x, max
  4.4x). Wart off alone saves only about 1%, so there is no speed reason to turn wart occlusion off while keeping root popping.
  The study excludes the hard cases (see bias below), where the gap is larger (Light cleared 6x6: 4-6x).
* **The reported numbers are what changes the most**: for the same layout, options on vs off changes fungi by
  +2.5% (K=2), +5.0% (K=3), +7.3% (K=4) on average (max +9.8%), wart blocks and stems/hr by a similar 3-9%. Showing
  full-realism numbers for a layout optimised with the options off is clearly worth having; the layout itself is the
  smaller loss.

Recommendation: do not turn root popping off by default (K>=2 loses up to 1.4% and picks a different layout in about one
case in five). Wart occlusion could default off with essentially no loss of optimality (0.034% max), but it also barely
speeds anything up, so it is optional. If both go off by default, add the "show final numbers with all realism models"
option, since the displayed fungi would otherwise be about 3-10% off for K>=2 boards. Safe condition for both off:
K=1 only.

## Part A: speed with the options off (workers=1, native kernel, per-run cap 40 s, seconds)

Columns: Branch-and-Bound (BnB) and Brute Force (BF), options off and on. `faster/same/SLOWER` compares BnB against BF
(SLOWER = more than 5% slower; at the 0.01-0.1 s level this is a few milliseconds of noise).
`>40` = hit the cap (all four columns at 5x5/6x6 M5 cleared; Light BF 4x4 M3 off showed `>40` twice, which could not be
reproduced when rerun alone, 0.01 s, so it is a one-off process stall, not a real time). Machine load: 3 runs in parallel.

Totals over all cases that finished in every column (seconds): Kirkwood BnB off 91.8 / on 121.9, BF off 122.3 / on 142.8;
Light BnB off 32.5 / on 91.0, BF off 90.8 / on 137.4. Cases above 1 s only: Kirkwood BnB 85 off vs 114 on (BF 115/135),
Light BnB 27 off vs 81 on (BF 77/122).

Take-aways: with the options off BnB is faster than BF in every case that takes more than about 0.1 s, at 3-4 dispensers
included; the only "slower" entries are 4x4 M3-4 uncleared Kirkwood where both take 10-60 ms. With the options **on**
BnB is still faster than BF for Kirkwood at M>=4 and for Light uncleared, but Light cleared on 6x6 at M3-4, K>=2 is
slower or equal (6x6 M3 K3: 2.19 s vs 1.11 s, M4 K2: 27.8 s vs 19.9 s), where options off are 4-6x faster than on.
For Kirkwood the options cost only 1.1-1.5x.

| solver | board | M | K | cleared | BnB off | BF off | BnB on | BF on | on/off (BnB) | BnB<=BF off | BnB<=BF on |
|---|---|---|---|---|---|---|---|---|---|---|---|
| kirkwood | 4x4 | 3 | 1 | n | 0.02 | 0.01 | 0.02 | 0.01 | 1.0x | SLOWER | SLOWER |
| kirkwood | 4x4 | 3 | 2 | n | 0.02 | 0.01 | 0.03 | 0.01 | 1.1x | SLOWER | SLOWER |
| kirkwood | 4x4 | 3 | 2 | y | 0.08 | 0.07 | 0.10 | 0.07 | 1.2x | SLOWER | SLOWER |
| kirkwood | 4x4 | 3 | 3 | n | 0.02 | 0.01 | 0.03 | 0.02 | 1.4x | SLOWER | SLOWER |
| kirkwood | 4x4 | 3 | 3 | y | 0.09 | 0.07 | 0.11 | 0.08 | 1.2x | SLOWER | SLOWER |
| kirkwood | 4x4 | 4 | 1 | n | 0.04 | 0.04 | 0.05 | 0.04 | 1.1x | same | SLOWER |
| kirkwood | 4x4 | 4 | 2 | n | 0.05 | 0.04 | 0.06 | 0.05 | 1.2x | SLOWER | SLOWER |
| kirkwood | 4x4 | 4 | 2 | y | 0.48 | 0.51 | 0.54 | 0.56 | 1.1x | faster | same |
| kirkwood | 4x4 | 4 | 3 | n | 0.06 | 0.05 | 0.06 | 0.05 | 1.2x | SLOWER | SLOWER |
| kirkwood | 4x4 | 4 | 3 | y | 0.53 | 0.57 | 0.70 | 0.86 | 1.3x | faster | faster |
| kirkwood | 4x4 | 5 | 1 | n | 0.18 | 0.12 | 0.12 | 0.12 | 0.7x | SLOWER | same |
| kirkwood | 4x4 | 5 | 2 | n | 0.15 | 0.19 | 0.20 | 0.20 | 1.3x | faster | same |
| kirkwood | 4x4 | 5 | 2 | y | 4.44 | 5.09 | 5.45 | 5.95 | 1.2x | faster | faster |
| kirkwood | 4x4 | 5 | 3 | n | 0.23 | 0.22 | 0.27 | 0.27 | 1.2x | same | same |
| kirkwood | 4x4 | 5 | 3 | y | 5.80 | 6.90 | 8.85 | 9.79 | 1.5x | faster | faster |
| kirkwood | 5x5 | 3 | 1 | n | 0.09 | 0.08 | 0.06 | 0.12 | 0.6x | SLOWER | faster |
| kirkwood | 5x5 | 3 | 2 | n | 0.16 | 0.14 | 0.10 | 0.11 | 0.6x | SLOWER | faster |
| kirkwood | 5x5 | 3 | 2 | y | 0.36 | 0.33 | 0.30 | 0.31 | 0.8x | SLOWER | same |
| kirkwood | 5x5 | 3 | 3 | n | 0.06 | 0.05 | 0.07 | 0.05 | 1.1x | SLOWER | SLOWER |
| kirkwood | 5x5 | 3 | 3 | y | 0.31 | 0.30 | 0.44 | 0.48 | 1.4x | same | faster |
| kirkwood | 5x5 | 4 | 1 | n | 0.26 | 0.25 | 0.23 | 0.26 | 0.9x | same | faster |
| kirkwood | 5x5 | 4 | 2 | n | 0.26 | 0.39 | 0.38 | 0.34 | 1.5x | faster | SLOWER |
| kirkwood | 5x5 | 4 | 2 | y | 3.71 | 4.49 | 4.52 | 5.26 | 1.2x | faster | faster |
| kirkwood | 5x5 | 4 | 3 | n | 0.32 | 0.37 | 0.39 | 0.45 | 1.2x | faster | faster |
| kirkwood | 5x5 | 4 | 3 | y | 5.28 | 5.88 | 5.94 | 5.74 | 1.1x | faster | same |
| kirkwood | 5x5 | 5 | 1 | n | 1.68 | 1.59 | 1.53 | 1.58 | 0.9x | SLOWER | same |
| kirkwood | 5x5 | 5 | 2 | n | 1.90 | 2.54 | 2.48 | 3.13 | 1.3x | faster | faster |
| kirkwood | 5x5 | 5 | 2 | y | >40 | >40 | >40 | >40 | - | - | - |
| kirkwood | 5x5 | 5 | 3 | n | 3.83 | 8.83 | 4.14 | 4.71 | 1.1x | faster | faster |
| kirkwood | 5x5 | 5 | 3 | y | >40 | >40 | >40 | >40 | - | - | - |
| kirkwood | 6x6 | 3 | 1 | n | 0.13 | 0.17 | 0.21 | 0.19 | 1.5x | faster | SLOWER |
| kirkwood | 6x6 | 3 | 2 | n | 0.15 | 0.15 | 0.17 | 0.15 | 1.1x | same | SLOWER |
| kirkwood | 6x6 | 3 | 2 | y | 0.92 | 1.18 | 1.03 | 0.90 | 1.1x | faster | SLOWER |
| kirkwood | 6x6 | 3 | 3 | n | 0.13 | 0.14 | 0.15 | 0.14 | 1.1x | faster | same |
| kirkwood | 6x6 | 3 | 3 | y | 0.90 | 0.85 | 0.92 | 0.96 | 1.0x | SLOWER | same |
| kirkwood | 6x6 | 4 | 1 | n | 0.78 | 1.11 | 1.08 | 1.07 | 1.4x | faster | same |
| kirkwood | 6x6 | 4 | 2 | n | 1.09 | 1.38 | 1.42 | 1.93 | 1.3x | faster | faster |
| kirkwood | 6x6 | 4 | 2 | y | 16.75 | 20.37 | 24.96 | 25.13 | 1.5x | faster | same |
| kirkwood | 6x6 | 4 | 3 | n | 1.38 | 1.44 | 1.60 | 1.90 | 1.2x | same | faster |
| kirkwood | 6x6 | 4 | 3 | y | 18.86 | 22.50 | 23.44 | 29.25 | 1.2x | faster | faster |
| kirkwood | 6x6 | 5 | 1 | n | 6.57 | 13.17 | 8.96 | 12.77 | 1.4x | faster | faster |
| kirkwood | 6x6 | 5 | 2 | n | 13.67 | 20.70 | 20.83 | 27.74 | 1.5x | faster | faster |
| kirkwood | 6x6 | 5 | 2 | y | >40 | >40 | >40 | >40 | - | - | - |
| kirkwood | 6x6 | 5 | 3 | n | 20.78 | 30.11 | 37.23 | >40 | 1.8x | faster | - |
| kirkwood | 6x6 | 5 | 3 | y | >40 | >40 | >40 | >40 | - | - | - |
| light | 4x4 | 3 | 1 | n | 0.01 | >40 | 0.01 | 0.02 | 1.1x | - | same |
| light | 4x4 | 3 | 2 | n | 0.01 | >40 | 0.01 | 0.02 | 1.1x | - | faster |
| light | 4x4 | 3 | 2 | y | 0.07 | 0.07 | 0.08 | 0.07 | 1.1x | same | SLOWER |
| light | 4x4 | 3 | 3 | n | 0.01 | 0.02 | 0.01 | 0.02 | 1.1x | faster | faster |
| light | 4x4 | 3 | 3 | y | 0.07 | 0.07 | 0.09 | 0.08 | 1.2x | same | SLOWER |
| light | 4x4 | 4 | 1 | n | 0.03 | 0.04 | 0.03 | 0.04 | 1.0x | faster | faster |
| light | 4x4 | 4 | 2 | n | 0.02 | 0.04 | 0.03 | 0.04 | 1.1x | faster | faster |
| light | 4x4 | 4 | 2 | y | 0.43 | 0.44 | 0.47 | 0.49 | 1.1x | same | same |
| light | 4x4 | 4 | 3 | n | 0.02 | 0.04 | 0.03 | 0.04 | 1.4x | faster | faster |
| light | 4x4 | 4 | 3 | y | 0.49 | 0.49 | 0.57 | 0.53 | 1.2x | same | SLOWER |
| light | 4x4 | 5 | 1 | n | 0.09 | 0.09 | 0.08 | 0.09 | 0.9x | same | faster |
| light | 4x4 | 5 | 2 | n | 0.07 | 0.10 | 0.10 | 0.12 | 1.5x | faster | faster |
| light | 4x4 | 5 | 2 | y | 2.66 | 2.71 | 3.43 | 3.64 | 1.3x | same | faster |
| light | 4x4 | 5 | 3 | n | 0.06 | 0.15 | 0.14 | 0.15 | 2.4x | faster | same |
| light | 4x4 | 5 | 3 | y | 3.32 | 3.20 | 4.45 | 4.46 | 1.3x | same | same |
| light | 5x5 | 3 | 1 | n | 0.02 | 0.05 | 0.03 | 0.05 | 1.2x | faster | faster |
| light | 5x5 | 3 | 2 | n | 0.02 | 0.04 | 0.02 | 0.07 | 1.0x | faster | faster |
| light | 5x5 | 3 | 2 | y | 0.26 | 0.28 | 0.28 | 0.29 | 1.1x | faster | same |
| light | 5x5 | 3 | 3 | n | 0.02 | 0.07 | 0.02 | 0.05 | 1.1x | faster | faster |
| light | 5x5 | 3 | 3 | y | 0.30 | 0.28 | 0.32 | 0.30 | 1.1x | SLOWER | SLOWER |
| light | 5x5 | 4 | 1 | n | 0.07 | 0.26 | 0.09 | 0.23 | 1.4x | faster | faster |
| light | 5x5 | 4 | 2 | n | 0.06 | 0.25 | 0.07 | 0.25 | 1.2x | faster | faster |
| light | 5x5 | 4 | 2 | y | 2.10 | 3.20 | 3.52 | 3.55 | 1.7x | faster | same |
| light | 5x5 | 4 | 3 | n | 0.05 | 0.23 | 0.08 | 0.29 | 1.6x | faster | faster |
| light | 5x5 | 4 | 3 | y | 2.53 | 3.28 | 3.88 | 4.18 | 1.5x | faster | faster |
| light | 5x5 | 5 | 1 | n | 0.56 | 1.08 | 0.61 | 1.24 | 1.1x | faster | faster |
| light | 5x5 | 5 | 2 | n | 0.42 | 1.18 | 0.73 | 1.65 | 1.7x | faster | faster |
| light | 5x5 | 5 | 2 | y | 32.59 | >40 | >40 | >40 | - | - | - |
| light | 5x5 | 5 | 3 | n | 0.31 | 1.61 | 1.34 | 2.73 | 4.3x | faster | faster |
| light | 5x5 | 5 | 3 | y | 27.17 | >40 | >40 | >40 | - | - | - |
| light | 6x6 | 3 | 1 | n | 0.05 | 0.18 | 0.04 | 0.18 | 0.8x | faster | faster |
| light | 6x6 | 3 | 2 | n | 0.08 | 0.20 | 0.09 | 0.20 | 1.2x | faster | faster |
| light | 6x6 | 3 | 2 | y | 0.96 | 1.36 | 1.85 | 1.08 | 1.9x | faster | SLOWER |
| light | 6x6 | 3 | 3 | n | 0.06 | 0.20 | 0.10 | 0.25 | 1.5x | faster | faster |
| light | 6x6 | 3 | 3 | y | 0.55 | 0.90 | 2.19 | 1.11 | 4.0x | faster | SLOWER |
| light | 6x6 | 4 | 1 | n | 0.16 | 1.04 | 0.15 | 1.05 | 1.0x | faster | faster |
| light | 6x6 | 4 | 2 | n | 0.21 | 1.19 | 0.18 | 1.21 | 0.9x | faster | faster |
| light | 6x6 | 4 | 2 | y | 6.37 | 19.07 | 27.82 | 19.85 | 4.4x | faster | SLOWER |
| light | 6x6 | 4 | 3 | n | 0.27 | 1.60 | 0.21 | 1.48 | 0.8x | faster | faster |
| light | 6x6 | 4 | 3 | y | 5.67 | 16.83 | 33.65 | 35.24 | 5.9x | faster | same |
| light | 6x6 | 5 | 1 | n | 1.11 | 9.65 | 1.19 | 9.30 | 1.1x | faster | faster |
| light | 6x6 | 5 | 2 | n | 1.87 | 9.79 | 1.44 | 24.07 | 0.8x | faster | faster |
| light | 6x6 | 5 | 2 | y | >40 | >40 | >40 | >40 | - | - | - |
| light | 6x6 | 5 | 3 | n | 1.09 | 9.51 | 1.64 | 17.73 | 1.5x | faster | faster |
| light | 6x6 | 5 | 3 | y | >40 | >40 | >40 | >40 | - | - | - |


## Part B: layout study

400 parameter sets were generated (seed 777; 7 more from an aborted first run with a slightly different generator are
included, 407 total); **315 were analysed**. 80 were dropped because at least one of the four searches was not finished
in 15 s (or 70 s hard kill) and 13 because a minimum Net BM left no feasible layout. The dropped ones are the large/
hard cases (timeouts by M: M3 6, M4 46, M5 14, M6 10, M7 4), so the study is biased toward cheaper searches and
under-represents big M, cleared and 8x9 boards; treat the speed-up figures as a lower bound.

Parameter spread: board 3..9 by 3..9 (4-6 most), M 2..7 (skewed to 3-5: 45/136/151/56/16/4 generated for M2..M7), K 1..4,
solver Light 126 / Kirkwood 187 / Exact 2 analysed (Exact only on tiny boards), blocked blocks 0..4, include_cleared on
for 72, post_growth None/0/2, overhead layers 0/1/2, blast chamber 0.5-1.0, min Net BM unset/-1/0/0.5/1 with wb 45-100 (78
cases with a constraint, 3 neither-optimal layouts infeasible under the full model).

Method per case: BnB under (neither, wart only, root only, both), `candidate_out` for the tied layouts. Regret = (best
objective under both - the objective of the layout the other search picked, scored with
`calculate_fungus_distribution` and both options on) / best under both. The objective is fungi per round (rounds per
hour does not depend on the options). Same-cell-set and ordered-layout keys use the D4 symmetry keys of
`src/optimiser/symmetry.py`. Spot checks: the objective BnB returns equals the same layout rescored with the same
options to 2e-15 (1262 layouts), and the same layout scored with options toggled differs (table below), so the combos are
what they say.

### all
| group | search model | cases | same cell set | same cells+cleared | same ordered layout | same or tied | regret>0 | >0.01% | >0.1% | >1% | max regret | mean regret | infeasible under full model |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | neither | 315 | 81.3% | 81.3% | 73.7% | 80.0% | 62 (19.7%) | 54 | 43 | 6 | 1.380% | 0.0724% | 3 |
| all | wart only | 315 | 81.3% | 81.3% | 72.7% | 80.0% | 62 (19.7%) | 54 | 43 | 6 | 1.380% | 0.0733% | 3 |
| all | root only | 315 | 98.1% | 98.1% | 88.6% | 98.4% | 5 (1.6%) | 3 | 0 | 0 | 0.034% | 0.0003% | 1 |

"same ordered layout" is lower than "same cell set" because equal-scoring firing orders are chosen differently; "same or
tied" counts a layout that is in the full-model tied candidate list or has zero regret.

### by K
| group | search model | cases | same cell set | same cells+cleared | same ordered layout | same or tied | regret>0 | >0.01% | >0.1% | >1% | max regret | mean regret | infeasible under full model |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| K=1 | neither | 58 | 100.0% | 100.0% | 100.0% | 100.0% | 0 (0.0%) | 0 | 0 | 0 | 0.000% | 0.0000% | 0 |
| K=1 | wart only | 58 | 100.0% | 100.0% | 100.0% | 100.0% | 0 (0.0%) | 0 | 0 | 0 | 0.000% | 0.0000% | 0 |
| K=1 | root only | 58 | 100.0% | 100.0% | 100.0% | 100.0% | 0 (0.0%) | 0 | 0 | 0 | 0.000% | 0.0000% | 0 |
| K=2 | neither | 97 | 85.6% | 85.6% | 78.4% | 83.5% | 16 (16.5%) | 13 | 10 | 0 | 0.652% | 0.0353% | 0 |
| K=2 | wart only | 97 | 86.6% | 86.6% | 78.4% | 84.5% | 15 (15.5%) | 12 | 9 | 0 | 0.652% | 0.0336% | 0 |
| K=2 | root only | 97 | 97.9% | 97.9% | 89.7% | 97.9% | 2 (2.1%) | 0 | 0 | 0 | 0.007% | 0.0001% | 0 |
| K=3 | neither | 109 | 74.3% | 74.3% | 64.2% | 74.3% | 28 (25.7%) | 25 | 18 | 1 | 1.026% | 0.0791% | 2 |
| K=3 | wart only | 109 | 73.4% | 73.4% | 61.5% | 73.4% | 29 (26.6%) | 26 | 19 | 1 | 1.026% | 0.0833% | 2 |
| K=3 | root only | 109 | 98.2% | 98.2% | 85.3% | 98.2% | 2 (1.8%) | 2 | 0 | 0 | 0.034% | 0.0005% | 0 |
| K=4 | neither | 51 | 66.7% | 66.7% | 54.9% | 62.7% | 18 (35.3%) | 16 | 15 | 5 | 1.380% | 0.2138% | 1 |
| K=4 | wart only | 51 | 66.7% | 66.7% | 54.9% | 62.7% | 18 (35.3%) | 16 | 15 | 5 | 1.380% | 0.2138% | 1 |
| K=4 | root only | 51 | 96.1% | 96.1% | 80.4% | 98.0% | 1 (2.0%) | 1 | 0 | 0 | 0.015% | 0.0003% | 1 |

### by M
| group | search model | cases | same cell set | same cells+cleared | same ordered layout | same or tied | regret>0 | >0.01% | >0.1% | >1% | max regret | mean regret | infeasible under full model |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| M=2 | neither | 45 | 95.6% | 95.6% | 93.3% | 95.6% | 2 (4.4%) | 2 | 1 | 0 | 0.583% | 0.0140% | 0 |
| M=2 | wart only | 45 | 95.6% | 95.6% | 95.6% | 95.6% | 2 (4.4%) | 2 | 1 | 0 | 0.583% | 0.0140% | 0 |
| M=2 | root only | 45 | 100.0% | 100.0% | 97.8% | 100.0% | 0 (0.0%) | 0 | 0 | 0 | 0.000% | 0.0000% | 0 |
| M=3 | neither | 127 | 89.8% | 89.8% | 82.7% | 90.6% | 12 (9.4%) | 11 | 9 | 1 | 1.082% | 0.0378% | 1 |
| M=3 | wart only | 127 | 89.0% | 89.0% | 82.7% | 89.8% | 13 (10.2%) | 12 | 10 | 1 | 1.082% | 0.0415% | 1 |
| M=3 | root only | 127 | 98.4% | 98.4% | 86.6% | 98.4% | 2 (1.6%) | 2 | 0 | 0 | 0.034% | 0.0004% | 0 |
| M=4 | neither | 99 | 74.7% | 74.7% | 63.6% | 71.7% | 28 (28.3%) | 23 | 18 | 2 | 1.380% | 0.0937% | 1 |
| M=4 | wart only | 99 | 75.8% | 75.8% | 59.6% | 72.7% | 27 (27.3%) | 22 | 17 | 2 | 1.380% | 0.0920% | 1 |
| M=4 | root only | 99 | 98.0% | 98.0% | 84.8% | 99.0% | 1 (1.0%) | 0 | 0 | 0 | 0.007% | 0.0001% | 1 |
| M=5 | neither | 38 | 57.9% | 57.9% | 52.6% | 55.3% | 17 (44.7%) | 15 | 13 | 3 | 1.168% | 0.1824% | 0 |
| M=5 | wart only | 38 | 57.9% | 57.9% | 52.6% | 55.3% | 17 (44.7%) | 15 | 13 | 3 | 1.168% | 0.1824% | 0 |
| M=5 | root only | 38 | 94.7% | 94.7% | 92.1% | 94.7% | 2 (5.3%) | 1 | 0 | 0 | 0.020% | 0.0006% | 0 |
| M=6 | neither | 6 | 50.0% | 50.0% | 33.3% | 33.3% | 3 (50.0%) | 3 | 2 | 0 | 0.533% | 0.2121% | 1 |
| M=6 | wart only | 6 | 50.0% | 50.0% | 33.3% | 33.3% | 3 (50.0%) | 3 | 2 | 0 | 0.533% | 0.2121% | 1 |
| M=6 | root only | 6 | 100.0% | 100.0% | 100.0% | 100.0% | 0 (0.0%) | 0 | 0 | 0 | 0.000% | 0.0000% | 0 |

### by solver
| group | search model | cases | same cell set | same cells+cleared | same ordered layout | same or tied | regret>0 | >0.01% | >0.1% | >1% | max regret | mean regret | infeasible under full model |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| exact | neither | 2 | 100.0% | 100.0% | 100.0% | 100.0% | 0 (0.0%) | 0 | 0 | 0 | 0.000% | 0.0000% | 0 |
| exact | wart only | 2 | 100.0% | 100.0% | 100.0% | 100.0% | 0 (0.0%) | 0 | 0 | 0 | 0.000% | 0.0000% | 0 |
| exact | root only | 2 | 100.0% | 100.0% | 100.0% | 100.0% | 0 (0.0%) | 0 | 0 | 0 | 0.000% | 0.0000% | 0 |
| kirkwood | neither | 187 | 82.9% | 82.9% | 75.4% | 81.8% | 34 (18.2%) | 30 | 28 | 5 | 1.380% | 0.0802% | 1 |
| kirkwood | wart only | 187 | 82.9% | 82.9% | 72.7% | 81.8% | 34 (18.2%) | 30 | 28 | 5 | 1.380% | 0.0818% | 1 |
| kirkwood | root only | 187 | 98.4% | 98.4% | 88.2% | 98.4% | 3 (1.6%) | 2 | 0 | 0 | 0.034% | 0.0003% | 0 |
| light | neither | 126 | 78.6% | 78.6% | 70.6% | 77.0% | 28 (22.2%) | 24 | 15 | 1 | 1.168% | 0.0617% | 2 |
| light | wart only | 126 | 78.6% | 78.6% | 72.2% | 77.0% | 28 (22.2%) | 24 | 15 | 1 | 1.168% | 0.0617% | 2 |
| light | root only | 126 | 97.6% | 97.6% | 88.9% | 98.4% | 2 (1.6%) | 1 | 0 | 0 | 0.020% | 0.0002% | 1 |

### by cleared
| group | search model | cases | same cell set | same cells+cleared | same ordered layout | same or tied | regret>0 | >0.01% | >0.1% | >1% | max regret | mean regret | infeasible under full model |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| cleared | neither | 72 | 76.4% | 76.4% | 72.2% | 73.6% | 19 (26.4%) | 17 | 13 | 1 | 1.082% | 0.0870% | 1 |
| cleared | wart only | 72 | 76.4% | 76.4% | 68.1% | 73.6% | 19 (26.4%) | 17 | 13 | 1 | 1.082% | 0.0910% | 1 |
| cleared | root only | 72 | 97.2% | 97.2% | 87.5% | 98.6% | 1 (1.4%) | 1 | 0 | 0 | 0.015% | 0.0002% | 1 |
| uncleared | neither | 243 | 82.7% | 82.7% | 74.1% | 81.9% | 43 (17.7%) | 37 | 30 | 5 | 1.380% | 0.0680% | 2 |
| uncleared | wart only | 243 | 82.7% | 82.7% | 74.1% | 81.9% | 43 (17.7%) | 37 | 30 | 5 | 1.380% | 0.0680% | 2 |
| uncleared | root only | 243 | 98.4% | 98.4% | 88.9% | 98.4% | 4 (1.6%) | 2 | 0 | 0 | 0.034% | 0.0003% | 0 |

### by board size (cells)
| group | search model | cases | same cell set | same cells+cleared | same ordered layout | same or tied | regret>0 | >0.01% | >0.1% | >1% | max regret | mean regret | infeasible under full model |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 17-30 | neither | 164 | 82.3% | 82.3% | 76.2% | 81.1% | 31 (18.9%) | 29 | 25 | 4 | 1.380% | 0.0843% | 0 |
| 17-30 | wart only | 164 | 82.9% | 82.9% | 75.6% | 81.7% | 30 (18.3%) | 28 | 24 | 4 | 1.380% | 0.0832% | 0 |
| 17-30 | root only | 164 | 97.0% | 97.0% | 87.2% | 97.6% | 4 (2.4%) | 2 | 0 | 0 | 0.020% | 0.0003% | 1 |
| <=16 | neither | 50 | 64.0% | 64.0% | 54.0% | 58.0% | 20 (40.0%) | 17 | 14 | 1 | 1.106% | 0.1312% | 2 |
| <=16 | wart only | 50 | 64.0% | 64.0% | 56.0% | 58.0% | 20 (40.0%) | 17 | 14 | 1 | 1.106% | 0.1312% | 2 |
| <=16 | root only | 50 | 100.0% | 100.0% | 94.0% | 100.0% | 0 (0.0%) | 0 | 0 | 0 | 0.000% | -0.0000% | 0 |
| >30 | neither | 101 | 88.1% | 88.1% | 79.2% | 89.1% | 11 (10.9%) | 8 | 4 | 1 | 1.082% | 0.0246% | 1 |
| >30 | wart only | 101 | 87.1% | 87.1% | 76.2% | 88.1% | 12 (11.9%) | 9 | 5 | 1 | 1.082% | 0.0291% | 1 |
| >30 | root only | 101 | 99.0% | 99.0% | 88.1% | 99.0% | 1 (1.0%) | 1 | 0 | 0 | 0.034% | 0.0003% | 0 |

### by min Net BM
| group | search model | cases | same cell set | same cells+cleared | same ordered layout | same or tied | regret>0 | >0.01% | >0.1% | >1% | max regret | mean regret | infeasible under full model |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| set | neither | 78 | 85.9% | 85.9% | 73.1% | 85.9% | 10 (12.8%) | 9 | 8 | 1 | 1.168% | 0.0737% | 3 |
| set | wart only | 78 | 85.9% | 85.9% | 73.1% | 85.9% | 10 (12.8%) | 9 | 8 | 1 | 1.168% | 0.0737% | 3 |
| set | root only | 78 | 96.2% | 96.2% | 87.2% | 97.4% | 2 (2.6%) | 2 | 0 | 0 | 0.034% | 0.0007% | 1 |
| unset | neither | 237 | 79.7% | 79.7% | 73.8% | 78.1% | 52 (21.9%) | 45 | 35 | 5 | 1.380% | 0.0719% | 0 |
| unset | wart only | 237 | 79.7% | 79.7% | 72.6% | 78.1% | 52 (21.9%) | 45 | 35 | 5 | 1.380% | 0.0731% | 0 |
| unset | root only | 237 | 98.7% | 98.7% | 89.0% | 98.7% | 3 (1.3%) | 1 | 0 | 0 | 0.015% | 0.0001% | 0 |

### by blocked
| group | search model | cases | same cell set | same cells+cleared | same ordered layout | same or tied | regret>0 | >0.01% | >0.1% | >1% | max regret | mean regret | infeasible under full model |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| blocked=0 | neither | 106 | 79.2% | 79.2% | 73.6% | 79.2% | 22 (20.8%) | 20 | 19 | 2 | 1.168% | 0.0912% | 2 |
| blocked=0 | wart only | 106 | 80.2% | 80.2% | 75.5% | 80.2% | 21 (19.8%) | 19 | 18 | 2 | 1.168% | 0.0896% | 2 |
| blocked=0 | root only | 106 | 96.2% | 96.2% | 89.6% | 96.2% | 4 (3.8%) | 2 | 0 | 0 | 0.020% | 0.0004% | 0 |
| blocked=1 | neither | 59 | 84.7% | 84.7% | 76.3% | 83.1% | 10 (16.9%) | 9 | 7 | 2 | 1.380% | 0.0813% | 0 |
| blocked=1 | wart only | 59 | 83.1% | 83.1% | 72.9% | 81.4% | 11 (18.6%) | 10 | 8 | 2 | 1.380% | 0.0890% | 0 |
| blocked=1 | root only | 59 | 98.3% | 98.3% | 91.5% | 100.0% | 0 (0.0%) | 0 | 0 | 0 | 0.000% | 0.0000% | 1 |
| blocked=2 | neither | 51 | 74.5% | 74.5% | 70.6% | 72.5% | 14 (27.5%) | 12 | 10 | 1 | 1.082% | 0.0861% | 0 |
| blocked=2 | wart only | 51 | 74.5% | 74.5% | 72.5% | 72.5% | 14 (27.5%) | 12 | 10 | 1 | 1.082% | 0.0861% | 0 |
| blocked=2 | root only | 51 | 100.0% | 100.0% | 86.3% | 100.0% | 0 (0.0%) | 0 | 0 | 0 | 0.000% | 0.0000% | 0 |
| blocked=3 | neither | 52 | 84.6% | 84.6% | 67.3% | 80.8% | 9 (17.3%) | 7 | 5 | 0 | 0.918% | 0.0439% | 1 |
| blocked=3 | wart only | 52 | 84.6% | 84.6% | 61.5% | 80.8% | 9 (17.3%) | 7 | 5 | 0 | 0.918% | 0.0439% | 1 |
| blocked=3 | root only | 52 | 100.0% | 100.0% | 82.7% | 100.0% | 0 (0.0%) | 0 | 0 | 0 | 0.000% | 0.0000% | 0 |
| blocked=4 | neither | 47 | 85.1% | 85.1% | 80.9% | 85.1% | 7 (14.9%) | 6 | 2 | 1 | 1.100% | 0.0354% | 0 |
| blocked=4 | wart only | 47 | 85.1% | 85.1% | 78.7% | 85.1% | 7 (14.9%) | 6 | 2 | 1 | 1.100% | 0.0354% | 0 |
| blocked=4 | root only | 47 | 97.9% | 97.9% | 91.5% | 97.9% | 1 (2.1%) | 1 | 0 | 0 | 0.034% | 0.0007% | 0 |


(Post-growth and overhead-layer tables show no pattern: regret>0 is 17-22% for neither across pg None/0/2 and 17-24%
across overhead 0/1/2.)

### Displayed error: same layout (the neither-optimal one) scored with options on vs off

Relative difference (on minus off); same layout, so this is the pure display error:

| quantity | mean | median abs | p90 abs | max abs |
|---|---|---|---|---|
| fungi | +3.69% | 3.33% | 7.19% | 9.76% |
| foliage | +4.00% | 3.42% | 8.25% | 10.51% |
| bone meal for production | +3.74% | 3.20% | 10.44% | 15.59% |
| bone meal for growth | +3.69% | 3.33% | 7.19% | 9.76% |
| bone meal total | +3.59% | 2.98% | 8.67% | 12.65% |
| wart blocks | +3.38% | 3.03% | 6.58% | 8.80% |
| stems/hr | +3.37% | 3.00% | 6.57% | 8.89% |
| Net BM | +5.16% | 3.05% | 20.64% | (small denominators); absolute: median 0.09, max 0.94 BM |

By K, fungi (on vs off, same layout): K=1 0.00%, K=2 +2.49% (max 3.80%), K=3 +5.03% (max 7.78%), K=4 +7.33% (max 9.76%).

### Time

Total BnB seconds over the 315 analysed cases: neither 508.9, wart only 569.7, root only 612.8, both 617.5.
Per case on/off ratio (cases where off takes more than 0.3 s, n=164): median 1.18x, mean 1.26x, max 4.4x.

### Cases where the optimum changes (neither vs both; layouts in firing order)

Top regrets, parameter sets (id, board LxW, M, K, solver, blocked, cleared, post growth, overhead, blast, wb, min Net BM):

* 1.380% {'id': 373, 'L': 4, 'W': 5, 'm': 4, 'K': 4, 'solver': 'kirkwood', 'blocked': [[3, 4]], 'cleared': False, 'pg': 2, 'oh': 0, 'blast': 0.5, 'wb': 1000000.0, 'minnet': None}
* 1.168% {'id': 212, 'L': 5, 'W': 4, 'm': 5, 'K': 4, 'solver': 'light', 'blocked': [], 'cleared': False, 'pg': None, 'oh': 1, 'blast': 1.0, 'wb': 60.0, 'minnet': 0.0}
* 1.106% {'id': 357, 'L': 4, 'W': 3, 'm': 4, 'K': 4, 'solver': 'kirkwood', 'blocked': [[1, 1]], 'cleared': False, 'pg': None, 'oh': 0, 'blast': 0.5, 'wb': 1000000.0, 'minnet': None}
* 1.100% {'id': 81, 'L': 6, 'W': 4, 'm': 5, 'K': 4, 'solver': 'kirkwood', 'blocked': [[5, 3], [0, 3], [5, 2], [3, 1]], 'cleared': False, 'pg': None, 'oh': 0, 'blast': 1.0, 'wb': 1000000.0, 'minnet': None}
* 1.082% {'id': 203, 'L': 7, 'W': 5, 'm': 3, 'K': 4, 'solver': 'kirkwood', 'blocked': [[3, 3], [6, 1]], 'cleared': True, 'pg': None, 'oh': 2, 'blast': 1.0, 'wb': 1000000.0, 'minnet': None}
* 1.026% {'id': 387, 'L': 4, 'W': 5, 'm': 5, 'K': 3, 'solver': 'kirkwood', 'blocked': [], 'cleared': False, 'pg': None, 'oh': 2, 'blast': 0.75, 'wb': 1000000.0, 'minnet': None}
* 0.935% {'id': 382, 'L': 5, 'W': 4, 'm': 4, 'K': 4, 'solver': 'light', 'blocked': [[3, 0]], 'cleared': True, 'pg': 2, 'oh': 0, 'blast': 0.9, 'wb': 60.0, 'minnet': 0.5}
* 0.918% {'id': 189, 'L': 5, 'W': 4, 'm': 4, 'K': 3, 'solver': 'kirkwood', 'blocked': [[1, 3], [2, 0], [2, 1]], 'cleared': True, 'pg': None, 'oh': 2, 'blast': 1.0, 'wb': 100.0, 'minnet': -1.0}
* 0.729% {'id': 7, 'L': 3, 'W': 5, 'm': 5, 'K': 3, 'solver': 'light', 'blocked': [], 'cleared': False, 'pg': 2, 'oh': 1, 'blast': 1.0, 'wb': 1000000.0, 'minnet': None}
* 0.695% {'id': 9, 'L': 7, 'W': 4, 'm': 4, 'K': 3, 'solver': 'light', 'blocked': [], 'cleared': False, 'pg': 2, 'oh': 2, 'blast': 1.0, 'wb': 60.0, 'minnet': -1.0}
* 0.652% {'id': 315, 'L': 6, 'W': 4, 'm': 3, 'K': 2, 'solver': 'kirkwood', 'blocked': [[5, 3], [1, 2], [3, 0]], 'cleared': False, 'pg': None, 'oh': 0, 'blast': 0.9, 'wb': 1000000.0, 'minnet': None}
* 0.648% {'id': 71, 'L': 6, 'W': 4, 'm': 5, 'K': 3, 'solver': 'kirkwood', 'blocked': [[5, 2], [0, 0]], 'cleared': False, 'pg': None, 'oh': 0, 'blast': 1.0, 'wb': 100.0, 'minnet': 0.0}

Two concrete layouts (cells row,col; 4x5 K=4 M=4 Kirkwood, one blocked block (3,4), blast 0.5, post growth 2): options off picks
(0,1) (0,4) (3,0) (3,3) = 1.5502 fungi in its own model, 1.6573 under the full model; the full-model optimum (1,4)
(0,1) (2,2) (3,1) scores 1.6805, so the loss is 1.38%. 5x4 M=5 K=4 Light (wb 60, min Net BM 0): off picks (0,0) (0,3)
(3,0) (3,3) (4,1) = 1.9967 under full, optimum (1,3) (3,0) (2,1) (0,0) (4,3) = 2.0203 (1.17%).

## Caveats

* Light and Kirkwood are the searched models; Exact has only 2 cases. Warped is excluded (the options do not apply to it).
* The tied-set check uses `candidate_out`, which holds only the layouts the search ties (often one), not the UI's
  `discover_optimal_layouts` alternates, so "same or tied" is conservative; the regret columns do not depend on it.
* Wall-clock sums were taken with 4-5 processes in parallel on a 6-core machine while other work ran, so absolute seconds
  are noisy; the ratios are what to read.
* Large/hard cases (80 dropped) are where the speed difference is biggest and where layouts may differ more (regret grows
  with M and K in the analysed range), so the study if anything understates the difference.
