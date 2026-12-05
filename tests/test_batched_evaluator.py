"""Checks the batched torch evaluator against the existing one-layout-at-a-time crimson fitness."""
import random

import numpy as np
import pytest

torch = pytest.importorskip("torch")

from src import Fast_Dispenser_Distribution as fast
from src.Assets.constants import CRIMSON
from src.Assets.data_classes import Dispenser
from src.Batched_Evaluator import batch_calc_fung_dist, layouts_to_tensors

SHAPES = [(5, 5), (16, 16), (3, 11), (11, 3), (1, 9), (9, 1), (1, 1), (2, 2), (7, 4), (30, 30)]


def random_layouts(rnd, length, width, count, num_disps):
    cells = [(r, c) for r in range(length) for c in range(width)]
    layouts = []
    for _ in range(count):
        chosen = rnd.sample(cells, num_disps)
        layouts.append([Dispenser(r, c, i, rnd.choice([0, 1])) for i, (r, c) in enumerate(chosen)])
    return layouts, [rnd.choice(cells) for _ in range(rnd.randint(0, 6))]


@pytest.mark.parametrize("length,width", SHAPES)
@pytest.mark.parametrize("cycles", [1, 3])
def test_batch_matches_single(length, width, cycles):
    rnd = random.Random(length * 100 + width + cycles)
    num_disps = min(length * width, 5)
    layouts, blocked = random_layouts(rnd, length, width, 12, num_disps)
    rows, cols, cleared = layouts_to_tensors(layouts)
    fung, bm = batch_calc_fung_dist(length, width, rows, cols, cycles, blocked, cleared)

    for i, layout in enumerate(layouts):
        exp_fung, exp_bm = fast.fast_calc_fung_dist(length, width, CRIMSON, layout, cycles, blocked)
        assert np.isclose(fung[i].item(), exp_fung, rtol=1e-12, atol=1e-12)
        assert np.isclose(bm[i].item(), exp_bm, rtol=1e-12, atol=1e-12)


def test_batch_of_one_without_clearing_or_blocks():
    layout = [Dispenser(2, 2, 0, 0), Dispenser(1, 3, 1, 0)]
    rows, cols, _ = layouts_to_tensors([layout])
    fung, bm = batch_calc_fung_dist(5, 5, rows, cols, 3)
    exp_fung, exp_bm = fast.fast_calc_fung_dist(5, 5, CRIMSON, layout, 3, [])
    assert np.isclose(fung.item(), exp_fung) and np.isclose(bm.item(), exp_bm)
