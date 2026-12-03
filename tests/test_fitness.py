"""Checks the windowed fitness functions against the original full-grid implementations
(kept verbatim in tests/reference_impl.py)."""
import random

import numpy as np
import pytest

import reference_impl as ref
from src import Fast_Dispenser_Distribution as fast
from src.Assets.constants import CLEARED, CRIMSON, UNCLEARED, WARPED
from src.Assets.data_classes import Dispenser

RTOL = 1e-12
ATOL = 1e-12


def random_case(rnd, length, width, max_disps=None):
    cells = [(r, c) for r in range(length) for c in range(width)]
    n_disps = rnd.randint(1, min(len(cells), max_disps or 12))
    disp_cells = rnd.sample(cells, n_disps)
    disps = [Dispenser(r, c, i, rnd.choice([CLEARED, UNCLEARED]))
             for i, (r, c) in enumerate(disp_cells)]
    # Blocked blocks may overlap dispensers and may repeat, that's all fine
    blocked = [rnd.choice(cells) for _ in range(rnd.randint(0, min(len(cells), 8)))]
    return disps, blocked


def assert_same(new, old):
    assert len(new) == len(old)
    for a, b in zip(new, old):
        assert np.allclose(a, b, rtol=RTOL, atol=ATOL), (new, old)


SHAPES = [(5, 5), (16, 16), (3, 11), (11, 3), (1, 9), (9, 1), (1, 1), (2, 2), (7, 4), (4, 7),
          (30, 30), (6, 25)]


@pytest.mark.parametrize("nylium", [CRIMSON, WARPED])
@pytest.mark.parametrize("length,width", SHAPES)
def test_fung_dist_matches_reference(length, width, nylium):
    rnd = random.Random(length * 1000 + width * 10 + nylium)
    for _ in range(25):
        disps, blocked = random_case(rnd, length, width)
        cycles = rnd.randint(1, 5)
        new = fast.fast_calc_fung_dist(length, width, nylium, disps, cycles, blocked)
        old = ref.fast_calc_fung_dist(length, width, nylium, disps, cycles, blocked)
        assert_same(new, old)


@pytest.mark.parametrize("nylium", [CRIMSON, WARPED])
def test_fung_dist_edges_and_corners(nylium):
    length, width = 6, 9
    corners = [(0, 0), (0, width - 1), (length - 1, 0), (length - 1, width - 1)]
    edges = [(0, 4), (length - 1, 4), (3, 0), (3, width - 1)]
    for cells in (corners, edges, corners + edges):
        for cleared in (CLEARED, UNCLEARED):
            disps = [Dispenser(r, c, i, cleared) for i, (r, c) in enumerate(cells)]
            for cycles in range(1, 6):
                new = fast.fast_calc_fung_dist(length, width, nylium, disps, cycles, [(0, 1)])
                old = ref.fast_calc_fung_dist(length, width, nylium, disps, cycles, [(0, 1)])
                assert_same(new, old)


@pytest.mark.parametrize("nylium", [CRIMSON, WARPED])
def test_fung_dist_blocked_dispenser_and_no_blocked(nylium):
    disps = [Dispenser(2, 2, 0, UNCLEARED), Dispenser(2, 3, 1, CLEARED)]
    for blocked in ([], [(2, 2)], [(2, 3), (2, 2)], [(0, 0), (4, 4)]):
        new = fast.fast_calc_fung_dist(5, 5, nylium, disps, 3, blocked)
        old = ref.fast_calc_fung_dist(5, 5, nylium, disps, 3, blocked)
        assert_same(new, old)


def test_warped_fung_dist_direct_call_matches_reference():
    rnd = random.Random(7)
    for _ in range(20):
        disps, blocked = random_case(rnd, 8, 5)
        cycles = rnd.randint(1, 5)
        assert_same(fast.warped_calc_fung_dist(8, 5, disps, cycles, blocked),
                    ref.warped_calc_fung_dist(8, 5, disps, cycles, blocked))


# Only square grids here: the wart block heatmap part of fast_calc_hf_dist swaps length and width
# when it builds hf_grid, so it raises an IndexError on non-square grids (in the reference too)
@pytest.mark.parametrize("length,width", [(5, 5), (1, 1), (8, 8), (10, 10)])
def test_crimson_hf_dist_matches_reference(length, width):
    rnd = random.Random(length * 100 + width)
    for _ in range(4):
        disps, blocked = random_case(rnd, length, width, max_disps=6)
        cycles = rnd.randint(1, 5)
        new = fast.fast_calc_hf_dist(length, width, CRIMSON, disps, cycles, blocked)
        old = ref.fast_calc_hf_dist(length, width, CRIMSON, disps, cycles, blocked)
        assert_same(new, old)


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


def test_reference_warped_hf_dist_is_broken_without_twisting_grid():
    disps = [Dispenser(2, 2, 0, UNCLEARED)]
    with pytest.raises(NameError):
        ref.warped_calc_hf_dist(5, 5, disps, 1, [])


def test_warped_hf_dist_runs():
    disps = [Dispenser(2, 2, 0, UNCLEARED), Dispenser(0, 4, 1, CLEARED)]
    total_wb, bm = fast.warped_calc_hf_dist(5, 5, disps, 2, [(1, 1)])
    assert np.isfinite(total_wb) and np.isfinite(bm)
    assert fast.fast_calc_hf_dist(5, 5, WARPED, disps, 2, [(1, 1)]) == (total_wb, bm)


@pytest.mark.parametrize("size", [1, 5, 8])
def test_warped_hf_and_fung_dist_agree_on_bone_meal(size):
    # both warped functions run the same foliage loop so they have to cost the bone meal the same
    rnd = random.Random(size + 100)
    for _ in range(4):
        disps, blocked = random_case(rnd, size, size, max_disps=6)
        cycles = rnd.randint(1, 5)
        hf_bm = fast.warped_calc_hf_dist(size, size, disps, cycles, blocked)[1]
        fung_bm = fast.warped_calc_fung_dist(size, size, disps, cycles, blocked)[1]
        assert hf_bm == pytest.approx(fung_bm, rel=1e-9, abs=1e-12)


@pytest.mark.parametrize("size", [1, 5, 8, 10])
def test_warped_hf_dist_matches_reference_with_twisting_grid_defined(size):
    fixed_ref = _reference_warped_hf_with_twisting_grid()
    rnd = random.Random(size)
    for _ in range(4):
        disps, blocked = random_case(rnd, size, size, max_disps=6)
        cycles = rnd.randint(1, 5)
        assert_same(fast.warped_calc_hf_dist(size, size, disps, cycles, blocked),
                    fixed_ref(size, size, disps, cycles, blocked))


# heatmap_data.npz vs the old heatmap_data.py

HEATMAP_NAMES = ("heatmap_array", "heatmap_array_xyz", "compressed_heatmap_array")


@pytest.mark.parametrize("name", HEATMAP_NAMES)
def test_heatmap_npz_matches_old_python_module(name):
    import os
    from src.Assets import heatmap_data, heatmap_loader

    old = np.asarray(getattr(heatmap_data, name))
    new = getattr(heatmap_loader, name)
    assert new.dtype == old.dtype
    assert new.shape == old.shape
    assert np.array_equal(new, old)

    with np.load(os.path.join(os.path.dirname(heatmap_loader.__file__), "heatmap_data.npz")) as npz:
        assert sorted(npz.files) == sorted(HEATMAP_NAMES)
        assert npz[name].dtype == old.dtype
        assert np.array_equal(npz[name], old)


def test_heatmap_array_indexes_like_the_old_nested_list():
    from src.Assets import heatmap_data, heatmap_loader

    for sheet, row, col in [(0, 0, 0), (2, 13, 20), (5, 26, 48)]:
        assert heatmap_loader.heatmap_array[sheet][row][col] == \
            heatmap_data.heatmap_array[sheet][row][col]
