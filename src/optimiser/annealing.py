"""
Simulated annealing algorithm for optimising the distribution of dispensers on a nylium platform.

The search itself is [Heuristic — non-paper]; the papers' optimiser is Branch-and-Bound
([P2 Thm. B.1 (thm:opt)], in bnb). The objective and the bone meal limit follow
[P2 Eq. 13-14 (eq:bm_feas, eq:bm_pred)], with [P1 Eq. 25 (eq:wald)] growth bone meal.
"""
import math
import os
import queue
import time
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace
from typing import Any, Callable, List, Optional, Tuple

import numpy as np

from src.optimiser.live_feed import LiveFeed, process_context
from src.core import settings as _settings
from src.core.settings import get_alt_layout_tolerance, get_foliage_collection_effic, get_net_bm_use_linear
from src.core.constants import (
    AVG_BM_TO_GROW_FUNG,
    CLEARED,
    FOLIAGE_PER_BM,
    NULL_TIME,
    PIN_FULL,
    SOLVER_KIRKWOOD,
    SOLVER_LIGHT,
    UNCLEARED,
    WARPED,
    WARTS_PER_BM,
)
from src.core.data_classes import (
    ClearedStatus, Dimensions, Dispenser, PlayerlessCore, SimAnnealingParams
)
from src.model.foliage import calc_net_bm, calculate_fungus_distribution, linear_net_bm
from src.model import native
from src.model.foliage_grid import fast_calc_fung_dist
from src.model.heatmaps import calc_3d_wart_blocks


# Each step makes one change, so a good part of a layout stays put while the rest is tried: swap two
# dispensers in the firing order, flip one's cleared state (when those are searched), or move one to a
# free block, usually a block next to it
# [Heuristic — non-paper] neighbour move probabilities (swap 0.2, cleared flip 0.15, local move 0.8)
SWAP_CHANCE = 0.2
CLEARED_FLIP_CHANCE = 0.15
LOCAL_MOVE_CHANCE = 0.8
# With a range of dispenser counts, this part of the steps adds or removes a dispenser
# [Heuristic - non-paper] chance a neighbour step adds or removes a dispenser when a count range is set
COUNT_CHANGE_CHANCE = 0.1

# The temperature is the typical drop in score of a worse step (a moving average of the real drops),
# times a factor that falls geometrically from START_TEMP_FACTOR to END_TEMP_FACTOR over the run. So it
# fits any model, platform, number of dispensers and cycles
# [Heuristic — non-paper] cooling: geometric from START_TEMP_FACTOR to END_TEMP_FACTOR, scaled by a moving average of score drops
START_TEMP_FACTOR = 1.0
END_TEMP_FACTOR = 0.02
DROP_AVERAGE_WEIGHT = 0.01

# [Heuristic — non-paper] at most 8 independent annealing restarts
MAX_RESTARTS = 8

def _native_eval(
    optimise_func: Callable, L: PlayerlessCore, solution: List[Dispenser], solver_type: str, grid: bool = False,
) -> Optional[tuple]:
    """(fungi, bone meal for production, fungi grid or None) from the optional native kernel, or None where it doesn't
    apply (not built or switched off, Warped, Exact, a dispenser on a blocked block, no dispensers): the caller then
    scores with NumPy. Same maths as ``fast_calc_fung_dist`` (Light and Kirkwood, the y+1 options, post-round growth,
    cleared dispensers), to rounding error."""
    if optimise_func is not fast_calc_fung_dist or not solution or not native.available():
        return None
    engine = _engine_for(L, solver_type)
    if engine is None:
        return None
    width = L.size.width
    try:
        cells = [engine.raw_to_act[d.row * width + d.col] for d in solution]
    except KeyError:
        return None
    if len(set(cells)) != len(cells):
        return None
    cleared = [c for c, d in zip(cells, solution) if d.cleared == CLEARED]
    out = native.eval_order_y1(
        engine, cells, L.cycles, cleared, bool(getattr(L, "wart_occlusion", False)),
        bool(getattr(L, "root_popping", False)), getattr(L, "post_growth_cycles", None), return_grid=grid)
    fungi, raw_bm, compost = out[:3]
    # [P1 Eq. 23 (eq:bprod)] B_prod = B_raw - eta_col C_comp / (133/13)
    return fungi, raw_bm - get_foliage_collection_effic() * compost / FOLIAGE_PER_BM, (out[3] if grid else None)


def _call_optimise_func(
    optimise_func: Callable,
    L: PlayerlessCore,
    solution: List[Dispenser],
    solver_type: str,
) -> Tuple[float, float]:
    """Invoke optimise_func, falling back cleanly if Exact component limit is exceeded.

    Light and Kirkwood on Crimson are scored with the Branch-and-Bound engines, whose selection chances and
    pair factors are worked out once per platform (``_engine_for``), the same numbers as ``fast_calc_fung_dist``."""
    fast = _native_eval(optimise_func, L, solution, solver_type)
    if fast is not None:
        return fast[0], fast[1]
    pg_cycles = getattr(L, "post_growth_cycles", None)
    wart_occ = bool(getattr(L, "wart_occlusion", False))
    root_pop = bool(getattr(L, "root_popping", False))
    use_fast_engine = (pg_cycles is None and not wart_occ and not root_pop)
    engine = _engine_for(L, solver_type) if (optimise_func is fast_calc_fung_dist and use_fast_engine) else None
    if engine is not None:
        cells = tuple(engine.raw_to_act[d.row * L.size.width + d.col] for d in solution)
        cleared = tuple(cell for cell, d in zip(cells, solution) if d.cleared == CLEARED)
        fungi, raw_bm, compost = engine.eval_order(cells, len(cells), L.cycles, cleared, return_compost=True)
        # [P1 Eq. 23 (eq:bprod)] B_prod = B_raw - eta_col C_comp / (133/13)
        return fungi, raw_bm - get_foliage_collection_effic() * compost / FOLIAGE_PER_BM
    # [Heuristic — non-paper] score with the chosen model (Light, Kirkwood or Exact); on Exact's component limit fall back to Kirkwood
    # [P1 Eq. 23 (eq:bprod)] the bone meal returned is net of composting at the user's collection efficiency
    if optimise_func is fast_calc_fung_dist:
        try:
            return optimise_func(
                L.size.length,
                L.size.width,
                L.nylium_type,
                solution,
                L.cycles,
                L.blocked_blocks,
                solver_type=solver_type,
                compost_effic=get_foliage_collection_effic(),
                post_growth_cycles=pg_cycles,
                wart_occlusion=wart_occ,
                root_popping=root_pop,
            )
        except ValueError:
            return optimise_func(
                L.size.length,
                L.size.width,
                L.nylium_type,
                solution,
                L.cycles,
                L.blocked_blocks,
                solver_type="kirkwood",
                compost_effic=get_foliage_collection_effic(),
                post_growth_cycles=pg_cycles,
                wart_occlusion=wart_occ,
                root_popping=root_pop,
            )
    return optimise_func(
        L.size.length,
        L.size.width,
        L.nylium_type,
        solution,
        L.cycles,
        L.blocked_blocks,
    )


def _eval_with_net_bm(
    optimise_func: Callable,
    L: PlayerlessCore,
    solution: List[Dispenser],
    solver_type: str,
) -> Tuple[float, float, float]:
    """[P1 Eq. 25 (eq:wald), P2 Eq. 13-14 (eq:bm_feas, eq:bm_pred)] Evaluate (fungi, bm_for_prod, net_bm) using exact 3D wart blocks ([Paper 03 — deferred]) by default or linear if configured."""
    need_3d = L.min_net_bm is not None and not get_net_bm_use_linear() and optimise_func is fast_calc_fung_dist
    if need_3d:
        fast = _native_eval(optimise_func, L, solution, solver_type, grid=True)
        if fast is not None:
            fungi, bm_for_prod, des_grid = fast
            total_wb = calc_3d_wart_blocks(
                L.size.length, L.size.width, des_grid,
                cleared_cells=[(d.row, d.col) for d in solution if d.cleared == CLEARED],
                overhead_occluded_layers=int(getattr(L, "overhead_occluded_layers", 0)),
            ) * float(L.blast_chamber_effic)
            return fungi, bm_for_prod, total_wb / WARTS_PER_BM - (bm_for_prod + AVG_BM_TO_GROW_FUNG * fungi)
    if not need_3d:
        fungi, bm_for_prod = _call_optimise_func(optimise_func, L, solution, solver_type)
        return fungi, bm_for_prod, linear_net_bm(fungi, bm_for_prod, L.blast_chamber_effic)

    # the engines have no post-round growth or y+1 maths, so with those options the outputs' maths scores it
    plain_model = (getattr(L, "post_growth_cycles", None) is None and not getattr(L, "wart_occlusion", False)
                   and not getattr(L, "root_popping", False))
    engine = _engine_for(L, solver_type) if plain_model else None
    if engine is not None:
        cells = tuple(engine.raw_to_act[d.row * L.size.width + d.col] for d in solution)
        cleared = tuple(cell for cell, d in zip(cells, solution) if d.cleared == CLEARED)
        fungi, raw_bm, compost, des_grid = engine.eval_order(
            cells, len(cells), L.cycles, cleared, return_compost=True, return_grid=True
        )
        bm_for_prod = raw_bm - get_foliage_collection_effic() * compost / FOLIAGE_PER_BM
        total_wb = calc_3d_wart_blocks(
            L.size.length, L.size.width, des_grid,
            cleared_cells=[(d.row, d.col) for d in solution if d.cleared == CLEARED],
            overhead_occluded_layers=int(getattr(L, "overhead_occluded_layers", 0)),
        ) * float(L.blast_chamber_effic)
        net_bm = total_wb / WARTS_PER_BM - (bm_for_prod + AVG_BM_TO_GROW_FUNG * fungi)
        return fungi, bm_for_prod, net_bm

    # Warped or Exact: use calculate_fungus_distribution (falling back to Kirkwood on Exact limit)
    eval_core = replace(L, disp_coords=list(solution), num_disps=len(solution), solver_type=solver_type)
    try:
        dist = calculate_fungus_distribution(eval_core)
    except ValueError:
        eval_core = replace(eval_core, solver_type="kirkwood")
        dist = calculate_fungus_distribution(eval_core)
    fungi = float(dist.total_des_fungi)
    bm_for_prod = float(dist.bm_for_prod)
    net_bm = calc_net_bm(eval_core, dist, use_linear=False)
    return fungi, bm_for_prod, net_bm


_ENGINES: dict = {}  # (length, width, blocked, solver) -> engine, one platform's worth kept per process


def _engine_for(L: PlayerlessCore, solver_type: str) -> Any:
    """The Branch-and-Bound engine for this platform and model, or None where it doesn't apply (Warped, Exact)."""
    if L.nylium_type == WARPED or solver_type not in (SOLVER_LIGHT, SOLVER_KIRKWOOD) or L.cycles <= 0:
        return None
    length, width = L.size.length, L.size.width
    blocked = tuple(sorted({int(r) * width + int(c) for r, c in L.blocked_blocks
                            if 0 <= int(r) < length and 0 <= int(c) < width}))
    key = (length, width, blocked, solver_type)
    if key not in _ENGINES:
        from src.optimiser.bnb import _KirkwoodGridEngine, _LightGridEngine  # not at the top: bnb imports this module
        _ENGINES.clear()
        _ENGINES[key] = (_LightGridEngine if solver_type == SOLVER_LIGHT else _KirkwoodGridEngine)(length, width, blocked)
    return _ENGINES[key]


def _wait_if_paused(pause_event: Any, cancel_event: Any) -> Tuple[bool, float]:
    """Sleep in 50 ms increments while ``pause_event`` is set; return ``(cancelled, paused_seconds)``."""
    # [Heuristic — non-paper] pause/cancel polling (50 ms)
    if cancel_event is not None and cancel_event.is_set():
        return True, 0.0
    if pause_event is None or not pause_event.is_set():
        return False, 0.0
    t0 = time.perf_counter()
    while pause_event.is_set():
        if cancel_event is not None and cancel_event.is_set():
            return True, time.perf_counter() - t0
        time.sleep(0.05)
    return bool(cancel_event is not None and cancel_event.is_set()), time.perf_counter() - t0


def start_optimisation(
    L: PlayerlessCore,
    *,
    seed: int = 0,
    max_iterations: Optional[int] = None,
    restarts: Optional[int] = None,
    solver_type: Optional[str] = None,
    eval_nylium_type: Optional[int] = None,
    progress_callback: Optional[Callable[[int, int, float], None]] = None,
    cancel_event: Any = None,
    pause_event: Any = None,
    include_cleared: bool = False,
    candidate_out: Optional[List[List[Dispenser]]] = None,
    live: Optional[LiveFeed] = None,
) -> Tuple[List[Dispenser], float, int]:
    """
    Start optimising the function using the simulated annealing algorithm.
    Returns the best solution found, its energy, and the total number of iterations run.

    Runs `restarts` independent annealing runs in parallel (seeds seed, seed + 1, ...), each with
    the full time budget, and keeps the best one. By default there is one per cpu core, up to 8.
    The same seed, restarts and iteration limit always give the same result.

    The cooling schedule is driven by wall-clock time, so the run lasts L.run_time seconds no
    matter how fast the machine is. If max_iterations is given it is used instead of the clock
    (the schedule then follows the iteration count), which makes runs fully deterministic.
    """
    if L.num_disps == 0:
        if progress_callback is not None:
            progress_callback(0, 0, 0.0)
        return [], 0, 0
    if cancel_event is not None and cancel_event.is_set():
        return [], 0, 0
    cancelled, _ = _wait_if_paused(pause_event, cancel_event)
    if cancelled:
        return [], 0, 0

    eff_solver = SOLVER_LIGHT if solver_type is None else solver_type
    L_eval = replace(L, nylium_type=eval_nylium_type) if eval_nylium_type is not None else L

    # [Heuristic — non-paper] one restart per core, up to MAX_RESTARTS, each with its own seed (seed + i)
    if restarts is None:
        restarts = min(os.cpu_count() or 1, MAX_RESTARTS)
    restarts = max(1, restarts)

    results = None
    if restarts > 1:
        jobs = [(i, L_eval, seed + i, max_iterations, eff_solver, include_cleared) for i in range(restarts)]
        try:
            results = _run_side_by_side(jobs, progress_callback, cancel_event, pause_event, live)
        except Exception:
            # Couldn't start (or lost) the worker processes, so just run them one after another
            results = None

    if results is None:
        if restarts == 1:
            results = [
                _single_run(
                    L_eval,
                    seed,
                    max_iterations,
                    solver_type=eff_solver,
                    progress_callback=progress_callback,
                    cancel_event=cancel_event,
                    pause_event=pause_event,
                    include_cleared=include_cleared,
                    live=live,
                )
            ]
        else:
            # Split the time budget so the total wall time is still about run_time
            # [Heuristic — non-paper] run serially: the time budget is split so the total is still about run_time
            L_serial = replace(L_eval, run_time=L_eval.run_time / restarts)
            results = []
            cum_checked = 0
            best_so_far = 0.0
            for i in range(restarts):
                cancelled, _ = _wait_if_paused(pause_event, cancel_event)
                if cancelled:
                    break

                def _serial_cb(chk: int, est: int, best_e: float, _base=cum_checked, _idx=i) -> None:
                    if progress_callback is None:
                        return
                    cur_best = max(best_so_far, best_e)
                    cur_chk = _base + chk
                    rem = max(0, restarts - _idx - 1) * est
                    cur_est = max(cur_chk, _base + est + rem)
                    progress_callback(cur_chk, cur_est, cur_best)

                res = _single_run(
                    L_serial,
                    seed + i,
                    max_iterations,
                    solver_type=eff_solver,
                    progress_callback=_serial_cb if progress_callback is not None else None,
                    cancel_event=cancel_event,
                    pause_event=pause_event,
                    include_cleared=include_cleared,
                    live=live,
                    slot=i,
                )
                results.append(res)
                cum_checked += res[2]
                best_so_far = max(best_so_far, res[1])

    if not results:
        return [], 0, 0

    # Keep the highest energy result (the first one on ties so it stays deterministic)
    # [Heuristic — non-paper] the best restart wins (the first on ties)
    best_solution, best_energy, _ = max(results, key=lambda r: r[1])
    if candidate_out is not None and best_energy > 0:
        # [Heuristic — non-paper] near-ties within the Alternate Layout Tolerance (default OPTIMAL_TOL_ANNEAL) are kept as candidates (the exact analogue is the margin of [P2 Thm. 8.2 (thm:global_opt_ext)])
        tol_floor = best_energy * (1.0 - get_alt_layout_tolerance()) - 1e-12
        for r_sol, r_energy, _ in results:
            if r_sol and r_energy >= tol_floor:
                candidate_out.append([d.copy() for d in r_sol])
    total_iterations = sum(r[2] for r in results)
    if progress_callback is not None:
        final_total = (
            restarts * max_iterations
            if max_iterations is not None and not (cancel_event is not None and cancel_event.is_set())
            else total_iterations
        )
        progress_callback(total_iterations, max(total_iterations, final_total), float(best_energy))
    return best_solution, best_energy, total_iterations


# Set in each worker process: (progress queue, cancel event, pause event)
_worker_channels: Optional[tuple] = None


def _init_worker(*channels: Any) -> None:
    global _worker_channels
    _worker_channels = channels


def _run_job(job: Tuple[Any, ...]) -> Tuple[List[Dispenser], float, int]:
    """Picklable worker so each restart can run in its own process."""
    worker_id, L, seed, max_iterations, solver_type, include_cleared = job
    progress_queue, cancel_event, pause_event, live, effic, use_linear = _worker_channels
    _settings._foliage_collection_effic = effic
    _settings._net_bm_use_linear = use_linear

    def _report(checked: int, estimate: int, best: float) -> None:
        progress_queue.put((worker_id, checked, estimate, best))

    return _single_run(
        L,
        seed,
        max_iterations,
        solver_type=solver_type,
        progress_callback=_report,
        cancel_event=cancel_event,
        pause_event=pause_event,
        include_cleared=include_cleared,
        live=live,
        slot=worker_id,
    )


def _run_side_by_side(
    jobs: List[tuple],
    progress_callback: Optional[Callable[[int, int, float], None]],
    cancel_event: Any,
    pause_event: Any,
    live: Optional[LiveFeed] = None,
) -> List[Tuple[List[Dispenser], float, int]]:
    """Run each job in its own process, passing cancel and pause on to them and their progress back."""
    # [Heuristic — non-paper] each restart runs in its own process
    context = process_context()
    # Shared memory events, as every iteration checks them
    progress_queue, stop, hold = context.Queue(), context.Event(), context.Event()
    checked = [0] * len(jobs)
    estimates = [0] * len(jobs)
    best = [0.0] * len(jobs)

    def _forward_controls():
        if cancel_event is not None and cancel_event.is_set():
            stop.set()
        if pause_event is not None and pause_event.is_set():
            hold.set()
        else:
            hold.clear()

    def _forward_progress():
        updated = False
        while True:
            try:
                worker_id, done, estimate, value = progress_queue.get_nowait()
            except queue.Empty:
                break
            checked[worker_id] = done
            estimates[worker_id] = max(done, estimate)
            best[worker_id] = max(best[worker_id], value)
            updated = True
        if updated and progress_callback is not None:
            progress_callback(sum(checked), max(sum(checked), sum(estimates)), max(best))

    _forward_controls()
    with ProcessPoolExecutor(
        max_workers=len(jobs),
        mp_context=context,
        initializer=_init_worker,
        initargs=(
            progress_queue,
            stop,
            hold,
            live,
            get_foliage_collection_effic(),
            get_net_bm_use_linear(),
        ),
    ) as pool:
        try:
            futures = [pool.submit(_run_job, job) for job in jobs]
            while any(not future.done() for future in futures):
                _forward_controls()
                _forward_progress()
                time.sleep(0.05)
            _forward_progress()
            return [future.result() for future in futures]
        finally:
            stop.set()  # if anything went wrong, don't sit out the rest of the run time


def _single_run(
    L: PlayerlessCore,
    seed: int,
    max_iterations: Optional[int],
    solver_type: str = SOLVER_LIGHT,
    progress_callback: Optional[Callable[[int, int, float], None]] = None,
    cancel_event: Any = None,
    pause_event: Any = None,
    include_cleared: bool = False,
    live: Optional[LiveFeed] = None,
    slot: int = 0,
) -> Tuple[List[Dispenser], float, int]:
    """One complete annealing run with its own random generator and its own time budget."""
    rng = np.random.default_rng(seed)
    has_cleared = bool(include_cleared)
    optimise_func = fast_calc_fung_dist
    # [P2 Cor. 9.1 (cor:m_range)] M_max <= N_cell
    free_cells = L.size.length * L.size.width - len({
        (int(r), int(c)) for r, c in L.blocked_blocks
        if 0 <= int(r) < L.size.length and 0 <= int(c) < L.size.width})
    low, high = dispenser_count_range(L)
    if high > free_cells or L.num_disps > free_cells:
        # Not enough room to place every dispenser on its own free block
        return [], 0, 0
    # [P2 Cor. 7.1 (cor:pinned)] T_pin: pinned dispensers on the grid and off blocked blocks (T is inside Active, [P1 Prop. 4 (prop:blocked_inv)])
    locked = [d for d in L.disp_coords if d.pin
              and 0 <= d.row < L.size.length and 0 <= d.col < L.size.width
              and (d.row, d.col) not in set(map(tuple, L.blocked_blocks))]
    # [P2 Cor. 9.1 (cor:m_range)] M_pin <= M_min
    if len(locked) > low:
        return [], 0, 0
    cancelled, _ = _wait_if_paused(pause_event, cancel_event)
    if cancelled:
        return [], 0, 0
    # Start from a random valid layout (in bounds, no overlaps, nothing on a blocked block)
    # Locked dispensers start where they are (a fully locked one as cleared as it was placed)
    # [P2 Cor. 7.1 (cor:pinned)] Fully Locked keep their cleared state; Position Locked start uncleared (their type is free when cleared states are searched)
    init_sol = [Dispenser(d.row, d.col, NULL_TIME, d.cleared if (d.pin == PIN_FULL or not has_cleared) else UNCLEARED,
                          d.pin) for d in locked]
    # [Heuristic — non-paper] random start layout
    # [P2 Cor. 9.1 (cor:m_range)] M starts at the placed count inside [M_min, M_max], never under M_pin
    start_count = max(len(locked), low, min(high, L.num_disps))
    init_sol += [
        Dispenser(row, col, NULL_TIME, UNCLEARED)
        for row, col in random_free_cells(L.size, L.blocked_blocks, [(d.row, d.col) for d in init_sol],
                                          start_count - len(init_sol), rng)
    ]
    if locked:  # the firing order is free, so shuffle them in
        init_sol = [init_sol[i] for i in rng.permutation(len(init_sol))]
    init_energy, init_bm, init_net = _eval_with_net_bm(optimise_func, L, init_sol, solver_type)
    S = SimAnnealingParams(
        optimise_func=optimise_func,
        current_energy=init_energy,
        optimal_energy=0,
        initial_solution=init_sol,
        current_solution=init_sol,
        # An empty list means no layout meeting the Net Bone Meal requirement has been found
        best_solution=[],
        start_temp=START_TEMP_FACTOR,
        end_temp=END_TEMP_FACTOR,
        time_budget=float(L.run_time),
        max_iterations=max_iterations,
        solver_type=solver_type,
    )
    # Only a Net Bone Meal feasible layout (F > 0) can be the best
    if meets_bm_requirement(L, init_bm, init_energy, net_bm=init_net) and init_energy > 0:
        S.best_solution = init_sol
        S.optimal_energy = init_energy
    start_time = time.perf_counter()
    out = simulated_annealing(
        L,
        S,
        has_cleared,
        rng,
        start_time,
        progress_callback=progress_callback,
        cancel_event=cancel_event,
        pause_event=pause_event,
        live=live,
        slot=slot,
        start_eval=(init_energy, init_bm, init_net),
    )
    return out.best_solution, out.optimal_energy, out.iterations


# [P2 Cor. 9.1 (cor:m_range)] M_min..M_max clamped so it never drops below the locked dispensers [P2 Cor. 7.1 (cor:pinned)]
def dispenser_count_range(L: PlayerlessCore) -> Tuple[int, int]:
    """The dispenser counts to search, ``(M_min, M_max)``: just ``num_disps`` unless a range is set."""
    # [P2 Cor. 9.1 (cor:m_range)] M in [M_min, M_max]
    # [Heuristic — non-paper] a reversed range is swapped
    low = L.num_disps if L.min_disps is None else int(L.min_disps)
    high = L.num_disps if L.max_disps is None else int(L.max_disps)
    return (low, high) if low <= high else (high, low)


def _cell_indices(dispensers: List[Dispenser], width: int) -> List[int]:
    return [d.row * width + d.col for d in dispensers]


def simulated_annealing(
    L: PlayerlessCore,
    S: SimAnnealingParams,
    has_cleared=False,
    rng: Optional[np.random.Generator] = None,
    start_time: Optional[float] = None,
    progress_callback: Optional[Callable[[int, int, float], None]] = None,
    cancel_event: Any = None,
    pause_event: Any = None,
    live: Optional[LiveFeed] = None,
    slot: int = 0,
    start_eval: Optional[Tuple[float, float, float]] = None,
) -> SimAnnealingParams:
    """
    Simulated annealing algorithm for discrete optimisation of fungus distribution.

    The walk maximises fungi, with layouts over the bone meal limit scored down (see
    _over_limit_score); only layouts within the limit can become the best. The temperature is the
    typical drop in score of a worse step times a factor that falls geometrically from start_temp to
    end_temp as the run progresses, where progress is the fraction of the time budget used (or of
    max_iterations if that is set).
    """
    if rng is None:
        rng = np.random.default_rng()
    if start_time is None:
        start_time = time.perf_counter()
    paused_time = 0.0
    S.iterations = 0
    last_report_time = start_time
    solver_type = getattr(S, "solver_type", SOLVER_LIGHT) or SOLVER_LIGHT
    # [Heuristic — non-paper] progress reporting cadence
    iter_step_report = max(1, S.max_iterations // 25) if S.max_iterations is not None else 50
    init_est_total = (
        S.max_iterations
        if S.max_iterations is not None
        else max(1, int(max(S.time_budget, 0.05) / 5e-4))
    )

    if progress_callback is not None:
        progress_callback(0, init_est_total, float(S.optimal_energy))

    last_shown_time, shown_best = start_time, 0.0
    count_range = dispenser_count_range(L) if (L.min_disps is not None or L.max_disps is not None) else None

    # Net Bone Meal value reported to LiveView
    def _cost(net_bm: float, fungi: float) -> float:
        return float(net_bm) if fungi > 1e-12 else math.nan

    # [Heuristic — non-paper] layouts below the Net BM buffer walk with a scaled-down score (_over_limit_score)
    def _score(fungi: float, bm: float, net_bm: float, within_limit: bool) -> float:
        return fungi if within_limit else _over_limit_score(L, bm, fungi, net_bm=net_bm)

    # start_eval is the (energy, bone meal, net bone meal) of the starting layout when the caller already has it
    S.current_energy, current_bm, current_net = start_eval or _eval_with_net_bm(
        S.optimise_func, L, S.current_solution, solver_type
    )
    current_score = _score(
        S.current_energy,
        current_bm,
        current_net,
        meets_bm_requirement(L, current_bm, S.current_energy, net_bm=current_net),
    )
    current_cost, best_cost = _cost(current_net, S.current_energy), math.nan
    typical_drop = 0.0
    while True:
        cancelled, dt_paused = _wait_if_paused(pause_event, cancel_event)
        paused_time += dt_paused
        if cancelled:
            break
        if S.max_iterations is not None:
            if S.iterations >= S.max_iterations:
                break
            progress = S.iterations / S.max_iterations
        else:
            elapsed = max(0.0, time.perf_counter() - start_time - paused_time)
            if elapsed >= S.time_budget:
                break
            progress = elapsed / S.time_budget
        # [Heuristic — non-paper] T = typical drop x a factor falling geometrically from start_temp to end_temp
        temperature = typical_drop * S.start_temp * (S.end_temp / S.start_temp) ** progress

        neighbour_sol = generate_neighbour(
            S.current_solution, L.size, has_cleared, L.blocked_blocks, rng, count_range,
            no_clear_blocks=L.no_clear_blocks if has_cleared else (),
        )
        # Either desired fungi produced, or potential wart blocks generated
        neighbour_energy, bm_for_prod, neighbour_net = _eval_with_net_bm(
            S.optimise_func, L, neighbour_sol, solver_type
        )
        bm_req = meets_bm_requirement(L, bm_for_prod, neighbour_energy, net_bm=neighbour_net)
        neighbour_score = _score(neighbour_energy, bm_for_prod, neighbour_net, bm_req)
        drop = current_score - neighbour_score
        # [Heuristic — non-paper] moving average of the score drops (weight DROP_AVERAGE_WEIGHT)
        if drop > 1e-12:
            typical_drop = drop if typical_drop == 0.0 else typical_drop + DROP_AVERAGE_WEIGHT * (drop - typical_drop)
        # [Heuristic — non-paper] Metropolis acceptance of a worse neighbour
        if drop <= 0 or rng.random() < acceptance_probability(current_score, neighbour_score, temperature):
            S.current_solution = neighbour_sol
            S.current_energy = neighbour_energy
            current_score = neighbour_score
            current_cost = _cost(neighbour_net, neighbour_energy)
            # Only Net BM feasible layouts can update the best
            if bm_req and neighbour_energy > S.optimal_energy:
                S.best_solution = neighbour_sol
                S.optimal_energy = neighbour_energy
                best_cost = _cost(neighbour_net, neighbour_energy)

        S.iterations += 1
        if live is not None:
            live.walk(slot, progress, float(current_score))

        if live is not None and not math.isnan(current_cost):
            # [Heuristic — non-paper] live view refresh (30 ms)
            now = time.perf_counter()
            if now - last_shown_time >= 0.03:
                last_shown_time = now
                walk = S.current_solution
                live.current(slot, _cell_indices(walk, L.size.width), float(S.current_energy), current_cost,
                             _cell_indices([d for d in walk if d.cleared == CLEARED], L.size.width))
                if S.best_solution and S.optimal_energy > shown_best:
                    shown_best = S.optimal_energy
                    live.best(slot, _cell_indices(S.best_solution, L.size.width), float(shown_best),
                              _cell_indices([d for d in S.best_solution if d.cleared == CLEARED], L.size.width),
                              best_cost)

        if progress_callback is not None:
            now = time.perf_counter()
            should_report = (
                (S.max_iterations is not None and S.iterations % iter_step_report == 0)
                or (S.max_iterations is None and now - last_report_time >= 0.05)
            )
            if should_report:
                if S.max_iterations is not None:
                    est_total = S.max_iterations
                else:
                    el = max(1e-6, now - start_time - paused_time)
                    est_total = max(S.iterations, int(S.iterations * S.time_budget / el))
                progress_callback(S.iterations, est_total, float(S.optimal_energy))
                last_report_time = now

    if progress_callback is not None:
        final_total = S.max_iterations if S.max_iterations is not None else S.iterations
        progress_callback(S.iterations, max(S.iterations, final_total), float(S.optimal_energy))
    return S

def meets_bm_requirement(
    L: PlayerlessCore,
    bm_for_prod: float,
    fungi: float,
    *,
    net_bm: Optional[float] = None,
) -> bool:
    """[P2 Eq. 13-14 (eq:bm_feas, eq:bm_pred), Thm. 9.1(1) (thm:bm_filter)] Whether a layout produces enough per-harvest Net Bone Meal to meet ``L.min_net_bm``.

    ``bm_for_prod`` is already net of composting at the user's foliage collection percentage.
    If ``net_bm`` is not supplied, falls back to the linear ``AVG_WARTS`` formula.
    """
    if fungi <= 1e-12:
        return False
    if L.min_net_bm is None:
        return True
    actual_net = linear_net_bm(fungi, bm_for_prod, L.blast_chamber_effic) if net_bm is None else float(net_bm)
    return bool(actual_net >= float(L.min_net_bm))


def _over_limit_score(
    L: PlayerlessCore,
    bm_for_prod: float,
    fungi: float,
    *,
    net_bm: Optional[float] = None,
) -> float:
    """[Heuristic — non-paper] Walk score of a layout below ``L.min_net_bm``: fungi scaled down smoothly with the Net BM deficit."""
    if fungi <= 1e-12:
        return 0.0
    if L.min_net_bm is None:
        return fungi
    actual_net = linear_net_bm(fungi, bm_for_prod, L.blast_chamber_effic) if net_bm is None else float(net_bm)
    deficit = max(0.0, float(L.min_net_bm) - actual_net)
    return fungi / ((1.0 + deficit) ** 2)

def random_free_cells(
    size: Dimensions,
    blocked_blocks: List[Tuple[int, int]],
    occupied: List[Tuple[int, int]],
    count: int,
    rng: np.random.Generator
) -> List[Tuple[int, int]]:
    """Pick count distinct random in-bounds cells that aren't blocked or already occupied."""
    # [P1 Prop. 4 (prop:blocked_inv)] no dispenser on a blocked block (T inside Active)
    # [Heuristic — non-paper] uniform random pick among the free cells
    taken = set(map(tuple, blocked_blocks)) | set(map(tuple, occupied))
    free = [(r, c) for r in range(size.length) for c in range(size.width) if (r, c) not in taken]
    if not free:
        return []
    count = min(count, len(free))
    return [free[i] for i in rng.choice(len(free), count, replace=False)]

def acceptance_probability(current_energy, neighbour_energy, temperature):
    """Calculate the probability of accepting a worse solution."""
    if neighbour_energy > current_energy:
        return 1.0
    # [Heuristic — non-paper] Metropolis rule: exp((neighbour - current) / T) for a worse neighbour
    if temperature <= 1e-12:
        return 0.0
    return np.exp((neighbour_energy - current_energy) / temperature)

def generate_neighbour(solution: Any, size: Dimensions, has_cleared: ClearedStatus,
                       blocked_blocks: List[Tuple[int, int]],
                       rng: Optional[np.random.Generator] = None,
                       count_range: Optional[Tuple[int, int]] = None,
                       no_clear_blocks: Any = ()) -> List[Dispenser]:
    """Make one change to a layout: swap two dispensers in the firing order, flip one dispenser's
    cleared state (if has_cleared), or move one dispenser to a free block, usually one next to it.

    A locked dispenser (``pin``) is never moved or removed, and a fully locked one never has its cleared state
    flipped; the firing order is free for all. With a ``count_range`` (M_min, M_max), some steps instead add a
    dispenser on a free block or remove an unlocked one, staying inside the range.

    A dispenser on one of the ``no_clear_blocks`` is never made cleared, and a cleared one never moves onto one."""
    if rng is None:
        rng = np.random.default_rng()
    neighbour = [Dispenser(d.row, d.col, NULL_TIME, d.cleared, d.pin) for d in solution]
    no_clear = set(map(tuple, no_clear_blocks))
    count = len(neighbour)
    if count == 0:
        return neighbour
    # [P2 Cor. 9.1 (cor:m_range)] stays inside [M_min, M_max]; a locked dispenser is never removed ([P2 Cor. 7.1 (cor:pinned)])
    if count_range is not None and count_range[0] < count_range[1] and rng.random() < COUNT_CHANGE_CHANCE:
        removable = [i for i, d in enumerate(neighbour) if not d.pin]
        can_add = count < count_range[1]
        can_remove = count > count_range[0] and removable
        if can_add and (not can_remove or rng.random() < 0.5):
            taken = set(map(tuple, blocked_blocks)) | {(d.row, d.col) for d in neighbour}
            spots = [(r, c) for r in range(size.length) for c in range(size.width) if (r, c) not in taken]
            if spots:
                row, col = spots[rng.integers(len(spots))]
                neighbour.insert(int(rng.integers(count + 1)), Dispenser(row, col, NULL_TIME, UNCLEARED))
                return neighbour
        elif can_remove:
            del neighbour[removable[rng.integers(len(removable))]]
            return neighbour
    # [Heuristic — non-paper] one change per step: swap in the firing order, cleared flip, or move
    choice = rng.random()
    if count >= 2 and choice < SWAP_CHANCE:
        i, j = rng.choice(count, 2, replace=False)
        neighbour[i], neighbour[j] = neighbour[j], neighbour[i]
        return neighbour
    if has_cleared and choice < SWAP_CHANCE + CLEARED_FLIP_CHANCE:
        # [P2 Cor. 7.1 (cor:pinned)] cleared bit may flip on Position Locked and free dispensers only; Fully Locked keeps its type
        flippable = [i for i, d in enumerate(neighbour) if d.pin != PIN_FULL
                     and (d.cleared == CLEARED or (d.row, d.col) not in no_clear)]
        if flippable:
            disp = neighbour[flippable[rng.integers(len(flippable))]]
            disp.cleared = UNCLEARED if disp.cleared == CLEARED else CLEARED
        return neighbour
    # [P2 Cor. 7.1 (cor:pinned)] locked dispensers keep their cells (the firing order stays free)
    movable = [i for i, d in enumerate(neighbour) if not d.pin]
    if not movable:
        return neighbour
    disp = neighbour[movable[rng.integers(len(movable))]]
    # Rows run along the length and columns along the width
    # [P1 Prop. 4 (prop:blocked_inv)] moves never land on a blocked block or another dispenser
    taken = set(map(tuple, blocked_blocks)) | {(d.row, d.col) for d in neighbour}
    spots = []
    # [Heuristic — non-paper] mostly a step to a neighbouring free block, else anywhere free
    if rng.random() < LOCAL_MOVE_CHANCE:
        spots = [(disp.row + dr, disp.col + dc) for dr in (-1, 0, 1) for dc in (-1, 0, 1)
                 if 0 <= disp.row + dr < size.length and 0 <= disp.col + dc < size.width
                 and (disp.row + dr, disp.col + dc) not in taken]
    if disp.cleared == CLEARED:  # a block that can't support a cleared dispenser is out for it
        taken |= no_clear
        spots = [spot for spot in spots if spot not in no_clear]
    if not spots:  # anywhere free (also when nothing next to it is free)
        spots = [(r, c) for r in range(size.length) for c in range(size.width) if (r, c) not in taken]
    if spots:
        disp.row, disp.col = spots[rng.integers(len(spots))]
    return neighbour
