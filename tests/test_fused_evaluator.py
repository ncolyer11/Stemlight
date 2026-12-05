"""Checks the fused CUDA kernel against the torch batched evaluator. Needs CuPy and a GPU."""
import random

import numpy as np
import pytest

torch = pytest.importorskip("torch")
cp = pytest.importorskip("cupy")

from src.Assets.data_classes import Dispenser
from src.Batched_Evaluator import batch_calc_fung_dist, layouts_to_tensors
from src.Fused_Evaluator import fused_calc_fung_dist

pytestmark = pytest.mark.skipif(not torch.cuda.is_available(), reason="needs a CUDA GPU")

SHAPES = [(5, 5), (16, 16), (3, 11), (11, 3), (1, 9), (9, 1), (1, 1), (7, 4), (30, 30)]


@pytest.mark.parametrize("length,width", SHAPES)
@pytest.mark.parametrize("dtype,tol", [(np.float64, 1e-12), (np.float32, 5e-5)])
def test_fused_matches_torch(length, width, dtype, tol):
    rnd = random.Random(length * 100 + width)
    cells = [(r, c) for r in range(length) for c in range(width)]
    num_disps = min(len(cells), 6)
    layouts = [[Dispenser(r, c, i, rnd.choice([0, 1]))
                for i, (r, c) in enumerate(rnd.sample(cells, num_disps))] for _ in range(40)]
    blocked = [rnd.choice(cells) for _ in range(4)]
    rows, cols, cleared = layouts_to_tensors(layouts, device="cuda")

    exp_fung, exp_bm = batch_calc_fung_dist(length, width, rows, cols, 4, blocked, cleared,
                                            dtype=torch.float64)
    fung, bm = fused_calc_fung_dist(length, width, rows, cols, 4, blocked, cleared, dtype=dtype)
    assert np.allclose(cp.asnumpy(fung), exp_fung.cpu().numpy(), rtol=tol, atol=tol)
    assert np.allclose(cp.asnumpy(bm), exp_bm.cpu().numpy(), rtol=tol, atol=tol * 10)
