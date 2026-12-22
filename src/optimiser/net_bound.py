"""Upper bounds on Net Bone Meal, so a minimum that a layout (or no layout at all) can reach is ruled out cheaply.

Per harvest: net = wart blocks * blast chamber efficiency / WARTS_PER_BM - AVG_BM_TO_GROW_FUNG * F - (B_raw - eta * compost),
with F the fungi, B_raw the bone meal used and eta the bone meal a composted foliage gives back.
``WartBound`` bounds the wart blocks of any layout on a platform from its fungi alone, overlapping huge fungi included.
"""
from functools import lru_cache
from typing import Optional

import numpy as np

from src.core.constants import (
    AVG_BM_TO_GROW_FUNG, AVG_WARTS, CLEARED_EDGE_GROWTH_CHANCE, CRMS_FUNG_CHANCE, CRMS_ROOTS_CHANCE, FUNG_GROWTH_CHANCE,
    WART_Y1_LOW_PROB, WARTS_PER_BM,
)
from src.model.heatmaps import compute_custom_heatmap_grids

GRID_PLANES = 64  # tangent planes kept by ``WartBound.allows``


def most_fungi_on_a_block(cycles: int) -> float:
    """The most fungi any block can grow in a harvest: 1/9 of its foliage, which is one unless hats pop it off (``pop``
    follows the most they can) and at most one a cycle; or a cleared block's 40% of 1/9 a cycle."""
    foliage, popped = 1.0, 0.0
    for cycle in range(1, cycles):
        grown = FUNG_GROWTH_CHANCE * CRMS_FUNG_CHANCE * foliage
        popped += CRMS_ROOTS_CHANCE * (1.0 - (1.0 - WART_Y1_LOW_PROB * min(1.0, grown)) ** 24)
        foliage = min(cycle + 1.0, 1.0 + popped)
    return min(1.0, CRMS_FUNG_CHANCE * max(foliage, cycles * CLEARED_EDGE_GROWTH_CHANCE))


class WartBound:
    """Most wart blocks (blast chamber at 100%) any layout with F fungi on the platform can give in the 3D estimate.

    A voxel gets a wart block with chance at most 1 - prod_z (1 - f_z w_z), f_z the fungi on block z and w_z the chance
    one there puts a wart block in it. With f_z at most ``cap``, that is at most 1 - exp(-k sum_z f_z w_z) for
    k = -log(1 - a) / a, a = cap max w: concave in f, so it stays under its tangent plane at any point. The best a plane
    allows with F fungi in all is a greedy fill, piecewise linear in F; the lowest of a few planes is the bound."""

    def __init__(self, length: int, width: int, cycles: int):
        n = length * width
        cap = most_fungi_on_a_block(cycles)
        warts = []
        for z in range(n):
            one = np.zeros((length, width))
            one[z // width, z % width] = 1.0
            warts.append(compute_custom_heatmap_grids(length, width, one)[2].ravel())
        warts = np.array(warts)
        warts = warts[:, warts.any(axis=0)]
        a = min(cap * float(warts.max()), 1.0 - 1e-9)
        k = -np.log1p(-a) / a
        self._warts, self._k, self._cap = warts, k, cap
        self._slopes, self._starts, self._next = np.zeros((GRID_PLANES, n)), np.full(GRID_PLANES, np.inf), 0
        self.nodes = np.arange(n + 1) * cap  # where the fill moves on to the next block
        self.planes = [np.concatenate(([0.0], np.full(n, AVG_WARTS * cap))).cumsum()]
        for share in (0.1, 0.2, 0.3, 0.45, 0.65, 0.9):
            total = share * n * CRMS_FUNG_CHANCE
            f = np.full(n, total / n)
            for step in range(41):  # Frank-Wolfe towards the best place for the plane; any f gives a valid one
                left = np.exp(-k * (f @ warts))
                slope = k * (warts @ left)
                best = np.argsort(-slope)
                if step == 40:
                    break
                full = int(total // cap)
                fill = np.zeros(n)
                fill[best[:full]] = cap
                if full < n:
                    fill[best[full]] = total - full * cap
                f = f + 2.0 / (step + 3.0) * (fill - f)
            start = float((1.0 - left).sum() - slope @ f)
            self.planes.append(start + np.concatenate(([0.0], slope[best] * cap)).cumsum())

    def allows(self, grid: np.ndarray, needed: float) -> bool:
        """Whether a layout with ``grid``'s fungi on each block could give ``needed`` wart blocks. Far cheaper than the 3D
        estimate: the tangent planes at the last grids that got past the others are kept, and rule out most like them."""
        f = np.asarray(grid, dtype=np.float64).ravel()
        if float(f.max()) > self._cap:
            return True
        if float(np.min(self._starts + self._slopes @ f)) < needed:
            return False
        left = np.exp(-self._k * (f @ self._warts))
        slope = self._k * (self._warts @ left)
        most = float((1.0 - left).sum())
        self._slopes[self._next], self._starts[self._next] = slope, most - float(slope @ f)
        self._next = (self._next + 1) % GRID_PLANES
        return most >= needed

    def __call__(self, fungi: np.ndarray) -> np.ndarray:
        return np.min([np.interp(fungi, self.nodes, plane) for plane in self.planes], axis=0)

    def most_income(self, fungi: np.ndarray, blast_effic: float, cost: float) -> np.ndarray:
        """Largest ``wart blocks * blast_effic / WARTS_PER_BM - cost * F`` over every F up to ``fungi``."""
        out = []
        for plane in self.planes:
            value = plane * blast_effic / WARTS_PER_BM - cost * self.nodes
            so_far = np.maximum.accumulate(value)
            at = np.clip(np.searchsorted(self.nodes, fungi, side="right") - 1, 0, len(value) - 1)
            out.append(np.maximum(so_far[at], np.interp(fungi, self.nodes, value)))
        return np.min(out, axis=0)


@lru_cache(maxsize=8)
def wart_bound(length: int, width: int, cycles: int) -> WartBound:
    return WartBound(length, width, cycles)


def most_net_bm(fungi: np.ndarray, bm_prod: np.ndarray, blast_effic: float, warts: Optional[WartBound]) -> np.ndarray:
    """Upper bound on the Net Bone Meal of scored layouts (``bm_prod``: bone meal used less what composting gives back).
    Without ``warts`` it is the linear estimate, which is one too."""
    made = AVG_WARTS * fungi if warts is None else warts(fungi)
    return made * float(blast_effic) / WARTS_PER_BM - AVG_BM_TO_GROW_FUNG * fungi - bm_prod
