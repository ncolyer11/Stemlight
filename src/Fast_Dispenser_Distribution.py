"""A minimal program that helps calculate the optimal position to place
n dispensers on a custom size grid of nylium as fast as possible"""

import numpy as np

from src.Assets.constants import (
    CLEARED, FOLIAGE_PER_BM, NETHER_FOLIAGE_SEL_CACHE, NT_MAX_HT, NT_MAX_RAD, NT_MAX_WD,
    TWISTING_SEL_CHANCE, WARPED, WARP_FUNG_CHANCE
)
from src.Assets.heatmap_loader import heatmap_array_xyz


# The following functions are designed to have little to no looped function calls,
# resulting in some repetitive code

# If you've ever done assembly coding, you'd know how expensive function calls are

_SEL_WINDOW_CACHE = {}

def _build_windows(length, width, disp_coords, blocked_blocks):
    """Precompute each dispenser's clipped 5x5 window and its selection chances.

    A dispenser can't select anything more than 2 blocks away, so everything outside that window
    can be skipped. Blocked blocks are masked inside the window here, once per call, instead of
    once per dispenser per cycle. Each entry is (disp_row, disp_col, window slices, sel_chance
    sub-array, dispenser's index inside the window, its own selection chance)."""
    windows = []
    for disp in disp_coords:
        disp_row, disp_col = disp.row, disp.col
        row0, row1 = max(0, disp_row - 2), min(length, disp_row + 3)
        col0, col1 = max(0, disp_col - 2), min(width, disp_col + 3)

        # The window's selection chances only depend on how it gets clipped at the grid's edges
        key = (disp_row - row0, row1 - disp_row, disp_col - col0, col1 - disp_col)
        sel_chance = _SEL_WINDOW_CACHE.get(key)
        if sel_chance is None:
            row_off = np.abs(np.arange(row0, row1) - disp_row)
            col_off = np.abs(np.arange(col0, col1) - disp_col)
            sel_chance = NETHER_FOLIAGE_SEL_CACHE[row_off[:, None], col_off[None, :]]
            sel_chance.flags.writeable = False
            _SEL_WINDOW_CACHE[key] = sel_chance

        masked = False
        for row2, col2 in blocked_blocks:
            if row0 <= row2 < row1 and col0 <= col2 < col1:
                if not masked:
                    # Copy before masking so the cached window stays untouched
                    sel_chance = sel_chance.copy()
                    masked = True
                sel_chance[row2 - row0, col2 - col0] = 0

        centre_row, centre_col = disp_row - row0, disp_col - col0
        windows.append((disp_row, disp_col, (slice(row0, row1), slice(col0, col1)), sel_chance,
                        centre_row, centre_col, sel_chance[centre_row, centre_col]))
    return windows

def _crimson_foliage_grid(length, width, disp_coords, cycles, blocked_blocks):
    """Foliage distribution and bone meal used for crimson nylium"""
    foliage_grid = np.zeros((length, width))
    windows = _build_windows(length, width, disp_coords, blocked_blocks)
    cleared = [(disp.row, disp.col) for disp in disp_coords if disp.cleared == CLEARED]

    bm_for_prod = 0.0
    for _ in range(cycles):
        for disp_row, disp_col, win, sel_chance, centre_row, centre_col, centre_sel in windows:
            disp_chance = 1 - foliage_grid[disp_row, disp_col]
            bm_for_prod += disp_chance

            # Don't double multiply the air chance above a selected dispenser
            new_foliage = sel_chance * disp_chance
            new_foliage[centre_row, centre_col] = centre_sel
            window = foliage_grid[win]
            window += (1 - window) * new_foliage

        # Replicate triggering pistons to clear foliage on top of selected dispensers
        for disp_row, disp_col in cleared:
            foliage_grid[disp_row, disp_col] = 0

    return foliage_grid, bm_for_prod

def _warped_foliage_grids(length, width, disp_coords, cycles, blocked_blocks):
    """Foliage, desired fungi, sprouts and twisting vines distributions, and bone meal used for
    warped nylium"""
    foliage_grid = np.zeros((length, width))
    # 2D array for storing distribution of desired fungus
    des_fungi_grid = np.zeros((length, width))
    # Keep track of sprouts to deduct later from foliage compost total
    sprouts_grid = np.zeros((length, width))
    twisting_grid = np.zeros((length, width))
    windows = _build_windows(length, width, disp_coords, blocked_blocks)
    cleared = [(disp.row, disp.col) for disp in disp_coords if disp.cleared == CLEARED]

    # 'bm_for_prod': bone meal used during 1 cycle of firing all the given dispensers
    bm_for_prod = 0.0
    for _ in range(cycles):
        for disp_row, disp_col, win, sel_chance, centre_row, centre_col, centre_sel in windows:
            disp_chance = 1 - foliage_grid[disp_row, disp_col]
            bm_for_prod += disp_chance
            # Again, don't double multiply the air chance above a selected dispenser
            foliage_chance = sel_chance * disp_chance
            foliage_chance[centre_row, centre_col] = centre_sel

            window = foliage_grid[win]
            not_foliage = 1 - window
            new_foliage = not_foliage * foliage_chance
            des_fungi_grid[win] += new_foliage * WARP_FUNG_CHANCE
            window += new_foliage

            # As it's warped nylium, generate sprouts
            sprouts_chance = (1 - window) * foliage_chance
            window += sprouts_chance
            sprouts_grid[win] += sprouts_chance

            # Also generate twisting vines, which may or may not have a significant effect.
            # These aren't limited to the dispenser's window so this part covers the whole grid
            new_disp_chance = 1 - foliage_grid[disp_row, disp_col]
            twisting_chance = 1 - foliage_grid
            twisting_chance *= TWISTING_SEL_CHANCE
            twisting_chance *= new_disp_chance
            twisting_chance[disp_row, disp_col] = (1 - foliage_grid[disp_row, disp_col]) \
                                                  * TWISTING_SEL_CHANCE
            foliage_grid += twisting_chance
            twisting_grid += twisting_chance

        # Replicate triggering pistons to clear foliage on top of selected dispensers
        for disp_row, disp_col in cleared:
            foliage_grid[disp_row, disp_col] = 0
            des_fungi_grid[disp_row, disp_col] = 0
            sprouts_grid[disp_row, disp_col] = 0
            twisting_grid[disp_row, disp_col] = 0

    return foliage_grid, des_fungi_grid, sprouts_grid, twisting_grid, bm_for_prod

def fast_calc_fung_dist(length, width, nylium_type, disp_coords, cycles, blocked_blocks):
    """Calculate the distribution of foliage for a given set of dispenser offsets fast"""
    if nylium_type == WARPED:
        return warped_calc_fung_dist(length, width, disp_coords, cycles, blocked_blocks)

    foliage_grid, bm_for_prod = _crimson_foliage_grid(length, width, disp_coords, cycles,
                                                      blocked_blocks)

    total_folige = np.sum(foliage_grid)
    bm_from_compost = (8 / 9 * np.sum(foliage_grid)) / FOLIAGE_PER_BM
    return total_folige / 9, bm_for_prod - bm_from_compost

def warped_calc_fung_dist(length, width, disp_coords, cycles, blocked_blocks):
    """Calculate the distribution of foliage for warped separately to crimson as it's slower"""
    foliage_grid, des_fungi_grid, sprouts_grid, twisting_grid, bm_for_prod = \
        _warped_foliage_grids(length, width, disp_coords, cycles, blocked_blocks)

    total_des_fungi = np.sum(des_fungi_grid)
    # Sprouts don't drop as an item here, and twisting vines only have a 1/3 chance of dropping
    composted_plants = np.sum(foliage_grid - sprouts_grid - 2 * twisting_grid / 3) - total_des_fungi
    bm_from_compost = composted_plants / FOLIAGE_PER_BM
    return total_des_fungi, bm_for_prod - bm_from_compost

def fast_calc_hf_dist(length, width, nylium_type, disp_coords, cycles, blocked_blocks):
    """Doesn't take into account stem occlusion (for speed), but should still optimise fine"""
    p_length = length
    p_width = width
    if nylium_type == WARPED:
        return warped_calc_hf_dist(p_length, p_width, disp_coords, cycles, blocked_blocks)
    
    foliage_grid, bm_for_prod = _crimson_foliage_grid(p_length, p_width, disp_coords, cycles,
                                                      blocked_blocks)

    bm_from_compost = (8 / 9 * np.sum(foliage_grid)) / FOLIAGE_PER_BM
    bm_for_prod -= bm_from_compost

    hf_width = NT_MAX_RAD + p_width + NT_MAX_RAD
    hf_length = NT_MAX_RAD + p_length + NT_MAX_RAD
    hf_grid = np.zeros((NT_MAX_HT, hf_width, hf_length))

    # Create coordinate grids
    nylium_x, nylium_z = np.meshgrid(np.arange(p_width), np.arange(p_length))
    y, z, x = np.meshgrid(np.arange(NT_MAX_HT), np.arange(NT_MAX_WD), np.arange(NT_MAX_WD))

    # Calculate heatmap weighting
    heatmap_weighting = foliage_grid / 9

    # Iterate through each x,z coord in the nylium grid/platform 
    for nylium_x_idx, nylium_z_idx in np.ndindex(nylium_x.shape):
        nylium_x_curr = nylium_x[nylium_x_idx, nylium_z_idx]
        nylium_z_curr = nylium_z[nylium_x_idx, nylium_z_idx]
        heatmap_weighting_curr = heatmap_weighting[nylium_x_idx, nylium_z_idx]

        # Calculate weighted chance for all y,z,x coordinates
        weighted_chance = heatmap_weighting_curr * heatmap_array_xyz[2, y, z, x]

        # Update hf_grid for all y,z,x coordinates
        curr = hf_grid[y, nylium_z_curr + z, nylium_x_curr + x]
        hf_grid[y, nylium_z_curr + z, nylium_x_curr + x] += (1 - curr) * weighted_chance

    total_wb = np.sum(hf_grid)
    return total_wb, bm_for_prod

def warped_calc_hf_dist(p_length, p_width, disp_coords, cycles, blocked_blocks):
    """Calculate the distribution of foliage and wart blocks for warped separately to crimson"""
    foliage_grid, des_fungi_grid, sprouts_grid, twisting_grid, bm_for_prod = \
        _warped_foliage_grids(p_length, p_width, disp_coords, cycles, blocked_blocks)

    # Only 1 in 3 twisting vines drop an item, same as in warped_calc_fung_dist and the backend
    bm_from_compost = np.sum(
        foliage_grid - des_fungi_grid - sprouts_grid - 2 * twisting_grid / 3
    ) / FOLIAGE_PER_BM

    width = NT_MAX_RAD + p_width + NT_MAX_RAD
    length = NT_MAX_RAD + p_length + NT_MAX_RAD
    hf_grid = np.zeros((NT_MAX_HT, width, length))

    # Create coordinate grids
    nylium_x, nylium_z = np.meshgrid(np.arange(p_width), np.arange(p_length))
    y, z, x = np.meshgrid(np.arange(NT_MAX_HT), np.arange(NT_MAX_WD), np.arange(NT_MAX_WD))

    # Iterate through each x,z coord in the nylium grid/platform 
    for nylium_x_idx, nylium_z_idx in np.ndindex(nylium_x.shape):
        nylium_x_curr = nylium_x[nylium_x_idx, nylium_z_idx]
        nylium_z_curr = nylium_z[nylium_x_idx, nylium_z_idx]

        heatmap_weighting_curr = des_fungi_grid[nylium_x_idx, nylium_z_idx]

        # Calculate weighted chance for all y,z,x coordinates
        weighted_chance = heatmap_weighting_curr * heatmap_array_xyz[2, y, z, x]

        # Update hf_grid for all y,z,x coordinates
        curr = hf_grid[y, nylium_z_curr + z, nylium_x_curr + x]
        hf_grid[y, nylium_z_curr + z, nylium_x_curr + x] += (1 - curr) * weighted_chance

    total_wb = np.sum(hf_grid)
    return total_wb, bm_for_prod - bm_from_compost
