"""A program that helps calculate the optimal position to place n dispensers on a custom size grid of nylium"""

import math
import time
import itertools
from typing import List, Optional, Tuple

import numpy as np

from src.Assets.constants import (
    AVG_BM_TO_GROW_FUNG, BLOCK_TYPES, CLEARED, CRIMSON, CRMS_FUNG_CHANCE, DEFAULT_OPTIMISER,
    DEFAULT_SOLVER, FOLIAGE_COLLECTION_EFFIC, FOLIAGE_PER_BM, MAX_EXACT_COMPONENT_M,
    NETHER_FOLIAGE_SEL_CACHE, NT_MAX_HT, NT_MAX_RAD, NT_MAX_WD, OPTIMISER_BNB, OPTIMISER_SA,
    SOLVER_EXACT, SOLVER_KIRKWOOD, SOLVER_LIGHT, TWISTING_SEL_CHANCE, UNCLEARED, WARPED,
    WARP_FUNG_CHANCE, WARTS_PER_BM
)
from src.Assets.heatmap_loader import heatmap_array_xyz
from src.Assets.data_classes import (
    Dimensions, Dispenser, PlayerlessCore, PlayerlessCoreDistOutput, PlayerlessCoreOutput
)
from src.Exact_BnB_Optimiser import MAX_BNB_SUBSETS, generate_canonical_subsets
from src.Fast_Dispenser_Distribution import (
    _collect_active_cells,
    _extract_disp_specs,
    _partition_connected_components,
    calc_crimson_grid,
)

NULL_TIME = 0

def selection_chance(x1, y1):
    """Calculates the probability of a block being selected for 
    foliage generation given its offset from a dispenser"""
    x1 = np.abs(x1).astype(int)
    y1 = np.abs(y1).astype(int)
    # Need to take min of x1 and y1 to avoid index out of bounds as numpy evaluates both branches
    return np.where((x1 > 2) | (y1 > 2), 0, NETHER_FOLIAGE_SEL_CACHE[np.minimum(x1, 2),
                                                                     np.minimum(y1, 2)])

def calculate_distribution(L: PlayerlessCore) -> PlayerlessCoreDistOutput:
    """Calculates the distribution of foliage and fungi on a custom size grid of nylium"""
    disps = L.disp_coords[:L.num_disps] if L.num_disps <= len(L.disp_coords) else L.disp_coords
    if L.nylium_type != WARPED:
        solver_type = getattr(L, "solver_type", DEFAULT_SOLVER) or DEFAULT_SOLVER
        total_foliage_grid, bm_for_prod, disp_foliage_grids, disp_bm_used = calc_crimson_grid(
            L.size.length,
            L.size.width,
            disps,
            L.cycles,
            L.blocked_blocks,
            solver_type=solver_type,
            return_per_step=True,
            return_disp_bm=True,
        )
        total_des_fungi_grid = total_foliage_grid * CRMS_FUNG_CHANCE
        disp_des_fungi_grids = disp_foliage_grids * CRMS_FUNG_CHANCE
        zeros = np.zeros((L.size.length, L.size.width), dtype=np.float64)
        return PlayerlessCoreDistOutput(
            total_foliage_grid=total_foliage_grid,
            total_des_fungi_grid=total_des_fungi_grid,
            disp_foliage_grids=disp_foliage_grids,
            disp_des_fungi_grids=disp_des_fungi_grids,
            sprouts_grid=zeros,
            twisting_grid=zeros.copy(),
            bm_for_prod=bm_for_prod,
            disp_bm_used=disp_bm_used,
        )

    n_disps = len(disps)
    n_cycles = max(0, L.cycles)
    valid_blocked = [
        (int(r), int(c))
        for r, c in L.blocked_blocks
        if 0 <= int(r) < L.size.length and 0 <= int(c) < L.size.width
    ]
    fungi_weight = WARP_FUNG_CHANCE
    sprouts_grid = np.zeros((L.size.length, L.size.width))
    twisting_grid = np.zeros((L.size.length, L.size.width))
    # 4D array for storing distribution of foliage for all dispensers and cycles
    disp_foliage_grids = np.zeros((n_disps, n_cycles, L.size.length, L.size.width))
    # 2D array for storing distribution of all the foliage
    total_foliage_grid = np.zeros((L.size.length, L.size.width))

    # 4D array for storing distribution of desired fungus for all dispensers and cycles
    disp_des_fungi_grids = np.zeros((n_disps, n_cycles, L.size.length, L.size.width))
    # 2D array for storing distribution of desired fungus
    total_des_fungi_grid = np.zeros((L.size.length, L.size.width))
    row, col = np.ogrid[:L.size.length, :L.size.width]

    # 'bm_for_prod': bone meal used across all cycles of firing the given dispensers
    bm_for_prod = 0.0
    disp_bm_used = [0.0] * n_disps
    for cycle in range(n_cycles):
        for disp_n in range(n_disps):
            disp_row, disp_col = disps[disp_n].row, disps[disp_n].col
            disp_bm_used[disp_n] += float(1.0 - total_foliage_grid[disp_row, disp_col])
            foliage_chance, bm_for_prod = generate_foliage(
                disps, total_foliage_grid, bm_for_prod, disp_n, row, col
            )
            for row_b, col_b in valid_blocked:
                foliage_chance[row_b, col_b] = 0

            des_fungi_chance = foliage_chance * fungi_weight
            disp_des_fungi_grids[disp_n][cycle] = (1 - total_foliage_grid) * des_fungi_chance
            total_des_fungi_grid += disp_des_fungi_grids[disp_n][cycle]
            
            disp_foliage_grids[disp_n][cycle] = (1 - total_foliage_grid) * foliage_chance
            total_foliage_grid += disp_foliage_grids[disp_n][cycle]
            
            # If warped nylium, generate sprouts and twisting vines
            sprouts_chance = (1 - total_foliage_grid) * foliage_chance
            disp_foliage_grids[disp_n][cycle] += sprouts_chance
            total_foliage_grid += sprouts_chance
            sprouts_grid += sprouts_chance
            
            # Math for this was kinda fun actually
            new_disp_chance = 1 - total_foliage_grid[disp_row, disp_col]
            twisting_chance = (1 - total_foliage_grid) * TWISTING_SEL_CHANCE \
                              * np.where((row == disp_row) & (col == disp_col),
                                         1, new_disp_chance)
            disp_foliage_grids[disp_n][cycle] += twisting_chance
            total_foliage_grid += twisting_chance
            twisting_grid += twisting_chance
        
        # Replicate triggering pistons to clear foliage on top of selected dispensers
        for disp in disps:
            # Clear foliage only on top of selected cleared dispensers
            if disp.cleared == CLEARED:
                disp_row, disp_col = disp.row, disp.col
                total_foliage_grid[disp_row, disp_col] = 0
                total_des_fungi_grid[disp_row, disp_col] = 0
                disp_foliage_grids[:, :, disp_row, disp_col] = 0
                disp_des_fungi_grids[:, :, disp_row, disp_col] = 0
                sprouts_grid[disp_row, disp_col] = 0
                twisting_grid[disp_row, disp_col] = 0
    
    return PlayerlessCoreDistOutput(
        total_foliage_grid=total_foliage_grid,
        total_des_fungi_grid=total_des_fungi_grid,
        disp_foliage_grids=disp_foliage_grids,
        disp_des_fungi_grids=disp_des_fungi_grids,
        sprouts_grid=sprouts_grid,
        twisting_grid=twisting_grid,
        bm_for_prod=bm_for_prod,
        disp_bm_used=disp_bm_used,
    )

def generate_foliage(disp_coords, foliage_grid, bm_for_prod, disp_n, row,
                     col) -> Tuple[np.ndarray, float]:
    """Generates the distribution of foliage around a dispenser at a given position"""
    disp_row, disp_col = disp_coords[disp_n].row, disp_coords[disp_n].col
    disp_bm_chance = 1 - foliage_grid[disp_row, disp_col]
    bm_for_prod += disp_bm_chance

    # P(foliage at row, col) = P(Air above dispensers) * P(row, col being selected)
    # Note, don't double multiply the chance of air above the position if it's at the dispenser
    foliage_chance = np.where((row == disp_row) & (col == disp_col), 1, disp_bm_chance) \
                     * selection_chance(row - disp_row, col - disp_col)
    return foliage_chance, bm_for_prod

def get_totals(D: PlayerlessCoreDistOutput) -> Tuple[float, float, float]:
    """Calculates the total amount of foliage, fungi and bone meal required to grow the fungi"""
    total_fungi = np.sum(D.total_des_fungi_grid)
    # Total foliage EXCLUDES desired fungi and sprouts, and 2 / 3 of twisting vines don't drop
    total_foliage = np.sum(D.total_foliage_grid - D.sprouts_grid
                           - 2 * D.twisting_grid / 3) - total_fungi
    bm_for_grow = AVG_BM_TO_GROW_FUNG * total_fungi

    return total_fungi, total_foliage, bm_for_grow

def calculate_fungus_distribution(L: PlayerlessCore) -> PlayerlessCoreOutput:
    """Calculates the distribution of foliage and fungi on a custom size grid of nylium"""
    L.disp_coords.sort(key=lambda d: d.timestamp)

    out = calculate_distribution(L)
    # Total foliage EXCLUDES desired fungi and sprouts
    total_des_fungi, total_foliage, bm_for_grow = get_totals(out)

    # Subtract the bit of bone meal retrieved from composting the excess foliage at 82.5% efficiency
    bm_from_compost = (FOLIAGE_COLLECTION_EFFIC * total_foliage) / FOLIAGE_PER_BM
    
    return PlayerlessCoreOutput(
        total_foliage=total_foliage,
        total_des_fungi=total_des_fungi,
        bm_for_prod=out.bm_for_prod - bm_from_compost,
        bm_for_grow=bm_for_grow,
        bm_total=out.bm_for_prod + bm_for_grow,
        disp_foliage_grids=out.disp_foliage_grids,
        disp_des_fungi_grids=out.disp_des_fungi_grids,
        disp_bm_used=out.disp_bm_used,
    )


def _format_eval_duration(seconds: float) -> str:
    """Format an estimated evaluation duration cleanly for UI display."""
    if seconds <= 0.0:
        return "0.00 ms"
    if seconds < 1e-5:
        return "<0.01 ms"
    if seconds < 1e-3:
        return f"~{seconds * 1e3:.2f} ms"
    if seconds < 1.0:
        return f"~{seconds * 1e3:.1f} ms"
    if seconds < 60.0:
        return f"~{seconds:.2f} s"
    return f"~{seconds / 60.0:.1f} min"


def estimate_solver_compute_info(
    length: int,
    width: int,
    num_disps: int,
    cycles: int,
    nylium_type: int = CRIMSON,
    solver_type: str = DEFAULT_SOLVER,
    disp_coords=None,
    blocked_blocks=(),
) -> dict:
    """Estimate single-evaluation runtime, feasibility, and plain guidance for a solver."""
    if solver_type not in (SOLVER_LIGHT, SOLVER_KIRKWOOD, SOLVER_EXACT):
        raise ValueError(f"Unknown solver_type: {solver_type!r}")

    warped_note = ""
    if nylium_type == WARPED:
        warped_note = (
            " Warped evaluator uses native Warped foliage math; "
            "optimisation uses Crimson mechanics."
        )

    if num_disps <= 0:
        if solver_type == SOLVER_LIGHT:
            headline = "Light (Baseline)"
            detail = (
                "Place dispensers on the grid to see timing. "
                "Light is the fastest uncorrelated baseline (1x)."
            )
        elif solver_type == SOLVER_KIRKWOOD:
            headline = "Kirkwood (Recommended)"
            detail = (
                "Place dispensers on the grid to see timing. "
                "Kirkwood is ~5-30x slower per eval than Light."
            )
        else:
            headline = "Exact (Overlapping Groups)"
            detail = (
                f"Place dispensers on the grid to see timing. Exact is exact on overlapping "
                f"groups up to {MAX_EXACT_COMPONENT_M} dispensers (exponential in group size; "
                f"~2-10x slower than Light for small groups)."
            )
        return {
            "estimated_seconds": 0.0,
            "formatted_time": "0.00 ms",
            "headline": headline,
            "detail": detail + warped_note,
            "feasible": True,
            "warning": "",
            "max_component_m": 0,
            "num_components": 0,
            "active_cells": 0,
            "solver_type": solver_type,
            "nylium_type": nylium_type,
        }

    blocked_set = {
        (int(r), int(c)) for r, c in blocked_blocks if 0 <= int(r) < length and 0 <= int(c) < width
    }
    if disp_coords:
        specs = _extract_disp_specs(disp_coords)
        components, _ = _partition_connected_components(length, width, specs, blocked_set)
        comp_sizes = [len(c) for c in components]
        max_comp_m = max(comp_sizes)
        num_components = len(components)
        active_cells = len(_collect_active_cells(length, width, specs, blocked_set))
        m_eff = len(specs)
    else:
        m_eff = int(num_disps)
        total_unblocked = max(0, length * width - len(blocked_set))
        active_cells = min(total_unblocked, m_eff * 25)
        comp_sizes = [m_eff]
        max_comp_m = m_eff
        num_components = 1

    c_eff = max(1, int(cycles))
    feasible = True
    warning = ""

    if nylium_type == WARPED:
        est_sec = c_eff * m_eff * (4.0e-5 + 2.5e-7 * length * width)
        formatted = _format_eval_duration(est_sec)
        headline = f"Warped ({formatted}/eval)"
        detail = (
            "Warped evaluator uses native Warped foliage math; "
            "optimisation uses Crimson mechanics."
        )
    elif solver_type == SOLVER_LIGHT:
        est_sec = 2.0e-5 + c_eff * m_eff * 1.1e-5
        formatted = _format_eval_duration(est_sec)
        headline = f"Light ({formatted}/eval)"
        detail = "Fastest uncorrelated baseline (1x speed)."
    elif solver_type == SOLVER_KIRKWOOD:
        est_sec = 8.0e-5 + c_eff * m_eff * (
            9.0e-5 + 1.2e-7 * max(1, m_eff - 1) * max(1, active_cells)
        )
        formatted = _format_eval_duration(est_sec)
        headline = f"Kirkwood ({formatted}/eval)"
        detail = (
            f"Evaluates {num_components} overlapping group(s) "
            f"(largest group of {max_comp_m}); ~5-30x slower than Light."
        )
    else:  # SOLVER_EXACT
        if max_comp_m > MAX_EXACT_COMPONENT_M:
            feasible = False
            est_sec = c_eff * sum(mc * (1 << min(mc, 24)) for mc in comp_sizes) * 3.8e-6
            formatted = f"Group too large ({max_comp_m} > {MAX_EXACT_COMPONENT_M})"
            headline = f"Exact limit exceeded (group size {max_comp_m})"
            warning = (
                f"An overlapping group has {max_comp_m} dispensers, exceeding the limit of "
                f"{MAX_EXACT_COMPONENT_M}. Use Kirkwood or spread dispensers apart."
            )
            detail = (
                f"Largest overlapping group has {max_comp_m} dispensers "
                f"(limit {MAX_EXACT_COMPONENT_M})."
            )
        else:
            work_units = sum(mc * (1 << mc) for mc in comp_sizes)
            est_sec = 5.0e-5 + c_eff * (m_eff * 5.0e-5 + work_units * 3.8e-6)
            formatted = _format_eval_duration(est_sec)
            headline = f"Exact ({formatted}/eval)"
            detail = (
                f"Exact across {num_components} overlapping group(s) "
                f"(largest group of {max_comp_m} <= {MAX_EXACT_COMPONENT_M})."
            )
            if est_sec >= 0.5:
                warning = (
                    f"Exact evaluation is moderately slow ({formatted}/eval) "
                    f"for group size {max_comp_m}."
                )

    return {
        "estimated_seconds": float(est_sec),
        "formatted_time": formatted,
        "headline": headline,
        "detail": detail,
        "feasible": feasible,
        "warning": warning,
        "max_component_m": max_comp_m,
        "num_components": num_components,
        "active_cells": active_cells,
        "solver_type": solver_type,
        "nylium_type": nylium_type,
    }


def estimate_optimiser_compute_info(
    length: int,
    width: int,
    num_disps: int,
    cycles: int,
    nylium_type: int = CRIMSON,
    solver_type: str = DEFAULT_SOLVER,
    optimiser_mode: str = DEFAULT_OPTIMISER,
    run_time: int = 7,
    blocked_blocks=(),
) -> dict:
    """Estimate optimiser runtime, feasibility, and subset count for BnB or SA."""
    if optimiser_mode not in (OPTIMISER_BNB, OPTIMISER_SA):
        raise ValueError(f"Unknown optimiser_mode: {optimiser_mode!r}")
    if solver_type not in (SOLVER_LIGHT, SOLVER_KIRKWOOD, SOLVER_EXACT):
        raise ValueError(f"Unknown solver_type: {solver_type!r}")

    if optimiser_mode == OPTIMISER_SA:
        rt = max(1, int(run_time))
        est_sec = float(rt)
        formatted = f"~{rt}s"
        headline = f"Simulated Annealing ({formatted})"
        if nylium_type == WARPED:
            detail = "Evaluates using native Warped mechanics (slower iterations)."
        elif solver_type == SOLVER_LIGHT:
            detail = "Evaluates using Crimson mechanics with Light model (fastest iterations)."
        elif solver_type == SOLVER_KIRKWOOD:
            detail = "Evaluates using Crimson mechanics with Kirkwood model."
        else:
            detail = (
                f"Evaluates using Crimson mechanics with Exact model "
                f"(falls back to Kirkwood above {MAX_EXACT_COMPONENT_M} overlapping dispensers)."
            )
        return {
            "estimated_seconds": est_sec,
            "formatted_time": formatted,
            "headline": headline,
            "detail": detail,
            "feasible": True,
            "subset_count": None,
        }

    # OPTIMISER_BNB
    if num_disps <= 0:
        return {
            "estimated_seconds": 0.0,
            "formatted_time": "0.00 ms",
            "headline": "Branch-and-Bound (place 1-4 dispensers)",
            "detail": "Place 1-4 dispensers on the grid to estimate Branch-and-Bound runtime.",
            "feasible": True,
            "subset_count": 0,
        }

    if num_disps > 4:
        return {
            "estimated_seconds": None,
            "formatted_time": "N/A",
            "headline": "BnB limit: max 4 dispensers",
            "detail": "Branch-and-Bound supports 1–4 dispensers; switch Optimiser to Simulated Annealing for 5+.",
            "feasible": False,
            "subset_count": None,
        }

    if blocked_blocks:
        return {
            "estimated_seconds": None,
            "formatted_time": "N/A",
            "headline": "BnB unavailable with blocked blocks",
            "detail": "Branch-and-Bound does not support blocked blocks; switch Optimiser to Simulated Annealing.",
            "feasible": False,
            "subset_count": None,
        }

    n_cells = max(0, int(length)) * max(0, int(width))
    if num_disps > n_cells:
        return {
            "estimated_seconds": None,
            "formatted_time": "N/A",
            "headline": "Too many dispensers for platform",
            "detail": "More dispensers than available platform cells.",
            "feasible": False,
            "subset_count": 0,
        }

    nsym = 8 if length == width else 4
    total_comb = math.comb(n_cells, num_disps)
    lower_bound_canon = math.ceil(total_comb / nsym)
    if n_cells <= 225 and lower_bound_canon <= MAX_BNB_SUBSETS:
        subset_count = len(generate_canonical_subsets(length, width, num_disps))
    else:
        subset_count = lower_bound_canon

    kw_eval = estimate_solver_compute_info(
        length, width, num_disps, cycles, nylium_type=CRIMSON, solver_type=SOLVER_KIRKWOOD
    )["estimated_seconds"]
    prune_factor = {1: 1.0, 2: 0.65, 3: 1.1, 4: 2.4}.get(int(num_disps), 2.4)
    est_sec = subset_count * kw_eval * prune_factor
    if solver_type == SOLVER_EXACT:
        exact_info = estimate_solver_compute_info(
            length, width, num_disps, cycles, nylium_type=CRIMSON, solver_type=SOLVER_EXACT
        )
        exact_eval = exact_info["estimated_seconds"] if exact_info["feasible"] else kw_eval
        est_sec = est_sec * 1.15 + min(subset_count, 16) * exact_eval

    formatted = _format_eval_duration(est_sec)
    if subset_count > MAX_BNB_SUBSETS:
        return {
            "estimated_seconds": float(est_sec),
            "formatted_time": formatted,
            "headline": f"BnB search too large ({subset_count:,} layouts)",
            "detail": (
                f"{subset_count:,} unique layouts exceeds the {MAX_BNB_SUBSETS:,} "
                f"Branch-and-Bound cap; switch Optimiser to Simulated Annealing."
            ),
            "feasible": False,
            "subset_count": subset_count,
        }

    display_fmt = formatted if formatted.startswith(("~", "<")) else f"~{formatted}"
    headline = f"Branch-and-Bound ({display_fmt})"
    if nylium_type == WARPED:
        if solver_type == SOLVER_EXACT:
            detail = "Searches using Crimson mechanics; Kirkwood search with Exact rescoring."
        else:
            detail = "Searches using Crimson mechanics; Kirkwood model."
    else:
        if solver_type == SOLVER_EXACT:
            detail = f"Evaluates {subset_count:,} unique layouts via Kirkwood search with Exact rescoring."
        else:
            detail = f"Evaluates {subset_count:,} unique layouts using Kirkwood model."

    return {
        "estimated_seconds": float(est_sec),
        "formatted_time": formatted,
        "headline": headline,
        "detail": detail,
        "feasible": True,
        "subset_count": subset_count,
    }

def calc_huge_fungus_distribution(
    L: PlayerlessCore, 
    dist_data: PlayerlessCoreOutput = None
) -> Tuple[float, float]:
    """
    Approximately calculates huge fungi generation based off desired fungus distribution
    """
    # Only approximately as calculating the expected wart block distribution given an expected 
    # warped fungi distribution relies on a heap of interacting variables and also that's not even
    # inclduing the fact wart blocks from some early-grown fungi can act as pre-placed wart blocks
    # and can cause VRM in later grown fungi

    # Return early if grid is empty
    if len(L.disp_coords) == 0 or L.num_disps == 0:
        return 0.0, 0.0
    # Growing after all produced, makes the same output as growing after each cycle
    # Avoid recalculating fungus distribution if it's already been calculated
    if dist_data is None:
        dist_data = calculate_fungus_distribution(L)
    
    des_fungi_grid = np.sum(dist_data.disp_des_fungi_grids, axis=(0, 1))
    bm_for_prod = dist_data.bm_for_prod
    p_width = L.size.width
    p_length = L.size.length

    hf_width = NT_MAX_RAD + p_width + NT_MAX_RAD
    hf_length = NT_MAX_RAD + p_length + NT_MAX_RAD
    hf_grids = np.zeros((
        len(BLOCK_TYPES) + 1,
        hf_width,
        hf_length,
        NT_MAX_HT
    ))

    # Iterate through each x,z coord in the nylium grid/platform
    for nylium_x, nylium_z in itertools.product(range(p_length), range(p_width)):
        # Generation order is Stems -> Shrooms -> Warts
        for b in range(len(BLOCK_TYPES)):
            # Calculate weighted chance for all y,z,x coordinates
            fungus_chance = des_fungi_grid[nylium_x, nylium_z]
            y_range, z_range, x_range = range(NT_MAX_HT), range(NT_MAX_WD), range(NT_MAX_WD)
            for y, z, x in itertools.product(y_range, z_range, x_range):
                weighted_chance = fungus_chance * heatmap_array_xyz[b, NT_MAX_HT - y - 1, z, x]
                curr = hf_grids[3, nylium_z + z, nylium_x + x, y]

                gen_chance = (1 - curr) * weighted_chance
                hf_grids[b, nylium_z + z, nylium_x + x, y] += gen_chance
                hf_grids[3, nylium_z + z, nylium_x + x, y] += gen_chance

    total_wb = np.sum(hf_grids[2]) * L.blast_chamber_effic
    return total_wb, bm_for_prod

def remove_duplicates(nested_list):
    """Remove duplicate sublists from a list of sublists of coordinates"""
    # Convert each sublist of coordinates to a tuple of tuples
    unique_set = {tuple(map(tuple, sublist)) for sublist in nested_list}
    # Convert back to a list of lists
    unique_list = [list(map(list, sublist)) for sublist in unique_set]
    return unique_list

def generate_transformations(coords, s: Dimensions):
    """Generate all reflections, rotations, and permutations of the optimal coordinates"""
    if not coords:
        return []
    alt_coords = []
    l = s.length
    w = s.width
    coords = [[coord.row, coord.col, coord.cleared] for coord in coords]
    for coord in coords:
        transformed_coords = [coord]
        # cs: cleared status
        row, col, cs = coord
        # 180deg rotation
        transformed_coords.append([l-1-row, w-1-col, cs])
        # 90deg ccw and cw rotations are only equivalent for square grids
        if l == w:
            transformed_coords.append([col, l-1-row, cs])
            transformed_coords.append([w-1-col, row, cs])
        for i, sub_coord in enumerate(transformed_coords):
            if i > 3:
                break
            row1 = sub_coord[0]
            col1 = sub_coord[1]
            # Up/down reflection
            transformed_coords.append([row1, w-1-col1, cs])
            # Right/left reflection
            transformed_coords.append([l-1-row1, col1, cs])
        alt_coords.append(transformed_coords)
    alt_placements = []
    # Grab equally transformed sets of coords to group into consecutive sets of alternate optimal coords
    for i in range(len(alt_coords[0])):
        alt_placements.append([coords[i] for coords in alt_coords])

    # Skip if there are more than 8 dispensers as the number of permutations is too high
    if len(coords) > 8:
        return remove_duplicates(alt_placements)
    
    # Generate all permutations of dispenser order including new reflections and rotations
    perms = []
    for placement in alt_placements:
        sub_perms = list(itertools.permutations(placement))
        sub_perms_list = [list(perm) for perm in sub_perms]
        perms.extend(sub_perms_list)
    # Remove duplicate permutations to lower computation time
    return remove_duplicates(perms)

def _canonical_d4_layout_key(
    placements, length: int, width: int
) -> Tuple[Tuple[int, int, int], ...]:
    """Return the canonical D4 (square) or D2 (rectangular) orbit key for a firing-ordered layout."""
    pts = []
    for pos in placements:
        if hasattr(pos, "row"):
            pts.append((int(pos.row), int(pos.col), int(pos.cleared)))
        else:
            pts.append((int(pos[0]), int(pos[1]), int(pos[2]) if len(pos) > 2 else int(UNCLEARED)))

    sym_count = 8 if length == width else 4
    best_key: Optional[Tuple[Tuple[int, int, int], ...]] = None
    for sym_id in range(sym_count):
        transformed = []
        for r, c, cs in pts:
            if sym_id == 0:
                nr, nc = r, c
            elif sym_id == 1:
                nr, nc = length - 1 - r, c
            elif sym_id == 2:
                nr, nc = r, width - 1 - c
            elif sym_id == 3:
                nr, nc = length - 1 - r, width - 1 - c
            elif sym_id == 4:
                nr, nc = c, r
            elif sym_id == 5:
                nr, nc = c, length - 1 - r
            elif sym_id == 6:
                nr, nc = width - 1 - c, r
            else:
                nr, nc = width - 1 - c, length - 1 - r
            transformed.append((nr, nc, cs))
        key = tuple(transformed)
        if best_key is None or key < best_key:
            best_key = key
    return best_key if best_key is not None else ()


def filter_unique_d4_layouts(
    metrics: List[Tuple[float, float, list]],
    size: Dimensions,
) -> List[Tuple[float, float, list]]:
    """Remove D4 (square) or D2 (rectangular) symmetry duplicates from layout metrics.

    Preserves cleared status and relative firing-order sequence when canonicalising so
    genuinely distinct firing orders stay unique, returning entries in their original order.
    """
    seen = set()
    unique: List[Tuple[float, float, list]] = []
    for entry in metrics:
        _, _, placements = entry
        key = _canonical_d4_layout_key(placements, size.length, size.width)
        if key not in seen:
            seen.add(key)
            unique.append(entry)
    return unique


def collect_viable_coords(
    L: PlayerlessCore, optimal_coords, optimal_value
) -> Tuple[List[Tuple[float, float, list]], float, float]:
    """Evaluate all reflections, rotations, and firing-order permutations of ``optimal_coords``.

    Returns ``(metrics, optimal_value, worst_value)`` where ``metrics`` is sorted descending
    by desired fungi and contains ``(total_des_fungi, bm_for_prod, coords)`` entries within
    0.1% of ``optimal_value`` that meet the bone meal requirement.
    """
    org_disp_coords = L.disp_coords
    worst_value = float(optimal_value)
    coords_list_metrics: List[Tuple[float, float, list]] = []
    budget = L.wb_per_fungus / WARTS_PER_BM - AVG_BM_TO_GROW_FUNG
    try:
        for coords in generate_transformations(optimal_coords, L.size):
            L.disp_coords = [
                Dispenser(pos[0], pos[1], NULL_TIME, pos[2]) for pos in coords
            ]
            dist_data = calculate_fungus_distribution(L)
            total_des_fungi = float(dist_data.total_des_fungi)
            bm_for_prod = float(dist_data.bm_for_prod)

            bm_req = total_des_fungi > 1e-12 and (bm_for_prod / total_des_fungi) < budget
            if total_des_fungi < worst_value and bm_req:
                worst_value = total_des_fungi
            if (
                optimal_value > 1e-12
                and abs(total_des_fungi - optimal_value) / optimal_value <= 0.001
                and bm_req
            ):
                coords_list_metrics.append((total_des_fungi, bm_for_prod, coords))
    finally:
        L.disp_coords = org_disp_coords

    coords_list_metrics.sort(key=lambda row: row[0], reverse=True)
    return coords_list_metrics, float(optimal_value), float(worst_value)


def output_viable_coords(L: PlayerlessCore, optimal_coords, optimal_value):
    """Run through all reflections, rotations, and permutations of the optimal coordinates
    and record all solutions within 0.1% of the best solution to a file."""
    start_time = time.time()
    coords_list_metrics, opt_val, worst_value = collect_viable_coords(
        L, optimal_coords, optimal_value
    )
    return export_alt_placements(
        L.size, coords_list_metrics, opt_val, worst_value, start_time, L.blocked_blocks
    )

def export_alt_placements(size: Dimensions, metrics, optimal_value, worst_value, start_time,
                          blocked_blocks) -> int:
    """Write the sorted list to a file"""
    num_alt_placements = len(metrics)
    with open("Alternate Dispenser Placements.txt", "w") as f:
        f.write(f"Number of alternate placements: {num_alt_placements}\n")
        lost_f = optimal_value - worst_value
        worst_loss = round(lost_f / optimal_value * 100, 5) if optimal_value > 1e-12 else 0.0
        lost_f = round(lost_f, 5)
        f.write(f"Max efficiency loss without caring about order: {worst_loss}% ({lost_f} fungi/cycle)\n\n")
        for i, (total_des_fungi, bm_for_prod, placements) in enumerate(metrics, start=1):
            coords = [[pos[0], pos[1]] for pos in placements]
            coords_str = '['
            for j, (row, col) in enumerate(coords):
                if [row, col, CLEARED] in placements:
                    coords_str += '{' + str(row) + ', ' + str(col) + '}'
                else:
                    coords_str += '[' + str(row) + ', ' + str(col) + ']'
                
                if j != len(coords) - 1:
                    coords_str += ', '
                else:
                    coords_str += ']'
                
            f.write(f"#{i}:\n")
            f.write(f"Desired Fungi: {round(total_des_fungi, 5)}\n"
                    f"Bone Meal Used: {round(bm_for_prod, 5)}\n")
            f.write(f"Coords: {coords_str}\n")
            for row in range(size.length):
                for col in range(size.width):
                    if [row, col, UNCLEARED] in placements:
                        f.write(f"[{coords.index([row, col]) + 1}]")
                    elif [row, col, CLEARED] in placements:
                        f.write("{" + str(coords.index([row, col]) + 1) + "}")
                    elif (row, col) in blocked_blocks:
                        f.write("[/]")
                    else:
                        f.write("[ ]")
                f.write("\n")
            f.write("\n")
    print("Alternate placements calculated in:", round(time.time() - start_time, 3), "seconds")
    return num_alt_placements