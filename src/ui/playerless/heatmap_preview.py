"""Interactive matplotlib 3D + 2D huge-fungus heatmap preview dialog."""

from dataclasses import dataclass, replace
import io
import os
import tempfile
import tkinter as tk
from tkinter import filedialog, messagebox
from tkinter import font as tkfont
from types import SimpleNamespace
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

import numpy as np

from src.ui.common import colours
from src.core.constants import (
    BLOCK_TYPES,
    CLEARED,
    NT_MAX_HT,
    NT_MAX_RAD,
    SOLVER_DISPLAY_NAMES,
    SOLVER_EXACT,
    SOLVER_KIRKWOOD,
    WARPED,
)
from src.ui.common.helpers import (
    get_font_scale_factor,
    get_monitor_work_area,
    place_window_safely,
    ToolTip,
    set_title_and_icon,
)
from src.ui.common.clipboard import ClipboardUnavailable, copy_image_to_clipboard
from src.core.settings import outputs_dir
from src.i18n import tr
from src.model.foliage import _cleared_piston_cells, calculate_fungus_distribution
from src.model.heatmaps import compute_custom_heatmap_grids
from src.optimiser.estimates import estimate_solver_compute_info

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

    length = int(layout.size.length)
    width = int(layout.size.width)
    disps = list(getattr(layout, "disp_coords", ())[: int(layout.num_disps)])
    if len(disps) == 0 or int(layout.num_disps) == 0:
        des_fungi_grid = np.zeros((length, width), dtype=np.float64)
    else:
        dist_out = calculate_fungus_distribution(eval_layout)
        des_fungi_grid = np.sum(dist_out.disp_des_fungi_grids, axis=(0, 1))

    hf_grids = compute_custom_heatmap_grids(
        length, width, des_fungi_grid,
        cleared_cells=_cleared_piston_cells(layout),
        overhead_occluded_layers=int(getattr(layout, "overhead_occluded_layers", 0)),
    )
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


def _draw_3d_slices(ax3d, grid_3d: np.ndarray, data: HeatmapPreviewData, cmap, norm, hide_empty_air: bool):
    """Add the stacked vertical X-slices above the Nylium base; colours come from `_slice_colours`.

    Returns the collections and per-quad arrays needed to restyle them when the selected slice changes.
    """
    from mpl_toolkits.mplot3d.art3d import Poly3DCollection

    hf_len, hf_wid, n_ht = grid_3d.shape
    vmax = float(np.max(grid_3d))
    threshold = max(1e-5, vmax * 0.008) if vmax > 0.0 else 1.0

    # Quads across all vertical X-slices, depth sorted by matplotlib.
    quad_verts, quad_ix, quad_vals = [], [], []
    frame_verts = []
    z_lo, z_hi = -NT_MAX_RAD - 0.5, data.width + NT_MAX_RAD - 0.5
    y_lo, y_hi = 0.5, float(n_ht) + 0.5

    for ix in range(hf_len):
        x_val = float(ix - NT_MAX_RAD)
        slice_zy = grid_3d[ix]  # (hf_wid, NT_MAX_HT)
        if hide_empty_air:
            mask = slice_zy >= threshold if vmax > 0.0 else np.zeros_like(slice_zy, dtype=bool)
        else:
            mask = np.ones_like(slice_zy, dtype=bool)

        iz_idx, iy_idx = np.nonzero(mask)
        if len(iz_idx) > 0:
            z0 = iz_idx.astype(np.float64) - NT_MAX_RAD - 0.48
            z1 = z0 + 0.96
            y0 = iy_idx.astype(np.float64) + 0.52
            y1 = y0 + 0.96
            xs = np.full_like(z0, x_val)

            quad_verts.extend(np.stack(
                [
                    np.column_stack([xs, z0, y0]),
                    np.column_stack([xs, z1, y0]),
                    np.column_stack([xs, z1, y1]),
                    np.column_stack([xs, z0, y1]),
                ],
                axis=1,
            ))
            quad_vals.extend(slice_zy[iz_idx, iy_idx])
            quad_ix.extend([ix] * len(iz_idx))

        # Perimeter frame around each slice plane
        frame_verts.append(
            [
                (x_val, z_lo, y_lo),
                (x_val, z_hi, y_lo),
                (x_val, z_hi, y_hi),
                (x_val, z_lo, y_hi),
            ]
        )

    vals = np.asarray(quad_vals, dtype=np.float64)
    norm_vals = np.clip(np.asarray(norm(vals), dtype=np.float64), 0.0, 1.0)
    quads = SimpleNamespace(
        verts=np.asarray(quad_verts, dtype=np.float64).reshape(-1, 4, 3),
        ix=np.asarray(quad_ix, dtype=np.int64),
        rgba=np.asarray(cmap(norm_vals), dtype=np.float64).reshape(-1, 4),
        weight=norm_vals ** 0.72,
        above=vals >= threshold,
        hide_empty_air=hide_empty_air,
        frames=frame_verts,
        poly=None,
    )

    def _collection(verts, **kwargs):
        coll = Poly3DCollection(verts, **kwargs)
        ax3d.add_collection3d(coll)
        return coll

    clear = (0.0, 0.0, 0.0, 0.0)
    if quad_verts:
        quads.poly = _collection(quads.verts, linewidths=0.35, zsort="average")
    quads.frame_poly = _collection(frame_verts, facecolors=[clear] * len(frame_verts), linewidths=0.7)
    # Overlay holding only the selected slice, used for the fast preview while the slider is dragged.
    quads.drag_poly = _collection(frame_verts[:1], linewidths=0.35, zsort="average")
    quads.drag_frame = _collection(frame_verts[:1], facecolors=[clear], edgecolors=["#FFD166"], linewidths=1.8)
    quads.drag_poly.set_visible(False)
    quads.drag_frame.set_visible(False)
    return quads


def _slice_colours(quads, active_slice_ix: Optional[int]):
    """Face and edge RGBA of every slice quad for the given selection."""
    count = len(quads.ix)
    highlighted = np.zeros(count, dtype=bool) if active_slice_ix is None else quads.ix == active_slice_ix
    if active_slice_ix is None:
        alpha_min = np.full(count, 0.28)
        alpha_max = np.full(count, 0.94)
        edge_alpha = np.full(count, 0.16)
        faint = np.full(count, 0.06)
    else:
        alpha_min = np.where(highlighted, 0.48, 0.07)
        alpha_max = np.where(highlighted, 0.98, 0.19)
        edge_alpha = np.where(highlighted, 0.42, 0.04)
        faint = np.where(highlighted, 0.06, 0.02)
    faces = quads.rgba.copy()
    alpha = alpha_min + (alpha_max - alpha_min) * quads.weight
    faces[:, 3] = alpha if quads.hide_empty_air else np.where(quads.above, alpha, faint)
    edges = np.empty((count, 4))
    edges[:] = (0.16, 0.16, 0.20, 0.0)
    edges[highlighted] = (1.0, 1.0, 1.0, 0.0)
    edges[:, 3] = edge_alpha
    return faces, edges


def _apply_slice(fig, active_slice_ix: Optional[int]) -> None:
    """Show `active_slice_ix` (None = all slices) on an already built figure without rebuilding it."""
    refs = fig._stemlight
    data, grid_3d, quads = refs.data, refs.grid_3d, refs.quads
    hf_len, _hf_wid, n_ht = grid_3d.shape

    # 3D panel
    if quads.poly is not None:
        faces, edges = _slice_colours(quads, active_slice_ix)
        quads.poly.set_facecolor(faces)
        quads.poly.set_edgecolor(edges)
    idle = (0.35, 0.35, 0.42, 0.22 if active_slice_ix is None else 0.10)
    quads.frame_poly.set_edgecolor(["#FFD166" if i == active_slice_ix else idle for i in range(hf_len)])
    quads.frame_poly.set_linewidth([1.8 if i == active_slice_ix else 0.7 for i in range(hf_len)])

    # Which X-slice to feature in the Cross-Section panel
    if active_slice_ix is not None and 0 <= active_slice_ix < hf_len:
        inspect_ix = int(active_slice_ix)
        slice_subtitle = tr(f"Selected Slice X = {inspect_ix - NT_MAX_RAD}")
    elif refs.cell_max > 0.0:
        inspect_ix = int(np.unravel_index(int(np.argmax(grid_3d)), grid_3d.shape)[0])
        slice_subtitle = tr(f"Peak Slice X = {inspect_ix - NT_MAX_RAD}")
    else:
        inspect_ix = NT_MAX_RAD + max(0, data.length // 2)
        slice_subtitle = tr(f"Centre Slice X = {inspect_ix - NT_MAX_RAD}")
    inspect_x_off = inspect_ix - NT_MAX_RAD

    # Top-down row highlight
    refs.row_rect.set_y(inspect_x_off - 0.5)

    # Cross-section
    ax_slice = refs.ax_slice
    slice_grid = grid_3d[inspect_ix, :, :].T  # (27, hf_wid)
    refs.slice_image.set_data(slice_grid)
    for artist in refs.slice_marks:
        artist.remove()
    marks = refs.slice_marks = []
    for r, c, clr in data.disp_coords:
        if r == inspect_x_off:
            marks.append(ax_slice.scatter(
                [c],
                [1.15],
                marker="^",
                s=60 * refs.marker_scale,
                color="#00E5B0" if clr == CLEARED else "#FFD166",
                edgecolors="#111111",
                linewidths=0.9,
                zorder=6,
            ))

    slice_max = float(np.max(slice_grid))
    if slice_max > 0.0:
        py_idx, pz_idx = np.unravel_index(int(np.argmax(slice_grid)), slice_grid.shape)
        pz_off = pz_idx - NT_MAX_RAD
        py_val = py_idx + 1
        marks.append(ax_slice.scatter(
            [pz_off], [py_val], s=55 * refs.marker_scale, facecolors="none", edgecolors="#FFD166",
            linewidths=1.5, zorder=7,
        ))
        x_txt_offset = -1.6 if pz_off > data.width * 0.4 else 1.4
        marks.append(ax_slice.annotate(
            f"{slice_max * 100:.1f}%",
            xy=(pz_off, py_val),
            xytext=(pz_off + x_txt_offset, min(n_ht - 1.5, py_val + 2.5)),
            color="#FFD166",
            fontsize=8 * refs.font_k,
            fontweight="bold",
            ha="center",
            arrowprops=dict(arrowstyle="->", color="#FFD166", lw=1.0),
            zorder=8,
        ))

    refs.slice_title = tr(f"{slice_subtitle} (Z × Y)  •  Sum: {float(np.sum(slice_grid)):.2f}")
    _fit_text(ax_slice.title, refs.slice_title, refs.slice_title_width, 9.2 * refs.font_k)
    for spine in ax_slice.spines.values():
        spine.set_edgecolor("#FFD166" if active_slice_ix is not None else "#3F3F46")


_CJK_FONT_NAMES = (
    "Microsoft YaHei", "SimHei", "PingFang SC", "Noto Sans CJK SC", "Noto Sans SC", "Source Han Sans SC",
    "WenQuanYi Zen Hei", "WenQuanYi Micro Hei", "Droid Sans Fallback",
)
_CJK_FONT_FILES = (
    r"C:\Windows\Fonts\msyh.ttc", r"C:\Windows\Fonts\simhei.ttf", r"C:\Windows\Fonts\msyh.ttf",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc", "/usr/share/fonts/noto-cjk/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/truetype/droid/DroidSansFallbackFull.ttf", "/System/Library/Fonts/PingFang.ttc",
)
_cjk_font: Optional[str] = None
_cjk_searched = False


def _find_cjk_font() -> Optional[str]:
    """Family name of an installed font with Chinese glyphs (registered with matplotlib if need be), or None."""
    global _cjk_font, _cjk_searched
    if _cjk_searched:
        return _cjk_font
    _cjk_searched = True
    from matplotlib import font_manager

    known = {f.name for f in font_manager.fontManager.ttflist}
    for name in _CJK_FONT_NAMES:
        if name in known:
            _cjk_font = name
            return name
    for path in _CJK_FONT_FILES:
        if os.path.isfile(path):
            try:
                font_manager.fontManager.addfont(path)
                _cjk_font = font_manager.FontProperties(fname=path).get_name()
                return _cjk_font
            except (OSError, RuntimeError, ValueError):
                continue
    return None


def _apply_figure_font() -> None:
    """Chinese needs a CJK font behind matplotlib's default one (which then only fills in what it lacks)."""
    import matplotlib

    from src.i18n import get_language

    families = list(matplotlib.rcParamsDefault["font.family"])
    if str(get_language()).lower().startswith("zh"):
        cjk = _find_cjk_font()
        if cjk:
            families = ["DejaVu Sans", cjk]  # each glyph comes from the first of these that has it
    matplotlib.rcParams["font.family"] = families


def _text_width(text: str, size: float, weight: str = "normal") -> float:
    """Width in points of a single line of figure text."""
    from matplotlib.font_manager import FontProperties
    from matplotlib.textpath import TextToPath

    prop = FontProperties(size=size, weight=weight)
    return TextToPath().get_text_width_height_descent(text, prop, ismath=False)[0]


def _wrap_parts(text: str, max_width: float, size: float, weight: str = "normal") -> str:
    """Break a "a  •  b  •  c" line at its separators so each line fits `max_width` points."""
    lines: List[str] = []
    for part in text.split("  •  "):
        joined = f"{lines[-1]}  •  {part}" if lines else part
        if lines and _text_width(joined, size, weight) <= max_width:
            lines[-1] = joined
        else:
            lines.append(part)
    return "\n".join(lines)


def _fit_text(artist, text: str, max_width: float, size: float) -> int:
    """Set `text` on `artist`, wrapping then shrinking it to fit `max_width` points; returns the line count."""
    weight = artist.get_fontweight()
    wrapped = _wrap_parts(text, max_width, size, weight)
    widest = max(_text_width(line, size, weight) for line in wrapped.split("\n"))
    artist.set_text(wrapped)
    artist.set_fontsize(size * min(1.0, max_width / max(widest, 1.0)))
    return wrapped.count("\n") + 1


def _fit_3d_box(ax3d, box_aspect) -> float:
    """Zoom the (tall) 3D box to fill its axes while leaving a margin for the tick and axis labels.

    Returns that fitting zoom, the baseline the user's own zoom multiplies.
    """
    from mpl_toolkits.mplot3d import proj3d

    limits = (ax3d.get_xlim3d(), ax3d.get_ylim3d(), ax3d.get_zlim3d())
    corners = np.array([(x, y, z) for x in limits[0] for y in limits[1] for z in limits[2]]).T
    view = ax3d.elev, ax3d.azim

    def _zoom_for(elev: float, azim: float) -> float:
        ax3d.elev, ax3d.azim = elev, azim
        ax3d.set_box_aspect(box_aspect, zoom=1.0)
        xs, ys, _ = proj3d.proj_transform(*corners, ax3d.get_proj())
        return min(0.72 * ax3d.viewLim.width / np.ptp(xs), 0.78 * ax3d.viewLim.height / np.ptp(ys))

    try:
        isometric = _zoom_for(*CAMERA_PRESETS["Isometric"])
        # Flatter views may use more of the space, within limits so that rotating away stays inside
        zoom = max(isometric, min(_zoom_for(*view), isometric * 1.25))
    finally:
        ax3d.elev, ax3d.azim = view
    ax3d.set_box_aspect(box_aspect, zoom=zoom)
    return zoom


ZOOM_MIN, ZOOM_MAX, ZOOM_STEP = 1.0, 8.0, 1.25


def set_view_zoom(fig, factor: float) -> float:
    """Zoom the 3D panel to `factor` times the fitted view (1 = the whole platform); returns the factor used.

    Only the projection changes (the axes clip what no longer fits), so this stays as fast as a rotation.
    """
    refs = fig._stemlight
    factor = max(ZOOM_MIN, min(ZOOM_MAX, float(factor)))
    refs.view_zoom = factor
    refs.ax3d.set_box_aspect(refs.box_aspect, zoom=refs.base_zoom * factor)
    _declutter_3d_axes(fig)
    _clip_3d_decorations(refs.ax3d, factor > 1.0)
    return factor


def _clip_3d_decorations(ax3d, clip: bool) -> None:
    """Keep the 3D panes, grid, tick numbers and axis titles inside their panel once the zoomed box outgrows it."""
    for axis in (ax3d.xaxis, ax3d.yaxis, ax3d.zaxis):
        artists = [axis.label, axis.offsetText, axis.pane, axis.line, axis.gridlines]
        for tick in axis.get_major_ticks():
            artists += [tick.label1, tick.tick1line, tick.gridline]
        for artist in artists:
            artist.set_clip_box(ax3d.bbox if clip else None)
            artist.set_clip_on(clip)


def _declutter_3d_axes(fig) -> bool:
    """Fit the 3D tick and axis labels to how long each axis appears from the current camera angle.

    Returns True if any of them changed.
    """
    from mpl_toolkits.mplot3d import proj3d

    refs = fig._stemlight
    ax3d, k = refs.ax3d, refs.font_k
    limits = (ax3d.get_xlim3d(), ax3d.get_ylim3d(), ax3d.get_zlim3d())
    matrix = ax3d.get_proj()
    changed = False
    for i, axis in enumerate((ax3d.xaxis, ax3d.yaxis, ax3d.zaxis)):
        ends = np.array([[lim[0], lim[0]] for lim in limits], dtype=float)
        ends[i] = limits[i]
        xs, ys, _ = proj3d.proj_transform(*ends, matrix)
        length = float(np.hypot(np.ptp(xs), np.ptp(ys))) / ax3d.viewLim.width * refs.side3d  # points
        ticks, label = refs.axis_ticks[i], refs.axis_labels[i]
        fits = int(length / (15.0 * k))
        if fits < 3:  # seen (nearly) end on
            ticks, label = [], ""
        elif len(ticks) > fits:
            ticks = ticks[::-(-len(ticks) // fits)]
        if _text_width(label, 8.5 * k) > length:
            label = label.replace(" (", "\n(")
        if label != axis.label.get_text() or not np.array_equal(ticks, axis.get_majorticklocs()):
            axis.set_ticks(ticks)
            axis.label.set_text(label)
            changed = True
    _clip_3d_decorations(ax3d, refs.view_zoom > 1.0)
    return changed


def _layout_figure(fig) -> None:
    """Place every panel and size its text from the figure's real size, so nothing is clipped or overlaps."""
    from matplotlib import ticker

    refs = getattr(fig, "_stemlight", None)
    if refs is None:
        return
    width, height = (float(v) * 72.0 for v in fig.get_size_inches())  # points
    if width < 50 or height < 50:
        return
    # Text follows the font size preset and shrinks a little in small windows.
    k = refs.font_k = get_font_scale_factor() * max(0.72, min(1.0, height / 500.0, width / 880.0))

    def _place(ax, left, bottom, w, h):
        ax.set_position([left / width, bottom / height, max(w, 1.0) / width, max(h, 1.0) / height])

    # Header
    pad = 6.0
    fig_title, fig_info = refs.header
    top = height - pad
    _fit_text(fig_title, refs.title_text, width - 2 * pad, 13.5 * k)
    fig_title.set_position((0.5, top / height))
    top -= 13.5 * k * 1.35 + 2
    lines = _fit_text(fig_info, refs.info_text, width - 2 * pad, 9.5 * k)
    fig_info.set_position((0.5, top / height))
    top -= lines * 9.5 * k * 1.4 + pad

    # The two 2D arrangements: stacked when there is height for three rows, otherwise two side by side
    stacked = top >= 430 * get_font_scale_factor()
    left_w = width * (0.42 if stacked else 0.38)

    # Colour bar in its own band along the bottom of the left column
    bar_h = 8.0
    bar_bottom = pad + 8.5 * k * 1.5 + 8 * k * 1.4 + 5
    band_top = bar_bottom + bar_h + pad
    bar_w = left_w * 0.84
    _place(refs.cbar.ax, (left_w - bar_w) / 2, bar_bottom, bar_w, bar_h)
    refs.cbar.ax.tick_params(labelsize=8 * k)
    refs.cbar.ax.xaxis.label.set_fontsize(
        8.5 * k * min(1.0, left_w / max(_text_width(refs.cbar.ax.get_xlabel(), 8.5 * k), 1.0))
    )
    refs.cbar.ax.xaxis.set_major_locator(ticker.MaxNLocator(max(2, min(6, int(bar_w / (40 * k))))))

    # 3D panel: title, then the (square) axes filling the space above the colour bar
    ax3d = refs.ax3d
    n_lines = _fit_text(refs.title3d, refs.title3d_text, left_w - 2 * pad, 11 * k)
    title_h = n_lines * 11 * k * 1.35
    refs.title3d.set_position((left_w / 2 / width, top / height))
    area_bottom = band_top + 12 * k
    area_h = top - title_h - area_bottom
    side = max(40.0, min(left_w - 4, area_h))
    _place(ax3d, (left_w - side) / 2, area_bottom + (area_h - side) / 2, side, side)
    for axis in (ax3d.xaxis, ax3d.yaxis, ax3d.zaxis):
        axis.label.set_fontsize(8.5 * k)
    ax3d.tick_params(labelsize=7.5 * k, pad=-1)
    ax3d.xaxis.labelpad = ax3d.yaxis.labelpad = 0
    ax3d.zaxis.labelpad = -1
    refs.side3d = side
    _declutter_3d_axes(fig)
    if refs.empty_note is not None:
        widest = max(_text_width(line, 11 * k) for line in refs.empty_note.get_text().split("\n"))
        refs.empty_note.set_fontsize(11 * k * min(1.0, (left_w - 24 * k) / max(widest, 1.0)))

    # 2D panels
    ml, mb = 32 * k + 6, 26 * k + 6          # room for y labels and x labels
    right_x, right_w = left_w + pad, width - left_w - 2 * pad

    def _panel(ax, title, cell_x, cell_y, cell_w, cell_h):
        inner_w = cell_w - ml - pad
        n = _fit_text(ax.title, title, inner_w + ml * 0.5, 9.2 * k)
        title_h = n * 9.2 * k * 1.3 + 7
        _place(ax, cell_x + ml, cell_y + mb, inner_w, cell_h - mb - title_h)
        ax.tick_params(labelsize=8 * k, pad=1.5)
        ax.xaxis.labelpad = ax.yaxis.labelpad = 1.5
        for label, room in ((ax.xaxis.label, inner_w + ml * 0.5), (ax.yaxis.label, cell_h - mb - title_h + 8)):
            label.set_fontsize(8.5 * k * min(1.0, room / max(_text_width(label.get_text(), 8.5 * k), 1.0)))
        return inner_w, cell_h - mb - title_h

    avail = top - 2
    if stacked:
        h_top, h_slice, h_prof = (avail * r / 2.85 for r in (1.05, 1.02, 0.78))
        cells = (
            (right_x, h_prof + h_slice, right_w, h_top),
            (right_x, h_prof, right_w, h_slice),
            (right_x, 0.0, right_w, h_prof),
        )
    else:
        h_prof = avail * 0.36
        w_top = right_w * 0.46
        cells = (
            (right_x, h_prof, w_top, avail - h_prof),
            (right_x + w_top, h_prof, right_w - w_top, avail - h_prof),
            (right_x, 0.0, right_w, h_prof),
        )

    top_w, top_h = _panel(refs.ax_top, refs.top_title, *cells[0])
    slice_w, slice_h = _panel(refs.ax_slice, refs.slice_title, *cells[1])
    prof_w, prof_h = _panel(refs.ax_prof, refs.prof_title, *cells[2])
    refs.slice_title_width = slice_w + ml * 0.5

    refs.ax_slice.set_yticks([1, 5, 10, 15, 20, 25] if slice_h >= 95 * k else [1, 10, 20, 27])
    refs.ax_prof.set_xticks([1, 4, 7, 10, 13, 16, 19, 22, 25, 27] if prof_w >= 190 * k else [1, 7, 13, 19, 27])
    refs.ax_prof.yaxis.set_major_locator(ticker.MaxNLocator(max(2, min(5, int(prof_h / (20 * k))))))

    # Top-down markers and numbers are sized to one grid cell; numbers are dropped when unreadably small
    rows, cols = refs.grid_3d.shape[:2]
    cell = min(top_w / cols, top_h / rows)
    marker_d = max(5.0, min(10.5, cell * 1.05))
    refs.marker_scale = max(0.4, min(1.0, slice_h / 110.0))
    for dot, number in refs.top_markers:
        dot.set_sizes([marker_d ** 2])
        number.set_fontsize(marker_d * 0.7)
    number_size = min(6.5 * k, cell / 2.0)
    for number in refs.top_numbers:
        number.set_fontsize(number_size)
        number.set_visible(number_size >= 3.6)
    for cross in refs.top_crosses:
        cross.set_markersize(max(3.0, min(7.0, cell * 0.7)))


def build_heatmap_preview_figure(
    data: HeatmapPreviewData,
    block_mode: int = BLOCK_MODE_WART,
    active_slice_ix: Optional[int] = None,
    hide_empty_air: bool = True,
    elev: float = 24.0,
    azim: float = -48.0,
    fig=None,
    zoom: float = 1.0,
):
    """Populate and return a multi-panel matplotlib Figure previewing the 3D/2D heatmap."""
    from matplotlib import ticker
    from matplotlib.colors import Normalize
    from matplotlib.figure import Figure
    from matplotlib.patches import Rectangle

    _apply_figure_font()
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

    refs = SimpleNamespace(
        data=data, grid_3d=grid_3d, cell_max=cell_max, font_k=1.0, marker_scale=1.0,
        slice_title="", slice_title_width=300.0, slice_marks=[], top_markers=[], top_numbers=[], top_crosses=[],
    )
    placeholder = [0.1, 0.1, 0.3, 0.3]  # real positions come from _layout_figure

    # 1) Left: 3D Volumetric Sliced Heatmap
    ax3d = fig.add_axes(placeholder, projection="3d")
    ax3d.set_facecolor(_PLOT_BG)
    for axis in (ax3d.xaxis, ax3d.yaxis, ax3d.zaxis):
        axis.set_pane_color((0.10, 0.10, 0.12, 1.0))
        axis._axinfo["grid"]["color"] = (0.24, 0.24, 0.29, 0.65)
        axis._axinfo["grid"]["linewidth"] = 0.6

    _draw_platform_floor(ax3d, data)
    refs.quads = _draw_3d_slices(ax3d, grid_3d, data, cmap, norm_3d, hide_empty_air)

    x_lo, x_hi = -NT_MAX_RAD - 0.7, data.length + NT_MAX_RAD - 0.3
    z_lo, z_hi = -NT_MAX_RAD - 0.7, data.width + NT_MAX_RAD - 0.3
    ax3d.set_xlim(x_lo, x_hi)
    ax3d.set_ylim(z_lo, z_hi)
    ax3d.set_zlim(0.0, float(n_ht) + 0.8)
    ax3d.view_init(elev=elev, azim=azim)
    # Sides proportional to the data ranges, so a block is a cube: X, Z and height share one scale
    refs.box_aspect = (x_hi - x_lo, z_hi - z_lo, float(n_ht) + 0.8)
    refs.base_zoom = _fit_3d_box(ax3d, refs.box_aspect)
    refs.view_zoom = 1.0

    x_ticks = np.arange(-NT_MAX_RAD, data.length + NT_MAX_RAD, max(2, (hf_len + 3) // 6))
    z_ticks = np.arange(-NT_MAX_RAD, data.width + NT_MAX_RAD, max(2, (hf_wid + 3) // 6))
    ax3d.set_xticks(x_ticks)
    ax3d.set_yticks(z_ticks)
    ax3d.tick_params(colors=_AXIS_FG)
    ax3d.set_xlabel(tr("X Slice Offset (Length)"), color=_AXIS_FG)
    ax3d.set_ylabel(tr("Z Offset (Width)"), color=_AXIS_FG)
    ax3d.set_zlabel(tr("Height Y (1-27)"), color=_AXIS_FG)
    block_label = BLOCK_MODE_LABELS.get(int(block_mode), "Blocks")
    refs.axis_ticks = [list(x_ticks), list(z_ticks), [1, 5, 10, 15, 20, 25]]
    refs.axis_labels = [axis.get_label_text() for axis in (ax3d.xaxis, ax3d.yaxis, ax3d.zaxis)]
    refs.empty_note = None
    refs.title3d_text = tr(f"3D Sliced Heatmap ({tr(block_label)})  •  Drag to Rotate")
    refs.title3d = fig.text(0.2, 0.9, refs.title3d_text, color="#F4F4F5", fontweight="bold", ha="center", va="top")

    if len(data.disp_coords) == 0 or cell_max <= 0.0:
        refs.empty_note = ax3d.text2D(
            0.5,
            0.93,  # above the box, clear of its axis labels
            tr("No active dispensers placed\nClick the grid to place dispensers"),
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
    cbar_ax = fig.add_axes([0.055, 0.088, 0.30, 0.020])
    cbar = fig.colorbar(sm, cax=cbar_ax, orientation="horizontal")
    cbar.outline.set_edgecolor("#44444C")
    cbar.ax.tick_params(colors=_AXIS_FG)
    cbar.ax.xaxis.set_major_formatter(ticker.FuncFormatter(lambda v, _: f"{v * 100:.1f}%"))
    cbar.set_label(tr("Cell Block Chance per Activation"), color=_AXIS_FG, labelpad=2)

    # 2) Top-Right: Top-Down Column Totals (X x Z, matching the Editor grid orientation)
    ax_top = fig.add_axes(placeholder)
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

    # Highlight of the inspected X-slice row (positioned by _apply_slice)
    refs.row_rect = Rectangle(
        (-NT_MAX_RAD - 0.5, -0.5),
        hf_wid,
        1.0,
        fill=False,
        edgecolor="#FFD166",
        linewidth=1.7,
        zorder=5,
    )
    ax_top.add_patch(refs.row_rect)

    # Blocked blocks & Dispenser markers in exact editor coordinates
    for r, c in data.blocked_blocks:
        refs.top_crosses += ax_top.plot(
            c, r, marker="x", markersize=7, markeredgewidth=1.4, color="#D4D4D8", zorder=6
        )
    for idx, (r, c, clr) in enumerate(data.disp_coords, start=1):
        fill_col = "#00E5B0" if clr == CLEARED else "#FFD166"
        dot = ax_top.scatter(
            [c],
            [r],
            c=fill_col,
            edgecolors="#111111",
            linewidths=1.2,
            zorder=7,
        )
        number = ax_top.text(c, r, str(idx), color="#111111", fontweight="bold", ha="center", va="center", zorder=8)
        refs.top_markers.append((dot, number))

    # Compact numeric totals on peak/high footprint cells away from crowded labels
    if hf_len * hf_wid <= 200 and fp_max > 0.0:
        disp_coords_set = {(r, c) for r, c, _ in data.disp_coords}
        for ix in range(hf_len):
            for iz in range(hf_wid):
                val = float(footprint[ix, iz])
                rx, cz = ix - NT_MAX_RAD, iz - NT_MAX_RAD
                if val >= fp_max * 0.48 and (rx, cz) not in disp_coords_set:
                    refs.top_numbers.append(ax_top.text(
                        cz,
                        rx,
                        f"{val:.1f}" if val >= 1.0 else f".{int(round(val * 100)):02d}",
                        color="#FFFFFF",
                        ha="center",
                        va="center",
                        alpha=0.88,
                        zorder=6,
                    ))

    refs.top_title = tr(f"Top-Down Column Yield  •  Max Col: {fp_max:.2f}")
    ax_top.set_title(refs.top_title, color="#F4F4F5", fontweight="bold", pad=4)
    ax_top.set_xlabel(tr("Width Z (Platform 0..W-1)"), color=_AXIS_FG)
    ax_top.set_ylabel(tr("Length X"), color=_AXIS_FG)
    ax_top.tick_params(colors=_AXIS_FG)
    for axis in (ax_top.xaxis, ax_top.yaxis):
        axis.set_major_locator(ticker.MaxNLocator(6, integer=True))
    for spine in ax_top.spines.values():
        spine.set_edgecolor("#3F3F46")

    # 3) Middle-Right: Selected X-Slice Vertical Cross-Section (Z x Y), filled in by _apply_slice
    ax_slice = fig.add_axes(placeholder)
    ax_slice.set_facecolor(_PANEL_BG)
    refs.slice_image = ax_slice.imshow(
        np.zeros((n_ht, hf_wid)),
        origin="lower",
        cmap=cmap,
        norm=norm_3d,
        aspect="auto",
        extent=[-NT_MAX_RAD - 0.5, data.width + NT_MAX_RAD - 0.5, 0.5, float(n_ht) + 0.5],
        interpolation="nearest",
    )
    refs.floor_line = ax_slice.plot(
        [-0.5, data.width - 0.5], [0.65, 0.65], color=nylium_edge, linewidth=3.2, solid_capstyle="butt"
    )[0]
    ax_slice.set_xlim(-NT_MAX_RAD - 0.5, data.width + NT_MAX_RAD - 0.5)
    ax_slice.set_ylim(0.5, float(n_ht) + 0.5)
    ax_slice.set_autoscale_on(False)
    ax_slice.set_title(" ", color="#F4F4F5", fontweight="bold", pad=4)
    ax_slice.set_xlabel(tr("Width Z (Platform 0..W-1)"), color=_AXIS_FG)
    ax_slice.set_ylabel(tr("Height Y"), color=_AXIS_FG)
    ax_slice.tick_params(colors=_AXIS_FG)

    # 4) Bottom-Right: Expected Yield by Height Layer Y=1..27
    ax_prof = fig.add_axes(placeholder)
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
    best_y_txt = tr(f"Peak Y={int(np.argmax(y_totals)) + 1} ({y_peak:.2f})") if y_peak > 0.0 else tr("No yield")
    refs.prof_title = tr(f"Height Profile Y (1-27)  •  {best_y_txt}")
    ax_prof.set_title(refs.prof_title, color="#F4F4F5", fontweight="bold", pad=4)
    ax_prof.set_xlabel(tr("Height Y Above Nylium"), color=_AXIS_FG)
    ax_prof.set_ylabel(tr("Blocks"), color=_AXIS_FG)
    ax_prof.tick_params(colors=_AXIS_FG)
    for spine in ax_prof.spines.values():
        spine.set_edgecolor("#3F3F46")

    # Overall figure header
    nylium_word = "Warped" if data.nylium_type == WARPED else "Crimson"
    eff_pct = int(round(data.blast_chamber_effic * 100.0))
    if int(block_mode) == BLOCK_MODE_WART and abs(data.blast_chamber_effic - 1.0) > 1e-6:
        yield_str = tr(f"Generated: {total_raw:.2f}  ({total_raw * data.blast_chamber_effic:.2f} @ {eff_pct}% Blast Eff.)")
    else:
        yield_str = tr(f"Expected Total: {total_raw:.2f} / run")
    fallback_note = " [Kirkwood approx]" if data.eval_solver_fallback else ""
    refs.title_text = tr(f"Huge Fungus {block_label} Heatmap Preview")
    disp_word = "Dispenser" if len(data.disp_coords) == 1 else "Dispensers"
    cyc_word = "Cycle" if data.cycles == 1 else "Cycles"
    refs.info_text = tr(
        f"{data.length}x{data.width} {nylium_word} Platform  •  "
        f"{len(data.disp_coords)} {disp_word}  •  {data.cycles} {cyc_word}  •  "
        f"Model: {tr(data.solver_name)}{tr(fallback_note)}  •  {yield_str}  •  Peak Cell: {cell_max * 100:.1f}%"
    )
    refs.header = (
        fig.suptitle(refs.title_text, color="#FFFFFF", fontweight="bold", va="top"),
        fig.text(0.5, 0.9, refs.info_text, color="#A1A1AA", ha="center", va="top"),
    )

    refs.ax3d, refs.cbar = ax3d, cbar
    refs.ax_top, refs.ax_slice, refs.ax_prof = ax_top, ax_slice, ax_prof
    fig._stemlight = refs
    _apply_slice(fig, active_slice_ix)  # sets the slice title the layout measures
    _layout_figure(fig)
    if zoom != 1.0:
        set_view_zoom(fig, zoom)
    _apply_slice(fig, active_slice_ix)  # re-size the slice artists for that layout
    return fig


class _SliceDragRenderer:
    """Fast frames while the slice slider moves: blit the selected slice over a cached render.

    The background (everything static, with all 3D slices dimmed) is rendered once per view and size.
    A frame draws only the selected slice and the panels that depend on it. The caller finishes with a
    normal full draw, which depth-sorts the selected slice among the others again.
    """

    def __init__(self, canvas, fig):
        self.canvas = canvas
        self.fig = fig
        self._key = None
        self._background = None

    def _slice_panel_artists(self, refs):
        ax = refs.ax_slice
        return [refs.slice_image, refs.floor_line, *ax.spines.values(), *refs.slice_marks]

    def _render_background(self, refs, active_slice_ix) -> None:
        from matplotlib.backends.backend_agg import FigureCanvasAgg

        quads = refs.quads
        if quads.poly is not None:
            faces, edges = _slice_colours(quads, -1)  # every slice dimmed
            quads.poly.set_facecolor(faces)
            quads.poly.set_edgecolor(edges)
        quads.frame_poly.set_edgecolor([(0.35, 0.35, 0.42, 0.10)] * len(quads.frames))
        quads.frame_poly.set_linewidth(0.7)
        hidden = [a for a in [refs.row_rect, *self._slice_panel_artists(refs)] if a.get_visible()]
        for artist in hidden:
            artist.set_visible(False)
        # Transparent rather than hidden: an invisible title upsets matplotlib's automatic title placement
        refs.ax_slice.title.set_alpha(0.0)
        try:
            FigureCanvasAgg.draw(self.canvas)  # off screen: nothing is shown until blit
            self._background = self.canvas.copy_from_bbox(self.fig.bbox)
        finally:
            for artist in hidden:
                artist.set_visible(True)
            refs.ax_slice.title.set_alpha(None)
            _apply_slice(self.fig, active_slice_ix)

    def draw(self, active_slice_ix: int) -> None:
        refs = self.fig._stemlight
        ax3d, quads = refs.ax3d, refs.quads
        _apply_slice(self.fig, active_slice_ix)
        key = (id(refs), ax3d.elev, ax3d.azim, refs.view_zoom, tuple(self.fig.bbox.size), self.fig.dpi)
        if key != self._key:
            self._render_background(refs, active_slice_ix)
            self._key = key
        self.canvas.restore_region(self._background)

        overlay = []
        if quads.poly is not None:
            chosen = quads.ix == active_slice_ix
            if chosen.any():
                faces, edges = _slice_colours(quads, active_slice_ix)
                quads.drag_poly.set_verts(quads.verts[chosen])
                quads.drag_poly.set_facecolor(faces[chosen])
                quads.drag_poly.set_edgecolor(edges[chosen])
                overlay.append(quads.drag_poly)
        quads.drag_frame.set_verts([quads.frames[active_slice_ix]])
        quads.drag_frame.set_facecolor([(0.0, 0.0, 0.0, 0.0)])
        quads.drag_frame.set_edgecolor(["#FFD166"])
        overlay.append(quads.drag_frame)
        for artist in overlay:
            artist.set_visible(True)
            artist.do_3d_projection()
            ax3d.draw_artist(artist)
            artist.set_visible(False)

        refs.ax_top.draw_artist(refs.row_rect)
        for dot, number in refs.top_markers:
            refs.ax_top.draw_artist(dot)
            refs.ax_top.draw_artist(number)
        for artist in [*self._slice_panel_artists(refs), refs.ax_slice.title]:
            refs.ax_slice.draw_artist(artist)
        self.canvas.blit()


def _flow_toolbar(frame: tk.Frame, groups, gap_x: int, gap_y: int, width: Optional[int] = None) -> None:
    """Lay `groups` of (widget, align_right) out in rows, wrapping whole groups that do not fit."""
    width = frame.winfo_width() if width is None else width
    if width <= 1:
        return
    rows: List[list] = []
    used = 0
    for widget, align_right in groups:
        need = widget.winfo_reqwidth()
        if rows and used + gap_x + need <= width:
            rows[-1].append((widget, align_right))
            used += gap_x + need
        else:
            rows.append([(widget, align_right)])
            used = need
    y = 0
    for row in rows:
        row_h = max(widget.winfo_reqheight() for widget, _ in row)
        left, right = 0, width
        for widget, align_right in row:
            need, h = widget.winfo_reqwidth(), widget.winfo_reqheight()
            if align_right:
                right -= need
                widget.place(x=max(left, right), y=y + (row_h - h) // 2)
                right -= gap_x
            else:
                widget.place(x=left, y=y + (row_h - h) // 2)
                left += need + gap_x
        y += row_h + gap_y
    total = max(1, y - gap_y)
    if int(frame.cget("height")) != total:
        frame.configure(height=total)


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
    scale = max(0.85, float(ui_scale))  # pixel sizes only: Tk already scales point fonts

    def _pad(px: int) -> int:
        return max(1, int(round(px * scale)))

    def _font(size: int, bold: bool = False) -> Tuple[str, int] | Tuple[str, int, str]:
        sz = max(8, int(round(size * get_font_scale_factor())))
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
        "zoom": 1.0,
        "ax3d": None,
        "drag_held": False,
        "frame_job": None,
        "settle_job": None,
        "reflow_job": None,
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

    # Groups of controls that wrap onto further rows when the window is too narrow for them
    toolbar = tk.Frame(controls, bg=_CARD_BG, width=1, height=1)
    toolbar.pack(fill=tk.X)
    block_group, action_group, slice_group, air_group, view_group = (
        tk.Frame(toolbar, bg=_CARD_BG) for _ in range(5)
    )
    toolbar_groups = (
        (block_group, False),
        (action_group, True),
        (slice_group, False),
        (air_group, False),
        (view_group, True),
    )

    tk.Label(block_group, text="Block:", bg=_CARD_BG, fg=colours.fg, font=_font(9, True)).pack(
        side=tk.LEFT, padx=(0, _pad(6))
    )
    block_buttons: Dict[int, tk.Button] = {}

    def _slice_text(x_off: int) -> str:
        inside = " (Platform)" if 0 <= x_off < data.length else " (Overhang)"
        return f"X = {x_off}{tr(inside)}"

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
            slice_label_var.set(_slice_text(x_off))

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
    canvas.mpl_connect("resize_event", lambda _e: _layout_figure(fig))
    drag_renderer = _SliceDragRenderer(canvas, fig)

    def _on_rotated(event):
        if event.inaxes is not None and event.inaxes is state["ax3d"] and _declutter_3d_axes(fig):
            canvas.draw_idle()

    canvas.mpl_connect("button_release_event", _on_rotated)

    def _sync_figure_size():
        # When first mapped, matplotlib raises the figure DPI to match the screen scaling and asks for a
        # bigger widget. The packer cannot grant that, so no resize follows and the figure overflows.
        w, h = canvas_widget.winfo_width(), canvas_widget.winfo_height()
        if w > 1 and h > 1 and (abs(fig.bbox.width - w) > 1 or abs(fig.bbox.height - h) > 1):
            canvas.resize(SimpleNamespace(width=w, height=h))

    canvas_widget.bind("<Map>", lambda _e: canvas_widget.after_idle(_sync_figure_size), add="+")

    def _cancel_job(name: str):
        job = state.get(name)
        if job is not None:
            state[name] = None
            try:
                win.after_cancel(job)
            except tk.TclError:
                pass

    def _sync_camera_from_axes():
        ax3d = state.get("ax3d")
        if ax3d is not None:
            try:
                state["elev"] = float(ax3d.elev)
                state["azim"] = float(ax3d.azim)
            except Exception:
                pass

    def _redraw(preserve_camera: bool = True):
        _cancel_job("frame_job")
        _cancel_job("settle_job")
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
            zoom=float(state["zoom"]),
        )
        fig.axes[0].mouse_init(zoom_btn=[])  # the wheel and the zoom buttons replace dragging to zoom
        state["ax3d"] = fig.axes[0] if fig.axes else None
        _refresh_toolbar_styles()
        canvas.draw_idle()

    def _select_block(mode: int):
        if state["block_mode"] != mode:
            state["block_mode"] = mode
            _redraw(preserve_camera=True)

    for mode in BLOCK_MODE_ORDER:
        btn = tk.Button(
            block_group,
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

    # Right-side action buttons
    def _save_png():
        _apply_slice(fig, state["active_slice_ix"])
        _sync_camera_from_axes()
        default_name = f"heatmap_{BLOCK_MODE_LABELS[state['block_mode']].lower().replace(' ', '_')}_{data.length}x{data.width}.png"
        out_path = filedialog.asksaveasfilename(
            title="Save Heatmap Preview Image",
            initialdir=outputs_dir(),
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
        action_group,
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
            action_group,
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

    save_button = tk.Button(
        action_group,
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
    )
    save_button.pack(side=tk.RIGHT, padx=(0, _pad(6)))
    ToolTip(save_button, "Saves the view as it is now: current zoom, angle and slice.")

    def _copy_image():
        _apply_slice(fig, state["active_slice_ix"])
        _sync_camera_from_axes()
        try:
            from PIL import Image

            buffer = io.BytesIO()
            fig.savefig(buffer, format="png", dpi=150, facecolor=fig.get_facecolor(), edgecolor="none")
            buffer.seek(0)
            copy_image_to_clipboard(Image.open(buffer), owner=win)
        except ClipboardUnavailable as err:
            messagebox.showinfo("Copy Image", str(err), parent=win)
            return
        except Exception as err:
            messagebox.showerror("Copy Error", f"Could not copy the image:\n{err}", parent=win)
            return
        copy_button.configure(text="Copied!")
        win.after(1500, lambda: copy_button.winfo_exists() and copy_button.configure(text="Copy Image"))

    copy_button = tk.Button(
        action_group,
        text="Copy Image",
        command=_copy_image,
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
    )
    copy_button.pack(side=tk.RIGHT, padx=(0, _pad(6)))
    ToolTip(copy_button, "Copies the view as it is now (current zoom, angle and slice) to the clipboard as an image.")

    # --- Slice Inspector + Camera Presets + Hide Empty Air ---
    tk.Label(slice_group, text="3D Slice:", bg=_CARD_BG, fg=colours.fg, font=_font(9, True)).pack(
        side=tk.LEFT, padx=(0, _pad(6))
    )

    def _settle_slice():
        """Full draw of the selected slice, replacing the fast preview frames."""
        _cancel_job("frame_job")
        _cancel_job("settle_job")
        _apply_slice(fig, state["active_slice_ix"])
        canvas.draw_idle()

    def _schedule_settle(delay_ms: int):
        _cancel_job("settle_job")
        state["settle_job"] = win.after(delay_ms, _settle_slice)

    def _draw_slice_frame():
        # Runs once idle, so a fast drag renders only the latest value
        state["frame_job"] = None
        if state["active_slice_ix"] is None:
            return
        drag_renderer.draw(state["active_slice_ix"])
        if not state["drag_held"]:
            _schedule_settle(250)  # keyboard steps: wait for the keys to stop

    def _show_all_slices():
        if state["active_slice_ix"] is not None:
            state["active_slice_ix"] = None
            _refresh_toolbar_styles()
            _settle_slice()

    all_slices_btn = tk.Button(
        slice_group,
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
        ix = max(0, min(hf_len - 1, int(float(val_str))))
        if state["active_slice_ix"] != ix:
            state["active_slice_ix"] = ix
            _refresh_toolbar_styles()
            _cancel_job("settle_job")
            if state["frame_job"] is None:
                state["frame_job"] = win.after_idle(_draw_slice_frame)

    def _on_slider_press(_event):
        state["drag_held"] = True
        _cancel_job("settle_job")

    def _on_slider_release(_event):
        state["drag_held"] = False
        _schedule_settle(60)  # after the slider has delivered its last value

    slice_scale = tk.Scale(
        slice_group,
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
    for button in (1, 2, 3):
        slice_scale.bind(f"<ButtonPress-{button}>", _on_slider_press, add="+")
        slice_scale.bind(f"<ButtonRelease-{button}>", _on_slider_release, add="+")

    slice_texts = [tr("All X Slices"), _slice_text(-NT_MAX_RAD), _slice_text(0)]
    slice_label_font = tkfont.Font(win, font=_font(9, True))
    value_box = tk.Frame(
        slice_group,
        bg=_CARD_BG,
        width=max(slice_label_font.measure(t) for t in slice_texts) + _pad(8),
        height=slice_label_font.metrics("linespace") + _pad(4),
    )
    value_box.pack(side=tk.LEFT)
    value_box.pack_propagate(False)  # fixed width, so the toolbar does not shift while sliding
    tk.Label(
        value_box,
        textvariable=slice_label_var,
        bg=_CARD_BG,
        fg="#FFD166",
        font=_font(9, True),
        anchor="w",
    ).pack(fill=tk.BOTH, expand=True)

    hide_air_var = tk.BooleanVar(value=True)
    tk.Checkbutton(
        air_group,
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
    ).pack(side=tk.LEFT)

    def _set_camera(preset_name: str):
        elev, azim = CAMERA_PRESETS[preset_name]
        state["elev"] = elev
        state["azim"] = azim
        _redraw(preserve_camera=False)

    tk.Label(view_group, text="3D View:", bg=_CARD_BG, fg=_MUTED_FG, font=_font(9)).pack(
        side=tk.LEFT, padx=(0, _pad(2))
    )
    for preset_name in CAMERA_PRESETS:
        tk.Button(
            view_group,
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
        ).pack(side=tk.LEFT, padx=(_pad(4), 0))

    def _set_zoom(factor: float):
        if state["ax3d"] is None:
            return
        state["zoom"] = set_view_zoom(fig, factor)
        canvas.draw_idle()

    def _fit_view():
        """Back to the whole platform: the zoom is reset, and so is anything dragged aside with the middle button."""
        state["zoom"] = 1.0
        _redraw()

    def _on_scroll(event):
        if event.inaxes is state["ax3d"] and event.step:
            _set_zoom(state["zoom"] * ZOOM_STEP ** (1 if event.step > 0 else -1))

    canvas.mpl_connect("scroll_event", _on_scroll)

    tk.Label(view_group, text="Zoom:", bg=_CARD_BG, fg=_MUTED_FG, font=_font(9)).pack(
        side=tk.LEFT, padx=(_pad(14), _pad(2))
    )
    zoom_buttons = (
        ("\u2212", lambda: _set_zoom(state["zoom"] / ZOOM_STEP), "Zoom the 3D view out (or scroll down over it)."),
        ("+", lambda: _set_zoom(state["zoom"] * ZOOM_STEP), "Zoom the 3D view in (or scroll up over it)."),
        ("Fit", _fit_view, "Show the whole platform again."),
    )
    for label, command, tip in zoom_buttons:
        zoom_button = tk.Button(
            view_group,
            text=label,
            command=command,
            bg=colours.bg_widget,
            fg=colours.fg,
            activebackground="#444446",
            activeforeground=colours.fg,
            font=_font(8, True),
            padx=_pad(7),
            pady=_pad(2),
            bd=1,
            highlightthickness=0,
            cursor="hand2",
        )
        zoom_button.pack(side=tk.LEFT, padx=(_pad(4), 0))
        ToolTip(zoom_button, tip)

    def _reflow(width: Optional[int] = None):
        state["reflow_job"] = None
        _flow_toolbar(toolbar, toolbar_groups, gap_x=_pad(10), gap_y=_pad(6), width=width)

    def _queue_reflow(_event=None):
        # Deferred to idle, once the groups have worked out their requested sizes
        if state["reflow_job"] is None:
            state["reflow_job"] = win.after_idle(_reflow)

    for widget in (toolbar, *(group for group, _ in toolbar_groups)):
        widget.bind("<Configure>", _queue_reflow, add="+")
    toolbar.bind("<Map>", _queue_reflow, add="+")

    def _on_destroy(event):
        if event.widget is win:
            for name in ("frame_job", "settle_job", "reflow_job"):
                _cancel_job(name)

    win.bind("<Destroy>", _on_destroy, add="+")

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
        mon_l, mon_t, mon_r, mon_b = get_monitor_work_area(parent_window if parent_window is not None else win)
        sw = mon_r - mon_l
        sh = mon_b - mon_t
        if isinstance(sw, (int, float)) and isinstance(sh, (int, float)) and sw > 0 and sh > 0:
            # Leave room for the title bar, borders and (outside Windows' work area) a panel
            max_w, max_h = int(sw) - 16, int(sh) - 72
            target_w = min(int(round(1300 * scale)), max_w)
            target_h = min(int(round(880 * scale)), max_h)
            # Size and position in one go from the target size: a window that is not shown yet reports 1x1,
            # which would leave place_window_safely free to put the far edge off the screen.
            if parent_window is not None and parent_window.winfo_exists():
                anchor_x, anchor_y = parent_window.winfo_x() + 24, parent_window.winfo_y() + 24
            else:
                anchor_x, anchor_y = mon_l, mon_t
            # The monitor the window will start on, which may differ from the parent's work area above
            area_l, area_t, area_r, area_b = get_monitor_work_area(win, x=anchor_x, y=anchor_y)
            target_w = min(target_w, area_r - area_l - 16)
            target_h = min(target_h, area_b - area_t - 72)
            pos_x = max(area_l, min(anchor_x, area_r - target_w - 16))
            pos_y = max(area_t, min(anchor_y, area_b - target_h - 56))
            win.minsize(min(int(round(760 * scale)), target_w), min(int(round(540 * scale)), target_h))
            win.geometry(f"{target_w}x{target_h}+{pos_x}+{pos_y}")
            win.update_idletasks()
            # Wrap the toolbar before showing, so the figure is first drawn at its final size
            _reflow(target_w - 4 * _pad(10) - 2)
        else:
            place_window_safely(win, parent_window)
        win.deiconify()
        win.lift()
    except Exception:
        pass

    return win
