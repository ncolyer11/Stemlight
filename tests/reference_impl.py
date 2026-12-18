"""Verbatim copies of the fitness functions as they were before the windowed rewrite.

These are the trusted reference the fast versions in src/model/foliage_grid.py are
checked against in tests/test_fitness.py. Don't tidy or optimise anything in here, the whole
point is that it stays exactly as it was (including the missing twisting_grid in
warped_calc_hf_dist, which is why it can't be called as is)."""

import numpy as np

from src.core.constants import *
from tools.heatmap_data import heatmap_array_xyz

# The following functions are designed to have little to no looped function calls,
# resulting in some repetitive code

# If you've ever done assembly coding, you'd know how expensive function calls are

def fast_calc_fung_dist(length, width, nylium_type, disp_coords, cycles, blocked_blocks):
    """Calculate the distribution of foliage for a given set of dispenser offsets fast"""
    if nylium_type == WARPED:
        return warped_calc_fung_dist(length, width, disp_coords, cycles, blocked_blocks)
    
    # 2D array for storing distribution of all the foliage
    foliage_grid = np.zeros((length, width))
    row, col = np.ogrid[:length, :width]

    bm_for_prod = 0.0
    for cyc in range(cycles):
        for disp in disp_coords:
            disp_row, disp_col = disp.row, disp.col
            
            row1 = np.abs(row - disp_row).astype(int)
            col1 = np.abs(col - disp_col).astype(int)
            
            sel_chance = np.where((row1 > 2) | (col1 > 2), 0,
                                NETHER_FOLIAGE_SEL_CACHE[np.minimum(row1, 2), np.minimum(col1, 2)])
            for row2, col2 in blocked_blocks:
                sel_chance[row2, col2] = 0

            disp_chance = (1 - foliage_grid[disp_row, disp_col])

            bm_for_prod += disp_chance
            # Again, don't double multiply the air chance above a selected dispenser
            foliage_grid += (1 - foliage_grid) * np.where(row1 + col1 == 0, 1, disp_chance) \
                            * sel_chance
    
        # Clear foliage only on top of cleared dispensers between cycles (except last cycle)
        if cyc < cycles - 1:
            for disp in disp_coords:
                if disp.cleared == CLEARED:
                    foliage_grid[disp.row, disp.col] = 0

    total_folige = np.sum(foliage_grid)
    bm_from_compost = (8 / 9 * np.sum(foliage_grid)) / FOLIAGE_PER_BM
    return total_folige / 9, bm_for_prod - bm_from_compost

def warped_calc_fung_dist(length, width, disp_coords, cycles, blocked_blocks):
    """Calculate the distribution of foliage for warped separately to crimson as it's slower"""
    # 2D array for storing distribution of all the foliage
    foliage_grid = np.zeros((length, width))

    # 2D array for storing distribution of desired fungus
    des_fungi_grid = np.zeros((length, width))
    # a cleared dispenser's block grows a fungus from its foliage only 40% of the time on the platform's edge, never inside
    fung_weight = np.full((length, width), WARP_FUNG_CHANCE)
    for disp in disp_coords:
        if disp.cleared == CLEARED:
            edge = disp.row in (0, length - 1) or disp.col in (0, width - 1)
            fung_weight[disp.row, disp.col] = 0.4 * WARP_FUNG_CHANCE if edge else 0.0
    # 'bm_for_prod': bone meal used during 1 cycle of firing all the given dispensers
    bm_for_prod = 0.0
    # Keep track of sprouts to deduct later from foliage compost total
    sprouts_grid = np.zeros((length, width))
    twisting_grid = np.zeros((length, width))
    row, col = np.ogrid[:length, :width]
    for cyc in range(cycles):
        for disp in disp_coords:
            disp_row, disp_col = disp.row, disp.col

            row1 = np.abs(row - disp_row).astype(int)
            col1 = np.abs(col - disp_col).astype(int)
            sel_chance = np.where((row1 > 2) | (col1 > 2), 0,
                                  NETHER_FOLIAGE_SEL_CACHE[np.minimum(row1, 2),
                                                           np.minimum(col1, 2)])
            for row2, col2 in blocked_blocks:
                sel_chance[row2, col2] = 0
            
            disp_chance = (1 - foliage_grid[disp_row, disp_col])
            bm_for_prod += disp_chance
            # Again, again, don't double multiply the air chance above a selected dispenser
            foliage_chance = sel_chance * np.where(row1 + col1 == 0, 1, disp_chance)

            des_fungi_grid += (1 - foliage_grid) * foliage_chance * fung_weight
            
            foliage_grid += (1 - foliage_grid) * foliage_chance
            
            # As it's warped nylium, generate sprouts
            sprouts_chance = (1 - foliage_grid) * foliage_chance
            foliage_grid += sprouts_chance
            sprouts_grid += sprouts_chance
            
            # Also generate twisting vines, which may or may not have a significant effect
            new_disp_chance = (1 - foliage_grid[disp_row, disp_col])
            twisting_chance = (1 - foliage_grid) * TWISTING_SEL_CHANCE \
                              * np.where(row1 + col1 == 0, 1, new_disp_chance) \
                              * ((row1 <= 3) & (col1 <= 3))
            for row2, col2 in blocked_blocks:
                twisting_chance[row2, col2] = 0
            foliage_grid += twisting_chance
            twisting_grid += twisting_chance

        # Clear foliage only between cycles (except last cycle)
        if cyc < cycles - 1:
            for disp in disp_coords:
                if disp.cleared == CLEARED:
                    foliage_grid[disp.row, disp.col] = 0
                    sprouts_grid[disp.row, disp.col] = 0
                    twisting_grid[disp.row, disp.col] = 0
    
    total_des_fungi = np.sum(des_fungi_grid)
    # Sprouts don't drop as an item here, only 1 in 3 twisting vines drops and those compost at 50%
    composted_plants = np.sum(foliage_grid - sprouts_grid - (1 - TWISTING_COMPOST_WEIGHT) * twisting_grid) - total_des_fungi
    bm_from_compost = composted_plants / FOLIAGE_PER_BM
    return total_des_fungi, bm_for_prod - bm_from_compost

def fast_calc_hf_dist(length, width, nylium_type, disp_coords, cycles, blocked_blocks):
    """Doesn't take into account stem occlusion (for speed), but should still optimise fine"""
    p_length = length
    p_width = width
    if nylium_type == WARPED:
        return warped_calc_hf_dist(p_length, p_width, disp_coords, cycles, blocked_blocks)
    
    # 2D array for storing distribution of all the foliage
    foliage_grid = np.zeros((p_length, p_width))
    row, col = np.ogrid[:p_length, :p_width]
    bm_for_prod = 0.0
    for cyc in range(cycles):
        for disp in disp_coords:
            disp_row, disp_col = disp.row, disp.col
            
            row1 = np.abs(row - disp_row).astype(int)
            col1 = np.abs(col - disp_col).astype(int)
            
            sel_chance = np.where((row1 > 2) | (col1 > 2), 0,
                                NETHER_FOLIAGE_SEL_CACHE[np.minimum(row1, 2), np.minimum(col1, 2)])
            for row2, col2 in blocked_blocks:
                sel_chance[row2, col2] = 0
            
            disp_chance = (1 - foliage_grid[disp_row, disp_col])
            bm_for_prod += disp_chance
            foliage_grid += (1 - foliage_grid) * np.where(row1 + col1 == 0, 1, disp_chance) \
                            * sel_chance

        # Clear foliage only on top of cleared dispensers between cycles (except last cycle)
        if cyc < cycles - 1:
            for disp in disp_coords:
                # Clear foliage only on top of cleared dispensers except
                if disp.cleared == CLEARED:
                    foliage_grid[disp.row, disp.col] = 0
    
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
    # 2D array for storing distribution of all the foliage
    foliage_grid = np.zeros((p_length, p_width))

    # 2D array for storing distribution of desired fungus
    des_fungi_grid = np.zeros((p_length, p_width))
    # a cleared dispenser's block grows a fungus from its foliage only 40% of the time on the platform's edge, never inside
    fung_weight = np.full((p_length, p_width), WARP_FUNG_CHANCE)
    for disp in disp_coords:
        if disp.cleared == CLEARED:
            edge = disp.row in (0, p_length - 1) or disp.col in (0, p_width - 1)
            fung_weight[disp.row, disp.col] = 0.4 * WARP_FUNG_CHANCE if edge else 0.0
    # 'bm_for_prod': bone meal used during 1 cycle of firing all the given dispensers
    bm_for_prod = 0.0
    # Keep track of sprouts to deduct later from foliage compost total
    sprouts_grid = np.zeros((p_length, p_width))

    row, col = np.ogrid[:p_length, :p_width]
    for cyc in range(cycles):
        for disp in disp_coords:
            disp_row, disp_col = disp.row, disp.col

            row1 = np.abs(row - disp_row).astype(int)
            col1 = np.abs(col - disp_col).astype(int)
            sel_chance = np.where((row1 > 2) | (col1 > 2), 0,
                                NETHER_FOLIAGE_SEL_CACHE[np.minimum(row1, 2),
                                                               np.minimum(col1, 2)])
            for row2, col2 in blocked_blocks:
                sel_chance[row2, col2] = 0

            disp_chance = (1 - foliage_grid[disp_row, disp_col])
            bm_for_prod += disp_chance
            foliage_chance = sel_chance * np.where(row1 + col1 == 0, 1, disp_chance)

            des_fungi_grid += (1 - foliage_grid) * foliage_chance * fung_weight
            
            foliage_grid += (1 - foliage_grid) * foliage_chance
            
            # As it's warped nylium, generate sprouts
            sprouts_chance = (1 - foliage_grid) * foliage_chance
            foliage_grid += sprouts_chance
            sprouts_grid += sprouts_chance
            
            # Also generate twisting vines, which may or may not have a significant effect
            new_disp_chance = (1 - foliage_grid[disp_row, disp_col])
            twisting_chance = (1 - foliage_grid) * TWISTING_SEL_CHANCE \
                              * np.where(row1 + col1 == 0, 1, new_disp_chance) \
                              * ((row1 <= 3) & (col1 <= 3))
            for row2, col2 in blocked_blocks:
                twisting_chance[row2, col2] = 0
            foliage_grid += twisting_chance
            twisting_grid += twisting_chance

        # Clear foliage only on top of cleared dispensers between cycles (except last cycle)
        if cyc < cycles - 1:
            for disp in disp_coords:
                # Clear foliage only on top of cleared dispensers
                if disp.cleared == CLEARED:
                    foliage_grid[disp.row, disp.col] = 0
                    sprouts_grid[disp.row, disp.col] = 0
                    twisting_grid[disp.row, disp.col] = 0
   
    bm_from_compost = (np.sum(foliage_grid - des_fungi_grid - sprouts_grid)) / FOLIAGE_PER_BM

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
