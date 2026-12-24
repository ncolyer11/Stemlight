"""Checks the windowed fitness functions against the original full-grid implementations
(kept verbatim in tests/reference_impl.py)."""
import random
from dataclasses import replace

import numpy as np
import pytest

import reference_impl as ref
from src.model import foliage_grid as fast
from src.core.constants import (
    CLEARED, CRIMSON, FOLIAGE_PER_BM, TWISTING_COMPOST_WEIGHT, TWISTING_SEL_CHANCE, UNCLEARED, WARPED,
)
from src.core.data_classes import Dimensions, Dispenser, PlayerlessCore
from src.model.foliage import calculate_distribution

RTOL = 1e-12
ATOL = 1e-12


def random_case(rnd, length, width, max_disps=None):
    cells = [(r, c) for r in range(length) for c in range(width)]
    n_disps = rnd.randint(1, min(len(cells), max_disps or 12))
    disp_cells = rnd.sample(cells, n_disps)
    disps = [Dispenser(r, c, i, rnd.choice([CLEARED, UNCLEARED]))
             for i, (r, c) in enumerate(disp_cells)]
    # Blocked blocks may repeat, but never hold a dispenser, as the grid doesn't allow it
    free = [cell for cell in cells if cell not in disp_cells]
    blocked = [rnd.choice(free) for _ in range(rnd.randint(0, min(len(free), 8)))] if free else []
    return disps, blocked


def for_reference(nylium, disps):
    """The reference predates both nyliums' cleared rules, so compare with nothing cleared."""
    return [Dispenser(d.row, d.col, d.timestamp, UNCLEARED) for d in disps]


def assert_same(new, old):
    assert len(new) == len(old)
    for a, b in zip(new, old):
        assert np.allclose(a, b, rtol=RTOL, atol=ATOL), (new, old)


SHAPES = [(5, 5), (16, 16), (3, 11), (11, 3), (1, 9), (9, 1), (1, 1), (2, 2), (7, 4), (4, 7),
          (30, 30), (6, 25)]


@pytest.mark.parametrize("nylium", [CRIMSON, WARPED])
def test_fung_dist_matches_reference(nylium):
    """Random layouts (incl. blocked blocks on dispensers, duplicates, cleared) on many shapes."""
    for length, width in SHAPES:
        rnd = random.Random(length * 1000 + width * 10 + nylium)
        for _ in range(15):
            disps, blocked = random_case(rnd, length, width)
            disps = for_reference(nylium, disps)
            cycles = rnd.randint(1, 5)
            new = fast.fast_calc_fung_dist(length, width, nylium, disps, cycles, blocked)
            old = ref.fast_calc_fung_dist(length, width, nylium, disps, cycles, blocked)
            assert_same(new, old)


def test_warped_cleared_dispenser_uses_the_jam_chance():
    """A cleared Warped block grows fungi at 40% * 13% on the edge and never inside, counted every cycle."""
    centre = fast.warped_calc_fung_dist(5, 5, [Dispenser(2, 2, 0, CLEARED)], 100, [])[0]
    assert centre == pytest.approx(1.8166, abs=1e-3)  # was 1.9016 when the cleared block kept the full 13%
    one_cycle = lambda row, col: fast.warped_calc_fung_dist(5, 5, [Dispenser(row, col, 0, CLEARED)], 1, [])[0]
    uncleared = fast.warped_calc_fung_dist(5, 5, [Dispenser(0, 2, 0, UNCLEARED)], 1, [])[0]
    assert 0 < one_cycle(0, 2) < uncleared


def test_warped_clearing_keeps_what_was_cleared_and_cleared_blocks_skip_gamma():
    """1x1 cleared: every cycle is the same, so ten of them place ten cycles' worth (clearing used to drop all but
    one from the compost), and finite post-round growth doesn't touch the cleared block's jam chance."""
    s = 1 - (8 / 9) ** 9  # foliage from one firing on the dispenser's own block, then sprouts, then vines
    vines = (1 - s) ** 2 * TWISTING_SEL_CHANCE
    fungi = 0.4 * 0.13 * s
    core = PlayerlessCore(1, [Dispenser(0, 0, 0, CLEARED)], Dimensions(1, 1), WARPED, 10, [], 1e6, 1.0, 5, False)
    bm = 10 - 10 * (s + vines * TWISTING_COMPOST_WEIGHT - fungi) / FOLIAGE_PER_BM
    assert fast.warped_calc_fung_dist(1, 1, core.disp_coords, 10, []) == pytest.approx((10 * fungi, bm), rel=1e-12)
    out = calculate_distribution(core)
    assert out.total_foliage_grid[0, 0] == pytest.approx(10 * (s + (1 - s) * s + vines), rel=1e-12)
    assert out.total_des_fungi_grid[0, 0] == pytest.approx(10 * fungi, rel=1e-12)
    assert out.bm_for_prod == pytest.approx(10)

    core = replace(core, cycles=1, post_growth_cycles=0)  # gamma_0 = 0.4 would give 0.0136
    assert fast.warped_calc_fung_dist(1, 1, core.disp_coords, 1, [], post_growth_cycles=0)[0] == pytest.approx(fungi)
    assert calculate_distribution(core).total_des_fungi_grid[0, 0] == pytest.approx(fungi)


@pytest.mark.parametrize("nylium", [CRIMSON, WARPED])
def test_fung_dist_edges_corners_and_blocked_blocks(nylium):
    length, width = 6, 9
    corners = [(0, 0), (0, width - 1), (length - 1, 0), (length - 1, width - 1)]
    edges = [(0, 4), (length - 1, 4), (3, 0), (3, width - 1)]
    for cells in (corners, edges, corners + edges):
        for cleared in (CLEARED, UNCLEARED):
            disps = for_reference(nylium, [Dispenser(r, c, i, cleared) for i, (r, c) in enumerate(cells)])
            for cycles in (1, 2, 4):
                assert_same(fast.fast_calc_fung_dist(length, width, nylium, disps, cycles, [(0, 1)]),
                            ref.fast_calc_fung_dist(length, width, nylium, disps, cycles, [(0, 1)]))

    disps = for_reference(nylium, [Dispenser(2, 2, 0, UNCLEARED), Dispenser(2, 3, 1, CLEARED)])
    for blocked in ([], [(1, 2)], [(1, 2), (3, 3)], [(0, 0), (4, 4)]):
        assert_same(fast.fast_calc_fung_dist(5, 5, nylium, disps, 3, blocked),
                    ref.fast_calc_fung_dist(5, 5, nylium, disps, 3, blocked))

    # a dispenser on a blocked block is refused by every model, never fired or skipped
    for solver in (fast.SOLVER_LIGHT, fast.SOLVER_KIRKWOOD, fast.SOLVER_EXACT):
        with pytest.raises(ValueError, match="Dispenser cannot be placed on a blocked block"):
            fast.fast_calc_fung_dist(5, 5, nylium, disps, 3, [(2, 3)], solver_type=solver)


def _reference_warped_hf_with_twisting_grid():
    """The reference warped_calc_hf_dist with the twisting_grid definition added (it can't run
    without it) and the twisting vine compost deduction added."""
    import inspect
    import textwrap
    source = inspect.getsource(ref.warped_calc_hf_dist)
    anchor = "    sprouts_grid = np.zeros((p_length, p_width))\n"
    assert anchor in source
    source = source.replace(anchor, anchor + "    twisting_grid = np.zeros((p_length, p_width))\n")
    # the old compost line also never deducted the twisting vines that don't drop (2/3) or compost at 50% (the rest)
    old_compost = "(np.sum(foliage_grid - des_fungi_grid - sprouts_grid))"
    assert old_compost in source
    source = source.replace(
        old_compost, "(np.sum(foliage_grid - des_fungi_grid - sprouts_grid - (1 - TWISTING_COMPOST_WEIGHT) * twisting_grid))"
    )
    namespace = dict(vars(ref))
    exec(textwrap.dedent(source), namespace)
    return namespace["warped_calc_hf_dist"]


def test_hf_dist_runs_on_non_square_grids():
    for length, width in ((3, 6), (6, 3)):
        disps = [Dispenser(1, 2, 0, UNCLEARED), Dispenser(length - 1, width - 1, 1, UNCLEARED)]
        for nylium in (CRIMSON, WARPED):
            wb, bm = fast.fast_calc_hf_dist(length, width, nylium, disps, 2, [])
            assert wb > 0 and np.isfinite(bm)


# The reference raises IndexError on non-square grids, so the comparison with it stays on square ones.
def test_hf_dist_matches_reference():
    fixed_warped_ref = _reference_warped_hf_with_twisting_grid()
    for size in (1, 5, 8, 10):
        rnd = random.Random(size * 100 + size)
        for _ in range(3):
            disps, blocked = random_case(rnd, size, size, max_disps=6)
            cycles = rnd.randint(1, 5)
            disps = for_reference(CRIMSON, disps)
            assert_same(fast.fast_calc_hf_dist(size, size, CRIMSON, disps, cycles, blocked),
                        ref.fast_calc_hf_dist(size, size, CRIMSON, disps, cycles, blocked))
            new_w = fast.warped_calc_hf_dist(size, size, disps, cycles, blocked)
            assert_same(new_w, fixed_warped_ref(size, size, disps, cycles, blocked))
            assert fast.fast_calc_hf_dist(size, size, WARPED, disps, cycles, blocked) == new_w
            # both warped functions run the same foliage loop, so they cost bone meal the same
            assert new_w[1] == pytest.approx(
                fast.warped_calc_fung_dist(size, size, disps, cycles, blocked)[1], rel=1e-9, abs=1e-12)


def test_heatmap_npz_matches_old_python_module():
    import os
    from tools import heatmap_data
    from src.model import heatmap_loader

    names = ("heatmap_array", "heatmap_array_xyz", "compressed_heatmap_array")
    with np.load(os.path.join(os.path.dirname(os.path.dirname(heatmap_loader.__file__)), "assets", "heatmap_data.npz")) as npz:
        assert sorted(npz.files) == sorted(names)
        for name in names:
            old = np.asarray(getattr(heatmap_data, name))
            new = getattr(heatmap_loader, name)
            assert new.dtype == old.dtype and new.shape == old.shape
            assert np.array_equal(new, old) and np.array_equal(npz[name], old)


def test_distribution_keeps_layout_order_and_matches_dispensers():
    from src.core.data_classes import Dimensions, PlayerlessCore
    from src.model.foliage import calculate_fungus_distribution

    # List order differs from firing order (timestamps)
    disps = [Dispenser(1, 1, 2, UNCLEARED), Dispenser(3, 3, 0, UNCLEARED), Dispenser(1, 2, 1, UNCLEARED)]
    core = PlayerlessCore(
        num_disps=3, disp_coords=disps, size=Dimensions(5, 5), nylium_type=CRIMSON, cycles=2,
        blocked_blocks=[], wb_per_fungus=1e6, blast_chamber_effic=1.0, run_time=1,
        additional_property=False)
    before = list(core.disp_coords)
    out = calculate_fungus_distribution(core)
    assert core.disp_coords == before
    assert [(d.row, d.col) for d in out.disp_coords] == [(3, 3), (1, 2), (1, 1)]
    for i, d in enumerate(out.disp_coords):
        # each dispenser's own foliage lands around itself
        assert out.disp_foliage_grids[i, 0, d.row, d.col] > 0
        assert out.disp_foliage_grids[i].sum(axis=0)[max(0, d.row - 2):d.row + 3, max(0, d.col - 2):d.col + 3].sum() \
            == pytest.approx(out.disp_foliage_grids[i].sum())


@pytest.mark.parametrize("light", [False, True])
def test_batched_y1_orders_match_calc_crimson_grid(light):
    import itertools
    from src.model.batch_orders_y1 import score_all_orders_y1
    from src.optimiser.bnb import _KirkwoodGridEngine, _LightGridEngine, _to_dispensers

    solver = fast.SOLVER_LIGHT if light else fast.SOLVER_KIRKWOOD
    length, width, blocked, cycles, post_growth = 4, 5, [7], 3, 1
    engine = (_LightGridEngine if light else _KirkwoodGridEngine)(length, width, blocked)
    raw = (0, 4, 12, 13)
    cleared = {0, 12}
    orders, fungi, bm, compost = score_all_orders_y1(
        engine, [engine.raw_to_act[r] for r in raw], cycles, tuple(engine.raw_to_act[r] for r in cleared),
        True, True, post_growth)
    for i, cells in enumerate(orders):
        disps = _to_dispensers(tuple(engine.cells[c] for c in cells), width, cleared)
        grid, want_bm, steps = fast.calc_crimson_grid(
            length, width, disps, cycles, [(1, 2)], solver_type=solver, return_per_step=True,
            wart_occlusion=True, root_popping=True)
        want = float(np.sum(steps * fast.crimson_fungus_chances_per_cycle(length, width, disps, cycles, post_growth)[None]))
        assert fungi[i] == pytest.approx(want, abs=1e-12)
        assert bm[i] == pytest.approx(want_bm, abs=1e-12)
        assert compost[i] == pytest.approx(float(grid.sum()) - want, abs=1e-12)


@pytest.mark.parametrize("nylium", [CRIMSON, WARPED])
def test_unlimited_stems_per_round_matches_post_growth_zero(nylium):
    from src.model.foliage import calc_3d_stems_harvested_and_warts, calc_stems_before_reset, calculate_fungus_distribution

    disps = [Dispenser(0, 1, 1, CLEARED), Dispenser(2, 2, 2, UNCLEARED), Dispenser(3, 3, 3, UNCLEARED)]
    core = PlayerlessCore(3, disps, Dimensions(5, 5), nylium, 3, [(4, 4)], 120.0, 0.8, 1, False)
    before_reset = replace(core, post_growth_cycles=0)
    expected = calc_3d_stems_harvested_and_warts(before_reset, calculate_fungus_distribution(before_reset))[1]
    unlimited = calculate_fungus_distribution(core)
    assert calc_stems_before_reset(core, unlimited) == pytest.approx(expected, abs=1e-9)
    assert expected < calc_3d_stems_harvested_and_warts(core, unlimited)[1]
