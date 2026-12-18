# Where the optimiser spends its time (wall-clock section timers)

Chart: `docs/profiling/optimiser_time_breakdown.png` (and `.svg`). Replaces the cProfile draft
(`optimiser_time_breakdown_cprofile_draft.md`, kept for comparison).

Settings: Kirkwood model, Crimson, 5x5 platform, 3 cycles, 5 dispensers, blocked blocks (2,2) and (0,4), wart occlusion
and root popping on, one process. Branch-and-Bound: one worker, Net BM minimum 1.0; second scenario with the cleared
search on, capped at 150 s (shares are of those 150 s). Annealing: 20,000 steps, seed 1, Net BM minimum 1.0 and off.
Native panel: current build. NumPy panel: `STEMLIGHT_NO_NATIVE=1`.

## Method

1. Section timers. A tiny import hook adds a timing decorator to the optimiser's functions (and wraps the ctypes calls
   into the kernel). Each decorator charges the wall time between two `perf_counter` readings to one category, with
   nested calls charged to the innermost category (exclusive times, so the categories sum to the run). The cost of
   a timer call is calibrated at the start of every run (about 0.6 us per wrapped call, split into the part spent
   inside the parent's time and inside the child's) and subtracted per call pair, so no cProfile-style inflation is left.
2. Check against the uninstrumented run. Branch-and-Bound totals agree within 0.5-1.7%. The native annealing
   runs agree within +7 to +9% on the corrected total (many very short calls: 7 to 9 calls per 50 us step, so
   the residual per-call cost is not fully captured); the shares are scaled to the uninstrumented wall time for the
   seconds shown in the chart. NumPy annealing agrees within 2%.
3. Sampling cross-check (py-spy, 500 Hz, Python frames only, the same runs uninstrumented):
   Branch-and-Bound native: scoring plus its call glue 69%, bounds 20%, other Python 12%.
   Annealing with Net BM minimum: 3D wart check 55%, scoring 12%, move generation 13%, other Python 19%.
   Annealing without it: other Python 42%, move generation 32%, scoring 26% (scoring includes the glue that
   calls into the kernel, which the section timers list separately as Python glue). These agree with the tables within
   a few points once glue is added to scoring (scoring plus glue: 71% vs 69%, 23% vs 12%+glue, 51% vs 26%).

Categories: firing-order scoring = the foliage maths itself (C kernel or NumPy) including the marshalling inside the
call; Python glue = wrappers around those calls; bounds and pruning = set bounds, row bounds, floors; 3D wart check =
the Net BM minimum's node/layer maths; bookkeeping = everything else in the search loop.

## Native C kernel

| Category | Branch-and-Bound, Net BM min 1.0, 1 worker | Branch-and-Bound with cleared search (cap 150 s) | Annealing, Net BM min 1.0, 20,000 steps | Annealing, Net BM min off, 20,000 steps |
|---|---:|---:|---:|---:|
| Firing-order scoring | 58.6% (6.72 s) | 53.2% (79.50 s) | 5.5% (0.19 s) | 14.0% (0.15 s) |
| 3D wart check | 0.1% (0.01 s) | 0.0% (0.02 s) | 59.2% (2.04 s) | 0.0% (0.00 s) |
| Exact rescoring (_try) | 0.0% (0.00 s) | 0.0% (0.00 s) | 0.0% (0.00 s) | 0.0% (0.00 s) |
| Bounds and pruning | 23.4% (2.68 s) | 31.8% (47.49 s) | 0.0% (0.00 s) | 0.0% (0.00 s) |
| Subset enumeration / symmetry | 0.4% (0.04 s) | 0.0% (0.04 s) | 0.0% (0.00 s) | 0.0% (0.00 s) |
| Annealing move generation | 0.0% (0.00 s) | 0.0% (0.00 s) | 13.9% (0.48 s) | 38.9% (0.40 s) |
| Python glue | 12.4% (1.42 s) | 10.7% (15.98 s) | 17.2% (0.59 s) | 36.7% (0.38 s) |
| Search bookkeeping / other | 5.2% (0.59 s) | 4.2% (6.29 s) | 4.2% (0.15 s) | 10.4% (0.11 s) |
| Total | 11.5 s | 150.0 s | 3.4 s | 1.0 s |
| Instrumented vs uninstrumented | +0.4% (corrected total vs plain wall) | -1.7% (positions/s) | +8.7% (corrected total vs plain wall) | +7.1% (corrected total vs plain wall) |

## NumPy fallback (STEMLIGHT_NO_NATIVE=1)

| Category | Branch-and-Bound, Net BM min 1.0, 1 worker | Branch-and-Bound with cleared search (cap 150 s) | Annealing, Net BM min 1.0, 20,000 steps | Annealing, Net BM min off, 20,000 steps |
|---|---:|---:|---:|---:|
| Firing-order scoring | 95.9% (101.64 s) | 95.5% (143.25 s) | 68.7% (38.17 s) | 97.3% (36.93 s) |
| 3D wart check | 0.0% (0.04 s) | 0.1% (0.13 s) | 26.0% (14.45 s) | 0.0% (0.00 s) |
| Exact rescoring (_try) | 0.0% (0.00 s) | 0.0% (0.01 s) | 0.0% (0.00 s) | 0.0% (0.00 s) |
| Bounds and pruning | 2.7% (2.87 s) | 3.3% (4.95 s) | 0.0% (0.00 s) | 0.0% (0.00 s) |
| Subset enumeration / symmetry | 0.0% (0.04 s) | 0.0% (0.04 s) | 0.0% (0.00 s) | 0.0% (0.00 s) |
| Annealing move generation | 0.0% (0.00 s) | 0.0% (0.00 s) | 1.2% (0.65 s) | 1.6% (0.61 s) |
| Python glue | 0.6% (0.66 s) | 0.5% (0.78 s) | 3.7% (2.08 s) | 0.5% (0.19 s) |
| Search bookkeeping / other | 0.7% (0.74 s) | 0.5% (0.78 s) | 0.4% (0.25 s) | 0.6% (0.24 s) |
| Total | 106.0 s | 150.0 s | 55.6 s | 38.0 s |
| Instrumented vs uninstrumented | +0.5% (corrected total vs plain wall) | -1.0% (positions/s) | +1.7% (corrected total vs plain wall) | +1.0% (corrected total vs plain wall) |

## How far the numbers moved against the cProfile draft

| Scenario (native) | cProfile draft | wall-clock timers now |
|---|---|---|
| Branch-and-Bound, total | 21.0 s | 11.5 s (code since improved: SSE2 pair loop, Kirkwood floor) |
| Branch-and-Bound, scoring | 70% | 59% |
| Branch-and-Bound, bounds / pruning | 18% | 23% |
| Branch-and-Bound, glue / bookkeeping | 4% / 8% | 12% / 5% |
| Branch-and-Bound cleared (150 s), scoring / bounds | 64% / 25% | 53% / 32% |
| Annealing Net BM 1.0, 3D wart / scoring / move gen | 52% / 21% / 12% | 59% / 5.5% / 14% |
| Annealing Net BM off, scoring / move gen / bookkeeping | 44% / 28% / 21% | 14% / 39% / 10% (glue 37%) |

Two effects are mixed in this comparison: the kernel got faster since the draft (annealing totals fell from 5.1 s to
3.4 s and from 1.7 s to 1.0 s, mostly the 3D wart check and scoring), and the cProfile draft charged function-call
overhead unevenly. The scoring share in annealing without a Net BM minimum dropped from 44% to 14% because the
kernel call there is now only about 7 us, so glue, move generation and bookkeeping (together 86%) dominate. For
Branch-and-Bound the main change is a smaller scoring share and larger bounds/glue shares; the Python part (bounds,
glue, bookkeeping) is about 41% of the native run, not the 30% the draft showed.

NumPy fallback: Branch-and-Bound 106 s (scoring 96%), annealing 56 s and 38 s (scoring 69% and 97%, 3D wart 26%
with the minimum). The old draft had 129 s, 73 s and 50 s, so cProfile had inflated the NumPy runs by 20 to 30%.
