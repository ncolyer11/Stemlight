"""Tests for the simulated annealing dispenser optimiser."""
import itertools

import numpy as np
import pytest

from src.Assets.constants import CRIMSON, WARPED, UNCLEARED
from src.Assets.data_classes import Dimensions, Dispenser, PlayerlessCore
from src.Fast_Dispenser_Distribution import fast_calc_fung_dist
from src.Stochastic_Optimisation import (
    generate_neighbour,
    meets_bm_requirement,
    random_free_cells,
    start_optimisation,
)

ITERATIONS = 4000


def make_core(num_disps, length, width, nylium=CRIMSON, blocked=None, wb_per_fungus=120,
              run_time=1, cycles=1):
    """Build a PlayerlessCore the same way the frontend does before optimising."""
    return PlayerlessCore(
        num_disps=num_disps,
        disp_coords=[Dispenser(0, 0, t, UNCLEARED) for t in range(num_disps)],
        size=Dimensions(length, width),
        nylium_type=nylium,
        cycles=cycles,
        blocked_blocks=blocked or [],
        wb_per_fungus=wb_per_fungus,
        blast_chamber_effic=1.0,
        run_time=run_time,
        additional_property=False,
    )


def brute_force_best(L):
    """Best feasible energy over every ordered placement of the dispensers."""
    cells = [(r, c) for r in range(L.size.length) for c in range(L.size.width)
             if (r, c) not in L.blocked_blocks]
    best = 0.0
    for layout in itertools.permutations(cells, L.num_disps):
        disps = [Dispenser(r, c, 0, UNCLEARED) for r, c in layout]
        energy, bm = fast_calc_fung_dist(L.size.length, L.size.width, L.nylium_type, disps,
                                         L.cycles, L.blocked_blocks)
        if meets_bm_requirement(L, bm) and energy > best:
            best = energy
    return best


def energy_of(L, solution):
    return fast_calc_fung_dist(L.size.length, L.size.width, L.nylium_type, solution, L.cycles,
                               L.blocked_blocks)[0]


@pytest.mark.parametrize("nylium", [CRIMSON, WARPED])
@pytest.mark.parametrize("num_disps, length, width", [(1, 3, 3), (2, 4, 4)])
def test_matches_brute_force(nylium, num_disps, length, width):
    L = make_core(num_disps, length, width, nylium)
    expected = brute_force_best(L)
    assert expected > 0
    solution, energy, iterations = start_optimisation(
        L, seed=3, max_iterations=ITERATIONS, restarts=1
    )
    assert iterations == ITERATIONS
    assert len(solution) == num_disps
    assert energy >= 0.98 * expected
    # The reported energy has to be the real energy of the returned layout
    assert energy_of(L, solution) == pytest.approx(energy)


@pytest.mark.parametrize("length, width", [(6, 1), (1, 6)])
def test_matches_brute_force_on_a_strip(length, width):
    L = make_core(2, length, width)
    expected = brute_force_best(L)
    assert expected > 0
    solution, energy, _ = start_optimisation(L, seed=3, max_iterations=ITERATIONS, restarts=1)
    assert energy >= 0.98 * expected


@pytest.mark.parametrize("length, width", [(9, 1), (1, 9)])
def test_dispensers_move_along_a_strip_but_not_across_it(length, width):
    rng = np.random.default_rng(0)
    start = [Dispenser(length // 2, width // 2, 0, UNCLEARED)]
    rows, cols = set(), set()
    for _ in range(300):
        neighbour = generate_neighbour(start, Dimensions(length, width), False, [], rng)[0]
        rows.add(int(neighbour.row))
        cols.add(int(neighbour.col))
    # one step either side of the start along the long axis, nothing on the short one
    if length > 1:
        assert rows == {length // 2 - 1, length // 2, length // 2 + 1} and cols == {0}
    else:
        assert cols == {width // 2 - 1, width // 2, width // 2 + 1} and rows == {0}


def test_matches_brute_force_with_blocked_block():
    L = make_core(2, 3, 3, CRIMSON, blocked=[(1, 1)])
    expected = brute_force_best(L)
    solution, energy, _ = start_optimisation(L, seed=1, max_iterations=ITERATIONS, restarts=1)
    assert energy >= 0.98 * expected
    assert all((d.row, d.col) != (1, 1) for d in solution)


def test_same_seed_is_deterministic():
    L = make_core(3, 5, 5)
    first = start_optimisation(L, seed=7, max_iterations=1500, restarts=1)
    second = start_optimisation(L, seed=7, max_iterations=1500, restarts=1)
    assert first == second


def test_parallel_restarts_are_deterministic_and_no_worse_than_one():
    L = make_core(2, 4, 4)
    single = start_optimisation(L, seed=5, max_iterations=800, restarts=1)
    first = start_optimisation(L, seed=5, max_iterations=800, restarts=2)
    second = start_optimisation(L, seed=5, max_iterations=800, restarts=2)
    assert first == second
    assert first[1] >= single[1]
    assert first[2] == 2 * 800


def test_time_budget_is_respected():
    import time
    L = make_core(2, 4, 4, run_time=1)
    start = time.perf_counter()
    _, _, iterations = start_optimisation(L, seed=0, restarts=1)
    assert 0.9 <= time.perf_counter() - start < 3
    assert iterations > 0


@pytest.mark.parametrize("blocked", [[], [(0, 0), (2, 3)]])
def test_neighbours_stay_valid(blocked):
    size = Dimensions(4, 5)
    rng = np.random.default_rng(0)
    solution = [Dispenser(r, c, 0, UNCLEARED)
                for r, c in random_free_cells(size, blocked, [], 5, rng)]
    for _ in range(300):
        solution = generate_neighbour(solution, size, False, blocked, rng)
        coords = [(d.row, d.col) for d in solution]
        assert len(coords) == 5
        assert len(set(coords)) == len(coords)
        for row, col in coords:
            assert 0 <= row < size.length and 0 <= col < size.width
            assert (row, col) not in blocked


def test_neighbour_without_rng_still_works():
    solution = [Dispenser(0, 0, 0, UNCLEARED), Dispenser(1, 1, 0, UNCLEARED)]
    assert len(generate_neighbour(solution, Dimensions(3, 3), False, [])) == 2


def test_no_hang_when_dispensers_fill_every_free_cell():
    # 2x2 grid with one blocked block leaves exactly 3 free cells for 3 dispensers
    blocked = [(1, 1)]
    L = make_core(3, 2, 2, blocked=blocked)
    solution, energy, _ = start_optimisation(L, seed=0, max_iterations=200, restarts=1)
    if solution:
        assert sorted((d.row, d.col) for d in solution) == [(0, 0), (0, 1), (1, 0)]


def test_no_hang_on_single_column_grid():
    # A step of 0 along an axis used to make the collision loop spin forever
    L = make_core(2, 3, 1)
    solution, _, iterations = start_optimisation(L, seed=0, max_iterations=100, restarts=1)
    assert iterations == 100
    assert len(solution) in (0, 2)


def test_more_dispensers_than_free_cells_returns_nothing():
    L = make_core(5, 2, 2)
    assert start_optimisation(L, seed=0, max_iterations=50, restarts=1) == ([], 0, 0)


def test_zero_dispensers_returns_three_values():
    L = make_core(0, 4, 4)
    result = start_optimisation(L)
    assert len(result) == 3
    assert result == ([], 0, 0)


def test_infeasible_efficiency_returns_empty_list():
    # Needing less than 1 wart block per fungus can never be met
    L = make_core(2, 4, 4, wb_per_fungus=1)
    solution, energy, iterations = start_optimisation(
        L, seed=0, max_iterations=300, restarts=1
    )
    assert solution == []
    assert energy == 0
    assert iterations == 300
