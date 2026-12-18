# Where the time goes inside one firing-order evaluation

Settings: Crimson, Pairs + Kirkwood, 5x5 platform with 2 blocked blocks (cells 6 and 18), 5 dispensers on random
unblocked blocks (300 sets x all 120 orders = 36,000 orders per repeat, 20 repeats, three runs, middle run shown),
3 cycles, wart occlusion + root popping on, post-growth 1. Current native kernel (ABI 4, SSE2 pair loop) on one thread.
Stages are timed with `rdtsc` laps in an instrumented copy of the current kernel source (19 cycles per lap subtracted,
2.90 GHz TSC). The summed stage time is within 1.5% of the uninstrumented time (3,735 vs 3,780 ns/order), although the
instrumented kernel itself runs about 10% slower than the production one, so the laps do not skew the shares.

Chart: `docs/profiling/firing_order_stage_breakdown.png` (and `.svg`).

## Native C kernel, Kirkwood (ns per firing order, 3,780 ns uninstrumented)

| Stage | ns/order | share |
|---|---:|---:|
| Pair update: kappa = clip(P_e P_d P_e(t_d) / (Q Q Q)) over every other dispenser and block (now SSE2, two blocks at a time) | 2,084 | 55.8% |
| Hat footprints (`hats`: product over the 24 neighbours of each block, twice per order) | 604 | 16.2% |
| Firing: Q update (Eq. 8) + copies of Q and the own row | 424 | 11.3% |
| Root popping: pair-table update | 187 | 5.0% |
| Wart occlusion: scale Q and pair table by sigma | 106 | 2.8% |
| Per-cycle accounting (foliage put on, fungi, roots, waiting) | 88 | 2.4% |
| Root popping: chance and roots | 63 | 1.7% |
| Firing: own-row update (Eq. 9) | 59 | 1.6% |
| Per-order init (Q = 1, pair table = 1) | 52 | 1.4% |
| Growth of waiting fungi, diagonal reset + Q copy, root popping Q update, order setup, final sums | 69 | 1.8% |

Other variants (same method, ns/order, uninstrumented): Kirkwood + 2 cleared dispensers 3,960 (pair update 53%,
hats 16%, clearing and growth bookkeeping 10%); Light 1,210 (hats 52%, Q update 23%, accounting/setup 16%, popping 7%).

## NumPy fallback (same settings, one core, 228-set chunks), ns per firing order

The NumPy path is unchanged since the earlier measurement, so those figures are reused: whole run about 70,000-80,000
ns/order (about 20x slower than the native kernel now), Light about 12,000. Shares: pair update 73% (clip 31%,
division/raw 15%, combine/where 13%, alpha gather 6%, gathers/scatter/copies 8%), hat footprints 10%, firing Q/own 7%,
root popping 7%, wart 1.6%, rest 1%. With 2 cleared dispensers the clear step plus growth bookkeeping rises to about
13%. NumPy figures vary about +-10% between runs (memory bound).

## What moved since the previous version of this table (Kirkwood, native)

| Stage | before (ns, share) | now (ns, share) |
|---|---|---|
| Pair update | 4,132 (72.2%) | 2,084 (55.8%) |
| Hats | 584 (10.2%) | 604 (16.2%) |
| Q update | 392 (6.8%) | 424 (11.3%) |
| Whole order | 5,750 | 3,780 (-34%) |

The SSE2 pair loop took about half off the pair update; every other stage is unchanged, so their shares grew. The
pair update is still the largest stage and the hat footprints are now the second.

## Reading it

The Kirkwood pair correction is still the biggest cost (56%): each firing touches every other dispenser's row of the pair
table. The wart and root-popping maths together (hats, popping, wart occlusion) is now about 25%, and the hat products
alone are 16% (52% on Light). Bookkeeping (growth, accounting, clearing, setup) is a few percent.

## Optimisation candidates still open (measured shares above, gains are estimates)

1. Restructure `hats` (separable or SIMD products over a padded grid instead of CSR gathers): 604 -> about 150 ns,
   about 12% of the Kirkwood total, about 40% of Light.
2. Share the first cycle's firing prefixes across orders: first-cycle fires drop from 600 to about 325 per set of 120
   orders, about 8-12% of total.
3. Compact the zero-`alpha` blocks (22% of (e, x) pairs) out of the vector loop: about 3-5%.
4. AVX2 with runtime dispatch on the pair loop: about 10-20% of the 56% pair update (not measured).

Already shipped: the SSE2 pair loop (-33%) and the last-cycle floor passed into C for Kirkwood Branch-and-Bound.
