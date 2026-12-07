"""
Simulated annealing algorithm for optimising the distribution of dispensers on a nylium platform.
"""
import multiprocessing
import os
import queue
import time
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace
from typing import Any, Callable, List, Optional, Tuple

import numpy as np

from src.assets.helpers import get_foliage_collection_effic
from src.assets.constants import (
    AVG_BM_TO_GROW_FUNG,
    CLEARED,
    CRIMSON,
    SOLVER_LIGHT,
    UNCLEARED,
    WARTS_PER_BM,
)
from src.assets.data_classes import (
    ClearedStatus, Dimensions, Dispenser, PlayerlessCore, SimAnnealingParams
)
from src.Fast_Dispenser_Distribution import fast_calc_fung_dist

# TODO Investigate adaptive cooling rates, 
# and different cooling schedules (balance exploration and exploitation)
# optimsie generate neighbour function to use problem specific knowledge

ACCEPTANCE_RATE = 0.995
REJECTION_POINT = 0.1
NULL_TIME = 0
MAX_NEIGHBOUR_RETRIES = 20

MAX_RESTARTS = 8

def _call_optimise_func(
    optimise_func: Callable,
    L: PlayerlessCore,
    solution: List[Dispenser],
    solver_type: str,
) -> Tuple[float, float]:
    """Invoke optimise_func, falling back cleanly if Exact component limit is exceeded."""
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
            )
    return optimise_func(
        L.size.length,
        L.size.width,
        L.nylium_type,
        solution,
        L.cycles,
        L.blocked_blocks,
    )


def _wait_if_paused(pause_event: Any, cancel_event: Any) -> Tuple[bool, float]:
    """Sleep in 50 ms increments while ``pause_event`` is set; return ``(cancelled, paused_seconds)``."""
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

    if restarts is None:
        restarts = min(os.cpu_count() or 1, MAX_RESTARTS)
    restarts = max(1, restarts)
    start_time = time.perf_counter()

    results = None
    if restarts > 1 and pause_event is None:
        if progress_callback is None and cancel_event is None:
            jobs = [(L_eval, seed + i, max_iterations, eff_solver, include_cleared) for i in range(restarts)]
            try:
                with ProcessPoolExecutor(max_workers=restarts) as pool:
                    results = list(pool.map(_run_job, jobs))
            except Exception as err:
                # Couldn't start (or lost) the worker processes, so just run them one after another
                print(f"Parallel restarts unavailable ({type(err).__name__}), running serially")
                results = None
        else:
            try:
                with multiprocessing.Manager() as manager:
                    prog_q = manager.Queue()
                    mp_cancel = manager.Event()
                    worker_checked = [0] * restarts
                    worker_est = [
                        max_iterations if max_iterations is not None else max(1, int(L_eval.run_time / 5e-4))
                    ] * restarts
                    worker_best = [0.0] * restarts

                    with ProcessPoolExecutor(max_workers=restarts) as pool:
                        futures = [
                            pool.submit(
                                _run_job_with_progress,
                                (i, L_eval, seed + i, max_iterations, eff_solver, prog_q, mp_cancel, include_cleared),
                            )
                            for i in range(restarts)
                        ]
                        while any(not f.done() for f in futures):
                            if cancel_event is not None and cancel_event.is_set():
                                mp_cancel.set()
                            updated = False
                            while True:
                                try:
                                    wid, chk, est, best_e = prog_q.get_nowait()
                                    worker_checked[wid] = chk
                                    worker_est[wid] = max(chk, est)
                                    worker_best[wid] = max(worker_best[wid], best_e)
                                    updated = True
                                except queue.Empty:
                                    break
                            if updated and progress_callback is not None:
                                tot_chk = sum(worker_checked)
                                tot_est = max(tot_chk, sum(worker_est))
                                progress_callback(tot_chk, tot_est, max(worker_best))
                            time.sleep(0.05)

                        while True:
                            try:
                                wid, chk, est, best_e = prog_q.get_nowait()
                                worker_checked[wid] = chk
                                worker_est[wid] = max(chk, est)
                                worker_best[wid] = max(worker_best[wid], best_e)
                            except queue.Empty:
                                break
                        results = [f.result() for f in futures]
            except Exception as err:
                print(f"Parallel progress unavailable ({type(err).__name__}), running serially")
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
                )
            ]
        else:
            # Split the time budget so the total wall time is still about run_time
            L_serial = replace(L_eval, run_time=L_eval.run_time / restarts)
            results = []
            cum_checked = 0
            best_so_far = 0.0
            est_per_restart = (
                max_iterations
                if max_iterations is not None
                else max(1, int(L_serial.run_time / 5e-4))
            )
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
                )
                results.append(res)
                cum_checked += res[2]
                best_so_far = max(best_so_far, res[1])
                est_per_restart = max(1, res[2]) if res[2] > 0 else est_per_restart

    if not results:
        return [], 0, 0

    # Keep the highest energy result (the first one on ties so it stays deterministic)
    best_solution, best_energy, _ = max(results, key=lambda r: r[1])
    if candidate_out is not None and best_energy > 0:
        tol_floor = best_energy * 0.999 - 1e-12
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
    print(f"Optimised in {time.perf_counter() - start_time:.1f} s over {total_iterations} "
          f"iterations ({restarts} restarts)")
    return best_solution, best_energy, total_iterations


def _run_job(job: Tuple[Any, ...]) -> Tuple[List[Dispenser], float, int]:
    """Picklable worker so each restart can run in its own process."""
    L, seed, max_iterations, solver_type = job[:4]
    inc_cleared = bool(job[4]) if len(job) > 4 else False
    return _single_run(L, seed, max_iterations, solver_type=solver_type, include_cleared=inc_cleared)


def _run_job_with_progress(
    job: Tuple[Any, ...]
) -> Tuple[List[Dispenser], float, int]:
    """Picklable worker that pushes periodic progress updates to a queue."""
    worker_id, L, seed, max_iterations, solver_type, prog_q, mp_cancel = job[:7]
    inc_cleared = bool(job[7]) if len(job) > 7 else False

    def _cb(chk: int, est: int, best_e: float) -> None:
        try:
            prog_q.put_nowait((worker_id, chk, est, best_e))
        except Exception:
            pass

    return _single_run(
        L,
        seed,
        max_iterations,
        solver_type=solver_type,
        progress_callback=_cb,
        cancel_event=mp_cancel,
        include_cleared=inc_cleared,
    )


def _single_run(
    L: PlayerlessCore,
    seed: int,
    max_iterations: Optional[int],
    solver_type: str = SOLVER_LIGHT,
    progress_callback: Optional[Callable[[int, int, float], None]] = None,
    cancel_event: Any = None,
    pause_event: Any = None,
    include_cleared: bool = False,
    candidate_out: Optional[List[List[Dispenser]]] = None,
) -> Tuple[List[Dispenser], float, int]:
    """One complete annealing run with its own random generator and its own time budget."""
    rng = np.random.default_rng(seed)
    has_cleared = bool(include_cleared) or (CLEARED in [d.cleared for d in L.disp_coords])
    optimise_func = fast_calc_fung_dist
    free_cells = L.size.length * L.size.width - len(set(map(tuple, L.blocked_blocks)))
    if L.num_disps > free_cells:
        # Not enough room to place every dispenser on its own free block
        return [], 0, 0
    temps = calculate_temp_bounds(
        L,
        optimise_func,
        has_cleared,
        rng,
        solver_type=solver_type,
        cancel_event=cancel_event,
        pause_event=pause_event,
    )
    cancelled, _ = _wait_if_paused(pause_event, cancel_event)
    if cancelled:
        return [], 0, 0
    # Start from a random valid layout (in bounds, no overlaps, nothing on a blocked block)
    init_sol = [
        Dispenser(row, col, NULL_TIME, UNCLEARED)
        for row, col in random_free_cells(L.size, L.blocked_blocks, [], L.num_disps, rng)
    ]
    init_energy, init_bm = _call_optimise_func(optimise_func, L, init_sol, solver_type)
    S = SimAnnealingParams(
        optimise_func=optimise_func,
        current_energy=init_energy,
        optimal_energy=0,
        initial_solution=init_sol,
        current_solution=init_sol,
        # An empty list means no layout meeting the wart block efficiency has been found
        best_solution=[],
        start_temp=temps[0],
        end_temp=temps[1],
        time_budget=float(L.run_time),
        max_iterations=max_iterations,
        solver_type=solver_type,
    )
    if meets_bm_requirement(L, init_bm, init_energy) and init_energy > 0:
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
    )
    return out.best_solution, out.optimal_energy, out.iterations


def simulated_annealing(
    L: PlayerlessCore,
    S: SimAnnealingParams,
    has_cleared=False,
    rng: Optional[np.random.Generator] = None,
    start_time: Optional[float] = None,
    progress_callback: Optional[Callable[[int, int, float], None]] = None,
    cancel_event: Any = None,
    pause_event: Any = None,
) -> SimAnnealingParams:
    """
    Simulated annealing algorithm for discrete optimisation of fungus distribution.

    The temperature falls geometrically from start_temp to end_temp as the run progresses, where
    progress is the fraction of the time budget used (or of max_iterations if that is set).
    """
    if rng is None:
        rng = np.random.default_rng()
    if start_time is None:
        start_time = time.perf_counter()
    paused_time = 0.0
    S.iterations = 0
    last_report_time = start_time
    solver_type = getattr(S, "solver_type", SOLVER_LIGHT) or SOLVER_LIGHT
    iter_step_report = max(1, S.max_iterations // 25) if S.max_iterations is not None else 50
    init_est_total = (
        S.max_iterations
        if S.max_iterations is not None
        else max(1, int(max(S.time_budget, 0.05) / 5e-4))
    )

    if progress_callback is not None:
        progress_callback(0, init_est_total, float(S.optimal_energy))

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
        temperature = S.start_temp * (S.end_temp / S.start_temp) ** progress if S.start_temp > 1e-12 else 0.0

        neighbour_sol = generate_neighbour(
            S.current_solution, L.size, has_cleared, L.blocked_blocks, rng
        )
        # Either desired fungi produced, or potential wart blocks generated
        neighbour_energy, bm_for_prod = _call_optimise_func(
            S.optimise_func, L, neighbour_sol, solver_type
        )
        bm_req = meets_bm_requirement(L, bm_for_prod, neighbour_energy)
        if neighbour_energy > S.current_energy and bm_req or \
           rng.random() < acceptance_probability(S.current_energy, neighbour_energy, temperature):
            S.current_solution = neighbour_sol
            S.current_energy = neighbour_energy
            if bm_req and neighbour_energy > S.optimal_energy:
                S.best_solution = neighbour_sol
                S.optimal_energy = neighbour_energy

        S.iterations += 1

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
    L: PlayerlessCore, bm_for_prod: float, fungi: Optional[float] = None
) -> bool:
    """Whether a layout uses little enough bone meal per fungus to meet the wart block efficiency.

    ``bm_for_prod`` is already net of composting at the user's foliage collection percentage.
    """
    if float(L.wb_per_fungus) >= 10_000.0:
        return True if fungi is None else bool(fungi > 1e-12)
    budget = L.wb_per_fungus / WARTS_PER_BM - AVG_BM_TO_GROW_FUNG
    if fungi is not None:
        if fungi <= 1e-12:
            return False
        return bool((bm_for_prod / fungi) < budget)
    return bool(bm_for_prod < budget)

def random_free_cells(
    size: Dimensions,
    blocked_blocks: List[Tuple[int, int]],
    occupied: List[Tuple[int, int]],
    count: int,
    rng: np.random.Generator
) -> List[Tuple[int, int]]:
    """Pick count distinct random in-bounds cells that aren't blocked or already occupied."""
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
    if temperature <= 1e-12:
        return 0.0
    return np.exp((neighbour_energy - current_energy) / temperature)

def generate_neighbour(solution: Any, size: Dimensions, has_cleared: ClearedStatus, 
                       blocked_blocks: List[Tuple[int, int]],
                       rng: Optional[np.random.Generator] = None) -> List[Dispenser]:
    """Generate a new dispenser permutation by altering 1 to all of their coords slightly"""
    if rng is None:
        rng = np.random.default_rng()
    rand_s = rng.integers
    # Rows run along the length and columns along the width, so a dispenser can only step along an
    # axis that has more than one block in it
    step_row = 1 if size.length != 1 else 0
    step_col = 1 if size.width != 1 else 0
    cleared_state = 1
    if has_cleared == True:
        cleared_state = 2

    # Create a copy of the current solution
    neighbour_solution = solution.copy()
    # Randomly select coords to change
    indexes_to_change = rng.permutation(len(solution))
    positions = [[pos.row, pos.col, NULL_TIME, UNCLEARED] for pos in neighbour_solution]
    for i in indexes_to_change:
        # Randomly select a small change in horizontal and vertical coord (-1, 0, or 1)
        sol_row, sol_col, *_ = positions[i]
        # Randomly chose between cleared and non-cleared dispenser if there's at least 1 cleared
        # dispenser in the input field already
        cleared_val = rand_s(0, cleared_state)
        new_coords = [
            max(0, min(size.length - 1, sol_row + rand_s(-step_row, step_row + 1))),
            max(0, min(size.width - 1, sol_col + rand_s(-step_col, step_col + 1))),
            NULL_TIME, cleared_val
        ]

        # Make sure no two coords can be the same
        else_array = positions[:i] + positions[i+1:]
        retries = 0
        while any([new_coords[0], new_coords[1]] == coord[:2] for coord in else_array) or \
              (new_coords[0], new_coords[1]) in blocked_blocks:
            retries += 1
            if retries > MAX_NEIGHBOUR_RETRIES:
                # The nudging can't find a spot (e.g. a step of 0 or a cramped grid), so just
                # take a random block that is free
                free = random_free_cells(
                    size, blocked_blocks, [tuple(coord[:2]) for coord in else_array], 1, rng
                )
                if free:
                    new_coords = [free[0][0], free[0][1], NULL_TIME, cleared_val]
                else:
                    # Nowhere free at all so leave this dispenser where it was
                    new_coords = [sol_row, sol_col, NULL_TIME, cleared_val]
                break
            new_coords = [
                max(0, min(size.length - 1, new_coords[0] + rand_s(-step_row, step_row + 1))), 
                max(0, min(size.width - 1, new_coords[1] + rand_s(-step_col, step_col + 1))),
                NULL_TIME, cleared_val
            ]
    
        # Update the solution with the new coord and its cleared status
        positions[i] = new_coords.copy()
        neighbour_solution[i] = new_coords
    neighbour_solution = [Dispenser(*coords) for coords in neighbour_solution]
    return neighbour_solution

def calculate_temp_bounds(
    L: PlayerlessCore,
    optimise_func: Callable,
    has_cleared: ClearedStatus,
    rng: Optional[np.random.Generator] = None,
    solver_type: str = SOLVER_LIGHT,
    cancel_event: Any = None,
    pause_event: Any = None,
) -> Tuple[float, float, float, float]:
    """Calculate the starting temperature for the simulated annealing algorithm."""
    # Find the lowest energy point
    if rng is None:
        rng = np.random.default_rng()
    cancelled, _ = _wait_if_paused(pause_event, cancel_event)
    if cancelled:
        return 1.0, 0.1, 0.0, 0.0
    rand_s = rng.integers
    lowest_energy = get_lowest_energy(L, optimise_func, solver_type=solver_type)

    # Create a valid set of coords by passing it through generate_neighbour
    average_solutions = []
    if solver_type == SOLVER_LIGHT:
        trials = 300 * L.num_disps if optimise_func == fast_calc_fung_dist else 150 * L.num_disps
    elif solver_type == "kirkwood":
        trials = min(300 * L.num_disps, 80)
    else:
        trials = min(300 * L.num_disps, 20)
    for _ in range(trials):
        cancelled, _ = _wait_if_paused(pause_event, cancel_event)
        if cancelled:
            return 1.0, 0.1, float(lowest_energy), float(lowest_energy)
        coords = [
            Dispenser(
                rand_s(0, L.size.length), rand_s(0, L.size.width), NULL_TIME, UNCLEARED
            ) for _ in range(L.num_disps)
        ]
        average_solutions.append(
            generate_neighbour(coords, L.size, has_cleared, L.blocked_blocks, rng)
        )

    # Calculate the average energy of the initial solution
    energies = []
    for sol in average_solutions:
        cancelled, _ = _wait_if_paused(pause_event, cancel_event)
        if cancelled:
            return 1.0, 0.1, float(lowest_energy), float(lowest_energy)
        energies.append(_call_optimise_func(optimise_func, L, sol, solver_type)[0])
    if not energies:
        return 1.0, 0.1, float(lowest_energy), float(lowest_energy)
    avg_energy = float(np.mean(energies))

    high_energy_change = max(1e-9, float(avg_energy - lowest_energy))
    start_temperature = -high_energy_change / np.log(ACCEPTANCE_RATE)
    end_temperature = -high_energy_change / np.log(REJECTION_POINT)
    return start_temperature, end_temperature, lowest_energy, avg_energy


def get_lowest_energy(
    L: PlayerlessCore,
    optimise_func: Callable,
    solver_type: str = SOLVER_LIGHT,
) -> float:
    """
    Get the lowest energy point of the optimisation space. I.e. the worst dispenser layout possible.
    """
    # Worst case energy with a single blocked block is every dispenser on a blocked block, 0:
    if len(L.blocked_blocks) > 0:
        return 0
    # Otherwise just chuck up all the dispensers in the top left corner
    stacked = [Dispenser(0, 0, NULL_TIME, UNCLEARED) for _ in range(L.num_disps)]
    try:
        return _call_optimise_func(optimise_func, L, stacked, solver_type)[0]
    except ValueError:
        return _call_optimise_func(optimise_func, L, stacked, "kirkwood")[0]

if __name__ == "__main__":
    # Small example (run with: python -m src.Stochastic_Optimisation)
    # Places 3 dispensers on a 6x6 crimson platform for 3 seconds
    multiprocessing.freeze_support()
    example = PlayerlessCore(
        num_disps=3,
        disp_coords=[],
        size=Dimensions(6, 6),
        nylium_type=CRIMSON,
        cycles=1,
        blocked_blocks=[],
        wb_per_fungus=120,
        blast_chamber_effic=1.0,
        run_time=3,
        additional_property=False
    )
    best, energy, iterations = start_optimisation(example, seed=1)
    print(f"Best energy: {energy:.4f} ({iterations} iterations)")
    for row in range(example.size.length):
        print("".join(
            "[D]" if any(d.row == row and d.col == col for d in best) else "[ ]"
            for col in range(example.size.width)
        ))
