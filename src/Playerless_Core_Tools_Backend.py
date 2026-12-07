"""A program that helps calculate the optimal position to place n dispensers on a custom size grid of nylium"""

from collections import deque
from functools import lru_cache
import itertools
import math
import time
from typing import List, Optional, Tuple

import numpy as np

from src.Assets.constants import (
    AVG_BM_TO_GROW_FUNG, BLOCK_TYPES, CLEARED, CRIMSON, CRMS_FUNG_CHANCE, DEFAULT_OPTIMISER,
    DEFAULT_SOLVER, FOLIAGE_COLLECTION_EFFIC, FOLIAGE_PER_BM, MAX_EXACT_COMPONENT_M,
    NETHER_FOLIAGE_SEL_CACHE, NT_MAX_HT, NT_MAX_RAD, NT_MAX_WD, OPTIMISER_BNB, OPTIMISER_BRUTE,
    OPTIMISER_SA,
    SOLVER_DISPLAY_NAMES, SOLVER_EXACT, SOLVER_KIRKWOOD, SOLVER_LIGHT, TWISTING_SEL_CHANCE,
    UNCLEARED, WARPED, WARP_FUNG_CHANCE, WARTS_PER_BM
)
from src.Assets.heatmap_loader import heatmap_array_xyz
from src.Assets.data_classes import (
    Dimensions, Dispenser, PlayerlessCore, PlayerlessCoreDistOutput, PlayerlessCoreOutput
)
from src.Exact_BnB_Optimiser import MAX_BNB_SUBSETS, count_canonical_subsets
from src.Fast_Dispenser_Distribution import (
    _collect_active_cells,
    _extract_disp_specs,
    _partition_connected_components,
    calc_crimson_grid,
)

NULL_TIME = 0

# Precomputed (block_type, dx, dz, y) kernel derived from heatmap_array_xyz[b, row_from_top, z, x]
_HEATMAP_KERNEL_XZY = np.ascontiguousarray(
    np.transpose(heatmap_array_xyz[: len(BLOCK_TYPES), ::-1, :, :], (0, 3, 2, 1)),
    dtype=np.float64,
)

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
        
        # Replicate triggering pistons to clear foliage on top of selected dispensers between cycles
        if cycle < n_cycles - 1:
            for disp in disps:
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
    if seconds < 3600.0:
        return f"~{seconds / 60.0:.1f} min"
    if seconds < 86400.0:
        return f"~{seconds / 3600.0:.1f} hr"
    return f"~{seconds / 86400.0:.1f} days"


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
            " Uses native Warped calculations; optimisation uses Crimson calculations."
        )

    if num_disps <= 0:
        if solver_type == SOLVER_LIGHT:
            headline = "Light (Fast)"
            detail = (
                "Place dispensers on the grid to see timing. "
                "Light is the fastest baseline model (1x)."
            )
        elif solver_type == SOLVER_KIRKWOOD:
            headline = "Kirkwood (Recommended)"
            detail = (
                "Place dispensers on the grid to see timing. "
                "Kirkwood is ~5-30x slower than Light."
            )
        else:
            headline = SOLVER_DISPLAY_NAMES[SOLVER_EXACT]
            detail = (
                "Place dispensers on the grid to see timing. Exact runs full 2^N overlap math "
                "(exponential in cluster size; ~2-10x slower than Light for small clusters)."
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
        headline = f"Native Warped ({formatted})"
        detail = (
            "Uses native Warped calculations; optimisation uses Crimson calculations."
        )
    elif solver_type == SOLVER_LIGHT:
        est_sec = 2.0e-5 + c_eff * m_eff * 1.1e-5
        formatted = _format_eval_duration(est_sec)
        headline = f"Light ({formatted})"
        detail = "Fastest baseline model (1x speed)."
    elif solver_type == SOLVER_KIRKWOOD:
        est_sec = 8.0e-5 + c_eff * m_eff * (
            9.0e-5 + 1.2e-7 * max(1, m_eff - 1) * max(1, active_cells)
        )
        formatted = _format_eval_duration(est_sec)
        headline = f"Kirkwood ({formatted})"
        detail = "Captures overlapping foliage correlations; ~5-30x slower than Light."
    else:  # SOLVER_EXACT
        work_units = sum(mc * (2.0 ** min(mc, 1000)) for mc in comp_sizes)
        est_sec = 5.0e-5 + c_eff * (m_eff * 5.0e-5 + work_units * 3.8e-6)
        formatted = _format_eval_duration(est_sec)
        headline = f"Exact ({formatted})"
        detail = "Exact (2^N, exponential in overlap size; compare with Light/Kirkwood)."
        if est_sec >= 0.5:
            warning = f"Exact calculation is slow ({formatted}) for this overlap size."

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
    include_cleared: bool = False,
) -> dict:
    """Estimate optimiser runtime, feasibility, and subset count for BnB or SA."""
    if optimiser_mode not in (OPTIMISER_BNB, OPTIMISER_BRUTE, OPTIMISER_SA):
        raise ValueError(f"Unknown optimiser_mode: {optimiser_mode!r}")
    if solver_type not in (SOLVER_LIGHT, SOLVER_KIRKWOOD, SOLVER_EXACT):
        raise ValueError(f"Unknown solver_type: {solver_type!r}")

    if optimiser_mode == OPTIMISER_SA:
        if nylium_type == WARPED:
            headline = "Foliage Model: Native Warped"
            detail = "Uses native Warped calculations (it just takes a bit longer versus Crimson)."
        elif solver_type == SOLVER_LIGHT:
            headline = "Foliage Model: Light (Fast)"
            detail = "Fastest updates; slightly less accurate when dispensers overlap."
        elif solver_type == SOLVER_KIRKWOOD:
            headline = "Foliage Model: Kirkwood"
            detail = "Captures multi-dispenser overlap correlations accurately."
        else:
            headline = f"Foliage Model: {SOLVER_DISPLAY_NAMES[SOLVER_EXACT]}"
            detail = "100% exact foliage math (exponential in overlap size; check estimated time above)."
        return {
            "estimated_seconds": None,
            "formatted_time": "",
            "headline": headline,
            "detail": detail,
            "feasible": True,
            "subset_count": None,
        }

    # OPTIMISER_BNB / OPTIMISER_BRUTE
    is_brute = optimiser_mode == OPTIMISER_BRUTE
    algo_name = "Brute Force" if is_brute else "Branch-and-Bound"
    if num_disps <= 0:
        if solver_type == SOLVER_LIGHT:
            detail = (
                "Branch-and-Bound finds the guaranteed best layout using Light math "
                "(fast; slightly less accurate when dispensers overlap)."
            )
        elif solver_type == SOLVER_EXACT:
            detail = (
                f"Branch-and-Bound finds the guaranteed best layout by searching with "
                f"Kirkwood and checking top layouts with {SOLVER_DISPLAY_NAMES[SOLVER_EXACT]}."
            )
        else:
            detail = "Branch-and-Bound finds the guaranteed best layout using the Kirkwood model."
        if nylium_type == WARPED:
            detail += " Optimises using Crimson calculations."
        if is_brute:
            detail = (
                "Brute Force evaluates every layout and firing order (guaranteed best; "
                "no pruning, so large searches take far longer)."
            )
        return {
            "estimated_seconds": 0.0,
            "formatted_time": "0.00 ms",
            "headline": "Place \u22651 dispenser to see estimated optimisation time.",
            "detail": detail,
            "feasible": True,
            "subset_count": 0,
        }

    if blocked_blocks:
        return {
            "estimated_seconds": None,
            "formatted_time": "N/A",
            "headline": f"{algo_name} unavailable with blocked blocks",
            "detail": f"{algo_name} does not support blocked blocks; switch Optimiser to Simulated Annealing.",
            "feasible": False,
            "subset_count": None,
        }

    n_cells = max(0, int(length)) * max(0, int(width))
    if length < 1 or width < 1 or num_disps > n_cells:
        return {
            "estimated_seconds": None,
            "formatted_time": "N/A",
            "headline": "Too many dispensers for platform",
            "detail": "More dispensers than available platform cells.",
            "feasible": False,
            "subset_count": 0,
        }

    subset_count = count_canonical_subsets(length, width, num_disps)
    c_eff = max(1, int(cycles))
    comb_count = math.comb(n_cells, num_disps)

    # Empirical BnB model calibrated across real runs (M=1..5, C=1..4, 3x3..7x7 platforms)
    gen_cost = comb_count * 1.1e-6
    if solver_type == SOLVER_LIGHT:
        root_ub_cost = (0.000040 + 0.000010 * int(num_disps)) * (c_eff ** 0.45)
        overlap = min(1.0, (19.0 / max(16.0, float(n_cells))) ** 3.2)
        base_m = {1: 0.00003, 2: 0.00008, 3: 0.00022, 4: 0.00060, 5: 0.00120}.get(
            int(num_disps),
            0.00120 * (1.8 ** max(0, int(num_disps) - 5)),
        )
        cycle_branch = c_eff ** 0.40
        cleared_mult = (
            1.60 + 1.80 * overlap * (1.15 ** max(0, int(num_disps) - 1))
            if (include_cleared and c_eff >= 2)
            else 1.0
        )
    else:
        root_ub_cost = (0.000025 + 0.000010 * int(num_disps)) * (c_eff ** 1.40)
        overlap = min(1.0, (18.2 / max(16.0, float(n_cells))) ** 4.4)
        base_m = {1: 0.00015, 2: 0.0011, 3: 0.0085, 4: 0.025, 5: 0.020}.get(
            int(num_disps),
            0.020 * (1.65 ** max(0, int(num_disps) - 5)),
        )
        cycle_branch = c_eff ** 1.60
        cleared_mult = (
            1.35 + 1.80 * overlap * (1.20 ** max(0, int(num_disps) - 1))
            if (include_cleared and c_eff >= 2)
            else 1.0
        )
    search_cost = subset_count * (root_ub_cost + base_m * overlap * cycle_branch) * cleared_mult
    est_sec = gen_cost + search_cost
    if is_brute:
        # Exhaustive: canonical subsets x all firing orders (x 2^M cleared masks when searching them).
        # Per-evaluation cost calibrated on real runs (Kirkwood ~55us per firing, Light ~2.8us), with
        # ~3x overhead for tree walking, symmetry bookkeeping and candidate collection.
        m_int = int(num_disps)
        masks = (2 ** m_int) if (include_cleared and c_eff >= 2) else 1
        evals = subset_count * math.factorial(m_int) * masks
        per_firing = 2.8e-6 if solver_type == SOLVER_LIGHT else 55e-6
        eval_cost = per_firing * m_int * c_eff + (8e-6 if solver_type == SOLVER_LIGHT else 20e-6)
        est_sec = gen_cost + 3.0 * evals * eval_cost

    if solver_type == SOLVER_EXACT:
        exact_info = estimate_solver_compute_info(
            length, width, num_disps, cycles, nylium_type=CRIMSON, solver_type=SOLVER_EXACT
        )
        exact_eval = exact_info["estimated_seconds"] if exact_info["feasible"] else (0.001 * c_eff)
        exact_rescore_factor = (1.0 + 0.5 * min(max(1, int(num_disps)), 4)) if (include_cleared and c_eff >= 2) else 1.0
        est_sec = est_sec * 1.15 + min(subset_count, 16) * exact_eval * exact_rescore_factor

    formatted = _format_eval_duration(est_sec)
    display_fmt = formatted if formatted.startswith(("~", "<")) else f"~{formatted}"
    is_slow = est_sec >= 60.0
    if is_slow:
        headline = f"Estimated optimisation time for current layout: {display_fmt} (will take a while)"
    else:
        headline = f"Estimated optimisation time for current layout: {display_fmt}"

    if nylium_type == WARPED:
        detail = "Optimises using Crimson calculations."
        if solver_type == SOLVER_LIGHT:
            detail += " Uses Light search (fast; slightly less accurate when dispensers overlap)."
        elif solver_type == SOLVER_EXACT:
            detail += f" Verifies top layouts with {SOLVER_DISPLAY_NAMES[SOLVER_EXACT]}."
    else:
        if solver_type == SOLVER_LIGHT:
            detail = "Light model enabled (fast Branch-and-Bound; slightly less accurate when dispensers overlap)."
        elif solver_type == SOLVER_EXACT:
            detail = (
                f"Searches with Kirkwood, then checks top layouts with "
                f"{SOLVER_DISPLAY_NAMES[SOLVER_EXACT]}."
            )
        else:
            detail = "Kirkwood model enabled (accurate for overlapping dispensers)."
    if is_brute:
        detail = (
            "Brute Force evaluates every layout and firing order (guaranteed best; no pruning). "
            + detail
        )
    if include_cleared and c_eff < 2:
        detail += " Cleared dispensers only apply on 2+ cycles."

    return {
        "estimated_seconds": float(est_sec),
        "formatted_time": formatted,
        "headline": headline,
        "detail": detail,
        "feasible": True,
        "subset_count": subset_count,
    }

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
            for b in range(n_blocks):
                weighted_chance = fungus_chance * _HEATMAP_KERNEL_XZY[b]
                gen_chance = (1.0 - occ) * weighted_chance
                hf_grids[b, x_sl, z_sl, :] += gen_chance
                occ += gen_chance
    return hf_grids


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
    hf_grids = compute_custom_heatmap_grids(L.size.length, L.size.width, des_fungi_grid)
    total_wb = float(np.sum(hf_grids[2])) * L.blast_chamber_effic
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

def _normalize_placements(placements) -> List[Tuple[int, int, int]]:
    """Normalize dispenser placements to ``[(row, col, cleared), ...]`` in firing order."""
    pts: List[Tuple[int, int, int]] = []
    for pos in placements:
        if hasattr(pos, "row"):
            pts.append((int(pos.row), int(pos.col), int(pos.cleared)))
        else:
            pts.append((int(pos[0]), int(pos[1]), int(pos[2]) if len(pos) > 2 else int(UNCLEARED)))
    return pts


def _align_and_key_d4(
    pts: List[Tuple[int, int, int]], length: int, width: int
) -> Tuple[Tuple[Tuple[int, int, int], ...], list]:
    """Return ``(canonical_ordered_key, aligned_placements)`` under D4/D2 symmetry.

    ``canonical_ordered_key`` deduplicates D4/D2-equivalent firing-ordered layouts, while
    ``aligned_placements`` applies the first symmetry transform that minimises the
    unordered ``(row, col, cleared)`` geometry so differing firing orders share one orientation.
    """
    if not pts:
        return (), []

    sym_count = 8 if length == width else 4
    l_max = length - 1
    w_max = width - 1
    best_ordered_key: Optional[Tuple[Tuple[int, int, int], ...]] = None
    best_geom_key: Optional[Tuple[Tuple[int, int, int], ...]] = None
    best_aligned: Optional[List[Tuple[int, int, int]]] = None

    for sym_id in range(sym_count):
        if sym_id == 0:
            transformed = pts
        elif sym_id == 1:
            transformed = [(l_max - r, c, cs) for r, c, cs in pts]
        elif sym_id == 2:
            transformed = [(r, w_max - c, cs) for r, c, cs in pts]
        elif sym_id == 3:
            transformed = [(l_max - r, w_max - c, cs) for r, c, cs in pts]
        elif sym_id == 4:
            transformed = [(c, r, cs) for r, c, cs in pts]
        elif sym_id == 5:
            transformed = [(c, l_max - r, cs) for r, c, cs in pts]
        elif sym_id == 6:
            transformed = [(w_max - c, r, cs) for r, c, cs in pts]
        else:
            transformed = [(w_max - c, l_max - r, cs) for r, c, cs in pts]

        ordered_key = tuple(transformed)
        if best_ordered_key is None or ordered_key < best_ordered_key:
            best_ordered_key = ordered_key

        geom_key = tuple(sorted(transformed))
        if best_geom_key is None or geom_key < best_geom_key:
            best_geom_key = geom_key
            best_aligned = transformed

    aligned_list = [[r, c, cs] for r, c, cs in (best_aligned if best_aligned is not None else pts)]
    return best_ordered_key if best_ordered_key is not None else (), aligned_list


def _align_and_key_geom_d4(
    pts: List[Tuple[int, int, int]], length: int, width: int
) -> Tuple[Tuple[Tuple[int, int, int], ...], list]:
    """Return canonical unordered geometry key and aligned ordered list under D4/D2 symmetry."""
    if not pts:
        return (), []
    sym_count = 8 if length == width else 4
    l_max = length - 1
    w_max = width - 1
    best_geom_key: Optional[Tuple[Tuple[int, int, int], ...]] = None
    best_aligned: Optional[List[Tuple[int, int, int]]] = None
    for sym_id in range(sym_count):
        if sym_id == 0:
            transformed = pts
        elif sym_id == 1:
            transformed = [(l_max - r, c, cs) for r, c, cs in pts]
        elif sym_id == 2:
            transformed = [(r, w_max - c, cs) for r, c, cs in pts]
        elif sym_id == 3:
            transformed = [(l_max - r, w_max - c, cs) for r, c, cs in pts]
        elif sym_id == 4:
            transformed = [(c, r, cs) for r, c, cs in pts]
        elif sym_id == 5:
            transformed = [(c, l_max - r, cs) for r, c, cs in pts]
        elif sym_id == 6:
            transformed = [(w_max - c, r, cs) for r, c, cs in pts]
        else:
            transformed = [(w_max - c, l_max - r, cs) for r, c, cs in pts]
        geom_key = tuple(sorted(transformed))
        if best_geom_key is None or geom_key < best_geom_key:
            best_geom_key = geom_key
            best_aligned = transformed
    aligned_list = [[r, c, cs] for r, c, cs in (best_aligned if best_aligned is not None else pts)]
    return best_geom_key if best_geom_key is not None else (), aligned_list


def _canonical_d4_layout_key(
    placements, length: int, width: int
) -> Tuple[Tuple[int, int, int], ...]:
    """Return the canonical D4 (square) or D2 (rectangular) orbit key for a firing-ordered layout."""
    pts = _normalize_placements(placements)
    ordered_key, _ = _align_and_key_d4(pts, length, width)
    return ordered_key


def _canonical_simplified_key_d4(
    pts: List[Tuple[int, int, int]],
    fixed_k: int,
    length: int,
    width: int,
) -> tuple:
    """Return D4/D2 canonical key fixing ordered ``pts[:fixed_k]`` and unordered ``pts[fixed_k:]``."""
    if not pts:
        return (0, (), ())
    m = len(pts)
    k = max(0, min(m, int(fixed_k)))
    sym_count = 8 if length == width else 4
    l_max = length - 1
    w_max = width - 1
    best_key = None
    for sym_id in range(sym_count):
        if sym_id == 0:
            transformed = pts
        elif sym_id == 1:
            transformed = [(l_max - r, c, cs) for r, c, cs in pts]
        elif sym_id == 2:
            transformed = [(r, w_max - c, cs) for r, c, cs in pts]
        elif sym_id == 3:
            transformed = [(l_max - r, w_max - c, cs) for r, c, cs in pts]
        elif sym_id == 4:
            transformed = [(c, r, cs) for r, c, cs in pts]
        elif sym_id == 5:
            transformed = [(c, l_max - r, cs) for r, c, cs in pts]
        elif sym_id == 6:
            transformed = [(w_max - c, r, cs) for r, c, cs in pts]
        else:
            transformed = [(w_max - c, l_max - r, cs) for r, c, cs in pts]
        key = (k, tuple(transformed[:k]), tuple(sorted(transformed[k:])))
        if best_key is None or key < best_key:
            best_key = key
    return best_key if best_key is not None else (0, (), ())


def compute_fixed_firing_prefix(
    L: PlayerlessCore,
    placements,
    *,
    tol_rel: float = 1e-6,
) -> int:
    """Find the smallest ``k`` (``0 <= k <= M``) such that sorting ``placements[k:]`` does not matter.

    - ``k == 0``: Firing order of all ``M`` dispensers is interchangeable (unlabelled).
    - ``0 < k < M - 1``: First ``k`` dispensers require order ``1..k``; remaining ``M - k`` share ``k + 1``.
    - ``k >= M - 1``: Every position matters (labelled ``1..M``).
    """
    pts = _normalize_placements(placements)
    m = len(pts)
    if m <= 1:
        return m

    # Exact component check: two dispensers can only interact if 5x5 regions overlap (|dr|<=4 and |dc|<=4)
    parent = list(range(m))

    def _find(x: int) -> int:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for i in range(m):
        ri, ci, _ = pts[i]
        for j in range(i + 1, m):
            rj, cj, _ = pts[j]
            if abs(ri - rj) <= 4 and abs(ci - cj) <= 4:
                ai, aj = _find(i), _find(j)
                if ai != aj:
                    parent[aj] = ai

    comp_ids = [_find(i) for i in range(m)]
    eval_solver = getattr(L, "solver_type", DEFAULT_SOLVER) or DEFAULT_SOLVER
    eval_core = PlayerlessCore(
        num_disps=m,
        disp_coords=[Dispenser(r, c, NULL_TIME, cs) for r, c, cs in pts],
        size=L.size,
        nylium_type=L.nylium_type,
        cycles=L.cycles,
        blocked_blocks=L.blocked_blocks,
        wb_per_fungus=L.wb_per_fungus,
        blast_chamber_effic=L.blast_chamber_effic,
        run_time=L.run_time,
        additional_property=False,
        solver_type=eval_solver,
        optimiser_mode=getattr(L, "optimiser_mode", DEFAULT_OPTIMISER),
    )

    ref_out = calculate_fungus_distribution(eval_core)
    ref_fungi = float(ref_out.total_des_fungi)
    tol_abs = max(1e-9, abs(ref_fungi) * tol_rel)
    unconstrained_bm = float(eval_core.wb_per_fungus) >= 10_000.0
    budget = float("inf") if unconstrained_bm else (eval_core.wb_per_fungus / WARTS_PER_BM - AVG_BM_TO_GROW_FUNG)

    def _matches(cand_pts: List[Tuple[int, int, int]]) -> bool:
        eval_core.disp_coords = [Dispenser(r, c, NULL_TIME, cs) for r, c, cs in cand_pts]
        out = calculate_fungus_distribution(eval_core)
        f = float(out.total_des_fungi)
        bm = float(out.bm_for_prod)
        if abs(f - ref_fungi) > tol_abs:
            return False
        if ref_fungi > 1e-12 and (f <= 1e-12 or (bm / f) >= budget):
            return False
        return True

    rng = np.random.default_rng(42)
    for k in range(m - 1):
        tail_comps = comp_ids[k:]
        # If every dispenser in the tail sits in its own isolated component, order among them cannot change output
        if len(set(tail_comps)) == len(tail_comps):
            return k

        prefix = pts[:k]
        tail = pts[k:]
        tail_len = len(tail)

        # Fast-reject asymmetry probes before exhaustive/sampled tail permutations
        probes = [tail[::-1]]
        if tail_len >= 2:
            sw = list(tail)
            sw[0], sw[1] = sw[1], sw[0]
            probes.append(sw)
            if tail_len >= 3:
                probes.append(tail[1:] + tail[:1])
                probes.append([tail[-1]] + tail[:-1])

        ok = True
        for pr in probes:
            if not _matches(prefix + pr):
                ok = False
                break
        if not ok:
            continue

        if tail_len <= 5:
            seen_probes = {tuple(tail)} | {tuple(p) for p in probes}
            for perm in itertools.permutations(tail):
                if perm in seen_probes:
                    continue
                if not _matches(prefix + list(perm)):
                    ok = False
                    break
        else:
            # Test all pairwise swaps + 24 random tail shuffles cleanly
            for a in range(tail_len):
                for b in range(a + 1, tail_len):
                    sw = list(tail)
                    sw[a], sw[b] = sw[b], sw[a]
                    if not _matches(prefix + sw):
                        ok = False
                        break
                if not ok:
                    break
            if ok:
                for _ in range(24):
                    idx_perm = rng.permutation(tail_len)
                    if not _matches(prefix + [tail[int(idx)] for idx in idx_perm]):
                        ok = False
                        break
        if ok:
            return k

    return m


def filter_unique_d4_layouts(
    metrics: List[Tuple[float, float, list]],
    size: Dimensions,
) -> List[Tuple[float, float, list]]:
    """Remove D4 (square) or D2 (rectangular) symmetry duplicates from layout metrics.

    Aligns layouts sharing the same physical block geometry (up to symmetry) to one canonical
    board orientation so entries differing only in firing order orient identically, while
    preserving cleared status and deduplicating symmetry-equivalent firing orders in O(N) time.
    """
    seen = set()
    unique: List[Tuple[float, float, list]] = []
    length, width = size.length, size.width
    for fungi, bm, placements in metrics:
        pts = _normalize_placements(placements)
        key, aligned = _align_and_key_d4(pts, length, width)
        if key not in seen:
            seen.add(key)
            unique.append((fungi, bm, aligned))
    return unique


def collect_viable_coords(
    L: PlayerlessCore,
    optimal_coords,
    optimal_value,
    *,
    cancel_event=None,
    progress_callback=None,
) -> Tuple[List[Tuple[float, float, list]], float, float]:
    """Evaluate all reflections, rotations, and firing-order permutations of ``optimal_coords``.

    Returns ``(metrics, optimal_value, worst_value)`` where ``metrics`` is sorted descending
    by desired fungi and contains ``(total_des_fungi, bm_for_prod, coords)`` entries within
    0.1% of ``optimal_value`` that meet the bone meal requirement.
    """
    org_disp_coords = L.disp_coords
    worst_value = float(optimal_value)
    coords_list_metrics: List[Tuple[float, float, list]] = []
    budget = float("inf") if float(L.wb_per_fungus) >= 10_000.0 else (L.wb_per_fungus / WARTS_PER_BM - AVG_BM_TO_GROW_FUNG)
    transforms = generate_transformations(optimal_coords, L.size)
    total_transforms = len(transforms)
    emit_step = max(1, total_transforms // 32) if total_transforms > 0 else 1
    if progress_callback is not None:
        progress_callback(0, total_transforms, 0)
    try:
        for idx, coords in enumerate(transforms, start=1):
            if cancel_event is not None and cancel_event.is_set():
                break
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
            if progress_callback is not None and (idx % emit_step == 0 or idx == total_transforms):
                progress_callback(idx, total_transforms, len(coords_list_metrics))
    finally:
        L.disp_coords = org_disp_coords

    coords_list_metrics.sort(key=lambda row: row[0], reverse=True)
    return coords_list_metrics, float(optimal_value), float(worst_value)


def discover_optimal_layouts(
    L: PlayerlessCore,
    optimal_coords,
    optimal_value: float,
    seed_layouts: Optional[List] = None,
    *,
    tol: float = 0.001,
    max_unique_geoms: int = 300,
    max_evals: int = 3500,
    time_budget_sec: float = 0.75,
    cancel_event=None,
    progress_callback=None,
) -> Tuple[List[Tuple[float, float, list]], List[Tuple[float, float, list]]]:
    """Explore distinct spatial dispenser placements within ``tol`` of ``optimal_value``.

    Expands outward from ``optimal_coords`` and any solver ``seed_layouts`` via BFS over
    single-dispenser relocations, deduplicating D4/D2 symmetry orbits so large platforms
    surface many distinct spatial geometries instead of only firing-order permutations of one.
    Returns ``(all_metrics, unique_prioritized)`` with distinct spatial geometries ordered first.
    """
    base_checked = [0]

    def _on_base_prog(done_i: int, total_i: int, found_i: int):
        base_checked[0] = done_i
        if progress_callback is not None:
            pct = (45.0 * done_i / total_i) if total_i > 0 else 45.0
            progress_callback(pct, done_i, total_i + max_evals, found_i)

    base_metrics, _, _ = collect_viable_coords(
        L, optimal_coords, optimal_value, cancel_event=cancel_event, progress_callback=_on_base_prog
    )
    base_unique = filter_unique_d4_layouts(base_metrics, L.size)
    if not optimal_coords or optimal_value <= 1e-12:
        if progress_callback is not None:
            progress_callback(100.0, base_checked[0], base_checked[0], len(base_unique))
        return base_metrics, base_unique

    length, width = int(L.size.length), int(L.size.width)
    m = len(optimal_coords)
    blocked_set = {(int(r), int(c)) for r, c in L.blocked_blocks}
    free_cells = [
        (r, c)
        for r in range(length)
        for c in range(width)
        if (r, c) not in blocked_set
    ]
    if m <= 0 or m > len(free_cells):
        return base_metrics, base_unique

    # Prioritise interior cells (border distance >= 2) first, interleaved cleanly across the grid
    free_cells.sort(
        key=lambda rc: (
            -min(min(rc[0], length - 1 - rc[0], rc[1], width - 1 - rc[1]), 2),
            (rc[0] * 37 + rc[1] * 53) % 97,
            rc[0],
            rc[1],
        )
    )

    budget = float("inf") if float(L.wb_per_fungus) >= 10_000.0 else (L.wb_per_fungus / WARTS_PER_BM - AVG_BM_TO_GROW_FUNG)
    min_fungi = float(optimal_value) * (1.0 - tol) - 1e-12
    eval_core = PlayerlessCore(
        num_disps=m,
        disp_coords=[],
        size=L.size,
        nylium_type=L.nylium_type,
        cycles=L.cycles,
        blocked_blocks=L.blocked_blocks,
        wb_per_fungus=L.wb_per_fungus,
        blast_chamber_effic=L.blast_chamber_effic,
        run_time=L.run_time,
        additional_property=False,
        solver_type=getattr(L, "solver_type", DEFAULT_SOLVER),
        optimiser_mode=getattr(L, "optimiser_mode", DEFAULT_OPTIMISER),
    )

    def _eval_pts(pts: List[Tuple[int, int, int]]) -> Optional[Tuple[float, float]]:
        eval_core.disp_coords = [Dispenser(r, c, NULL_TIME, cs) for r, c, cs in pts]
        dist_data = calculate_fungus_distribution(eval_core)
        fungi = float(dist_data.total_des_fungi)
        bm = float(dist_data.bm_for_prod)
        if fungi <= 1e-12 or (bm / fungi) >= budget:
            return None
        if fungi < min_fungi:
            return None
        return fungi, bm

    seen_geom: set = set()
    geom_entries: dict = {}
    q: deque = deque()
    t_start = time.perf_counter()
    eval_count = 0

    raw_seeds = [optimal_coords] + list(seed_layouts or [])
    for raw in raw_seeds:
        pts = _normalize_placements(raw)
        if len(pts) != m or any((r, c) in blocked_set or not (0 <= r < length and 0 <= c < width) for r, c, _ in pts):
            continue
        if len({(r, c) for r, c, _ in pts}) != m:
            continue
        gkey, aligned = _align_and_key_geom_d4(pts, length, width)
        if gkey in seen_geom:
            continue
        seen_geom.add(gkey)
        eval_count += 1
        res = _eval_pts(pts)
        if res is not None:
            geom_entries[gkey] = (res[0], res[1], aligned)
            q.append(pts)

    branch_limit = min(len(free_cells), 48)
    last_emit_t = t_start
    while (
        q
        and len(geom_entries) < max_unique_geoms
        and eval_count < max_evals
        and (time.perf_counter() - t_start) < time_budget_sec
    ):
        if cancel_event is not None and cancel_event.is_set():
            break
        cur = q.popleft()
        occ = {(r, c) for r, c, _ in cur}
        start_i = eval_count % m
        for offset in range(m):
            idx = (start_i + offset) % m
            _, _, cs_i = cur[idx]
            tried = 0
            # Offset scan start so later BFS nodes inspect fresh board coordinates
            cell_off = (eval_count + idx * 17) % len(free_cells)
            for step in range(len(free_cells)):
                if (
                    len(geom_entries) >= max_unique_geoms
                    or eval_count >= max_evals
                    or (time.perf_counter() - t_start) >= time_budget_sec
                    or tried >= branch_limit
                ):
                    break
                nr, nc = free_cells[(cell_off + step) % len(free_cells)]
                if (nr, nc) in occ:
                    continue
                tried += 1
                cand = list(cur)
                cand[idx] = (nr, nc, cs_i)
                gkey, aligned = _align_and_key_geom_d4(cand, length, width)
                if gkey in seen_geom:
                    continue
                seen_geom.add(gkey)
                eval_count += 1
                res = _eval_pts(cand)
                if res is not None:
                    geom_entries[gkey] = (res[0], res[1], aligned)
                    q.append(cand)
                if progress_callback is not None and (
                    eval_count % 25 == 0 or (time.perf_counter() - last_emit_t) >= 0.05
                ):
                    now_t = time.perf_counter()
                    last_emit_t = now_t
                    bfs_frac = max(
                        eval_count / max(1, max_evals),
                        (now_t - t_start) / max(0.05, time_budget_sec),
                        len(geom_entries) / max(1, max_unique_geoms),
                    )
                    pct = 45.0 + 45.0 * min(1.0, bfs_frac)
                    progress_callback(
                        pct,
                        base_checked[0] + eval_count,
                        base_checked[0] + max_evals,
                        max(len(base_unique), len(geom_entries)),
                    )
            if (
                len(geom_entries) >= max_unique_geoms
                or eval_count >= max_evals
                or (time.perf_counter() - t_start) >= time_budget_sec
            ):
                break

    distinct_geoms = sorted(geom_entries.values(), key=lambda row: row[0], reverse=True)
    if not distinct_geoms:
        if progress_callback is not None:
            progress_callback(100.0, base_checked[0] + eval_count, base_checked[0] + eval_count, len(base_unique))
        return base_metrics, base_unique

    if progress_callback is not None:
        progress_callback(
            92.0,
            base_checked[0] + eval_count,
            base_checked[0] + eval_count,
            max(len(base_unique), len(geom_entries)),
        )

    # Build prioritised gallery list: collapse tail-order duplicates (via compute_fixed_firing_prefix)
    # so order-invariant layouts appear once instead of repeated firing-order clones.
    k_cache: dict = {}

    def _get_fixed_k(pts_list: List[Tuple[int, int, int]]) -> int:
        key = tuple(pts_list)
        if key not in k_cache:
            k_cache[key] = compute_fixed_firing_prefix(eval_core, pts_list)
        return k_cache[key]

    unique_prioritized: List[Tuple[float, float, list]] = []
    seen_simplified_keys: set = set()
    pos_groups: dict = {}
    for entry in [*distinct_geoms, *base_unique]:
        if len(unique_prioritized) >= max(500, len(distinct_geoms)):
            break
        pts = _normalize_placements(entry[2])
        k_fixed = _get_fixed_k(pts)
        skey = _canonical_simplified_key_d4(pts, k_fixed, length, width)
        if skey not in seen_simplified_keys:
            seen_simplified_keys.add(skey)
            unique_prioritized.append(entry)
            gkey, _ = _align_and_key_geom_d4(pts, length, width)
            pos_groups.setdefault(gkey, []).append(entry)

    # Keep all firing-order variants for a given spatial Position grouped together
    # in order of first appearance (highest-fungi Positions first).
    unique_prioritized = [entry for group in pos_groups.values() for entry in group]

    # Combine spatial discoveries + baseline transforms for Alternate Dispenser Placements.txt
    all_metrics: List[Tuple[float, float, list]] = []
    seen_raw_simple: set = set()
    for entry in [*distinct_geoms, *base_metrics]:
        pts = _normalize_placements(entry[2])
        k_fixed = _get_fixed_k(pts)
        raw_skey = (k_fixed, tuple(pts[:k_fixed]), tuple(sorted(pts[k_fixed:])))
        if raw_skey not in seen_raw_simple:
            seen_raw_simple.add(raw_skey)
            all_metrics.append(entry)
            if len(all_metrics) >= 1500:
                break
    all_metrics.sort(key=lambda row: row[0], reverse=True)
    if progress_callback is not None:
        progress_callback(100.0, base_checked[0] + eval_count, base_checked[0] + eval_count, len(unique_prioritized))
    return all_metrics, unique_prioritized


def output_viable_coords(L: PlayerlessCore, optimal_coords, optimal_value, metrics_override=None):
    """Run through all reflections, rotations, and permutations of the optimal coordinates
    and record all solutions within 0.1% of the best solution to a file."""
    start_time = time.time()
    if metrics_override is not None:
        coords_list_metrics = list(metrics_override)
        opt_val = float(optimal_value)
        worst_value = min((float(m[0]) for m in coords_list_metrics), default=opt_val)
    else:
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
    blocked_set = {(int(r), int(c)) for r, c in blocked_blocks}
    with open("Alternate Dispenser Placements.txt", "w") as f:
        f.write(f"Number of alternate placements: {num_alt_placements}\n")
        lost_f = optimal_value - worst_value
        worst_loss = round(lost_f / optimal_value * 100, 5) if optimal_value > 1e-12 else 0.0
        lost_f = round(lost_f, 5)
        f.write(f"Max efficiency loss without caring about order: {worst_loss}% ({lost_f} fungi/cycle)\n\n")
        for i, (total_des_fungi, bm_for_prod, placements) in enumerate(metrics, start=1):
            pos_map = {}
            coords_parts = []
            for j, pos in enumerate(placements, start=1):
                r, c = int(pos[0]), int(pos[1])
                cs = int(pos[2]) if len(pos) > 2 else int(UNCLEARED)
                pos_map.setdefault((r, c), (j, cs))
                coords_parts.append(f"{{{r}, {c}}}" if cs == CLEARED else f"[{r}, {c}]")
            coords_str = "[" + ", ".join(coords_parts) + "]"

            f.write(f"#{i}:\n")
            f.write(f"Desired Fungi: {round(total_des_fungi, 5)}\n"
                    f"Bone Meal Used: {round(bm_for_prod, 5)}\n")
            f.write(f"Coords: {coords_str}\n")
            for row in range(size.length):
                for col in range(size.width):
                    info = pos_map.get((row, col))
                    if info is not None:
                        order_idx, cs = info
                        f.write(f"{{{order_idx}}}" if cs == CLEARED else f"[{order_idx}]")
                    elif (row, col) in blocked_set:
                        f.write("[/]")
                    else:
                        f.write("[ ]")
                f.write("\n")
            f.write("\n")
    print("Alternate placements calculated in:", round(time.time() - start_time, 3), "seconds")
    return num_alt_placements


@lru_cache(maxsize=64)
def _estimate_bm_window_cached(
    length: int,
    width: int,
    num_disps: int,
    cycles: int,
    nylium_type: int,
    blocked_key: Tuple[Tuple[int, int], ...],
    include_cleared: bool,
) -> Tuple[Optional[float], Optional[float]]:
    """Fast heuristic probe estimating the active [bm_min, bm_max] efficiency band."""
    blocked_set = set(blocked_key)
    free = [(r, c) for r in range(length) for c in range(width) if (r, c) not in blocked_set]
    if num_disps <= 0 or num_disps > len(free):
        return None, None

    # Score each cell by its unblocked 5x5 selection weight (interior cells minimize waste)
    cov = {}
    half_r, half_c = 0.5 * (length - 1), 0.5 * (width - 1)
    for r, c in free:
        s = 0.0
        for dr in range(-2, 3):
            for dc in range(-2, 3):
                rr, cc = r + dr, c + dc
                if 0 <= rr < length and 0 <= cc < width and (rr, cc) not in blocked_set:
                    s += float(NETHER_FOLIAGE_SEL_CACHE[abs(dr), abs(dc)])
        cov[(r, c)] = s

    by_cov_desc = sorted(free, key=lambda rc: (-cov[rc], abs(rc[0] - half_r) + abs(rc[1] - half_c)))

    chosen_eff = [by_cov_desc[0]]
    while len(chosen_eff) < num_disps:
        rem = [rc for rc in free if rc not in chosen_eff]
        best_rc = max(
            rem,
            key=lambda rc: cov[rc]
            - 1.5 * sum(1.0 / (1.0 + (rc[0] - p[0]) ** 2 + (rc[1] - p[1]) ** 2) for p in chosen_eff),
        )
        chosen_eff.append(best_rc)

    chosen_dense = by_cov_desc[:num_disps]
    uncl_cands: List[List[Tuple[int, int]]] = [
        chosen_eff,
        chosen_dense,
    ]
    rng = np.random.default_rng(7)
    for _ in range(16):
        idxs = rng.choice(len(free), size=num_disps, replace=False)
        uncl_cands.append([free[int(i)] for i in idxs])

    fast_solver = SOLVER_LIGHT
    eval_core = PlayerlessCore(
        num_disps=num_disps,
        disp_coords=[],
        size=Dimensions(length, width),
        nylium_type=nylium_type,
        cycles=cycles,
        blocked_blocks=list(blocked_key),
        wb_per_fungus=120.0,
        blast_chamber_effic=1.0,
        run_time=7,
        additional_property=False,
        solver_type=fast_solver,
        optimiser_mode=OPTIMISER_BNB,
    )

    def _eval_pts(pts_list: List[Tuple[int, int]], clr: int) -> Optional[Tuple[float, float]]:
        eval_core.disp_coords = [Dispenser(r, c, NULL_TIME, clr) for r, c in pts_list]
        out = calculate_fungus_distribution(eval_core)
        f_val = float(out.total_des_fungi)
        if f_val <= 1e-9:
            return None
        return f_val, float(out.bm_for_prod) / f_val + AVG_BM_TO_GROW_FUNG

    sampled: List[Tuple[float, float, List[Tuple[int, int]], int]] = []
    for pts in uncl_cands:
        res = _eval_pts(pts, UNCLEARED)
        if res is not None:
            sampled.append((res[0], res[1], pts, UNCLEARED))

    if not sampled:
        return None, None

    # Fast 1-pass coordinate ascent from best UNCLEARED candidate so max_f reflects true uncleared peak
    best_uncl_item = max(sampled, key=lambda item: item[0])
    climb_pts = list(best_uncl_item[2])
    climb_f, climb_bm = best_uncl_item[0], best_uncl_item[1]
    free_probe = [rc for rc in by_cov_desc[: min(len(by_cov_desc), 20)]]
    occ_set = set(climb_pts)
    for idx_d in range(num_disps):
        orig_rc = climb_pts[idx_d]
        best_swap = None
        for cand_rc in free_probe:
            if cand_rc in occ_set:
                continue
            climb_pts[idx_d] = cand_rc
            res = _eval_pts(climb_pts, UNCLEARED)
            if res is not None and res[0] > climb_f + 1e-7:
                if best_swap is None or res[0] > best_swap[0]:
                    best_swap = (res[0], res[1], cand_rc)
        if best_swap is not None:
            occ_set.remove(orig_rc)
            occ_set.add(best_swap[2])
            climb_pts[idx_d] = best_swap[2]
            climb_f, climb_bm = best_swap[0], best_swap[1]
        else:
            climb_pts[idx_d] = orig_rc
    sampled.append((climb_f, climb_bm, list(climb_pts), UNCLEARED))

    best_uncl_f = max(item[0] for item in sampled)
    min_uncl_bm = min(item[1] for item in sampled)

    # Only include CLEARED layouts in the active band when they strictly improve peak fungi
    # or strictly reduce BM/fungus (i.e. are not Pareto-dominated by UNCLEARED).
    if include_cleared and cycles >= 2:
        for pts in (chosen_eff, climb_pts):
            res = _eval_pts(pts, CLEARED)
            if res is not None:
                f_clr, bm_clr = res
                if f_clr > best_uncl_f + 1e-6 or bm_clr < min_uncl_bm - 1e-6:
                    sampled.append((f_clr, bm_clr, list(pts), CLEARED))

    # Refine Pareto endpoints with Kirkwood on Crimson so bounds align with BnB thresholds
    if nylium_type == CRIMSON:
        min_pt = min(sampled, key=lambda item: item[1])
        max_pt = max(sampled, key=lambda item: item[0])
        kirk_core = PlayerlessCore(
            num_disps=num_disps,
            disp_coords=[],
            size=Dimensions(length, width),
            nylium_type=CRIMSON,
            cycles=cycles,
            blocked_blocks=list(blocked_key),
            wb_per_fungus=120.0,
            blast_chamber_effic=1.0,
            run_time=7,
            additional_property=False,
            solver_type=SOLVER_KIRKWOOD,
            optimiser_mode=OPTIMISER_BNB,
        )
        refined: List[Tuple[float, float]] = []
        seen_end = set()
        for _, _, pts, clr in (min_pt, max_pt):
            key = (tuple(pts), clr)
            if key in seen_end:
                continue
            seen_end.add(key)
            kirk_core.disp_coords = [Dispenser(r, c, NULL_TIME, clr) for r, c in pts]
            out_k = calculate_fungus_distribution(kirk_core)
            fk = float(out_k.total_des_fungi)
            if fk > 1e-9:
                refined.append((fk, float(out_k.bm_for_prod) / fk + AVG_BM_TO_GROW_FUNG))
        if refined:
            bm_min = min(r[1] for r in refined)
            bm_max = max(refined, key=lambda r: r[0])[1]
            return float(bm_min), float(max(bm_min, bm_max))

    bm_min = min(item[1] for item in sampled)
    bm_max = max(sampled, key=lambda item: item[0])[1]
    return float(bm_min), float(max(bm_min, bm_max))


def estimate_bm_efficiency_window(
    length: int,
    width: int,
    num_disps: int,
    cycles: int,
    nylium_type: int = CRIMSON,
    blocked_blocks=(),
    include_cleared: bool = False,
    current_bm_per_fungus: Optional[float] = None,
) -> dict:
    """Return estimated [bm_min, bm_max] range where BM/Fungus constraints affect optimal layouts."""
    l_int = max(1, int(length))
    w_int = max(1, int(width))
    m_int = max(0, int(num_disps))
    c_int = max(1, int(cycles))
    ny_int = WARPED if int(nylium_type) == WARPED else CRIMSON
    blocked_key = tuple(
        sorted(
            {
                (int(r), int(c))
                for r, c in (blocked_blocks or ())
                if 0 <= int(r) < l_int and 0 <= int(c) < w_int
            }
        )
    )
    bm_min, bm_max = _estimate_bm_window_cached(
        l_int, w_int, m_int, c_int, ny_int, blocked_key, bool(include_cleared)
    )
    return {
        "feasible": bm_min is not None and bm_max is not None,
        "bm_min": bm_min,
        "bm_max": bm_max,
        "current_bm": float(current_bm_per_fungus) if current_bm_per_fungus is not None else None,
    }