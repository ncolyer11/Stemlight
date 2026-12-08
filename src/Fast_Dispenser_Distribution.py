"""A minimal program that helps calculate the optimal position to place
n dispensers on a custom size grid of nylium as fast as possible"""

import numpy as np

from src.assets.constants import (
    CLEARED, FOLIAGE_PER_BM, MAX_EXACT_COMPONENT_M, NETHER_FOLIAGE_SEL_CACHE,
    NT_MAX_HT, NT_MAX_RAD, NT_MAX_WD, SOLVER_EXACT, SOLVER_KIRKWOOD, SOLVER_LIGHT,
    TWISTING_SEL_CHANCE, WARPED, WARP_FUNG_CHANCE
)
from src.assets.heatmap_loader import heatmap_array_xyz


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

def _crimson_foliage_grid(length, width, disp_coords, cycles, blocked_blocks, return_disp_bm=False):
    """Foliage distribution and bone meal used for crimson nylium"""
    foliage_grid = np.zeros((length, width))
    windows = _build_windows(length, width, disp_coords, blocked_blocks)
    cleared = [(disp.row, disp.col) for disp in disp_coords if disp.cleared == CLEARED]

    bm_for_prod = 0.0
    disp_bm_used = [0.0] * len(disp_coords) if return_disp_bm else None
    for cyc in range(cycles):
        for d, (disp_row, disp_col, win, sel_chance, centre_row, centre_col, centre_sel) in enumerate(windows):
            disp_chance = 1 - foliage_grid[disp_row, disp_col]
            bm_for_prod += disp_chance
            if disp_bm_used is not None:
                disp_bm_used[d] += float(disp_chance)

            # Don't double multiply the air chance above a selected dispenser
            new_foliage = sel_chance * disp_chance
            new_foliage[centre_row, centre_col] = centre_sel
            window = foliage_grid[win]
            window += (1 - window) * new_foliage

        # Clear foliage only between cycles (top dispensers grow fungi before post-cycle clearing)
        if cyc < cycles - 1:
            for disp_row, disp_col in cleared:
                foliage_grid[disp_row, disp_col] = 0

    if return_disp_bm:
        return foliage_grid, bm_for_prod, disp_bm_used
    return foliage_grid, bm_for_prod

def warped_foliage_chances(length, width, disp_coords, cycles, blocked_blocks):
    """Chance each block of a Warped platform ends up with foliage on it."""
    return _warped_foliage_grids(length, width, disp_coords, cycles, blocked_blocks)[0]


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
    """Light uncorrelated foliage evaluation that also tracks per-(dispenser, cycle) deltas."""
    foliage_grid = np.zeros((length, width), dtype=np.float64)
    disp_foliage_grids = np.zeros((len(disp_coords), cycles, length, width), dtype=np.float64)
    windows = _build_windows(length, width, disp_coords, blocked_blocks)
    cleared = [(disp.row, disp.col) for disp in disp_coords if disp.cleared == CLEARED]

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
            for disp_row, disp_col in cleared:
                foliage_grid[disp_row, disp_col] = 0.0
                disp_foliage_grids[:, :cyc + 1, disp_row, disp_col] = 0.0

    if return_disp_bm:
        return foliage_grid, bm_for_prod, disp_foliage_grids, disp_bm_used
    return foliage_grid, bm_for_prod, disp_foliage_grids


def _collect_active_cells(length, width, disp_specs, blocked_set):
    """Collect sorted unique unblocked cells covered by at least one dispenser's 5x5 window."""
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
    length, width, disp_specs, cycles, blocked_set, return_per_step, return_disp_bm=False
):
    """Vectorised Pairs + Frechet-clipped Kirkwood closure for crimson nylium."""
    m = len(disp_specs)
    act_cells = _collect_active_cells(length, width, disp_specs, blocked_set)
    if not act_cells:
        foliage_grid = np.zeros((length, width), dtype=np.float64)
        bm_for_prod = float(m * cycles)
        dfg = np.zeros((m, cycles, length, width), dtype=np.float64) if return_per_step else None
        return _format_crimson_output(
            foliage_grid, bm_for_prod, dfg, [float(cycles)] * m, return_per_step, return_disp_bm
        )

    n_act = len(act_cells)
    cell_to_idx = {cell: i for i, cell in enumerate(act_cells)}
    act_r = np.array([r for r, _ in act_cells], dtype=np.intp)
    act_c = np.array([c for _, c in act_cells], dtype=np.intp)

    p_cell = np.zeros((m, n_act), dtype=np.float64)
    for d, (dr, dc, _) in enumerate(disp_specs):
        dr_arr = np.abs(act_r - dr)
        dc_arr = np.abs(act_c - dc)
        in_win = (dr_arr <= 2) & (dc_arr <= 2)
        p_cell[d, in_win] = ((3 - dr_arr[in_win]) * (3 - dc_arr[in_win])) / 81.0
    s_cell = 1.0 - (1.0 - p_cell) ** 9

    t_idx = np.array([cell_to_idx.get((dr, dc), -1) for dr, dc, _ in disp_specs], dtype=np.intp)
    cleared_coords = sorted({(dr, dc) for dr, dc, cl in disp_specs if cl})
    cleared_set = set(cleared_coords)
    cleared_act_idx = np.array([cell_to_idx[c] for c in cleared_coords if c in cell_to_idx], dtype=np.intp)
    cleared_disp_mask = np.array([(dr, dc) in cleared_set for dr, dc, _ in disp_specs], dtype=bool)
    valid_disp_mask = t_idx >= 0
    valid_disp_indices = np.flatnonzero(valid_disp_mask)

    q = np.ones(n_act, dtype=np.float64)
    p_mat = np.ones((m, n_act), dtype=np.float64)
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

            if td_i < 0:
                disp_bm_used[d] += 1.0
                bm_for_prod += 1.0
                q = q0 - s_cell[d] * q0
                p_mat[d] = q
                for e in range(m):
                    if e == d:
                        continue
                    te_i = int(t_idx[e])
                    if te_i < 0:
                        p_mat[e] = q
                    else:
                        pte = p_cell[d, te_i]
                        p_mat[e] = ((1.0 - p_cell[d] - pte) ** 9) * p0[e]
                        p_mat[e, te_i] = q[te_i]
            else:
                step_bm = float(q0[td_i])
                disp_bm_used[d] += step_bm
                bm_for_prod += step_bm
                q = q0 - s_cell[d] * p0[d]
                p_td = float(p_cell[d, td_i])
                p_mat[d] = ((1.0 - p_cell[d] - p_td) ** 9) * p0[d]
                p_mat[d, td_i] = q[td_i]

                other_valid = [e for e in range(m) if e != d and t_idx[e] >= 0]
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
                    alpha = 1.0 - (1.0 - p_sum) ** 9
                    p_other = qxe - alpha * kap
                    p_other[:, td_i] = ((1.0 - p_td - pte[:, 0]) ** 9) * p0[ov, td_i]
                    p_other[np.arange(len(ov)), te_i] = q[te_i]
                    p_mat[ov] = p_other

                for e in range(m):
                    if e != d and t_idx[e] < 0:
                        p_mat[e] = q

            if return_per_step:
                disp_foliage_grids[d, cyc, act_r, act_c] = q0 - q

        if cyc < cycles - 1 and len(cleared_act_idx) > 0:
            q[cleared_act_idx] = 1.0
            for k in range(m):
                if cleared_disp_mask[k] or t_idx[k] < 0:
                    p_mat[k] = q
            if len(valid_disp_indices) > 0:
                p_mat[np.ix_(valid_disp_indices, cleared_act_idx)] = q[t_idx[valid_disp_indices]][:, None]
            if return_per_step:
                for cr, cc in cleared_coords:
                    disp_foliage_grids[:, :cyc + 1, cr, cc] = 0.0

    foliage_grid = np.zeros((length, width), dtype=np.float64)
    foliage_grid[act_r, act_c] = 1.0 - q
    return _format_crimson_output(
        foliage_grid, bm_for_prod, disp_foliage_grids, disp_bm_used, return_per_step, return_disp_bm
    )


def _partition_connected_components(length, width, disp_specs, blocked_set):
    """Partition dispensers into connected components where unblocked 5x5 windows intersect."""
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
    """Connected-component exact 2^M_comp subset-emptiness recursion for crimson nylium."""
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
        if not u_cells:
            for orig_d in comp:
                disp_bm_used[orig_d] += float(cycles)
            bm_for_prod += float(len(comp) * cycles)
            continue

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

        cleared_comp_coords = sorted(
            {(disp_specs[orig_d][0], disp_specs[orig_d][1]) for orig_d in comp if disp_specs[orig_d][2]}
        )
        cmask = 0
        for rc in cleared_comp_coords:
            if rc in t_cell_to_bit:
                cmask |= 1 << t_cell_to_bit[rc]
        m_keep = masks & ~cmask
        cleared_u_indices = np.array(
            [u_to_idx[rc] for rc in cleared_comp_coords if rc in u_to_idx], dtype=np.intp
        )

        q_t = np.ones(n_mask, dtype=np.float64)
        q_c = np.ones((len(non_t_idx), n_mask), dtype=np.float64)
        q_marg = np.ones(n_u, dtype=np.float64) if return_per_step else None

        for cyc in range(cycles):
            for orig_d, db, gather, alpha_t, in_local, out_local, alpha_in in step_data:
                step_bm = 1.0 if db == 0 else float(q_t[db])
                disp_bm_used[orig_d] += step_bm
                bm_for_prod += step_bm

                q_t_g = q_t if gather is None else q_t[gather]
                q_t = q_t - alpha_t * q_t_g

                if len(non_t_idx) > 0:
                    q_c_g = q_c if gather is None else q_c[:, gather]
                    if len(in_local) > 0:
                        q_c[in_local] = q_c[in_local] - alpha_in * q_c_g[in_local]
                    if len(out_local) > 0:
                        q_c[out_local] = q_c[out_local] - alpha_t[None, :] * q_c_g[out_local]

                if return_per_step:
                    q_marg_new = np.empty(n_u, dtype=np.float64)
                    if k > 0:
                        q_marg_new[t_u_idx] = q_t[t_single_bits]
                    if len(non_t_idx) > 0:
                        q_marg_new[non_t_idx] = q_c[:, 0]
                    disp_foliage_grids[orig_d, cyc, u_r, u_c] = q_marg - q_marg_new
                    q_marg = q_marg_new

            if cyc < cycles - 1 and cmask != 0:
                q_t = q_t[m_keep]
                if len(non_t_idx) > 0:
                    q_c = q_c[:, m_keep]
                if return_per_step:
                    q_marg[cleared_u_indices] = 1.0
                    for cr, cc in cleared_comp_coords:
                        disp_foliage_grids[:, :cyc + 1, cr, cc] = 0.0

        if k > 0:
            foliage_grid[u_r[t_u_idx], u_c[t_u_idx]] = 1.0 - q_t[t_single_bits]
        if len(non_t_idx) > 0:
            foliage_grid[non_t_r, non_t_c] = 1.0 - q_c[:, 0]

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
):
    """Evaluate Crimson nylium foliage grid and bone meal using the requested solver.

    Supports ``SOLVER_LIGHT`` (uncorrelated), ``SOLVER_KIRKWOOD`` (Pairs + Frechet-clipped
    Kirkwood closure), and ``SOLVER_EXACT`` (connected-component 2^M_comp subset recursion).
    """
    if solver_type not in (SOLVER_LIGHT, SOLVER_KIRKWOOD, SOLVER_EXACT):
        raise ValueError(f"Unknown solver_type: {solver_type!r}")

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
            length, width, disp_specs, cycles, blocked_set, return_per_step, return_disp_bm=return_disp_bm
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
                        solver_type=SOLVER_LIGHT, compost_effic=1.0):
    """Calculate the distribution of foliage for a given set of dispenser offsets fast"""
    if nylium_type == WARPED:
        return warped_calc_fung_dist(length, width, disp_coords, cycles, blocked_blocks, compost_effic)

    foliage_grid, bm_for_prod = calc_crimson_grid(
        length, width, disp_coords, cycles, blocked_blocks, solver_type=solver_type
    )

    total_folige = np.sum(foliage_grid)
    bm_from_compost = compost_effic * (8 / 9 * np.sum(foliage_grid)) / FOLIAGE_PER_BM
    return total_folige / 9, bm_for_prod - bm_from_compost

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
    """Doesn't take into account stem occlusion (for speed), but should still optimise fine"""
    p_length = length
    p_width = width
    if nylium_type == WARPED:
        return warped_calc_hf_dist(p_length, p_width, disp_coords, cycles, blocked_blocks)
    
    foliage_grid, bm_for_prod = calc_crimson_grid(
        p_length, p_width, disp_coords, cycles, blocked_blocks, solver_type=solver_type
    )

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
