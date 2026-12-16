"""Generate all 3D visualised spatial heatmaps for Stemlight's Chart Viewer.

Covers:
  1. Single-block VRM placement heatmaps (Net & Raw, Y = 0..27 including floor level Y = 0*)
     plus VRM_Optimisation_Heatmap2.xlsx.
  2. Exact analytical region heatmaps derived from Java Edition HugeFungusFeature.java (Y = 1..27):
     - Internal region (wart blocks & shroomlights)
     - External region (shroomlights & wart blocks)
     - Corners region  (shroomlights & wart blocks)
     - Vines region    (wart blocks, no VRM)
  3. Exact analytical Weeping Vines generation heatmap (Y = 1..27) via 1D column DP.
  4. Provably globally optimal multi-block VRM pre-placed wart-block layout (Y = 0..27)
     via exact column-separable 8-state DP.

All charts use Australian English and match the 3D isometric slice style of
wart_block_heatmap_v2_3d.jpg and shroomlight_heatmap_v2_3d.jpg.
"""

from pathlib import Path
import numpy as np
import xlsxwriter
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.collections import PolyCollection
from matplotlib.colors import LinearSegmentedColormap, Normalize, TwoSlopeNorm
from matplotlib.patches import Polygon, Rectangle

import heatmap_data

# Coordinate convention:
#   heatmap_data.heatmap_array[sheet][row][col] has 27 rows (row 0 = top Y=27 / dy=26, row 26 = Y=1 / dy=0)
#   and 49 columns = 7 X-slices x 7 Z-values (no blank separator columns; col = x_slice * 7 + z).
#   For VRM placements we span Y = 0..27 (28 layers: Y=0 is floor level y_plat / dy=-1 directly beneath dy=0).
N_LAYERS = 27
VRM_RANGE = 28  # Y = 0..27 inclusive

# [P1 §11.1 (subsec:wart_replacement)] Exact Java Edition (totalHeight, hatHeight, probability) distribution for planted=True
# (Full Y=1..27 3D region/vine/VRM DP below is [Paper 03 — deferred])
_TH_HH_PAIRS: list[tuple[int, int, float]] = []
for _h0 in range(4, 14):
    for _mult, _pm in ((1, 11.0 / 12.0), (2, 1.0 / 12.0)):
        _th = _h0 * _mult
        _p_th = (1.0 / 10.0) * _pm
        _n_hh = 1 + _th // 3
        for _r_hh in range(_n_hh):
            _TH_HH_PAIRS.append((_th, min(_r_hh + 5, _th), _p_th / _n_hh))


# ---------------------------------------------------------------------------
# 1. Single-block VRM placement volumes (from heatmap_data.py)
# ---------------------------------------------------------------------------

def get_cell_value(sheet_index: int, row_number: int, column_number: int) -> float:
    """Safely look up a cell in heatmap_data.heatmap_array without Python negative-index wraparound."""
    if row_number < 0 or row_number >= N_LAYERS:
        return 0.0
    row_data = heatmap_data.heatmap_array[sheet_index][row_number]
    if column_number < 0 or column_number >= len(row_data):
        return 0.0
    return float(row_data[column_number])


def y_to_row(y: int) -> int:
    """Convert chart Y-layer (0 = floor dy=-1, 1..27 = dy 0..26) to heatmap_array row index (27..0)."""
    return N_LAYERS - y


def compute_vrm_volumes() -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Compute exact (7, 7, 28) arrays [x_slice, z, y] for net_added, raw_added, and obstructed warts.

    Derived directly from Java Edition HugeFungusFeature.java (planted=True), matching all region
    heatmaps and the optimal multi-block VRM DP with exact D4 symmetry and zero rounding noise.
    For (dx, dz) == (0, 0) (stem/nylium column), VRM cannot be placed and all values are 0.
    """
    vols = compute_region_volumes()
    natural_warts = (
        vols["internal_warts"]
        + vols["external_warts"]
        + vols["corners_warts"]
        + vols["vines_warts"]
    ) / 100.0  # shape (7, 7, 27) for Y = 1..27

    net_added = np.zeros((7, 7, VRM_RANGE), dtype=float)
    raw_added = np.zeros((7, 7, VRM_RANGE), dtype=float)
    vrm0_grid = np.zeros((7, 7, VRM_RANGE), dtype=float)

    for ix in range(7):
        for iz in range(7):
            dx, dz = ix - 3, iz - 3
            if dx == 0 and dz == 0:
                continue
            base_col = _eval_column_warts(dx, dz, [])
            for y in range(VRM_RANGE):
                obstructed = float(natural_warts[ix, iz, y - 1]) if y >= 1 else 0.0
                net = _eval_column_warts(dx, dz, [y]) - base_col
                raw = net + obstructed
                vrm0_grid[ix, iz, y] = obstructed
                raw_added[ix, iz, y] = raw
                net_added[ix, iz, y] = net

    return net_added, raw_added, vrm0_grid


def export_excel(net_added: np.ndarray, raw_added: np.ndarray, vrm0_grid: np.ndarray, out_path: Path):
    """Export Net, Raw, and Obstructed VRM grids (Y=27 down to Y=0) to an Excel workbook."""
    wb = xlsxwriter.Workbook(str(out_path))
    sheets = [
        ("Net Wart Blocks per VRM", net_added),
        ("Raw Wart Blocks per VRM", raw_added),
        ("Obstructed Natural Warts", vrm0_grid),
    ]
    for name, arr in sheets:
        ws = wb.add_worksheet(name)
        for y in range(VRM_RANGE):
            excel_row = (VRM_RANGE - 1) - y
            for x_slice in range(7):
                for z in range(7):
                    ws.write(excel_row, x_slice * 8 + z, float(arr[x_slice, z, y]))
            ws.write(excel_row, 56, y)
    wb.close()


# ---------------------------------------------------------------------------
# 2. Exact analytical region & weeping-vine volumes from HugeFungusFeature.java
# ---------------------------------------------------------------------------

def _radius_dist(th: int, hh: int, hs: int, dy: int) -> list[tuple[int, float]]:
    if hh > 8 and dy < hs + 4:
        return [(3, 1.0)]
    p2 = sum(1 for u in (0, 1, 2) if dy < th - u) / 3.0
    out = []
    if p2 > 0.0:
        out.append((2, p2))
    if p2 < 1.0:
        out.append((1, 1.0 - p2))
    return out


def compute_region_volumes() -> dict[str, np.ndarray]:
    """Compute exact 7x7x27 (X, Z, Y=1..27) region probabilities (%) from HugeFungusFeature.java."""
    internal_warts = np.zeros((7, 7, N_LAYERS), dtype=float)
    internal_shrooms = np.zeros((7, 7, N_LAYERS), dtype=float)
    external_warts = np.zeros((7, 7, N_LAYERS), dtype=float)
    external_shrooms = np.zeros((7, 7, N_LAYERS), dtype=float)
    corners_warts = np.zeros((7, 7, N_LAYERS), dtype=float)
    corners_shrooms = np.zeros((7, 7, N_LAYERS), dtype=float)
    vines_warts = np.zeros((7, 7, N_LAYERS), dtype=float)

    for th, hh, p_pair in _TH_HH_PAIRS:
        hs = th - hh
        prev_wart = np.zeros((7, 7), dtype=float)
        for dy in range(hs, th + 1):
            r_dist = _radius_dist(th, hh, hs, dy)
            cur_wart = np.zeros((7, 7), dtype=float)
            is_bottom = dy < hs + 3
            for rad, pr in r_dist:
                w = p_pair * pr
                for dx in range(-rad, rad + 1):
                    for dz in range(-rad, rad + 1):
                        if dx == 0 and dz == 0 and dy < th:
                            continue
                        ix, iz = dx + 3, dz + 3
                        ex = abs(dx) == rad
                        ez = abs(dz) == rad
                        inside = (not ex) and (not ez) and (dy != th)
                        corner = ex and ez
                        if is_bottom:
                            if not inside:
                                pw = prev_wart[ix, iz] + (1.0 - prev_wart[ix, iz]) * 0.15
                                vines_warts[ix, iz, dy] += w * pw
                                cur_wart[ix, iz] += pr * pw
                        elif inside:
                            internal_shrooms[ix, iz, dy] += w * 0.1
                            internal_warts[ix, iz, dy] += w * 0.9 * 0.2
                            cur_wart[ix, iz] += pr * 0.9 * 0.2
                        elif corner:
                            corners_shrooms[ix, iz, dy] += w * 0.01
                            corners_warts[ix, iz, dy] += w * 0.99 * 0.7
                            cur_wart[ix, iz] += pr * 0.99 * 0.7
                        else:
                            external_shrooms[ix, iz, dy] += w * 0.0005
                            external_warts[ix, iz, dy] += w * 0.9995 * 0.98
                            cur_wart[ix, iz] += pr * 0.9995 * 0.98
            prev_wart = cur_wart

    return {
        "internal_warts": internal_warts * 100.0,
        "internal_shrooms": internal_shrooms * 100.0,
        "external_warts": external_warts * 100.0,
        "external_shrooms": external_shrooms * 100.0,
        "corners_warts": corners_warts * 100.0,
        "corners_shrooms": corners_shrooms * 100.0,
        "vines_warts": vines_warts * 100.0,
    }


def compute_weeping_vines_volume() -> np.ndarray:
    """Compute exact 7x7x27 (X, Z, Y=1..27) weeping-vine occupancy probability (%) via 1D column DP."""
    vine_len_dist: dict[int, float] = {}
    for g0 in range(1, 6):
        for mult, pm in ((1, 6.0 / 7.0), (2, 1.0 / 7.0)):
            length = g0 * mult + 1
            vine_len_dist[length] = vine_len_dist.get(length, 0.0) + (1.0 / 5.0) * pm
    vine_reach = {d: sum(p for L, p in vine_len_dist.items() if L >= d) for d in range(1, 15)}

    weeping_vines = np.zeros((7, 7, N_LAYERS), dtype=float)

    for th, hh, p_pair in _TH_HH_PAIRS:
        hs = th - hh
        for dx in range(-3, 4):
            for dz in range(-3, 4):
                ix, iz = dx + 3, dz + 3
                m = max(abs(dx), abs(dz))
                if m == 3 and hh <= 8:
                    continue
                init_y_top = (th - 1) if (dx == 0 and dz == 0) else -1
                states: dict[tuple[int, bool], float] = {(init_y_top, False): 1.0}
                for dy in range(hs, th + 1):
                    r_dist = _radius_dist(th, hh, hs, dy)
                    is_bottom = dy < hs + 3
                    next_states: dict[tuple[int, bool], float] = {}

                    for (y_top, prev_w), ps in states.items():
                        if ps == 0.0:
                            continue
                        if dx == 0 and dz == 0 and dy < th:
                            key = (y_top, False)
                            next_states[key] = next_states.get(key, 0.0) + ps
                            continue

                        for rad, pr in r_dist:
                            w_st = ps * pr
                            if m > rad:
                                key = (y_top, False)
                                next_states[key] = next_states.get(key, 0.0) + w_st
                                continue

                            ex = abs(dx) == rad
                            ez = abs(dz) == rad
                            inside = (not ex) and (not ez) and (dy != th)
                            corner = ex and ez

                            if is_bottom:
                                if inside:
                                    key = (y_top, False)
                                    next_states[key] = next_states.get(key, 0.0) + w_st
                                    continue
                                if prev_w:
                                    key = (dy, True)
                                    next_states[key] = next_states.get(key, 0.0) + w_st
                                else:
                                    key_air = (y_top, False)
                                    next_states[key_air] = next_states.get(key_air, 0.0) + w_st * 0.85
                                    p_wart = w_st * 0.15
                                    p_vine_try = p_wart / 11.0
                                    if dy - 1 > y_top:
                                        for d in range(1, dy - y_top):
                                            r_d = vine_reach.get(d, 0.0)
                                            if r_d > 0.0:
                                                weeping_vines[ix, iz, dy - d] += p_pair * p_vine_try * r_d
                                    key_w = (dy, True)
                                    next_states[key_w] = next_states.get(key_w, 0.0) + p_wart
                            else:
                                if inside:
                                    p_dec, p_hat, p_vin = 0.1, 0.2, 0.1
                                elif corner:
                                    p_dec, p_hat, p_vin = 0.01, 0.7, 0.083
                                else:
                                    p_dec, p_hat, p_vin = 0.0005, 0.98, 0.07

                                key_s = (dy, False)
                                next_states[key_s] = next_states.get(key_s, 0.0) + w_st * p_dec

                                p_w = w_st * (1.0 - p_dec) * p_hat
                                p_v = p_w * p_vin
                                if dy - 1 > y_top:
                                    for d in range(1, dy - y_top):
                                        r_d = vine_reach.get(d, 0.0)
                                        if r_d > 0.0:
                                            weeping_vines[ix, iz, dy - d] += p_pair * p_v * r_d
                                key_w = (dy, True)
                                next_states[key_w] = next_states.get(key_w, 0.0) + p_w

                                key_a = (y_top, False)
                                next_states[key_a] = next_states.get(key_a, 0.0) + w_st * (1.0 - p_dec) * (1.0 - p_hat)

                    states = next_states

    return weeping_vines * 100.0


# ---------------------------------------------------------------------------
# 3. Exact 8-state DP for globally optimal multi-block VRM pre-placed layout
# ---------------------------------------------------------------------------

def _eval_column_warts(dx: int, dz: int, chosen_y_list: list[int]) -> float:
    """Exact expected generated warts in column (dx, dz) given pre-placed Y (= dy+1) heights."""
    placed_dy = {y - 1 for y in chosen_y_list}
    m = max(abs(dx), abs(dz))
    tot = 0.0
    for th, hh, p_pair in _TH_HH_PAIRS:
        if m == 3 and hh <= 8:
            continue
        hs = th - hh
        p_prev = 1.0 if (hs - 1 in placed_dy) else 0.0
        for dy in range(hs, th + 1):
            if dx == 0 and dz == 0 and dy < th:
                p_prev = 0.0
                continue
            if dy in placed_dy:
                p_prev = 1.0
                continue
            r_dist = _radius_dist(th, hh, hs, dy)
            is_bottom = dy < hs + 3
            p_cur = 0.0
            for rad, pr in r_dist:
                if m > rad:
                    continue
                ex = abs(dx) == rad
                ez = abs(dz) == rad
                inside = (not ex) and (not ez) and (dy != th)
                corner = ex and ez
                if is_bottom:
                    if not inside:
                        p_cur += pr * (p_prev + (1.0 - p_prev) * 0.15)
                elif inside:
                    p_cur += pr * 0.9 * 0.2
                elif corner:
                    p_cur += pr * 0.99 * 0.7
                else:
                    p_cur += pr * 0.9995 * 0.98
            tot += p_pair * p_cur
            p_prev = p_cur
    return tot


def compute_optimal_vrm_layout_volume(allow_floor: bool = True) -> tuple[np.ndarray, float, float, int]:
    """Solve exact 8-state DP per column; return (7, 7, 28) marginal-gain volume for placed blocks."""
    marginal_vol = np.zeros((7, 7, VRM_RANGE), dtype=float)
    tot_base = 0.0
    tot_opt = 0.0
    n_blocks = 0

    for dx in range(-3, 4):
        for dz in range(-3, 4):
            ix, iz = dx + 3, dz + 3
            m = max(abs(dx), abs(dz))
            E_gen = np.zeros((N_LAYERS, 8, 2), dtype=float)

            for th, hh, p_pair in _TH_HH_PAIRS:
                if m == 3 and hh <= 8:
                    continue
                hs = th - hh
                for dy in range(hs, th + 1):
                    if dx == 0 and dz == 0 and dy < th:
                        continue
                    r_dist = _radius_dist(th, hh, hs, dy)
                    is_bottom = dy < hs + 3
                    if not is_bottom:
                        p_w_add = 0.0
                        for rad, pr in r_dist:
                            if m > rad:
                                continue
                            ex = abs(dx) == rad
                            ez = abs(dz) == rad
                            inside = (not ex) and (not ez) and (dy != th)
                            corner = ex and ez
                            if inside:
                                p_w_add += pr * 0.9 * 0.2
                            elif corner:
                                p_w_add += pr * 0.99 * 0.7
                            else:
                                p_w_add += pr * 0.9995 * 0.98
                        E_gen[dy, :, 0] += p_pair * p_w_add
                    else:
                        def p_in_vines(y_layer: int) -> float:
                            if y_layer < hs or y_layer >= hs + 3 or y_layer > th:
                                return 0.0
                            if dx == 0 and dz == 0 and y_layer < th:
                                return 0.0
                            pv = 0.0
                            for rad, pr in _radius_dist(th, hh, hs, y_layer):
                                if m > rad:
                                    continue
                                ex = abs(dx) == rad
                                ez = abs(dz) == rad
                                inside = (not ex) and (not ez) and (y_layer != th)
                                if not inside:
                                    pv += pr
                            return pv

                        p_v_dy = p_in_vines(dy)
                        if p_v_dy == 0.0:
                            continue
                        k_step = dy - hs
                        for m3 in range(8):
                            i_m3 = (m3 >> 2) & 1
                            i_m2 = (m3 >> 1) & 1
                            i_m1 = m3 & 1
                            if k_step == 0:
                                p_below = float(i_m1)
                            elif k_step == 1:
                                if i_m1:
                                    p_below = 1.0
                                else:
                                    p_below = p_in_vines(hs) * (1.0 if i_m2 else 0.15)
                            else:
                                if i_m1:
                                    p_below = 1.0
                                else:
                                    p_hs = 1.0 if i_m2 else p_in_vines(hs) * (1.0 if i_m3 else 0.15)
                                    p_below = p_in_vines(hs + 1) * (p_hs + (1.0 - p_hs) * 0.15)
                            E_gen[dy, m3, 0] += p_pair * p_v_dy * (p_below + (1.0 - p_below) * 0.15)

            base_col = float(np.sum(E_gen[:, 0, 0]))
            can_floor = allow_floor and not (dx == 0 and dz == 0)
            dp = np.full(8, -1e9)
            parent: dict[tuple[int, int], tuple[int, int]] = {}
            for i_f in ([0, 1] if can_floor else [0]):
                dp[i_f] = 0.0
                parent[(-1, i_f)] = (0, i_f)

            for dy in range(N_LAYERS):
                new_dp = np.full(8, -1e9)
                for m3 in range(8):
                    if dp[m3] < -1e8:
                        continue
                    for i_dy in (0, 1):
                        if dx == 0 and dz == 0 and i_dy == 1:
                            continue
                        val = dp[m3] + E_gen[dy, m3, i_dy]
                        nm3 = ((m3 << 1) | i_dy) & 7
                        if val > new_dp[nm3] + 1e-15:
                            new_dp[nm3] = val
                            parent[(dy, nm3)] = (m3, i_dy)
                dp = new_dp

            best_m3 = int(np.argmax(dp))
            opt_col = float(dp[best_m3])
            chosen_Y: list[int] = []
            cur = best_m3
            for dy in range(N_LAYERS - 1, -2, -1):
                prev_m3, i_dy = parent[(dy, cur)]
                if i_dy == 1:
                    chosen_Y.append(dy + 1)
                cur = prev_m3
            chosen_Y.reverse()

            tot_base += base_col
            tot_opt += opt_col
            n_blocks += len(chosen_Y)
            for y in chosen_Y:
                without = _eval_column_warts(dx, dz, [v for v in chosen_Y if v != y])
                marginal_vol[ix, iz, y] = opt_col - without

    return marginal_vol, tot_base, tot_opt, n_blocks


# ---------------------------------------------------------------------------
# 4. 3D isometric sliced heatmap renderer
# ---------------------------------------------------------------------------

def render_3d_sliced_heatmap(
    vol: np.ndarray,
    title: str,
    subtitle: str,
    out_path: Path,
    cmap,
    norm,
    legend_ticks: list[tuple[float, str]],
    zero_eps: float = 1e-6,
    include_floor: bool = True,
    credit_note: str | None = None,
    spawn_label: str = "Spawn Point (Y=1)",
    discrete_colours: dict[int, tuple[str, str]] | None = None,
):
    """Render a 3D isometric sliced heatmap matching wart_block_heatmap_v2_3d.jpg."""
    n_y = int(vol.shape[2])
    spawn_y = 1 if include_floor else 0
    dx_step = 9.4
    ux, uy = 0.86, 0.43
    vx, vy = 0.88, -0.34
    wy = 0.86

    def proj(x_idx, z, y):
        return (
            x_idx * dx_step * ux + z * vx,
            x_idx * dx_step * uy + z * vy + y * wy,
        )

    fig = plt.figure(figsize=(12.0, 12.2), dpi=200)
    bg_color = "#e6e0e0"
    fig.patch.set_facecolor(bg_color)
    ax = fig.add_axes([0.02, 0.03, 0.96, 0.91])
    ax.set_facecolor(bg_color)
    ax.set_aspect("equal")
    ax.axis("off")

    # 1. Floor grid rails connecting slice 0 to slice 6 at y = 0
    for z in range(8):
        x0, y0 = proj(0, z, 0)
        x1, y1 = proj(6, z, 0)
        ax.plot([x0, x1], [y0, y1], color="#bdb6b6", lw=0.9, zorder=1)
    for xi in range(7):
        x0, y0 = proj(xi, 0, 0)
        x1, y1 = proj(xi, 7, 0)
        ax.plot([x0, x1], [y0, y1], color="#bdb6b6", lw=0.9, zorder=1)

    # 2. Draw slices back-to-front (xi = 6 down to 0)
    for xi in range(6, -1, -1):
        z_base = 10 + (6 - xi) * 10
        polys = []
        fcolors = []
        cell_edges = []
        for z in range(7):
            for y in range(n_y):
                v = float(vol[xi, z, y])
                p00 = proj(xi, z, y)
                p10 = proj(xi, z + 1, y)
                p11 = proj(xi, z + 1, y + 1)
                p01 = proj(xi, z, y + 1)
                polys.append([p00, p10, p11, p01])
                if discrete_colours is not None:
                    iv = int(round(v))
                    if iv == 0:
                        fcolors.append((1.0, 1.0, 1.0, 1.0))
                    else:
                        fcolors.append(discrete_colours[iv][0])
                        cell_edges.append([p00, p10, p11, p01])
                else:
                    if abs(v) <= zero_eps:
                        fcolors.append((1.0, 1.0, 1.0, 1.0))
                    else:
                        fcolors.append(cmap(norm(v)))

        pc = PolyCollection(polys, facecolors=fcolors, edgecolors="none", antialiased=False, zorder=z_base)
        ax.add_collection(pc)

        if cell_edges:
            ec = PolyCollection(cell_edges, facecolors="none", edgecolors="#262626", linewidths=0.55, zorder=z_base + 1)
            ax.add_collection(ec)

        if include_floor:
            fl0, fl1 = proj(xi, 0, 1), proj(xi, 7, 1)
            ax.plot([fl0[0], fl1[0]], [fl0[1], fl1[1]], color="#555555", lw=0.75, ls="--", alpha=0.65, zorder=z_base + 2)

        b00, b10, b11, b01 = proj(xi, 0, 0), proj(xi, 7, 0), proj(xi, 7, n_y), proj(xi, 0, n_y)
        ax.plot(
            [b00[0], b10[0], b11[0], b01[0], b00[0]],
            [b00[1], b10[1], b11[1], b01[1], b00[1]],
            color="#a9a2a2",
            lw=0.8,
            zorder=z_base + 3,
        )

        # Spawn point marker at (X=4, Z=4, Y=1)
        if xi == 3:
            s_poly = [
                proj(3, 3.38, spawn_y + 0.12),
                proj(3, 3.62, spawn_y + 0.12),
                proj(3, 3.62, spawn_y + 0.56),
                proj(3, 3.38, spawn_y + 0.56),
            ]
            ax.add_patch(Polygon(s_poly, closed=True, facecolor="#b89878", edgecolor="#4a3828", lw=0.4, zorder=z_base + 5))
            c_poly = [
                proj(3, 3.16, spawn_y + 0.52),
                proj(3, 3.84, spawn_y + 0.52),
                proj(3, 3.84, spawn_y + 0.88),
                proj(3, 3.16, spawn_y + 0.88),
            ]
            ax.add_patch(Polygon(c_poly, closed=True, facecolor="#b81d24", edgecolor="#520b0e", lw=0.4, zorder=z_base + 6))

    # 3. Axis labels
    for y in range(n_y):
        px, py = proj(0, 0, y + 0.5)
        if include_floor:
            lbl = "0*" if y == 0 else str(y)
            col = "#333333" if y == 0 else "#5e5858"
            wt = "bold" if y == 0 else "normal"
        else:
            lbl = str(y + 1)
            col = "#5e5858"
            wt = "normal"
        ax.text(px - 0.55, py, lbl, ha="right", va="center", fontsize=8.2, color=col, fontweight=wt, zorder=90)

    yx, yy = proj(0, 0, n_y * 0.48)
    y_title = "Y-Vertical Coordinate (0* = floor)" if include_floor else "Y-Vertical Coordinate"
    ax.text(yx - 3.0, yy, y_title, ha="center", va="center", rotation=90, fontsize=10.5, color="#1a1a1a", zorder=90)

    for z in range(7):
        px, py = proj(0, z + 0.5, 0)
        ax.text(px - 0.15, py - 0.75, str(z + 1), ha="center", va="top", fontsize=8.8, color="#5e5858", zorder=90)
    zx, zy = proj(0, 3.5, 0)
    ax.text(zx - 0.5, zy - 2.35, "Z-Horizontal Coordinate", ha="center", va="top",
            rotation=-21.0, fontsize=10.5, color="#1a1a1a", zorder=90)

    for xi in range(7):
        px, py = proj(xi, 7, 0)
        ax.text(px + 0.65, py - 0.70, str(xi + 1), ha="center", va="top", fontsize=9.0, color="#5e5858", zorder=90)
    xx, xy = proj(3.0, 7, 0)
    ax.text(xx + 3.2, xy - 3.6, "X-Horizontal Coordinate (Slice)", ha="center", va="top",
            rotation=26.5, fontsize=10.5, color="#1a1a1a", zorder=90)

    # 4. Titles & credits
    fig.text(0.50, 0.955, title, ha="center", va="center", fontsize=21, color="#111111")
    fig.text(0.50, 0.922, subtitle, ha="center", va="center", fontsize=11.5, color="#444444")
    if credit_note is None:
        credit_note = (
            "Made by ncolyer\nLayer 0* = floor level (y_plat)\nDashed line separates floor from Y=1"
            if include_floor
            else "Made by ncolyer"
        )
    fig.text(0.035, 0.845, credit_note, ha="left", va="top", fontsize=11.0, color="#1a1a1a", linespacing=1.35)

    # 5. Legend + Spawn Point key in bottom-right corner
    leg_left = 0.70 if discrete_colours is not None else 0.79
    leg_width = 0.285 if discrete_colours is not None else 0.195
    leg_ax = fig.add_axes([leg_left, 0.032, leg_width, 0.265])
    leg_ax.set_facecolor(bg_color)
    leg_ax.axis("off")

    if discrete_colours is not None:
        items = list(discrete_colours.items())
        n_items = len(items) + 1
        leg_ax.set_xlim(0, 1)
        leg_ax.set_ylim(0, n_items + 0.3)
        for idx, (_k, (hex_col, label)) in enumerate(items):
            row_y = n_items - 1 - idx
            leg_ax.add_patch(Rectangle((0.03, row_y + 0.14), 0.095, 0.72, facecolor=hex_col, edgecolor="#333333", lw=0.6))
            leg_ax.text(0.16, row_y + 0.50, label, ha="left", va="center", fontsize=9.8, color="#111111")
        leg_ax.add_patch(Rectangle((0.06, 0.14), 0.035, 0.36, facecolor="#b89878", edgecolor="#4a3828", lw=0.4))
        leg_ax.add_patch(Rectangle((0.04, 0.46), 0.075, 0.34, facecolor="#b81d24", edgecolor="#520b0e", lw=0.4))
        leg_ax.text(0.16, 0.48, spawn_label, ha="left", va="center", fontsize=9.8, color="#111111")
    else:
        n_items = len(legend_ticks) + 1
        leg_ax.set_xlim(0, 1)
        leg_ax.set_ylim(0, n_items + 0.3)
        for idx, (val, label) in enumerate(legend_ticks):
            row_y = n_items - 1 - idx
            c = (1.0, 1.0, 1.0, 1.0) if abs(val) <= zero_eps else cmap(norm(val))
            leg_ax.add_patch(Rectangle((0.04, row_y + 0.12), 0.14, 0.76, facecolor=c, edgecolor="#888888", lw=0.5))
            leg_ax.text(0.24, row_y + 0.50, label, ha="left", va="center", fontsize=10.5, color="#111111")
        leg_ax.add_patch(Rectangle((0.085, 0.14), 0.05, 0.36, facecolor="#b89878", edgecolor="#4a3828", lw=0.4))
        leg_ax.add_patch(Rectangle((0.055, 0.46), 0.11, 0.34, facecolor="#b81d24", edgecolor="#520b0e", lw=0.4))
        leg_ax.text(0.24, 0.48, spawn_label, ha="left", va="center", fontsize=10.5, color="#111111")

    all_pts = [proj(xi, z, y) for xi in (0, 6) for z in (0, 7) for y in (0, n_y)]
    xs = [p[0] for p in all_pts]
    ys = [p[1] for p in all_pts]
    ax.set_xlim(min(xs) - 5.2, max(xs) + 3.2)
    ax.set_ylim(min(ys) - 4.8, max(ys) + 1.8)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, dpi=200, facecolor=bg_color)
    plt.close(fig)


# ---------------------------------------------------------------------------
# 5. Main entrypoint — generates all 11 3D Visualised charts
# ---------------------------------------------------------------------------

def main():
    tools_dir = Path(__file__).resolve().parent
    charts_dir = tools_dir.parent / "src" / "assets" / "images" / "charts"

    # A. Single-block VRM heatmaps (Net & Raw, Y = 0..27) + Excel
    net_added, raw_added, vrm0_grid = compute_vrm_volumes()
    export_excel(net_added, raw_added, vrm0_grid, tools_dir / "VRM_Optimisation_Heatmap2.xlsx")

    cmap_net = LinearSegmentedColormap.from_list(
        "vrm_net",
        [
            (0.00, "#b8001f"),
            (0.28, "#f07c3e"),
            (0.50, "#ffffff"),
            (0.62, "#7ab8f5"),
            (0.76, "#0b4fd6"),
            (0.90, "#00a86b"),
            (1.00, "#38d926"),
        ],
    )
    net_max, net_min = float(net_added.max()), float(net_added.min())
    norm_net = TwoSlopeNorm(vmin=min(-0.24, net_min), vcenter=0.0, vmax=net_max)
    ticks_net = [
        (net_max, f"+{net_max:.2f} (peak, Y=0)"),
        (0.45, "+0.45"),
        (0.25, "+0.25"),
        (0.08, "+0.08"),
        (0.00, "0.00"),
        (-0.10, "-0.10"),
        (net_min, f"{net_min:.2f} (worst)"),
    ]
    render_3d_sliced_heatmap(
        net_added,
        "Net Wart Blocks per VRM Placement (3D Visualised)",
        "Added VRM wart blocks minus wart blocks obstructed at placement position (Y = 0..27)",
        charts_dir / "vrm_optimal_placements_heatmap.png",
        cmap_net,
        norm_net,
        ticks_net,
        include_floor=True,
    )

    cmap_raw = LinearSegmentedColormap.from_list(
        "vrm_raw",
        [
            (0.00, "#ffffff"),
            (0.06, "#c9d6f8"),
            (0.18, "#1638c7"),
            (0.45, "#4c1b7a"),
            (0.75, "#9e0b1f"),
            (1.00, "#e60000"),
        ],
    )
    raw_max = float(raw_added.max())
    norm_raw = Normalize(vmin=0.0, vmax=raw_max)
    ticks_raw = [
        (0.00, "0.00"),
        (0.05, "+0.05"),
        (0.15, "+0.15"),
        (0.30, "+0.30"),
        (0.45, "+0.45"),
        (raw_max, f"+{raw_max:.2f} (peak, Y=1)"),
    ]
    render_3d_sliced_heatmap(
        raw_added,
        "Raw Wart Blocks per VRM Placement (3D Visualised)",
        "Added VRM wart blocks above placement position without subtracting obstructed warts (Y = 0..27)",
        charts_dir / "vrm_raw_placements_heatmap.png",
        cmap_raw,
        norm_raw,
        ticks_raw,
        include_floor=True,
    )

    # B. Exact analytical region heatmaps (7 charts: Internal/External/Corners x Warts/Shrooms + Vines Warts)
    vols = compute_region_volumes()
    cmap_wart = LinearSegmentedColormap.from_list(
        "region_wart",
        [
            (0.00, "#b9d5f4"),
            (0.18, "#2974c7"),
            (0.45, "#084fa8"),
            (0.68, "#4c286b"),
            (0.86, "#9e1422"),
            (1.00, "#df0000"),
        ],
    )
    cmap_shroom = LinearSegmentedColormap.from_list(
        "region_shroom",
        [
            (0.00, "#d8c9e8"),
            (0.22, "#732ca1"),
            (0.50, "#8c3568"),
            (0.76, "#c24b2c"),
            (1.00, "#f26a1b"),
        ],
    )
    region_specs = [
        ("internal_warts",   "internal_region_heatmap.png",         "Internal Region Wart Block Heatmap (3D Visualised)",
         "Probability of a wart block generating in the internal region (Y = 1..27)", cmap_wart, 1),
        ("internal_shrooms", "internal_region_shrooms_heatmap.png", "Internal Region Shroomlight Heatmap (3D Visualised)",
         "Probability of a shroomlight generating in the internal region (Y = 1..27)", cmap_shroom, 1),
        ("external_shrooms", "external_region_heatmap.png",         "External Region Shroomlight Heatmap (3D Visualised)",
         "Probability of a shroomlight generating in the external region (Y = 1..27)", cmap_shroom, 3),
        ("external_warts",   "external_region_warts_heatmap.png",   "External Region Wart Block Heatmap (3D Visualised)",
         "Probability of a wart block generating in the external region (Y = 1..27)", cmap_wart, 1),
        ("corners_shrooms",  "corners_region_heatmap.png",          "Corners Region Shroomlight Heatmap (3D Visualised)",
         "Probability of a shroomlight generating in the corners region (Y = 1..27)", cmap_shroom, 3),
        ("corners_warts",    "corners_region_warts_heatmap.png",    "Corners Region Wart Block Heatmap (3D Visualised)",
         "Probability of a wart block generating in the corners region (Y = 1..27)", cmap_wart, 1),
        ("vines_warts",      "vines_region_heatmap.png",            "Vines Region Wart Block Heatmap (3D Visualised)",
         "Probability of a wart block generating in the vines region without VRM (Y = 1..27)", cmap_wart, 1),
    ]
    for key, fname, title, subtitle, cmap, dec in region_specs:
        vol = vols[key]
        vmax = float(vol.max())
        norm = Normalize(vmin=0.0, vmax=vmax)
        ticks = [(f * vmax, f"{f * vmax:.{dec}f}%") for f in (0.0, 1 / 6, 2 / 6, 3 / 6, 4 / 6, 5 / 6, 1.0)]
        render_3d_sliced_heatmap(
            vol, title, subtitle, charts_dir / fname, cmap, norm, ticks,
            zero_eps=1e-12, include_floor=False, credit_note="Made by ncolyer", spawn_label="Spawn Point",
        )
        print(f"  {fname}: max = {vmax:.4f}%")

    # C. Exact analytical Weeping Vines heatmap (Y = 1..27)
    vines_vol = compute_weeping_vines_volume()
    cmap_weeping = LinearSegmentedColormap.from_list(
        "weeping_vines",
        [
            (0.00, "#f2ccd6"),  # pale rose-pink (distinct from 0% white)
            (0.22, "#d96c8a"),  # muted rose
            (0.50, "#b8234c"),  # crimson vine
            (0.78, "#820b2c"),  # deep crimson
            (1.00, "#4a0016"),  # dark wine peak
        ],
    )
    wv_max = float(vines_vol.max())
    norm_wv = Normalize(vmin=0.0, vmax=wv_max)
    ticks_wv = [(f * wv_max, f"{f * wv_max:.1f}%") for f in (0.0, 1 / 6, 2 / 6, 3 / 6, 4 / 6, 5 / 6, 1.0)]
    render_3d_sliced_heatmap(
        vines_vol,
        "Weeping Vines Generation Heatmap (3D Visualised)",
        f"Probability of a weeping vine block generating per crimson huge fungus (mean {vines_vol.sum()/100:.2f} blocks, Y = 1..27)",
        charts_dir / "weeping_vines_heatmap.png",
        cmap_weeping,
        norm_wv,
        ticks_wv,
        zero_eps=1e-12,
        include_floor=False,
        credit_note="Made by ncolyer\nCrimson huge fungi only\n(incl. vine cascades & blocking)",
        spawn_label="Spawn Point",
    )
    print(f"  weeping_vines_heatmap.png: mean = {vines_vol.sum()/100:.4f}, max = {wv_max:.4f}%")

    # D. Provably Globally Optimal Multi-Block VRM Pre-Placed Wart-Block Layout (Y = 0..27)
    marg_vol, base_w, opt_w, n_blk = compute_optimal_vrm_layout_volume(allow_floor=True)
    tier_vol = np.zeros((7, 7, VRM_RANGE), dtype=float)
    for ix in range(7):
        for iz in range(7):
            dx, dz = ix - 3, iz - 3
            ring = max(abs(dx), abs(dz))
            for y in range(VRM_RANGE):
                if marg_vol[ix, iz, y] > 0.0:
                    if ring == 2 and y == 0:
                        tier_vol[ix, iz, y] = 1  # Ring 2 floor Y=0 (+0.43 to +0.58)
                    elif ring == 2 and y in (3, 4):
                        tier_vol[ix, iz, y] = 2  # Ring 2 upper Y=3 (edges) / Y=4 (corners)
                    elif ring == 3 and y == 4:
                        tier_vol[ix, iz, y] = 3  # Ring 3 base Y=4 (+0.064)
                    elif ring == 1 and y == 2:
                        tier_vol[ix, iz, y] = 4  # Ring 1 Y=2 (+0.026)
                    else:
                        tier_vol[ix, iz, y] = 5  # Ring 3 upper Y=9,12,15 (+0.002-0.004)

    tier_palette = {
        1: ("#24c93a", "Ring 2 floor Y=0 (16 blk, +9.32 solo)"),
        2: ("#008f7a", "Ring 2 Y=3/4 (16 blk, +2.62 added)"),
        3: ("#1b66d4", "Ring 3 Y=4 (24 blk, +1.53)"),
        4: ("#7b42bc", "Ring 1 Y=2 (8 blk, +0.21)"),
        5: ("#c39ce8", "Ring 3 Y=9,12,15 (72 blk, +0.31)"),
    }
    credit_opt = (
        "Made by ncolyer\n"
        f"Global optimum: {n_blk} pre-placed wart blocks\n"
        f"Baseline: {base_w:.2f} -> Optimal: {opt_w:.2f} (+{opt_w - base_w:.2f}, +{(opt_w/base_w - 1)*100:.1f}%)\n"
        "Ring 2 floor alone (16 blk): +9.32 (66.6% of max)\n"
        "Ring 2 full (32 blk): +11.94 (85.3% of max)\n"
        "Layer 0* = floor level (dashed line)"
    )
    render_3d_sliced_heatmap(
        tier_vol,
        "Optimal Multi-Block VRM Placement Layout (3D Visualised)",
        "Exact global optimum of pre-placed wart blocks maximising net wart blocks per huge fungus (Y = 0..27)",
        charts_dir / "vrm_optimal_layout_3d.png",
        cmap=None,
        norm=None,
        legend_ticks=[],
        include_floor=True,
        credit_note=credit_opt,
        spawn_label="Spawn Point (Y=1)",
        discrete_colours=tier_palette,
    )
    print(f"  vrm_optimal_layout_3d.png: {n_blk} blocks, {base_w:.4f} -> {opt_w:.4f} (+{opt_w - base_w:.4f})")


if __name__ == "__main__":
    main()
