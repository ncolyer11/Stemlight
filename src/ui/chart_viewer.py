"""Displays charts on various nether tree farm related statistics and phenomena."""

import os
import queue
import shutil
import sys
import threading
import time
from collections import OrderedDict
import tkinter as tk
from tkinter import TclError, filedialog, messagebox
from PIL import Image, ImageTk

from src.ui.common import colours
from src import i18n
from src.ui.common.helpers import (
    LINUX_TASKBAR_RESERVE,
    pick_monitor,
    x11_monitors,
    ClickMenuBar,
    add_global_config_menu,
    ToolTip,
    bind_canvas_mousewheel,
    create_view_header,
    get_font_scale_factor,
    get_monitor_work_area,
    get_ui_scale,
    open_file,
    place_window_safely,
    set_title_and_icon,
    show_help_dialog,
    swap_window_menu,
    track_tool_window,
)
from src.core.settings import get_preference, outputs_dir, resource_path, save_preference

MAX_COL = 9

CATEGORIES = (
    "All",
    "Regions & VRM",
    "Growth & Heights",
    "Spread & Rates",
)
VALID_CATEGORIES = frozenset(CATEGORIES[1:])

# Gallery thumbnails shrink from the full to the minimum width (before UI scaling) to keep 3 columns
THUMB_WIDTH, THUMB_HEIGHT = 180, 132
MIN_THUMB_WIDTH = 130

MIN_ZOOM = 0.1
MAX_ZOOM = 5.0
ZOOM_STEP = 1.25

# Preview pane width (before UI scaling) when the user has never dragged it
INSPECTOR_WIDTH = 430
INSPECTOR_MIN_WIDTH = 300
INSPECTOR_WIDTH_PREF = "chart_inspector_width"

IMAGE_FILES = {
    "7_different_regions.png": {
        "caption": "Different Regions",
        "category": "Regions & VRM",
        "tooltip": "Note that the 3rd (light blue), vines layer\nfor the far left tree should be VL1 (dark blue)",
        "notes": (
            "Overview of the 7 nether fungus generation regions. Note that the 3rd "
            "(light blue) vines layer for the far left tree should be VL1 (dark blue)."
        ),
    },
    "shroomlight_heatmap_v2_3d.jpg": {
        "caption": "Shroomlight Heatmap",
        "category": "Regions & VRM",
        "tooltip": "",
        "notes": "3D spatial probability heatmap showing where shroomlights generate around a grown fungus.",
    },
    "wart_block_heatmap_v2_3d.jpg": {
        "caption": "Wart Block Heatmap",
        "category": "Regions & VRM",
        "tooltip": "",
        "notes": "3D spatial probability heatmap showing where nether wart blocks generate around a grown fungus.",
    },
    "shroomlight_distribution.png": {
        "caption": "Shroomlight Distribution",
        "category": "Growth & Heights",
        "tooltip": "",
        "notes": "Probability distribution of total shroomlights generated per huge fungus.",
    },
    "fungus_growth_chance.png": {
        "caption": "Fungus Growth Chance",
        "category": "Growth & Heights",
        "tooltip": "",
        "notes": "Growth probability for nether fungi across successive bone-meal attempts.",
    },
    "trunk_height_probability_distribution.png": {
        "caption": "Trunk Height Chances",
        "category": "Growth & Heights",
        "tooltip": "Chance of a certain trunk height being picked after a fungus grows",
        "notes": "Chance of a certain trunk height being picked after a fungus grows.",
    },
    "shrooms_per_layer_v2.jpg": {
        "caption": "Shroomlights per Layer",
        "category": "Growth & Heights",
        "tooltip": "",
        "notes": "Average number of shroomlights generated at each vertical Y-layer.",
    },
    "warts_per_layer_v2.jpg": {
        "caption": "Wart Blocks per Layer",
        "category": "Growth & Heights",
        "tooltip": "",
        "notes": "Average number of wart blocks generated at each vertical Y-layer.",
    },
    "trunk_layers_vs_efficiency.png": {
        "caption": "Trunk Efficiency",
        "category": "Spread & Rates",
        "tooltip": "Percentage of stems harvested per fungi\nas you harvest more layers",
        "notes": "Percentage of stems harvested per fungus as you harvest more trunk layers.",
    },
    "hat_height_probability_distribution.png": {
        "caption": "Hat Height Chances",
        "category": "Growth & Heights",
        "tooltip": "Note the hat height seen in-game is 1 block higher\nthan what's shown in the graph",
        "notes": (
            "Probability distribution of fungus hat heights. Note that the hat height "
            "seen in-game is 1 block higher than what is shown in the graph."
        ),
    },
    "trunk_and_hat_height_pair_probabilities.png": {
        "caption": "Trunk-Hat Pair Height Chances",
        "category": "Growth & Heights",
        "tooltip": (
            "Chance of growing a fungus with a certain trunk and hat height.\n"
            "Multiply the hat height chance by the trunk height\nchance on the right to get the total probability"
        ),
        "notes": (
            "Chance of growing a fungus with a specific trunk and hat height. Multiply the "
            "hat height chance by the trunk height chance on the right to get total probability."
        ),
    },
    "internal_region_heatmap.png": {
        "caption": "Internal Region Heatmap\n(Warts)",
        "category": "Regions & VRM",
        "tooltip": "Chance of a wart block generating in just the internal region",
        "notes": "Chance of a wart block generating in just the internal region.",
    },
    "internal_region_shrooms_heatmap.png": {
        "caption": "Internal Region Heatmap\n(Shrooms)",
        "category": "Regions & VRM",
        "tooltip": "Chance of a shroomlight generating in just the internal region",
        "notes": "Chance of a shroomlight generating in just the internal region.",
    },
    "external_region_heatmap.png": {
        "caption": "External Region Heatmap\n(Shrooms)",
        "category": "Regions & VRM",
        "tooltip": "Chance of a shroomlight generating in just the external region",
        "notes": "Chance of a shroomlight generating in just the external region.",
    },
    "external_region_warts_heatmap.png": {
        "caption": "External Region Heatmap\n(Warts)",
        "category": "Regions & VRM",
        "tooltip": "Chance of a wart block generating in just the external region",
        "notes": "Chance of a wart block generating in just the external region.",
    },
    "corners_region_heatmap.png": {
        "caption": "Corners Region Heatmap\n(Shrooms)",
        "category": "Regions & VRM",
        "tooltip": "Chance of a shroomlight generating in just the corners region",
        "notes": "Chance of a shroomlight generating in just the corners region.",
    },
    "corners_region_warts_heatmap.png": {
        "caption": "Corners Region Heatmap\n(Warts)",
        "category": "Regions & VRM",
        "tooltip": "Chance of a wart block generating in just the corners region",
        "notes": "Chance of a wart block generating in just the corners region.",
    },
    "vines_region_heatmap.png": {
        "caption": "Vines Region Heatmap\n(Warts)",
        "category": "Regions & VRM",
        "tooltip": "Chance of a wart block generating in just the vines region (no VRM)",
        "notes": "Chance of a wart block generating in just the vines region (without VRM).",
    },
    "weeping_vines_heatmap.png": {
        "caption": "Weeping Vines Heatmap",
        "category": "Regions & VRM",
        "tooltip": "Chance of a weeping vine block generating around a grown crimson huge fungus",
        "notes": "3D spatial probability heatmap showing where weeping vines generate around a grown crimson huge fungus.",
    },
    "vrm_optimal_placements_heatmap.png": {
        "caption": "Wart Blocks per VRM",
        "category": "Regions & VRM",
        "tooltip": "Additional wart blocks generated per cycle for a\npre-placed VRM wart block placed at that given position",
        "notes": "Additional wart blocks generated per cycle for a pre-placed VRM wart block at that position.",
    },
    "vrm_raw_placements_heatmap.png": {
        "caption": "Raw Wart Blocks per VRM",
        "category": "Regions & VRM",
        "tooltip": (
            "Additional wart blocks generated from VRM,\nnot taking into account the wart blocks lost\n"
            "via blocking from the pre-placed wart block"
        ),
        "notes": (
            "Additional wart blocks generated from VRM without accounting for wart blocks "
            "lost via blocking from the pre-placed wart block."
        ),
    },
    "vrm_optimal_layout_3d.png": {
        "caption": "Optimal Multi-Block VRM Layout",
        "category": "Regions & VRM",
        "tooltip": (
            "Provably optimal positions for pre-placed VRM wart blocks\n"
            "to maximise net wart blocks generated per huge fungus"
        ),
        "notes": (
            "Globally optimal 3D placement of pre-placed VRM wart blocks maximising net wart blocks "
            "per huge fungus (lifting mean yield from 62.97 to 76.96; colour-coded by marginal gain tier)."
        ),
    },
    "warped_fungus_distribution_5x5_dispenser.png": {
        "caption": "Warped Fungi Spread (%)",
        "category": "Spread & Rates",
        "tooltip": "Fungus distribution after bone-mealing a 5x5 platform of warped nylium",
        "notes": "Fungus distribution after bone-mealing a 5x5 platform of warped nylium.",
    },
    "crimson_fungus_distribution_5x5_dispenser.png": {
        "caption": "Crimson Fungi Spread (%)",
        "category": "Spread & Rates",
        "tooltip": "Fungus distribution after bone-mealing a 5x5 platform of crimson nylium",
        "notes": "Fungus distribution after bone-mealing a 5x5 platform of crimson nylium.",
    },
    "warped_vs_crimson_distribution_repeated_bone_meals.png": {
        "caption": "Fungi after X Bone Meals",
        "category": "Spread & Rates",
        "tooltip": "Total fungi generated after bone-mealing a 5x5 platform\nof warped vs crimson nylium a repeated amount of times",
        "notes": (
            "Total fungi generated after bone-mealing a 5x5 platform of warped versus "
            "crimson nylium a repeated number of times."
        ),
    },
}

_LANCZOS = getattr(getattr(Image, "Resampling", Image), "LANCZOS", Image.LANCZOS)
_BILINEAR = getattr(getattr(Image, "Resampling", Image), "BILINEAR", Image.BILINEAR)
THUMB_WORKERS = 3
THUMB_POLL_MS = 30  # how often finished thumbnails are collected from the decoder thread
REFINE_DELAY_MS = 220  # idle time before the drawn tile is redone with the sharper filter


def compute_grid_columns(available_width: int, cell_width: int, max_cols: int = MAX_COL) -> int:
    """Compute grid column count clamped to [1, max_cols]."""
    if cell_width <= 0:
        return 1
    return max(1, min(max_cols, available_width // cell_width))


def compute_gallery_layout(available_width: int, full_cell: int, min_cell: int) -> tuple[int, int]:
    """Return `(columns, cell_width)`, narrowing the cells where that is what it takes to fit 3."""
    columns = compute_grid_columns(available_width, full_cell)
    if columns < 3 and available_width >= min_cell * 3:
        return 3, available_width // 3
    return columns, full_cell


def filter_charts(category: str = "All", query: str = "") -> list[str]:
    """Return ordered chart filenames matching `category` and `query`."""
    active_category = (category or "All").strip()
    needle = (query or "").strip().lower()
    results = []
    for filename, details in IMAGE_FILES.items():
        if active_category != "All" and details.get("category") != active_category:
            continue
        if needle:
            haystack = " ".join(
                (
                    details.get("caption", ""),
                    details.get("notes", ""),
                    details.get("tooltip", ""),
                    details.get("category", ""),
                    filename,
                )
            ).lower()
            if needle not in haystack:
                continue
        results.append(filename)
    return results


def clamp_zoom(zoom: float, min_zoom: float = MIN_ZOOM, max_zoom: float = MAX_ZOOM) -> float:
    """Clamp zoom scale factor into [min_zoom, max_zoom]."""
    try:
        value = float(zoom)
    except (TypeError, ValueError):
        return 1.0
    if value != value:
        return 1.0
    return max(min_zoom, min(max_zoom, value))


def rotate_angle_cw(angle: int, steps: int = 1) -> int:
    """Rotate clockwise by `steps` 90-degree increments, normalised to 0/90/180/270."""
    return (int(angle) + int(steps) * 90) % 360


def compute_fit_zoom(
    image_w: int,
    image_h: int,
    viewport_w: int,
    viewport_h: int,
    angle: int = 0,
) -> float:
    """Compute the zoom factor that fits a (possibly rotated) image inside a viewport."""
    if image_w <= 0 or image_h <= 0 or viewport_w <= 0 or viewport_h <= 0:
        return 1.0
    eff_w, eff_h = (image_h, image_w) if (angle % 180) != 0 else (image_w, image_h)
    return clamp_zoom(min(viewport_w / eff_w, viewport_h / eff_h))


def compute_inspector_width(
    total: int,
    sash: int,
    desired: int | None,
    preferred: int,
    min_inspector: int,
    min_gallery: int,
    three_columns: int,
) -> int:
    """Preview pane width: the user's choice, else `preferred` but leaving room for 3 thumbnail columns."""
    width = min(preferred, total - sash - three_columns) if desired is None else desired
    return max(min_inspector, min(width, total - sash - min_gallery))


def compute_viewer_size(image_w: int, image_h: int, monitor_w: int, monitor_h: int, work_area):
    """Return `(width, height, min_width, min_height)` of a photo window for an image on one monitor."""
    left, top, right, bottom = work_area
    # the margins leave room for the title bar and window borders
    max_w = min(max(560, int(monitor_w * 0.82)), max(320, right - left - 20))
    max_h = min(max(420, int(monitor_h * 0.80)), max(240, bottom - top - 56))
    ratio = min(max(320, max_w - 48) / image_w, max(240, max_h - 120) / image_h, 1.0)
    min_w = min(640, max_w)
    min_h = min(460, max_h)
    width = max(min_w, min(max_w, int(round(image_w * ratio)) + 48))
    height = max(min_h, min(max_h, int(round(image_h * ratio)) + 120))
    return width, height, min_w, min_h


def _monitor_area(widget):
    """Return `(monitor_w, monitor_h, work_area)` for the monitor showing `widget`'s window."""
    try:
        top = widget.winfo_toplevel()
        x = int(top.winfo_rootx()) + int(top.winfo_width()) // 2
        y = int(top.winfo_rooty()) + int(top.winfo_height()) // 2
    except Exception:
        x, y = 0, 0

    monitors = x11_monitors(widget)
    if monitors:
        mx, my, mw, mh = pick_monitor(monitors, x, y)
        return mw, mh, (mx, my, mx + mw, my + mh - LINUX_TASKBAR_RESERVE)

    try:
        screen_w = int(widget.winfo_screenwidth())
        screen_h = int(widget.winfo_screenheight())
    except Exception:
        screen_w, screen_h = 0, 0
    if screen_w <= 1 or screen_h <= 1:
        screen_w, screen_h = 1280, 720
    work_area = get_monitor_work_area(widget, x=x, y=y)
    left, top_edge, right, bottom = work_area
    # Tk's screen size is the primary monitor's on Windows; elsewhere use the work area's own size
    if 0 <= left < screen_w and 0 <= top_edge < screen_h:
        return screen_w, screen_h, work_area
    return right - left, bottom - top_edge, work_area


def _place_window(window, parent, width: int, height: int) -> None:
    """Put a new window next to `parent`, without letting it hang off parent's monitor."""
    if not x11_monitors(parent):
        place_window_safely(window, parent=parent)
        return
    left, top, right, bottom = _monitor_area(parent)[2]
    x = max(left, min(parent.winfo_rootx() + 24, right - width - 20))
    y = max(top, min(parent.winfo_rooty() + 24, bottom - height - 56))
    window.geometry(f"+{x}+{y}")


def resolve_chart_path(filename: str) -> str:
    """Resolve the disk path for a chart image using `resource_path`."""
    return resource_path(f"src/assets/images/charts/{filename}")


def save_chart_copy(source_path: str, dest_path: str, *, angle: int = 0) -> str:
    """Save a copy of `source_path` to `dest_path`, applying clockwise `angle` if non-zero.

    A destination without a known image extension gets `.png` added. Returns the path written.
    """
    norm_angle = angle % 360
    src_ext = os.path.splitext(source_path)[1].lower()
    dst_ext = os.path.splitext(dest_path)[1].lower()
    if dst_ext not in Image.registered_extensions():
        dest_path += ".png"
        dst_ext = ".png"
    if norm_angle == 0 and dst_ext == src_ext:
        shutil.copy2(source_path, dest_path)
        return dest_path

    with Image.open(source_path) as img:
        out_img = img.rotate(-norm_angle, expand=True) if norm_angle else img.copy()
        if dst_ext in (".jpg", ".jpeg") and getattr(out_img, "mode", "RGB") not in ("RGB", "L"):
            out_img = out_img.convert("RGB")
        out_img.save(dest_path)
    return dest_path


def compute_tile_box(left: float, top: float, vp_w: int, vp_h: int, full_w: int, full_h: int, margin: float = 0.25):
    """Part of the `full_w` x `full_h` zoomed image to render: the view at (left, top) plus a margin.

    Returns integer `(x0, y0, x1, y1)` clipped to the image, never wider than the view plus the margin
    on each side, so memory and time stay flat however far the image is zoomed.
    """
    mx, my = int(vp_w * margin), int(vp_h * margin)
    x0 = max(0, int(left) - mx)
    y0 = max(0, int(top) - my)
    x1 = min(full_w, int(left) + vp_w + mx + 1)
    y1 = min(full_h, int(top) + vp_h + my + 1)
    return x0, y0, x1, y1


def _opaque_rgb(image, background: str = "#000000"):
    """`image` as plain RGB (about twice as fast to resample and draw), flattening any transparency."""
    if image.mode in ("RGBA", "LA", "P") and (image.mode != "P" or "transparency" in image.info):
        rgba = image.convert("RGBA")
        if rgba.getchannel("A").getextrema()[0] < 255:
            flat = Image.new("RGBA", rgba.size, background)
            flat.alpha_composite(rgba)
            return flat.convert("RGB")
        return rgba.convert("RGB")
    return image.convert("RGB")


def _rotate_image(image, angle: int):
    """`image` turned clockwise by `angle` degrees (a multiple of 90)."""
    transposes = {
        90: Image.Transpose.ROTATE_270,
        180: Image.Transpose.ROTATE_180,
        270: Image.Transpose.ROTATE_90,
    }
    op = transposes.get(angle % 360)
    return image.transpose(op) if op is not None else image.copy()


def _load_scaled(path: str, max_w: int, max_h: int):
    """Load `path` shrunk to fit the box; return `(image, (orig_w, orig_h))` or `(None, None)`."""
    try:
        with Image.open(path) as image:
            orig_size = tuple(image.size)
            thumb = image.copy()
            thumb.thumbnail((max_w, max_h), _LANCZOS)
            return thumb, orig_size
    except Exception:
        return None, None


_THUMB_CACHE: dict = {}
_PREVIEW_CACHE: OrderedDict = OrderedDict()
_PREVIEW_CACHE_SIZE = 4
_cache_lock = threading.Lock()


def _peek_scaled(path: str, max_w: int, max_h: int):
    """The remembered result of `_cached_scaled` for these arguments, or None if not decoded yet."""
    with _cache_lock:
        return (_PREVIEW_CACHE if max_w >= 800 else _THUMB_CACHE).get((path, max_w, max_h))


def _cached_scaled(path: str, max_w: int, max_h: int):
    """`_load_scaled` remembered across viewer opens: every thumbnail, and the last few big previews."""
    key = (path, max_w, max_h)
    big = max_w >= 800
    store = _PREVIEW_CACHE if big else _THUMB_CACHE
    with _cache_lock:
        hit = store.get(key)
        if hit is not None:
            if big:
                store.move_to_end(key)
            return hit
    result = _load_scaled(path, max_w, max_h)
    if result[0] is not None:
        with _cache_lock:
            store[key] = result
            while big and len(store) > _PREVIEW_CACHE_SIZE:
                store.popitem(last=False)
    return result


def _fitted_photo(image, target_w: int, target_h: int, bg_colour: str, resample=_LANCZOS):
    """Return a PhotoImage of `image` centred on a `target_w` x `target_h` background, or None."""
    try:
        thumb = image.copy()
        thumb.thumbnail((target_w, target_h), resample)
        canvas_img = Image.new("RGB", (target_w, target_h), bg_colour)
        paste_x = (target_w - thumb.width) // 2
        paste_y = (target_h - thumb.height) // 2
        if getattr(thumb, "mode", "") == "RGBA":
            canvas_img.paste(thumb, (paste_x, paste_y), thumb)
        else:
            canvas_img.paste(thumb, (paste_x, paste_y))
        return ImageTk.PhotoImage(canvas_img)
    except Exception:
        return None


def _prompt_save_copy(source_path: str, parent_window, *, angle: int = 0) -> None:
    """Prompt the user for a destination path and write a copy of the chart image."""
    base_name = os.path.basename(source_path)
    ext = os.path.splitext(base_name)[1] or ".png"
    dest_path = filedialog.asksaveasfilename(
        parent=parent_window,
        title="Save Chart Copy As",
        initialdir=outputs_dir(),
        initialfile=base_name,
        defaultextension=ext,
        filetypes=[
            ("PNG image", "*.png"),
            ("JPEG image", "*.jpg;*.jpeg"),
            ("All files", "*.*"),
        ],
    )
    if not dest_path:
        return
    try:
        save_chart_copy(source_path, dest_path, angle=angle)
    except Exception as exc:
        reason = (exc.strerror or str(exc)) if isinstance(exc, OSError) else str(exc)
        messagebox.showerror(
            "Error Saving Chart",
            f"Could not save chart copy:\n{reason}",
            parent=parent_window,
        )


def _chart_font(base_pt: int, weight: str | None = None) -> tuple[str, int]:
    """Return a Segoe UI font tuple scaled by the active global font scale factor."""
    size = max(7, int(round(base_pt * get_font_scale_factor())))
    if weight:
        return (f"Segoe UI {weight}", size)
    return ("Segoe UI", size)


def mount(container, *, host_window, embedded=True, on_back=None, saved_state=None):
    """Mount the Photo-Library Chart Viewer UI into `container`."""
    ui_scale = get_ui_scale(container)
    pad = max(6, int(round(10 * ui_scale)))

    container.configure(bg=colours.bg)

    if embedded or on_back is not None:
        header = create_view_header(container, "Chart Viewer", on_back=on_back)
        header.pack(fill=tk.X, side=tk.TOP)

    open_popups = []
    all_filenames = list(IMAGE_FILES.keys())

    initial_cat = "All"
    initial_query = ""
    initial_selected = all_filenames[0] if all_filenames else None
    if isinstance(saved_state, dict):
        restored_cat = saved_state.get("selected_cat", saved_state.get("category"))
        if restored_cat in CATEGORIES:
            initial_cat = restored_cat
        restored_query = saved_state.get("search_query", saved_state.get("query", ""))
        if isinstance(restored_query, str) and restored_query.strip() != "Filter charts...":
            initial_query = restored_query

    initial_visible = filter_charts(initial_cat, initial_query)
    if isinstance(saved_state, dict):
        restored_sel = saved_state.get("selected_path", saved_state.get("selected"))
        if isinstance(restored_sel, str) and restored_sel:
            candidate = restored_sel if restored_sel in IMAGE_FILES else os.path.basename(restored_sel)
            if candidate in initial_visible:
                initial_selected = candidate
            else:
                initial_selected = initial_visible[0] if initial_visible else None
        else:
            initial_selected = initial_visible[0] if initial_visible else None
    else:
        initial_selected = initial_visible[0] if initial_visible else None

    # Chosen preview pane width in unscaled pixels; None until the user drags it
    initial_pane = saved_state.get("inspector_w") if isinstance(saved_state, dict) else None
    if not isinstance(initial_pane, (int, float)):
        initial_pane = get_preference(INSPECTOR_WIDTH_PREF)
    if not isinstance(initial_pane, (int, float)):
        initial_pane = None

    state = {
        "inspector_w": initial_pane,
        "category": initial_cat,
        "query": initial_query,
        "selected": initial_selected,
        "visible": list(initial_visible),
    }

    def _close_host():
        cleanup()
        try:
            if host_window.winfo_exists():
                host_window.destroy()
        except Exception:
            pass

    body = tk.Frame(container, bg=colours.bg)
    body.pack(fill=tk.BOTH, expand=True)

    # Pack top filter bar before the two-pane split so visual order stays top-to-bottom.
    filter_bar = tk.Frame(
        body,
        bg=colours.off_black,
        highlightbackground=colours.bg_widget,
        highlightthickness=1,
    )
    filter_bar.pack(fill=tk.X, side=tk.TOP, padx=pad, pady=(pad, max(4, pad // 2)))

    split_pane = tk.Frame(body, bg=colours.bg)
    split_pane.pack(fill=tk.BOTH, expand=True, padx=pad, pady=(max(4, pad // 2), pad))
    split_pane.grid_rowconfigure(0, weight=1)
    # Only the gallery stretches; the preview pane's width is set by the sash between them
    split_pane.grid_columnconfigure(0, weight=1)

    # Left: scrollable multi-column gallery grid
    gallery_outer = tk.Frame(split_pane, bg=colours.bg)
    gallery_outer.grid(row=0, column=0, sticky="nsew")

    canvas = tk.Canvas(gallery_outer, bg=colours.bg, highlightthickness=0, borderwidth=0)
    scrollbar = tk.Scrollbar(gallery_outer, orient="vertical", command=canvas.yview)
    scrollable_frame = tk.Frame(canvas, bg=colours.bg)

    def _on_scrollable_configure(_event):
        try:
            if canvas.winfo_exists():
                # the card grid changed width, so centre it again
                _center_canvas_window(canvas.winfo_width())
                canvas.configure(scrollregion=canvas.bbox("all"))
        except Exception:
            pass

    scrollable_cfg_id = scrollable_frame.bind("<Configure>", _on_scrollable_configure)
    frame_window_id = canvas.create_window((0, 0), window=scrollable_frame, anchor="nw", tags="frame")
    canvas.configure(yscrollcommand=scrollbar.set)
    canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
    scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

    unbind_wheel = bind_canvas_mousewheel(gallery_outer, canvas)

    # Draggable divider with a grip in its middle
    sash_w = max(10, int(round(10 * ui_scale)))
    sash = tk.Frame(split_pane, bg=colours.bg, width=sash_w, cursor="sb_h_double_arrow")
    sash.grid(row=0, column=1, sticky="ns")
    sash_grip = tk.Frame(sash, bg=colours.bg_widget, cursor="sb_h_double_arrow")
    sash_grip.place(
        relx=0.5, rely=0.5, anchor="center",
        width=max(4, int(round(4 * ui_scale))), height=int(round(56 * ui_scale)),
    )

    # Right: preview / inspector pane
    inspector_pane = tk.Frame(
        split_pane,
        bg=colours.off_black,
        highlightbackground=colours.bg_widget,
        highlightthickness=1,
    )
    inspector_pane.grid(row=0, column=2, sticky="nsew")
    inspector_pane.configure(width=int(round(INSPECTOR_MIN_WIDTH * ui_scale)))
    inspector_pane.pack_propagate(False)

    inspector_inner = tk.Frame(inspector_pane, bg=colours.off_black)
    inspector_inner.pack(fill=tk.BOTH, expand=True, padx=pad, pady=pad)

    preview_wrap = int(round(310 * ui_scale))
    preview_size = [int(round(310 * ui_scale)), int(round(200 * ui_scale))]
    preview_source = [None]

    preview_title_lbl = tk.Label(
        inspector_inner,
        text="",
        bg=colours.off_black,
        fg=colours.fg,
        font=_chart_font(13, "Semibold"),
        justify=tk.LEFT,
        anchor="w",
        wraplength=preview_wrap,
    )
    preview_title_lbl.pack(fill=tk.X, pady=(0, max(4, pad // 2)))

    meta_row = tk.Frame(inspector_inner, bg=colours.off_black)
    meta_row.pack(fill=tk.X, pady=(0, pad))

    preview_cat_lbl = tk.Label(
        meta_row,
        text="",
        bg=colours.dark_blue_grey,
        fg=colours.fg,
        font=_chart_font(9, "Semibold"),
        padx=max(6, int(round(8 * ui_scale))),
        pady=2,
    )
    preview_cat_lbl.pack(side=tk.LEFT)

    preview_dims_lbl = tk.Label(
        meta_row,
        text="",
        bg=colours.off_black,
        fg="#B8B8B8",
        font=_chart_font(9),
    )
    preview_dims_lbl.pack(side=tk.RIGHT)

    preview_img_frame = tk.Frame(
        inspector_inner,
        bg=colours.bg,
        highlightbackground=colours.bg_widget,
        highlightthickness=1,
    )
    preview_img_frame.pack(fill=tk.X, pady=(0, pad))

    preview_img_lbl = tk.Label(
        preview_img_frame,
        bg=colours.bg,
        fg="#B8B8B8",
        font=_chart_font(10),
        cursor="hand2",
    )
    preview_img_lbl.pack(padx=max(4, pad // 2), pady=max(4, pad // 2))

    # Pack bottom action_row BEFORE the expanding middle notes_box so short windows never clip CTA buttons.
    action_row = tk.Frame(inspector_inner, bg=colours.off_black)
    action_row.pack(fill=tk.X, side=tk.BOTTOM)

    notes_box = tk.Frame(inspector_inner, bg=colours.off_black)
    notes_box.pack(fill=tk.BOTH, expand=True, pady=(0, pad))

    notes_heading = tk.Label(
        notes_box,
        text="Notes",
        bg=colours.off_black,
        fg=colours.warped,
        font=_chart_font(9, "Semibold"),
        anchor="w",
    )
    notes_heading.pack(fill=tk.X, pady=(0, 3))

    preview_notes_lbl = tk.Label(
        notes_box,
        text="",
        bg=colours.off_black,
        fg=colours.fg,
        font=_chart_font(10),
        justify=tk.LEFT,
        anchor="nw",
        wraplength=preview_wrap,
    )
    preview_notes_lbl.pack(fill=tk.BOTH, expand=True)

    preview_photo_ref = [None]
    thumb_photos = {}
    thumb_sources = {}
    thumb_labels = {}
    image_dimensions = {}
    cards_by_filename = {}
    last_cols = [None]
    last_canvas_width = [0]

    def _open_selected_chart(maximised: bool = False):
        filename = state["selected"]
        if filename is None:
            return None
        return open_image(resolve_chart_path(filename), filename=filename, maximised=maximised)

    def _save_selected_chart():
        filename = state["selected"]
        if filename is None:
            return
        _prompt_save_copy(resolve_chart_path(filename), host_window)

    # Create primary action button first so default CTA ordering stays consistent.
    open_window_btn = tk.Button(
        action_row,
        text="Open Photo Window",
        command=_open_selected_chart,
        bg=colours.warped,
        fg="#111111",
        activebackground=colours.aqua_green,
        activeforeground="#111111",
        relief=tk.RAISED,
        bd=2,
        highlightthickness=0,
        padx=max(8, int(round(10 * ui_scale))),
        pady=max(4, int(round(5 * ui_scale))),
        font=_chart_font(10, "Semibold"),
        cursor="hand2",
    )
    open_window_btn.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, max(4, pad // 2)))

    save_copy_btn = tk.Button(
        action_row,
        text="Save Copy...",
        command=_save_selected_chart,
        bg=colours.bg_widget,
        fg=colours.fg,
        activebackground="#444443",
        activeforeground=colours.fg,
        relief=tk.RAISED,
        bd=2,
        highlightthickness=0,
        padx=max(8, int(round(10 * ui_scale))),
        pady=max(4, int(round(5 * ui_scale))),
        font=_chart_font(10, "Semibold"),
        cursor="hand2",
    )
    save_copy_btn.pack(side=tk.LEFT)

    def open_image(image_file_path, filename=None, maximised: bool = False):
        """Open the pop-out photo viewer window with zoom, rotate, navigation, and save controls."""
        active_name = filename or os.path.basename(image_file_path)
        nav_list = list(state["visible"]) if active_name in state["visible"] else list(all_filenames)
        if active_name not in nav_list:
            nav_list = [active_name] + nav_list

        viewer_state = {
            "nav_list": nav_list,
            "index": nav_list.index(active_name),
            "path": image_file_path,
            "filename": active_name,
            "base_image": None,
            "orig_w": 1,
            "orig_h": 1,
            "zoom": 1.0,
            "fit_mode": True,
            "angle": 0,
            "photo_ref": None,
            "canvas_item": None,
            "last_viewport": (0, 0),
            "rotated": None,
            "levels": {},
            "tile_key": None,
            "tile_size": (0, 0),
            "viewport": (1, 1),
            "virtual": (1, 1),
            "offset": (0, 0),
            "refine_job": None,
            "scroll_job": None,
        }

        def _load_chart_into_state(chart_path: str, chart_name: str, parent_for_err):
            try:
                with Image.open(chart_path) as image2:
                    orig_w, orig_h = image2.size
                    if orig_w <= 0 or orig_h <= 0:
                        raise ValueError("Image has invalid dimensions.")
                    if isinstance(image2, Image.Image):
                        image2.load()
                        base_img = _opaque_rgb(image2, colours.bg)
                    else:
                        base_img = image2
            except Exception as exc:
                messagebox.showerror(
                    "Error Opening Chart",
                    f"Could not open chart image:\n{exc}",
                    parent=parent_for_err,
                )
                return False

            old_base = viewer_state["base_image"]
            if old_base is not None and isinstance(old_base, Image.Image):
                try:
                    old_base.close()
                except Exception:
                    pass
            viewer_state["base_image"] = base_img
            viewer_state["orig_w"] = orig_w
            viewer_state["orig_h"] = orig_h
            viewer_state["path"] = chart_path
            viewer_state["filename"] = chart_name
            viewer_state["angle"] = 0
            viewer_state["rotated"] = None
            viewer_state["levels"] = {}
            viewer_state["tile_key"] = None
            viewer_state["fit_mode"] = True
            return True

        if not _load_chart_into_state(image_file_path, active_name, host_window):
            return None

        new_window = tk.Toplevel(host_window)
        new_window.configure(bg=colours.bg)

        def _sync_window_title():
            meta = IMAGE_FILES.get(viewer_state["filename"])
            display = i18n.tr(meta["caption"]).replace("\n", " ") if meta else os.path.basename(viewer_state["path"])
            set_title_and_icon(new_window, f"Chart Viewer \u2014 {display}")

        _sync_window_title()

        monitor_w, monitor_h, work_area = _monitor_area(host_window)
        init_w, init_h, min_w, min_h = compute_viewer_size(
            viewer_state["orig_w"], viewer_state["orig_h"], monitor_w, monitor_h, work_area
        )

        # Control bar (top) and dedicated status bar (bottom) packed before expanding canvas
        ctrl_bar = tk.Frame(
            new_window,
            bg=colours.off_black,
            highlightbackground=colours.bg_widget,
            highlightthickness=1,
        )
        ctrl_bar.pack(side=tk.TOP, fill=tk.X)

        status_bar = tk.Frame(
            new_window,
            bg=colours.off_black,
            highlightbackground=colours.bg_widget,
            highlightthickness=1,
        )
        status_bar.pack(side=tk.BOTTOM, fill=tk.X)

        status_lbl = tk.Label(
            status_bar,
            text="",
            bg=colours.off_black,
            fg="#D0D0D0",
            font=_chart_font(9),
            anchor="e",
        )
        status_lbl.pack(side=tk.RIGHT, padx=8, pady=3)

        # Canvas + optional scrollbars
        viewer_frame = tk.Frame(new_window, bg=colours.bg)
        viewer_frame.pack(fill=tk.BOTH, expand=True)
        viewer_frame.grid_rowconfigure(0, weight=1)
        viewer_frame.grid_columnconfigure(0, weight=1)

        viewer_canvas = tk.Canvas(viewer_frame, bg=colours.bg, highlightthickness=0, borderwidth=0, cursor="fleur")
        viewer_canvas.grid(row=0, column=0, sticky="nsew")

        v_scroll = tk.Scrollbar(viewer_frame, orient="vertical", command=viewer_canvas.yview)
        h_scroll = tk.Scrollbar(viewer_frame, orient="horizontal", command=viewer_canvas.xview)

        def _get_viewport_size():
            try:
                cw = viewer_canvas.winfo_width()
                ch = viewer_canvas.winfo_height()
            except Exception:
                cw, ch = 0, 0
            if cw <= 1:
                cw = max(320, init_w - 24)
            if ch <= 1:
                ch = max(240, init_h - 80)
            return cw, ch

        def _update_status():
            idx = viewer_state["index"] + 1
            total = len(viewer_state["nav_list"])
            ow, oh = viewer_state["orig_w"], viewer_state["orig_h"]
            pct = int(round(viewer_state["zoom"] * 100))
            zoom_text = f"Fit ({pct}%)" if viewer_state["fit_mode"] else f"{pct}%"
            parts = [f"Chart {idx} / {total}", f"{ow}x{oh}", zoom_text]
            if viewer_state["angle"] % 360 != 0:
                parts.append(f"{viewer_state['angle'] % 360}\u00b0")
            status_lbl.configure(text=" \u2022 ".join(parts))

        def _view_origin():
            """Canvas coordinates of the top-left corner of the view."""
            left, top = viewer_canvas.canvasx(0), viewer_canvas.canvasy(0)
            if isinstance(left, (int, float)) and isinstance(top, (int, float)):
                return left, top
            return 0, 0

        def _rotated_base():
            """The base image turned by the current angle (cached; quarter turns are lossless)."""
            angle = viewer_state["angle"] % 360
            base_img = viewer_state["base_image"]
            if angle == 0 or base_img is None:
                return base_img
            cached = viewer_state["rotated"]
            if cached is None or cached[0] != angle:
                cached = (angle, _rotate_image(base_img, angle))
                viewer_state["rotated"] = cached
            return cached[1]

        def _cancel_refine():
            job = viewer_state["refine_job"]
            viewer_state["refine_job"] = None
            if job is not None:
                try:
                    new_window.after_cancel(job)
                except Exception:
                    pass

        def _draw_tile(refine: bool = False):
            """Resample only the visible part (plus a margin) of the virtual zoomed image."""
            working = _rotated_base()
            if working is None:
                return
            vp_w, vp_h = viewer_state["viewport"]
            full_w, full_h = viewer_state["virtual"]
            off_x, off_y = viewer_state["offset"]
            zoom = viewer_state["zoom"]
            left, top = _view_origin()
            x0, y0, x1, y1 = compute_tile_box(left - off_x, top - off_y, vp_w, vp_h, full_w, full_h)
            if x1 <= x0 or y1 <= y0:
                return
            key = (viewer_state["angle"] % 360, round(zoom, 6), x0, y0, x1, y1, refine)
            if viewer_state["tile_key"] == key:
                return
            resample = _LANCZOS if refine else _BILINEAR
            shrink = 1
            if not refine:
                while shrink < 8 and zoom * shrink * 2 <= 1:
                    shrink *= 2
            if shrink > 1:
                # while zooming, shrink from a cheap half/quarter-size copy instead of the whole chart
                level = viewer_state["levels"].get((viewer_state["angle"] % 360, shrink))
                if level is None:
                    level = working.reduce(shrink)
                    viewer_state["levels"][(viewer_state["angle"] % 360, shrink)] = level
                working = level
            src_box = tuple(v * 1.0 / (zoom * shrink) for v in (x0, y0, x1, y1))
            try:
                tile = working.resize((x1 - x0, y1 - y0), resample, box=src_box)
                photo = ImageTk.PhotoImage(tile)
            except Exception:
                photo = None
            viewer_state["photo_ref"] = photo
            viewer_state["tile_key"] = key
            viewer_state["tile_size"] = (x1 - x0, y1 - y0)
            if viewer_state["canvas_item"] is not None:
                try:
                    viewer_canvas.delete(viewer_state["canvas_item"])
                except Exception:
                    pass
                viewer_state["canvas_item"] = None
            if photo is not None:
                viewer_state["canvas_item"] = viewer_canvas.create_image(
                    off_x + x0, off_y + y0, image=photo, anchor="nw"
                )
            if not refine:
                _cancel_refine()
                viewer_state["refine_job"] = new_window.after(REFINE_DELAY_MS, _refine_tile)

        def _refine_tile():
            viewer_state["refine_job"] = None
            try:
                if viewer_state["base_image"] is not None and new_window.winfo_exists():
                    _draw_tile(refine=True)
            except TclError:
                pass

        def _tile_needs_update():
            """True when panning has brought the edge of the drawn tile too close to the view."""
            key = viewer_state["tile_key"]
            if key is None:
                return True
            vp_w, vp_h = viewer_state["viewport"]
            off_x, off_y = viewer_state["offset"]
            left, top = _view_origin()
            left -= off_x
            top -= off_y
            _, _, x0, y0, x1, y1, _ = key
            full_w, full_h = viewer_state["virtual"]
            slack_x, slack_y = vp_w // 16, vp_h // 16
            return (
                (left - slack_x < x0 and x0 > 0)
                or (top - slack_y < y0 and y0 > 0)
                or (left + vp_w + slack_x > x1 and x1 < full_w)
                or (top + vp_h + slack_y > y1 and y1 < full_h)
            )

        def _on_view_scrolled():
            viewer_state["scroll_job"] = None
            try:
                if viewer_state["base_image"] is not None and new_window.winfo_exists() and _tile_needs_update():
                    _draw_tile()
            except TclError:
                pass

        def _x_scrolled(first, last):
            h_scroll.set(first, last)
            _queue_scroll_update()

        def _y_scrolled(first, last):
            v_scroll.set(first, last)
            _queue_scroll_update()

        def _queue_scroll_update():
            if viewer_state["scroll_job"] is None and viewer_state["base_image"] is not None:
                viewer_state["scroll_job"] = new_window.after_idle(_on_view_scrolled)

        viewer_canvas.configure(xscrollcommand=_x_scrolled, yscrollcommand=_y_scrolled)

        def _render_viewer_image(anchor=None):
            """Lay out the virtual image for the current zoom/angle and draw the visible part.

            `anchor` is `(fx, fy, px, py)`: the image point (as fractions) to keep under canvas pixel
            `(px, py)` while zooming.
            """
            base_img = viewer_state["base_image"]
            if base_img is None:
                return
            vp_w, vp_h = _get_viewport_size()
            angle = viewer_state["angle"] % 360
            if viewer_state["fit_mode"]:
                viewer_state["zoom"] = compute_fit_zoom(
                    viewer_state["orig_w"],
                    viewer_state["orig_h"],
                    vp_w,
                    vp_h,
                    angle=angle,
                )

            eff_w, eff_h = (
                (viewer_state["orig_h"], viewer_state["orig_w"])
                if (angle % 180) != 0
                else (viewer_state["orig_w"], viewer_state["orig_h"])
            )
            target_w = max(1, int(round(eff_w * viewer_state["zoom"])))
            target_h = max(1, int(round(eff_h * viewer_state["zoom"])))
            scroll_w = max(vp_w, target_w)
            scroll_h = max(vp_h, target_h)
            viewer_state["viewport"] = (vp_w, vp_h)
            viewer_state["virtual"] = (target_w, target_h)
            viewer_state["offset"] = ((scroll_w - target_w) // 2, (scroll_h - target_h) // 2)
            viewer_state["tile_key"] = None
            viewer_canvas.configure(scrollregion=(0, 0, scroll_w, scroll_h))

            if anchor is not None:
                fx, fy, px, py = anchor
                off_x, off_y = viewer_state["offset"]
                want_left = off_x + fx * target_w - px
                want_top = off_y + fy * target_h - py
                viewer_canvas.xview_moveto(min(max(want_left, 0), max(0, scroll_w - vp_w)) / scroll_w)
                viewer_canvas.yview_moveto(min(max(want_top, 0), max(0, scroll_h - vp_h)) / scroll_h)
            elif target_w <= vp_w and target_h <= vp_h:
                viewer_canvas.xview_moveto(0)
                viewer_canvas.yview_moveto(0)

            _draw_tile()

            if target_w > vp_w:
                h_scroll.grid(row=1, column=0, sticky="ew")
            else:
                h_scroll.grid_remove()

            if target_h > vp_h:
                v_scroll.grid(row=0, column=1, sticky="ns")
            else:
                v_scroll.grid_remove()

            _update_status()

        def _zoom_anchor(px=None, py=None):
            """The image point under canvas pixel (px, py), default the middle of the view."""
            full_w, full_h = viewer_state["virtual"]
            vp_w, vp_h = viewer_state["viewport"]
            if px is None:
                px, py = vp_w / 2, vp_h / 2
            off_x, off_y = viewer_state["offset"]
            left, top = _view_origin()
            fx = (left + px - off_x) / max(1, full_w)
            fy = (top + py - off_y) / max(1, full_h)
            return (min(max(fx, 0.0), 1.0), min(max(fy, 0.0), 1.0), px, py)

        def _zoom_by(factor, px=None, py=None):
            anchor = _zoom_anchor(px, py)
            viewer_state["fit_mode"] = False
            viewer_state["zoom"] = clamp_zoom(viewer_state["zoom"] * factor)
            _render_viewer_image(anchor)

        def _zoom_in(_event=None):
            _zoom_by(ZOOM_STEP)

        def _zoom_out(_event=None):
            _zoom_by(1 / ZOOM_STEP)

        def _zoom_fit(_event=None):
            viewer_state["fit_mode"] = True
            _render_viewer_image()

        def _zoom_actual(_event=None):
            viewer_state["fit_mode"] = False
            viewer_state["zoom"] = 1.0
            _render_viewer_image()

        def _rotate_cw(_event=None):
            viewer_state["angle"] = rotate_angle_cw(viewer_state["angle"], 1)
            _render_viewer_image()

        def _step_chart(delta: int):
            nav = viewer_state["nav_list"]
            if len(nav) <= 1:
                return
            next_idx = (viewer_state["index"] + delta) % len(nav)
            next_name = nav[next_idx]
            next_path = resolve_chart_path(next_name)
            if _load_chart_into_state(next_path, next_name, new_window):
                viewer_state["index"] = next_idx
                _sync_window_title()
                _render_viewer_image()
                if next_name in IMAGE_FILES:
                    _select_chart(next_name)

        def _prev_chart(_event=None):
            _step_chart(-1)

        def _next_chart(_event=None):
            _step_chart(1)

        def _save_popup_copy(_event=None):
            _prompt_save_copy(viewer_state["path"], new_window, angle=viewer_state["angle"])

        def _open_in_system_viewer():
            try:
                open_file(viewer_state["path"])
            except Exception as exc:
                messagebox.showerror(
                    "Error Opening Viewer",
                    f"Could not open in system viewer:\n{exc}",
                    parent=new_window,
                )

        def _remove_popup():
            while new_window in open_popups:
                open_popups.remove(new_window)

        def _release_popup_resources():
            _cancel_refine()
            job = viewer_state["scroll_job"]
            viewer_state["scroll_job"] = None
            if job is not None:
                try:
                    new_window.after_cancel(job)
                except Exception:
                    pass
            viewer_state["photo_ref"] = None
            viewer_state["rotated"] = None
            viewer_state["levels"] = {}
            base_img = viewer_state["base_image"]
            viewer_state["base_image"] = None
            if base_img is not None and isinstance(base_img, Image.Image):
                try:
                    base_img.close()
                except Exception:
                    pass

        def _close_popup(_event=None):
            _remove_popup()
            _release_popup_resources()
            try:
                if new_window.winfo_exists():
                    new_window.destroy()
            except Exception:
                pass

        def _on_popup_destroy(event=None):
            if event is not None and getattr(event, "widget", None) is not new_window:
                return
            _remove_popup()
            _release_popup_resources()

        # Menu Bar (click-only)
        popup_menu = ClickMenuBar(new_window)
        popup_file_menu = tk.Menu(popup_menu.frame, tearoff=0, font=_chart_font(10))
        popup_menu.add_cascade(label="File", menu=popup_file_menu)
        popup_file_menu.add_command(label="Save Copy As...", accelerator="Ctrl+S", command=_save_popup_copy)
        popup_file_menu.add_command(label="Open in System Viewer", command=_open_in_system_viewer)
        popup_file_menu.add_separator()
        popup_file_menu.add_command(label="Close Viewer", accelerator="Esc", command=_close_popup)

        popup_view_menu = tk.Menu(popup_menu.frame, tearoff=0, font=_chart_font(10))
        popup_menu.add_cascade(label="View", menu=popup_view_menu)
        popup_view_menu.add_command(label="Previous Chart", accelerator="Left", command=_prev_chart)
        popup_view_menu.add_command(label="Next Chart", accelerator="Right", command=_next_chart)
        popup_view_menu.add_separator()
        popup_view_menu.add_command(label="Zoom In", accelerator="+", command=_zoom_in)
        popup_view_menu.add_command(label="Zoom Out", accelerator="-", command=_zoom_out)
        popup_view_menu.add_command(label="Fit to Window", accelerator="0", command=_zoom_fit)
        popup_view_menu.add_command(label="Actual Size 100%", accelerator="1", command=_zoom_actual)
        popup_view_menu.add_command(label="Rotate 90\u00b0 CW", accelerator="R", command=_rotate_cw)

        swap_window_menu(new_window, popup_menu)

        # Control Bar Buttons
        ctrl_btn_style = {
            "bg": colours.bg_widget,
            "fg": colours.fg,
            "activebackground": "#444443",
            "activeforeground": colours.fg,
            "relief": tk.RAISED,
            "bd": 2,
            "highlightthickness": 0,
            "padx": max(6, int(round(8 * ui_scale))),
            "pady": 2,
            "font": _chart_font(9, "Semibold"),
            "cursor": "hand2",
        }
        for label_text, cmd in (
            ("< Prev", _prev_chart),
            ("Next >", _next_chart),
            ("-", _zoom_out),
            ("Fit", _zoom_fit),
            ("100%", _zoom_actual),
            ("+", _zoom_in),
            ("Rotate 90\u00b0", _rotate_cw),
            ("Save As...", _save_popup_copy),
        ):
            btn = tk.Button(ctrl_bar, text=label_text, command=cmd, **ctrl_btn_style)
            btn.pack(side=tk.LEFT, padx=(4, 0), pady=4)

        # Panning and Mousewheel Zoom
        def _pan_start(event):
            viewer_canvas.scan_mark(event.x, event.y)

        def _pan_move(event):
            viewer_canvas.scan_dragto(event.x, event.y, gain=1)

        def _wheel_zoom(event):
            num = getattr(event, "num", None)
            delta = getattr(event, "delta", 0)
            px, py = getattr(event, "x", None), getattr(event, "y", None)
            if not isinstance(px, (int, float)) or not isinstance(py, (int, float)):
                px = py = None
            if num == 4 or delta > 0:
                _zoom_by(ZOOM_STEP, px, py)
            elif num == 5 or delta < 0:
                _zoom_by(1 / ZOOM_STEP, px, py)

        viewer_canvas.bind("<ButtonPress-1>", _pan_start, add="+")
        viewer_canvas.bind("<B1-Motion>", _pan_move, add="+")
        for wheel_seq in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            viewer_canvas.bind(wheel_seq, _wheel_zoom, add="+")

        def _on_viewer_configure(event):
            w = getattr(event, "width", 0)
            h = getattr(event, "height", 0)
            if w <= 1 or h <= 1:
                return
            if (w, h) == viewer_state["last_viewport"]:
                return
            viewer_state["last_viewport"] = (w, h)
            _render_viewer_image()

        viewer_canvas.bind("<Configure>", _on_viewer_configure, add="+")

        # Keyboard Shortcuts
        for seq, handler in (
            ("<Escape>", _close_popup),
            ("<Left>", _prev_chart),
            ("<Right>", _next_chart),
            ("<plus>", _zoom_in),
            ("<equal>", _zoom_in),
            ("<KP_Add>", _zoom_in),
            ("<minus>", _zoom_out),
            ("<KP_Subtract>", _zoom_out),
            ("<Key-0>", _zoom_fit),
            ("<KP_0>", _zoom_fit),
            ("<Key-1>", _zoom_actual),
            ("<KP_1>", _zoom_actual),
            ("<r>", _rotate_cw),
            ("<R>", _rotate_cw),
            ("<Control-s>", _save_popup_copy),
            ("<Control-S>", _save_popup_copy),
        ):
            new_window.bind(seq, handler, add="+")

        new_window.bind("<Destroy>", _on_popup_destroy, add="+")
        new_window.protocol("WM_DELETE_WINDOW", _close_popup)
        # tall images make narrow windows: stay wide enough for the control bar's buttons
        new_window.update_idletasks()
        bar_w = ctrl_bar.winfo_reqwidth()
        if isinstance(bar_w, int):
            init_w = max(init_w, min(bar_w, work_area[2] - work_area[0] - 20))
        new_window.minsize(min_w, min_h)
        new_window.geometry(f"{init_w}x{init_h}")
        new_window.resizable(True, True)
        # Keep popup as an independent top-level window (no transient()) so Windows retains
        # native Minimise, Maximise/Restore, and Close title-bar controls.
        _place_window(new_window, host_window, init_w, init_h)
        if maximised:
            try:
                if sys.platform == "win32":
                    new_window.state("zoomed")
                else:
                    new_window.attributes("-zoomed", True)
                new_window.update_idletasks()
            except Exception:
                pass
        _render_viewer_image()
        try:
            new_window.focus_set()
        except Exception:
            pass

        new_window._chart_viewer = {
            "state": viewer_state,
            "render": _render_viewer_image,
            "prev": _prev_chart,
            "next": _next_chart,
            "zoom_in": _zoom_in,
            "zoom_out": _zoom_out,
            "zoom_fit": _zoom_fit,
            "zoom_actual": _zoom_actual,
            "rotate_cw": _rotate_cw,
            "save_copy": _save_popup_copy,
            "close": _close_popup,
        }
        open_popups.append(new_window)
        return new_window

    preview_img_lbl.bind("<Double-Button-1>", lambda _e: _open_selected_chart(maximised=True), add="+")

    def _update_inspector(filename):
        if not filename or filename not in IMAGE_FILES:
            preview_title_lbl.configure(text="No chart selected")
            preview_cat_lbl.configure(text="\u2014")
            preview_dims_lbl.configure(text="")
            preview_notes_lbl.configure(text="Select a chart from the gallery or adjust your filter.")
            preview_source[0] = None
            preview_photo_ref[0] = None
            preview_img_lbl.configure(image="", text="No preview available")
            open_window_btn.configure(state=tk.DISABLED)
            save_copy_btn.configure(state=tk.DISABLED)
            return

        details = IMAGE_FILES[filename]
        # kept so the preview can be rescaled while the pane is dragged without reloading the file
        preview_path = resolve_chart_path(filename)
        hit = _peek_scaled(preview_path, 1600, 1600)
        if hit is None:
            # decode off the Tk thread; _poll_thumbnails shows it when ready (the caption stands in)
            preview_source[0], dims = None, None
            loader["previews"].add(filename)
            threading.Thread(
                target=lambda: thumb_results.put((("preview", filename), _cached_scaled(preview_path, 1600, 1600))),
                name="chart-preview",
                daemon=True,
            ).start()
            _ensure_polling()
        else:
            preview_source[0], dims = hit
        if dims is not None:
            image_dimensions[filename] = dims
        dims = image_dimensions.get(filename)

        preview_title_lbl.configure(text=i18n.tr(details["caption"]).replace("\n", " "))
        preview_cat_lbl.configure(text=details["category"])
        preview_dims_lbl.configure(text=f"{dims[0]} \u00d7 {dims[1]} px" if dims else "")
        preview_notes_lbl.configure(text=details.get("notes") or details.get("tooltip") or "No additional notes.")

        _render_preview()

        open_window_btn.configure(state=tk.NORMAL)
        save_copy_btn.configure(state=tk.NORMAL)
        _schedule_inspector_fit()

    def _render_preview(resample=_LANCZOS):
        if preview_source[0] is None:
            if state["selected"] in IMAGE_FILES:
                preview_photo_ref[0] = None
                preview_img_lbl.configure(image="", text=IMAGE_FILES[state["selected"]]["caption"])
            return
        photo = _fitted_photo(preview_source[0], preview_size[0], preview_size[1], colours.bg, resample)
        preview_photo_ref[0] = photo
        if photo is not None:
            preview_img_lbl.configure(image=photo, text="")

    def _update_card_highlights():
        selected = state["selected"]
        for fname, card_info in cards_by_filename.items():
            card = card_info["card"]
            border_colour = colours.warped if fname == selected else colours.bg_widget
            try:
                card.configure(highlightbackground=border_colour)
            except Exception:
                pass

    def _select_chart(filename):
        if filename not in IMAGE_FILES:
            return
        state["selected"] = filename
        _update_card_highlights()
        _update_inspector(filename)

    # Build Gallery Cards (compact ~180x132 thumbnails for 3-4+ columns)
    thumb_w = int(round(THUMB_WIDTH * ui_scale))
    thumb_h = int(round(THUMB_HEIGHT * ui_scale))
    min_thumb_w = int(round(MIN_THUMB_WIDTH * ui_scale))
    shown_thumb_w = [thumb_w]
    card_pad = max(4, int(round(4 * ui_scale)))
    grid_pad = max(4, int(round(5 * ui_scale)))
    cell_width = thumb_w + (card_pad * 2) + (grid_pad * 2) + 2
    caption_font = _chart_font(9, "Semibold")

    # blank placeholder keeps every card its final size until its thumbnail has been decoded
    blank_thumb = tk.PhotoImage(width=thumb_w, height=thumb_h)
    thumb_photos["__blank__"] = blank_thumb

    for filename, details in IMAGE_FILES.items():
        path = resolve_chart_path(filename)
        photo = blank_thumb

        card = tk.Frame(
            scrollable_frame,
            bg=colours.off_black,
            highlightbackground=colours.bg_widget,
            highlightthickness=2,
            cursor="hand2",
        )
        thumb_lbl = tk.Label(
            card,
            bg=colours.off_black,
            fg=colours.fg,
            cursor="hand2",
            image=photo,
        )
        thumb_lbl.pack(padx=card_pad, pady=(card_pad, 2))

        caption_lbl = tk.Label(
            card,
            text=i18n.tr(details["caption"]).replace("\n", " "),
            bg=colours.off_black,
            fg=colours.fg,
            font=caption_font,
            justify=tk.CENTER,
            wraplength=thumb_w,
            cursor="hand2",
        )
        caption_lbl.pack(padx=card_pad, pady=(2, card_pad))
        thumb_labels[filename] = (thumb_lbl, caption_lbl)

        def _on_card_click(_e, fname=filename):
            _select_chart(fname)
            try:
                canvas.focus_set()
            except Exception:
                pass

        def _on_card_double_click(_e, fname=filename, p=path):
            _select_chart(fname)
            open_image(p, filename=fname, maximised=True)

        def _on_card_enter(_e, fname=filename, c=card):
            if state["selected"] == fname:
                return
            try:
                c.configure(highlightbackground=colours.aqua_green)
            except Exception:
                pass

        def _on_card_leave(_e, fname=filename, c=card):
            try:
                c.configure(
                    highlightbackground=colours.warped if state["selected"] == fname else colours.bg_widget
                )
            except Exception:
                pass

        for widget in (card, thumb_lbl, caption_lbl):
            widget.bind("<Button-1>", _on_card_click, add="+")
            widget.bind("<Double-Button-1>", _on_card_double_click, add="+")
            widget.bind("<Enter>", _on_card_enter, add="+")
            widget.bind("<Leave>", _on_card_leave, add="+")

        cards_by_filename[filename] = {"card": card, "path": path}

    thumb_results = queue.Queue()
    loader = {"stop": threading.Event(), "job": None, "previews": set()}

    def _decode_thumbnails(todo):
        for fname in todo:
            if loader["stop"].is_set():
                return
            thumb_results.put((fname, _cached_scaled(resolve_chart_path(fname), thumb_w, thumb_h)))

    def _show_thumbnail(fname, thumb, dims):
        if dims is not None:
            image_dimensions[fname] = dims
        if thumb is None or fname not in thumb_labels:
            return
        width = shown_thumb_w[0]
        photo = _fitted_photo(thumb, width, int(round(width * THUMB_HEIGHT / THUMB_WIDTH)), colours.off_black)
        if photo is not None:
            thumb_photos[fname] = photo
            thumb_sources[fname] = thumb
            thumb_labels[fname][0].configure(image=photo)

    def _ensure_polling():
        if loader["job"] is None and not loader["stop"].is_set():
            loader["job"] = canvas.after(THUMB_POLL_MS, _poll_thumbnails)

    def _show_preview(fname, thumb, dims):
        if dims is not None:
            image_dimensions[fname] = dims
        if state["selected"] != fname or thumb is None:
            return
        preview_source[0] = thumb
        if dims is not None:
            preview_dims_lbl.configure(text=f"{dims[0]} \u00d7 {dims[1]} px")
        _render_preview()

    def _poll_thumbnails():
        loader["job"] = None
        if loader["stop"].is_set():
            return
        try:
            while True:
                fname, (thumb, dims) = thumb_results.get_nowait()
                if isinstance(fname, tuple):
                    loader["previews"].discard(fname[1])
                    _show_preview(fname[1], thumb, dims)
                else:
                    if fname in pending_thumbs:
                        pending_thumbs.remove(fname)
                    _show_thumbnail(fname, thumb, dims)
        except queue.Empty:
            pass
        except TclError:
            return
        if pending_thumbs or loader["previews"]:
            _ensure_polling()

    # decoded charts from an earlier open show at once; the rest load in the background
    pending_thumbs = []
    for fname in IMAGE_FILES:
        hit = _THUMB_CACHE.get((resolve_chart_path(fname), thumb_w, thumb_h))
        if hit is not None:
            _show_thumbnail(fname, *hit)
        else:
            pending_thumbs.append(fname)
    if pending_thumbs:
        for first in range(THUMB_WORKERS):  # PNG decoding releases the GIL, so a few threads help
            threading.Thread(
                target=_decode_thumbnails, args=(pending_thumbs[first::THUMB_WORKERS],), name="chart-thumbs", daemon=True
            ).start()
        _ensure_polling()

    empty_label = tk.Label(
        scrollable_frame,
        text="No charts match the active category or search filter.",
        bg=colours.bg,
        fg="#B8B8B8",
        font=_chart_font(11),
        pady=pad * 2,
    )

    # Cards can be a little wider than the estimate (label borders, large fonts)
    scrollable_frame.update_idletasks()
    for card_info in cards_by_filename.values():
        card_req = card_info["card"].winfo_reqwidth()
        if isinstance(card_req, int):
            cell_width = max(cell_width, card_req + grid_pad * 2)
    card_chrome = cell_width - thumb_w  # what a cell adds around its thumbnail
    # ask for one column only, so a wide preview pane never makes the window grow
    canvas.configure(width=cell_width)

    # Preview pane sizing and the draggable sash
    fit_job = [None]
    drag = {}
    stacked_rows = {}
    flip_times = {}

    def _narrowest_inspector() -> int:
        widest_button = max(open_window_btn.winfo_reqwidth(), save_copy_btn.winfo_reqwidth())
        return max(int(round(INSPECTOR_MIN_WIDTH * ui_scale)), widest_button + pad * 2 + 2)

    def _inspector_width() -> int:
        total = split_pane.winfo_width()
        gallery_extra = grid_pad * 2 + scrollbar.winfo_reqwidth()
        chosen = state["inspector_w"]
        return compute_inspector_width(
            total,
            sash_w,
            None if chosen is None else int(round(chosen * ui_scale)),
            preferred=int(round(INSPECTOR_WIDTH * ui_scale)),
            min_inspector=_narrowest_inspector(),
            min_gallery=cell_width + gallery_extra,
            three_columns=cell_width * 3 + gallery_extra,
        )

    def _apply_inspector_width(_event=None):
        if split_pane.winfo_width() > 1:
            inspector_pane.configure(width=_inspector_width())

    def _arrange_pair(row, first, second, available, first_opts, second_opts, stacked_opts):
        """Keep two widgets side by side while they fit, otherwise stack them."""
        try:
            stacked = first.winfo_reqwidth() + second.winfo_reqwidth() + pad > available
        except tk.TclError:  # window closed while a layout callback was still queued
            return
        if stacked == stacked_rows.get(row, False):
            return
        # A window that sizes itself to its content can make this flip on every resize forever, so
        # after a few quick flips the row stays as it is until the window settles.
        now = time.monotonic()
        recent = [t for t in flip_times.setdefault(row, []) if now - t < 1.0]
        flip_times[row] = recent
        if len(recent) >= 4:
            return
        recent.append(now)
        stacked_rows[row] = stacked
        first.pack_forget()
        second.pack_forget()
        first.pack(**(stacked_opts[0] if stacked else first_opts))
        second.pack(**(stacked_opts[1] if stacked else second_opts))

    tallest_text = []  # title and notes of the chart with the most text, in the narrowest preview pane

    def _keep_text_visible(inner_height, row_heights):
        """Raise the window's minimum height so the longest notes fit under a small preview."""
        if not tallest_text:
            wrap = _narrowest_inspector() - pad * 2 - 6
            title = tk.Label(notes_box, font=preview_title_lbl.cget("font"), wraplength=wrap)
            notes = tk.Label(notes_box, font=preview_notes_lbl.cget("font"), wraplength=wrap)
            most = 0
            for details in IMAGE_FILES.values():
                title.configure(text=i18n.tr(details["caption"]).replace("\n", " "))
                notes.configure(text=details.get("notes") or details.get("tooltip") or "")
                most = max(most, title.winfo_reqheight() + notes.winfo_reqheight())
            title.destroy()
            notes.destroy()
            tallest_text.append(most)
        top = inspector_inner.winfo_toplevel()
        needed = top.winfo_height() - inner_height + tallest_text[0] + row_heights + int(round(70 * ui_scale))
        min_w, min_h = top.minsize()
        needed = min(needed, int(top.winfo_screenheight() * 0.90))
        if needed > min_h:
            top.minsize(min_w, needed)

    def _fit_inspector():
        """Reflow the preview pane's text, buttons and image to its current size."""
        fit_job[0] = None
        width, height = inspector_inner.winfo_width(), inspector_inner.winfo_height()
        if width <= 1 or height <= 1:
            return
        preview_title_lbl.configure(wraplength=width - 4)
        preview_notes_lbl.configure(wraplength=width - 4)
        _arrange_pair(
            "meta", preview_cat_lbl, preview_dims_lbl, width,
            {"side": tk.LEFT}, {"side": tk.RIGHT},
            ({"side": tk.TOP, "anchor": "w"}, {"side": tk.TOP, "anchor": "w"}),
        )
        _arrange_pair(
            "actions", open_window_btn, save_copy_btn, width,
            {"side": tk.LEFT, "fill": tk.X, "expand": True, "padx": (0, max(4, pad // 2))},
            {"side": tk.LEFT},
            ({"side": tk.TOP, "fill": tk.X, "pady": (0, max(4, pad // 2))}, {"side": tk.TOP, "fill": tk.X}),
        )
        # Labels and buttons update their requested size at once (their frames only when idle, and
        # calling update_idletasks here could re-enter this function), so add up the widgets themselves
        def _row_height(first, second, stacked):
            heights = (first.winfo_reqheight(), second.winfo_reqheight())
            return sum(heights) + max(4, pad // 2) if stacked else max(heights)

        def _rows_height(meta_stacked, actions_stacked):
            return (
                _row_height(preview_cat_lbl, preview_dims_lbl, meta_stacked)
                + notes_heading.winfo_reqheight()
                + _row_height(open_window_btn, save_copy_btn, actions_stacked)
                + max(4, pad // 2) + pad * 3 + img_pad * 2 + 9
            )

        img_pad = max(4, pad // 2)
        box_w = max(1, width - img_pad * 2 - 6)
        other_h = _rows_height(stacked_rows.get("meta"), stacked_rows.get("actions")) + preview_title_lbl.winfo_reqheight() + preview_notes_lbl.winfo_reqheight()
        narrow = _narrowest_inspector() - pad * 2 - 2
        _keep_text_visible(height, _rows_height(
            True, open_window_btn.winfo_reqwidth() + save_copy_btn.winfo_reqwidth() + pad > narrow))
        box_h = max(int(round(70 * ui_scale)), min(int(round(box_w * 200 / 310)), height - other_h))
        if [box_w, box_h] != preview_size:
            preview_size[:] = [box_w, box_h]
            # a quick filter keeps dragging smooth; releasing the sash redraws it sharply
            _render_preview(Image.BILINEAR if drag else _LANCZOS)

    def _schedule_inspector_fit(_event=None):
        if fit_job[0] is None:
            fit_job[0] = inspector_inner.after_idle(_fit_inspector)

    def _on_sash_press(event):
        drag.update(x=event.x_root, width=inspector_pane.winfo_width(), moved=False)

    def _on_sash_drag(event):
        if not drag or event.x_root == drag["x"] and not drag["moved"]:
            return
        drag["moved"] = True
        state["inspector_w"] = (drag["width"] - (event.x_root - drag["x"])) / ui_scale
        width = _inspector_width()
        # remember the width actually shown, not how far past the limit the pointer went
        state["inspector_w"] = width / ui_scale
        inspector_pane.configure(width=width)

    def _on_sash_release(_event):
        moved = drag.get("moved")
        drag.clear()
        sash_grip.configure(bg=colours.bg_widget)
        if moved:
            save_preference(INSPECTOR_WIDTH_PREF, round(state["inspector_w"], 1))
            _render_preview()

    def _on_sash_enter(_event):
        sash_grip.configure(bg=colours.warped)

    def _on_sash_leave(_event):
        if not drag:
            sash_grip.configure(bg=colours.bg_widget)

    for widget in (sash, sash_grip):
        widget.bind("<ButtonPress-1>", _on_sash_press, add="+")
        widget.bind("<B1-Motion>", _on_sash_drag, add="+")
        widget.bind("<ButtonRelease-1>", _on_sash_release, add="+")
        widget.bind("<Enter>", _on_sash_enter, add="+")
        widget.bind("<Leave>", _on_sash_leave, add="+")

    split_pane.bind("<Configure>", _apply_inspector_width, add="+")
    inspector_inner.bind("<Configure>", _schedule_inspector_fit, add="+")

    def _center_canvas_window(canvas_width):
        try:
            if not canvas.winfo_exists() or not scrollable_frame.winfo_exists():
                return
        except Exception:
            return
        req_w = scrollable_frame.winfo_reqwidth()
        x_pos = max(0, (canvas_width - req_w) // 2)
        canvas.coords(frame_window_id, x_pos, 0)

    def _resize_thumbnails(width):
        if width == shown_thumb_w[0]:
            return
        shown_thumb_w[0] = width
        height = int(round(width * THUMB_HEIGHT / THUMB_WIDTH))
        for fname, (thumb_lbl, caption_lbl) in thumb_labels.items():
            # captions have no fixed height, so they take as many lines as the new width needs
            caption_lbl.configure(wraplength=width)
            if fname not in thumb_sources:
                continue
            photo = _fitted_photo(thumb_sources[fname], width, height, colours.off_black)
            if photo is not None:
                thumb_lbl.configure(image=photo)
                thumb_photos[fname] = photo

    def _layout_visible_cards(canvas_width, *, force=False):
        # the width passed in can be out of date while the panes are still being sized
        actual_w = canvas.winfo_width()
        if isinstance(actual_w, int) and actual_w > 1:
            canvas_width = actual_w
        cols, cell = compute_gallery_layout(canvas_width, cell_width, min_thumb_w + card_chrome)
        # steps of 4px, so dragging the sash doesn't redraw every thumbnail on every pixel
        _resize_thumbnails(thumb_w if cell == cell_width else max(min_thumb_w, (cell - card_chrome) // 4 * 4))
        visible = state["visible"]
        if force or cols != last_cols[0]:
            last_cols[0] = cols
            for card_info in cards_by_filename.values():
                card_info["card"].grid_forget()
            empty_label.grid_forget()

            if not visible:
                empty_label.grid(row=0, column=0, padx=pad * 2, pady=pad * 2)
            else:
                for idx, fname in enumerate(visible):
                    row = idx // cols
                    col = idx % cols
                    cards_by_filename[fname]["card"].grid(
                        row=row,
                        column=col,
                        padx=grid_pad,
                        pady=grid_pad,
                        sticky="ns",  # a row's cards match its longest (translated) caption
                    )
        # No update_idletasks here: it re-enters this through the canvas <Configure> until the stack
        # overflows. The grid's own <Configure> re-centres it and updates the scroll region.
        _center_canvas_window(canvas_width)

    def _on_canvas_configure(event):
        width = getattr(event, "width", canvas.winfo_width())
        if width <= 1:
            return
        if width == last_canvas_width[0] and last_cols[0] is not None:
            return
        last_canvas_width[0] = width
        _layout_visible_cards(width)

    canvas_cfg_id = canvas.bind("<Configure>", _on_canvas_configure, add="+")
    canvas.bind("<Return>", lambda _e: _open_selected_chart(), add="+")

    # Populate Top Filter & Search Toolbar
    cat_buttons = {}
    search_var = tk.StringVar(value=initial_query)
    count_lbl = tk.Label(
        filter_bar,
        text="",
        bg=colours.off_black,
        fg="#B8B8B8",
        font=_chart_font(9),
    )

    def _update_category_button_styles():
        active = state["category"]
        for cat_name, btn in cat_buttons.items():
            if cat_name == active:
                btn.configure(
                    bg=colours.warped,
                    fg="#111111",
                    activebackground=colours.aqua_green,
                    activeforeground="#111111",
                )
            else:
                btn.configure(
                    bg=colours.bg_widget,
                    fg=colours.fg,
                    activebackground="#444443",
                    activeforeground=colours.fg,
                )

    def _apply_filters(*_args):
        visible = filter_charts(state["category"], state["query"])
        state["visible"] = visible
        count_lbl.configure(text=f"{len(visible)} / {len(all_filenames)} charts")

        if visible:
            if state["selected"] not in visible:
                _select_chart(visible[0])
            else:
                _update_card_highlights()
        else:
            state["selected"] = None
            _update_card_highlights()
            _update_inspector(None)

        width = last_canvas_width[0] or int(round(700 * ui_scale))
        _layout_visible_cards(width, force=True)
        try:
            canvas.yview_moveto(0.0)
        except Exception:
            pass

    def _set_category(cat_name: str):
        if cat_name not in CATEGORIES:
            return
        state["category"] = cat_name
        _update_category_button_styles()
        _apply_filters()

    cat_strip = tk.Frame(filter_bar, bg=colours.off_black)
    cat_strip.pack(side=tk.LEFT, padx=(max(4, pad // 2), max(4, pad // 2)), pady=max(4, pad // 2))

    for cat_name in CATEGORIES:
        is_active = cat_name == state["category"]
        btn = tk.Button(
            cat_strip,
            text=cat_name,
            command=lambda c=cat_name: _set_category(c),
            bg=colours.warped if is_active else colours.bg_widget,
            fg="#111111" if is_active else colours.fg,
            activebackground=colours.aqua_green if is_active else "#444443",
            activeforeground="#111111" if is_active else colours.fg,
            relief=tk.RAISED,
            bd=2,
            highlightthickness=0,
            padx=max(4, int(round(6 * ui_scale))),
            pady=2,
            font=_chart_font(9, "Semibold"),
            cursor="hand2",
        )
        btn.pack(side=tk.LEFT, padx=(0, 4))
        cat_buttons[cat_name] = btn

    search_strip = tk.Frame(filter_bar, bg=colours.off_black)
    search_strip.pack(side=tk.RIGHT, padx=(max(4, pad // 2), max(4, pad // 2)), pady=max(4, pad // 2))

    count_lbl.pack(side=tk.LEFT, in_=search_strip, padx=(0, max(4, pad // 2)))

    search_lbl = tk.Label(
        search_strip,
        text="Filter:",
        bg=colours.off_black,
        fg=colours.fg,
        font=_chart_font(9, "Semibold"),
    )
    search_lbl.pack(side=tk.LEFT, padx=(0, 4))

    entry_box = tk.Frame(
        search_strip,
        bg=colours.bg,
        highlightbackground=colours.bg_widget,
        highlightthickness=1,
    )
    entry_box.pack(side=tk.LEFT)

    search_entry = tk.Entry(
        entry_box,
        textvariable=search_var,
        bg=colours.bg,
        fg=colours.fg,
        insertbackground=colours.fg,
        relief=tk.FLAT,
        bd=0,
        highlightthickness=0,
        width=16,
        font=_chart_font(9),
    )
    search_entry.pack(side=tk.LEFT, padx=6, pady=3)

    placeholder_lbl = tk.Label(
        entry_box,
        text="Filter charts...",
        bg=colours.bg,
        fg="#888888",
        font=_chart_font(9),
        cursor="xterm",
    )

    def _sync_placeholder(_event=None):
        has_text = bool(search_var.get())
        try:
            focused = search_entry.focus_get() is search_entry
        except Exception:
            focused = False
        if has_text or focused:
            placeholder_lbl.place_forget()
        else:
            placeholder_lbl.place(x=6, y=3)

    placeholder_lbl.bind("<Button-1>", lambda _e: search_entry.focus_set(), add="+")
    search_entry.bind("<FocusIn>", _sync_placeholder, add="+")
    search_entry.bind("<FocusOut>", _sync_placeholder, add="+")
    _sync_placeholder()

    def _on_search_change(*_args):
        raw_q = search_var.get()
        state["query"] = "" if raw_q == "Filter charts..." else raw_q
        _sync_placeholder()
        _apply_filters()

    trace_id = None
    try:
        trace_id = search_var.trace_add("write", _on_search_change)
    except Exception:
        pass
    search_entry.bind("<Escape>", lambda _e: search_var.set(""), add="+")

    def _clear_filters():
        state["category"] = "All"
        state["query"] = ""
        search_var.set("")
        _update_category_button_styles()
        _sync_placeholder()
        _apply_filters()

    clear_btn = tk.Button(
        search_strip,
        text="Clear",
        command=_clear_filters,
        bg=colours.bg_widget,
        fg=colours.fg,
        activebackground="#444443",
        activeforeground=colours.fg,
        relief=tk.RAISED,
        bd=2,
        highlightthickness=0,
        padx=6,
        pady=1,
        font=_chart_font(9),
        cursor="hand2",
    )
    clear_btn.pack(side=tk.LEFT, padx=(4, 0))

    def _on_filter_bar_configure(event):
        # narrow windows (portrait monitors, long translations): search goes under the categories
        strip_pad = max(4, pad // 2)
        row_opts = {"padx": strip_pad, "pady": strip_pad}
        _arrange_pair(
            "filters", cat_strip, search_strip, event.width - pad,
            {"side": tk.LEFT, **row_opts}, {"side": tk.RIGHT, **row_opts},
            ({"side": tk.TOP, "anchor": "w", **row_opts}, {"side": tk.TOP, "anchor": "w", **row_opts}),
        )

    filter_bar.bind("<Configure>", _on_filter_bar_configure, add="+")

    # Window Menus (click-only)
    def _show_help():
        show_help_dialog(
            "Chart Viewer Help",
            (
                "Gallery Navigation:\n"
                "\u2022 Click any chart card to inspect it on the right.\n"
                "\u2022 Double-click a card or press Enter to open the Photo Window.\n"
                "\u2022 Filter by category or search captions and notes.\n\n"
                "Pop-Out Photo Window Shortcuts:\n"
                "\u2022 Drag image to pan, mousewheel to zoom\n"
                "\u2022 Left / Right: Previous / Next chart\n"
                "\u2022 + / -: Zoom in / out\n"
                "\u2022 0 / 1: Fit to window / Actual size (100%)\n"
                "\u2022 R: Rotate 90\u00b0 clockwise\n"
                "\u2022 Ctrl+S: Save copy as...\n"
                "\u2022 Esc: Close viewer"
            ),
            parent=host_window,
            width=600,
        )

    toolbar = ClickMenuBar(host_window)
    file_menu = tk.Menu(toolbar.frame, tearoff=0, font=_chart_font(10))
    toolbar.add_cascade(label="File", menu=file_menu)
    file_menu.add_command(label="Open Selected Chart", accelerator="Enter", command=_open_selected_chart)
    file_menu.add_command(label="Save Selected Copy...", command=_save_selected_chart)
    file_menu.add_separator()
    if on_back is not None:
        file_menu.add_command(label="Back to Main Menu", accelerator="Alt+Left", command=on_back)
        file_menu.add_separator()
    file_menu.add_command(label="Exit", command=_close_host)

    add_global_config_menu(toolbar, toolbar.frame, _chart_font(10))

    view_menu = tk.Menu(toolbar.frame, tearoff=0, font=_chart_font(10))
    toolbar.add_cascade(label="View", menu=view_menu)
    for cat_name in CATEGORIES:
        view_menu.add_command(label=f"Category: {i18n.tr(cat_name)}", command=lambda c=cat_name: _set_category(c))
    view_menu.add_separator()
    view_menu.add_command(label="Clear Filters", command=_clear_filters)

    help_menu = tk.Menu(toolbar.frame, tearoff=0, font=_chart_font(10))
    toolbar.add_cascade(label="Help", menu=help_menu)
    help_menu.add_command(label="Chart Viewer Shortcuts", command=_show_help)

    # Initial selection and layout
    if state["selected"] is not None:
        _select_chart(state["selected"])
    else:
        _update_inspector(None)
    count_lbl.configure(text=f"{len(state['visible'])} / {len(all_filenames)} charts")
    _layout_visible_cards(int(round(740 * ui_scale)), force=True)

    def cleanup():
        unbind_wheel()
        loader["stop"].set()
        if loader["job"] is not None:
            try:
                canvas.after_cancel(loader["job"])
            except Exception:
                pass
            loader["job"] = None
        if fit_job[0] is not None:
            try:
                inspector_inner.after_cancel(fit_job[0])
            except Exception:
                pass
            fit_job[0] = None
        if trace_id is not None:
            try:
                search_var.trace_remove("write", trace_id)
            except Exception:
                pass
        try:
            if canvas.winfo_exists():
                canvas.unbind("<Configure>", canvas_cfg_id)
        except Exception:
            pass
        try:
            if scrollable_frame.winfo_exists():
                scrollable_frame.unbind("<Configure>", scrollable_cfg_id)
        except Exception:
            pass
        for popup in list(open_popups):
            try:
                if popup.winfo_exists():
                    popup.destroy()
            except Exception:
                pass
        open_popups.clear()
        thumb_photos.clear()
        thumb_sources.clear()
        preview_photo_ref[0] = None
        preview_source[0] = None

    def _get_state():
        query = state["query"]
        if not isinstance(query, str) or query.strip() == "Filter charts...":
            query = ""
        return {
            "selected_cat": state["category"],
            "search_query": query,
            "selected_path": state["selected"],
            "inspector_w": state["inspector_w"],
        }

    def _keep_windows():
        """Note the open photo windows; the returned function reopens them in a rebuilt viewer."""
        viewers = []
        for popup in open_popups:
            if popup.winfo_exists():
                shown = popup._chart_viewer["state"]
                view_settings = {k: shown[k] for k in ("angle", "zoom", "fit_mode")}
                viewers.append((shown["path"], shown["filename"], view_settings, popup.geometry()))

        def restore(view):
            for path, filename, view_settings, geometry in viewers:
                popup = view["controller"]["open_image"](path, filename=filename)
                if popup is not None:
                    popup.geometry(geometry)
                    popup._chart_viewer["state"].update(view_settings)
                    popup._chart_viewer["render"]()

        return restore

    return {
        "menu": toolbar,
        "keep_windows": _keep_windows,
        "cleanup": cleanup,
        "get_state": _get_state,
        "title": "Chart Viewer",
        "size": (int(1160 * ui_scale), int(760 * ui_scale)),
        "minsize": (int(880 * ui_scale), int(580 * ui_scale)),
        "controller": {
            "state": state,
            "set_category": _set_category,
            "set_query": lambda q: (search_var.set(q), _on_search_change()),
            "clear_filters": _clear_filters,
            "select_chart": _select_chart,
            "open_selected": _open_selected_chart,
            "save_selected": _save_selected_chart,
            "show_help": _show_help,
            "open_image": open_image,
            "cards": cards_by_filename,
            "open_popups": open_popups,
        },
    }


def start(root, embedded=False, on_back=None):
    """Open Chart Viewer in a standalone Toplevel window."""
    child = tk.Toplevel(root)
    child.configure(bg=colours.bg)
    view = mount(child, host_window=child, embedded=embedded, on_back=on_back)
    set_title_and_icon(child, view["title"])
    monitor_w, monitor_h, _work_area = _monitor_area(root)
    max_w = max(1, int(monitor_w * 0.92))
    max_h = max(1, int(monitor_h * 0.90))
    if view.get("minsize"):
        min_w = min(view["minsize"][0], max_w)
        min_h = min(view["minsize"][1], max_h)
        child.minsize(min_w, min_h)
    if view.get("size"):
        w = min(view["size"][0], max_w)
        h = min(view["size"][1], max_h)
        child.geometry(f"{w}x{h}")
    swap_window_menu(child, view.get("menu"))

    def _on_close():
        try:
            view["cleanup"]()
        finally:
            if child.winfo_exists():
                child.destroy()

    child.protocol("WM_DELETE_WINDOW", _on_close)
    track_tool_window(child, view, mount, embedded=embedded, on_back=on_back)
    if view.get("size"):
        _place_window(child, root, w, h)
    else:
        place_window_safely(child, root)
    return child
