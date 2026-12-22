"""Net Bone Meal minimum (``min_net_bm``): exact 3D vs linear wart blocks, the preference switch, the BnB / GPU
screen / annealing feasibility checks and the layout YAML."""

from dataclasses import replace

import numpy as np
import pytest

from src.core import settings
from src.core.constants import (
    AVG_BM_TO_GROW_FUNG,
    AVG_WARTS,
    CRIMSON,
    FOLIAGE_PER_BM,
    SOLVER_KIRKWOOD,
    UNCLEARED,
    WARTS_PER_BM,
)
from src.core.data_classes import Dimensions, Dispenser, PlayerlessCore
from src.model.foliage import calc_net_bm, calculate_fungus_distribution, linear_beta_eff, linear_net_bm
from src.model.heatmaps import calc_3d_wart_blocks, compute_custom_heatmap_grids
from src.optimiser import gpu_scoring
from src.optimiser.annealing import _over_limit_score, meets_bm_requirement, start_optimisation
from src.optimiser.bnb import _KirkwoodGridEngine, _meets_bm, optimise_bnb


def _core(m, side, cycles=1, min_net_bm=None, blast=1.0, disps=None):
    return PlayerlessCore(
        num_disps=m, disp_coords=disps or [], size=Dimensions(side, side), nylium_type=CRIMSON, cycles=cycles,
        blocked_blocks=[], wb_per_fungus=1_000_000.0, blast_chamber_effic=blast, run_time=1,
        additional_property=False, solver_type=SOLVER_KIRKWOOD, min_net_bm=min_net_bm,
    )


@pytest.fixture
def prefs(monkeypatch):
    """The linear-wart-blocks preference, without touching the real preferences file."""
    monkeypatch.setattr(settings, "save_preference", lambda key, value: {})
    monkeypatch.setattr(settings, "_net_bm_use_linear", None)
    monkeypatch.setattr(settings, "get_preference", lambda key, default=None: default)
    yield
    settings._net_bm_use_linear = None


def _dense_layout():
    return [Dispenser(r, c, i, UNCLEARED) for i, (r, c) in enumerate([(1, 1), (1, 2), (2, 1), (2, 2)])]


def test_fast_3d_wart_blocks_equal_the_heatmap_grid():
    rng = np.random.default_rng(5)
    for length, width in ((3, 3), (4, 6), (5, 5)):
        grid = rng.uniform(0.0, 0.3, (length, width))
        grid[rng.random((length, width)) < 0.3] = 0.0
        expected = float(np.sum(compute_custom_heatmap_grids(length, width, grid)[2]))
        assert calc_3d_wart_blocks(length, width, grid) == pytest.approx(expected, rel=1e-12)
    assert calc_3d_wart_blocks(0, 3, np.zeros((0, 3))) == 0.0


def test_3d_wart_blocks_are_the_same_for_rotated_and_mirrored_layouts():
    # the platform has no preferred direction, so all 8 rotations/reflections score the same
    grid = np.random.default_rng(7).uniform(0.0, 0.6, (5, 3))
    grid[1, 2] = 0.0
    cleared = [(0, 2), (3, 1)]
    for layers in (0, 1, 2):
        values = []
        for turns in range(4):
            for flip in (False, True):
                g, cl = grid, cleared
                for _ in range(turns):  # quarter turn: (r, c) -> (c, rows - 1 - r)
                    cl = [(c, g.shape[0] - 1 - r) for r, c in cl]
                    g = np.rot90(g, -1)
                if flip:
                    cl = [(r, g.shape[1] - 1 - c) for r, c in cl]
                    g = g[:, ::-1]
                values.append(calc_3d_wart_blocks(*g.shape, g, cleared_cells=cl, overhead_occluded_layers=layers))
        assert max(values) - min(values) < 1e-12 * max(values)


def test_3d_heatmap_quadrature_with_fewer_nodes_matches_the_exact_one(monkeypatch):
    # with 49 fungi in reach, 25 Gauss nodes per layer integrate exactly; the error bound picks far fewer
    from src.model import heatmaps
    grid = np.random.default_rng(3).uniform(0.5, 1.3, (8, 8))
    fewer = compute_custom_heatmap_grids(8, 8, grid, overhead_occluded_layers=1)
    n_fewer = len(heatmaps._layer_nodes(1.0, 64)[1])
    monkeypatch.setattr(heatmaps, "_NODE_CACHE", {})
    monkeypatch.setattr(heatmaps, "_QUAD_RHO_CONST", heatmaps._QUAD_RHO_CONST + 1e6)  # bound never met: exact
    exact = compute_custom_heatmap_grids(8, 8, grid, overhead_occluded_layers=1)
    assert n_fewer * 2 < len(heatmaps._layer_nodes(1.0, 64)[1])
    assert np.max(np.abs(fewer - exact)) < 1e-13


def test_net_bm_3d_is_below_linear_and_the_toggle_switches_between_them(prefs):
    L = _core(4, 5, cycles=3, disps=_dense_layout())
    dist = calculate_fungus_distribution(L)
    fungi, b_prod = float(dist.total_des_fungi), float(dist.bm_for_prod)
    des_grid = np.sum(dist.disp_des_fungi_grids, axis=(0, 1))
    warts = float(np.sum(compute_custom_heatmap_grids(5, 5, des_grid)[2]))
    expected_3d = warts / WARTS_PER_BM - (b_prod + AVG_BM_TO_GROW_FUNG * fungi)
    expected_linear = AVG_WARTS * fungi / WARTS_PER_BM - (b_prod + AVG_BM_TO_GROW_FUNG * fungi)

    assert calc_net_bm(L, dist, use_linear=False) == pytest.approx(expected_3d, rel=1e-12)
    assert calc_net_bm(L, dist, use_linear=True) == pytest.approx(expected_linear, rel=1e-12)
    assert linear_net_bm(fungi, b_prod, 1.0) == pytest.approx(expected_linear, rel=1e-12)
    assert expected_3d < expected_linear - 0.3  # canopies overlap, so the linear figure is an upper bound

    # the Net Bone Meal output row and the optimisers follow the preference
    assert settings.get_net_bm_use_linear() is False
    assert calc_net_bm(L, dist) == pytest.approx(expected_3d, rel=1e-12)
    settings.set_net_bm_use_linear(True)
    assert settings.get_net_bm_use_linear() is True
    assert calc_net_bm(L, dist) == pytest.approx(expected_linear, rel=1e-12)
    settings.set_net_bm_use_linear(False)
    assert calc_net_bm(L, dist) == pytest.approx(expected_3d, rel=1e-12)

    # blast chamber efficiency scales the wart blocks (and so beta_eff) on both
    half = replace(L, blast_chamber_effic=0.5)
    assert linear_beta_eff(0.5) == pytest.approx(AVG_WARTS * 0.5 / WARTS_PER_BM - AVG_BM_TO_GROW_FUNG)
    assert calc_net_bm(half, dist, use_linear=True) < expected_linear
    assert linear_beta_eff(0.0) == pytest.approx(-AVG_BM_TO_GROW_FUNG)


def test_leaf_check_rejects_layouts_that_only_the_linear_model_accepts(prefs):
    engine = _KirkwoodGridEngine(5, 5)
    cells = tuple(r * 5 + c for r, c in ((1, 1), (1, 2), (2, 1), (2, 2)))
    fungi, raw_bm, compost, grid = engine.eval_order(cells, 4, 3, (), return_compost=True, return_grid=True)
    b_prod = raw_bm - 0.825 * compost / FOLIAGE_PER_BM
    net_linear = linear_net_bm(fungi, b_prod, 1.0)
    net_3d = calc_3d_wart_blocks(5, 5, grid) / WARTS_PER_BM - (b_prod + AVG_BM_TO_GROW_FUNG * fungi)
    assert net_3d < net_linear
    between = 0.5 * (net_3d + net_linear)

    core = _core(4, 5, cycles=3, min_net_bm=between)
    assert _meets_bm(core, fungi, raw_bm, compost, des_fungi_grid=grid, use_linear=True)
    assert not _meets_bm(core, fungi, raw_bm, compost, des_fungi_grid=grid, use_linear=False)
    # without the grid there is nothing to check in 3D, so only the (sound) linear screen applies
    assert _meets_bm(core, fungi, raw_bm, compost, use_linear=False)
    # above the linear net nothing passes either way, below the 3D net everything does
    assert not _meets_bm(replace(core, min_net_bm=net_linear + 0.01), fungi, raw_bm, compost, des_fungi_grid=grid,
                         use_linear=True)
    assert _meets_bm(replace(core, min_net_bm=net_3d - 0.01), fungi, raw_bm, compost, des_fungi_grid=grid,
                     use_linear=False)
    assert _meets_bm(replace(core, min_net_bm=None), fungi, raw_bm, compost)


def test_bnb_follows_exact_3d_net_bm_unless_linear_is_chosen(prefs):
    base = _core(3, 3, cycles=4)
    _, best_free, _ = optimise_bnb(base, workers=1, use_gpu=False)

    # the best layout's 3D net is 1.23 and its linear net 1.55: 1.4 sits between
    bound = replace(base, min_net_bm=1.4)
    sol_3d, f_3d, _ = optimise_bnb(bound, workers=1, use_gpu=False)
    assert f_3d < best_free - 1e-6  # exact 3D refuses the unconstrained best layout
    assert not sol_3d or calc_net_bm(replace(bound, disp_coords=sol_3d), use_linear=False) >= 1.4 - 1e-9

    settings.set_net_bm_use_linear(True)
    sol_lin, f_lin, _ = optimise_bnb(bound, workers=1, use_gpu=False)
    assert f_lin == pytest.approx(best_free, abs=1e-12)  # linear accepts it
    assert f_lin > f_3d
    settings.set_net_bm_use_linear(False)

    # the O(1) pruner never costs a feasible optimum: pruner on and off agree, and agree with brute force
    import src.optimiser.bnb as bnb_mod

    for min_net in (0.5, 1.0, 1.4):
        core = replace(base, min_net_bm=min_net)
        _, on, _ = optimise_bnb(core, workers=1, use_gpu=False)
        bnb_mod.BM_PRUNE = False
        try:
            _, off, _ = optimise_bnb(core, workers=1, use_gpu=False)
        finally:
            bnb_mod.BM_PRUNE = True
        _, brute, _ = optimise_bnb(core, brute_force=True, workers=1, use_gpu=False)
        assert on == pytest.approx(off, abs=1e-12) == pytest.approx(brute, abs=1e-12), min_net


def test_bnb_drops_only_sets_that_cannot_meet_the_minimum(monkeypatch):
    # ``net_bm_ub`` and ``WartBound``: right up to the largest minimum a layout can reach, and just past it
    import src.optimiser.bnb as bnb_mod

    monkeypatch.setattr(bnb_mod, "WART_BOUND_FROM", 0)  # small searches skip the wart bound otherwise
    dropped = []
    bound = bnb_mod._KirkwoodGridEngine.net_bm_ub
    monkeypatch.setattr(bnb_mod._KirkwoodGridEngine, "net_bm_ub",
                        lambda *a, **k: dropped.append(bound(*a, **k)) or dropped[-1])
    for blocked, cleared, post_growth in (([], False, None), ([(1, 1)], False, 1), ([], True, None)):
        base = replace(_core(3, 4, cycles=3), blocked_blocks=blocked, wart_occlusion=True, root_popping=True,
                       post_growth_cycles=post_growth)

        def search(min_net, **kwargs):
            return optimise_bnb(replace(base, min_net_bm=min_net), workers=1, use_gpu=False,
                                include_cleared=cleared, **kwargs)[:2]

        low, high = -6.0, 12.0
        while high - low > 0.02:
            middle = (low + high) / 2
            low, high = (middle, high) if search(middle)[0] else (low, middle)
        assert search(low)[1] == pytest.approx(search(low, brute_force=True)[1], abs=1e-12)
        assert not search(high, brute_force=True)[0]
        dropped.clear()
        assert not search(12.0)[0]
        assert (np.concatenate(dropped) < 12.0).any()


def test_bnb_returns_nothing_when_no_layout_can_repay_its_bone_meal():
    # no wart blocks collected: a minimum of 0 or more can never be met, and nothing is searched
    sol, value, checked = optimise_bnb(_core(2, 4, min_net_bm=0.0, blast=0.0))
    assert (sol, value, checked) == ([], 0.0, 0)
    # a negative minimum accepts a deficit, so it is searched and a layout returned
    sol, value, checked = optimise_bnb(_core(2, 4, min_net_bm=-5.0, blast=0.0), workers=1, use_gpu=False)
    assert sol and value > 0.0 and checked > 0


def test_gpu_screen_keeps_what_might_be_allowed_and_never_raises_the_floor_in_3d():
    fungi = np.array([[1.0, 0.9, 0.5]], dtype=np.float32)
    raw_bm = np.array([[8.0, 4.0, 1.0]], dtype=np.float32)
    compost = 8.0 * 0.825 / FOLIAGE_PER_BM
    beta_eff = linear_beta_eff(1.0)
    net = (beta_eff + compost) * fungi.astype(np.float64) - raw_bm

    # no minimum: everything that grows is kept down to the floor
    keep = gpu_scoring.screen_orders(fungi, raw_bm, 0.0, False, compost, beta_eff, None)
    assert keep.tolist() == [[True, False, False]]  # the best of the set only (the others can't beat it)

    min_net = float(net[0, 1]) - 0.05
    keep = gpu_scoring.screen_orders(fungi, raw_bm, 0.0, False, compost, beta_eff, min_net)
    # linear net of order 0 is below the minimum, so order 1 is the best that might be allowed
    assert not keep[0, 0] and keep[0, 1] and not keep[0, 2]

    # in 3D mode the linear net is only an upper bound, so nothing is "surely allowed" to lift the floor:
    # a lower order that is only just allowed (linear) is kept as well
    keep_3d = gpu_scoring.screen_orders(fungi, raw_bm, 0.0, True, compost, beta_eff, min_net, exact_3d=True)
    assert keep_3d[0, 1] and not keep_3d[0, 0]
    keep_3d_floor = gpu_scoring.screen_orders(fungi, raw_bm, 0.95, True, compost, beta_eff, min_net, exact_3d=True)
    assert not keep_3d_floor.any()


def test_annealing_meets_and_scores_by_net_bone_meal(prefs):
    L = _core(4, 5, cycles=2, min_net_bm=2.0)
    f, b_prod = 1.2, 3.0
    net = linear_net_bm(f, b_prod, 1.0)
    assert meets_bm_requirement(L, b_prod, f) == (net >= 2.0)
    assert meets_bm_requirement(L, b_prod, f, net_bm=2.0) is True
    assert meets_bm_requirement(L, b_prod, f, net_bm=1.99) is False
    assert not meets_bm_requirement(L, b_prod, 0.0)
    assert meets_bm_requirement(replace(L, min_net_bm=None), 1e9, 0.5)

    # below the minimum the walk score is the fungi scaled down, more the further below
    scores = [_over_limit_score(L, b_prod, f, net_bm=n) for n in (1.9, 1.0, -1.0)]
    assert 0.0 < scores[2] < scores[1] < scores[0] < f
    assert _over_limit_score(replace(L, min_net_bm=None), b_prod, f) == f
    assert _over_limit_score(L, b_prod, 0.0) == 0.0


@pytest.mark.parametrize("use_linear", [False, True])
def test_annealing_returns_a_layout_meeting_the_minimum(prefs, use_linear):
    settings.set_net_bm_use_linear(use_linear)
    L = _core(6, 5, cycles=1, min_net_bm=4.0)
    sol, energy, _ = start_optimisation(L, seed=0, max_iterations=800, restarts=1)
    assert len(sol) == 6 and energy > 0
    got = calc_net_bm(replace(L, disp_coords=sol), use_linear=use_linear)
    assert got >= 4.0 - 1e-9
    # and an unreachable minimum gives no layout at all
    assert start_optimisation(replace(L, min_net_bm=100.0), seed=0, max_iterations=100, restarts=1) == ([], 0, 100)


def test_min_net_bm_yaml_roundtrip_and_older_files():
    for value in (None, 1.0, -3.5, 22.0):
        L = _core(2, 4, min_net_bm=value, disps=[Dispenser(0, 0, 0, UNCLEARED), Dispenser(2, 2, 1, UNCLEARED)])
        loaded = PlayerlessCore.from_yaml_str(L.to_yaml_str())
        assert loaded.min_net_bm == value

    # older files only have wb_per_fungus: the old "no limit" values become Off, any other limit the default buffer
    payload = _core(2, 4).to_payload()
    del payload["min_net_bm"]
    for wb, expected in ((120.0, None), (1_000_000.0, None), (50.0, 1.0)):
        payload["wb_per_fungus"] = wb
        assert PlayerlessCore.from_dict(dict(payload)).min_net_bm == expected
    del payload["wb_per_fungus"]
    assert PlayerlessCore.from_dict(dict(payload)).min_net_bm is None
