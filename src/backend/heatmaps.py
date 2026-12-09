import numpy as np
from src.assets.constants import (
    BLOCK_TYPES,
    NT_MAX_HT,
    NT_MAX_RAD,
    NT_MAX_WD,
)
from src.assets.heatmap_loader import heatmap_array_xyz


# Precomputed (block_type, dx, dz, y) kernel derived from heatmap_array_xyz[b, row_from_top, z, x]
_HEATMAP_KERNEL_XZY = np.ascontiguousarray(
    np.transpose(heatmap_array_xyz[: len(BLOCK_TYPES), ::-1, :, :], (0, 3, 2, 1)),
    dtype=np.float64,
)


def compute_custom_heatmap_grids(
    length: int,
    width: int,
    des_fungi_grid: np.ndarray,
) -> np.ndarray:
    """Compute custom 3D block probability grids from a platform desired-fungi grid.

    Returns shape ``(len(BLOCK_TYPES) + 1, NT_MAX_RAD + length + NT_MAX_RAD,
    NT_MAX_RAD + width + NT_MAX_RAD, NT_MAX_HT)`` indexed ``[block_type, x, z, y]``
    where slices ``0..2`` are Stems, Shroomlights, Wart Blocks (VRM 0), and slice ``3``
    is combined occupancy across those three block types.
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
    for nylium_x in range(min(p_length, grid.shape[0])):
        for nylium_z in range(min(p_width, grid.shape[1])):
            fungus_chance = float(grid[nylium_x, nylium_z])
            if fungus_chance == 0.0:
                continue
            x_sl = slice(nylium_x, nylium_x + NT_MAX_WD)
            z_sl = slice(nylium_z, nylium_z + NT_MAX_WD)
            occ = hf_grids[n_blocks, x_sl, z_sl, :]
            # one fungus puts at most one block type in each spot, so only earlier fungi can be in the way
            # of this one's blocks, not its own stem in the way of its own wart blocks
            free = 1.0 - occ
            for b in range(n_blocks):
                weighted_chance = fungus_chance * _HEATMAP_KERNEL_XZY[b]
                gen_chance = free * weighted_chance
                hf_grids[b, x_sl, z_sl, :] += gen_chance
                occ += gen_chance
    return hf_grids
