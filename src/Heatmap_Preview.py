"""Interactive matplotlib 3D + 2D huge-fungus heatmap preview dialog."""

from dataclasses import dataclass, replace
import os
import tempfile
import tkinter as tk
from tkinter import filedialog, messagebox
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

import numpy as np

from src.Assets import colours
from src.Assets.constants import (
    BLOCK_TYPES,
    CLEARED,
    NT_MAX_HT,
    NT_MAX_RAD,
    SOLVER_DISPLAY_NAMES,
    SOLVER_EXACT,
    SOLVER_KIRKWOOD,
    WARPED,
)
from src.Assets.helpers import place_window_safely, set_title_and_icon
from src.Playerless_Core_Tools_Backend import (
    calculate_fungus_distribution,
    compute_custom_heatmap_grids,
    estimate_solver_compute_info,
)

# Keep matplotlib font/config cache inside a writable directory if home config is restricted.
if "MPLCONFIGDIR" not in os.environ:
    _mpl_cache = os.path.join(tempfile.gettempdir(), "stemlight_mpl_cache")
    try:
        os.makedirs(_mpl_cache, exist_ok=True)
        os.environ["MPLCONFIGDIR"] = _mpl_cache
    except OSError:
        pass


BLOCK_MODE_WART = 2
BLOCK_MODE_SHROOM = 1
BLOCK_MODE_STEM = 0
BLOCK_MODE_ALL = 3

BLOCK_MODE_LABELS: Dict[int, str] = {
    BLOCK_MODE_WART: "Wart Blocks",
    BLOCK_MODE_SHROOM: "Shroomlights",
    BLOCK_MODE_STEM: "Stems",
    BLOCK_MODE_ALL: "All Foliage",
}

BLOCK_MODE_ORDER: Tuple[int, ...] = (
    BLOCK_MODE_WART,
    BLOCK_MODE_SHROOM,
    BLOCK_MODE_STEM,
    BLOCK_MODE_ALL,
)

CAMERA_PRESETS: Dict[str, Tuple[float, float]] = {
    "Isometric": (24.0, -48.0),
    "Front (Z-Y)": (10.0, -90.0),
    "Side (X-Y)": (12.0, 0.0),
    "Top-Down": (88.0, -90.0),
}

_CARD_BG = colours.off_black
_CARD_BORDER = colours.bg_widget
_MUTED_FG = "#B5B5B5"
_BTN_DARK_FG = "#111111"
_PLOT_BG = "#141416"
_PANEL_BG = "#1B1B1E"
_AXIS_FG = "#D4D4D8"
_GRID_EDGE = "#2C2C32"

_STEMLIGHT_CMAP_STOPS = (
    (0.00, "#141418"),
    (0.05, "#192A7A"),
    (0.22, "#2452D9"),
    (0.46, "#6F1D9E"),
    (0.72, "#B8143A"),
    (0.90, "#E8221D"),
    (1.00, "#FF6B4A"),
)


@dataclass
class HeatmapPreviewData:
    """Computed 3D heatmap volumes and farm metadata for visual previewing."""

    hf_grids: np.ndarray
    des_fungi_grid: np.ndarray
    length: int
    width: int
    nylium_type: int
    cycles: int
    blast_chamber_effic: float
    solver_name: str
    eval_solver_fallback: bool
    disp_coords: List[Tuple[int, int, int]]
    blocked_blocks: List[Tuple[int, int]]


def _build_stemlight_cmap():
    from matplotlib.colors import LinearSegmentedColormap

    return LinearSegmentedColormap.from_list("stemlight_heatmap", _STEMLIGHT_CMAP_STOPS, N=256)


def compute_heatmap_preview_data(layout) -> HeatmapPreviewData:
    """Evaluate a PlayerlessCore layout and return full 4D heatmap probability volumes."""
    eval_layout = layout
    fallback_used = False
    if getattr(layout, "solver_type", None) == SOLVER_EXACT:
        est_info = estimate_solver_compute_info(
            length=layout.size.length,
            width=layout.size.width,
            num_disps=layout.num_disps,
            cycles=layout.cycles,
            nylium_type=layout.nylium_type,
            solver_type=SOLVER_EXACT,
            disp_coords=layout.disp_coords,
            blocked_blocks=layout.blocked_blocks,
        )
        if not est_info["feasible"]:
            eval_layout = replace(layout, solver_type=SOLVER_KIRKWOOD)
            fallback_used = True

    length = int(layout.size.length)
    width = int(layout.size.width)
    disps = list(getattr(layout, "disp_coords", ())[: int(layout.num_disps)])
    if len(disps) == 0 or int(layout.num_disps) == 0:
        des_fungi_grid = np.zeros((length, width), dtype=np.float64)
    else:
        dist_out = calculate_fungus_distribution(eval_layout)
        des_fungi_grid = np.sum(dist_out.disp_des_fungi_grids, axis=(0, 1))

    hf_grids = compute_custom_heatmap_grids(length, width, des_fungi_grid)
    disp_tuples = [
        (int(d.row), int(d.col), int(getattr(d, "cleared", 0)))
        for d in disps
    ]
    blocked_tuples = [
        (int(r), int(c))
        for r, c in getattr(layout, "blocked_blocks", ())
    ]
    solver_key = getattr(eval_layout, "solver_type", SOLVER_KIRKWOOD)
    solver_name = SOLVER_DISPLAY_NAMES.get(solver_key, str(solver_key).title())

    return HeatmapPreviewData(
        hf_grids=hf_grids,
        des_fungi_grid=des_fungi_grid,
        length=length,
        width=width,
        nylium_type=int(layout.nylium_type),
        cycles=int(layout.cycles),
        blast_chamber_effic=float(getattr(layout, "blast_chamber_effic", 1.0)),
        solver_name=solver_name,
        eval_solver_fallback=fallback_used,
        disp_coords=disp_tuples,
        blocked_blocks=blocked_tuples,
    )


def _draw_platform_floor(ax3d, data: HeatmapPreviewData) -> None:
    """Draw the Nylium farm floor, overhang perimeter, dispensers, and blocked tiles at Y=0."""
    from mpl_toolkits.mplot3d.art3d import Poly3DCollection

    length = data.length
    width = data.width
    z_min, z_max = -NT_MAX_RAD - 0.5, width + NT_MAX_RAD - 0.5
    x_min, x_max = -NT_MAX_RAD - 0.5, length + NT_MAX_RAD - 0.5

    # Faint outer overhang envelope at Y = 0
    envelope_verts = [[
        (x_min, z_min, 0.0),
        (x_max, z_min, 0.0),
        (x_max, z_max, 0.0),
        (x_min, z_max, 0.0),
    ]]
    ax3d.add_collection3d(
        Poly3DCollection(
            envelope_verts,
            facecolors=[(0.11, 0.11, 0.13, 0.45)],
            edgecolors=["#3A3A42"],
            linewidths=0.9,
            linestyles="--",
        )
    )

    disp_map: Dict[Tuple[int, int], Tuple[int, int]] = {}
    for idx, (r, c, clr) in enumerate(data.disp_coords, start=1):
        disp_map[(r, c)] = (idx, clr)
    blocked_set = set(data.blocked_blocks)

    nylium_rgba = (0.11, 0.44, 0.44, 0.88) if data.nylium_type == WARPED else (0.50, 0.13, 0.17, 0.88)
    blocked_rgba = (0.28, 0.28, 0.30, 0.90)
    disp_rgba = (0.95, 0.72, 0.18, 0.96)
    cleared_rgba = (0.00, 0.82, 0.64, 0.96)

    tile_verts = []
    tile_faces = []
    tile_edges = []
    for r in range(length):
        for c in range(width):
            quad = [
                (r - 0.48, c - 0.48, 0.05),
                (r + 0.48, c - 0.48, 0.05),
                (r + 0.48, c + 0.48, 0.05),
                (r - 0.48, c + 0.48, 0.05),
            ]
            tile_verts.append(quad)
            if (r, c) in disp_map:
                _, clr = disp_map[(r, c)]
                tile_faces.append(cleared_rgba if clr == CLEARED else disp_rgba)
                tile_edges.append("#FFFFFF")
            elif (r, c) in blocked_set:
                tile_faces.append(blocked_rgba)
                tile_edges.append("#66666E")
            else:
                tile_faces.append(nylium_rgba)
                tile_edges.append("#222226")

    if tile_verts:
        ax3d.add_collection3d(
            Poly3DCollection(tile_verts, facecolors=tile_faces, edgecolors=tile_edges, linewidths=0.7)
        )

    for r, c in blocked_set:
        if 0 <= r < length and 0 <= c < width:
            ax3d.text(r, c, 0.25, "x", color="#B0B0B8", fontsize=8, ha="center", va="center", weight="bold")
    for idx, (r, c, clr) in enumerate(data.disp_coords, start=1):
        ax3d.text(r, c, 0.36, str(idx), color="#0B0B0C", fontsize=8, ha="center", va="center", weight="bold")


def _draw_3d_slices(
    ax3d,
    grid_3d: np.ndarray,
    data: HeatmapPreviewData,
    cmap,
    norm,
    active_slice_ix: Optional[int],
    hide_empty_air: bool,
) -> None:
    """Render stacked vertical X-slices above the Nylium base in 3D space."""
    from mpl_toolkits.mplot3d.art3d import Poly3DCollection

    hf_len, hf_wid, n_ht = grid_3d.shape
    vmax = float(np.max(grid_3d))
    threshold = max(1e-5, vmax * 0.008) if vmax > 0.0 else 1.0

    # Render back-to-front or depth-sorted quads across all active vertical X-slices.
    quad_verts = []
    quad_faces = []
    quad_edges = []

    frame_verts = []
    frame_edges = []
    frame_widths = []

    for ix in range(hf_len):
        x_val = float(ix - NT_MAX_RAD)
        is_highlighted = active_slice_ix is not None and ix == active_slice_ix
        if active_slice_ix is None:
            base_alpha_min, base_alpha_max = 0.28, 0.94
            edge_alpha = 0.16
        elif is_highlighted:
            base_alpha_min, base_alpha_max = 0.48, 0.98
            edge_alpha = 0.42
        else:
            base_alpha_min, base_alpha_max = 0.07, 0.19
            edge_alpha = 0.04

        slice_zy = grid_3d[ix]  # (hf_wid, NT_MAX_HT)
        if hide_empty_air:
            mask = slice_zy >= threshold if vmax > 0.0 else np.zeros_like(slice_zy, dtype=bool)
        else:
            mask = np.ones_like(slice_zy, dtype=bool)

        iz_idx, iy_idx = np.nonzero(mask)
        if len(iz_idx) > 0:
            vals = slice_zy[iz_idx, iy_idx]
            norm_vals = np.clip(norm(vals), 0.0, 1.0)
            rgba = cmap(norm_vals)
            if hide_empty_air:
                rgba[:, 3] = base_alpha_min + (base_alpha_max - base_alpha_min) * (norm_vals ** 0.72)
            else:
                rgba[:, 3] = np.where(
                    vals >= threshold,
                    base_alpha_min + (base_alpha_max - base_alpha_min) * (norm_vals ** 0.72),
                    0.06 if (active_slice_ix is None or is_highlighted) else 0.02,
                )

            z0 = iz_idx.astype(np.float64) - NT_MAX_RAD - 0.48
            z1 = z0 + 0.96
            y0 = iy_idx.astype(np.float64) + 0.52
            y1 = y0 + 0.96
            xs = np.full_like(z0, x_val)

            verts = np.stack(
                [
                    np.column_stack([xs, z0, y0]),
                    np.column_stack([xs, z1, y0]),
                    np.column_stack([xs, z1, y1]),
                    np.column_stack([xs, z0, y1]),
                ],
                axis=1,
            )
            quad_verts.extend(verts)
            quad_faces.extend(rgba)
            edge_col = (1.0, 1.0, 1.0, edge_alpha) if is_highlighted else (0.16, 0.16, 0.20, edge_alpha)
            quad_edges.extend([edge_col] * len(verts))

        # Draw crisp perimeter frame around each slice plane (and brighter frame on highlighted slice)
        z_lo = -NT_MAX_RAD - 0.5
        z_hi = data.width + NT_MAX_RAD - 0.5
        y_lo = 0.5
        y_hi = float(n_ht) + 0.5
        frame_verts.append(
            [
                (x_val, z_lo, y_lo),
                (x_val, z_hi, y_lo),
                (x_val, z_hi, y_hi),
                (x_val, z_lo, y_hi),
            ]
        )
        if is_highlighted:
            frame_edges.append("#FFD166")
            frame_widths.append(1.8)
        else:
            frame_edges.append((0.35, 0.35, 0.42, 0.22 if active_slice_ix is None else 0.10))
            frame_widths.append(0.7)

    if quad_verts:
        poly = Poly3DCollection(
            quad_verts,
            facecolors=quad_faces,
            edgecolors=quad_edges,
            linewidths=0.35,
            zsort="average",
        )
        ax3d.add_collection3d(poly)

    if frame_verts:
        ax3d.add_collection3d(
            Poly3DCollection(
                frame_verts,
                facecolors=[(0.0, 0.0, 0.0, 0.0)] * len(frame_verts),
                edgecolors=frame_edges,
                linewidths=frame_widths,
            )
        )


def build_heatmap_preview_figure(
    data: HeatmapPreviewData,
    block_mode: int = BLOCK_MODE_WART,
    active_slice_ix: Optional[int] = None,
    hide_empty_air: bool = True,
    elev: float = 24.0,
    azim: float = -48.0,
    fig=None,
):
    """Populate and return a multi-panel matplotlib Figure previewing the 3D/2D heatmap."""
    from matplotlib import gridspec, ticker
    from matplotlib.colors import Normalize
    from matplotlib.figure import Figure
    from matplotlib.patches import Rectangle

    if fig is None:
        fig = Figure(figsize=(12.2, 7.2), dpi=100, facecolor=_PLOT_BG)
    else:
        fig.clear()
        fig.set_facecolor(_PLOT_BG)

    grid_3d = data.hf_grids[int(block_mode)]
    hf_len, hf_wid, n_ht = grid_3d.shape
    cmap = _build_stemlight_cmap()

    cell_max = float(np.max(grid_3d))
    total_raw = float(np.sum(grid_3d))
    norm_3d = Normalize(vmin=0.0, vmax=max(cell_max, 1e-6))

    # Determine which X-slice to feature in the right-hand Cross-Section panel
    if active_slice_ix is not None and 0 <= active_slice_ix < hf_len:
        inspect_ix = int(active_slice_ix)
        slice_subtitle = f"Selected Slice X = {inspect_ix - NT_MAX_RAD}"
    elif cell_max > 0.0:
        peak_flat = int(np.argmax(grid_3d))
        inspect_ix = int(np.unravel_index(peak_flat, grid_3d.shape)[0])
        slice_subtitle = f"Peak Slice X = {inspect_ix - NT_MAX_RAD}"
    else:
        inspect_ix = NT_MAX_RAD + max(0, data.length // 2)
        slice_subtitle = f"Centre Slice X = {inspect_ix - NT_MAX_RAD}"

    gs = gridspec.GridSpec(
        3,
        2,
        figure=fig,
        width_ratios=[1.46, 1.0],
        height_ratios=[1.05, 1.02, 0.78],
        left=0.025,
        right=0.965,
        top=0.86,
        bottom=0.115,
        wspace=0.20,
        hspace=0.52,
    )

    # 1) Left: 3D Volumetric Sliced Heatmap
    ax3d = fig.add_subplot(gs[:, 0], projection="3d")
    ax3d.set_facecolor(_PLOT_BG)
    for axis in (ax3d.xaxis, ax3d.yaxis, ax3d.zaxis):
        axis.set_pane_color((0.10, 0.10, 0.12, 1.0))
        axis._axinfo["grid"]["color"] = (0.24, 0.24, 0.29, 0.65)
        axis._axinfo["grid"]["linewidth"] = 0.6

    _draw_platform_floor(ax3d, data)
    _draw_3d_slices(
        ax3d,
        grid_3d,
        data,
        cmap=cmap,
        norm=norm_3d,
        active_slice_ix=active_slice_ix,
        hide_empty_air=hide_empty_air,
    )

    x_lo, x_hi = -NT_MAX_RAD - 0.7, data.length + NT_MAX_RAD - 0.3
    z_lo, z_hi = -NT_MAX_RAD - 0.7, data.width + NT_MAX_RAD - 0.3
    ax3d.set_xlim(x_lo, x_hi)
    ax3d.set_ylim(z_lo, z_hi)
    ax3d.set_zlim(0.0, float(n_ht) + 0.8)
    ax3d.set_box_aspect((max(hf_len * 1.25, 9.0), float(hf_wid), 13.5))
    ax3d.view_init(elev=elev, azim=azim)

    x_ticks = np.arange(-NT_MAX_RAD, data.length + NT_MAX_RAD, 2 if hf_len > 10 else 1)
    z_ticks = np.arange(-NT_MAX_RAD, data.width + NT_MAX_RAD, 2 if hf_wid > 10 else 1)
    ax3d.set_xticks(x_ticks)
    ax3d.set_yticks(z_ticks)
    ax3d.set_zticks([1, 5, 10, 15, 20, 25, 27])
    ax3d.tick_params(colors=_AXIS_FG, labelsize=8, pad=2)
    ax3d.set_xlabel("X Slice Offset (Length)", color=_AXIS_FG, fontsize=9, labelpad=6)
    ax3d.set_ylabel("Z Offset (Width)", color=_AXIS_FG, fontsize=9, labelpad=6)
    ax3d.set_zlabel("Height Y (1-27)", color=_AXIS_FG, fontsize=9, labelpad=4)
    block_label = BLOCK_MODE_LABELS.get(int(block_mode), "Blocks")
    ax3d.set_title(
        f"3D Sliced Heatmap ({block_label})  •  Drag to Rotate",
        color="#F4F4F5",
        fontsize=11,
        fontweight="bold",
        pad=10,
    )

    if len(data.disp_coords) == 0 or cell_max <= 0.0:
        ax3d.text2D(
            0.5,
            0.52,
            "No active dispensers placed\nClick the grid to place dispensers",
            transform=ax3d.transAxes,
            ha="center",
            va="center",
            fontsize=11,
            color="#D4D4D8",
            bbox=dict(boxstyle="round,pad=0.5", facecolor="#222226", edgecolor="#44444C", alpha=0.92),
        )

    # Shared colorbar beneath/beside 3D panel for per-block cell %
    import matplotlib.cm as cm

    sm = cm.ScalarMappable(cmap=cmap, norm=norm_3d)
    sm.set_array([])
    cbar_ax = fig.add_axes([0.055, 0.088, 0.44, 0.020])
    cbar = fig.colorbar(sm, cax=cbar_ax, orientation="horizontal")
    cbar.outline.set_edgecolor("#44444C")
    cbar.ax.tick_params(colors=_AXIS_FG, labelsize=8)
    cbar.ax.xaxis.set_major_formatter(ticker.FuncFormatter(lambda v, _: f"{v * 100:.1f}%"))
    cbar.set_label("Cell Block Chance per Activation", color=_AXIS_FG, fontsize=8.5, labelpad=3)

    # 2) Top-Right: Top-Down Column Totals (X x Z, matching the Editor grid orientation)
    ax_top = fig.add_subplot(gs[0, 1])
    ax_top.set_facecolor(_PANEL_BG)
    footprint = np.sum(grid_3d, axis=2)  # (hf_len, hf_wid) -> rows=X, cols=Z
    fp_max = float(np.max(footprint))
    norm_fp = Normalize(vmin=0.0, vmax=max(fp_max, 1e-6))
    ax_top.imshow(
        footprint,
        origin="upper",
        cmap=cmap,
        norm=norm_fp,
        aspect="equal",
        extent=[-NT_MAX_RAD - 0.5, data.width + NT_MAX_RAD - 0.5, data.length + NT_MAX_RAD - 0.5, -NT_MAX_RAD - 0.5],
        interpolation="nearest",
    )

    # Subtle block gridlines + Nylium platform outline
    for x_line in np.arange(-NT_MAX_RAD - 0.5, data.length + NT_MAX_RAD + 0.5, 1.0):
        ax_top.axhline(x_line, color=_GRID_EDGE, linewidth=0.45, alpha=0.55)
    for z_line in np.arange(-NT_MAX_RAD - 0.5, data.width + NT_MAX_RAD + 0.5, 1.0):
        ax_top.axvline(z_line, color=_GRID_EDGE, linewidth=0.45, alpha=0.55)

    nylium_edge = "#2DD4BF" if data.nylium_type == WARPED else "#F87171"
    ax_top.add_patch(
        Rectangle(
            (-0.5, -0.5),
            data.width,
            data.length,
            fill=False,
            edgecolor=nylium_edge,
            linewidth=2.0,
            linestyle="--",
            zorder=4,
        )
    )

    # Highlight currently inspected X-slice row
    inspect_x_off = inspect_ix - NT_MAX_RAD
    ax_top.add_patch(
        Rectangle(
            (-NT_MAX_RAD - 0.5, inspect_x_off - 0.5),
            hf_wid,
            1.0,
            fill=False,
            edgecolor="#FFD166",
            linewidth=1.7,
            zorder=5,
        )
    )

    # Blocked blocks & Dispenser markers in exact editor coordinates
    for r, c in data.blocked_blocks:
        ax_top.plot(c, r, marker="x", markersize=7, markeredgewidth=1.8, color="#D4D4D8", zorder=6)
    for idx, (r, c, clr) in enumerate(data.disp_coords, start=1):
        fill_col = "#00E5B0" if clr == CLEARED else "#FFD166"
        ax_top.scatter(
            [c],
            [r],
            s=110 if hf_len <= 13 else 70,
            c=fill_col,
            edgecolors="#111111",
            linewidths=1.2,
            zorder=7,
        )
        ax_top.text(c, r, str(idx), color="#111111", fontsize=7.5, fontweight="bold", ha="center", va="center", zorder=8)

    # Compact numeric totals on peak/high footprint cells away from crowded labels
    if hf_len * hf_wid <= 200 and fp_max > 0.0:
        disp_coords_set = {(r, c) for r, c, _ in data.disp_coords}
        num_fs = 5.8 if hf_len > 9 or hf_wid > 9 else 6.5
        for ix in range(hf_len):
            for iz in range(hf_wid):
                val = float(footprint[ix, iz])
                rx, cz = ix - NT_MAX_RAD, iz - NT_MAX_RAD
                if val >= fp_max * 0.48 and (rx, cz) not in disp_coords_set:
                    ax_top.text(
                        cz,
                        rx,
                        f"{val:.1f}" if val >= 1.0 else f".{int(round(val * 100)):02d}",
                        color="#FFFFFF",
                        fontsize=num_fs,
                        ha="center",
                        va="center",
                        alpha=0.88,
                        zorder=6,
                    )

    ax_top.set_title(
        f"Top-Down Column Yield  •  Max Col: {fp_max:.2f}",
        color="#F4F4F5",
        fontsize=9.2,
        fontweight="bold",
        pad=6,
    )
    ax_top.set_xlabel("Width Z (Platform 0..W-1)", color=_AXIS_FG, fontsize=8.5)
    ax_top.set_ylabel("Length X", color=_AXIS_FG, fontsize=8.5)
    ax_top.tick_params(colors=_AXIS_FG, labelsize=8)
    for spine in ax_top.spines.values():
        spine.set_edgecolor("#3F3F46")

    # 3) Middle-Right: Selected X-Slice Vertical Cross-Section (Z x Y)
    ax_slice = fig.add_subplot(gs[1, 1])
    ax_slice.set_facecolor(_PANEL_BG)
    slice_grid = grid_3d[inspect_ix, :, :].T  # (27, hf_wid)
    ax_slice.imshow(
        slice_grid,
        origin="lower",
        cmap=cmap,
        norm=norm_3d,
        aspect="auto",
        extent=[-NT_MAX_RAD - 0.5, data.width + NT_MAX_RAD - 0.5, 0.5, float(n_ht) + 0.5],
        interpolation="nearest",
    )
    ax_slice.plot([-0.5, data.width - 0.5], [0.65, 0.65], color=nylium_edge, linewidth=3.2, solid_capstyle="butt")
    for idx, (r, c, clr) in enumerate(data.disp_coords, start=1):
        if r == inspect_x_off:
            ax_slice.scatter(
                [c],
                [1.15],
                marker="^",
                s=60,
                color="#00E5B0" if clr == CLEARED else "#FFD166",
                edgecolors="#111111",
                linewidths=0.9,
                zorder=6,
            )

    slice_max = float(np.max(slice_grid))
    if slice_max > 0.0:
        py_idx, pz_idx = np.unravel_index(int(np.argmax(slice_grid)), slice_grid.shape)
        pz_off = pz_idx - NT_MAX_RAD
        py_val = py_idx + 1
        ax_slice.scatter([pz_off], [py_val], s=55, facecolors="none", edgecolors="#FFD166", linewidths=1.5, zorder=7)
        x_txt_offset = -1.6 if pz_off > data.width * 0.4 else 1.4
        ax_slice.annotate(
            f"{slice_max * 100:.1f}%",
            xy=(pz_off, py_val),
            xytext=(pz_off + x_txt_offset, min(n_ht - 1.5, py_val + 2.5)),
            color="#FFD166",
            fontsize=8,
            fontweight="bold",
            ha="center",
            arrowprops=dict(arrowstyle="->", color="#FFD166", lw=1.0),
            zorder=8,
        )

    ax_slice.set_ylim(0.5, float(n_ht) + 0.5)
    ax_slice.set_yticks([1, 5, 10, 15, 20, 25, 27])
    ax_slice.set_title(
        f"{slice_subtitle} (Z × Y)  •  Sum: {float(np.sum(slice_grid)):.2f}",
        color="#F4F4F5",
        fontsize=9.2,
        fontweight="bold",
        pad=6,
    )
    ax_slice.set_xlabel("Width Z (Platform 0..W-1)", color=_AXIS_FG, fontsize=8.5)
    ax_slice.set_ylabel("Height Y", color=_AXIS_FG, fontsize=8.5)
    ax_slice.tick_params(colors=_AXIS_FG, labelsize=8)
    for spine in ax_slice.spines.values():
        spine.set_edgecolor("#FFD166" if active_slice_ix is not None else "#3F3F46")

    # 4) Bottom-Right: Expected Yield by Height Layer Y=1..27
    ax_prof = fig.add_subplot(gs[2, 1])
    ax_prof.set_facecolor(_PANEL_BG)
    y_levels = np.arange(1, n_ht + 1)
    y_totals = np.sum(grid_3d, axis=(0, 1))
    y_peak = float(np.max(y_totals))
    if y_peak > 0.0:
        bar_cols = cmap(np.clip(y_totals / y_peak, 0.08, 1.0))
    else:
        bar_cols = ["#2E3440"] * n_ht
    ax_prof.bar(y_levels, y_totals, color=bar_cols, edgecolor="#141416", linewidth=0.5, width=0.84)
    ax_prof.grid(axis="y", color="#2E2E36", linewidth=0.6, linestyle="--", alpha=0.8)
    ax_prof.set_xlim(0.3, n_ht + 0.7)
    ax_prof.set_xticks([1, 4, 7, 10, 13, 16, 19, 22, 25, 27])
    best_y_txt = f"Peak Y={int(np.argmax(y_totals)) + 1} ({y_peak:.2f})" if y_peak > 0.0 else "No yield"
    ax_prof.set_title(
        f"Height Profile Y (1-27)  •  {best_y_txt}",
        color="#F4F4F5",
        fontsize=9.2,
        fontweight="bold",
        pad=5,
    )
    ax_prof.set_xlabel("Height Y Above Nylium", color=_AXIS_FG, fontsize=8.5)
    ax_prof.set_ylabel("Blocks", color=_AXIS_FG, fontsize=8.5)
    ax_prof.tick_params(colors=_AXIS_FG, labelsize=8)
    for spine in ax_prof.spines.values():
        spine.set_edgecolor("#3F3F46")

    # Overall figure header
    nylium_word = "Warped" if data.nylium_type == WARPED else "Crimson"
    eff_pct = int(round(data.blast_chamber_effic * 100.0))
    if int(block_mode) == BLOCK_MODE_WART and abs(data.blast_chamber_effic - 1.0) > 1e-6:
        yield_str = f"Generated: {total_raw:.2f}  ({total_raw * data.blast_chamber_effic:.2f} @ {eff_pct}% Blast Eff.)"
    else:
        yield_str = f"Expected Total: {total_raw:.2f} / run"
    fallback_note = " [Kirkwood approx]" if data.eval_solver_fallback else ""
    fig.suptitle(
        f"Huge Fungus {block_label} Heatmap Preview",
        color="#FFFFFF",
        fontsize=13.5,
        fontweight="bold",
        y=0.965,
    )
    fig.text(
        0.5,
        0.922,
        (
            f"{data.length}x{data.width} {nylium_word} Platform  •  "
            f"{len(data.disp_coords)} Dispenser(s)  •  {data.cycles} Cycle(s)  •  "
            f"Model: {data.solver_name}{fallback_note}  •  {yield_str}  •  Peak Cell: {cell_max * 100:.1f}%"
        ),
        color="#A1A1AA",
        fontsize=9.5,
        ha="center",
        va="center",
    )
    return fig


def open_heatmap_preview(
    parent_window: tk.Misc,
    layout,
    ui_scale: float = 1.0,
    on_export_excel: Optional[Callable[[], Any]] = None,
) -> tk.Toplevel:
    """Open an interactive matplotlib heatmap preview window for the current layout."""
    from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
    from matplotlib.figure import Figure

    data = compute_heatmap_preview_data(layout)
    scale = max(0.85, float(ui_scale))

    def _pad(px: int) -> int:
        return max(1, int(round(px * scale)))

    def _font(size: int, bold: bool = False) -> Tuple[str, int] | Tuple[str, int, str]:
        sz = max(8, int(round(size * scale)))
        return ("Segoe UI", sz, "bold") if bold else ("Segoe UI", sz)

    win = tk.Toplevel(parent_window)
    try:
        win.withdraw()
    except Exception:
        pass
    set_title_and_icon(win, "Huge Fungus Heatmap Preview", skip_prg_name=True)
    win.configure(bg=colours.bg)

    # Track interactive preview state
    hf_len = data.hf_grids.shape[1]
    state: Dict[str, Any] = {
        "block_mode": BLOCK_MODE_WART,
        "active_slice_ix": None,  # None = show all slices
        "hide_empty_air": True,
        "elev": 24.0,
        "azim": -48.0,
        "ax3d": None,
        "_updating_slider": False,
    }

    # --- Top interactive toolbar ---
    controls = tk.Frame(
        win,
        bg=_CARD_BG,
        highlightbackground=_CARD_BORDER,
        highlightthickness=1,
        padx=_pad(10),
        pady=_pad(7),
    )
    controls.pack(fill=tk.X, padx=_pad(10), pady=(_pad(10), _pad(6)))

    row1 = tk.Frame(controls, bg=_CARD_BG)
    row1.pack(fill=tk.X)

    tk.Label(row1, text="Block:", bg=_CARD_BG, fg=colours.fg, font=_font(9, True)).pack(side=tk.LEFT, padx=(0, _pad(6)))
    block_buttons: Dict[int, tk.Button] = {}

    def _refresh_toolbar_styles():
        cur_mode = state["block_mode"]
        for mode, btn in block_buttons.items():
            active = mode == cur_mode
            btn.configure(
                bg=colours.aqua_green if active else colours.bg_widget,
                fg=_BTN_DARK_FG if active else colours.fg,
                relief=tk.SUNKEN if active else tk.RAISED,
            )
        is_all = state["active_slice_ix"] is None
        all_slices_btn.configure(
            bg=colours.aqua_green if is_all else colours.bg_widget,
            fg=_BTN_DARK_FG if is_all else colours.fg,
            relief=tk.SUNKEN if is_all else tk.RAISED,
        )
        if is_all:
            slice_label_var.set("All X Slices")
        else:
            x_off = int(state["active_slice_ix"]) - NT_MAX_RAD
            inside = " (Platform)" if 0 <= x_off < data.length else " (Overhang)"
            slice_label_var.set(f"X = {x_off}{inside}")

    fig = Figure(figsize=(12.2, 7.2), dpi=100, facecolor=_PLOT_BG)
    plot_frame = tk.Frame(
        win,
        bg=_PLOT_BG,
        highlightbackground=_CARD_BORDER,
        highlightthickness=1,
    )
    plot_frame.pack(fill=tk.BOTH, expand=True, padx=_pad(10), pady=(0, _pad(8)))

    canvas = FigureCanvasTkAgg(fig, master=plot_frame)
    canvas_widget = canvas.get_tk_widget()
    canvas_widget.configure(bg=_PLOT_BG, highlightthickness=0)
    canvas_widget.pack(fill=tk.BOTH, expand=True)

    def _sync_camera_from_axes():
        ax3d = state.get("ax3d")
        if ax3d is not None:
            try:
                state["elev"] = float(ax3d.elev)
                state["azim"] = float(ax3d.azim)
            except Exception:
                pass

    def _redraw(preserve_camera: bool = True):
        if preserve_camera:
            _sync_camera_from_axes()
        build_heatmap_preview_figure(
            data=data,
            block_mode=state["block_mode"],
            active_slice_ix=state["active_slice_ix"],
            hide_empty_air=bool(hide_air_var.get()),
            elev=float(state["elev"]),
            azim=float(state["azim"]),
            fig=fig,
        )
        state["ax3d"] = fig.axes[0] if fig.axes else None
        _refresh_toolbar_styles()
        canvas.draw_idle()

    def _select_block(mode: int):
        if state["block_mode"] != mode:
            state["block_mode"] = mode
            _redraw(preserve_camera=True)

    for mode in BLOCK_MODE_ORDER:
        btn = tk.Button(
            row1,
            text=BLOCK_MODE_LABELS[mode],
            command=lambda m=mode: _select_block(m),
            font=_font(9, True),
            padx=_pad(9),
            pady=_pad(3),
            bd=1,
            highlightthickness=0,
            cursor="hand2",
        )
        btn.pack(side=tk.LEFT, padx=(0, _pad(4)))
        block_buttons[mode] = btn

    # Right-side action buttons on Row 1
    def _save_png():
        _sync_camera_from_axes()
        default_name = f"heatmap_{BLOCK_MODE_LABELS[state['block_mode']].lower().replace(' ', '_')}_{data.length}x{data.width}.png"
        out_path = filedialog.asksaveasfilename(
            title="Save Heatmap Preview Image",
            initialfile=default_name,
            defaultextension=".png",
            filetypes=(
                ("PNG Image", "*.png"),
                ("PDF Document", "*.pdf"),
                ("SVG Vector", "*.svg"),
                ("All files", "*.*"),
            ),
            parent=win,
        )
        if not out_path:
            return
        try:
            fig.savefig(out_path, dpi=220, facecolor=fig.get_facecolor(), edgecolor="none")
            messagebox.showinfo("Saved", f"Heatmap preview saved to:\n{out_path}", parent=win)
        except Exception as err:
            messagebox.showerror("Save Error", f"Could not save preview image:\n{err}", parent=win)

    tk.Button(
        row1,
        text="Close",
        command=win.destroy,
        bg=colours.bg_widget,
        fg=colours.fg,
        activebackground="#444446",
        activeforeground=colours.fg,
        font=_font(9, True),
        padx=_pad(10),
        pady=_pad(3),
        bd=1,
        highlightthickness=0,
        cursor="hand2",
    ).pack(side=tk.RIGHT)

    if callable(on_export_excel):
        tk.Button(
            row1,
            text="Export Excel...",
            command=on_export_excel,
            bg=colours.bg_widget,
            fg=colours.fg,
            activebackground="#444446",
            activeforeground=colours.fg,
            font=_font(9, True),
            padx=_pad(9),
            pady=_pad(3),
            bd=1,
            highlightthickness=0,
            cursor="hand2",
        ).pack(side=tk.RIGHT, padx=(0, _pad(6)))

    tk.Button(
        row1,
        text="Save Image...",
        command=_save_png,
        bg=colours.aqua_green,
        fg=_BTN_DARK_FG,
        activebackground="#009574",
        activeforeground=_BTN_DARK_FG,
        font=_font(9, True),
        padx=_pad(10),
        pady=_pad(3),
        bd=1,
        highlightthickness=0,
        cursor="hand2",
    ).pack(side=tk.RIGHT, padx=(0, _pad(6)))

    # --- Row 2: Slice Inspector + Camera Presets + Hide Empty Air ---
    row2 = tk.Frame(controls, bg=_CARD_BG)
    row2.pack(fill=tk.X, pady=(_pad(6), 0))

    tk.Label(row2, text="3D Slice:", bg=_CARD_BG, fg=colours.fg, font=_font(9, True)).pack(side=tk.LEFT, padx=(0, _pad(6)))

    def _show_all_slices():
        if state["active_slice_ix"] is not None:
            state["active_slice_ix"] = None
            _redraw(preserve_camera=True)

    all_slices_btn = tk.Button(
        row2,
        text="All",
        command=_show_all_slices,
        font=_font(9, True),
        padx=_pad(8),
        pady=_pad(2),
        bd=1,
        highlightthickness=0,
        cursor="hand2",
    )
    all_slices_btn.pack(side=tk.LEFT, padx=(0, _pad(6)))

    slice_slider_var = tk.IntVar(value=NT_MAX_RAD + max(0, data.length // 2))
    slice_label_var = tk.StringVar(value="All X Slices")

    def _on_slice_slider(val_str: str):
        if state["_updating_slider"]:
            return
        ix = max(0, min(hf_len - 1, int(float(val_str))))
        if state["active_slice_ix"] != ix:
            state["active_slice_ix"] = ix
            _redraw(preserve_camera=True)

    slice_scale = tk.Scale(
        row2,
        from_=0,
        to=max(0, hf_len - 1),
        orient=tk.HORIZONTAL,
        variable=slice_slider_var,
        command=_on_slice_slider,
        showvalue=False,
        length=int(round(170 * scale)),
        troughcolor="#121212",
        bg="#555553",
        fg=colours.fg,
        activebackground=colours.warped,
        relief=tk.RAISED,
        sliderrelief=tk.RAISED,
        sliderlength=18,
        width=11,
        bd=1,
        highlightthickness=0,
        cursor="hand2",
    )
    slice_scale.pack(side=tk.LEFT, padx=(0, _pad(6)))

    tk.Label(
        row2,
        textvariable=slice_label_var,
        bg=_CARD_BG,
        fg="#FFD166",
        font=_font(9, True),
        width=17,
        anchor="w",
    ).pack(side=tk.LEFT, padx=(0, _pad(10)))

    hide_air_var = tk.BooleanVar(value=True)
    tk.Checkbutton(
        row2,
        text="Hide Empty Air (<0.8%)",
        variable=hide_air_var,
        command=lambda: _redraw(preserve_camera=True),
        bg=_CARD_BG,
        fg=colours.fg,
        selectcolor=colours.bg_widget,
        activebackground=_CARD_BG,
        activeforeground=colours.fg,
        font=_font(9),
        highlightthickness=0,
        cursor="hand2",
    ).pack(side=tk.LEFT, padx=(0, _pad(10)))

    def _set_camera(preset_name: str):
        elev, azim = CAMERA_PRESETS[preset_name]
        state["elev"] = elev
        state["azim"] = azim
        _redraw(preserve_camera=False)

    for preset_name in reversed(list(CAMERA_PRESETS.keys())):
        tk.Button(
            row2,
            text=preset_name,
            command=lambda p=preset_name: _set_camera(p),
            bg=colours.bg_widget,
            fg=colours.fg,
            activebackground="#444446",
            activeforeground=colours.fg,
            font=_font(8),
            padx=_pad(7),
            pady=_pad(2),
            bd=1,
            highlightthickness=0,
            cursor="hand2",
        ).pack(side=tk.RIGHT, padx=(_pad(4), 0))

    tk.Label(row2, text="3D View:", bg=_CARD_BG, fg=_MUTED_FG, font=_font(9)).pack(side=tk.RIGHT, padx=(_pad(6), _pad(2)))

    _redraw(preserve_camera=False)

    # Expose helpers for inspection & automated tests
    win._preview_data = data
    win._preview_figure = fig
    win._preview_canvas = canvas
    win._preview_state = state
    win._select_block = _select_block
    win._set_camera = _set_camera

    try:
        win.bind("<Escape>", lambda _e: win.destroy(), add="+")
    except Exception:
        pass

    try:
        win.update_idletasks()
        sw = win.winfo_screenwidth()
        sh = win.winfo_screenheight()
        if isinstance(sw, (int, float)) and isinstance(sh, (int, float)) and sw > 0 and sh > 0:
            target_w = min(int(round(1220 * scale)), int(sw * 0.92))
            target_h = min(int(round(780 * scale)), int(sh * 0.90))
            win.geometry(f"{max(760, target_w)}x{max(520, target_h)}")
        place_window_safely(win, parent_window)
        win.deiconify()
        win.lift()
    except Exception:
        pass

    return win
