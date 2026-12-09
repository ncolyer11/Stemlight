"""Checks the windowed fitness functions against the original full-grid implementations
(kept verbatim in tests/reference_impl.py)."""
import random

import numpy as np
import pytest

import reference_impl as ref
from src import Fast_Dispenser_Distribution as fast
from src.assets.constants import CLEARED, CRIMSON, UNCLEARED, WARPED
from src.assets.data_classes import Dispenser

RTOL = 1e-12
ATOL = 1e-12


def random_case(rnd, length, width, max_disps=None):
    cells = [(r, c) for r in range(length) for c in range(width)]
    n_disps = rnd.randint(1, min(len(cells), max_disps or 12))
    disp_cells = rnd.sample(cells, n_disps)
    disps = [Dispenser(r, c, i, rnd.choice([CLEARED, UNCLEARED]))
             for i, (r, c) in enumerate(disp_cells)]
    # Blocked blocks may repeat, but none holds a dispenser: that one can't fire, which the reference doesn't know
    free = [cell for cell in cells if cell not in disp_cells]
    blocked = [rnd.choice(free) for _ in range(rnd.randint(0, min(len(free), 8)))] if free else []
    return disps, blocked


def for_reference(nylium, disps):
    """The reference predates the Crimson cleared rules, so compare Crimson with nothing cleared."""
    if nylium == WARPED:
        return disps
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


@pytest.mark.parametrize("nylium", [CRIMSON, WARPED])
def test_dispenser_on_a_blocked_block_never_fires(nylium):
    """A dispenser under a blocked block can't bone meal anything, so it's as if it weren't there."""
    from src.backend import calculate_distribution
    from src.assets.constants import SOLVER_EXACT, SOLVER_KIRKWOOD, SOLVER_LIGHT
    from src.assets.data_classes import Dimensions, PlayerlessCore

    placed = [Dispenser(2, 2, 0, UNCLEARED), Dispenser(2, 3, 1, UNCLEARED), Dispenser(0, 0, 2, CLEARED)]
    others = [placed[0], placed[2]]
    for solver in ((SOLVER_LIGHT, SOLVER_KIRKWOOD, SOLVER_EXACT) if nylium == CRIMSON else (SOLVER_LIGHT,)):
        grids = []
        for disps, blocked in ((placed, [(2, 3)]), (others, [(2, 3)])):
            core = PlayerlessCore(len(disps), disps, Dimensions(5, 5), nylium, 3, blocked, 120.0, 1.0, 1.0,
                                  False, solver_type=solver)
            out = calculate_distribution(core)
            grids.append((out.total_foliage_grid, out.bm_for_prod, out.disp_bm_used))
        assert np.allclose(grids[0][0], grids[1][0], rtol=0, atol=1e-12)
        assert grids[0][1] == pytest.approx(grids[1][1], abs=1e-12)
        assert grids[0][2][1] == 0.0


def _reference_warped_hf_with_twisting_grid():
    """The reference warped_calc_hf_dist with the twisting_grid definition added (it can't run
    without it) and the twisting vine compost deduction added."""
    import inspect
    import textwrap
    source = inspect.getsource(ref.warped_calc_hf_dist)
    anchor = "    sprouts_grid = np.zeros((p_length, p_width))\n"
    assert anchor in source
    source = source.replace(anchor, anchor + "    twisting_grid = np.zeros((p_length, p_width))\n")
    # the old compost line also never deducted the 2/3 of twisting vines that don't drop
    old_compost = "(np.sum(foliage_grid - des_fungi_grid - sprouts_grid))"
    assert old_compost in source
    source = source.replace(
        old_compost, "(np.sum(foliage_grid - des_fungi_grid - sprouts_grid - 2 * twisting_grid / 3))"
    )
    namespace = dict(vars(ref))
    exec(textwrap.dedent(source), namespace)
    return namespace["warped_calc_hf_dist"]


# Only square grids for the hf (wart block) functions: the heatmap part of fast_calc_hf_dist swaps
# length and width, so it raises IndexError on non-square grids (in the reference too).
def test_hf_dist_matches_reference():
    fixed_warped_ref = _reference_warped_hf_with_twisting_grid()
    for size in (1, 5, 8, 10):
        rnd = random.Random(size * 100 + size)
        for _ in range(3):
            disps, blocked = random_case(rnd, size, size, max_disps=6)
            cycles = rnd.randint(1, 5)
            crimson = for_reference(CRIMSON, disps)
            assert_same(fast.fast_calc_hf_dist(size, size, CRIMSON, crimson, cycles, blocked),
                        ref.fast_calc_hf_dist(size, size, CRIMSON, crimson, cycles, blocked))
            new_w = fast.warped_calc_hf_dist(size, size, disps, cycles, blocked)
            assert_same(new_w, fixed_warped_ref(size, size, disps, cycles, blocked))
            assert fast.fast_calc_hf_dist(size, size, WARPED, disps, cycles, blocked) == new_w
            # both warped functions run the same foliage loop, so they cost bone meal the same
            assert new_w[1] == pytest.approx(
                fast.warped_calc_fung_dist(size, size, disps, cycles, blocked)[1], rel=1e-9, abs=1e-12)


def test_heatmap_npz_matches_old_python_module():
    import os
    from src.assets import heatmap_data, heatmap_loader

    names = ("heatmap_array", "heatmap_array_xyz", "compressed_heatmap_array")
    with np.load(os.path.join(os.path.dirname(heatmap_loader.__file__), "heatmap_data.npz")) as npz:
        assert sorted(npz.files) == sorted(names)
        for name in names:
            old = np.asarray(getattr(heatmap_data, name))
            new = getattr(heatmap_loader, name)
            assert new.dtype == old.dtype and new.shape == old.shape
            assert np.array_equal(new, old) and np.array_equal(npz[name], old)
