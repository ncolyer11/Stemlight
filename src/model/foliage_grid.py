"""A minimal program that helps calculate the optimal position to place
n dispensers on a custom size grid of nylium as fast as possible"""

import numpy as np

from src.core.constants import (
    CLEARED, CLEARED_EDGE_GROWTH_CHANCE, CRMS_FUNG_CHANCE, CRMS_ROOTS_CHANCE,
    FOLIAGE_PER_BM, FUNG_GROWTH_CHANCE, MAX_EXACT_STATE_BITS, NETHER_FOLIAGE_SEL_CACHE,
    NT_MAX_HT, NT_MAX_RAD, NT_MAX_WD, SOLVER_EXACT, SOLVER_KIRKWOOD, SOLVER_LIGHT,
    TWISTING_SEL_CHANCE, WARPED, WARP_FUNG_CHANCE,
    WART_Y1_LOW_PROB, WART_Y1_RING2_AIR_PROB, WART_Y1_RING2_PROB,
)
from src.model.heatmap_loader import heatmap_array_xyz
from src.model.batch_orders import clear_pairs


# The following functions are designed to have little to no looped function calls,
# resulting in some repetitive code

# If you've ever done assembly coding, you'd know how expensive function calls are

_SEL_WINDOW_CACHE = {}

def cleared_growth_chance(row, col, length, width) -> float:
    """Chance foliage on a cleared dispenser's block gets grown into a fungus each cycle (Crimson).

    On the platform's edge there's a growth dispenser beside it, inside there's no room for one."""
    # [P1 §10.2, Eq. 24 (eq:freal)] gamma = 0.4 on exterior (border) cleared targets, 0 inside
    on_edge = row in (0, length - 1) or col in (0, width - 1)
    # [P2 Prop. 10.2 (prop:jam_box)] lambda_d = gamma(t_d) / 9
    return CLEARED_EDGE_GROWTH_CHANCE * CRMS_FUNG_CHANCE if on_edge else 0.0


def crimson_fungus_chances(length, width, disp_coords) -> np.ndarray:
    """What part of each block's Crimson foliage is grown into fungi. The rest gets composted."""
    # [P1 Eq. 13 (eq:final), Eq. 24 (eq:freal)] 1/9 of foliage is fungi (gamma_fin = 1 when uncleared);
    # cleared targets use gamma(x) / 9, with gamma_fin = gamma
    chances = np.full((length, width), CRMS_FUNG_CHANCE)
    for row, col, cleared in _extract_disp_specs(disp_coords):
        if cleared and 0 <= row < length and 0 <= col < width:
            chances[row, col] = cleared_growth_chance(row, col, length, width)
    return chances


def crimson_fungus_chances_per_cycle(
    length, width, disp_coords, cycles, post_growth_cycles=None
) -> np.ndarray:
    """[P1 §10.4, Eq. (eq:gamma_c), Eq. (eq:freal_timed)] Per-cycle crimson fungus growth fraction (cycles, L, W).

    When ``post_growth_cycles`` is None, every cycle uses the static ``crimson_fungus_chances``.
    When ``post_growth_cycles`` is an int r_pre >= 0, uncleared cells in cycle c receive
    (cycles - c) + r_pre stop-on-grow attempts (gamma_c = 1 - (1 - 0.4)^r_c), while cleared
    targets keep their per-cycle side-growth chance.
    """
    base = crimson_fungus_chances(length, width, disp_coords)
    if post_growth_cycles is None:
        return np.broadcast_to(base, (cycles, length, width)).copy()
    r_pre = max(0, int(post_growth_cycles))
    cleared_pos = {(r, c) for r, c, cl in _extract_disp_specs(disp_coords) if cl and 0 <= r < length and 0 <= c < width}
    out = np.empty((cycles, length, width), dtype=np.float64)
    for c in range(cycles):
        attempts = (cycles - c) + r_pre
        gamma_unclr = 1.0 - (1.0 - FUNG_GROWTH_CHANCE) ** attempts
        out[c] = CRMS_FUNG_CHANCE * gamma_unclr
        for cr, cc in cleared_pos:
            out[c, cr, cc] = base[cr, cc]
    return out


def _light_cleared(length, width, disp_coords):
    """[P1 §10.3, P2 Prop. A.1] [row, col, jam chance, chance not jammed, foliage so far] for each cleared dispenser."""
    return [[d.row, d.col, cleared_growth_chance(d.row, d.col, length, width), 1.0, 0.0]
            for d in disp_coords if d.cleared == CLEARED]


def _clear_light(foliage_grid, cleared):
    """Break what's on the cleared blocks after a cycle, apart from where a stem has jammed one."""
    for state in cleared:
        row, col, lam, unjammed, _ = state
        # [P1 §10.3, Eq. 26 (eq:jam_marginal); P2 Prop. A.1 (prop:light_box)] clearable occupancy a_d - Q(t_d), then
        # a'_d = (1 - lambda_d) a_d + lambda_d Q(t_d) = Q'(t_d); lambda_d = 0 is the plain clear of P1 Eq. 19 (eq:clear_kw)
        occupied = max(0.0, unjammed - (1.0 - foliage_grid[row, col]))
        new_unjammed = unjammed - lam * occupied
        foliage_grid[row, col] = 1.0 - new_unjammed
        state[3] = new_unjammed
        state[4] += occupied


def _harvest_light(foliage_grid, cleared):
    """A cleared block's figure is all the foliage it had over the harvest, not what's left standing."""
    for row, col, _, unjammed, total in cleared:
        # [P1 Eq. 21 (eq:conservation)] G_tot = foliage cleared each cycle + final unjammed occupancy
        foliage_grid[row, col] = total + max(0.0, unjammed - (1.0 - foliage_grid[row, col]))


def _check_not_blocked(disp_coords, blocked_blocks):
    """[P1 §8] dispensers stand on active blocks only (T in A), so one on a blocked block is refused."""
    blocked = {(int(r), int(c)) for r, c in blocked_blocks}
    if blocked and any(spec[:2] in blocked for spec in _extract_disp_specs(disp_coords)):
        raise ValueError("Dispenser cannot be placed on a blocked block")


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

        # [P1 Eq. 14 (eq:p_blocked)] draws landing on a blocked block are lost: no reroll
        masked = False
        for row2, col2 in blocked_blocks:
            if row0 <= row2 < row1 and col0 <= col2 < col1:
                if not masked:
                    # Copy before masking so the cached window stays untouched
                    sel_chance = sel_chance.copy()
                    masked = True
                sel_chance[row2 - row0, col2 - col0] = 0

        centre_row, centre_col = disp_row - row0, disp_col - col0
        # [P1 §8] dispensers stand on active blocks only (T in A): the grid never keeps a blocked block under one
        windows.append((disp_row, disp_col, (slice(row0, row1), slice(col0, col1)), sel_chance,
                        centre_row, centre_col, sel_chance[centre_row, centre_col]))
    return windows

def _crimson_foliage_grid(length, width, disp_coords, cycles, blocked_blocks, return_disp_bm=False):
    """Foliage distribution and bone meal used for crimson nylium"""
    foliage_grid = np.zeros((length, width))
    windows = _build_windows(length, width, disp_coords, blocked_blocks)
    cleared = _light_cleared(length, width, disp_coords)

    bm_for_prod = 0.0
    disp_bm_used = [0.0] * len(disp_coords) if return_disp_bm else None
    for cyc in range(cycles):
        for d, (disp_row, disp_col, win, sel_chance, centre_row, centre_col, centre_sel) in enumerate(windows):
            disp_chance = 1 - foliage_grid[disp_row, disp_col]
            # [P1 Eq. 13 (eq:final)] B_raw += Q(t_d)
            bm_for_prod += disp_chance
            if disp_bm_used is not None:
                disp_bm_used[d] += float(disp_chance)

            # [P1 Eq. 2 (eq:stem)] Light: f' = f + (1 - f)(1 - f_t) s; the target itself takes (1 - f_t) s once
            # Don't double multiply the air chance above a selected dispenser
            new_foliage = sel_chance * disp_chance
            new_foliage[centre_row, centre_col] = centre_sel
            window = foliage_grid[win]
            window += (1 - window) * new_foliage

        if cyc < cycles - 1:
            _clear_light(foliage_grid, cleared)

    _harvest_light(foliage_grid, cleared)
    if return_disp_bm:
        return foliage_grid, bm_for_prod, disp_bm_used
    return foliage_grid, bm_for_prod

# [Warped v1.2.0 — unpapered] everything Warped below: sprouts, twisting vines, plain clearing
def warped_foliage_chances(length, width, disp_coords, cycles, blocked_blocks):
    """Chance each block of a Warped platform ends up with foliage on it."""
    return _warped_foliage_grids(length, width, disp_coords, cycles, blocked_blocks)[0]


def _warped_foliage_grids(length, width, disp_coords, cycles, blocked_blocks):
    """Foliage, desired fungi, sprouts and twisting vines distributions, and bone meal used for
    warped nylium"""
    _check_not_blocked(disp_coords, blocked_blocks)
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
    for cyc in range(cycles):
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

        # Clear foliage only between cycles (top dispensers grow fungi before post-cycle clearing)
        if cyc < cycles - 1:
            for disp_row, disp_col in cleared:
                foliage_grid[disp_row, disp_col] = 0
                des_fungi_grid[disp_row, disp_col] = 0
                sprouts_grid[disp_row, disp_col] = 0
                twisting_grid[disp_row, disp_col] = 0

    return foliage_grid, des_fungi_grid, sprouts_grid, twisting_grid, bm_for_prod

def _extract_disp_specs(disp_coords):
    """Extract (row, col, is_cleared) tuples from Dispenser objects or coordinate tuples."""
    specs = []
    for disp in disp_coords:
        if hasattr(disp, "row"):
            specs.append((int(disp.row), int(disp.col), bool(disp.cleared == CLEARED)))
        else:
            r = int(disp[0])
            c = int(disp[1])
            cl = bool(disp[2] == CLEARED) if len(disp) > 2 else False
            specs.append((r, c, cl))
    return specs


def _crimson_foliage_grid_per_step(
    length, width, disp_coords, cycles, blocked_blocks, return_disp_bm=False
):
    """Light uncorrelated foliage evaluation that also tracks per-(dispenser, cycle) deltas.

    Same maths as ``_crimson_foliage_grid`` [P1 Eq. 2 (eq:stem), Eq. 13 (eq:final)]."""
    foliage_grid = np.zeros((length, width), dtype=np.float64)
    disp_foliage_grids = np.zeros((len(disp_coords), cycles, length, width), dtype=np.float64)
    windows = _build_windows(length, width, disp_coords, blocked_blocks)
    cleared = _light_cleared(length, width, disp_coords)

    bm_for_prod = 0.0
    disp_bm_used = [0.0] * len(disp_coords) if return_disp_bm else None
    for cyc in range(cycles):
        for d, (disp_row, disp_col, win, sel_chance, centre_row, centre_col, centre_sel) in enumerate(windows):
            disp_chance = 1.0 - foliage_grid[disp_row, disp_col]
            bm_for_prod += disp_chance
            if disp_bm_used is not None:
                disp_bm_used[d] += float(disp_chance)

            new_foliage = sel_chance * disp_chance
            new_foliage[centre_row, centre_col] = centre_sel
            window = foliage_grid[win]
            delta = (1.0 - window) * new_foliage
            disp_foliage_grids[d, cyc, win[0], win[1]] = delta
            window += delta

        if cyc < cycles - 1:
            _clear_light(foliage_grid, cleared)

    _harvest_light(foliage_grid, cleared)
    if return_disp_bm:
        return foliage_grid, bm_for_prod, disp_foliage_grids, disp_bm_used
    return foliage_grid, bm_for_prod, disp_foliage_grids


def _collect_active_cells(length, width, disp_specs, blocked_set):
    """Collect sorted unique unblocked cells covered by at least one dispenser's 5x5 window.

    [P2 Prop. D.1 (prop:compact_engine); P1 §8, Prop. 4 (prop:blocked_inv)] state lives on active cells only; cells no window reaches never change."""
    act_set = set()
    for dr, dc, _ in disp_specs:
        r0, r1 = max(0, dr - 2), min(length, dr + 3)
        c0, c1 = max(0, dc - 2), min(width, dc + 3)
        for r in range(r0, r1):
            for c in range(c0, c1):
                if (r, c) not in blocked_set:
                    act_set.add((r, c))
    return sorted(act_set)


def _format_crimson_output(
    foliage_grid, bm_for_prod, disp_foliage_grids, disp_bm_used, return_per_step, return_disp_bm
):
    """Return requested tuple shape from Crimson grid evaluators."""
    if return_per_step and return_disp_bm:
        return foliage_grid, float(bm_for_prod), disp_foliage_grids, [float(x) for x in disp_bm_used]
    if return_per_step:
        return foliage_grid, float(bm_for_prod), disp_foliage_grids
    if return_disp_bm:
        return foliage_grid, float(bm_for_prod), [float(x) for x in disp_bm_used]
    return foliage_grid, float(bm_for_prod)


def _crimson_kirkwood_grid(
    length, width, disp_specs, cycles, blocked_set, return_per_step, return_disp_bm=False,
    wart_occlusion=False, root_popping=False,
):
    """Vectorised Pairs + Frechet-clipped Kirkwood closure for crimson nylium."""
    m = len(disp_specs)
    act_cells = _collect_active_cells(length, width, disp_specs, blocked_set)
    if not act_cells:
        foliage_grid = np.zeros((length, width), dtype=np.float64)
        dfg = np.zeros((m, cycles, length, width), dtype=np.float64) if return_per_step else None
        return _format_crimson_output(foliage_grid, 0.0, dfg, [0.0] * m, return_per_step, return_disp_bm)

    n_act = len(act_cells)
    cell_to_idx = {cell: i for i, cell in enumerate(act_cells)}
    act_r = np.array([r for r, _ in act_cells], dtype=np.intp)
    act_c = np.array([c for _, c in act_cells], dtype=np.intp)

    p_cell = np.zeros((m, n_act), dtype=np.float64)
    for d, (dr, dc, _) in enumerate(disp_specs):
        dr_arr = np.abs(act_r - dr)
        dc_arr = np.abs(act_c - dc)
        in_win = (dr_arr <= 2) & (dc_arr <= 2)
        # [P1 Eq. 1 (eq:p), Eq. 14 (eq:p_blocked)] p_d(x) = (3-|i|)(3-|j|)/81, 0 off the active cells
        p_cell[d, in_win] = ((3 - dr_arr[in_win]) * (3 - dc_arr[in_win])) / 81.0
    # [P1 Eq. 1 (eq:p)] s_d(x) = 1 - (1 - p_d(x))^9 = 1 - m_d({x})
    s_cell = 1.0 - (1.0 - p_cell) ** 9

    t_idx = np.array([cell_to_idx[(dr, dc)] for dr, dc, _ in disp_specs], dtype=np.intp)
    # cleared dispensers: {firing index: jam chance}
    cleared_lam = {
        d: cleared_growth_chance(dr, dc, length, width)
        for d, (dr, dc, cl) in enumerate(disp_specs) if cl
    }
    unjammed = np.ones(m, dtype=np.float64)
    items = np.zeros(m, dtype=np.float64)

    q = np.ones(n_act, dtype=np.float64)
    p_mat = np.ones((m, n_act), dtype=np.float64)
    avail = np.ones(n_act, dtype=np.float64)
    g_tot = np.zeros(n_act, dtype=np.float64)
    use_3d_y1 = bool(wart_occlusion or root_popping)
    cleared_t_set = {int(t_idx[d]) for d in cleared_lam}
    disp_foliage_grids = (
        np.zeros((m, cycles, length, width), dtype=np.float64) if return_per_step else None
    )

    bm_for_prod = 0.0
    disp_bm_used = np.zeros(m, dtype=np.float64)
    for cyc in range(cycles):
        for d in range(m):
            td_i = int(t_idx[d])
            q0 = q.copy()
            p0 = p_mat.copy()

            # [P1 Eq. 13 (eq:final)] B_raw += Q(t_d)
            step_bm = float(q0[td_i])
            disp_bm_used[d] += step_bm
            bm_for_prod += step_bm
            # [P1 Eq. 8 (eq:c1), P2 Eq. 1 (eq:kirk_Q)] Q'(x) = Q(x) - s_d(x) P_d(x)
            q = q0 - s_cell[d] * p0[d]
            p_td = float(p_cell[d, td_i])
            # [P1 Eq. 9 (eq:c2), P2 Eq. 2 (eq:kirk_Pd)] P_d'(x) = m_d({x, t_d}) P_d(x), and P_d(t_d) = Q(t_d)
            p_mat[d] = ((1.0 - p_cell[d] - p_td) ** 9) * p0[d]
            p_mat[d, td_i] = q[td_i]

            other_valid = [e for e in range(m) if e != d]
            if other_valid:
                ov = np.asarray(other_valid, dtype=np.intp)
                te_i = t_idx[ov]
                pte = p_cell[d, te_i][:, None]
                px = p_cell[d][None, :]
                p_sum = px + pte
                qx = q0[None, :]
                qte = q0[te_i][:, None]
                qtd = q0[td_i]
                qxe = p0[ov]
                qxd = p0[d][None, :]
                qed = p0[ov, td_i][:, None]

                # [P1 Eq. 12 (eq:kirk), P2 Eq. 5 (eq:kappa)] Kirkwood triple, clipped to its Frechet range
                # [P2 Prop. D.1(2) (prop:compact_engine)] 0/0 guard: below 1e-15 kappa falls to its Frechet floor
                denom = qx * qte * qtd
                mask_pos = denom > 1e-15
                raw = np.zeros_like(qxe)
                np.divide(qxe * qxd * qed, denom, out=raw, where=mask_pos)
                lo = np.maximum(
                    0.0,
                    np.maximum(
                        qxe + qxd - qx,
                        np.maximum(qxe + qed - qte, qxd + qed - qtd),
                    ),
                )
                hi = np.minimum(qxe, np.minimum(qxd, qed))
                kap = np.clip(raw, lo, hi)
                # [P1 Eq. 11 (eq:c4), P2 Eq. 4 (eq:kirk_Pe)] P_e'(x) = P_e(x) - (1 - m_d({x, t_e})) kappa
                alpha = 1.0 - (1.0 - p_sum) ** 9
                p_other = qxe - alpha * kap
                # [P1 Eq. 10 (eq:c3), P2 Eq. 3 (eq:kirk_Petd)] P_e'(t_d) = m_d({t_d, t_e}) P_e(t_d)
                p_other[:, td_i] = ((1.0 - p_td - pte[:, 0]) ** 9) * p0[ov, td_i]
                p_other[np.arange(len(ov)), te_i] = q[te_i]
                p_mat[ov] = p_other

            if use_3d_y1:
                g_tot += q0 - q
            if return_per_step:
                disp_foliage_grids[d, cyc, act_r, act_c] = q0 - q

        # [P1 §9, Prop. 6 (prop:clear_kw); §10.3, Eq. 26-27 (eq:jam_marginal, eq:jam_pair)] clear between cycles only, see clear_pairs
        if cyc < cycles - 1 and cleared_lam:
            # [P2 Prop. 10.2 (prop:jam_box)] applied one at a time, in firing order; on reachable states this equals its simultaneous clear (measured: order changes nothing)
            grown_z = []
            for d, lam in cleared_lam.items():  # in firing order
                others = [e for e in range(m) if e != d]
                occupied, new_a = clear_pairs(q[None], p_mat[None], d, t_idx[d], others, t_idx[others],
                                              unjammed[d:d + 1].copy(), lam)
                unjammed[d] = new_a[0]
                items[d] += occupied[0]
                if use_3d_y1 and lam > 0.0:
                    grown_z.append((d, float(lam * occupied[0])))

            if use_3d_y1 and grown_z:
                # [P1 §11.1 (subsec:wart_replacement)] y_plat+1 canopy effects from grown edge huge fungi:
                # 1) placeHat air-space root-popping (frees 87/99 crimson roots on non-cleared active cells)
                # 2) PBLOCK ring-2 wart-block occlusion sigma^(c)(y) + wart-induced jamming of cleared targets
                sigma_wart = np.ones(n_act, dtype=np.float64)
                pop_miss = np.ones(n_act, dtype=np.float64)
                for d, p_grow in grown_z:
                    if p_grow <= 0.0:
                        continue
                    zr, zc, _ = disp_specs[d]
                    cheb = np.maximum(np.abs(act_r - zr), np.abs(act_c - zc))
                    ring1 = cheb == 1
                    ring2 = cheb == 2
                    if wart_occlusion:
                        sigma_wart[ring2] *= (1.0 - p_grow * WART_Y1_RING2_PROB)
                    if root_popping:
                        pop_miss[ring1] *= (1.0 - p_grow * WART_Y1_LOW_PROB)
                        air_r2 = WART_Y1_RING2_AIR_PROB if wart_occlusion else WART_Y1_LOW_PROB
                        pop_miss[ring2] *= (1.0 - p_grow * air_r2)

                if root_popping:
                    theta_pop = 1.0 - pop_miss
                    r_pop = theta_pop * CRMS_ROOTS_CHANCE
                    # Do not pop cleared targets (they were just cleared; any remaining occupancy is jammed stem)
                    for idx_c in cleared_t_set:
                        r_pop[idx_c] = 0.0
                    occ_roots = np.maximum(0.0, avail - q)
                    delta_q = r_pop * occ_roots
                    mask_pop = delta_q > 1e-15
                    if mask_pop.any():
                        q_new = np.minimum(avail, q + delta_q)
                        frac = np.zeros(n_act, dtype=np.float64)
                        frac[mask_pop] = (q_new[mask_pop] - q[mask_pop]) / np.maximum(1e-15, avail[mask_pop] - q[mask_pop])
                        q_te = q[t_idx][:, None]
                        p_target = np.minimum(q_new[None, :], q_te * avail[None, :])
                        p_mat[:, mask_pop] = p_mat[:, mask_pop] + frac[None, mask_pop] * (p_target[:, mask_pop] - p_mat[:, mask_pop])
                        q = q_new
                        for e in range(m):
                            te_i = int(t_idx[e])
                            p_mat[e, te_i] = q[te_i]
                            p_mat[e] = np.clip(p_mat[e], 0.0, np.minimum(q, q[te_i]))

                if wart_occlusion:
                    avail *= sigma_wart
                    q *= sigma_wart
                    p_mat *= sigma_wart[None, :] * sigma_wart[t_idx][:, None]
                    for e in range(m):
                        p_mat[e, int(t_idx[e])] = q[int(t_idx[e])]
                    for e in cleared_lam:
                        unjammed[e] *= sigma_wart[int(t_idx[e])]

    foliage_grid = np.zeros((length, width), dtype=np.float64)
    if use_3d_y1:
        # [P1 §11.1] under PBLOCK, sum foliage via firing-step accumulator G_tot(x), never 1 - Q_N(x)
        foliage_grid[act_r, act_c] = g_tot
    else:
        foliage_grid[act_r, act_c] = 1.0 - q
        for d in cleared_lam:
            dr, dc, _ = disp_specs[d]
            # [P1 Eq. 21 (eq:conservation)] G_tot on a cleared target
            foliage_grid[dr, dc] = items[d] + max(0.0, unjammed[d] - q[t_idx[d]])
    return _format_crimson_output(
        foliage_grid, bm_for_prod, disp_foliage_grids, disp_bm_used, return_per_step, return_disp_bm
    )


def _partition_connected_components(length, width, disp_specs, blocked_set):
    """Partition dispensers into connected components where unblocked 5x5 windows intersect.

    [P1 Prop. 4 (prop:blocked_inv)] components whose windows don't meet evolve independently."""
    m = len(disp_specs)
    parent = list(range(m))

    def find(a):
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    def union(a, b):
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[rb] = ra

    cell_owner = {}
    win_cells = []
    for d, (dr, dc, _) in enumerate(disp_specs):
        r0, r1 = max(0, dr - 2), min(length, dr + 3)
        c0, c1 = max(0, dc - 2), min(width, dc + 3)
        cells = []
        for r in range(r0, r1):
            for c in range(c0, c1):
                if (r, c) not in blocked_set:
                    rc = (r, c)
                    cells.append(rc)
                    first = cell_owner.get(rc)
                    if first is None:
                        cell_owner[rc] = d
                    else:
                        union(first, d)
        win_cells.append(cells)

    groups = {}
    for d in range(m):
        groups.setdefault(find(d), []).append(d)
    return list(groups.values()), win_cells


def _crimson_exact_grid(
    length, width, disp_specs, cycles, blocked_set, return_per_step, return_disp_bm=False
):
    """Connected-component exact 2^M_comp subset-emptiness recursion for crimson nylium.

    [P1 Prop. 3, Eq. 7 (eq:master)] per component [P1 Prop. 5 (prop:clear_exact)]: q_t[mask] = Q(targets in mask)
    and q_c[x, mask] = Q({x} + targets in mask), the 2^|T_l| table that stays closed under firing."""
    m = len(disp_specs)
    components, win_cells = _partition_connected_components(length, width, disp_specs, blocked_set)

    foliage_grid = np.zeros((length, width), dtype=np.float64)
    disp_foliage_grids = (
        np.zeros((m, cycles, length, width), dtype=np.float64) if return_per_step else None
    )
    bm_for_prod = 0.0
    disp_bm_used = np.zeros(m, dtype=np.float64)

    for comp in components:
        u_set = set()
        for orig_d in comp:
            u_set.update(win_cells[orig_d])
        u_cells = sorted(u_set)

        n_u = len(u_cells)
        u_to_idx = {cell: i for i, cell in enumerate(u_cells)}
        u_r = np.array([r for r, _ in u_cells], dtype=np.intp)
        u_c = np.array([c for _, c in u_cells], dtype=np.intp)

        unique_targets = []
        t_cell_to_bit = {}
        for orig_d in comp:
            rc = (disp_specs[orig_d][0], disp_specs[orig_d][1])
            if rc in u_to_idx and rc not in t_cell_to_bit:
                t_cell_to_bit[rc] = len(unique_targets)
                unique_targets.append(rc)

        k = len(unique_targets)
        n_mask = 1 << k
        masks = np.arange(n_mask, dtype=np.intp)
        non_t_idx = np.array([i for i, cell in enumerate(u_cells) if cell not in t_cell_to_bit], dtype=np.intp)
        t_u_idx = np.array([u_to_idx[cell] for cell in unique_targets], dtype=np.intp)
        t_single_bits = np.array([1 << j for j in range(k)], dtype=np.intp)

        non_t_r = u_r[non_t_idx]
        non_t_c = u_c[non_t_idx]

        # Precompute per-dispenser transition probabilities across all 2^k masks
        step_data = []
        for orig_d in comp:
            dr, dc, _ = disp_specs[orig_d]
            rc = (dr, dc)
            db = (1 << t_cell_to_bit[rc]) if rc in t_cell_to_bit else 0

            # [P1 Eq. 7 (eq:master)] 1 - m_d(S), m_d(S) = (1 - sum_{x in S} p_d(x))^9, for every target set S
            p_t = np.zeros(n_mask, dtype=np.float64)
            for j, (tr, tc) in enumerate(unique_targets):
                adr, adc = abs(dr - tr), abs(dc - tc)
                if adr <= 2 and adc <= 2:
                    pt_j = ((3 - adr) * (3 - adc)) / 81.0
                    half = 1 << j
                    p_t.reshape(-1, 2 * half)[:, half:] += pt_j
            alpha_t = 1.0 - (1.0 - p_t) ** 9

            if len(non_t_idx) > 0:
                adr_arr = np.abs(non_t_r - dr)
                adc_arr = np.abs(non_t_c - dc)
                in_mask = (adr_arr <= 2) & (adc_arr <= 2)
                in_local = np.flatnonzero(in_mask)
                out_local = np.flatnonzero(~in_mask)
                if len(in_local) > 0:
                    px_in = ((3 - adr_arr[in_local]) * (3 - adc_arr[in_local])) / 81.0
                    alpha_in = 1.0 - (1.0 - (px_in[:, None] + p_t[None, :])) ** 9
                else:
                    alpha_in = None
            else:
                in_local = np.empty(0, dtype=np.intp)
                out_local = np.empty(0, dtype=np.intp)
                alpha_in = None

            gather = None if db == 0 else (masks | db)
            step_data.append((orig_d, db, gather, alpha_t, in_local, out_local, alpha_in))

        # cleared dispensers in firing order: (block's bit, jam chance, row, col, bit of the jam state).
        # One that can jam doubles the states, the first axis of q_t (second of q_c) being which have
        cleared = []
        jam_bits = 0
        for orig_d in comp:
            dr, dc, is_cleared = disp_specs[orig_d]
            if is_cleared and (dr, dc) in t_cell_to_bit:
                lam = cleared_growth_chance(dr, dc, length, width)
                cleared.append((1 << t_cell_to_bit[(dr, dc)], lam, dr, dc, 1 << jam_bits if lam > 0.0 else 0))
                jam_bits += lam > 0.0
        # [P1 §10.3 (subsec:stem_jam)] exact in 2^M with one jam bit per growing cleared target
        # [Heuristic — non-paper] memory cap on the state bits
        if jam_bits and k + jam_bits > MAX_EXACT_STATE_BITS:
            raise ValueError("Exact Tracking has too many overlapping dispensers that can jam")
        n_jam = 1 << jam_bits

        q_t = np.zeros((n_jam, n_mask), dtype=np.float64)
        q_t[0] = 1.0
        q_c = np.zeros((len(non_t_idx), n_jam, n_mask), dtype=np.float64)
        q_c[:, 0] = 1.0
        q_marg = np.ones(n_u, dtype=np.float64) if return_per_step else None
        items = [0.0] * len(cleared)

        def occupied_unjammed(bit, own_jam):
            """Chance a cleared block has foliage on it that isn't a jammed stem."""
            rows = [j for j in range(n_jam) if not j & own_jam]
            return float(np.sum(q_t[rows, 0] - q_t[rows, bit]))

        for cyc in range(cycles):
            for orig_d, db, gather, alpha_t, in_local, out_local, alpha_in in step_data:
                # [P1 Eq. 13 (eq:final)] B_raw += Q({t_d})
                step_bm = 1.0 if db == 0 else float(q_t[:, db].sum())
                disp_bm_used[orig_d] += step_bm
                bm_for_prod += step_bm

                # [P1 Eq. 7 (eq:master)] Q'(S) = Q(S) - (1 - m_d(S)) Q(S + {t_d})
                q_t_g = q_t if gather is None else q_t[:, gather]
                q_t = q_t - alpha_t * q_t_g

                if len(non_t_idx) > 0:
                    q_c_g = q_c if gather is None else q_c[:, :, gather]
                    if len(in_local) > 0:
                        q_c[in_local] = q_c[in_local] - alpha_in[:, None, :] * q_c_g[in_local]
                    if len(out_local) > 0:
                        q_c[out_local] = q_c[out_local] - alpha_t * q_c_g[out_local]

                if return_per_step:
                    q_marg_new = np.empty(n_u, dtype=np.float64)
                    if k > 0:
                        q_marg_new[t_u_idx] = q_t[:, t_single_bits].sum(axis=0)
                    if len(non_t_idx) > 0:
                        q_marg_new[non_t_idx] = q_c[:, :, 0].sum(axis=1)
                    disp_foliage_grids[orig_d, cyc, u_r, u_c] = q_marg - q_marg_new
                    q_marg = q_marg_new

            # [P1 Eq. 16 (eq:clear_map)] Q'(S) = Q(S minus C) on unjammed states; jammed ones keep the stem
            if cyc < cycles - 1:
                for i, (bit, lam, dr, dc, own_jam) in enumerate(cleared):
                    items[i] += occupied_unjammed(bit, own_jam)
                    without = masks & ~bit
                    for j in range(n_jam):
                        if j & own_jam:  # already jammed: the stem stays
                            continue
                        for state in (q_t, q_c):
                            before = state[..., j, :].copy()
                            after = before[..., without]
                            if own_jam:
                                # of the states with something on the block, `lam` jam, the rest are broken
                                jammed = lam * (after - before[..., without | bit])
                                state[..., j | own_jam, :] += np.where(masks & bit, 0.0, jammed)
                                after = after - jammed
                            state[..., j, :] = after
                    if return_per_step:
                        q_marg[u_to_idx[(dr, dc)]] = float(q_t[:, bit].sum())

        if k > 0:
            foliage_grid[u_r[t_u_idx], u_c[t_u_idx]] = 1.0 - q_t[:, t_single_bits].sum(axis=0)
        if len(non_t_idx) > 0:
            foliage_grid[non_t_r, non_t_c] = 1.0 - q_c[:, :, 0].sum(axis=1)
        for i, (bit, _, dr, dc, own_jam) in enumerate(cleared):
            # [P1 Eq. 21 (eq:conservation)] G_tot on a cleared target
            foliage_grid[dr, dc] = items[i] + occupied_unjammed(bit, own_jam)

    return _format_crimson_output(
        foliage_grid, bm_for_prod, disp_foliage_grids, disp_bm_used, return_per_step, return_disp_bm
    )


def calc_crimson_grid(
    length,
    width,
    disp_coords,
    cycles,
    blocked_blocks,
    solver_type=SOLVER_KIRKWOOD,
    return_per_step=False,
    return_disp_bm=False,
    wart_occlusion=False,
    root_popping=False,
):
    """Evaluate Crimson nylium foliage grid and bone meal using the requested solver.

    Supports ``SOLVER_LIGHT`` (uncorrelated), ``SOLVER_KIRKWOOD`` (Pairs + Frechet-clipped
    Kirkwood closure), and ``SOLVER_EXACT`` (connected-component 2^M_comp subset recursion).
    """
    if solver_type not in (SOLVER_LIGHT, SOLVER_KIRKWOOD, SOLVER_EXACT):
        raise ValueError(f"Unknown solver_type: {solver_type!r}")
    _check_not_blocked(disp_coords, blocked_blocks)

    m = len(disp_coords)
    if m == 0 or cycles <= 0:
        foliage_grid = np.zeros((length, width), dtype=np.float64)
        dfg = np.zeros((m, max(0, cycles), length, width), dtype=np.float64) if return_per_step else None
        return _format_crimson_output(
            foliage_grid, 0.0, dfg, [0.0] * m, return_per_step, return_disp_bm
        )

    if solver_type == SOLVER_LIGHT:
        if return_per_step:
            return _crimson_foliage_grid_per_step(
                length, width, disp_coords, cycles, blocked_blocks, return_disp_bm=return_disp_bm
            )
        return _crimson_foliage_grid(
            length, width, disp_coords, cycles, blocked_blocks, return_disp_bm=return_disp_bm
        )

    disp_specs = _extract_disp_specs(disp_coords)
    blocked_set = {
        (int(r), int(c)) for r, c in blocked_blocks if 0 <= int(r) < length and 0 <= int(c) < width
    }
    if solver_type == SOLVER_KIRKWOOD:
        return _crimson_kirkwood_grid(
            length, width, disp_specs, cycles, blocked_set, return_per_step,
            return_disp_bm=return_disp_bm, wart_occlusion=wart_occlusion, root_popping=root_popping,
        )
    return _crimson_exact_grid(
        length, width, disp_specs, cycles, blocked_set, return_per_step, return_disp_bm=return_disp_bm
    )


def calc_crimson_grid_with_bm(
    length,
    width,
    disp_coords,
    cycles,
    blocked_blocks,
    solver_type=SOLVER_KIRKWOOD,
    return_per_step=False,
):
    """Evaluate Crimson nylium grid along with exact per-dispenser bone meal used."""
    return calc_crimson_grid(
        length,
        width,
        disp_coords,
        cycles,
        blocked_blocks,
        solver_type=solver_type,
        return_per_step=return_per_step,
        return_disp_bm=True,
    )


def fast_calc_fung_dist(length, width, nylium_type, disp_coords, cycles, blocked_blocks,
                        solver_type=SOLVER_LIGHT, compost_effic=1.0,
                        post_growth_cycles=None, wart_occlusion=False, root_popping=False):
    """Calculate the distribution of foliage for a given set of dispenser offsets fast"""
    if nylium_type == WARPED:
        return warped_calc_fung_dist(length, width, disp_coords, cycles, blocked_blocks, compost_effic)

    need_per_step = post_growth_cycles is not None
    out = calc_crimson_grid(
        length, width, disp_coords, cycles, blocked_blocks,
        solver_type=solver_type, return_per_step=need_per_step,
        wart_occlusion=wart_occlusion, root_popping=root_popping,
    )
    if need_per_step:
        foliage_grid, bm_for_prod, disp_foliage_grids = out
        chances_c = crimson_fungus_chances_per_cycle(length, width, disp_coords, cycles, post_growth_cycles)
        fungi = float(np.sum(disp_foliage_grids * chances_c[None, :, :, :]))
    else:
        foliage_grid, bm_for_prod = out
        # [P1 Eq. 24 (eq:freal)] F_real
        fungi = np.sum(foliage_grid * crimson_fungus_chances(length, width, disp_coords))
    # [P1 Eq. 22-23 (eq:compost, eq:bprod)] theta = 1: C_comp = G_tot - F_real, B_prod = B_raw - eta C_comp / (133/13)
    bm_from_compost = compost_effic * (np.sum(foliage_grid) - fungi) / FOLIAGE_PER_BM
    return fungi, bm_for_prod - bm_from_compost

def warped_calc_fung_dist(length, width, disp_coords, cycles, blocked_blocks, compost_effic=1.0):
    """Calculate the distribution of foliage for warped separately to crimson as it's slower"""
    foliage_grid, des_fungi_grid, sprouts_grid, twisting_grid, bm_for_prod = \
        _warped_foliage_grids(length, width, disp_coords, cycles, blocked_blocks)

    total_des_fungi = np.sum(des_fungi_grid)
    # Sprouts don't drop as an item here, and twisting vines only have a 1/3 chance of dropping
    composted_plants = np.sum(foliage_grid - sprouts_grid - 2 * twisting_grid / 3) - total_des_fungi
    bm_from_compost = compost_effic * composted_plants / FOLIAGE_PER_BM
    return total_des_fungi, bm_for_prod - bm_from_compost

def fast_calc_hf_dist(length, width, nylium_type, disp_coords, cycles, blocked_blocks,
                      solver_type=SOLVER_LIGHT):
    """Doesn't take into account stem occlusion (for speed), but should still optimise fine

    [Heuristic — non-paper] wart blocks from the measured huge fungus heatmap."""
    p_length = length
    p_width = width
    if nylium_type == WARPED:
        return warped_calc_hf_dist(p_length, p_width, disp_coords, cycles, blocked_blocks)
    
    foliage_grid, bm_for_prod = calc_crimson_grid(
        p_length, p_width, disp_coords, cycles, blocked_blocks, solver_type=solver_type
    )

    fungi_grid = foliage_grid * crimson_fungus_chances(p_length, p_width, disp_coords)
    bm_from_compost = (np.sum(foliage_grid) - np.sum(fungi_grid)) / FOLIAGE_PER_BM
    bm_for_prod -= bm_from_compost

    hf_width = NT_MAX_RAD + p_width + NT_MAX_RAD
    hf_length = NT_MAX_RAD + p_length + NT_MAX_RAD
    hf_grid = np.zeros((NT_MAX_HT, hf_width, hf_length))

    # Create coordinate grids
    nylium_x, nylium_z = np.meshgrid(np.arange(p_width), np.arange(p_length))
    y, z, x = np.meshgrid(np.arange(NT_MAX_HT), np.arange(NT_MAX_WD), np.arange(NT_MAX_WD))

    # Calculate heatmap weighting
    heatmap_weighting = fungi_grid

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
