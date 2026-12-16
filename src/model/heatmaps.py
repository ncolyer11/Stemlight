import numpy as np
from src.core.constants import (
    BLOCK_TYPES,
    NT_MAX_HT,
    NT_MAX_RAD,
    NT_MAX_WD,
)
from src.model.heatmap_loader import heatmap_array_xyz


# Precomputed (block_type, dx, dz, y) kernel derived from heatmap_array_xyz[b, row_from_top, z, x]
_HEATMAP_KERNEL_XZY = np.ascontiguousarray(
    np.transpose(heatmap_array_xyz[: len(BLOCK_TYPES), ::-1, :, :], (0, 3, 2, 1)),
    dtype=np.float64,
)
_HEATMAP_ALL_KERNEL_XZY = np.ascontiguousarray(np.sum(_HEATMAP_KERNEL_XZY, axis=0), dtype=np.float64)
_HEATMAP_WB_KERNEL_XZY = np.ascontiguousarray(_HEATMAP_KERNEL_XZY[2], dtype=np.float64)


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


def calc_3d_wart_blocks(
    length: int,
    width: int,
    des_fungi_grid: np.ndarray,
    cleared_cells=(),
    overhead_occluded_layers: int = 0,
) -> float:
    """Fast scalar total expected wart blocks from the 3D overlapping heatmap (unscaled by blast chamber eff.).

    Algebraically identical to ``float(np.sum(compute_custom_heatmap_grids(length, width, des_fungi_grid,
    cleared_cells=cleared_cells, overhead_occluded_layers=overhead_occluded_layers)[2]))``,
    avoiding the three per-block-type 3D output arrays.
    """
    p_length = int(length)
    p_width = int(width)
    if p_length <= 0 or p_width <= 0 or des_fungi_grid is None:
        return 0.0

    grid = np.asarray(des_fungi_grid, dtype=np.float64)
    occ = np.zeros(
        (NT_MAX_RAD + p_length + NT_MAX_RAD, NT_MAX_RAD + p_width + NT_MAX_RAD, NT_MAX_HT),
        dtype=np.float64,
    )
    _apply_3d_obstructions(occ, p_length, p_width, cleared_cells, overhead_occluded_layers)
    total_wb = 0.0
    k_all = _HEATMAP_ALL_KERNEL_XZY
    k_wb = _HEATMAP_WB_KERNEL_XZY
    rows = min(p_length, grid.shape[0])
    cols = min(p_width, grid.shape[1])
    for nylium_x in range(rows):
        for nylium_z in range(cols):
            fungus_chance = float(grid[nylium_x, nylium_z])
            if fungus_chance == 0.0:
                continue
            occ_sl = occ[nylium_x : nylium_x + NT_MAX_WD, nylium_z : nylium_z + NT_MAX_WD, :]
            free = 1.0 - occ_sl
            total_wb += fungus_chance * float(np.sum(free * k_wb))
            occ_sl += fungus_chance * (free * k_all)
    return total_wb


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
    """
    p_length = int(length)
    p_width = int(width)
    hf_length = NT_MAX_RAD + p_length + NT_MAX_RAD
    hf_width = NT_MAX_RAD + p_width + NT_MAX_RAD
    hf_grids = np.zeros(
        (len(BLOCK_TYPES) + 1, hf_length, hf_width, NT_MAX_HT),
        dtype=np.float64,
    )
    if p_length <= 0 or p_width <= 0 or des_fungi_grid is None:
        return hf_grids

    grid = np.asarray(des_fungi_grid, dtype=np.float64)
    n_blocks = len(BLOCK_TYPES)
    occ_total = np.zeros((hf_length, hf_width, NT_MAX_HT), dtype=np.float64)
    _apply_3d_obstructions(occ_total, p_length, p_width, cleared_cells, overhead_occluded_layers)
    for nylium_x in range(min(p_length, grid.shape[0])):
        for nylium_z in range(min(p_width, grid.shape[1])):
            fungus_chance = float(grid[nylium_x, nylium_z])
            if fungus_chance == 0.0:
                continue
            x_sl = slice(nylium_x, nylium_x + NT_MAX_WD)
            z_sl = slice(nylium_z, nylium_z + NT_MAX_WD)
            occ = occ_total[x_sl, z_sl, :]
            # one fungus puts at most one block type in each spot, so only earlier fungi can be in the way
            # of this one's blocks, not its own stem in the way of its own wart blocks
            free = 1.0 - occ
            for b in range(n_blocks):
                weighted_chance = fungus_chance * _HEATMAP_KERNEL_XZY[b]
                gen_chance = free * weighted_chance
                hf_grids[b, x_sl, z_sl, :] += gen_chance
                hf_grids[n_blocks, x_sl, z_sl, :] += gen_chance
                occ += gen_chance
    return hf_grids
