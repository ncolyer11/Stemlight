"""The research version's GPU scoring. The first two need an NVIDIA GPU with CuPy and are skipped without."""

import os
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

from src.optimiser import gpu_scoring
from src.core.constants import CRIMSON, SOLVER_KIRKWOOD, SOLVER_LIGHT, WARPED
from src.core.data_classes import Dimensions, PlayerlessCore
from src.model.batch_orders import score_all_orders
from src.optimiser.bnb import _KirkwoodGridEngine, _build_symmetry_maps, optimise_bnb

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture
def research_gpu(monkeypatch):
    monkeypatch.setattr(gpu_scoring, "RESEARCH", True)
    status = gpu_scoring.gpu_status()
    if not status.available:
        pytest.skip(f"no usable GPU: {status.reason}")
    return status


def _core(num_disps, cycles, min_net_bm, side=5):
    return PlayerlessCore(
        num_disps=num_disps, disp_coords=[], size=Dimensions(side, side), nylium_type=CRIMSON, cycles=cycles,
        blocked_blocks=[], wb_per_fungus=1_000_000.0, blast_chamber_effic=1.0, run_time=7,
        additional_property=False, solver_type=SOLVER_KIRKWOOD, min_net_bm=min_net_bm,
        wart_occlusion=False, root_popping=False,  # the GPU scorer doesn't model the y+1 options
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


def test_gpu_passes_for_nine_dispensers_cover_every_order(research_gpu):
    engine = _KirkwoodGridEngine(5, 5)
    cells = np.array([[0, 2, 4, 6, 12, 18, 20, 22, 24]], dtype=np.int32)
    fungi, raw_bm, final_orders = gpu_scoring.score_sets(cells, 9, (5, 5), 2, np.float64)
    assert len(np.unique(final_orders, axis=0)) == fungi.shape[1] == 362880
    for column in range(0, 362880, 12007):
        expected = engine.eval_order(tuple(cells[0][final_orders[column]].tolist()), 9, 2)
        assert (fungi[0, column], raw_bm[0, column]) == pytest.approx(expected, abs=1e-12)


def test_bnb_on_gpu_returns_the_cpu_result(research_gpu):
    def _same_shape(disps):
        """The firing order as cells, the same for every rotation and mirror image of a layout."""
        return min(sorted(sym[d.row * 4 + d.col] for d in disps) for sym in _build_symmetry_maps(4, 4))

    engine = _KirkwoodGridEngine(4, 4)
    # the Net Bone Meal minimums are high enough that the best layouts of some sets are refused
    for cycles, min_net_bm, brute_force in ((1, 2.5, False), (2, 2.0, False), (1, 2.5, True)):
        core = _core(5, cycles, min_net_bm, side=4)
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
    monkeypatch.setattr(gpu_scoring, "gpu_status", lambda: gpu_scoring.GpuStatus(False, "", "no NVIDIA GPU"))
    monkeypatch.setattr(gpu_scoring, "score_sets", lambda *a, **k: pytest.fail("used the GPU"))
    devices = []
    assert optimise_bnb(_core(4, 1, 130.0), use_gpu=True, device_callback=devices.append)[1] == float(best)
    assert devices == ["CPU"]

    # a GPU that fails part way leaves the CPU to finish, with the same counts
    monkeypatch.setattr(gpu_scoring, "gpu_status", lambda: gpu_scoring.GpuStatus(True, "test", ""))

    def _broken(*_args, **_kwargs):
        raise gpu_scoring.GpuUnavailable("broken")

    monkeypatch.setattr(gpu_scoring, "max_chunk_sets", _broken)
    devices.clear()
    result = optimise_bnb(_core(4, 1, 130.0), use_gpu=True, device_callback=devices.append)
    assert result[1:] == (float(best), optimise_bnb(_core(4, 1, 130.0), use_gpu=False)[2])
    assert devices == ["GPU: test", "CPU"]

    def _eligible(**changed):
        search = dict(solver_type=SOLVER_KIRKWOOD, nylium_type=CRIMSON, brute_force=True, num_disps=6,
                      cycles=2, has_blocked=False, include_cleared=False, positions=22475)
        return gpu_scoring.gpu_eligible(**{**search, **changed})

    assert _eligible() and _eligible(brute_force=False, nylium_type=WARPED)
    for changed in (dict(solver_type=SOLVER_LIGHT), dict(has_blocked=True), dict(include_cleared=True),
                    dict(nylium_type=WARPED), dict(num_disps=10), dict(positions=2)):
        assert not _eligible(**changed)
