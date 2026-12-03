"""
Simulated annealing algorithm for optimising the distribution of dispensers on a nylium platform.
"""
import math
import os
import time
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace
from typing import Optional

import pandas as pd
import numpy as np

from src.Assets.constants import *
from src.Assets.data_classes import *
from src.Fast_Dispenser_Distribution import fast_calc_fung_dist

# TODO Investigate adaptive cooling rates, 
# and different cooling schedules (balance exploration and exploitation)
# optimsie generate neighbour function to use problem specific knowledge

ACCEPTANCE_RATE = 0.995
REJECTION_POINT = 0.1
NULL_TIME = 0

MAX_RESTARTS = 8

def start_optimisation(
    L: PlayerlessCore,
    *,
    seed: int = 0,
    max_iterations: Optional[int] = None,
    restarts: Optional[int] = None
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
        return [], 0
    if restarts is None:
        restarts = min(os.cpu_count() or 1, MAX_RESTARTS)
    restarts = max(1, restarts)
    start_time = time.perf_counter()

    results = None
    if restarts > 1:
        jobs = [(L, seed + i, max_iterations) for i in range(restarts)]
        try:
            with ProcessPoolExecutor(max_workers=restarts) as pool:
                results = list(pool.map(_run_job, jobs))
        except Exception as err:
            # Couldn't start (or lost) the worker processes, so just run them one after another
            print(f"Parallel restarts unavailable ({type(err).__name__}), running serially")
            results = None
    if results is None:
        # Split the time budget so the total wall time is still about run_time
        L_serial = replace(L, run_time=L.run_time / restarts)
        results = [_run_job((L_serial, seed + i, max_iterations)) for i in range(restarts)]

    # Keep the highest energy result (the first one on ties so it stays deterministic)
    best_solution, best_energy, _ = max(results, key=lambda r: r[1])
    total_iterations = sum(r[2] for r in results)
    print(f"Optimised in {time.perf_counter() - start_time:.1f} s over {total_iterations} "
          f"iterations ({restarts} restarts)")
    return best_solution, best_energy, total_iterations

def _run_job(job: Tuple[PlayerlessCore, int, Optional[int]]) -> Tuple[List[Dispenser], float, int]:
    """Picklable worker so each restart can run in its own process."""
    L, seed, max_iterations = job
    return _single_run(L, seed, max_iterations)

def _single_run(
    L: PlayerlessCore,
    seed: int,
    max_iterations: Optional[int]
) -> Tuple[List[Dispenser], float, int]:
    """One complete annealing run with its own random generator and its own time budget."""
    rng = np.random.default_rng(seed)
    start_time = time.perf_counter()
    has_cleared = False
    if CLEARED in [d.cleared for d in L.disp_coords]:
        has_cleared = True
    optimise_func = fast_calc_fung_dist
    temps = calculate_temp_bounds(L, optimise_func, has_cleared, rng)
    # Start with all worst case dispensers off the grid with no clearing
    init_sol = [Dispenser(-1, -1, NULL_TIME, UNCLEARED) for _ in range(L.num_disps)]
    S = SimAnnealingParams(
        optimise_func=optimise_func,
        current_energy=0,
        optimal_energy=0,
        initial_solution=init_sol,
        current_solution=init_sol, # Start with the worst case solution
        best_solution=init_sol,
        start_temp=temps[0],
        end_temp=temps[1],
        time_budget=float(L.run_time),
        max_iterations=max_iterations
    )
    out = simulated_annealing(L, S, has_cleared, rng, start_time)
    return out.best_solution, out.optimal_energy, out.iterations

def simulated_annealing(
    L: PlayerlessCore,
    S: SimAnnealingParams,
    has_cleared=False,
    rng: Optional[np.random.Generator] = None,
    start_time: Optional[float] = None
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
    S.optimal_energy = 0
    S.iterations = 0
    while True:
        if S.max_iterations is not None:
            if S.iterations >= S.max_iterations:
                break
            progress = S.iterations / S.max_iterations
        else:
            elapsed = time.perf_counter() - start_time
            if elapsed >= S.time_budget:
                break
            progress = elapsed / S.time_budget
        temperature = S.start_temp * (S.end_temp / S.start_temp) ** progress

        neighbour_sol = generate_neighbour(
            S.current_solution, L.size, has_cleared, L.blocked_blocks, rng
        )
        # Either desired fungi produced, or potential wart blocks generated
        neighbour_energy, bm_for_prod = S.optimise_func(L.size.length, L.size.width, L.nylium_type,
                                                        neighbour_sol, L.cycles, L.blocked_blocks)
        bm_req = bm_for_prod < L.wb_per_fungus / WARTS_PER_BM - AVG_BM_TO_GROW_FUNG
        if neighbour_energy > S.current_energy and bm_req or \
           rng.random() < acceptance_probability(S.current_energy, neighbour_energy, temperature):
            S.current_solution = neighbour_sol
            S.current_energy = neighbour_energy
            if bm_req and neighbour_energy > S.optimal_energy:
                S.best_solution = neighbour_sol
                S.optimal_energy = neighbour_energy

        S.iterations += 1
    S.optimal_energy
    return S

def acceptance_probability(current_energy, neighbour_energy, temperature):
    """Calculate the probability of accepting a worse solution."""
    if neighbour_energy > current_energy:
        return 1.0
    else:
        return np.exp((neighbour_energy - current_energy) / temperature)

def generate_neighbour(solution: Any, size: Dimensions, has_cleared: ClearedStatus, 
                       blocked_blocks: List[Tuple[int, int]],
                       rng: Optional[np.random.Generator] = None) -> List[Dispenser]:
    """Generate a new dispenser permutation by altering 1 to all of their coords slightly"""
    if rng is None:
        rng = np.random.default_rng()
    rand_s = rng.integers
    step_h = 1 if size.width != 1 else 0
    step_v = 1 if size.length != 1 else 0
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
            max(0, min(size.length - 1, sol_row + rand_s(-step_h, step_h + 1))),
            max(0, min(size.width - 1, sol_col + rand_s(-step_v, step_v + 1))),
            NULL_TIME, cleared_val
        ]

        # Make sure no two coords can be the same
        else_array = positions[:i] + positions[i+1:]
        while any([new_coords[0], new_coords[1]] == coord[:2] for coord in else_array) or \
              (new_coords[0], new_coords[1]) in blocked_blocks:
            new_coords = [
                max(0, min(size.length - 1, new_coords[0] + rand_s(-step_h, step_h + 1))), 
                max(0, min(size.width - 1, new_coords[1] + rand_s(-step_v, step_v + 1))),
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
    rng: Optional[np.random.Generator] = None
) -> Tuple[float, float, float, float]:
    """Calculate the starting temperature for the simulated annealing algorithm."""
    # Find the lowest energy point
    if rng is None:
        rng = np.random.default_rng()
    rand_s = rng.integers
    lowest_energy = get_lowest_energy(L, optimise_func)

    # Create a valid set of coords by passing it through generate_neighbour
    average_solutions = []
    trials = 300 * L.num_disps if optimise_func == fast_calc_fung_dist else 150 * L.num_disps
    for _ in range(trials):
        coords = [
            Dispenser(
                rand_s(0, L.size.width), rand_s(0, L.size.length), NULL_TIME, UNCLEARED
            ) for _ in range(L.num_disps)
        ]
        average_solutions.append(
            generate_neighbour(coords, L.size, has_cleared, L.blocked_blocks, rng)
        )
    
    # Calculate the average energy of the initial solution
    avg_energy = np.mean([
        optimise_func(
            L.size.length, L.size.width, L.nylium_type, average_solutions[i], L.cycles, 
            L.blocked_blocks
        )[0] for i in range(trials)
    ])

    high_energy_change = avg_energy - lowest_energy
    start_temperature = -high_energy_change / np.log(ACCEPTANCE_RATE)
    end_temperature = -high_energy_change / np.log(REJECTION_POINT)
    return start_temperature, end_temperature, lowest_energy, avg_energy

def get_lowest_energy(L: PlayerlessCore, optimise_func: Callable) -> float:
    """
    Get the lowest energy point of the optimisation space. I.e. the worst dispenser layout possible.
    """
    # Worst case energy with a single blocked block is every dispenser on a blocked block, 0:
    if len(L.blocked_blocks) > 0:
        return 0
    # Otherwise just chuck up all the dispensers in the top left corner
    return optimise_func(
        L.size.length, L.size.width, L.nylium_type,
        [Dispenser(0, 0, NULL_TIME, UNCLEARED) for _ in range(L.num_disps)],
        L.cycles,
        L.blocked_blocks
    )[0]

######################################
# Research and development functions #
######################################
def output_results(length, width, optimal_func, solution, start_time):
    """Output the results of the optimisation."""
    # print("Time taken:", time.time() - start_time)
    best_coords = np.array(solution)
    # print("Optimal value: ", optimal_func(solution))
    # Print the location of max_rates_coords in a grid on terminal
    for row in range(length):
        for col in range(width):
            if [row, col] in solution:
                print(f'[{solution.index([row, col])}]', end='')
            else:
                print('[ ]', end='')
        # print()
    # print()
    
def run_optimisation(length, width):
    """Run the optimisation for 1 to 10 dispensers and write the results to an Excel file."""
    results = pd.DataFrame(columns=["Num_Dispensers", "Lowest_Energy",
                                    "Average_Energy", "Start_Temperature"])

    for num_dispensers in range(1, 11):
        start_temperature, end_temperature, lowest_energy, avg_energy = \
            calculate_temp_bounds(num_dispensers, length, width)
        results = pd.concat([results, pd.DataFrame([{
            "Num_Dispensers": num_dispensers, 
            "Lowest_Energy": lowest_energy, 
            "Average_Energy": avg_energy, 
            "Start_Temperature": start_temperature,
            "End_Temperature": end_temperature}], index=[0])], ignore_index=True)

    results.to_excel("optimisation_results.xlsx", index=False)

def plot_cooling_rate_data():
    """Analyse how different cooling rates affect accuracy using plotted emperical data."""
    num_dispensers = [5,6]
    cooling_rates = [0.9995, 0.9999]

    # Create a DataFrame to store the results
    df = pd.DataFrame(columns=["Num_Dispensers", "Cooling_Rate", "Mean_Value", 
                               "Actual_Value", "Accuracy"])

    for disp in num_dispensers:
        for rate in cooling_rates:
            # print("\nDispenser", disp, "'s cooling rate:", rate)
            results = []
            for _ in range((100*disp)//3):
                result, *_ = start_optimisation(disp, rate)
                results.append(result)
            mean_value = np.mean(results)
            mogged_rate = 0.999995 if disp >= 5 else 0.9995
            actual_value, *_ = start_optimisation(disp, mogged_rate)
            # print("Mean value:", mean_value)
            # print("Actual value:", actual_value)
            # print("Accuracy:", mean_value / actual_value)

            # Add the results to the DataFrame
            df = pd.concat([df, pd.DataFrame([{
                "Num_Dispensers": disp, 
                "Cooling_Rate": rate, 
                "Mean_Value": mean_value, 
                "Actual_Value": actual_value, 
                "Accuracy": mean_value / actual_value}], index=[0])], ignore_index=True)

    # Write the DataFrame to an Excel file
    df.to_excel("cooling_rate_data.xlsx", index=False)

if __name__ == "__main__":
    for i in range(1, 11):
        start_optimisation(i, 5)
