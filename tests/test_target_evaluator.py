"""The target-only evaluator must give the same numbers as the full-grid evaluator."""
import random

import pytest

torch = pytest.importorskip("torch")

from src.Assets.data_classes import Dispenser
from src.Batched_Evaluator import batch_calc_fung_dist, layouts_to_tensors
from src.Target_Evaluator import target_calc_fung_dist

SHAPES = [(5, 5), (16, 16), (3, 11), (11, 3), (1, 9), (9, 1), (1, 1), (2, 2), (7, 4), (30, 30)]


@pytest.mark.parametrize("length,width", SHAPES)
@pytest.mark.parametrize("cycles", [1, 4])
@pytest.mark.parametrize("use_cleared", [True, False])
def test_matches_grid_evaluator(length, width, cycles, use_cleared):
    rnd = random.Random(length * 1000 + width * 10 + cycles)
    cells = [(r, c) for r in range(length) for c in range(width)]
    num_disps = min(len(cells), rnd.choice([1, 3, 6, 10]))
    layouts = [[Dispenser(r, c, i, rnd.choice([0, 1]) if use_cleared else 0)
                for i, (r, c) in enumerate(rnd.sample(cells, num_disps))] for _ in range(20)]
    blocked = [rnd.choice(cells) for _ in range(rnd.randint(0, 5))]
    rows, cols, cleared = layouts_to_tensors(layouts)
    cleared = cleared if use_cleared else None

    exp_fung, exp_bm = batch_calc_fung_dist(length, width, rows, cols, cycles, blocked, cleared)
    fung, bm = target_calc_fung_dist(length, width, rows, cols, cycles, blocked, cleared)
    assert torch.allclose(fung, exp_fung, rtol=1e-12, atol=1e-12)
    assert torch.allclose(bm, exp_bm, rtol=1e-12, atol=1e-12)


def test_per_cycle_matches_separate_runs():
    rows = torch.tensor([[0, 2, 4, 1, 3, 2], [1, 1, 3, 3, 0, 4]])
    cols = torch.tensor([[0, 1, 2, 3, 4, 2], [4, 2, 0, 3, 1, 1]])
    fung_all, bm_all = target_calc_fung_dist(5, 5, rows, cols, 5, per_cycle=True)
    assert fung_all.shape == (2, 5)
    for k in range(5):
        fung, bm = target_calc_fung_dist(5, 5, rows, cols, k + 1)
        assert torch.allclose(fung_all[:, k], fung, atol=1e-12)
        assert torch.allclose(bm_all[:, k], bm, atol=1e-12)
