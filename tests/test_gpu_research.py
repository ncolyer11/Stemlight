"""The research version's GPU scoring. The first two need an NVIDIA GPU with CuPy and are skipped without."""

import os
import subprocess
import sys
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

from src.optimiser import gpu_scoring
from src.core.constants import (
    CLEARED, CRIMSON, CRMS_FUNG_CHANCE, FOLIAGE_PER_BM, NULL_TIME, PIN_FULL, PIN_POSITION, SOLVER_EXACT, SOLVER_KIRKWOOD, SOLVER_LIGHT,
    UNCLEARED, WARPED,
)
from src.core.data_classes import Dimensions, Dispenser, PlayerlessCore
from src.model.batch_orders import score_all_orders
from src.model.foliage_grid import (
    calc_crimson_grid, crimson_fungus_chances_per_cycle, post_growth_factors, warped_calc_fung_dist,
)
from src.optimiser.bnb import _KirkwoodGridEngine, _LightGridEngine, _build_symmetry_maps, _to_dispensers, optimise_bnb

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture
def research_gpu(monkeypatch):
    monkeypatch.setattr(gpu_scoring, "RESEARCH", True)
    status = gpu_scoring.gpu_status()
    if not status.available:
        pytest.skip(f"no usable GPU: {status.reason}")
    return status


def _core(num_disps, cycles, min_net_bm, side=5, wart_occlusion=True, root_popping=True, post_growth_cycles=None,
          disp_coords=(), solver_type=SOLVER_KIRKWOOD, blocked_blocks=(), min_disps=None, max_disps=None):
    return PlayerlessCore(
        num_disps=num_disps, disp_coords=list(disp_coords), size=Dimensions(side, side), nylium_type=CRIMSON, cycles=cycles,
        blocked_blocks=list(blocked_blocks), wb_per_fungus=1_000_000.0, blast_chamber_effic=1.0, run_time=7,
        additional_property=False, solver_type=solver_type, min_net_bm=min_net_bm,
        wart_occlusion=wart_occlusion, root_popping=root_popping, post_growth_cycles=post_growth_cycles,
        min_disps=min_disps, max_disps=max_disps,
    )


def test_gpu_scores_match_cpu_batch_scoring(research_gpu):
    engine = _KirkwoodGridEngine(5, 5)
    rng = np.random.default_rng(3)
    cells = np.array([sorted(rng.choice(25, 5, replace=False)) for _ in range(8)], dtype=np.int32)
    for cycles in (1, 2, 3):  # 3 covers a middle cycle, which keeps every pair
        fungi, raw_bm, final_orders = gpu_scoring.score_sets(cells, 5, (5, 5), cycles, np.float64)
        for row, sub in enumerate(cells):
            orders, cpu_fungi, cpu_bm = score_all_orders(engine, sub, cycles)
            cpu = {tuple(o): (f, b) for o, f, b in zip(orders.tolist(), cpu_fungi, cpu_bm)}
            expected = np.array([cpu[tuple(sub[k].tolist())] for k in final_orders])
            np.testing.assert_allclose(fungi[row], expected[:, 0], rtol=0, atol=1e-12)
            np.testing.assert_allclose(raw_bm[row], expected[:, 1], rtol=0, atol=1e-12)


def test_gpu_scores_match_cpu_with_the_y1_options_and_post_round_growth(research_gpu):
    """Wart occlusion, root popping and post-round growth, against calc_crimson_grid (the outputs' maths)."""
    rng = np.random.default_rng(11)
    for length, width, m, cycles in ((5, 5, 4, 2), (4, 6, 5, 3), (6, 6, 3, 5)):
        cells = np.array([sorted(rng.choice(length * width, m, replace=False)) for _ in range(4)], dtype=np.int32)
        for wart, pop, growth in ((True, True, None), (True, False, 1), (False, True, 0), (False, False, 2)):
            model = gpu_scoring.GpuModel(
                wart, pop, None if growth is None else tuple(CRMS_FUNG_CHANCE * post_growth_factors(cycles, growth)))
            fungi, raw_bm, final_orders, compost = gpu_scoring.score_sets(
                cells, m, (length, width), cycles, np.float64, model, True)
            for row, sub in enumerate(cells):
                for col in rng.choice(len(final_orders), 3, replace=False):
                    disps = _to_dispensers(tuple(sub[final_orders[col]].tolist()), width)
                    grid, bm, steps = calc_crimson_grid(
                        length, width, disps, cycles, [], SOLVER_KIRKWOOD, return_per_step=True,
                        wart_occlusion=wart, root_popping=pop)
                    chances = crimson_fungus_chances_per_cycle(length, width, disps, cycles, growth)
                    expected = float(np.sum(steps * chances[None]))
                    assert fungi[row, col] == pytest.approx(expected, rel=1e-11)
                    assert raw_bm[row, col] == pytest.approx(bm, rel=1e-11)
                    assert compost[row, col] == pytest.approx(float(np.sum(grid)) - expected, rel=1e-11)
    # the y+1 options really change the scores here (so the check above can tell a wrong GPU result)
    plain = gpu_scoring.score_sets(cells, m, (length, width), cycles, np.float64)[0]
    assert not np.allclose(plain, gpu_scoring.score_sets(cells, m, (length, width), cycles, np.float64,
                                                           gpu_scoring.GpuModel(True, True))[0])


def test_gpu_passes_for_nine_dispensers_cover_every_order(research_gpu):
    engine = _KirkwoodGridEngine(5, 5)
    cells = np.array([[0, 2, 4, 6, 12, 18, 20, 22, 24]], dtype=np.int32)
    fungi, raw_bm, final_orders = gpu_scoring.score_sets(cells, 9, (5, 5), 2, np.float64)
    assert len(np.unique(final_orders, axis=0)) == fungi.shape[1] == 362880
    for column in range(0, 362880, 12007):
        expected = engine.eval_order(tuple(cells[0][final_orders[column]].tolist()), 9, 2)
        assert (fungi[0, column], raw_bm[0, column]) == pytest.approx(expected, abs=1e-12)


def test_gpu_ten_dispensers_cover_every_order_in_groups_of_passes(research_gpu, monkeypatch):
    """10! orders of one set, scored a few passes at a time (the group size is forced small): every order once, same numbers as the CPU."""
    monkeypatch.setattr(gpu_scoring, "GROUP_BYTES", 2e8)  # a few passes per group instead of all 720 at once
    engine = _LightGridEngine(5, 5)
    cells = np.array([[0, 2, 4, 6, 8, 12, 16, 18, 20, 24]], dtype=np.int32)
    clear = np.zeros((1, 10), dtype=bool)
    clear[0, [1, 7]] = True
    fungi, raw_bm, final_orders = gpu_scoring.score_sets(cells, 10, (5, 5), 2, np.float64, clear=clear, light=True)
    assert final_orders.shape == (3628800, 10) and fungi.shape == raw_bm.shape == (1, 3628800)
    index = (final_orders.astype(np.int64) * 10 ** np.arange(10)[::-1]).sum(axis=1)  # one number per order
    assert len(np.unique(index)) == 3628800
    cleared = tuple(int(c) for c in cells[0][[1, 7]])
    for column in list(range(0, 3628800, 700001)) + [int(np.argmax(fungi[0]))]:
        expected = engine.eval_order(tuple(cells[0][final_orders[column]].tolist()), 10, 2, cleared_cells=cleared)
        assert (fungi[0, column], raw_bm[0, column]) == pytest.approx(expected[:2], abs=1e-11)


def test_bnb_on_gpu_returns_the_cpu_result(research_gpu):
    def _same_shape(disps):
        """The firing order as cells, the same for every rotation and mirror image of a layout."""
        return min(sorted(sym[d.row * 4 + d.col] for d in disps) for sym in _build_symmetry_maps(4, 4))

    engine = _KirkwoodGridEngine(4, 4)
    # the Net Bone Meal minimums are high enough that the best layouts of some sets are refused
    for cycles, min_net_bm, brute_force in ((1, 2.5, False), (2, 2.0, False), (1, 2.5, True)):
        core = _core(5, cycles, min_net_bm, side=4, wart_occlusion=False, root_popping=False)
        devices = []
        gpu = optimise_bnb(core, brute_force=brute_force, use_gpu=True, device_callback=devices.append)
        cpu = optimise_bnb(core, brute_force=brute_force, use_gpu=False, workers=1)
        assert devices == [f"GPU: {research_gpu.name}"]
        assert cpu[1] > 0.0
        assert gpu[1] == pytest.approx(cpu[1], rel=1e-12)
        assert gpu[2] == cpu[2]
        order = tuple(d.row * 4 + d.col for d in gpu[0])
        assert engine.eval_order(order, 5, cycles)[0] == pytest.approx(cpu[1], rel=1e-12)
        assert _same_shape(gpu[0]) == _same_shape(cpu[0])


def test_bnb_on_gpu_with_the_model_options_returns_the_cpu_result(research_gpu):
    """The y+1 options (on by default) and post-round growth, with and without pins and a Net Bone Meal minimum."""
    def _same_shape(disps):
        return min(sorted(sym[d.row * 4 + d.col] for d in disps) for sym in _build_symmetry_maps(4, 4))

    pinned = [Dispenser(1, 1, NULL_TIME, UNCLEARED, PIN_POSITION)]
    for kwargs, brute_force in (
        (dict(cycles=3), False), (dict(cycles=3), True), (dict(cycles=3, root_popping=False), False),
        (dict(cycles=2, wart_occlusion=False, post_growth_cycles=1), False),
        (dict(cycles=3, post_growth_cycles=0, min_net_bm=1.0), True),
        (dict(cycles=3, disp_coords=pinned), False), (dict(cycles=3, disp_coords=pinned), True),
    ):
        core = _core(4, kwargs.pop("cycles"), kwargs.pop("min_net_bm", None), side=4, **kwargs)
        devices = []
        gpu = optimise_bnb(core, brute_force=brute_force, use_gpu=True, device_callback=devices.append)
        cpu = optimise_bnb(core, brute_force=brute_force, use_gpu=False, workers=1)
        assert devices == [f"GPU: {research_gpu.name}"]
        assert cpu[1] > 0.0
        assert gpu[1] == pytest.approx(cpu[1], rel=1e-12)
        assert gpu[2] == cpu[2]
        assert _same_shape(gpu[0]) == _same_shape(cpu[0])
        if core.disp_coords:
            assert all(any((d.row, d.col) == (1, 1) for d in layout) for layout in (gpu[0], cpu[0]))


def test_gpu_scores_match_cpu_with_blocked_blocks_cleared_dispensers_and_light(research_gpu):
    """Blocked blocks, cleared dispensers (with the y+1 options and post-round growth) and the Light model."""
    rng = np.random.default_rng(5)
    for (length, width, m, cycles, blocked) in (
            (5, 5, 3, 3, [(2, 2)]), (4, 6, 4, 2, [(0, 1), (3, 3)]), (5, 5, 4, 1, [(2, 2)]), (5, 5, 4, 4, [])):
        raw_blocked = [r * width + c for r, c in blocked]
        grid_cell = _KirkwoodGridEngine(length, width, raw_blocked).cells  # active cell -> grid index
        for light in (False, True):
            for wart, pop, growth in ((False, False, None), (True, True, None), (True, False, 1)):
                model = gpu_scoring.GpuModel(
                    wart, pop, None if growth is None else tuple(CRMS_FUNG_CHANCE * post_growth_factors(cycles, growth)))
                cells = np.array([sorted(rng.choice(len(grid_cell), m, replace=False)) for _ in range(3)], dtype=np.int32)
                clear = rng.random((3, m)) < 0.5
                clear[0], clear[1] = False, True
                fungi, raw_bm, final_orders, compost = gpu_scoring.score_sets(
                    cells, m, (length, width), cycles, np.float64, model, True, clear, raw_blocked, light)
                for row in range(3):
                    for col in rng.choice(len(final_orders), 3, replace=False):
                        order = final_orders[col]
                        cleared = {grid_cell[c] for c, flag in zip(cells[row][order], clear[row][order]) if flag}
                        disps = _to_dispensers(tuple(grid_cell[c] for c in cells[row][order]), width, cleared)
                        grid, bm, steps = calc_crimson_grid(
                            length, width, disps, cycles, blocked, SOLVER_LIGHT if light else SOLVER_KIRKWOOD,
                            return_per_step=True, wart_occlusion=wart, root_popping=pop)
                        chances = crimson_fungus_chances_per_cycle(length, width, disps, cycles, growth)
                        expected = float(np.sum(steps * chances[None]))
                        assert fungi[row, col] == pytest.approx(expected, rel=1e-11)
                        assert raw_bm[row, col] == pytest.approx(bm, rel=1e-11)
                        assert compost[row, col] == pytest.approx(float(np.sum(grid)) - expected, rel=1e-11)
    # clearing really changes the scores here (so the check above can tell a wrong GPU result)
    fungi, _, _ = gpu_scoring.score_sets(cells, m, (length, width), cycles, np.float64, None, False, np.ones_like(clear))
    assert not np.allclose(fungi, gpu_scoring.score_sets(cells, m, (length, width), cycles, np.float64)[0])


def test_gpu_warped_scores_match_cpu(research_gpu):
    """Warped Brute Force's maths (sprouts, twisting vines, plain clearing, post-round growth, blocked blocks)."""
    rng = np.random.default_rng(2)
    for (length, width, m, cycles, blocked) in ((5, 5, 3, 3, [(2, 2)]), (4, 6, 4, 2, [(0, 1), (3, 3)]), (3, 3, 3, 1, [])):
        raw_blocked = [r * width + c for r, c in blocked]
        grid_cell = _KirkwoodGridEngine(length, width, raw_blocked).cells
        for growth in (None, 1):
            gammas = None if growth is None else tuple(post_growth_factors(cycles, growth))
            cells = np.array([sorted(rng.choice(len(grid_cell), m, replace=False)) for _ in range(3)], dtype=np.int32)
            clear = rng.random((3, m)) < 0.5
            clear[0], clear[1] = False, True
            fungi, bm, final_orders, compost = gpu_scoring.score_sets(
                cells, m, (length, width), cycles, np.float64, gpu_scoring.GpuModel(False, False, gammas), True, clear,
                raw_blocked, warped=True)
            for row in range(3):
                for col in rng.choice(len(final_orders), 3, replace=False):
                    order = final_orders[col]
                    cleared = {grid_cell[c] for c, flag in zip(cells[row][order], clear[row][order]) if flag}
                    disps = _to_dispensers(tuple(grid_cell[c] for c in cells[row][order]), width, cleared)
                    expected = warped_calc_fung_dist(length, width, disps, cycles, blocked, 1.0, post_growth_cycles=growth)
                    assert fungi[row, col] == pytest.approx(expected[0], rel=1e-11)
                    assert bm[row, col] - compost[row, col] / FOLIAGE_PER_BM == pytest.approx(expected[1], rel=1e-11)


def test_bnb_on_gpu_with_blocked_blocks_cleared_dispensers_light_and_a_range_returns_the_cpu_result(research_gpu):
    """Branch-and-Bound and Brute Force on the GPU and the CPU, small enough for the CPU to be quick."""
    pinned_cleared = [Dispenser(0, 0, NULL_TIME, CLEARED, PIN_FULL)]
    cases = (  # (core, brute force, cleared dispensers searched)
        (_core(4, 2, None, side=4, blocked_blocks=[(1, 1)], wart_occlusion=False, root_popping=False), True, False),
        (_core(3, 3, 0.5, side=4, wart_occlusion=False, root_popping=False), False, True),
        (_core(3, 3, None, side=4, wart_occlusion=False, root_popping=False), True, True),
        (_core(3, 3, None, side=4, solver_type=SOLVER_LIGHT, blocked_blocks=[(1, 1)], wart_occlusion=False,
               root_popping=False), True, True),
        (_core(3, 3, None, side=4, disp_coords=pinned_cleared, wart_occlusion=False, root_popping=False), True, False),
        (_core(3, 2, None, side=4, wart_occlusion=False, root_popping=False, min_disps=2, max_disps=4), False, False),
        (_core(3, 3, None, side=4, solver_type=SOLVER_LIGHT, post_growth_cycles=1), False, True),  # + the y+1 options
        (_core(3, 2, 0.5, side=4, blocked_blocks=[(1, 2)]), False, True),  # + the y+1 options, Kirkwood
        (replace(_core(3, 3, None, side=4, post_growth_cycles=1, blocked_blocks=[(1, 2)]), nylium_type=WARPED), True, True),
    )
    for core, brute_force, cleared in cases:
        devices = []
        gpu = optimise_bnb(core, include_cleared=cleared, brute_force=brute_force, use_gpu=True,
                           device_callback=devices.append)
        cpu = optimise_bnb(core, include_cleared=cleared, brute_force=brute_force, use_gpu=False, workers=1)
        assert devices[-1] == f"GPU: {research_gpu.name}"
        assert cpu[1] > 0.0
        assert gpu[1] == pytest.approx(cpu[1], rel=1e-12)
        assert gpu[2] == cpu[2]
        assert sorted((d.row, d.col, d.cleared) for d in gpu[0]) == sorted((d.row, d.col, d.cleared) for d in cpu[0])


def test_bnb_on_gpu_with_ten_dispensers_finds_the_best_layout(research_gpu):
    """Brute Force of 10 dispensers on 11 blocks (Light): the layout's value is its exact score and the best of every set and order."""
    core = _core(10, 2, None, side=4, blocked_blocks=[(2, 3)], solver_type=SOLVER_LIGHT, wart_occlusion=False, root_popping=False)
    core = replace(core, size=Dimensions(3, 4))
    devices = []
    best = optimise_bnb(core, brute_force=True, use_gpu=True, device_callback=devices.append)
    assert devices[-1] == f"GPU: {research_gpu.name}"
    engine = _LightGridEngine(3, 4, [11])
    grid_to_cell = {int(g): i for i, g in enumerate(engine.cells)}
    order = tuple(grid_to_cell[d.row * 4 + d.col] for d in best[0])
    assert engine.eval_order(order, 10, 2)[0] == pytest.approx(best[1], rel=1e-12)
    every_set = np.array([[c for c in range(11) if c != skipped] for skipped in range(11)], dtype=np.int32)
    fungi, _, _ = gpu_scoring.score_sets(every_set, 10, (3, 4), 2, np.float64, blocked=[11], light=True)
    assert fungi.max() == pytest.approx(best[1], rel=1e-12)


def test_without_gpu_bnb_falls_back_and_never_imports_cupy(monkeypatch, tmp_path):
    script = (
        "import sys\n"
        "from tests.test_gpu_research import _core\n"
        "from src.optimiser.bnb import optimise_bnb\n"
        "print(optimise_bnb(_core(4, 1, 130.0))[1], 'cupy' in sys.modules)\n"
    )
    env = {k: v for k, v in os.environ.items() if k not in ("STEMLIGHT_RESEARCH", "STEMLIGHT_GPU")}
    env.update(HOME=str(tmp_path), XDG_CONFIG_HOME=str(tmp_path), PYTHONDONTWRITEBYTECODE="1")
    run = subprocess.run(
        [sys.executable, "-c", script], cwd=ROOT, env=env, capture_output=True, text=True, timeout=300
    )
    assert run.returncode == 0, run.stderr
    best, imported = run.stdout.split()
    assert imported == "False"

    monkeypatch.setattr(gpu_scoring, "RESEARCH", True)
    monkeypatch.setattr(gpu_scoring, "gpu_status", lambda **_kw: gpu_scoring.GpuStatus(False, "", "no NVIDIA GPU"))
    monkeypatch.setattr(gpu_scoring, "score_sets", lambda *a, **k: pytest.fail("used the GPU"))
    devices = []
    assert optimise_bnb(_core(4, 1, 130.0), use_gpu=True, device_callback=devices.append)[1] == float(best)
    assert devices == ["CPU"]

    # a GPU that fails part way leaves the CPU to finish, with the same counts
    monkeypatch.setattr(gpu_scoring, "gpu_status", lambda **_kw: gpu_scoring.GpuStatus(True, "test", ""))

    def _broken(*_args, **_kwargs):
        raise gpu_scoring.GpuUnavailable("broken")

    monkeypatch.setattr(gpu_scoring, "max_chunk_sets", _broken)
    devices.clear()
    result = optimise_bnb(_core(4, 1, 130.0), use_gpu=True, device_callback=devices.append)
    assert result[1:] == (float(best), optimise_bnb(_core(4, 1, 130.0), use_gpu=False)[2])
    assert devices == ["GPU: test", "CPU"]

    def _eligible(**changed):
        search = dict(solver_type=SOLVER_KIRKWOOD, nylium_type=CRIMSON, brute_force=True, num_disps=6,
                      cycles=2, positions=22475, model_options=False)
        return gpu_scoring.gpu_eligible(**{**search, **changed})

    assert _eligible() and _eligible(brute_force=False, nylium_type=WARPED)
    assert not _eligible(positions=300) and _eligible(positions=300, model_options=True)
    assert not _eligible(positions=300) and _eligible(positions=300, cleared_factor=64.0)  # cleared choices are searches
    assert _eligible(solver_type=SOLVER_LIGHT) and _eligible(solver_type=SOLVER_LIGHT, brute_force=False)
    assert _eligible(nylium_type=WARPED, positions=300)  # Warped Brute Force is scored a layout at a time
    for changed in (dict(solver_type=SOLVER_EXACT), dict(num_disps=11), dict(positions=2)):
        assert not _eligible(**changed)
