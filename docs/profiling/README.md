# Profiling notes

| File | What it is |
|---|---|
| `optimiser_time_breakdown.png` / `.svg` / `.md` | Where Branch-and-Bound and Simulated Annealing spend their time, native kernel and NumPy fallback, from wall-clock section timers with the timer overhead subtracted and a sampling-profiler cross-check |
| `optimiser_time_breakdown_cprofile_draft.md` | The earlier cProfile version, kept to show how much cProfile skewed the Python-heavy shares |
| `firing_order_stage_breakdown.png` / `.svg` / `.md` | The stages inside one firing-order evaluation (pair update, hats, root popping, wart), from `rdtsc` laps in an instrumented copy of the native kernel |
| `y1_two_cycle_tail_and_kirkwood_set_bounds.md` | The Kirkwood set bound in the kernel (kept, speedups by board) and the two-cycle row tail (measured slower, dropped) |
| `bnb_bound_brief_for_papers.md` | Measured gaps of the Branch-and-Bound set bounds and what a tighter bound has to deliver |
| `v1_1_bnb_math_and_speedup_report.md` | Branch-and-Bound math and speedup notes for 1.1.0 |

Methods in short:

- Optimiser breakdown: exclusive wall-clock timers per category, per-call cost calibrated at the start of each run and
  subtracted, compared with the uninstrumented run of the same scenario; py-spy (sampling, 500 Hz) as a second opinion.
  Avoid cProfile for this: it inflates short, call-heavy Python code.
- Firing-order stages: the kernel source is patched with timestamp-counter laps between stages, built with the normal
  release flags, run on one thread over 36,000 orders per repeat; lap cost is subtracted and the summed stages are
  compared with the uninstrumented time per order.
- Speed claims should be timed on a quiet machine, one process, 3 cycles, wart occlusion and root popping on.
