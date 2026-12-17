import math
import threading

import numpy as np
from src.core.constants import (
    BLOCK_TYPES,
    NT_MAX_HT,
    NT_MAX_RAD,
    NT_MAX_WD,
)
from src.model import native
from src.model.heatmap_loader import heatmap_array_xyz


# Precomputed (block_type, dx, dz, y) kernel derived from heatmap_array_xyz[b, row_from_top, z, x]
_HEATMAP_KERNEL_XZY = np.ascontiguousarray(
    np.transpose(heatmap_array_xyz[: len(BLOCK_TYPES), ::-1, :, :], (0, 3, 2, 1)),
    dtype=np.float64,
)
_HEATMAP_ALL_KERNEL_XZY = np.ascontiguousarray(np.sum(_HEATMAP_KERNEL_XZY, axis=0), dtype=np.float64)


def _apply_3d_obstructions(
    occ: np.ndarray,
    length: int,
    width: int,
    cleared_cells=(),
    overhead_occluded_layers: int = 0,
) -> None:
    """Pre-block voxels occupied by downward clearing pistons (y=1) and overhead core layers (y=1, y=2)."""
    layers = max(0, min(2, int(overhead_occluded_layers)))
    if layers >= 1:
        occ[NT_MAX_RAD : NT_MAX_RAD + length, NT_MAX_RAD : NT_MAX_RAD + width, 1 : 1 + layers] = 1.0
    for r, c in cleared_cells:
        rr, cc = int(r), int(c)
        if 0 <= rr < length and 0 <= cc < width:
            occ[NT_MAX_RAD + rr, NT_MAX_RAD + cc, 1] = 1.0


# The kernel's (dx, dz) columns, all block types together then each type, grouped where identical (the kernel is
# symmetric, so its 49 offsets share 7 columns): a fungus's factors are worked out once per distinct column
_KERNEL_COLUMNS = np.concatenate([_HEATMAP_ALL_KERNEL_XZY[None], _HEATMAP_KERNEL_XZY], axis=0)
_COLUMN_VALUES, _COLUMN_OF_OFFSET = np.unique(
    _KERNEL_COLUMNS.transpose(1, 2, 0, 3).reshape(NT_MAX_WD * NT_MAX_WD, -1), axis=0, return_inverse=True
)
_COLUMN_OF_OFFSET = _COLUMN_OF_OFFSET.reshape(NT_MAX_WD, NT_MAX_WD)
_COLUMN_VALUES = _COLUMN_VALUES.reshape(-1, len(BLOCK_TYPES) + 1, NT_MAX_HT)  # [column, all/stem/shroom/wart, y]
_COLUMN_ALL = np.ascontiguousarray(_COLUMN_VALUES[:, 0, :])
_COLUMN_TYPES = np.ascontiguousarray(_COLUMN_VALUES[:, 1:, :])
# (dx, dz, column) of every offset that can hold a block
_OFFSETS = tuple(
    (dx, dz, int(_COLUMN_OF_OFFSET[dx, dz]))
    for dx in range(NT_MAX_WD)
    for dz in range(NT_MAX_WD)
    if np.any(_COLUMN_ALL[_COLUMN_OF_OFFSET[dx, dz]] > 0.0)
)
# fungi that can reach one voxel of each layer, and the layer's kernel sum (its most blocking when all are certain)
_REACH_PER_LAYER = np.array([sum(1 for _, _, q in _OFFSETS if _COLUMN_ALL[q, y] > 0.0) for y in range(NT_MAX_HT)])
_LAYER_SUM = np.sum(_HEATMAP_ALL_KERNEL_XZY, axis=(0, 1))

# [Heuristic — non-paper] Gauss-Legendre error (Trefethen, ATAP Thm 19.3, n + 1 nodes, on [0, 1]):
# |I - I_n| <= (32/15) M rho^(-2n) / (rho^2 - 1) for f analytic with |f| <= M on the Bernstein ellipse E_rho. f(t) = prod_j (1 - t a_j), 0 <= a_j <= 1, has its roots
# right of [0, 1], so |f| peaks at the ellipse's left end: M = prod_j (1 + a_j (R - 1) / 2), R = (rho + 1/rho) / 2,
# and by concavity log M <= d log(1 + A (R - 1) / (2 d)), A = sum_j a_j <= max chance * layer kernel sum,
# d = fungi in reach. Dividing out fungus i's own factor only lowers M.
_QUAD_LOG_TOL = 30.0  # error per voxel and fungus below e^-30 (about 1e-13) of the fungus's blocks there
_QUAD_RHO = np.array([1.5, 2.0, 3.0, 4.0, 6.0, 8.0, 12.0, 16.0, 24.0, 32.0, 48.0, 64.0, 128.0])
_QUAD_RHO_HALF_GAP = 0.5 * (0.5 * (_QUAD_RHO + 1.0 / _QUAD_RHO) - 1.0)
_QUAD_RHO_CONST = np.log(32.0 / 15.0) - np.log(_QUAD_RHO ** 2 - 1.0) + _QUAD_LOG_TOL
_QUAD_RHO_DENOM = 2.0 * np.log(_QUAD_RHO)
_QUAD_CHANCE_STEPS = 128
_NODE_CACHE = {}
# per-thread scratch arrays, reused between calls (fresh multi-megabyte arrays cost more in page faults than the maths)
_SCRATCH = threading.local()
_SCRATCH_KEEP_MAX = 1 << 21  # doubles (16 MB); bigger platforms allocate per call


_GAUSS_CACHE = {}


def _gauss_legendre(m: int):
    """Gauss-Legendre nodes and weights on [-1, 1], computed once per size."""
    nodes = _GAUSS_CACHE.get(m)
    if nodes is None:
        nodes = _GAUSS_CACHE[m] = np.polynomial.legendre.leggauss(m)
    return nodes


def _quantised_chance(max_chance: float) -> float:
    """``max_chance`` rounded UP to a multiple of 1/128 (at most 1). The node counts only grow with the chance, so the
    error bound still holds, and neighbouring layouts share their node tables instead of each building its own."""
    return min(1.0, math.ceil(max_chance * _QUAD_CHANCE_STEPS) / _QUAD_CHANCE_STEPS)


def _layer_nodes(max_chance: float, n_fungi: int):
    """Gauss-Legendre nodes for every layer, flattened: (layer of each node, node t on [0, 1], weight).

    The integrand is a polynomial of degree below the fungi in reach d, so ceil(d / 2) nodes are exact;
    fewer when the error bound above already allows it. Cached per (max chance rounded up, fungus count)."""
    key = (_quantised_chance(max_chance), min(n_fungi, NT_MAX_WD * NT_MAX_WD))
    nodes = _NODE_CACHE.get(key)
    if nodes is not None:
        return nodes
    reach = np.minimum(_REACH_PER_LAYER, key[1])
    d = np.maximum(reach, 1)[:, None]
    log_m = d * np.log1p(max_chance * _LAYER_SUM[:, None] * _QUAD_RHO_HALF_GAP[None, :] / d)
    bound = 1 + np.ceil(np.min((_QUAD_RHO_CONST[None, :] + log_m) / _QUAD_RHO_DENOM[None, :], axis=1)).astype(int)
    counts = np.maximum(1, np.minimum((reach + 1) // 2, bound))
    layer_of, ts, ws = [], [], []
    for y, m in enumerate(counts):
        t, w = _gauss_legendre(int(m))
        layer_of.append(np.full(int(m), y))
        ts.append(0.5 * (t + 1.0))
        ws.append(0.5 * w)
    nodes = (np.concatenate(layer_of), np.concatenate(ts), np.concatenate(ws))
    if len(_NODE_CACHE) > 4096:
        _NODE_CACHE.clear()
    _NODE_CACHE[key] = nodes
    return nodes


def _scratch(name: str, shape) -> np.ndarray:
    """An uninitialised C-ordered float array of ``shape``, reused per thread when not too big."""
    size = int(np.prod(shape))
    if size > _SCRATCH_KEEP_MAX:
        return np.empty(shape, dtype=np.float64)
    buf = getattr(_SCRATCH, name, None)
    if buf is None or buf.size < size:
        buf = np.empty(max(size, 1 << 16), dtype=np.float64)
        setattr(_SCRATCH, name, buf)
    return buf[:size].reshape(shape)


def _random_order_generation(length: int, width: int, des_fungi_grid, cleared_cells, overhead_occluded_layers,
                             wart_total_only: bool):
    """Expected blocks each type puts in each voxel when fungi grow in a uniformly random order.

    Fungi grow in no fixed order (each grows when a growth attempt first succeeds), so the order is
    taken as uniformly random, which is the same as giving every fungus an independent uniform time
    u in [0, 1]. A fungus growing at time t finds voxel v free with chance
    prod_{j != i} (1 - t a_j(v)), a_j(v) = P(fungus j) * P(j puts any block at v); averaging over t gives
        free_i(v) = (1 - static(v)) * int_0^1 prod_{j != i} (1 - t a_j(v)) dt,
    the same under every rotation and reflection of the platform (the old row-by-row order was not).
    The integral is Gauss-Legendre with per-layer node counts (``_layer_nodes``); at node t,
    prod_{j != i} = exp(sum_j log(1 - t a_j)) / (1 - t a_i), and 1 - t a_i > 0 since t < 1.
    Sums over fungi are shifts of the platform grid, one per kernel offset.

    Returns the wart-block total (``wart_total_only``) or the (block type, x, z, y) grids; None when no fungus grows.
    """
    p_length, p_width = int(length), int(width)
    if p_length <= 0 or p_width <= 0 or des_fungi_grid is None:
        return None
    src = np.asarray(des_fungi_grid, dtype=np.float64)[:p_length, :p_width]
    if src.size == 0 or not np.any(src):
        return None
    shape = (NT_MAX_RAD + p_length + NT_MAX_RAD, NT_MAX_RAD + p_width + NT_MAX_RAD, NT_MAX_HT)
    # Platform cells laid out with the padded voxel grid's row length, so the shift onto kernel offset (dx, dz)
    # is one contiguous slice at flat offset dx * row + dz (the padding cells hold no fungus)
    row = shape[1]
    n_cells = (p_length - 1) * row + p_width
    flat_chances = np.zeros((p_length, row), dtype=np.float64)
    flat_chances[: src.shape[0], : src.shape[1]] = src
    flat_chances = flat_chances.ravel()[:n_cells]
    # an expected count above 1 (many cycles on one block) can't block a voxel more than surely
    flat_capped = np.minimum(flat_chances, 1.0)
    layer_of, t, w = _layer_nodes(float(np.max(flat_capped)), int(np.count_nonzero(flat_capped)))
    shifts = [(dx * row + dz, q) for dx, dz, q in _OFFSETS]
    n_columns, n_nodes = _COLUMN_ALL.shape[0], t.size

    # (column, cell, node): 1 - t a for every fungus, distinct kernel column and (layer, node) pair
    keep = _scratch("keep", (n_columns, n_cells, n_nodes))
    np.multiply(flat_capped[None, :, None], (_COLUMN_ALL[:, layer_of] * t[None, :])[:, None, :], out=keep)
    np.subtract(1.0, keep, out=keep)
    per_fungus = _scratch("per_fungus", keep.shape)
    np.log(keep, out=per_fungus)
    all_keep = _scratch("all_keep", (shape[0] * row, n_nodes))
    all_keep.fill(0.0)
    for start, q in shifts:
        all_keep[start : start + n_cells] += per_fungus[q]
    # w_k (1 - static(v)) prod_j (1 - t_k a_j(v)) per voxel column and (layer, node)
    np.exp(all_keep, out=all_keep)
    all_keep *= w
    static_occ = np.zeros(shape, dtype=np.float64)
    _apply_3d_obstructions(static_occ, p_length, p_width, cleared_cells, overhead_occluded_layers)
    static_free = 1.0 - static_occ.reshape(-1, NT_MAX_HT)
    for y in np.flatnonzero(np.any(static_occ.reshape(-1, NT_MAX_HT), axis=0)):
        all_keep[:, layer_of == y] *= static_free[:, y, None]

    if wart_total_only:
        # sum_i c_i K_wb(v - x_i) sum_k w_k prod_all(v) / (1 - t_k a_i(v)), gathered back onto each fungus
        at_fungus = per_fungus
        at_fungus.fill(0.0)
        for start, q in shifts:
            at_fungus[q] += all_keep[start : start + n_cells]
        at_fungus /= keep
        per_column = np.matmul(flat_chances, at_fungus)  # (column, node)
        return float(np.sum(per_column * _COLUMN_TYPES[:, 2, layer_of]))
    np.divide(flat_chances[None, :, None], keep, out=keep)  # c_i / (1 - t a_i)
    layer_starts = np.flatnonzero(np.r_[True, layer_of[1:] != layer_of[:-1]])
    gen = np.zeros((len(BLOCK_TYPES), shape[0] * row, NT_MAX_HT), dtype=np.float64)
    spread = _scratch("spread", all_keep.shape)
    for b in range(len(BLOCK_TYPES)):
        np.multiply(keep, _COLUMN_TYPES[:, b, layer_of][:, None, :], out=per_fungus)
        spread.fill(0.0)
        for start, q in shifts:
            spread[start : start + n_cells] += per_fungus[q]
        spread *= all_keep
        gen[b][:, layer_of[layer_starts]] = np.add.reduceat(spread, layer_starts, axis=1)
    return gen.reshape((len(BLOCK_TYPES),) + shape)

def calc_3d_wart_blocks(
    length: int,
    width: int,
    des_fungi_grid: np.ndarray,
    cleared_cells=(),
    overhead_occluded_layers: int = 0,
) -> float:
    """Fast scalar total expected wart blocks from the 3D overlapping heatmap (unscaled by blast chamber eff.).

    [Heuristic — non-paper] fungi grow in a uniformly random order (see ``_random_order_generation``).
    Equal to ``float(np.sum(compute_custom_heatmap_grids(length, width, des_fungi_grid,
    cleared_cells=cleared_cells, overhead_occluded_layers=overhead_occluded_layers)[2]))``,
    without building the three per-block-type 3D output arrays.
    """
    if native.available():  # optional C99 kernel, same maths (src/model/native); NumPy below is the reference
        return native.wart_blocks_3d(length, width, des_fungi_grid, cleared_cells, overhead_occluded_layers)
    total = _random_order_generation(length, width, des_fungi_grid, cleared_cells, overhead_occluded_layers, True)
    return 0.0 if total is None else total


def compute_custom_heatmap_grids(
    length: int,
    width: int,
    des_fungi_grid: np.ndarray,
    cleared_cells=(),
    overhead_occluded_layers: int = 0,
) -> np.ndarray:
    """Compute custom 3D block probability grids from a platform desired-fungi grid.

    Returns shape ``(len(BLOCK_TYPES) + 1, NT_MAX_RAD + length + NT_MAX_RAD,
    NT_MAX_RAD + width + NT_MAX_RAD, NT_MAX_HT)`` indexed ``[block_type, x, z, y]``
    where slices ``0..2`` are Stems, Shroomlights, Wart Blocks (VRM 0), and slice ``3``
    is combined occupancy across those three block types (excluding static hardware obstructions).
    Fungi grow in a uniformly random order, so mirrored layouts give mirrored grids (``_random_order_generation``).
    """
    p_length = int(length)
    p_width = int(width)
    n_blocks = len(BLOCK_TYPES)
    hf_grids = np.zeros(
        (n_blocks + 1, NT_MAX_RAD + p_length + NT_MAX_RAD, NT_MAX_RAD + p_width + NT_MAX_RAD, NT_MAX_HT),
        dtype=np.float64,
    )
    gen = _random_order_generation(length, width, des_fungi_grid, cleared_cells, overhead_occluded_layers, False)
    if gen is None:
        return hf_grids
    hf_grids[:n_blocks] = gen
    hf_grids[n_blocks] = gen[0] + gen[1] + gen[2]
    return hf_grids
