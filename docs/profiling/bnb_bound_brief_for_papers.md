# Branch-and-Bound set bounds: measured gaps and what a new proof has to deliver

Self-contained brief for the papers side. Everything here was measured on the implemented model (Light and Kirkwood,
wart occlusion and root popping on, 3 cycles unless stated, uncleared sets, no Net BM minimum), 2026-12-18.
"Set" = one placement of M dispensers up to the board symmetry; "F_s" = the best firing-order score of the set, found
by scoring all its orders exactly with the C kernel; F* = the best F_s over all sets.

## 1. The question

Branch-and-Bound visits sets in a good order and drops a set when an upper bound U(set) is under the incumbent F*.
Scoring a set exactly costs 0.2-0.6 ms (Light, M5, native kernel), so a bound only pays if it is both tight and
costs a small fraction of that.

## 2. How much pruning is possible at all: the landscape is flat

If a bound were `r * F_s` for every set, the share of sets it could drop is the share with `F_s < F*/r`.
Measured on every canonical set (3 cycles, both options on); numbers are the share of sets dropped:

| board, M, model        | r=1.02 | 1.05 | 1.10 | 1.15 | 1.20 | 1.30 |
|------------------------|-------:|-----:|-----:|-----:|-----:|-----:|
| 4x4 M5 Light           | 0.96 | 0.63 | 0.18 | 0.06 | 0.02 | 0.00 |
| 5x5 M5 Light           | 1.00 | 0.93 | 0.63 | 0.34 | 0.19 | 0.05 |
| 5x5 M5 Kirkwood        | 1.00 | 0.92 | 0.60 | 0.32 | 0.17 | 0.05 |
| 5x5 M6 Light           | 0.98 | 0.81 | 0.39 | 0.16 | 0.07 | 0.01 |
| 2x7 M5 Light           | 0.96 | 0.64 | 0.26 | 0.09 | 0.06 | 0.02 |
| 6x6 M4 Light           | 1.00 | 1.00 | 0.99 | 0.94 | 0.83 | 0.51 |
| 9x4 M4 Light           | 1.00 | 0.99 | 0.92 | 0.80 | 0.65 | 0.39 |

Kirkwood rows agree with Light rows to within 6 points (4x4 M5 Kirkwood: 0.57 at 1.05, 0.16 at 1.10) in every board measured, the two models rank sets almost the same way.
Reading: on small boards (4x4, 2x7) and at M5-M6 on 5x5, 40-60% of all sets are within 10% of F*, so even a 5%
bound would leave 7-37% of the sets to score. To drop 90% of the sets of 5x5 M5 a bound needs about 1.06, 4x4 M5 about
1.03. On big boards at M4 (6x6, 8x8, 9x4) a 1.15-1.2 bound already drops 80-95%.
Order slack is not the issue: the best order of a set is only 1.02-1.03 above the median order.

An oracle incumbent changes nothing: starting BnB with `F* - 1e-9` instead of 0 scored the same number of sets on
4x4/5x5/2x7 (M4-M5, both models). The weak pruning is the bound, not the visiting order.

## 3. Where the slack of today's bound sits

Bound = the root 1-box bound (`run_1box_ub`, Stage 1 with the y+1 cycle boundaries). Mean over sampled sets of
bound / F_s, by number of cycles K (the bound and F_s both with K cycles, options on):

| board, M, model | K=1 | K=2 | K=3 | static bound / static F (options off, K=3) | options-on F / options-off F |
|---|---:|---:|---:|---:|---:|
| 4x4 M5 Light    | 1.153 | 1.166 | 1.214 | 1.106 | 1.088 |
| 4x4 M5 Kirkwood | 1.153 | 1.242 | 1.313 | 1.200 | 1.090 |
| 5x5 M5 Light    | 1.139 | 1.169 | 1.226 | 1.102 | 1.091 |
| 5x5 M5 Kirkwood | 1.139 | 1.268 | 1.363 | 1.219 | 1.093 |
| 5x5 M6 Light    | 1.153 | 1.180 | 1.239 | 1.112 | 1.099 |
| 9x4 M4 Light    | -     | -     | 1.177 | 1.071 | 1.071 |
| 6x6 M4 Light    | -     | -     | 1.189 | 1.074 | 1.077 |

(The placement bound U_dec is looser: 1.32-1.40 at K=3, and it is beaten by the 1-box bound on every set.)

Decomposition (5x5 M5, K=3; Light / Kirkwood):
* Cycle 1 holds 78% of the fungi. Its slack is 1.139 for both models (same bound at K=1). Of the 14%: the order itself
  is only 2-3% (best order vs median order); the rest is the per-block independent worst case over orders. The Light
  per-cell subset DP (2^|S| states per block) brings K=1 to ~1.05 (measured earlier) but costs 3.5-4 ms a set in
  Python, so it was not shipped. A bound that is exact per block can still be above F_s because no single order is
  best for every block at once.
* Cycles 2-3, static model (options off): Light adds ~0 (1.139 -> 1.102 over the tail, the tail bound is
  tight enough that the static total is *better* than K=1), Kirkwood adds 0.07-0.08 (1.139 -> 1.219): the Frechet /
  conditional-ratio pair bounds of Stage 1.
* The y+1 options (wart occlusion + root popping) RAISE the true score by 9% (options-on F / options-off F = 1.09
  with the model as implemented), and the bound's allowance for it is 1.22 times the static box (y1 box / static
  box = 1.19-1.23): the hat terms (`popped`, `wgrown`, `y1_fungi_ub`) are about 2.3x the true gain, i.e. they add
  roughly +0.11 to the ratio. Half of today's slack at K=3 is this term for Light (1.102 static -> 1.226 with options).
* The shape is the same on 4x4, 5x5 M5-M6, 6x6, 9x4 and 8x8 (K=3 box ratios 1.17-1.24 Light, 1.29-1.36 Kirkwood).

## 4. What each bound loses, and what would have to be proved

1. Cycle 1 (14% slack, both models). Needs an order-free bound on sum_x (1 - Q_end(x)) tighter than the
   per-block-independent one. Candidates measured: Light per-cell subset DP 1.05. Needed target: 1.05 for cycle 1.
   Any proof that is *cheap* (closed form in the s_d(x) tables, a few matrix products) is worth more than a
   tight one that needs 2^M work.
2. The hat / y+1 term (Light: +0.11, Kirkwood: +0.12 of the ratio). The bound has to cover the extra foliage that popped
   roots and walled-up blocks create after cycle 1 (`popped`, `grown`). The true gain is 9% of F_s; the bound
   allows about 21%. A bound on `Delta Q` that uses the actual hat probabilities (11/40, 187/800 ring 2) with the
   expected, not the maximum, number of fungi per block (`waiting`, `alpha^U`) would be the target. Needed: gain
   term no more than ~1.2x the true gain.
3. Kirkwood pair terms (+0.07-0.08 at K=3 over the static Light-like ratio). Needed: either a tighter pair
   recursion, or the following. Empirically (3,000 random sets, 4x4..9x4, M2-M5, K1-4, options on/off, post-growth
   none/1) the Kirkwood best order score exceeds the Light best order score in 6% of cases, by at most 0.49%.
   **If a proof gave `F_Kirkwood(order) <= (1 + eps) F_Light(order)` with eps <= 0.01, Light's cheap set bound
   (now batched) would serve Kirkwood and drop 50-95% of the Kirkwood sets on boards of 6x6 and larger at M4.**
   This is the single most valuable statement for Kirkwood BnB.
4. Within a cycle (order): ~3%. Not worth a proof.

Target tightness for a given prune share, from the table in section 2: 90% of the sets of 5x5 M5 needs 1.06; 60%
needs 1.10; 6x6 M4 Light is already at 84% with today's bound (1.19) and the new batched evaluation.

## 5. Row-level (inside one set) bounds

The last-cycle row bound (`_last_cycle_bound`, proved and checked on 7,800 cases) keeps only 0.04-0.1% of the rows into
the last cycle. The last cycle is 32-46% of the native cost of a set (Kirkwood 5x5 M6: 178.7 s for all sets at K=3 against
96.3 s at K=2, so up to 1.86x if the kernel honoured it; Light 5x5 M6 27.9 vs 16.9 s, 1.65x; 5x5 M5 Light 1.74 vs 1.18 s,
1.47x; Kirkwood 5x5 M5 6.18 vs 4.11 s, 1.5x). A proof of the same kind for the START of cycle K-1 (a bound on the
last two cycles from the exact state after cycle K-2) would let the kernel drop rows after cycle 1 at K=3, where 78% of the
fungi are already known; the bound needs the tail of two cycles with the hat terms, which is where section 4 item 2
shows the slack is. If the two-cycle bound is under 1.10 of the true tail, most rows die after cycle 1 and the cost of a
set falls by about a half again.

## 6. Kernel feature requests (C file, not edited here)

1. `floor` honoured by `score_sets_y1` / `score_orders_y1`: at the start of the last cycle, compute
   `_last_cycle_bound` for every row (Light `q*(qtd@off)+s_diag*...`, Kirkwood `sum_k s_cell[k] p[:,:,k,:]`, capped by
   q, times the cycle's chance and 1/9 x gamma_c) and skip the row when `fungi_so_far + bound < floor - 1e-12`;
   return -inf for it. Every surviving row is scored exactly as now. Expected 1.4-1.8x on the K=3 searches above (the
   NumPy fallback got 1.43x from the same rule; checker: scratch `dom_row.py`, 0 violations in 7,800 cases).
2. `native.light_set_bounds(sets, cycles, options, gamma)`: the batched Light 1-box bound that now lives in
   `_LightGridEngine.batch_set_bounds` (~10-25 us a set in NumPy), in C it would be ~1-2 us a set. It would make the bound free
   next to scoring (0.2-0.6 ms) and let every Light search use it at every board size.
3. Same for the Kirkwood Stage 1 box (`fast_1box_tail_tight`, Kirkwood version): per-set Python is ~0.5-1 ms there, so no
   Python batching was attempted (the (e, d) pair loops are m^2 small numpy operations per cycle). With it in C the
   Kirkwood bound (which drops 33-48% of the sets on 7x7/8x8 M4, 13% on 6x6 M5, 2% on 5x5 M5 today) becomes usable.

## 7. What was shipped from this work

`_LightGridEngine.batch_set_bounds` and the chunked prefetch in the BnB loop (`bnb.SET_BOUND_CHUNK` = 128 sets,
`bnb.BATCH_SET_BOUND`): the same arithmetic as the per-set bound (agrees to 4e-16 relative on 4,800 random sets and
options), so no new soundness argument; speeds Light Branch-and-Bound with the model options up by 1.1-7x depending on
how much the bound prunes (see AGENT_NOTES.md). Kirkwood is unchanged.
