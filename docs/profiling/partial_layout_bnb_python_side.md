# Partial-layout (prefix) Branch-and-Bound: the Python side

Code: `src/optimiser/bnb.py` (`canonical_prefixes`, `prefix_children`, `partial_layout_sets`, `_prefix_positions`
inside `optimise_bnb`). Kernel: `native.light_prefix_bounds` (see `partial_layout_bound_kernel.md`).

## Design

1. `canonical_prefixes(smap, m, r)`: every sorted `k = m - r` prefix that is lex-first in its orbit
   (`_canonical_array(smap, k)`) and has `avail(d_1, d_k) >= r` (cells above `d_k` whose orbit floor is `>= d_1`).
   `r = 1` for `m < 6`, `r = 2` from 6. Uses the board's own symmetry maps (blocked boards included).
2. Prefixes are sorted most-reach-first (as the flat search does), then bounded in chunks of 1024 by one kernel call
   (`nthreads` default; 1 inside a worker process). A prefix with `bound < to_beat() - 1e-12` is dropped without listing
   its sets: the same cutoff as the set bounds, so ties within the alternate-layout tolerance are all kept.
3. Survivors are expanded by appending `r` cells above the last prefix cell (and `>= d_1` in orbit floor) and then the
   usual whole-set canonical test (`_canonical_filter`, factored out of `_canonical_array`), so exactly the flat
   path's canonical sets can come out.
4. The children of a chunk get their root set bound in one `light_set_bounds` call; sets under the incumbent are never
   handed to Python, the rest go to the usual `_search_subset` / `_search_set_y1` with `set_ub` filled in. The incumbent
   is re-checked every 2048 sets.
5. Cancel/pause hooks run between chunks and per set; processes take every 64th block of prefixes (`PREFIX_DEAL`).
6. Progress: each prefix counts as its number of raw extensions scaled to `total_subsets` (approximate); pruned sets and
   pruned prefixes' extensions are added to the pruned counter.

Why it is complete: if the prefix `P` of a canonical set `T` had a smaller image `sort(tau(P))`, `sort(tau(T))` would be
smaller than `T` (theory note Thm. 1(1)); a later cell with orbit floor under `d_1` would give an image below `T`'s
minimum (Thm. 1(2)). The extensions are then filtered as whole sets, so nothing is added either.

## When it runs

Light, uncleared, unpinned, no Net BM pruner, `native.NATIVE_LIGHT_PREFIX_BOUND`, `m >= 2`, post-round growth only with
the y+1 options, and `total_subsets >= PREFIX_MIN_SETS` (20 000; the note said 100 000, but it won from about 25 000
sets and tied at 7 000) or more than `MOST_ORDERED`. `FORCE_PARTIAL_BNB = True/False` overrides (tests, benchmarks).
With `m < 6` the search runs in one process (kernel threads do the bounds): measured faster than the process pool there;
from 6 the survivors are many and the pool is kept.

## Equivalence (real kernel)

- Prefix completeness (expanding all canonical prefixes, no bound, equals `_canonical_array`), r = 1 and 2: 5x5 M=5,6;
  6x6 M=4,5,6; 7x7 M=4; 9x4 M=4,5,6; 5x5 M=3; blocked 5x5 {0,12,13} M=5 and {0,6,24} M=4; 6x6 {7,8} M=5. All equal
  (e.g. 5x5 M=5: 6814, M=6: 22475; 6x6 M=5: 47358; 7x7 M=4: 26865; 9x4 M=6: 487680).
- Forced on vs off, one process: 5x5 M=4, 5x5 M=4 blocked, 6x6 M=4, 6x6 M=5, 9x4 M=4, 7x7 M=4, 5x5 M=6, each K=1..3 x
  (wart, pop) in {off/off, on/on, on/off} = 63 runs: identical best value and identical alternate-layout sets, 0 mismatches.
  Also with a slow oracle bound (max set bound over all completions) first: 63/63. Process pool (3 workers) on 6x6 M=5 matched.
- Brute Force equivalence is covered by the existing `test_bnb_matches_brute_force`/flat equality (flat path unchanged).

## Wall clock (K=3, wart + pop, median of 3, kernel threads default, process pool auto)

| Board | flat | prefix | speedup | prefixes pruned |
|---|---:|---:|---:|---:|
| 7x7 M=5 | 2.16 s | 1.33 s | 1.6x | 56% |
| 8x8 M=5 | 6.09 s | 2.77 s | 2.2x | 84% |
| 6x6 M=5 | 1.21 s | 0.63 s | 1.9x | 31% |
| 7x7 M=4 | 0.70 s | 0.13 s | 5.5x | 48% |
| 5x5 M=5 | 1.00 s | 1.04 s | 1.0x | 8% |
| 6x6 M=6 | 27.3 s | 23.1 s | 1.2x | 14% |
| 9x4 M=6 | 15.0 s | 13.7 s | 1.1x | 20% |

(The machine was shared with the kernel worker, so the absolute numbers move run to run; one process with M=5:
7x7 7.5 s flat to 1.5 s prefix.) M >= 6 gains little: r = 2 prunes few prefixes and the survivors dominate. Not
done: a deeper prefix level (k = M-3) or re-bounding the survivors as the incumbent rises.

Not touched: `estimates.py` (no measured model to fit; the estimate stays a conservative flat one).
