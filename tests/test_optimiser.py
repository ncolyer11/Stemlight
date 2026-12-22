"""Tests for the simulated annealing dispenser optimiser."""
import itertools

import numpy as np
import pytest

from src.core.constants import CLEARED, CRIMSON, SOLVER_EXACT, WARPED, UNCLEARED
from src.core.settings import get_foliage_collection_effic
from src.core.data_classes import Dimensions, Dispenser, PlayerlessCore
from src.model.foliage_grid import fast_calc_fung_dist
from src.optimiser.annealing import (
    _eval_with_net_bm,
    acceptance_probability,
    generate_neighbour,
    meets_bm_requirement,
    random_free_cells,
    start_optimisation,
)

ITERATIONS = 3000


def make_core(num_disps, length, width, nylium=CRIMSON, blocked=None, min_net_bm=None,
              run_time=1, cycles=1):
    """Build a PlayerlessCore the same way the frontend does before optimising."""
    return PlayerlessCore(
        num_disps=num_disps,
        disp_coords=[Dispenser(0, 0, t, UNCLEARED) for t in range(num_disps)],
        size=Dimensions(length, width),
        nylium_type=nylium,
        cycles=cycles,
        blocked_blocks=blocked or [],
        wb_per_fungus=1_000_000.0,
        blast_chamber_effic=1.0,
        run_time=run_time,
        additional_property=False,
        min_net_bm=min_net_bm,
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
        if meets_bm_requirement(L, bm, energy) and energy > best:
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


def test_neighbours_stay_valid_and_make_one_change():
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

    # Each step makes one change (so the live view shows a search settling): one dispenser moves, or
    # two swap places in the firing order. Also on 1-wide strips, where moves stay on the strip
    for length, width in [(9, 1), (1, 9), (4, 5)]:
        size = Dimensions(length, width)
        solution = [Dispenser(r, c, 0, UNCLEARED) for r, c in random_free_cells(size, [], [], 3, rng)]
        for _ in range(200):
            neighbour = generate_neighbour(solution, size, False, [], rng)
            before, after = [(d.row, d.col) for d in solution], [(d.row, d.col) for d in neighbour]
            changed = sum(a != b for a, b in zip(before, after))
            assert changed == 1 or (changed == 2 and sorted(before) == sorted(after))
            assert all(0 <= r < length and 0 <= c < width for r, c in after)
            solution = neighbour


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
    # A Net Bone Meal minimum no layout can reach is never met, so nothing is returned
    assert start_optimisation(make_core(2, 4, 4, min_net_bm=100.0), seed=0, max_iterations=300,
                              restarts=1) == ([], 0, 300)
    # On 1x1, 8/9 of the foliage misses the grid: a minimum of 0 is infeasible, while no minimum is fine
    assert start_optimisation(make_core(1, 1, 1, min_net_bm=0.0), seed=1, max_iterations=50, restarts=1) == ([], 0, 50)
    sol, energy, iterations = start_optimisation(make_core(1, 1, 1), seed=1,
                                                 max_iterations=50, restarts=1)
    assert iterations == 50 and len(sol) == 1 and energy > 0


def test_tight_bone_meal_limit_finds_a_layout_within_it():
    # Only tightly packed layouts reach this much Net Bone Meal here. The walk scores layouts
    # below the minimum down instead of chasing them, so it finds one that meets it (on the exact 3D wart blocks)
    L = make_core(6, 5, 5, min_net_bm=4.0)
    solution, energy, _ = start_optimisation(L, seed=0, max_iterations=1000, restarts=1)
    assert len(solution) == 6 and energy > 0
    fungi, bm = fast_calc_fung_dist(5, 5, CRIMSON, solution, 1, [],
                                    compost_effic=get_foliage_collection_effic())
    assert fungi == pytest.approx(energy) and meets_bm_requirement(L, bm, fungi)


def test_annealing_scores_with_the_model_options_under_a_net_bone_meal_minimum():
    """With a Net BM minimum (exact 3D), the walk's fungi and Net BM are the displayed result's, options included."""
    from dataclasses import replace
    from src.model.foliage import calc_net_bm, calculate_fungus_distribution
    from src.optimiser.annealing import _eval_with_net_bm

    disps = [Dispenser(0, 1, 0, 1), Dispenser(2, 2, 1, 0), Dispenser(3, 0, 2, 1)]
    for opts in ({"post_growth_cycles": 0}, {"root_popping": True, "overhead_occluded_layers": 2}):
        L = replace(make_core(3, 4, 4, min_net_bm=-50.0, cycles=4), disp_coords=list(disps), **opts)
        fungi, _, net = _eval_with_net_bm(fast_calc_fung_dist, L, list(disps), L.solver_type)
        assert fungi == pytest.approx(calculate_fungus_distribution(replace(L, disp_coords=list(disps))).total_des_fungi)
        assert net == pytest.approx(calc_net_bm(L, use_linear=False))


def test_acceptance_probability_is_metropolis():
    assert acceptance_probability(1.0, 2.0, 0.5) == 1.0           # improvements always accepted
    assert acceptance_probability(2.0, 1.0, 0.0) == 0.0           # frozen: worse never accepted
    assert acceptance_probability(2.0, 1.0, 0.5) == pytest.approx(np.exp(-2.0))
    # worse moves are likelier when hot, and small drops are likelier than big ones
    assert acceptance_probability(2.0, 1.0, 1.0) > acceptance_probability(2.0, 1.0, 0.1)
    assert acceptance_probability(2.0, 1.5, 0.5) > acceptance_probability(2.0, 1.0, 0.5)


def test_paused_search_does_not_block_another_but_cannot_resume_over_it():
    import queue
    import threading
    from src.optimiser.manager import BackgroundOptimisationJob, OptimiserManager

    def make(jid):
        return BackgroundOptimisationJob(
            job_id=jid, session_key="k", embedded=False, platform_label="x", chosen_mode="bnb", eval_nylium=1,
            nylium_type=1, include_cleared=False, cancel_event=threading.Event(), pause_event=threading.Event(),
            progress_queue=queue.Queue(), start_time=0.0, active_run_time=1,
        )

    mgr = OptimiserManager()
    a, b = make(1), make(2)
    mgr.register_job(a)
    assert mgr.can_start_new()[0] is False
    mgr.toggle_pause(a)
    assert mgr.can_start_new()[0] is True  # a paused search leaves room for another
    mgr.register_job(b)
    assert mgr.toggle_pause(a) is None and a.status == "paused"  # ...but a can't resume while b runs
    mgr.toggle_pause(b)
    assert mgr.toggle_pause(a) is a and a.status == "running" and b.status == "paused"
    mgr.cancel_active(a)
    mgr.mark_delivered(a)
    assert mgr.active_job is b


def test_annealing_never_keeps_a_layout_exact_tracking_cannot_hold():
    """Exact refuses this many overlapping cleared edge dispensers, so the app couldn't show the result: it scores 0."""
    disps = [Dispenser(r, c, 0, CLEARED) for r in range(2) for c in range(6)]
    for min_net_bm in (None, -50.0):
        L = make_core(12, 2, 8, min_net_bm=min_net_bm, cycles=2)
        L.wart_occlusion = L.root_popping = False
        fungi, bm, net = _eval_with_net_bm(fast_calc_fung_dist, L, disps, SOLVER_EXACT)
        assert fungi == 0.0 and not meets_bm_requirement(L, bm, fungi, net_bm=net)
