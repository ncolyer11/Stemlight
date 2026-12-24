import copy
from dataclasses import replace

import numpy as np
from src.core.settings import get_foliage_collection_effic, get_net_bm_use_linear
from src.core.constants import (
    AVG_BM_TO_GROW_FUNG,
    AVG_WARTS,
    CLEARED,
    DEFAULT_SOLVER,
    FOLIAGE_PER_BM,
    NETHER_FOLIAGE_SEL_CACHE,
    TWISTING_COMPOST_WEIGHT,
    TWISTING_RADIUS,
    TWISTING_SEL_CHANCE,
    WARPED,
    WARTS_PER_BM,
)
from src.core.data_classes import (
    PlayerlessCore,
    PlayerlessCoreDistOutput,
    PlayerlessCoreOutput,
)
from typing import Optional, Tuple
from src.model.foliage_grid import (
    _check_not_blocked, calc_crimson_grid, crimson_fungus_chances_per_cycle, warped_fungus_weights_per_cycle,
)
from .heatmaps import calc_3d_wart_blocks, compute_custom_heatmap_grids


def selection_chance(x1, y1):
    """Calculates the probability of a block being selected for 
    foliage generation given its offset from a dispenser

    [P1 Eq. 1 (eq:p)] s = 1 - (1 - (3-|i|)(3-|j|)/81)^9 inside the 5x5 window, 0 outside."""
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
            wart_occlusion=bool(getattr(L, "wart_occlusion", True)),
            root_popping=bool(getattr(L, "root_popping", True)),
        )
        # [P1 Eq. 24 (eq:freal), Eq. (eq:freal_timed)] per-cycle fungi: sum_c G^(c)(x) * gamma_c(x) / 9
        chances_c = crimson_fungus_chances_per_cycle(
            L.size.length, L.size.width, disps, L.cycles, getattr(L, "post_growth_cycles", None)
        )
        disp_des_fungi_grids = disp_foliage_grids * chances_c[None, :, :, :]
        total_des_fungi_grid = np.sum(disp_des_fungi_grids, axis=(0, 1))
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

    # [Warped v1.2.0 — unpapered] sprouts, twisting vines and plain clearing below
    _check_not_blocked(disps, L.blocked_blocks)
    n_disps = len(disps)
    n_cycles = max(0, L.cycles)
    valid_blocked = {
        (int(r), int(c))
        for r, c in L.blocked_blocks
        if 0 <= int(r) < L.size.length and 0 <= int(c) < L.size.width
    }
    # finite post-round growth: only gamma_c of a cycle's fungi grow before the reset (uncleared blocks)
    fungi_weights = warped_fungus_weights_per_cycle(
        L.size.length, L.size.width, disps, n_cycles, getattr(L, "post_growth_cycles", None)
    )
    sprouts_grid = np.zeros((L.size.length, L.size.width))
    twisting_grid = np.zeros((L.size.length, L.size.width))
    # 4D array for storing distribution of foliage for all dispensers and cycles
    disp_foliage_grids = np.zeros((n_disps, n_cycles, L.size.length, L.size.width))
    # 2D array for storing distribution of all the foliage, everything placed over the harvest
    total_foliage_grid = np.zeros((L.size.length, L.size.width))
    # 2D array of what's on each block now: clearing empties this, not the totals
    occupancy = np.zeros((L.size.length, L.size.width))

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
            disp_bm_used[disp_n] += float(1.0 - occupancy[disp_row, disp_col])
            foliage_chance, bm_for_prod = generate_foliage(
                disps, occupancy, bm_for_prod, disp_n, row, col
            )
            for row_b, col_b in valid_blocked:
                foliage_chance[row_b, col_b] = 0

            des_fungi_chance = foliage_chance * fungi_weights[cycle]
            disp_des_fungi_grids[disp_n][cycle] = (1 - occupancy) * des_fungi_chance
            total_des_fungi_grid += disp_des_fungi_grids[disp_n][cycle]
            
            disp_foliage_grids[disp_n][cycle] = (1 - occupancy) * foliage_chance
            total_foliage_grid += disp_foliage_grids[disp_n][cycle]
            occupancy += disp_foliage_grids[disp_n][cycle]
            
            # If warped nylium, generate sprouts and twisting vines
            sprouts_chance = (1 - occupancy) * foliage_chance
            disp_foliage_grids[disp_n][cycle] += sprouts_chance
            total_foliage_grid += sprouts_chance
            occupancy += sprouts_chance
            sprouts_grid += sprouts_chance
            
            # Math for this was kinda fun actually
            new_disp_chance = 1 - occupancy[disp_row, disp_col]
            # Vines only spread over the 7x7 area around the dispenser and never onto blocked blocks
            in_reach = (np.abs(row - disp_row) <= TWISTING_RADIUS) \
                       & (np.abs(col - disp_col) <= TWISTING_RADIUS)
            twisting_chance = (1 - occupancy) * TWISTING_SEL_CHANCE * in_reach \
                              * np.where((row == disp_row) & (col == disp_col),
                                         1, new_disp_chance)
            for row_b, col_b in valid_blocked:
                twisting_chance[row_b, col_b] = 0
            disp_foliage_grids[disp_n][cycle] += twisting_chance
            total_foliage_grid += twisting_chance
            occupancy += twisting_chance
            twisting_grid += twisting_chance
        
        # Replicate triggering pistons to clear foliage on top of selected dispensers between cycles
        if cycle < n_cycles - 1:
            for disp in disps:
                if disp.cleared == CLEARED:
                    disp_row, disp_col = disp.row, disp.col
                    occupancy[disp_row, disp_col] = 0
    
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
    # [P1 Eq. 22 (eq:compost)] Crimson, theta = 1: C_comp = G_tot - F_real
    # [Warped v1.2.0 — unpapered] the sprout and twisting vine terms (zero on Crimson)
    # Total foliage EXCLUDES desired fungi and sprouts, 2 / 3 of twisting vines don't drop and the rest compost at 50%
    total_foliage = np.sum(D.total_foliage_grid - D.sprouts_grid
                           - (1 - TWISTING_COMPOST_WEIGHT) * D.twisting_grid) - total_fungi
    bm_for_grow = AVG_BM_TO_GROW_FUNG * total_fungi  # [P1 Prop. 10, Eq. 25 (eq:wald)] B_grow = 2.5 F_real

    return total_fungi, total_foliage, bm_for_grow


def calculate_fungus_distribution(L: PlayerlessCore) -> PlayerlessCoreOutput:
    """Calculates the distribution of foliage and fungi on a custom size grid of nylium"""
    # Work on a copy sorted into firing order so the layout's own list is never reordered
    fired = sorted(L.disp_coords, key=lambda d: d.timestamp)
    L_fired = copy.copy(L)
    L_fired.disp_coords = fired
    used = fired[:L.num_disps] if L.num_disps <= len(fired) else fired

    out = calculate_distribution(L_fired)
    # Total foliage EXCLUDES desired fungi and sprouts
    total_des_fungi, total_foliage, bm_for_grow = get_totals(out)

    # Subtract the bit of bone meal retrieved from composting the collected excess foliage
    # [P1 Eq. 23 (eq:bprod)] B_comp = eta_col C_comp / (133/13), B_prod = B_raw - B_comp
    bm_from_compost = (get_foliage_collection_effic() * total_foliage) / FOLIAGE_PER_BM
    bm_for_prod = out.bm_for_prod - bm_from_compost
    # The total is what production and growth cost once composting is paid back
    # [P1 Eq. 25 (eq:wald)] B_net = B_prod + B_grow
    bm_total = bm_for_prod + bm_for_grow

    return PlayerlessCoreOutput(
        total_foliage=total_foliage,
        total_des_fungi=total_des_fungi,
        bm_for_prod=bm_for_prod,
        bm_for_grow=bm_for_grow,
        bm_total=bm_total,
        disp_foliage_grids=out.disp_foliage_grids,
        disp_des_fungi_grids=out.disp_des_fungi_grids,
        disp_bm_used=out.disp_bm_used,
        disp_coords=list(used),
    )


def _cleared_piston_cells(L: PlayerlessCore):
    disps = L.disp_coords[:L.num_disps] if L.num_disps <= len(L.disp_coords) else L.disp_coords
    return [(d.row, d.col) for d in disps if d.cleared == CLEARED]


def calc_3d_stems_and_warts(
    L: PlayerlessCore,
    dist_data: PlayerlessCoreOutput = None,
) -> Tuple[float, float, float]:
    """Return ``(total_stems, total_wart_blocks, bm_for_prod)`` from the 3D overlapping heatmap
    accounting for cleared-piston (y=1) and overhead layer (y=1, y=2) obstructions."""
    stems, _, wb, bm = calc_3d_stems_harvested_and_warts(L, dist_data)
    return stems, wb, bm


def calc_3d_stems_harvested_and_warts(
    L: PlayerlessCore,
    dist_data: PlayerlessCoreOutput = None,
) -> Tuple[float, float, float, float]:
    """Return ``(stems_generated, stems_harvested, wart_blocks_harvested, bm_for_prod)``.

    The bottom stem layer is harvested at 100% in its own blast chamber; every layer above it is
    harvested in the main chamber at the blast chamber efficiency, like the wart blocks."""
    if len(L.disp_coords) == 0 or L.num_disps == 0:
        return 0.0, 0.0, 0.0, 0.0
    if dist_data is None:
        dist_data = calculate_fungus_distribution(L)
    des_fungi_grid = np.sum(dist_data.disp_des_fungi_grids, axis=(0, 1))
    bm_for_prod = dist_data.bm_for_prod
    hf_grids = compute_custom_heatmap_grids(
        L.size.length,
        L.size.width,
        des_fungi_grid,
        cleared_cells=_cleared_piston_cells(L),
        overhead_occluded_layers=int(getattr(L, "overhead_occluded_layers", 0)),
    )
    effic = float(L.blast_chamber_effic)
    stems_by_layer = np.sum(hf_grids[0], axis=(0, 1))
    total_stems = float(np.sum(stems_by_layer))
    harvested = float(stems_by_layer[0]) + effic * float(np.sum(stems_by_layer[1:]))
    total_wb = float(np.sum(hf_grids[2])) * effic
    return total_stems, harvested, total_wb, bm_for_prod


def calc_stems_before_reset(L: PlayerlessCore, dist_data: PlayerlessCoreOutput) -> float:
    """Stems harvested from the fungi that grow before a reset straight after the last cycle
    (``post_growth_cycles`` = 0), reweighting an unlimited-growth ``dist_data`` rather than solving again."""
    disps = dist_data.disp_coords
    per_cycle = warped_fungus_weights_per_cycle if L.nylium_type == WARPED else crimson_fungus_chances_per_cycle
    unlimited, before_reset = (
        per_cycle(L.size.length, L.size.width, disps, L.cycles, post_growth) for post_growth in (None, 0))
    share = np.divide(before_reset, unlimited, out=np.zeros_like(unlimited), where=unlimited > 0)
    grown = replace(dist_data, disp_des_fungi_grids=dist_data.disp_des_fungi_grids * share[None])
    return calc_3d_stems_harvested_and_warts(L, grown)[1]


def calc_huge_fungus_distribution(
    L: PlayerlessCore, 
    dist_data: PlayerlessCoreOutput = None
) -> Tuple[float, float]:
    """
    Approximately calculates huge fungi generation based off desired fungus distribution

    [Heuristic — non-paper] wart blocks from the measured huge fungus heatmap, times blast chamber efficiency.
    """
    _, total_wb, bm_for_prod = calc_3d_stems_and_warts(L, dist_data)
    return total_wb, bm_for_prod


def linear_beta_eff(blast_chamber_effic: float) -> float:
    """[P1 Prop. 10 (prop:wald), P2 Eq. 13 (eq:bm_feas)] Linear net bone meal surplus per grown fungus before production bone meal: AVG_WARTS * eta_blast / (137/17) - 2.5 (AVG_WARTS is [Paper 03 — deferred])."""
    return (AVG_WARTS * float(blast_chamber_effic)) / WARTS_PER_BM - AVG_BM_TO_GROW_FUNG


def linear_net_bm(fungi: float, bm_for_prod: float, blast_chamber_effic: float) -> float:
    """[P1 Eq. 25 (eq:wald), P2 Eq. 13-14 (eq:bm_feas, eq:bm_pred)] Per-harvest Net Bone Meal under the linear AVG_WARTS approximation (also an exact upper bound on 3D Net BM)."""
    return linear_beta_eff(blast_chamber_effic) * float(fungi) - float(bm_for_prod)


def calc_net_bm(
    L: PlayerlessCore,
    dist_data: Optional[PlayerlessCoreOutput] = None,
    *,
    use_linear: Optional[bool] = None,
) -> float:
    """[P1 Eq. 25 (eq:wald), P2 Eq. 13-14 (eq:bm_feas, eq:bm_pred)] Per-harvest Net Bone Meal for layout ``L`` (exact 3D heatmap [Paper 03 — deferred] by default, or linear AVG_WARTS if configured)."""
    if len(L.disp_coords) == 0 or L.num_disps == 0:
        return 0.0
    if dist_data is None:
        dist_data = calculate_fungus_distribution(L)
    fungi = float(dist_data.total_des_fungi)
    bm_for_prod = float(dist_data.bm_for_prod)
    if get_net_bm_use_linear() if use_linear is None else bool(use_linear):
        return linear_net_bm(fungi, bm_for_prod, L.blast_chamber_effic)
    des_fungi_grid = np.sum(dist_data.disp_des_fungi_grids, axis=(0, 1))
    total_wb = calc_3d_wart_blocks(
        L.size.length,
        L.size.width,
        des_fungi_grid,
        cleared_cells=_cleared_piston_cells(L),
        overhead_occluded_layers=int(getattr(L, "overhead_occluded_layers", 0)),
    ) * float(L.blast_chamber_effic)
    return total_wb / WARTS_PER_BM - float(dist_data.bm_total)
