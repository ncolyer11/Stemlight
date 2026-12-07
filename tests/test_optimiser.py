"""Tests for the simulated annealing dispenser optimiser."""
import itertools

import numpy as np
import pytest

from src.assets.constants import CRIMSON, WARPED, UNCLEARED
from src.assets.data_classes import Dimensions, Dispenser, PlayerlessCore
from src.Fast_Dispenser_Distribution import fast_calc_fung_dist
from src.Stochastic_Optimisation import (
    acceptance_probability,
    generate_neighbour,
    meets_bm_requirement,
    random_free_cells,
    start_optimisation,
)

ITERATIONS = 3000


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
    """Best feasible energy over every ordered placement of the dispensers (independent oracle)."""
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


@pytest.mark.parametrize(
    "nylium, num_disps, length, width, blocked",
    [
        (CRIMSON, 2, 4, 4, []),
        (WARPED, 1, 3, 3, []),
        (CRIMSON, 2, 3, 3, [(1, 1)]),      # blocked block
    ],
    ids=["crimson_4x4", "warped_3x3", "blocked_centre"],
)
def test_sa_matches_brute_force(nylium, num_disps, length, width, blocked):
    L = make_core(num_disps, length, width, nylium, blocked=blocked)
    expected = brute_force_best(L)
    assert expected > 0
    solution, energy, iterations = start_optimisation(L, seed=3, max_iterations=ITERATIONS, restarts=1)
    assert iterations == ITERATIONS and len(solution) == num_disps
    assert energy >= 0.98 * expected
    assert energy <= expected + 1e-9  # can never beat the true optimum
    # The reported energy has to be the real energy of the returned layout
    assert fast_calc_fung_dist(length, width, nylium, solution, 1, blocked)[0] == pytest.approx(energy)
    assert all((d.row, d.col) not in blocked for d in solution)


def test_same_seed_is_deterministic_and_more_restarts_are_no_worse():
    L = make_core(2, 4, 4)
    first = start_optimisation(L, seed=7, max_iterations=600, restarts=1)
    assert first == start_optimisation(L, seed=7, max_iterations=600, restarts=1)
    two = start_optimisation(L, seed=7, max_iterations=600, restarts=2)
    assert two == start_optimisation(L, seed=7, max_iterations=600, restarts=2)
    assert two[1] >= first[1] and two[2] == 2 * 600


def test_time_budget_is_respected():
    import time
    L = make_core(2, 4, 4, run_time=0.3)
    start = time.perf_counter()
    _, _, iterations = start_optimisation(L, seed=0, restarts=1)
    assert 0.25 <= time.perf_counter() - start < 2.5
    assert iterations > 0


def test_neighbours_stay_valid_and_move_one_step():
    rng = np.random.default_rng(0)
    for blocked in ([], [(0, 0), (2, 3)]):
        size = Dimensions(4, 5)
        solution = [Dispenser(r, c, 0, UNCLEARED) for r, c in random_free_cells(size, blocked, [], 5, rng)]
        for _ in range(200):
            solution = generate_neighbour(solution, size, False, blocked, rng)
            coords = [(d.row, d.col) for d in solution]
            assert len(set(coords)) == 5
            assert all(0 <= r < size.length and 0 <= c < size.width and (r, c) not in blocked
                       for r, c in coords)
    # rng is optional
    assert len(generate_neighbour([Dispenser(0, 0, 0, UNCLEARED), Dispenser(1, 1, 0, UNCLEARED)],
                                  Dimensions(3, 3), False, [])) == 2

    # On a 1-wide strip a dispenser steps along the strip only, by at most one block
    for length, width in [(9, 1), (1, 9)]:
        start = [Dispenser(length // 2, width // 2, 0, UNCLEARED)]
        seen = {(n.row, n.col) for n in (generate_neighbour(start, Dimensions(length, width), False, [], rng)[0]
                                         for _ in range(200))}
        pos = lambda p: p[0] if length > 1 else p[1]
        off = lambda p: p[1] if length > 1 else p[0]
        assert {pos(p) for p in seen} == {max(length, width) // 2 + k for k in (-1, 0, 1)}
        assert {off(p) for p in seen} == {0}


def test_degenerate_and_infeasible_inputs_terminate():
    # 2x2 with one block blocked leaves exactly 3 free cells for 3 dispensers
    sol, _, _ = start_optimisation(make_core(3, 2, 2, blocked=[(1, 1)]), seed=0, max_iterations=200, restarts=1)
    assert not sol or sorted((d.row, d.col) for d in sol) == [(0, 0), (0, 1), (1, 0)]
    # a single-column grid used to spin forever in the collision loop
    sol, _, iterations = start_optimisation(make_core(2, 3, 1), seed=0, max_iterations=100, restarts=1)
    assert iterations == 100 and len(sol) in (0, 2)
    # more dispensers than cells / no dispensers
    assert start_optimisation(make_core(5, 2, 2), seed=0, max_iterations=50, restarts=1) == ([], 0, 0)
    assert start_optimisation(make_core(0, 4, 4)) == ([], 0, 0)
    # Needing less than 1 wart block per fungus can never be met
    assert start_optimisation(make_core(2, 4, 4, wb_per_fungus=1), seed=0, max_iterations=300,
                              restarts=1) == ([], 0, 300)
    # On 1x1, 8/9 of the foliage misses the grid: wb=120 is infeasible, wb=150 is fine
    assert start_optimisation(make_core(1, 1, 1), seed=1, max_iterations=50, restarts=1) == ([], 0, 50)
    sol, energy, iterations = start_optimisation(make_core(1, 1, 1, wb_per_fungus=150), seed=1,
                                                 max_iterations=50, restarts=1)
    assert iterations == 50 and len(sol) == 1 and energy > 0


def test_acceptance_probability_is_metropolis():
    assert acceptance_probability(1.0, 2.0, 0.5) == 1.0           # improvements always accepted
    assert acceptance_probability(2.0, 1.0, 0.0) == 0.0           # frozen: worse never accepted
    assert acceptance_probability(2.0, 1.0, 0.5) == pytest.approx(np.exp(-2.0))
    # worse moves are likelier when hot, and small drops are likelier than big ones
    assert acceptance_probability(2.0, 1.0, 1.0) > acceptance_probability(2.0, 1.0, 0.1)
    assert acceptance_probability(2.0, 1.5, 0.5) > acceptance_probability(2.0, 1.0, 0.5)
