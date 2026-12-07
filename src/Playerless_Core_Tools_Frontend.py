"""Calculates distribution of fungus, and bone meal usage,
for a given grid of nylium, and placement and fire order of dispensers."""

from dataclasses import replace
import inspect
import math
import os
import queue
import threading
import time
import warnings
from typing import Callable, Dict, List, Optional, Tuple

import numpy as np
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from PIL import Image, ImageDraw, ImageFont, ImageTk

from src.Assets import colours
from src.Assets.constants import (
    AVG_BM_TO_GROW_FUNG,
    CLEARED,
    CRIMSON,
    DEFAULT_OPTIMISER,
    DEFAULT_SOLVER,
    FOLIAGE_COLLECTION_EFFIC,
    OPTIMISER_BNB,
    OPTIMISER_BRUTE,
    OPTIMISER_DISPLAY_NAMES,
    OPTIMISER_SA,
    SOLVER_DISPLAY_NAMES,
    SOLVER_EXACT,
    SOLVER_KIRKWOOD,
    SOLVER_LIGHT,
    UNCLEARED,
    UNCONSTRAINED_WB_PER_FUNGUS,
    WARPED,
    WARTS_PER_BM,
)
from src.Assets.data_classes import (
    Dimensions,
    Dispenser,
    DisplayInfo,
    PlayerlessCore,
    PlayerlessCoreOutput,
)
from src.Assets.helpers import (
    ToolTip,
    all_program_instances,
    bind_canvas_mousewheel,
    create_view_header,
    export_custom_heatmaps,
    get_monitor_work_area,
    get_ui_scale,
    place_window_safely,
    resource_path,
    set_title_and_icon,
    show_custom_message,
    swap_window_menu,
)
from src.Exact_BnB_Optimiser import check_bnb_feasibility, optimise_bnb
import src.Playerless_Core_Tools_Backend as _backend_mod
from src.Playerless_Core_Tools_Backend import (
    calc_huge_fungus_distribution,
    calculate_fungus_distribution,
    collect_viable_coords,
    compute_fixed_firing_prefix,
    estimate_bm_efficiency_window,
    estimate_optimiser_compute_info,
    estimate_solver_compute_info,
    filter_unique_d4_layouts,
    output_viable_coords,
)
from src.Optimiser_Manager import (
    BackgroundOptimisationJob,
    format_eta,
    get_optimiser_manager,
)
from src.Stochastic_Optimisation import start_optimisation
import src.Assets.helpers as _helpers_mod
from src.Assets import i18n as _i18n


#################
### CONSTANTS ###
#################

DEFAULT_RUN_TIME = 7
DEFAULT_SIDE_LEN = 5
MAX_SIDE_LEN = 11
SLIDER_MAX_CYCLES = 20
MAX_CYCLES = 20
MAX_RT_SLIDER = 60
DEFAULT_DP = 2
GALLERY_PAGE_SIZE = 24
_RT_UNIT_SECONDS = {"s": 1, "min": 60, "hr": 3600}
_RT_UNITS = ("s", "min", "hr")
DP = 5

RUN_TIME_VALS = [1, 4, 7, 10, 15, 30, 60, 300, 1000]
BC_EFFIC_VALS = [0.0, 0.5, 0.65, 0.7, 0.75, 0.8, 0.85, 0.9, 0.95, 1.0]

WDTH = 92
HGHT = 46
RAD = 23
SWITCH_BASE_W = WDTH
SWITCH_BASE_H = HGHT
SWITCH_BASE_R = RAD
NATIVE_TILE_PX = 54
MAX_NATIVE_TILE_GRID = 8
MIN_TILE_PX = 28
WB_THRESHOLD_MIN = 20.0
BM_SLIDER_MIN = 2.5
BM_SLIDER_MAX = 10.0
BM_SLIDER_STEP = 0.05
WB_THRESHOLD_MAX = round(BM_SLIDER_MAX * WARTS_PER_BM, 2)
UNCONSTRAINED_WB_THRESHOLD = 10_000.0

CARD_BORDER = colours.bg_widget
CARD_BG = colours.off_black
HEADER_BG = colours.dark_blue_grey
MUTED_FG = "#B5B5B5"
DISABLED_FG = "#7A7A7A"
BTN_DARK_FG = "#111111"

_TILE_TEXTURE_PATHS = {
    "dispenser": "src/Images/dispenser.png",
    "cleared": "src/Images/cleared_dispenser.png",
    "crimson": "src/Images/crimson_nylium.png",
    "warped": "src/Images/warped_nylium.png",
    "blocked": "src/Images/blocked_block.png",
}
_PKG_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

_SOLVER_KEY_ORDER = [SOLVER_KIRKWOOD, SOLVER_EXACT, SOLVER_LIGHT]
_OPTIMISER_KEY_ORDER = [OPTIMISER_BNB, OPTIMISER_BRUTE, OPTIMISER_SA]
_SOLVER_LABEL_TO_KEY = {SOLVER_DISPLAY_NAMES[k]: k for k in _SOLVER_KEY_ORDER}
_OPTIMISER_LABEL_TO_KEY = {OPTIMISER_DISPLAY_NAMES[k]: k for k in _OPTIMISER_KEY_ORDER}
_BNB_FAMILY = (OPTIMISER_BNB, OPTIMISER_BRUTE)
# Dropdown labels are shown translated; accept both English and translated text when mapping back.
_SOLVER_LABEL_TO_KEY.update({_i18n.tr(SOLVER_DISPLAY_NAMES[k]): k for k in _SOLVER_KEY_ORDER})
_OPTIMISER_LABEL_TO_KEY.update({_i18n.tr(OPTIMISER_DISPLAY_NAMES[k]): k for k in _OPTIMISER_KEY_ORDER})

_NEAREST = getattr(getattr(Image, "Resampling", Image), "NEAREST", Image.NEAREST)
_LANCZOS = getattr(getattr(Image, "Resampling", Image), "LANCZOS", Image.LANCZOS)


def format_efficiency_label(effic: float) -> str:
    """Format blast chamber efficiency cleanly as a percentage label."""
    pct = effic * 100.0
    if abs(pct - round(pct)) < 1e-6:
        return f"{int(round(pct))}%"
    return f"{pct:.1f}%"


def parse_efficiency_label(label: str) -> float:
    """Parse percentage string such as '85%' into a 0..1 float."""
    cleaned = str(label).strip().rstrip("%").strip()
    return max(0.0, min(1.0, float(cleaned) / 100.0))


def decompose_run_time(seconds: int) -> Tuple[int, str]:
    """Choose a fitting (1..60 value, unit) pair for a duration in seconds."""
    sec = max(1, int(seconds))
    if sec >= 3600 and sec % 3600 == 0 and sec // 3600 <= MAX_RT_SLIDER:
        return sec // 3600, "hr"
    if sec >= 60 and sec % 60 == 0 and sec // 60 <= MAX_RT_SLIDER:
        return sec // 60, "min"
    if sec <= MAX_RT_SLIDER:
        return sec, "s"
    if sec > MAX_RT_SLIDER * 60:
        return max(1, min(MAX_RT_SLIDER, int(round(sec / 3600.0)))), "hr"
    return max(1, min(MAX_RT_SLIDER, int(round(sec / 60.0)))), "min"


def _load_badge_font(font_px: int):
    """Load a crisp TrueType font at >=13px for tile badges, with Pillow fallback."""
    size = max(13, int(font_px))
    for candidate in (
        "DejaVuSans-Bold.ttf",
        "DejaVuSans.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "seguisb.ttf",
        "segoeui.ttf",
        "arialbd.ttf",
        "arial.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    ):
        try:
            return ImageFont.truetype(candidate, size)
        except Exception:
            continue
    try:
        return ImageFont.load_default(size=size)
    except TypeError:
        return ImageFont.load_default()


def build_default_core() -> PlayerlessCore:
    """Build a fresh default Crimson PlayerlessCore layout."""
    return PlayerlessCore(
        num_disps=0,
        disp_coords=[],
        size=Dimensions(DEFAULT_SIDE_LEN, DEFAULT_SIDE_LEN),
        nylium_type=CRIMSON,
        cycles=1,
        blocked_blocks=[],
        wb_per_fungus=round(BM_SLIDER_MAX * WARTS_PER_BM, 2),
        blast_chamber_effic=1.0,
        run_time=DEFAULT_RUN_TIME,
        additional_property=False,
        solver_type=DEFAULT_SOLVER,
        optimiser_mode=DEFAULT_OPTIMISER,
    )


def _resolve_asset_path(rel_path: str) -> str:
    """Resolve an asset path robustly regardless of current working directory."""
    candidate = resource_path(rel_path)
    if os.path.exists(candidate):
        return candidate
    fallback = os.path.join(_PKG_ROOT, rel_path)
    if os.path.exists(fallback):
        return fallback
    return candidate


def _create_tk_photo(file_path: str, master=None):
    """Create tk.PhotoImage bound to master, falling back cleanly if a mock rejects kwargs."""
    if master is not None:
        try:
            return tk.PhotoImage(file=file_path, master=master)
        except TypeError:
            pass
    return tk.PhotoImage(file=file_path)


def _create_pil_photo(pil_img: Image.Image, master=None):
    """Create ImageTk.PhotoImage bound to master, falling back cleanly if a mock rejects kwargs."""
    if master is not None:
        try:
            return ImageTk.PhotoImage(pil_img, master=master)
        except TypeError:
            pass
    return ImageTk.PhotoImage(pil_img)


class SlideSwitch(tk.Canvas):
    """Rounded Crimson / Warped nylium slide switch preserving original look."""

    def __init__(self, parent, callback=None, ui_scale: float = 1.0, initial_state: int = CRIMSON, **kwargs):
        self._switch_w = max(WDTH, int(round(SWITCH_BASE_W * ui_scale)))
        self._switch_h = max(HGHT, int(round(SWITCH_BASE_H * ui_scale)))
        self._switch_r = max(RAD, int(round(SWITCH_BASE_R * ui_scale)))
        bg = kwargs.pop("bg", CARD_BG)
        super().__init__(
            parent,
            width=self._switch_w,
            height=self._switch_h,
            highlightthickness=0,
            bg=bg,
            cursor="hand2",
            **kwargs,
        )

        self.callback = callback
        self.enabled = True
        self.nylium_type = CRIMSON if initial_state == CRIMSON else WARPED
        self.state = self.nylium_type == CRIMSON
        self._outer_bg = bg
        self._keep_images: List[object] = []

        self._warped_bg = self.create_squircle(self._switch_w, self._switch_h, self._switch_r, colours.warped)
        self._crimson_bg = self.create_squircle(self._switch_w, self._switch_h, self._switch_r, colours.crimson)
        init_bg = self._crimson_bg if self.state else self._warped_bg
        self.new_image = init_bg
        if init_bg is not None:
            self.rect = self.create_image(0, 0, image=init_bg, anchor="nw")
        else:
            fill = colours.crimson if self.state else colours.warped
            self.rect = self.create_rectangle(0, 0, self._switch_w, self._switch_h, fill=fill, outline=self._outer_bg)

        self.switch_image = self._load_circle_knob()
        knob_x = (3 * self._switch_w // 4) if self.state else (self._switch_w // 4)
        if self.switch_image is not None:
            self.oval = self.create_image(knob_x, self._switch_h // 2, image=self.switch_image)
        else:
            r = max(10, int(round(self._switch_h * 0.36)))
            self.oval = self.create_oval(
                knob_x - r,
                self._switch_h // 2 - r,
                knob_x + r,
                self._switch_h // 2 + r,
                fill="#7F3F3F",
                outline="#3A1A1A",
            )
        self.bind("<Button-1>", self.toggle)

    def _load_circle_knob(self):
        circle_path = _resolve_asset_path("src/Images/netherrack_circle.png")
        # Prefer native tk.PhotoImage subsample(4, 4) at standard 46px height for crisp 40px knob
        if self._switch_h <= 52:
            try:
                raw = _create_tk_photo(circle_path, master=self)
                knob = raw.subsample(4, 4)
                self._keep_images.extend([raw, knob])
                return knob
            except Exception:
                pass
        diameter = max(24, int(round(self._switch_h * 0.86)))
        try:
            img = Image.open(circle_path).convert("RGBA")
            img = img.resize((diameter, diameter), _LANCZOS)
            knob = _create_pil_photo(img, master=self)
            self._keep_images.append(knob)
            return knob
        except Exception:
            try:
                raw = _create_tk_photo(circle_path, master=self)
                knob = raw.subsample(4, 4)
                self._keep_images.extend([raw, knob])
                return knob
            except Exception as exc:
                warnings.warn(f"Failed to load SlideSwitch knob texture '{circle_path}': {exc}", RuntimeWarning)
                return None

    def set_enabled(self, enabled: bool):
        self.enabled = bool(enabled)
        try:
            self.configure(cursor="hand2" if self.enabled else "arrow")
        except Exception:
            pass

    def toggle(self, event=None):
        """Flip between Crimson and Warped and notify callback."""
        if not self.enabled:
            return
        self.assign(WARPED if self.state else CRIMSON)
        if self.callback:
            self.callback()

    def assign(self, nylium_type: int):
        """Set switch visual and state synchronously without firing callback."""
        if nylium_type == WARPED:
            self.nylium_type = WARPED
            self.state = False
            self.new_image = self._warped_bg
            if self._warped_bg is not None:
                self.itemconfig(self.rect, image=self._warped_bg)
            else:
                self.itemconfig(self.rect, fill=colours.warped)
            self.coords(self.oval, self._switch_w // 4, self._switch_h // 2)
        else:
            self.nylium_type = CRIMSON
            self.state = True
            self.new_image = self._crimson_bg
            if self._crimson_bg is not None:
                self.itemconfig(self.rect, image=self._crimson_bg)
            else:
                self.itemconfig(self.rect, fill=colours.crimson)
            self.coords(self.oval, 3 * self._switch_w // 4, self._switch_h // 2)

    def create_squircle(self, width, height, radius, fill):
        try:
            image = Image.new("RGBA", (width, height), (0, 0, 0, 0))
            draw = ImageDraw.Draw(image)
            draw.rounded_rectangle([(0, 0), (width - 1, height - 1)], radius=radius, fill=fill, outline=self._outer_bg)
            photo = _create_pil_photo(image, master=self)
            self._keep_images.append(photo)
            return photo
        except Exception:
            return None


class PlayerlessCoreToolsApp:
    """Two-pane workbench for modelling and optimising playerless nether tree cores."""

    def __init__(
        self,
        container,
        window_id: int,
        layout_info: PlayerlessCore,
        *,
        host_window=None,
        embedded: bool = False,
        on_back: Optional[Callable[[], None]] = None,
        saved_state: Optional[dict] = None,
    ):
        self.container = container
        self.host_window = host_window if host_window is not None else container
        # Retain .master alias for compatibility
        self.master = self.host_window
        self.window_id = window_id
        self.embedded = embedded
        self.on_back = on_back
        self.L = layout_info
        self.D = DisplayInfo({}, {}, {}, {}, ())

        self.ui_scale = get_ui_scale(self.host_window)
        self._cleaned_up = False
        self._syncing_controls = False

        # Background scheduling & optimisation worker state
        self.update_job = None
        self._bc_recalc_job = None
        self._poll_job = None
        self._worker_thread: Optional[threading.Thread] = None
        self._cancel_event: Optional[threading.Event] = None
        self._pause_event: Optional[threading.Event] = None
        self._progress_queue: Optional[queue.Queue] = None
        self._is_optimising = False
        self._is_paused = False
        self._opt_start_time: float = 0.0
        self._paused_total_sec: float = 0.0
        self._pause_started_at: Optional[float] = None
        self._active_run_time: int = int(self.L.run_time)
        self._active_opt_mode: str = self.L.optimiser_mode
        self._last_progress_item: Optional[tuple] = None
        self._last_dist_data: Optional[PlayerlessCoreOutput] = None
        self._last_eval_ms: Optional[float] = None
        self._warped_notice_hidden = bool(self._get_pref("hide_warped_notice", False))
        self._show_wb_in_outputs = not bool(self._get_pref("hide_wb_in_outputs", False))
        self._disable_bm_check: bool = float(self.L.wb_per_fungus) >= UNCONSTRAINED_WB_THRESHOLD
        self._last_bm_cap: float = (
            BM_SLIDER_MAX if self._disable_bm_check else self._wb_to_bm(self.L.wb_per_fungus)
        )
        self._programmatic_wb_val: Optional[float] = None
        self._programmatic_bc_val: Optional[int] = None
        self._grid_zoom: float = 1.0
        self._dp_value: int = DEFAULT_DP
        self._include_cleared: bool = False
        self._active_job: Optional[BackgroundOptimisationJob] = None
        self._heatmap_preview_win: Optional[tk.Toplevel] = None
        self._optimal_gallery_win: Optional[tk.Toplevel] = None
        self._last_optimal_snapshot: Optional[dict] = None

        # Grid button matrix & tile image cache
        self.grid_buttons: List[List[tk.Button]] = []
        self.grid_states: List[List[int]] = []
        self._base_pil_tiles: Dict[str, Optional[Image.Image]] = {}
        self._tile_photo_cache: Dict[Tuple, object] = {}
        self._badge_rects: Dict[Tuple[int, int], Tuple[int, int, int, int]] = {}
        self._fallback_photos: Dict[str, object] = {}
        self._keep_images: List[object] = []
        self._utility_buttons: List[tk.Button] = []
        self._file_menu = None
        self._view_menu = None
        self._config_menu = None
        self._font_badge = None
        self._order_popup_menu: Optional[tk.Menu] = None
        self._order_popup_win: Optional[tk.Toplevel] = None
        self._order_popup_buttons: Dict[int, tk.Button] = {}
        self._order_popup_unbind = None
        self._unbind_mousewheel = None
        self._unbind_grid_zoom_wheel = None
        self._unbind_right_mousewheel = None
        self._destroy_bind_id = None
        self._focus_in_bind_id = None
        self._pref_listener = self._on_global_pref_change

        # Restore optional saved state before building reactive vars and widgets
        self._apply_saved_state(saved_state)

        # Reactive Tk variables
        self.length_var = tk.StringVar(value=str(self.L.size.length))
        self.width_var = tk.StringVar(value=str(self.L.size.width))
        self.cycles_var = tk.StringVar(value=str(self.L.cycles))
        self.wb_readout_var = tk.StringVar(
            value="Off" if self._disable_bm_check else f"{self._wb_to_bm(self.L.wb_per_fungus):.2f}"
        )
        self.disable_bm_check_var = tk.BooleanVar(value=bool(self._disable_bm_check))
        self.dp_var = tk.IntVar(value=self._dp_value)
        self.font_size_var = tk.StringVar(value=self._current_font_preset_title())
        self.language_var = tk.StringVar(value=_i18n.get_language())
        self.show_warped_notice_var = tk.BooleanVar(
            value=not bool(self._get_pref("hide_warped_notice", False))
        )
        self.hide_wb_in_outputs_var = tk.BooleanVar(value=not bool(self._show_wb_in_outputs))
        self.include_cleared_var = tk.BooleanVar(value=bool(self._include_cleared))
        self.grid_zoom_var = tk.StringVar(value=f"{int(round(self._grid_zoom * 100))}%")

        self.solver_key_var = tk.StringVar(value=self._normalize_solver(self.L.solver_type))
        self.solver_label_var = tk.StringVar(value=_i18n.tr(SOLVER_DISPLAY_NAMES[self.solver_key_var.get()]))
        self.optimiser_key_var = tk.StringVar(value=self._normalize_optimiser(self.L.optimiser_mode))
        self.optimiser_label_var = tk.StringVar(value=_i18n.tr(OPTIMISER_DISPLAY_NAMES[self.optimiser_key_var.get()]))
        rt_val, rt_unit = decompose_run_time(self.L.run_time)
        self._rt_unit = rt_unit
        self.rt_unit_buttons: Dict[str, tk.Button] = {}
        self.run_time_label_var = tk.StringVar(value=f"{rt_val} {rt_unit}")
        self.bc_effic_label_var = tk.StringVar(value=format_efficiency_label(self.L.blast_chamber_effic))

        self.progress_pct_var = tk.DoubleVar(value=0.0)
        self.progress_text_var = tk.StringVar(value="Ready.")
        self.alt_progress_pct_var = tk.DoubleVar(value=0.0)
        self.alt_progress_text_var = tk.StringVar(value="")
        self._alt_progress_visible: bool = False
        self.solver_est_headline_var = tk.StringVar(value="")
        self.solver_est_detail_var = tk.StringVar(value="")
        self.evals_status_var = tk.StringVar(value="Last calc: 0 evals")
        self.run_time_note_var = tk.StringVar(value="")
        self.bm_band_var = tk.StringVar(value="")
        self._bm_band_info: dict = {"feasible": False, "bm_min": None, "bm_max": None, "current_bm": None}

        self._font_scale_applied = self._font_scale()
        self._load_base_tile_images()
        self._configure_ttk_styles()
        self._build_ui()
        self.menu_bar = self._build_menu()
        self._sync_controls_from_layout()
        self.rebuild_grid()
        self.recalculate_all()
        self._reattach_background_optimisation()
        try:
            self._destroy_bind_id = self.container.bind("<Destroy>", self._on_container_destroy, add="+")
        except Exception:
            self._destroy_bind_id = None
        try:
            self._focus_in_bind_id = self.host_window.bind(
                "<FocusIn>", lambda _e: self._sync_hide_wb_pref_from_disk(), add="+"
            )
        except Exception:
            self._focus_in_bind_id = None
        sub_fn = getattr(_helpers_mod, "subscribe_preference_changes", None)
        if callable(sub_fn):
            try:
                sub_fn(self._pref_listener)
            except Exception:
                pass

    def _get_pref(self, key: str, default=None):
        """Read a persistent preference via helpers.get_preference if available."""
        fn = getattr(_helpers_mod, "get_preference", None)
        if callable(fn):
            try:
                return fn(key, default)
            except Exception:
                pass
        return default

    def _save_pref(self, key: str, value) -> None:
        """Persist a preference via helpers.save_preference if available."""
        fn = getattr(_helpers_mod, "save_preference", None)
        if callable(fn):
            try:
                fn(key, value)
            except Exception:
                pass

    def _font_scale(self) -> float:
        fn = getattr(_helpers_mod, "get_font_scale_factor", None)
        if callable(fn):
            try:
                val = float(fn())
                if val > 0:
                    return val
            except Exception:
                pass
        return 1.0

    def _scaled_font(self, family: str, size: int, *styles):
        fn = getattr(_helpers_mod, "scaled_font", None)
        if callable(fn):
            try:
                res = fn(family, size, *styles)
                if isinstance(res, tuple):
                    return res
            except TypeError:
                try:
                    res = fn((family, size, *styles) if styles else (family, size))
                    if isinstance(res, tuple):
                        return res
                except Exception:
                    pass
            except Exception:
                pass
        scaled_size = max(7, int(round(size * self._font_scale())))
        return (family, scaled_size, *styles) if styles else (family, scaled_size)

    @staticmethod
    def _current_font_preset_title() -> str:
        fn = getattr(_helpers_mod, "get_font_size_preset", None)
        if callable(fn):
            try:
                val = str(fn()).strip().capitalize()
                if val in ("Small", "Medium", "Large"):
                    return val
            except Exception:
                pass
        return "Medium"

    def _on_select_language(self, code: str):
        _i18n.set_language(code, persist=True)
        self.language_var.set(_i18n.get_language())
        for inst in list(all_program_instances.values()):
            fn = getattr(inst, "_on_global_pref_change", None)
            if callable(fn):
                try:
                    fn("language", _i18n.get_language())
                except Exception:
                    pass
        try:
            messagebox.showinfo(
                "Language",
                "Language updated. Restart Stemlight to apply it to windows that are already open.",
            )
        except Exception:
            pass

    def _on_select_font_size(self, preset: str):
        key = str(preset).strip().lower()
        title = key.capitalize()
        set_fn = getattr(_helpers_mod, "set_font_size_preset", None)
        if callable(set_fn):
            try:
                set_fn(key, persist=True)
            except TypeError:
                set_fn(key)
                self._save_pref("font_size", key)
            except Exception:
                pass
        else:
            self._save_pref("font_size", key)
        for inst in list(all_program_instances.values()):
            fn = getattr(inst, "_on_global_pref_change", None)
            if callable(fn):
                try:
                    fn("font_size", key)
                except Exception:
                    pass
        if self not in all_program_instances.values():
            try:
                self.font_size_var.set(title)
            except Exception:
                pass
            self._refresh_live_fonts()

    def _refresh_live_fonts(self) -> None:
        """Rescale visible UI fonts in place when the global font size preset changes."""
        new_scale = self._font_scale()
        prev_scale = getattr(self, "_font_scale_applied", new_scale) or 1.0
        self._font_scale_applied = new_scale
        self._configure_ttk_styles()

        root_widget = getattr(self, "container", None)
        if root_widget is not None:
            stack = [root_widget]
            seen = set()
            while stack:
                w = stack.pop()
                wid = id(w)
                if wid in seen:
                    continue
                seen.add(wid)
                try:
                    children = w.winfo_children()
                    if isinstance(children, (list, tuple)):
                        stack.extend(children)
                except Exception:
                    pass
                try:
                    spec = getattr(w, "_stemlight_base_font", None)
                    if spec is None:
                        cur_font = w.cget("font")
                        if not cur_font:
                            continue
                        if isinstance(cur_font, (tuple, list)) and len(cur_font) >= 2:
                            fam = str(cur_font[0])
                            sz = abs(int(cur_font[1]))
                            extra = tuple(cur_font[2:])
                        else:
                            from tkinter import font as tkfont
                            actual = tkfont.Font(font=cur_font).actual()
                            fam = str(actual.get("family", "Segoe UI"))
                            sz = abs(int(actual.get("size", 10)))
                            extra = ()
                        base_pt = max(6.0, float(sz) / float(prev_scale))
                        spec = (fam, base_pt, extra)
                        setattr(w, "_stemlight_base_font", spec)
                    fam, base_pt, extra = spec
                    new_pt = max(7, int(round(base_pt * new_scale)))
                    w.configure(font=(fam, new_pt, *extra) if extra else (fam, new_pt))
                except Exception:
                    pass

    def _apply_saved_state(self, saved_state: Optional[dict]):
        """Restore layout parameters and UI preferences from a saved state dict."""
        if not isinstance(saved_state, dict):
            return
        raw_size = saved_state.get("size")
        if isinstance(raw_size, Dimensions):
            rows, cols = raw_size.length, raw_size.width
        elif isinstance(raw_size, (tuple, list)) and len(raw_size) >= 2:
            rows, cols = raw_size[0], raw_size[1]
        elif isinstance(raw_size, dict):
            rows = raw_size.get("length", self.L.size.length)
            cols = raw_size.get("width", self.L.size.width)
        else:
            rows, cols = self.L.size.length, self.L.size.width
        rows = max(1, min(MAX_SIDE_LEN, int(rows)))
        cols = max(1, min(MAX_SIDE_LEN, int(cols)))
        self.L.size = Dimensions(rows, cols)

        if "cycles" in saved_state and saved_state["cycles"] is not None:
            self.L.cycles = max(1, min(SLIDER_MAX_CYCLES, int(saved_state["cycles"])))
        if "nylium_type" in saved_state and saved_state["nylium_type"] is not None:
            self.L.nylium_type = WARPED if int(saved_state["nylium_type"]) == WARPED else CRIMSON
        if "wb_per_fungus" in saved_state and saved_state["wb_per_fungus"] is not None:
            self.L.wb_per_fungus = max(20.0, round(float(saved_state["wb_per_fungus"]), 1))
        if "disable_bm_check" in saved_state and saved_state["disable_bm_check"] is not None:
            self._disable_bm_check = bool(saved_state["disable_bm_check"])
        else:
            self._disable_bm_check = float(self.L.wb_per_fungus) >= UNCONSTRAINED_WB_THRESHOLD
        if not self._disable_bm_check:
            self._last_bm_cap = self._wb_to_bm(self.L.wb_per_fungus)
        if "blast_chamber_effic" in saved_state and saved_state["blast_chamber_effic"] is not None:
            self.L.blast_chamber_effic = max(0.0, min(1.0, float(saved_state["blast_chamber_effic"])))
        if "run_time" in saved_state and saved_state["run_time"] is not None:
            self.L.run_time = max(1, int(saved_state["run_time"]))
        if "solver_type" in saved_state:
            self.L.solver_type = self._normalize_solver(saved_state["solver_type"])
        if "optimiser_mode" in saved_state:
            self.L.optimiser_mode = self._normalize_optimiser(saved_state["optimiser_mode"])

        if "blocked_blocks" in saved_state and saved_state["blocked_blocks"] is not None:
            self.L.blocked_blocks = [
                (int(b[0]), int(b[1]))
                for b in saved_state["blocked_blocks"]
                if isinstance(b, (tuple, list)) and len(b) >= 2 and 0 <= int(b[0]) < rows and 0 <= int(b[1]) < cols
            ]

        if "disp_coords" in saved_state and saved_state["disp_coords"] is not None:
            restored_disps = []
            base_ts = time.time()
            for idx, item in enumerate(saved_state["disp_coords"]):
                if isinstance(item, Dispenser):
                    d = item.copy()
                elif isinstance(item, dict):
                    d = Dispenser(
                        int(item["row"]),
                        int(item["col"]),
                        float(item.get("timestamp", base_ts + idx * 1e-4)),
                        int(item.get("cleared", UNCLEARED)),
                    )
                elif isinstance(item, (tuple, list)) and len(item) >= 4:
                    d = Dispenser(int(item[0]), int(item[1]), float(item[2]), int(item[3]))
                elif isinstance(item, (tuple, list)) and len(item) >= 2:
                    clr = int(item[2]) if len(item) >= 3 else UNCLEARED
                    d = Dispenser(int(item[0]), int(item[1]), base_ts + idx * 1e-4, clr)
                else:
                    continue
                if 0 <= d.row < rows and 0 <= d.col < cols:
                    restored_disps.append(d)
            restored_disps.sort(key=lambda d: d.timestamp)
            self.L.disp_coords = restored_disps
            self.L.num_disps = len(restored_disps)

        if "dp" in saved_state and saved_state["dp"] is not None:
            self._dp_value = max(1, min(5, int(saved_state["dp"])))
        if "_warped_notice_hidden" in saved_state or "warped_notice_hidden" in saved_state:
            hidden_val = saved_state.get("_warped_notice_hidden", saved_state.get("warped_notice_hidden"))
            self._warped_notice_hidden = bool(hidden_val)
        if "_grid_zoom" in saved_state or "grid_zoom" in saved_state:
            zoom_val = saved_state.get("_grid_zoom", saved_state.get("grid_zoom"))
            if zoom_val is not None:
                self._grid_zoom = round(max(0.5, min(2.0, float(zoom_val))), 2)
        if "include_cleared" in saved_state and saved_state["include_cleared"] is not None:
            self._include_cleared = bool(saved_state["include_cleared"])
        if (
            self._get_pref("hide_wb_in_outputs", None) is None
            and "show_wb_in_outputs" in saved_state
            and saved_state["show_wb_in_outputs"] is not None
        ):
            self._show_wb_in_outputs = bool(saved_state["show_wb_in_outputs"])
        if isinstance(saved_state.get("last_optimal_snapshot"), dict):
            snap = saved_state["last_optimal_snapshot"]
            if snap.get("layouts"):
                self._last_optimal_snapshot = snap

    def get_state(self) -> dict:
        """Return a serialisable snapshot of layout parameters and UI preferences."""
        try:
            dp = max(1, min(5, int(self.dp_var.get())))
        except Exception:
            dp = self._dp_value
        return {
            "size": (int(self.L.size.length), int(self.L.size.width)),
            "cycles": int(self.L.cycles),
            "nylium_type": int(self.L.nylium_type),
            "disp_coords": [
                (int(d.row), int(d.col), float(d.timestamp), int(d.cleared))
                for d in self.L.disp_coords
            ],
            "blocked_blocks": [(int(b[0]), int(b[1])) for b in self.L.blocked_blocks],
            "wb_per_fungus": float(self.L.wb_per_fungus),
            "disable_bm_check": bool(self._disable_bm_check),
            "blast_chamber_effic": float(self.L.blast_chamber_effic),
            "run_time": int(self.L.run_time),
            "solver_type": self._normalize_solver(self.L.solver_type),
            "optimiser_mode": self._normalize_optimiser(self.L.optimiser_mode),
            "dp": dp,
            "_warped_notice_hidden": bool(self._warped_notice_hidden),
            "show_wb_in_outputs": bool(self._show_wb_in_outputs),
            "_grid_zoom": float(self._grid_zoom),
            "include_cleared": bool(self._include_cleared),
            "last_optimal_snapshot": self._last_optimal_snapshot,
        }

    @staticmethod
    def _quantize_bm_step(bm_val: float) -> float:
        snapped = round(round(float(bm_val) / BM_SLIDER_STEP) * BM_SLIDER_STEP, 2)
        return max(BM_SLIDER_MIN, min(BM_SLIDER_MAX, snapped))

    @staticmethod
    def _wb_to_bm(wb_val: float) -> float:
        wb = float(wb_val)
        if wb <= WB_THRESHOLD_MIN + 1e-6:
            return BM_SLIDER_MIN
        if wb >= WB_THRESHOLD_MAX - 1e-6:
            return BM_SLIDER_MAX
        return max(BM_SLIDER_MIN, min(BM_SLIDER_MAX, round(wb / WARTS_PER_BM, 2)))

    @staticmethod
    def _bm_to_wb(bm_val: float) -> float:
        val = round(float(bm_val), 2)
        if val <= BM_SLIDER_MIN:
            return WB_THRESHOLD_MIN
        if val >= BM_SLIDER_MAX:
            return WB_THRESHOLD_MAX
        return max(WB_THRESHOLD_MIN, min(WB_THRESHOLD_MAX, round(val * WARTS_PER_BM, 2)))

    def _on_container_destroy(self, event=None):
        if event is None or getattr(event, "widget", None) is self.container:
            self.cleanup()

    @staticmethod
    def _normalize_solver(value: Optional[str]) -> str:
        return value if value in SOLVER_DISPLAY_NAMES else DEFAULT_SOLVER

    @staticmethod
    def _normalize_optimiser(value: Optional[str]) -> str:
        return value if value in OPTIMISER_DISPLAY_NAMES else DEFAULT_OPTIMISER

    def _pad(self, base: int) -> int:
        return max(2, int(round(base * self.ui_scale)))

    def _load_base_tile_images(self):
        for key, rel_path in _TILE_TEXTURE_PATHS.items():
            full_path = _resolve_asset_path(rel_path)

            native_photo = None
            try:
                raw_photo = _create_tk_photo(full_path, master=self.host_window)
                native_photo = raw_photo.subsample(3, 3)
                self._keep_images.extend([raw_photo, native_photo])
            except Exception:
                native_photo = None

            pil_img = None
            try:
                pil_img = Image.open(full_path).convert("RGBA")
            except Exception:
                pil_img = None
            self._base_pil_tiles[key] = pil_img

            if native_photo is None and pil_img is not None:
                try:
                    resized = pil_img.resize((NATIVE_TILE_PX, NATIVE_TILE_PX), _NEAREST)
                    native_photo = _create_pil_photo(resized, master=self.host_window)
                    self._keep_images.append(native_photo)
                except Exception:
                    native_photo = None

            self._fallback_photos[key] = native_photo
            if native_photo is None and pil_img is None:
                warnings.warn(f"Failed to load tile texture '{rel_path}' from '{full_path}'", RuntimeWarning)

    def _configure_ttk_styles(self):
        try:
            style = ttk.Style(self.host_window)
            try:
                existing_elems = set(style.element_names())
            except Exception:
                existing_elems = set()
            # Use clam elements for Stemlight.TCombobox so Windows native theme doesn't force a white background,
            # without mutating the process-wide ttk theme via style.theme_use("clam").
            try:
                if "Stemlight.Combobox.field" not in existing_elems:
                    style.element_create("Stemlight.Combobox.field", "from", "clam", "Combobox.field")
                if "Stemlight.Combobox.downarrow" not in existing_elems:
                    style.element_create("Stemlight.Combobox.downarrow", "from", "clam", "Combobox.downarrow")
                style.layout(
                    "Stemlight.TCombobox",
                    [
                        (
                            "Stemlight.Combobox.field",
                            {
                                "sticky": "nswe",
                                "children": [
                                    ("Stemlight.Combobox.downarrow", {"side": "right", "sticky": "ns"}),
                                    (
                                        "Combobox.padding",
                                        {
                                            "expand": "1",
                                            "sticky": "nswe",
                                            "children": [
                                                ("Combobox.textarea", {"sticky": "nswe"}),
                                            ],
                                        },
                                    ),
                                ],
                            },
                        )
                    ],
                )
            except Exception:
                pass
            style.configure(
                "Stemlight.TCombobox",
                fieldbackground=colours.bg_widget,
                background=colours.dark_blue_grey,
                foreground=colours.fg,
                arrowcolor=colours.fg,
                bordercolor=colours.bg_widget,
                lightcolor=colours.bg_widget,
                darkcolor=colours.bg_widget,
                selectbackground=colours.bg_widget,
                selectforeground=colours.fg,
            )
            style.map(
                "Stemlight.TCombobox",
                fieldbackground=[
                    ("disabled", colours.off_black),
                    ("readonly", colours.bg_widget),
                    ("active", colours.bg_widget),
                ],
                foreground=[("disabled", DISABLED_FG), ("readonly", colours.fg), ("active", colours.fg)],
                background=[
                    ("disabled", colours.off_black),
                    ("active", "#3A4E61"),
                    ("readonly", colours.dark_blue_grey),
                ],
                selectbackground=[("readonly", colours.bg_widget)],
                selectforeground=[("readonly", colours.fg)],
            )
            try:
                self.host_window.option_add("*TCombobox*Listbox.background", colours.bg_widget)
                self.host_window.option_add("*TCombobox*Listbox.foreground", colours.fg)
                self.host_window.option_add("*TCombobox*Listbox.selectBackground", colours.dark_blue_grey)
                self.host_window.option_add("*TCombobox*Listbox.selectForeground", colours.fg)
            except Exception:
                pass
            style.configure(
                "Stemlight.Horizontal.TProgressbar",
                troughcolor=colours.bg,
                background=colours.crimson,
                bordercolor=colours.bg_widget,
                lightcolor=colours.crimson,
                darkcolor=colours.crimson,
                thickness=max(10, int(round(12 * self.ui_scale))),
            )
        except Exception:
            pass

    def _base_tile_size(self, rows: int, cols: int) -> int:
        span = max(rows, cols)
        if span <= MAX_NATIVE_TILE_GRID:
            return NATIVE_TILE_PX
        avail = int(round(424 * self.ui_scale))
        return max(MIN_TILE_PX, min(NATIVE_TILE_PX, avail // span))

    def _compute_tile_size(self, rows: int, cols: int) -> int:
        base_px = self._base_tile_size(rows, cols)
        zoom = max(0.5, min(2.0, float(getattr(self, "_grid_zoom", 1.0))))
        return max(16, int(round(base_px * zoom)))

    def _get_pil_tile(
        self, tile_kind: str, tile_px: int, order_num: Optional[int] = None, corner: str = "br"
    ) -> Optional[Image.Image]:
        """Return a Pillow RGBA sprite for tile_kind at tile_px (with optional order badge)."""
        base = self._base_pil_tiles.get(tile_kind)
        if base is None:
            return None
        tile_img = base.resize((tile_px, tile_px), _NEAREST)
        if order_num is not None:
            tile_img = self._composite_order_badge(tile_img, order_num, tile_px, corner=corner)
        return tile_img

    def _get_tile_photo(self, tile_kind: str, tile_px: int, order_num: Optional[int] = None):
        key = (tile_kind, tile_px, order_num)
        if key in self._tile_photo_cache:
            return self._tile_photo_cache[key]

        # Match HEAD's exact 54x54 subsample(3, 3) native PhotoImage for unbadged <=8x8 tiles
        if tile_px == NATIVE_TILE_PX and order_num is None:
            native = self._fallback_photos.get(tile_kind)
            if native is not None:
                self._tile_photo_cache[key] = native
                return native

        base = self._base_pil_tiles.get(tile_kind)
        if base is not None:
            try:
                tile_img = base.resize((tile_px, tile_px), _NEAREST)
                if order_num is not None:
                    tile_img = self._composite_order_badge(tile_img, order_num, tile_px)
                photo = _create_pil_photo(tile_img, master=self.host_window)
                self._tile_photo_cache[key] = photo
                self._keep_images.append(photo)
                return photo
            except Exception:
                pass

        fallback = self._fallback_photos.get(tile_kind)
        if fallback is not None:
            self._tile_photo_cache[key] = fallback
            return fallback

        rel_path = _TILE_TEXTURE_PATHS.get(tile_kind)
        if rel_path:
            try:
                raw_photo = _create_tk_photo(_resolve_asset_path(rel_path), master=self.host_window)
                photo = raw_photo.subsample(3, 3)
                self._fallback_photos[tile_kind] = photo
                self._tile_photo_cache[key] = photo
                self._keep_images.extend([raw_photo, photo])
                return photo
            except Exception:
                pass
        return None

    @staticmethod
    def _measure_order_badge(
        order_num: int, tile_px: int, corner: str = "br", draw_obj=None, compact: bool = False
    ) -> Tuple[int, int, int, int, int, int, int, int, object, str]:
        """Compute local badge box & text placement inside a tile_px x tile_px tile for corner ('br'|'tl'|'tr'|'bl')."""
        text = str(order_num)
        if compact and tile_px < 34:
            min_font = 9 if tile_px < 28 else 11
            font_px = max(min_font, int(round(tile_px * 0.34)))
            pad_x = 2 if tile_px < 28 else 3
            pad_y = 1 if tile_px < 28 else 2
        else:
            font_px = max(13, int(round(tile_px * 0.28)))
            pad_x = max(3, int(round(tile_px * 0.06)))
            pad_y = max(2, int(round(tile_px * 0.05)))
        font_obj = _load_badge_font(font_px)
        try:
            if draw_obj is None:
                probe = Image.new("RGBA", (tile_px, tile_px), (0, 0, 0, 0))
                draw_obj = ImageDraw.Draw(probe)
            bbox = draw_obj.textbbox((0, 0), text, font=font_obj)
            tw = max(1, bbox[2] - bbox[0])
            th = max(1, bbox[3] - bbox[1])
            ox, oy = bbox[0], bbox[1]
        except Exception:
            tw, th = 7 * len(text), font_px
            ox, oy = 0, 0
        bw = tw + 2 * pad_x
        bh = th + 2 * pad_y
        if corner == "tl":
            x0, y0 = 1, 1
            x1, y1 = min(tile_px - 1, x0 + bw), min(tile_px - 1, y0 + bh)
        elif corner == "tr":
            x1, y0 = tile_px - 1, 1
            x0, y1 = max(0, x1 - bw), min(tile_px - 1, y0 + bh)
        elif corner == "bl":
            x0, y1 = 1, tile_px - 1
            x1, y0 = min(tile_px - 1, x0 + bw), max(0, y1 - bh)
        else:  # "br"
            x1, y1 = tile_px - 1, tile_px - 1
            x0, y0 = max(0, x1 - bw), max(0, y1 - bh)
        return x0, y0, x1, y1, ox, oy, pad_x, pad_y, font_obj, text

    def _composite_order_badge(
        self, tile_img: Image.Image, order_num: int, tile_px: int, corner: str = "br"
    ) -> Image.Image:
        img = tile_img.copy()
        draw = ImageDraw.Draw(img)
        x0, y0, x1, y1, ox, oy, pad_x, pad_y, font_obj, text = self._measure_order_badge(
            order_num, tile_px, corner=corner, draw_obj=draw
        )
        if corner == "br":
            self._badge_rects[(tile_px, int(order_num))] = (x0, y0, x1, y1)
        draw.rectangle([(x0, y0), (x1, y1)], fill=(16, 16, 18, 235), outline=(95, 95, 100, 255))
        draw.text((x0 + pad_x - ox, y0 + pad_y - oy), text, fill=(248, 248, 248, 255), font=font_obj)
        return img

    def _build_menu(self):
        menu_font = self._scaled_font("Segoe UI", 10)
        click_menu_cls = getattr(_helpers_mod, "ClickMenuBar", None)
        toolbar = None
        used_click_menu = False
        if callable(click_menu_cls):
            try:
                toolbar = click_menu_cls(
                    self.host_window,
                    bg=CARD_BG,
                    fg=colours.fg,
                    active_bg=colours.bg_widget,
                )
                used_click_menu = True
            except TypeError:
                try:
                    toolbar = click_menu_cls(self.host_window)
                    used_click_menu = True
                except Exception:
                    toolbar = None
            except Exception:
                toolbar = None
        if toolbar is None:
            toolbar = tk.Menu(self.host_window)

        menu_master = self.host_window if used_click_menu else toolbar
        file_menu = tk.Menu(menu_master, tearoff=0, font=menu_font)
        toolbar.add_cascade(label="File", menu=file_menu)
        if self.on_back is not None:
            file_menu.add_command(label="Back to Main Menu", accelerator="Alt+Left", command=self.on_back)
            file_menu.add_separator()
        file_menu.add_command(label="Import Layout...", command=self.import_layout)
        file_menu.add_command(label="Export Layout...", command=self.export_layout)
        file_menu.add_command(label="Preview Heatmap...", command=self.preview_heatmap)
        file_menu.add_command(label="Export Custom Heatmaps...", command=self.export_heatmaps)
        file_menu.add_separator()
        file_menu.add_command(
            label="Exit" if self.embedded else "Close Window",
            command=self._handle_file_exit,
        )

        view_menu = tk.Menu(menu_master, tearoff=0, font=menu_font)
        toolbar.add_cascade(label="View", menu=view_menu)
        view_menu.add_command(
            label="Optimal Layouts...",
            command=self.reopen_last_optimal_layouts,
            state=tk.NORMAL if self._last_optimal_snapshot else tk.DISABLED,
        )

        config_menu = tk.Menu(
            menu_master,
            tearoff=0,
            font=menu_font,
            postcommand=self._sync_config_menu_from_disk,
        )
        toolbar.add_cascade(label="Config", menu=config_menu)

        solver_menu = tk.Menu(config_menu, tearoff=0, font=menu_font)
        config_menu.add_cascade(label="Foliage Model", menu=solver_menu)
        for key in _SOLVER_KEY_ORDER:
            solver_menu.add_radiobutton(
                label=SOLVER_DISPLAY_NAMES[key],
                variable=self.solver_key_var,
                value=key,
                command=lambda k=key: self.select_solver(k, defer_recalc=True),
            )

        opt_menu = tk.Menu(config_menu, tearoff=0, font=menu_font)
        config_menu.add_cascade(label="Optimiser Mode", menu=opt_menu)
        for key in _OPTIMISER_KEY_ORDER:
            opt_menu.add_radiobutton(
                label=OPTIMISER_DISPLAY_NAMES[key],
                variable=self.optimiser_key_var,
                value=key,
                command=lambda k=key: self.select_optimiser_mode(k),
            )

        dp_menu = tk.Menu(config_menu, tearoff=0, font=menu_font)
        config_menu.add_cascade(label="Decimal Places", menu=dp_menu)
        for dp in range(1, 6):
            dp_menu.add_radiobutton(
                label=str(dp),
                variable=self.dp_var,
                value=dp,
                command=lambda d=dp: self.set_decimal_places(d),
            )

        font_menu = tk.Menu(config_menu, tearoff=0, font=menu_font)
        config_menu.add_cascade(label="Font Size", menu=font_menu)
        for preset in ("Small", "Medium", "Large"):
            font_menu.add_radiobutton(
                label=preset,
                variable=self.font_size_var,
                value=preset,
                command=lambda p=preset: self._on_select_font_size(p),
            )

        language_menu = tk.Menu(config_menu, tearoff=0, font=menu_font)
        config_menu.add_cascade(label="Language", menu=language_menu)
        for code, name in _i18n.LANGUAGES.items():
            language_menu.add_radiobutton(
                label=name,
                variable=self.language_var,
                value=code,
                command=lambda c=code: self._on_select_language(c),
            )

        config_menu.add_separator()
        config_menu.add_checkbutton(
            label="Show Warped Notice",
            variable=self.show_warped_notice_var,
            command=self._toggle_show_warped_notice_pref,
        )
        config_menu.add_checkbutton(
            label="Hide Wart Blocks in Output",
            variable=self.hide_wb_in_outputs_var,
            command=self._toggle_hide_wb_in_outputs_pref,
        )

        help_menu = tk.Menu(menu_master, tearoff=0, font=menu_font)
        toolbar.add_cascade(label="Help", menu=help_menu)
        help_menu.add_command(label="What's this Tool For?", command=self.show_info_message)
        help_menu.add_command(label="How to Use this Tool", command=self.show_use_message)
        help_menu.add_command(label="Advanced Features", command=self.show_advanced_features)

        self._file_menu = file_menu
        self._view_menu = view_menu
        self._config_menu = config_menu
        return toolbar

    def _handle_file_exit(self):
        if self.embedded:
            try:
                self.host_window.destroy()
            except Exception:
                pass
        else:
            self.cleanup()
            try:
                self.host_window.destroy()
            except Exception:
                pass

    def _build_card(self, parent, title: str, accent: str = HEADER_BG):
        card = tk.Frame(parent, bg=CARD_BG, highlightbackground=CARD_BORDER, highlightthickness=1)
        header = tk.Frame(card, bg=accent)
        header.pack(fill=tk.X)
        tk.Label(
            header,
            text=title,
            bg=accent,
            fg=colours.fg,
            font=self._scaled_font("Segoe UI Semibold", 10),
            anchor="w",
            padx=self._pad(10),
            pady=self._pad(5),
        ).pack(side=tk.LEFT, fill=tk.X, expand=True)
        body = tk.Frame(card, bg=CARD_BG, padx=self._pad(10), pady=self._pad(8))
        body.pack(fill=tk.BOTH, expand=True)
        return card, body

    def _build_ui(self):
        self.container.configure(bg=colours.bg)
        header = create_view_header(
            self.container,
            "Playerless Core Tools",
            on_back=self.on_back,
            bg=colours.bg,
            bar_bg=CARD_BG,
            border_bg=CARD_BORDER,
            fg=colours.fg,
            btn_bg=colours.bg_widget,
        )
        header.pack(fill=tk.X, padx=self._pad(8), pady=(self._pad(6), self._pad(4)))

        # Quick file actions on the right of the header bar
        for attr_name, text, cmd in [
            ("reset_all_btn", "Reset All", lambda: self.reset_all()),
            ("export_yaml_btn", "Export YAML", self.export_layout),
            ("import_yaml_btn", "Import YAML", self.import_layout),
        ]:
            btn = tk.Button(
                header,
                text=text,
                command=cmd,
                bg=colours.bg_widget,
                fg=colours.fg,
                activebackground="#444443",
                activeforeground=colours.fg,
                relief=tk.RAISED,
                bd=2,
                highlightthickness=0,
                font=self._scaled_font("Segoe UI Semibold", 9),
                padx=self._pad(9),
                pady=self._pad(3),
                cursor="hand2",
            )
            btn.pack(side=tk.RIGHT, padx=(self._pad(4), self._pad(4)), pady=self._pad(5))
            setattr(self, attr_name, btn)
            self._utility_buttons.append(btn)

        def _shift_export(_event=None):
            self.export_layout_to_clipboard()
            return "break"

        def _shift_import(_event=None):
            self.import_layout_from_clipboard()
            return "break"

        self.export_yaml_btn.bind("<Shift-ButtonRelease-1>", _shift_export, add="+")
        self.import_yaml_btn.bind("<Shift-ButtonRelease-1>", _shift_import, add="+")
        ToolTip(self.export_yaml_btn, "Click: save layout to a YAML file.\nShift+Click: copy layout YAML to clipboard.")
        ToolTip(self.import_yaml_btn, "Click: load layout from a YAML file.\nShift+Click: paste layout YAML from clipboard.")

        # Two-column workspace container (fixed non-elastic right pane width so divider never shifts)
        right_w = int(round(395 * self.ui_scale))
        self.workspace = tk.Frame(self.container, bg=colours.bg)
        self.workspace.pack(fill=tk.BOTH, expand=True, padx=self._pad(8), pady=(0, self._pad(8)))
        self.workspace.grid_columnconfigure(0, weight=1, minsize=int(round(460 * self.ui_scale)))
        self.workspace.grid_columnconfigure(1, weight=0, minsize=right_w)
        self.workspace.grid_rowconfigure(0, weight=1)

        self._build_left_pane()
        self._build_right_pane()

    def _build_left_pane(self):
        self.left_pane = tk.Frame(self.workspace, bg=colours.bg)
        self.left_pane.grid(row=0, column=0, sticky="nsew", padx=(0, self._pad(6)))
        self.left_pane.grid_columnconfigure(0, weight=1)
        self.left_pane.grid_rowconfigure(1, weight=1)

        # Top control strip card (Length, Width, Cycles, Nylium switch, Reset Grid)
        top_card = tk.Frame(self.left_pane, bg=CARD_BG, highlightbackground=CARD_BORDER, highlightthickness=1)
        top_card.grid(row=0, column=0, sticky="ew", pady=(0, self._pad(6)))

        dims_row = tk.Frame(top_card, bg=CARD_BG, padx=self._pad(10), pady=self._pad(7))
        dims_row.pack(fill=tk.X)

        self.row_spin = self._make_stepper(
            dims_row,
            "Length:",
            self.length_var,
            1,
            MAX_SIDE_LEN,
            self._on_dimension_edit,
            tooltip_text="Nylium platform length (1-11 blocks).",
        )
        self.col_spin = self._make_stepper(
            dims_row,
            "Width:",
            self.width_var,
            1,
            MAX_SIDE_LEN,
            self._on_dimension_edit,
            tooltip_text="Nylium platform width (1-11 blocks).",
        )
        self.cycles_spin = self._make_stepper(
            dims_row,
            "Cycles:",
            self.cycles_var,
            1,
            SLIDER_MAX_CYCLES,
            self._on_cycles_edit,
            tooltip_text="Number of dispenser activation cycles before reset (1-20).",
        )

        self.reset_grid_btn = tk.Button(
            dims_row,
            text="Reset Grid",
            command=lambda: self.reset_grid(remove_blocked=True),
            bg=colours.dark_orange,
            fg=BTN_DARK_FG,
            activebackground="#EC5B26",
            activeforeground=BTN_DARK_FG,
            relief=tk.RAISED,
            bd=2,
            highlightthickness=0,
            font=self._scaled_font("Segoe UI Semibold", 9),
            padx=self._pad(10),
            pady=self._pad(3),
            cursor="hand2",
        )
        self.reset_grid_btn.pack(side=tk.RIGHT, padx=(self._pad(6), 0))
        self.reset_grid_btn.bind("<Shift-Button-1>", self._on_shift_reset)
        ToolTip(self.reset_grid_btn, "Clear placed dispensers & blocked blocks.\nShift-click: reset all parameters too.")

        # Second row inside top card: Nylium switch with explicit Crimson / Warped labels
        nylium_row = tk.Frame(top_card, bg=CARD_BG, padx=self._pad(10))
        nylium_row.pack(fill=tk.X, pady=(0, self._pad(7)))

        tk.Label(
            nylium_row,
            text="Nylium Platform:",
            bg=CARD_BG,
            fg=colours.fg,
            font=self._scaled_font("Segoe UI Semibold", 10),
        ).pack(side=tk.LEFT, padx=(0, self._pad(10)))

        self.warped_lbl = tk.Label(
            nylium_row,
            text="Warped",
            bg=CARD_BG,
            fg=MUTED_FG,
            font=self._scaled_font("Segoe UI Semibold", 10),
            cursor="hand2",
        )
        self.warped_lbl.pack(side=tk.LEFT, padx=(0, self._pad(6)))
        self.warped_lbl.bind("<Button-1>", lambda _e: self._set_nylium_and_refresh(WARPED))

        self.nylium_switch = SlideSwitch(
            nylium_row,
            callback=self.update_nylium_type,
            ui_scale=self.ui_scale,
            initial_state=self.L.nylium_type,
            bg=CARD_BG,
        )
        self.nylium_switch.pack(side=tk.LEFT)

        self.crimson_lbl = tk.Label(
            nylium_row,
            text="Crimson",
            bg=CARD_BG,
            fg=colours.fg,
            font=self._scaled_font("Segoe UI Semibold", 10),
            cursor="hand2",
        )
        self.crimson_lbl.pack(side=tk.LEFT, padx=(self._pad(6), self._pad(10)))
        self.crimson_lbl.bind("<Button-1>", lambda _e: self._set_nylium_and_refresh(CRIMSON))

        # Grid viewport card with H/V scrollbars for grids up to 11x11
        grid_card = tk.Frame(
            self.left_pane,
            bg=CARD_BG,
            highlightbackground=CARD_BORDER,
            highlightthickness=1,
            width=int(round(460 * self.ui_scale)),
            height=int(round(310 * self.ui_scale)),
        )
        grid_card.grid(row=1, column=0, sticky="nsew", pady=(0, self._pad(6)))
        grid_card.grid_propagate(False)
        grid_card.grid_rowconfigure(0, weight=1)
        grid_card.grid_columnconfigure(0, weight=1)

        self.grid_canvas = tk.Canvas(grid_card, bg=colours.bg, highlightthickness=0)
        self.grid_vbar = tk.Scrollbar(grid_card, orient="vertical", command=self.grid_canvas.yview)
        self.grid_hbar = tk.Scrollbar(grid_card, orient="horizontal", command=self.grid_canvas.xview)
        self.grid_canvas.configure(yscrollcommand=self.grid_vbar.set, xscrollcommand=self.grid_hbar.set)

        self.grid_canvas.grid(row=0, column=0, sticky="nsew", padx=self._pad(6), pady=self._pad(6))
        self.grid_vbar.grid(row=0, column=1, sticky="ns")
        self.grid_hbar.grid(row=1, column=0, sticky="ew")

        self.grid_holder = tk.Frame(self.grid_canvas, bg=colours.bg)
        self.grid_frame = tk.Frame(self.grid_holder, bg=colours.bg)
        self.grid_frame.pack(padx=self._pad(10), pady=self._pad(10))
        self.grid_window_id = self.grid_canvas.create_window((0, 0), window=self.grid_holder, anchor="nw")

        self.grid_holder.bind("<Configure>", self._on_grid_content_configure)
        self.grid_canvas.bind("<Configure>", self._center_grid_in_canvas)
        self._unbind_mousewheel = bind_canvas_mousewheel(grid_card, self.grid_canvas)
        self._unbind_grid_zoom_wheel = self._bind_grid_zoom_wheel(self.grid_canvas)

        grid_footer = tk.Frame(grid_card, bg=CARD_BG)
        grid_footer.grid(row=2, column=0, columnspan=2, sticky="ew")

        self.legend_lbl = tk.Label(
            grid_footer,
            text="Left-click: Dispenser   \u2022   Right-click: Inspect Block\nMiddle (or Ctrl+click): Cleared / Blocked",
            bg=CARD_BG,
            fg=MUTED_FG,
            font=self._scaled_font("Segoe UI", 9),
            wraplength=int(round(440 * self.ui_scale)),
            pady=self._pad(4),
        )
        self.legend_lbl.pack(side=tk.LEFT, fill=tk.X, expand=True)

        zoom_box = tk.Frame(grid_footer, bg=CARD_BG)
        zoom_box.pack(side=tk.RIGHT, padx=(self._pad(4), self._pad(6)), pady=self._pad(3))
        zoom_btn_kwargs = dict(
            bg=colours.bg_widget,
            fg=colours.fg,
            activebackground="#444443",
            activeforeground=colours.fg,
            relief=tk.RAISED,
            bd=2,
            highlightthickness=0,
            font=self._scaled_font("Segoe UI Semibold", 8),
            pady=1,
            cursor="hand2",
        )
        self.zoom_out_btn = tk.Button(
            zoom_box,
            text="-",
            width=2,
            padx=self._pad(2),
            command=lambda: self._adjust_grid_zoom(-0.1),
            **zoom_btn_kwargs,
        )
        self.zoom_out_btn.pack(side=tk.LEFT, padx=1)
        self.zoom_reset_btn = tk.Button(
            zoom_box,
            textvariable=self.grid_zoom_var,
            width=5,
            padx=self._pad(3),
            command=lambda: self.set_grid_zoom(1.0),
            **zoom_btn_kwargs,
        )
        self.zoom_reset_btn.pack(side=tk.LEFT, padx=1)
        self.zoom_in_btn = tk.Button(
            zoom_box,
            text="+",
            width=2,
            padx=self._pad(2),
            command=lambda: self._adjust_grid_zoom(0.1),
            **zoom_btn_kwargs,
        )
        self.zoom_in_btn.pack(side=tk.LEFT, padx=1)
        self._utility_buttons.extend([self.zoom_out_btn, self.zoom_reset_btn, self.zoom_in_btn])
        ToolTip(self.zoom_out_btn, "Zoom grid out (or Ctrl+MouseWheel down).")
        ToolTip(self.zoom_reset_btn, "Reset grid zoom to 100%.")
        ToolTip(self.zoom_in_btn, "Zoom grid in (or Ctrl+MouseWheel up).")

        # Warped inline notice (compact fixed-width strip in row 2 ONLY when Nylium == WARPED)
        self.warped_notice_frame = tk.Frame(
            self.left_pane,
            bg=CARD_BG,
            highlightbackground=colours.dark_orange,
            highlightthickness=1,
            padx=self._pad(8),
            pady=self._pad(4),
        )
        notice_hdr = tk.Frame(self.warped_notice_frame, bg=CARD_BG)
        notice_hdr.pack(fill=tk.X)
        tk.Label(
            notice_hdr,
            text="Warped Nylium Optimisation Note",
            bg=CARD_BG,
            fg="#F5B089",
            font=self._scaled_font("Segoe UI Semibold", 9),
            anchor="w",
        ).pack(side=tk.LEFT)

        def _make_notice_btn(label: str, cmd, padx_right: int = 0) -> tk.Button:
            btn = tk.Button(
                notice_hdr,
                text=label,
                command=cmd,
                bg=colours.bg_widget,
                fg=colours.fg,
                activebackground="#444443",
                activeforeground=colours.fg,
                relief=tk.RAISED,
                bd=2,
                highlightthickness=0,
                font=self._scaled_font("Segoe UI", 8),
                padx=self._pad(6),
                pady=0,
                cursor="hand2",
            )
            btn.pack(side=tk.RIGHT, padx=(0, padx_right))
            self._utility_buttons.append(btn)
            return btn

        self.warped_hide_btn = _make_notice_btn("Hide", self._hide_warped_notice)
        self.warped_dont_show_btn = _make_notice_btn(
            "Don't show again",
            self._dont_show_warped_notice_again,
            padx_right=self._pad(4),
        )

        self.warped_notice_body_lbl = tk.Label(
            self.warped_notice_frame,
            text=(
                "Native Warped uses Simulated Annealing (which tries different firing orders across runs), "
                "so it shows a subset of optimal layouts rather than all optimal layouts like Exact Branch-and-Bound (which uses Crimson). "
                "Crimson also produces more fungi for most multi-dispenser/multi-cycle layouts."
            ),
            bg=CARD_BG,
            fg=MUTED_FG,
            font=self._scaled_font("Segoe UI", 8),
            wraplength=int(round(610 * self.ui_scale)),
            justify=tk.LEFT,
            anchor="w",
        )
        self.warped_notice_body_lbl.pack(fill=tk.X, pady=(self._pad(2), 0))
        self.warped_notice_frame.bind(
            "<Configure>",
            lambda e: self.warped_notice_body_lbl.configure(
                wraplength=max(int(round(320 * self.ui_scale)), int(e.width) - self._pad(18))
            ),
            add="+",
        )

        # Action & Progress Card
        action_card = tk.Frame(self.left_pane, bg=CARD_BG, highlightbackground=CARD_BORDER, highlightthickness=1)
        action_card.grid(row=3, column=0, sticky="ew")

        btn_row = tk.Frame(action_card, bg=CARD_BG, padx=self._pad(10), pady=self._pad(8))
        btn_row.pack(fill=tk.X)

        self.optimise_button = tk.Button(
            btn_row,
            text="Optimise",
            command=self.optimise,
            bg=colours.crimson,
            fg=BTN_DARK_FG,
            activebackground="#B51B1B",
            activeforeground=BTN_DARK_FG,
            relief=tk.RAISED,
            bd=2,
            highlightthickness=0,
            font=self._scaled_font("Segoe UI Semibold", 10),
            padx=self._pad(11),
            pady=self._pad(5),
            cursor="hand2",
        )
        self.optimise_button.pack(side=tk.LEFT, padx=(0, self._pad(5)))

        self.pause_button = tk.Button(
            btn_row,
            text="Pause",
            command=self.toggle_pause_optimisation,
            bg="#222220",
            fg="#585856",
            disabledforeground="#585856",
            activebackground="#358CE6",
            activeforeground=BTN_DARK_FG,
            relief=tk.RAISED,
            bd=2,
            highlightthickness=0,
            font=self._scaled_font("Segoe UI Semibold", 10),
            padx=self._pad(10),
            pady=self._pad(5),
            state=tk.DISABLED,
            cursor="arrow",
        )
        self.pause_button.pack(side=tk.LEFT, padx=(0, self._pad(5)))

        self.cancel_button = tk.Button(
            btn_row,
            text="Cancel",
            command=self.cancel_optimisation,
            bg=colours.bg_widget,
            fg=DISABLED_FG,
            activebackground=colours.dark_orange,
            activeforeground=BTN_DARK_FG,
            relief=tk.RAISED,
            bd=2,
            highlightthickness=0,
            font=self._scaled_font("Segoe UI Semibold", 10),
            padx=self._pad(10),
            pady=self._pad(5),
            state=tk.DISABLED,
            cursor="arrow",
        )
        self.cancel_button.pack(side=tk.LEFT, padx=(0, self._pad(5)))

        self.preview_heatmap_button = tk.Button(
            btn_row,
            text="Preview Heatmap",
            command=self.preview_heatmap,
            bg="#4DA6FF",
            fg=BTN_DARK_FG,
            disabledforeground=BTN_DARK_FG,
            activebackground="#358CE6",
            activeforeground=BTN_DARK_FG,
            relief=tk.RAISED,
            bd=2,
            highlightthickness=0,
            font=self._scaled_font("Segoe UI Semibold", 10),
            padx=self._pad(9),
            pady=self._pad(5),
            cursor="hand2",
        )
        self.preview_heatmap_button.pack(side=tk.LEFT, padx=(0, self._pad(5)))

        self.heatmap_button = tk.Button(
            btn_row,
            text="Export Heatmap",
            command=self.export_heatmaps,
            bg=colours.aqua_green,
            fg=BTN_DARK_FG,
            disabledforeground=BTN_DARK_FG,
            activebackground="#009574",
            activeforeground=BTN_DARK_FG,
            relief=tk.RAISED,
            bd=2,
            highlightthickness=0,
            font=self._scaled_font("Segoe UI Semibold", 10),
            padx=self._pad(9),
            pady=self._pad(5),
            cursor="hand2",
        )
        self.heatmap_button.pack(side=tk.LEFT)

        prog_box = tk.Frame(action_card, bg=CARD_BG, padx=self._pad(10), pady=self._pad(6))
        prog_box.pack(fill=tk.X)

        self.progress_bar = ttk.Progressbar(
            prog_box,
            orient="horizontal",
            mode="determinate",
            maximum=100.0,
            variable=self.progress_pct_var,
            style="Stemlight.Horizontal.TProgressbar",
        )
        self.progress_bar.pack(fill=tk.X)

        self.progress_label = tk.Label(
            prog_box,
            textvariable=self.progress_text_var,
            bg=CARD_BG,
            fg=MUTED_FG,
            font=self._scaled_font("Segoe UI", 9),
            wraplength=int(round(440 * self.ui_scale)),
            justify=tk.LEFT,
            anchor="w",
            pady=self._pad(2),
        )
        self.progress_label.pack(fill=tk.X)

        self.alt_progress_frame = tk.Frame(prog_box, bg=CARD_BG)
        self.alt_progress_bar = ttk.Progressbar(
            self.alt_progress_frame,
            orient="horizontal",
            mode="determinate",
            maximum=100.0,
            variable=self.alt_progress_pct_var,
            style="Stemlight.Horizontal.TProgressbar",
        )
        self.alt_progress_bar.pack(fill=tk.X, pady=(self._pad(4), 0))
        self.alt_progress_label = tk.Label(
            self.alt_progress_frame,
            textvariable=self.alt_progress_text_var,
            bg=CARD_BG,
            fg=MUTED_FG,
            font=self._scaled_font("Segoe UI", 9),
            wraplength=int(round(440 * self.ui_scale)),
            justify=tk.LEFT,
            anchor="w",
            pady=self._pad(2),
        )
        self.alt_progress_label.pack(fill=tk.X)

    def _make_stepper(
        self,
        parent,
        label_text: str,
        var: tk.StringVar,
        min_val: int,
        max_val: int,
        callback,
        tooltip_text: Optional[str] = None,
    ):
        holder = tk.Frame(parent, bg=CARD_BG)
        holder.pack(side=tk.LEFT, padx=(0, self._pad(8)))
        lbl = tk.Label(
            holder,
            text=label_text,
            bg=CARD_BG,
            fg=colours.fg,
            font=self._scaled_font("Segoe UI", 9),
        )
        lbl.pack(side=tk.LEFT, padx=(0, self._pad(4)))

        def _step(delta: int):
            if self._is_optimising or self._syncing_controls:
                return
            cur = self._clamp_int_var(var, min_val, max_val, min_val)
            nxt = max(min_val, min(max_val, cur + delta))
            if nxt != cur or var.get() != str(nxt):
                var.set(str(nxt))
            callback()

        box = tk.Frame(holder, bg=CARD_BG)
        box.pack(side=tk.LEFT)
        box.grid_rowconfigure(0, weight=1)

        btn_font = self._scaled_font("Segoe UI Semibold", 9)
        btn_kwargs = dict(
            width=2,
            bg=colours.bg_widget,
            fg=colours.fg,
            activebackground="#444443",
            activeforeground=colours.fg,
            disabledforeground=DISABLED_FG,
            relief=tk.RAISED,
            bd=2,
            highlightthickness=0,
            font=btn_font,
            padx=0,
            pady=0,
            cursor="hand2",
        )
        minus_btn = tk.Button(box, text="-", command=lambda: _step(-1), **btn_kwargs)
        minus_btn.grid(row=0, column=0, sticky="ns")

        entry = tk.Entry(
            box,
            width=3,
            textvariable=var,
            justify=tk.CENTER,
            bg=colours.bg_widget,
            fg=colours.fg,
            insertbackground=colours.fg,
            disabledbackground=colours.off_black,
            disabledforeground=DISABLED_FG,
            relief=tk.FLAT,
            bd=0,
            highlightbackground=CARD_BORDER,
            highlightthickness=1,
            font=btn_font,
        )
        entry.grid(row=0, column=1, padx=self._pad(2), sticky="ns")

        def _on_stepper_enter(_e=None, ent=entry):
            callback()
            self._deselect_entry(ent)
            return "break"

        entry.bind("<Return>", _on_stepper_enter, add="+")
        entry.bind("<KP_Enter>", _on_stepper_enter, add="+")
        entry.bind("<FocusOut>", lambda _e: callback(), add="+")

        plus_btn = tk.Button(box, text="+", command=lambda: _step(1), **btn_kwargs)
        plus_btn.grid(row=0, column=2, sticky="ns")

        holder._label = lbl
        holder._entry = entry
        holder._minus_btn = minus_btn
        holder._plus_btn = plus_btn
        if tooltip_text:
            for w in (lbl, entry, minus_btn, plus_btn):
                ToolTip(w, tooltip_text)
        return holder

    def _make_readout_entry(self, parent, var: tk.StringVar, commit_cb, tooltip_text: Optional[str] = None):
        """Create a compact dark editable Entry badge paired with a parameter slider."""
        entry = tk.Entry(
            parent,
            width=7,
            textvariable=var,
            justify=tk.CENTER,
            bg=colours.bg_widget,
            fg=colours.fg,
            insertbackground=colours.fg,
            disabledbackground=colours.off_black,
            disabledforeground=DISABLED_FG,
            relief=tk.FLAT,
            bd=0,
            highlightbackground=CARD_BORDER,
            highlightcolor=colours.warped,
            highlightthickness=1,
            font=self._scaled_font("Segoe UI Semibold", 9),
        )
        def _on_readout_enter(_e=None, ent=entry):
            commit_cb()
            self._deselect_entry(ent)
            return "break"

        entry.bind("<FocusIn>", lambda _e, ent=entry: ent.select_range(0, tk.END), add="+")
        entry.bind("<Return>", _on_readout_enter, add="+")
        entry.bind("<KP_Enter>", _on_readout_enter, add="+")
        entry.bind("<FocusOut>", lambda _e: commit_cb(), add="+")
        if tooltip_text:
            ToolTip(entry, tooltip_text)
        return entry

    def _deselect_entry(self, entry) -> None:
        """Clear text selection and move keyboard focus off an Entry after Enter."""
        try:
            entry.selection_clear()
            entry.icursor(tk.END)
        except Exception:
            pass
        for target in (getattr(self, "canvas", None), getattr(self, "host_window", None)):
            if target is not None:
                try:
                    target.focus_set()
                    return
                except Exception:
                    pass
        try:
            entry.winfo_toplevel().focus_set()
        except Exception:
            pass

    def _make_scale(self, parent, *, from_: float, to: float, resolution: float, command):
        """Create a dark-mode Scale with consistent high-contrast thumb visuals."""
        return tk.Scale(
            parent,
            from_=from_,
            to=to,
            orient=tk.HORIZONTAL,
            resolution=resolution,
            showvalue=0,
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
            command=command,
        )

    def _build_right_pane(self):
        right_w = int(round(395 * self.ui_scale))
        self.right_outer = tk.Frame(self.workspace, bg=colours.bg, width=right_w)
        self.right_outer.configure(width=right_w)
        self.right_outer.grid(row=0, column=1, sticky="nsew")
        self.right_outer.grid_propagate(False)
        self.right_outer.grid_rowconfigure(0, weight=1)
        self.right_outer.grid_columnconfigure(0, weight=1)

        self.right_canvas = tk.Canvas(self.right_outer, bg=colours.bg, highlightthickness=0)
        self.right_vbar = tk.Scrollbar(self.right_outer, orient="vertical", command=self.right_canvas.yview)
        self.right_canvas.configure(yscrollcommand=self.right_vbar.set)
        self.right_canvas.grid(row=0, column=0, sticky="nsew")
        self.right_vbar.grid(row=0, column=1, sticky="ns")

        self.right_pane = tk.Frame(self.right_canvas, bg=colours.bg)
        self.right_pane.grid_columnconfigure(0, weight=1)
        self.right_window_id = self.right_canvas.create_window((0, 0), window=self.right_pane, anchor="nw")
        self.right_pane.bind(
            "<Configure>",
            lambda _e: self.right_canvas.configure(scrollregion=self.right_canvas.bbox("all")),
        )
        self.right_canvas.bind(
            "<Configure>",
            lambda e: self.right_canvas.itemconfigure(self.right_window_id, width=e.width),
        )
        self._unbind_right_mousewheel = bind_canvas_mousewheel(self.right_outer, self.right_canvas)

        # Card 1: Parameters, Foliage Model & Compute Estimate
        _, params_body = self._build_and_place_card(self.right_pane, "Parameters & Model", row=0)
        params_body.grid_columnconfigure(1, weight=1)

        # Bone Meal / Fungus (WB ÷ 8.06) slider + live numerical readout
        wb_head = tk.Frame(params_body, bg=CARD_BG)
        wb_head.grid(row=0, column=0, columnspan=2, sticky="ew")
        wb_lbl = tk.Label(
            wb_head,
            text=f"Bone Meal / Fungus (WB \u00f7 {WARTS_PER_BM:.2f})",
            bg=CARD_BG,
            fg=colours.fg,
            font=self._scaled_font("Segoe UI Semibold", 9),
        )
        wb_lbl.pack(side=tk.LEFT)
        ToolTip(
            wb_lbl,
            "Restrict optimal layouts to meet a bone meal self-sustainability threshold.\n"
            f"Double-click the slider to reset to {BM_SLIDER_MAX:.1f}.",
        )
        self.wb_readout_entry = self._make_readout_entry(
            wb_head,
            self.wb_readout_var,
            self._commit_wb_entry,
            tooltip_text="Type a Bone Meal / Fungus threshold (2.5–10.0) or 'Off', then press Enter.",
        )
        self.wb_readout_entry.pack(side=tk.RIGHT)

        self.wb_per_fungus_slider = self._make_scale(
            params_body,
            from_=BM_SLIDER_MIN,
            to=BM_SLIDER_MAX,
            resolution=BM_SLIDER_STEP,
            command=self._on_wb_slider_change,
        )
        self.wb_per_fungus_slider.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(self._pad(2), self._pad(1)))
        self.wb_per_fungus_slider.bind("<ButtonPress-1>", lambda _e: setattr(self, "_programmatic_wb_val", None), add="+")
        self.wb_per_fungus_slider.bind("<Double-Button-1>", self._reset_wb_slider)

        self.bm_band_canvas = tk.Canvas(
            params_body,
            height=max(10, int(round(11 * self.ui_scale))),
            bg=CARD_BG,
            highlightthickness=0,
            bd=0,
            cursor="hand2",
        )
        self.bm_band_canvas.grid(row=2, column=0, columnspan=2, sticky="ew", pady=(0, self._pad(1)))
        self.bm_band_canvas.bind("<Configure>", self._redraw_bm_band_canvas, add="+")
        self.bm_band_canvas.bind("<Button-1>", self._on_bm_band_click, add="+")
        ToolTip(
            self.bm_band_canvas,
            "Highlighted band shows where changing Bone Meal / Fungus actually affects layouts:\n"
            "  • Left (green): higher bone-meal efficiency\n"
            "  • Middle (orange): balanced efficiency vs yield\n"
            "  • Right (red): higher fungi yield / lower bone-meal efficiency\n"
            "  • Blue tick: current grid layout",
        )

        self.bm_band_lbl = tk.Label(
            params_body,
            textvariable=self.bm_band_var,
            bg=CARD_BG,
            fg=MUTED_FG,
            font=self._scaled_font("Segoe UI", 8),
            anchor="w",
        )
        self.bm_band_lbl.grid(row=3, column=0, columnspan=2, sticky="ew", pady=(0, self._pad(2)))

        self.disable_bm_check_chk = tk.Checkbutton(
            params_body,
            text="Disable BM efficiency check",
            variable=self.disable_bm_check_var,
            command=self._on_disable_bm_check_toggle,
            bg=CARD_BG,
            fg=colours.fg,
            selectcolor=colours.bg_widget,
            activebackground=CARD_BG,
            activeforeground=colours.fg,
            disabledforeground=DISABLED_FG,
            highlightthickness=0,
            bd=0,
            font=self._scaled_font("Segoe UI", 8),
            anchor="w",
            cursor="hand2",
        )
        self.disable_bm_check_chk.grid(row=4, column=0, columnspan=2, sticky="w", pady=(0, self._pad(5)))

        # Blast Chamber Efficiency Slider + synced percentage badge
        bc_head = tk.Frame(params_body, bg=CARD_BG)
        bc_head.grid(row=5, column=0, columnspan=2, sticky="ew")
        bc_lbl = tk.Label(
            bc_head,
            text="Blast Chamber Eff.",
            bg=CARD_BG,
            fg=colours.fg,
            font=self._scaled_font("Segoe UI Semibold", 9),
        )
        bc_lbl.pack(side=tk.LEFT)
        ToolTip(
            bc_lbl,
            "Percentage of wart blocks recovered by the blast chamber (0-100%).\n"
            "Double-click the slider to reset to 100%.",
        )
        self.bc_readout_entry = self._make_readout_entry(
            bc_head,
            self.bc_effic_label_var,
            self._commit_bc_entry,
            tooltip_text="Type Blast Chamber efficiency percentage (0–100%), then press Enter.",
        )
        self.bc_readout_entry.pack(side=tk.RIGHT)
        self.bc_readout_lbl = self.bc_readout_entry

        self.bc_effic_slider = self._make_scale(
            params_body,
            from_=0,
            to=100,
            resolution=1,
            command=self._on_bc_slider_change,
        )
        self.bc_effic_slider.grid(row=6, column=0, columnspan=2, sticky="ew", pady=(self._pad(2), self._pad(6)))
        self.bc_effic_slider.bind("<ButtonPress-1>", lambda _e: setattr(self, "_programmatic_bc_val", None), add="+")
        self.bc_effic_slider.bind("<ButtonRelease-1>", self._flush_bc_recalculate, add="+")
        self.bc_effic_slider.bind("<Double-Button-1>", self._reset_bc_slider)

        # Foliage Model Dropdown
        tk.Label(
            params_body,
            text="Foliage Model",
            bg=CARD_BG,
            fg=colours.fg,
            font=self._scaled_font("Segoe UI", 9),
            anchor="w",
        ).grid(row=7, column=0, sticky="w", pady=self._pad(3), padx=(0, self._pad(8)))
        self.solver_combo = ttk.Combobox(
            params_body,
            textvariable=self.solver_label_var,
            values=[_i18n.tr(SOLVER_DISPLAY_NAMES[k]) for k in _SOLVER_KEY_ORDER],
            state="readonly",
            style="Stemlight.TCombobox",
        )
        self.solver_combo.grid(row=7, column=1, sticky="ew", pady=self._pad(3))
        self.solver_combo.bind("<<ComboboxSelected>>", self._on_solver_combo_change)

        # Compute-Time Estimate & Evaluations Box
        est_box = tk.Frame(params_body, bg=colours.bg, highlightbackground=CARD_BORDER, highlightthickness=1, padx=self._pad(8), pady=self._pad(5))
        est_box.grid(row=8, column=0, columnspan=2, sticky="ew", pady=self._pad(4))
        self.est_headline_lbl = tk.Label(
            est_box,
            textvariable=self.solver_est_headline_var,
            bg=colours.bg,
            fg=colours.aqua_green,
            font=self._scaled_font("Segoe UI Semibold", 9),
            wraplength=int(round(295 * self.ui_scale)),
            anchor="w",
            justify=tk.LEFT,
        )
        self.est_headline_lbl.pack(fill=tk.X)
        self.est_detail_lbl = tk.Label(
            est_box,
            textvariable=self.solver_est_detail_var,
            bg=colours.bg,
            fg=MUTED_FG,
            font=self._scaled_font("Segoe UI", 8),
            wraplength=int(round(295 * self.ui_scale)),
            anchor="w",
            justify=tk.LEFT,
        )
        self.est_detail_lbl.pack(fill=tk.X)
        self.evals_status_lbl = tk.Label(
            est_box,
            textvariable=self.evals_status_var,
            bg=colours.bg,
            fg=MUTED_FG,
            font=self._scaled_font("Segoe UI", 8),
            wraplength=int(round(295 * self.ui_scale)),
            anchor="w",
            justify=tk.LEFT,
        )
        self.evals_status_lbl.pack(fill=tk.X, pady=(self._pad(2), 0))

        # Optimiser Mode Dropdown
        tk.Label(
            params_body,
            text="Optimiser",
            bg=CARD_BG,
            fg=colours.fg,
            font=self._scaled_font("Segoe UI", 9),
            anchor="w",
        ).grid(row=9, column=0, sticky="w", pady=self._pad(3), padx=(0, self._pad(8)))
        self.optimiser_combo = ttk.Combobox(
            params_body,
            textvariable=self.optimiser_label_var,
            values=[_i18n.tr(OPTIMISER_DISPLAY_NAMES[k]) for k in _OPTIMISER_KEY_ORDER],
            state="readonly",
            style="Stemlight.TCombobox",
        )
        self.optimiser_combo.grid(row=9, column=1, sticky="ew", pady=self._pad(3))
        self.optimiser_combo.bind("<<ComboboxSelected>>", self._on_optimiser_combo_change)

        # Run Time Slider (1..60) + [ s | min | hr ] unit selector (enabled for Simulated Annealing)
        rt_head = tk.Frame(params_body, bg=CARD_BG)
        rt_head.grid(row=10, column=0, columnspan=2, sticky="ew", pady=(self._pad(3), 0))
        self.rt_title_lbl = tk.Label(
            rt_head,
            text="Annealing Run Time",
            bg=CARD_BG,
            fg=colours.fg,
            font=self._scaled_font("Segoe UI Semibold", 9),
            anchor="w",
        )
        self.rt_title_lbl.pack(side=tk.LEFT)
        self.rt_readout_lbl = tk.Label(
            rt_head,
            textvariable=self.run_time_label_var,
            bg=colours.bg_widget,
            fg=colours.fg,
            font=self._scaled_font("Segoe UI Semibold", 9),
            padx=self._pad(8),
            pady=self._pad(1),
        )
        self.rt_readout_lbl.pack(side=tk.RIGHT)

        rt_ctrl_row = tk.Frame(params_body, bg=CARD_BG)
        rt_ctrl_row.grid(row=11, column=0, columnspan=2, sticky="ew", pady=(self._pad(2), self._pad(3)))
        self.run_time_slider = self._make_scale(
            rt_ctrl_row,
            from_=1,
            to=MAX_RT_SLIDER,
            resolution=1,
            command=self._on_rt_slider_change,
        )
        self.run_time_slider.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, self._pad(6)))

        rt_units_box = tk.Frame(rt_ctrl_row, bg=CARD_BG)
        rt_units_box.pack(side=tk.RIGHT)
        for unit in _RT_UNITS:
            ubtn = tk.Button(
                rt_units_box,
                text=unit,
                command=lambda u=unit: self._select_rt_unit(u),
                bg=colours.bg_widget,
                fg=colours.fg,
                activebackground="#444443",
                activeforeground=colours.fg,
                disabledforeground="#585856",
                relief=tk.RAISED,
                bd=2,
                highlightthickness=0,
                font=self._scaled_font("Segoe UI Semibold", 8),
                padx=self._pad(6),
                pady=1,
                cursor="hand2",
            )
            ubtn.pack(side=tk.LEFT, padx=1)
            self.rt_unit_buttons[unit] = ubtn

        self.rt_note_lbl = tk.Label(
            params_body,
            textvariable=self.run_time_note_var,
            bg=CARD_BG,
            fg=MUTED_FG,
            font=self._scaled_font("Segoe UI", 8),
            wraplength=int(round(295 * self.ui_scale)),
            anchor="w",
            justify=tk.LEFT,
        )
        self.rt_note_lbl.grid(row=12, column=0, columnspan=2, sticky="ew")

        self.include_cleared_chk = tk.Checkbutton(
            params_body,
            text="Include cleared in search",
            variable=self.include_cleared_var,
            command=self._on_include_cleared_toggle,
            bg=CARD_BG,
            fg=colours.fg,
            selectcolor=colours.bg_widget,
            activebackground=CARD_BG,
            activeforeground=colours.fg,
            disabledforeground=DISABLED_FG,
            highlightthickness=0,
            bd=0,
            font=self._scaled_font("Segoe UI", 9),
            anchor="w",
            cursor="hand2",
        )
        self.include_cleared_chk.grid(row=13, column=0, columnspan=2, sticky="w", pady=(self._pad(4), 0))

        # Card 2: Grouped Persistent Outputs (preserving self.D.output_label/value[0..6] indices)
        _, out_body = self._build_and_place_card(self.right_pane, "Outputs", row=1)
        out_body.grid_columnconfigure(0, weight=1)
        out_body.grid_columnconfigure(1, weight=0)

        self._output_rows: List[Optional[Tuple[tk.Label, tk.Label]]] = [None] * 7
        tk.Label(
            out_body,
            text="Total:",
            bg=CARD_BG,
            fg=MUTED_FG,
            font=self._scaled_font("Segoe UI Semibold", 9),
            anchor="w",
        ).grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, self._pad(1)))

        self._bm_section_hdr_lbl = tk.Label(
            out_body,
            text="Bone Meal (Wart Blocks):" if self._show_wb_in_outputs else "Bone Meal:",
            bg=CARD_BG,
            fg=MUTED_FG,
            font=self._scaled_font("Segoe UI Semibold", 9),
            anchor="w",
        )
        self._bm_section_hdr_lbl.grid(row=4, column=0, columnspan=2, sticky="w", pady=(self._pad(5), self._pad(1)))

        grouped_output_specs = [
            # (logical_idx, grid_row, default_name, is_bold_row)
            (0, 1, "  \u2022 Crimson Fungi", False),
            (4, 2, "  \u2022 Foliage", False),
            (5, 3, "  \u2022 Wart Blocks", False),
            (1, 5, "  \u2022 to Produce a Fungus", False),
            (2, 6, "  \u2022 for Production", False),
            (3, 7, "  \u2022 for Growth", False),
            (6, 8, "Net Bone Meal", True),
        ]
        for idx, grid_row, name, is_bold in grouped_output_specs:
            lbl_font = self._scaled_font("Segoe UI Semibold", 9) if is_bold else self._scaled_font("Segoe UI", 9)
            top_pad = self._pad(5) if is_bold else self._pad(1)
            lbl = tk.Label(out_body, text=name, bg=CARD_BG, fg=colours.fg, font=lbl_font, anchor="w")
            val = tk.Label(out_body, text="0.00", bg=CARD_BG, fg=colours.fg, font=self._scaled_font("Segoe UI Semibold", 9), anchor="e")
            lbl.grid(row=grid_row, column=0, sticky="w", pady=top_pad)
            val.grid(row=grid_row, column=1, sticky="e", pady=top_pad, padx=(self._pad(10), 0))
            self.D.output_label[idx] = lbl
            self.D.output_value[idx] = val
            self._output_rows[idx] = (lbl, val)

        ToolTip(
            self.D.output_label[2],
            f"Bone meal spent by the nylium dispensers that creates the fungi.\n"
            f"Factors in {FOLIAGE_COLLECTION_EFFIC * 100:.1f}% of bone meal retrieved from composting excess foliage.",
        )
        ToolTip(
            self.D.output_label[3],
            "Average bone meal required to grow the generated desired fungi into huge fungi.",
        )
        ToolTip(
            self.D.output_label[4],
            "Total compostable foliage produced excluding sprouts and desired fungi.",
        )
        ToolTip(
            self.D.output_label[6],
            "Surplus bone meal after 1 global cycle of the core and harvest.\n"
            "Takes bone meal from composted wart blocks minus production and growth bone meal.",
        )

        # Card 3: Block Inspector (persistent rows + empty state hint)
        _, blk_body = self._build_and_place_card(self.right_pane, "Block Stats", row=2)
        blk_body.grid_columnconfigure(0, weight=1)
        blk_body.grid_columnconfigure(1, weight=0)

        self.block_hint_lbl = tk.Label(
            blk_body,
            text="Right-click any tile in the grid to inspect block & dispenser stats.",
            bg=CARD_BG,
            fg=MUTED_FG,
            font=self._scaled_font("Segoe UI", 9),
            wraplength=int(round(295 * self.ui_scale)),
            anchor="w",
            justify=tk.LEFT,
        )
        self.block_hint_lbl.grid(row=0, column=0, columnspan=2, sticky="ew")

        self._block_rows: List[Tuple[tk.Label, tk.Label]] = []
        for idx in range(7):
            lbl = tk.Label(blk_body, text="", bg=CARD_BG, fg=colours.fg, font=self._scaled_font("Segoe UI", 9), anchor="w")
            val = tk.Label(blk_body, text="", bg=CARD_BG, fg=colours.fg, font=self._scaled_font("Segoe UI Semibold", 9), anchor="e")
            lbl.grid(row=idx + 1, column=0, sticky="w", pady=self._pad(1))
            val.grid(row=idx + 1, column=1, sticky="e", pady=self._pad(1), padx=(self._pad(10), 0))
            lbl.grid_remove()
            val.grid_remove()
            self._block_rows.append((lbl, val))
        ToolTip(
            self._block_rows[1][0],
            "All other foliage generated at this position (excluding desired fungi).",
        )

    def _build_and_place_card(self, parent, title: str, row: int):
        card, body = self._build_card(parent, title)
        card.grid(row=row, column=0, sticky="ew", pady=(0, self._pad(6)))
        return card, body

    def _on_grid_content_configure(self, _event=None):
        self._center_grid_in_canvas()

    def _center_grid_in_canvas(self, event=None):
        try:
            cw = event.width if event else self.grid_canvas.winfo_width()
            ch = event.height if event else self.grid_canvas.winfo_height()
            rw = self.grid_holder.winfo_reqwidth()
            rh = self.grid_holder.winfo_reqheight()
            x = max(0, (cw - rw) // 2)
            y = max(0, (ch - rh) // 2)
            self.grid_canvas.coords(self.grid_window_id, x, y)
            self.grid_canvas.configure(scrollregion=self.grid_canvas.bbox("all"))
        except Exception:
            pass

    def set_grid_zoom(self, zoom: float):
        """Set grid tile zoom factor (0.5x..2.0x) and rebuild crisp MC tiles."""
        clamped = round(max(0.5, min(2.0, float(zoom))), 2)
        self._grid_zoom = clamped
        self.grid_zoom_var.set(f"{int(round(clamped * 100))}%")
        self._refresh_grid_tile_images()
        self._center_grid_in_canvas()

    def _adjust_grid_zoom(self, delta: float):
        self.set_grid_zoom(self._grid_zoom + delta)

    def _on_grid_ctrl_wheel(self, event=None):
        if event is None:
            return "break"
        num = getattr(event, "num", None)
        delta = getattr(event, "delta", 0)
        if num == 4 or delta > 0:
            self._adjust_grid_zoom(0.1)
        elif num == 5 or delta < 0:
            self._adjust_grid_zoom(-0.1)
        return "break"

    def _bind_grid_zoom_wheel(self, scope_widget):
        try:
            toplevel = scope_widget.winfo_toplevel()
        except Exception:
            return None
        scope_prefix = str(scope_widget)

        def _handler(event):
            try:
                if not scope_widget.winfo_exists() or not scope_widget.winfo_ismapped():
                    return
                widget_path = str(getattr(event, "widget", ""))
                if widget_path and scope_prefix and not (
                    widget_path == scope_prefix or widget_path.startswith(scope_prefix + ".")
                ):
                    return
            except Exception:
                pass
            return self._on_grid_ctrl_wheel(event)

        bindings = []
        for seq in ("<Control-MouseWheel>", "<Control-Button-4>", "<Control-Button-5>"):
            try:
                fid = toplevel.bind(seq, _handler, add="+")
                bindings.append((seq, fid))
            except Exception:
                pass

        def _unbind():
            for seq, fid in bindings:
                try:
                    if toplevel.winfo_exists():
                        toplevel.unbind(seq, fid)
                except Exception:
                    pass

        return _unbind

    # --- Reactive State Sync ---

    def _sync_controls_from_layout(self):
        self._syncing_controls = True
        try:
            self.L.solver_type = self._normalize_solver(getattr(self.L, "solver_type", DEFAULT_SOLVER))
            self.L.optimiser_mode = self._normalize_optimiser(getattr(self.L, "optimiser_mode", DEFAULT_OPTIMISER))
            self.length_var.set(str(self.L.size.length))
            self.width_var.set(str(self.L.size.width))
            self.cycles_var.set(str(self.L.cycles))
            self._disable_bm_check = float(self.L.wb_per_fungus) >= UNCONSTRAINED_WB_THRESHOLD
            self.disable_bm_check_var.set(self._disable_bm_check)
            bm_slider_val = self._last_bm_cap if self._disable_bm_check else self._wb_to_bm(self.L.wb_per_fungus)
            self._last_bm_cap = bm_slider_val
            self._programmatic_wb_val = self._quantize_bm_step(bm_slider_val)
            self.wb_per_fungus_slider.set(self._programmatic_wb_val)
            self.wb_readout_var.set("Off" if self._disable_bm_check else f"{bm_slider_val:.2f}")

            self.nylium_switch.assign(self.L.nylium_type)
            self._refresh_nylium_labels_and_notice()

            bce_label = format_efficiency_label(float(self.L.blast_chamber_effic))
            bc_pct_int = int(round(max(0.0, min(1.0, float(self.L.blast_chamber_effic))) * 100.0))
            self._programmatic_bc_val = bc_pct_int
            self.bc_effic_slider.set(bc_pct_int)
            self.bc_effic_label_var.set(bce_label)

            rt_val, rt_unit = decompose_run_time(int(self.L.run_time))
            self._rt_unit = rt_unit
            self.run_time_slider.set(rt_val)
            self.run_time_label_var.set(
                f"{rt_val} {rt_unit}" if rt_val * _RT_UNIT_SECONDS[rt_unit] == int(self.L.run_time) else f"{int(self.L.run_time)} s"
            )

            self.solver_key_var.set(self.L.solver_type)
            self.solver_label_var.set(_i18n.tr(SOLVER_DISPLAY_NAMES[self.L.solver_type]))
            self.optimiser_key_var.set(self.L.optimiser_mode)
            self.optimiser_label_var.set(_i18n.tr(OPTIMISER_DISPLAY_NAMES[self.L.optimiser_mode]))
            self._update_optimiser_controls_state()
        finally:
            self._syncing_controls = False

    def _refresh_rt_unit_buttons(self):
        is_sa = self.L.optimiser_mode == OPTIMISER_SA
        for unit, btn in self.rt_unit_buttons.items():
            selected = unit == self._rt_unit
            if not is_sa or self._is_optimising:
                btn.configure(
                    state=tk.DISABLED,
                    bg="#222220",
                    fg="#585856",
                    disabledforeground="#585856",
                    relief=tk.SUNKEN if selected else tk.RAISED,
                    cursor="arrow",
                )
            else:
                btn.configure(
                    state=tk.NORMAL,
                    bg=colours.warped if selected else colours.bg_widget,
                    fg=BTN_DARK_FG if selected else colours.fg,
                    disabledforeground=DISABLED_FG,
                    relief=tk.SUNKEN if selected else tk.RAISED,
                    cursor="hand2",
                )

    def _refresh_nylium_labels_and_notice(self):
        if self.L.nylium_type == WARPED:
            self.warped_lbl.config(fg=colours.warped)
            self.crimson_lbl.config(fg=MUTED_FG)
            if not self._warped_notice_hidden:
                self.warped_notice_frame.grid(row=2, column=0, sticky="ew", pady=(0, self._pad(6)))
            else:
                self.warped_notice_frame.grid_remove()
        else:
            self.crimson_lbl.config(fg=colours.crimson)
            self.warped_lbl.config(fg=MUTED_FG)
            self.warped_notice_frame.grid_remove()

    def _hide_warped_notice(self):
        self._warped_notice_hidden = True
        self.warped_notice_frame.grid_remove()

    def _dont_show_warped_notice_again(self):
        self._hide_warped_notice()
        self._save_pref("hide_warped_notice", True)
        self.show_warped_notice_var.set(False)

    def _toggle_show_warped_notice_pref(self):
        show = bool(self.show_warped_notice_var.get())
        self._save_pref("hide_warped_notice", not show)
        self._warped_notice_hidden = not show
        self._refresh_nylium_labels_and_notice()

    def _apply_hide_wb_in_outputs(self, hide: bool, *, refresh_ui: bool = True):
        hide = bool(hide)
        changed = (not bool(self._show_wb_in_outputs)) != hide
        self._show_wb_in_outputs = not hide
        try:
            if bool(self.hide_wb_in_outputs_var.get()) != hide:
                self.hide_wb_in_outputs_var.set(hide)
        except Exception:
            pass
        if refresh_ui and changed and not self._cleaned_up:
            try:
                self.calculate(self._last_dist_data)
            except Exception:
                pass

    def _on_global_pref_change(self, key: str, value):
        if self._cleaned_up:
            return
        if key == "hide_wb_in_outputs":
            self._apply_hide_wb_in_outputs(bool(value), refresh_ui=True)
        elif key == "language":
            try:
                self.language_var.set(_i18n.normalise_language(value))
            except Exception:
                pass
        elif key == "font_size":
            preset = str(value).strip().capitalize()
            if preset in ("Small", "Medium", "Large"):
                set_fn = getattr(_helpers_mod, "set_font_size_preset", None)
                if callable(set_fn):
                    try:
                        set_fn(preset.lower(), persist=False)
                    except TypeError:
                        set_fn(preset.lower())
                    except Exception:
                        pass
                try:
                    self.font_size_var.set(preset)
                except Exception:
                    pass
                self._refresh_live_fonts()

    def _sync_config_menu_from_disk(self):
        self._sync_hide_wb_pref_from_disk(refresh_ui=False)
        disk_font = self._get_pref("font_size", None)
        if disk_font is not None:
            preset = str(disk_font).strip().capitalize()
            if preset in ("Small", "Medium", "Large"):
                set_fn = getattr(_helpers_mod, "set_font_size_preset", None)
                if callable(set_fn):
                    try:
                        set_fn(preset.lower(), persist=False)
                    except TypeError:
                        set_fn(preset.lower())
                    except Exception:
                        pass
                try:
                    if self.font_size_var.get() != preset:
                        self.font_size_var.set(preset)
                        self._refresh_live_fonts()
                except Exception:
                    pass

    def _sync_hide_wb_pref_from_disk(self, *, refresh_ui: bool = True):
        pref_val = self._get_pref("hide_wb_in_outputs", None)
        if pref_val is not None:
            self._apply_hide_wb_in_outputs(bool(pref_val), refresh_ui=refresh_ui)

    def _toggle_hide_wb_in_outputs_pref(self):
        hide = bool(self.hide_wb_in_outputs_var.get())
        self._save_pref("hide_wb_in_outputs", hide)
        for inst in list(all_program_instances.values()):
            apply_fn = getattr(inst, "_apply_hide_wb_in_outputs", None)
            if callable(apply_fn):
                try:
                    apply_fn(hide, refresh_ui=True)
                except Exception:
                    pass
        if self not in all_program_instances.values():
            self._apply_hide_wb_in_outputs(hide, refresh_ui=True)

    def _update_optimiser_controls_state(self):
        is_sa = self.L.optimiser_mode == OPTIMISER_SA
        if is_sa:
            if not self._is_optimising:
                self.run_time_slider.configure(state=tk.NORMAL)
            self.rt_title_lbl.config(fg=colours.fg)
            self.rt_readout_lbl.config(bg=colours.bg_widget, fg=colours.fg)
            self.run_time_note_var.set(f"Simulated Annealing runs timed cooling for {self.run_time_label_var.get()}.")
        else:
            self.run_time_slider.configure(state=tk.DISABLED)
            self.rt_title_lbl.config(fg="#585856")
            self.rt_readout_lbl.config(bg="#222220", fg="#585856")
            if self.L.optimiser_mode == OPTIMISER_BRUTE:
                self.run_time_note_var.set("Brute Force checks every layout and firing order (ignores Run Time).")
            else:
                self.run_time_note_var.set("Branch-and-Bound proves optimality automatically (ignores Run Time).")
        self._refresh_rt_unit_buttons()

    def update_compute_estimate(self):
        """Refresh the live solver & optimiser compute-time estimate."""
        solver_info = estimate_solver_compute_info(
            length=self.L.size.length,
            width=self.L.size.width,
            num_disps=self.L.num_disps,
            cycles=self.L.cycles,
            nylium_type=self.L.nylium_type,
            solver_type=self.L.solver_type,
            disp_coords=self.L.disp_coords,
            blocked_blocks=self.L.blocked_blocks,
        )
        est_opt_fn = getattr(_backend_mod, "estimate_optimiser_compute_info", None) or estimate_optimiser_compute_info
        opt_info = est_opt_fn(
            length=self.L.size.length,
            width=self.L.size.width,
            num_disps=self.L.num_disps,
            cycles=self.L.cycles,
            nylium_type=self.L.nylium_type,
            solver_type=self.L.solver_type,
            optimiser_mode=self.L.optimiser_mode,
            run_time=int(self.L.run_time),
            blocked_blocks=self.L.blocked_blocks,
            include_cleared=bool(self._include_cleared),
        )

        if not solver_info.get("feasible", True):
            self.solver_est_headline_var.set(solver_info["headline"])
            self.solver_est_detail_var.set(solver_info.get("warning") or solver_info["detail"])
            self.est_headline_lbl.config(fg=colours.crimson)
            return solver_info

        if self.L.optimiser_mode in _BNB_FAMILY and isinstance(opt_info, dict):
            headline = opt_info["headline"]
            detail = solver_info.get("warning") or opt_info["detail"]
            self.solver_est_headline_var.set(headline)
            self.solver_est_detail_var.set(detail)
            is_slow = (opt_info.get("estimated_seconds") or 0.0) >= 60.0
            if not opt_info.get("feasible", True) or solver_info.get("warning") or is_slow:
                self.est_headline_lbl.config(fg=colours.dark_orange)
            else:
                self.est_headline_lbl.config(fg=colours.aqua_green)
        else:
            # In SA mode, do NOT show any optimisation time estimate; show active Foliage Model & guidance
            if isinstance(opt_info, dict) and opt_info.get("estimated_seconds") is None:
                headline = opt_info["headline"]
                detail = solver_info.get("warning") or opt_info["detail"]
            else:
                headline = solver_info["headline"]
                detail = solver_info.get("warning") or solver_info["detail"]
            if self.L.nylium_type == WARPED and "bit longer versus crimson" not in detail.lower():
                detail = f"{detail} (it just takes a bit longer versus Crimson)"
            self.solver_est_headline_var.set(headline)
            self.solver_est_detail_var.set(detail)
            if solver_info.get("warning"):
                self.est_headline_lbl.config(fg=colours.dark_orange)
            else:
                self.est_headline_lbl.config(fg=colours.aqua_green)
        return solver_info

    # --- Parameter Callbacks ---

    def _clamp_int_var(self, var: tk.StringVar, min_val: int, max_val: int, fallback: int) -> int:
        try:
            val = int(float(var.get().strip()))
        except Exception:
            val = fallback
        val = max(min_val, min(max_val, val))
        if var.get() != str(val):
            var.set(str(val))
        return val

    def _on_dimension_edit(self):
        if self._syncing_controls or self._is_optimising:
            return
        new_l = self._clamp_int_var(self.length_var, 1, MAX_SIDE_LEN, self.L.size.length)
        new_w = self._clamp_int_var(self.width_var, 1, MAX_SIDE_LEN, self.L.size.width)
        if (new_l, new_w) != (self.L.size.length, self.L.size.width):
            self.L.size = Dimensions(new_l, new_w)
            self.rebuild_grid()
            self.recalculate_all()

    def _on_cycles_edit(self):
        if self._syncing_controls or self._is_optimising:
            return
        new_c = self._clamp_int_var(self.cycles_var, 1, SLIDER_MAX_CYCLES, self.L.cycles)
        if new_c != self.L.cycles:
            self.L.cycles = new_c
            self.recalculate_all()

    def _on_wb_slider_change(self, val_str):
        bm_val = self._quantize_bm_step(float(val_str))
        if self._programmatic_wb_val is not None and abs(bm_val - self._programmatic_wb_val) < 0.015:
            self._programmatic_wb_val = None
            return
        self._programmatic_wb_val = None
        if self._is_optimising:
            self.wb_readout_var.set("Off" if self._disable_bm_check else f"{self._wb_to_bm(self.L.wb_per_fungus):.2f}")
            return
        self._disable_bm_check = False
        self.disable_bm_check_var.set(False)
        self._last_bm_cap = bm_val
        self.wb_readout_var.set(f"{bm_val:.2f}")
        self.L.wb_per_fungus = self._bm_to_wb(bm_val)
        self._redraw_bm_band_canvas()

    def _on_disable_bm_check_toggle(self):
        if self._is_optimising:
            self.disable_bm_check_var.set(bool(self._disable_bm_check))
            return
        disabled = bool(self.disable_bm_check_var.get())
        self._disable_bm_check = disabled
        if disabled:
            self.wb_readout_var.set("Off")
            self.L.wb_per_fungus = UNCONSTRAINED_WB_PER_FUNGUS
        else:
            bm_val = self._quantize_bm_step(float(self.wb_per_fungus_slider.get()))
            self._last_bm_cap = bm_val
            self.wb_readout_var.set(f"{bm_val:.2f}")
            self.L.wb_per_fungus = self._bm_to_wb(bm_val)
        self._redraw_bm_band_canvas()

    def _reset_wb_slider(self, _event=None):
        if self._is_optimising:
            return
        self._disable_bm_check = False
        self.disable_bm_check_var.set(False)
        self._last_bm_cap = BM_SLIDER_MAX
        self._programmatic_wb_val = self._quantize_bm_step(BM_SLIDER_MAX)
        self.wb_per_fungus_slider.set(BM_SLIDER_MAX)
        self.wb_readout_var.set(f"{BM_SLIDER_MAX:.2f}")
        self.L.wb_per_fungus = self._bm_to_wb(BM_SLIDER_MAX)
        self._redraw_bm_band_canvas()

    def _commit_wb_entry(self, _event=None):
        if self._syncing_controls or self._is_optimising:
            return
        raw = str(self.wb_readout_var.get()).strip()
        if not raw or raw.lower() in ("off", "none", "disabled", "uncapped", "unconstrained"):
            self._disable_bm_check = True
            self.disable_bm_check_var.set(True)
            self.wb_readout_var.set("Off")
            self.L.wb_per_fungus = UNCONSTRAINED_WB_PER_FUNGUS
            self._redraw_bm_band_canvas()
            return
        try:
            parsed = float(raw)
        except (TypeError, ValueError):
            self.wb_readout_var.set("Off" if self._disable_bm_check else f"{self._last_bm_cap:.2f}")
            return
        bm_val = max(BM_SLIDER_MIN, min(BM_SLIDER_MAX, round(parsed, 2)))
        self._disable_bm_check = False
        self.disable_bm_check_var.set(False)
        self._last_bm_cap = bm_val
        self._programmatic_wb_val = self._quantize_bm_step(bm_val)
        self.wb_per_fungus_slider.set(self._programmatic_wb_val)
        self.wb_readout_var.set(f"{bm_val:.2f}")
        self.L.wb_per_fungus = self._bm_to_wb(bm_val)
        self._redraw_bm_band_canvas()

    def _commit_bc_entry(self, _event=None):
        if self._syncing_controls or self._is_optimising:
            return
        raw = str(self.bc_effic_label_var.get()).strip().rstrip("%").strip()
        try:
            pct = max(0.0, min(100.0, float(raw)))
        except (TypeError, ValueError):
            self.bc_effic_label_var.set(format_efficiency_label(self.L.blast_chamber_effic))
            return
        effic = max(0.0, min(1.0, pct / 100.0))
        prev_effic = float(self.L.blast_chamber_effic)
        self._cancel_bc_recalc_job()
        self.L.blast_chamber_effic = effic
        self.bc_effic_label_var.set(format_efficiency_label(effic))
        bc_pct_int = int(round(pct))
        self._programmatic_bc_val = bc_pct_int
        self.bc_effic_slider.set(bc_pct_int)
        if abs(effic - prev_effic) > 1e-9:
            self.recalculate_all()

    def _on_bm_band_click(self, event=None):
        if self._is_optimising or event is None:
            return
        canvas = getattr(self, "bm_band_canvas", None)
        if canvas is None:
            return
        try:
            w = int(canvas.winfo_width())
            x_click = float(event.x)
        except Exception:
            return
        pad_x = 10
        x0_tr = float(pad_x)
        x1_tr = float(max(pad_x + 20, w - pad_x))
        frac = max(0.0, min(1.0, (x_click - x0_tr) / max(1.0, x1_tr - x0_tr)))
        target_bm = self._quantize_bm_step(BM_SLIDER_MIN + frac * (BM_SLIDER_MAX - BM_SLIDER_MIN))
        self.wb_per_fungus_slider.set(target_bm)
        self._on_wb_slider_change(str(target_bm))

    def _refresh_bm_efficiency_band(self, dist_data: Optional[PlayerlessCoreOutput] = None):
        current_bm = None
        ref = dist_data if dist_data is not None else self._last_dist_data
        if ref is not None and getattr(ref, "total_des_fungi", 0.0) > 1e-12:
            current_bm = float(ref.bm_for_prod) / float(ref.total_des_fungi) + AVG_BM_TO_GROW_FUNG

        est_fn = getattr(_backend_mod, "estimate_bm_efficiency_window", None) or estimate_bm_efficiency_window
        info = est_fn(
            length=self.L.size.length,
            width=self.L.size.width,
            num_disps=self.L.num_disps,
            cycles=self.L.cycles,
            nylium_type=self.L.nylium_type,
            blocked_blocks=self.L.blocked_blocks,
            include_cleared=bool(self._include_cleared),
            current_bm_per_fungus=current_bm,
        )
        self._bm_band_info = info
        bm_min = info.get("bm_min")
        bm_max = info.get("bm_max")
        if not info.get("feasible") or bm_min is None or bm_max is None:
            self.bm_band_var.set("Place \u22651 dispenser to highlight active BM range")
        elif bm_max - bm_min < 0.08:
            self.bm_band_var.set(f"Active threshold: ~{bm_min:.2f} (efficient \u25c0 \u25b6 max fungi)")
        else:
            self.bm_band_var.set(f"Active range: {bm_min:.2f}\u2013{bm_max:.2f} (efficient \u25c0 \u25b6 max fungi)")
        self._redraw_bm_band_canvas()

    def _redraw_bm_band_canvas(self, _event=None):
        canvas = getattr(self, "bm_band_canvas", None)
        if canvas is None:
            return
        try:
            w = int(canvas.winfo_width())
            h = int(canvas.winfo_height())
        except Exception:
            w, h = 280, 12
        if w <= 2:
            try:
                w = int(canvas.winfo_reqwidth())
            except Exception:
                w = 280
        if w <= 2:
            w = 280
        if h <= 2:
            h = max(10, int(round(11 * self.ui_scale)))

        try:
            canvas.delete("all")
        except Exception:
            return

        pad_x = 10
        x0_tr = pad_x
        x1_tr = max(pad_x + 20, w - pad_x)
        track_w = x1_tr - x0_tr
        y0, y1 = 2, max(6, h - 2)
        span = max(1e-6, BM_SLIDER_MAX - BM_SLIDER_MIN)

        def _val_to_x(v: float) -> float:
            frac = max(0.0, min(1.0, (float(v) - BM_SLIDER_MIN) / span))
            return x0_tr + frac * track_w

        canvas.create_rectangle(x0_tr, y0, x1_tr, y1, fill="#232322", outline="#383836", width=1)

        info = getattr(self, "_bm_band_info", {}) or {}
        bm_min = info.get("bm_min")
        bm_max = info.get("bm_max")
        if info.get("feasible") and bm_min is not None and bm_max is not None:
            gx0 = _val_to_x(bm_min)
            gx1 = _val_to_x(bm_max)
            min_vis_w = max(8.0, float(self._pad(8)))
            if gx1 - gx0 < min_vis_w:
                mid = 0.5 * (gx0 + gx1)
                gx0 = max(float(x0_tr), mid - 0.5 * min_vis_w)
                gx1 = min(float(x1_tr), gx0 + min_vis_w)
                gx0 = max(float(x0_tr), gx1 - min_vis_w)

            # Green (higher BM eff.) -> orange -> red (max fungi / lower BM eff.)
            stops = ((74, 132, 93), (168, 108, 56), (142, 72, 69))
            steps = 21
            seg_w = (gx1 - gx0) / steps
            for idx in range(steps):
                t = idx / max(1, steps - 1)
                if t <= 0.5:
                    u = t * 2.0
                    c0, c1 = stops[0], stops[1]
                else:
                    u = (t - 0.5) * 2.0
                    c0, c1 = stops[1], stops[2]
                r = int(round(c0[0] + (c1[0] - c0[0]) * u))
                g = int(round(c0[1] + (c1[1] - c0[1]) * u))
                b = int(round(c0[2] + (c1[2] - c0[2]) * u))
                sx0 = gx0 + idx * seg_w
                sx1 = gx1 if idx == steps - 1 else (sx0 + seg_w + 0.5)
                canvas.create_rectangle(sx0, y0, sx1, y1, fill=f"#{r:02X}{g:02X}{b:02X}", outline="")

            canvas.create_line(gx0, y0 - 1, gx0, y1 + 1, fill="#6FA680", width=1)
            canvas.create_line(gx1, y0 - 1, gx1, y1 + 1, fill="#B06A66", width=1)

        cur_bm = info.get("current_bm")
        if cur_bm is not None and BM_SLIDER_MIN - 0.05 <= cur_bm <= BM_SLIDER_MAX + 0.05:
            cx = _val_to_x(cur_bm)
            canvas.create_line(cx, 0, cx, y0 + 2, fill="#9EC1D6", width=2)

        if not getattr(self, "_disable_bm_check", False):
            try:
                slider_bm = self._wb_to_bm(self.L.wb_per_fungus)
            except Exception:
                slider_bm = BM_SLIDER_MAX
            tx = _val_to_x(slider_bm)
            canvas.create_line(tx, max(0, y0 - 1), tx, min(h, y1 + 1), fill="#E6E6E4", width=2)

    def _cancel_bc_recalc_job(self):
        if self._bc_recalc_job is not None:
            try:
                self.host_window.after_cancel(self._bc_recalc_job)
            except Exception:
                pass
            self._bc_recalc_job = None

    def _run_debounced_bc_recalc(self):
        self._bc_recalc_job = None
        if not self._cleaned_up and not self._is_optimising:
            self.recalculate_all()

    def _flush_bc_recalculate(self, _event=None):
        if self._bc_recalc_job is not None:
            self._cancel_bc_recalc_job()
            if not self._cleaned_up and not self._is_optimising:
                self.recalculate_all()

    def _on_bc_slider_change(self, val_str):
        if self._syncing_controls:
            return
        try:
            pct = max(0.0, min(100.0, float(val_str)))
        except Exception:
            return
        if self._programmatic_bc_val is not None and int(round(pct)) == self._programmatic_bc_val:
            self._programmatic_bc_val = None
            return
        self._programmatic_bc_val = None
        if self._is_optimising:
            self.bc_effic_label_var.set(format_efficiency_label(self.L.blast_chamber_effic))
            return
        clamped = max(0.0, min(1.0, pct / 100.0))
        self.L.blast_chamber_effic = clamped
        self.bc_effic_label_var.set(format_efficiency_label(clamped))
        self._cancel_bc_recalc_job()
        try:
            self._bc_recalc_job = self.host_window.after(60, self._run_debounced_bc_recalc)
        except Exception:
            self.recalculate_all()

    def _reset_bc_slider(self, _event=None):
        if self._is_optimising:
            return
        self._cancel_bc_recalc_job()
        self._programmatic_bc_val = 100
        self.bc_effic_slider.set(100)
        self.set_bce(1.0, sync_slider=False)

    def _clear_combobox_highlight(self, combo):
        try:
            combo.selection_clear()
        except Exception:
            pass
        try:
            self.grid_canvas.focus_set()
        except Exception:
            pass

    def _schedule_idle_recalculate(self):
        """Defer heavy recalculation until dropdown/menu dismissal finishes."""
        if self.update_job is not None:
            try:
                self.host_window.after_cancel(self.update_job)
            except Exception:
                pass
            self.update_job = None
        if isinstance(self.host_window, tk.Misc):
            try:
                self.update_job = self.host_window.after_idle(self.recalculate_all)
                return
            except Exception:
                pass
        self.recalculate_all()

    def _on_include_cleared_toggle(self):
        if self._is_optimising:
            self.include_cleared_var.set(bool(self._include_cleared))
            return
        self._include_cleared = bool(self.include_cleared_var.get())
        self.update_compute_estimate()
        self._refresh_bm_efficiency_band()

    def _on_solver_combo_change(self, _event=None):
        key = _SOLVER_LABEL_TO_KEY.get(self.solver_label_var.get(), DEFAULT_SOLVER)
        self._clear_combobox_highlight(self.solver_combo)
        self.select_solver(key, defer_recalc=True)

    def _on_optimiser_combo_change(self, _event=None):
        key = _OPTIMISER_LABEL_TO_KEY.get(self.optimiser_label_var.get(), DEFAULT_OPTIMISER)
        self._clear_combobox_highlight(self.optimiser_combo)
        self.select_optimiser_mode(key)

    def _on_rt_slider_change(self, val_str):
        if self._syncing_controls or self._is_optimising:
            return
        try:
            val = max(1, min(MAX_RT_SLIDER, int(round(float(val_str)))))
        except Exception:
            return
        self.L.run_time = val * _RT_UNIT_SECONDS[self._rt_unit]
        self.run_time_label_var.set(f"{val} {self._rt_unit}")
        self._update_optimiser_controls_state()

    def _select_rt_unit(self, unit: str):
        if self._is_optimising or self.L.optimiser_mode != OPTIMISER_SA or unit not in _RT_UNIT_SECONDS:
            return
        self._rt_unit = unit
        try:
            val = max(1, min(MAX_RT_SLIDER, int(round(float(self.run_time_slider.get())))))
        except Exception:
            val = 1
        self.L.run_time = val * _RT_UNIT_SECONDS[unit]
        self.run_time_label_var.set(f"{val} {unit}")
        self._update_optimiser_controls_state()

    def select_solver(self, solver_key: str, *, defer_recalc: bool = False):
        """Select Crimson foliage model (light, kirkwood, exact) and refresh outputs/estimate."""
        if self._is_optimising:
            self.solver_key_var.set(self.L.solver_type)
            self.solver_label_var.set(_i18n.tr(SOLVER_DISPLAY_NAMES[self._normalize_solver(self.L.solver_type)]))
            return
        solver_key = self._normalize_solver(solver_key)
        self.L.solver_type = solver_key
        self.solver_key_var.set(solver_key)
        self.solver_label_var.set(_i18n.tr(SOLVER_DISPLAY_NAMES[solver_key]))
        if defer_recalc:
            self.update_compute_estimate()
            self._schedule_idle_recalculate()
        else:
            self.recalculate_all()

    def select_optimiser_mode(self, opt_key: str):
        """Select optimiser engine (bnb or sa) and toggle Run Time controls."""
        if self._is_optimising:
            self.optimiser_key_var.set(self.L.optimiser_mode)
            self.optimiser_label_var.set(_i18n.tr(OPTIMISER_DISPLAY_NAMES[self._normalize_optimiser(self.L.optimiser_mode)]))
            return
        opt_key = self._normalize_optimiser(opt_key)
        self.L.optimiser_mode = opt_key
        self.optimiser_key_var.set(opt_key)
        self.optimiser_label_var.set(_i18n.tr(OPTIMISER_DISPLAY_NAMES[opt_key]))
        self._update_optimiser_controls_state()
        self.update_compute_estimate()

    def set_bce(self, effic: float, *, sync_slider: bool = True, defer_recalc: bool = False):
        """Update blast chamber efficiency and refresh outputs."""
        if self._is_optimising:
            self.bc_effic_label_var.set(format_efficiency_label(self.L.blast_chamber_effic))
            return
        self._cancel_bc_recalc_job()
        clamped = max(0.0, min(1.0, float(effic)))
        self.L.blast_chamber_effic = clamped
        self.bc_effic_label_var.set(format_efficiency_label(clamped))
        if sync_slider:
            prev_sync = self._syncing_controls
            self._syncing_controls = True
            try:
                self.bc_effic_slider.set(int(round(clamped * 100.0)))
            finally:
                self._syncing_controls = prev_sync
        if not defer_recalc:
            self.recalculate_all()

    def set_rt(self, seconds: int):
        """Update Simulated Annealing run time (picking fitting unit s/min/hr) and caption."""
        if self._is_optimising:
            return
        sec = max(1, int(seconds))
        self.L.run_time = sec
        rt_val, rt_unit = decompose_run_time(sec)
        self._rt_unit = rt_unit
        prev_sync = self._syncing_controls
        self._syncing_controls = True
        try:
            self.run_time_slider.set(rt_val)
        finally:
            self._syncing_controls = prev_sync
        if rt_val * _RT_UNIT_SECONDS[rt_unit] == sec:
            self.run_time_label_var.set(f"{rt_val} {rt_unit}")
        else:
            self.run_time_label_var.set(f"{sec} s")
        self._update_optimiser_controls_state()

    def set_decimal_places(self, dp: int):
        """Update displayed decimal precision for Outputs and Block Stats immediately."""
        clamped = max(1, min(5, int(dp)))
        self._dp_value = clamped
        self.dp_var.set(clamped)
        if self._last_dist_data is not None:
            self.calculate(self._last_dist_data)
            if self.D.selected_block:
                self.display_block_info(dist_data=self._last_dist_data)
        else:
            self.recalculate_all()

    def _set_nylium_and_refresh(self, nylium_type: int):
        if self._is_optimising:
            return
        self.nylium_switch.assign(nylium_type)
        self.update_nylium_type(nylium_type)

    def update_nylium_type(self, nylium_type: Optional[int] = None, skip_calc: bool = False):
        """Sync nylium mode with switch and update empty tile art & Warped notice."""
        if self._is_optimising:
            return
        if nylium_type is None:
            self.L.nylium_type = self.nylium_switch.nylium_type
        else:
            self.L.nylium_type = CRIMSON if nylium_type == CRIMSON else WARPED
            self.nylium_switch.assign(self.L.nylium_type)

        self._refresh_nylium_labels_and_notice()
        self._refresh_grid_tile_images()
        if not skip_calc:
            self.recalculate_all()

    # --- Interactive Nylium / Dispenser Grid ---

    def rebuild_grid(self):
        """Rebuild the clickable grid tiles to match self.L.size."""
        rows = max(1, min(MAX_SIDE_LEN, int(self.L.size.length)))
        cols = max(1, min(MAX_SIDE_LEN, int(self.L.size.width)))
        self.L.size = Dimensions(rows, cols)
        self.L.disp_coords.sort(key=lambda d: d.timestamp)
        in_bounds = [d for d in self.L.disp_coords if 0 <= d.row < rows and 0 <= d.col < cols]
        self.L.disp_coords = in_bounds
        self.L.num_disps = len(in_bounds)
        self.L.blocked_blocks = [
            (int(b[0]), int(b[1])) for b in self.L.blocked_blocks if 0 <= int(b[0]) < rows and 0 <= int(b[1]) < cols
        ]

        for row_btns in self.grid_buttons:
            for btn in row_btns:
                try:
                    btn.destroy()
                except Exception:
                    pass
        self.grid_buttons = []
        self.grid_states = [[0] * cols for _ in range(rows)]

        disp_map = {(d.row, d.col): (idx + 1, d) for idx, d in enumerate(self.L.disp_coords)}
        blocked_set = set(self.L.blocked_blocks)
        nylium_key = "warped" if self.L.nylium_type == WARPED else "crimson"
        tile_px = self._compute_tile_size(rows, cols)

        for r in range(rows):
            row_widgets: List[tk.Button] = []
            for c in range(cols):
                if (r, c) in disp_map:
                    order_num, disp = disp_map[(r, c)]
                    self.grid_states[r][c] = 1
                    kind = "cleared" if disp.cleared == CLEARED else "dispenser"
                    photo = self._get_tile_photo(kind, tile_px, order_num)
                elif (r, c) in blocked_set:
                    photo = self._get_tile_photo("blocked", tile_px)
                else:
                    photo = self._get_tile_photo(nylium_key, tile_px)

                btn = tk.Button(
                    self.grid_frame,
                    image=photo,
                    relief=tk.RAISED,
                    bd=1,
                    highlightthickness=0,
                    bg=colours.phtalo_green,
                    activebackground=colours.dark_blue_grey,
                    cursor="hand2",
                )
                btn._photo = photo
                btn.grid(row=r, column=c, padx=0, pady=0)
                btn.bind("<ButtonRelease-1>", lambda ev, rl=r, cl=c, b=btn: self._on_tile_left_release(ev, rl, cl, b))
                btn.bind("<Button-2>", lambda _ev, rl=r, cl=c: self.set_cleared_or_blocked(rl, cl))
                btn.bind("<Button-3>", lambda _ev, rl=r, cl=c: self.display_block_info(rl, cl))
                row_widgets.append(btn)
            self.grid_buttons.append(row_widgets)
        self._center_grid_in_canvas()

    def _refresh_grid_tile_images(self):
        rows, cols = self.L.size.length, self.L.size.width
        if len(self.grid_buttons) != rows or (rows > 0 and len(self.grid_buttons[0]) != cols):
            return
        self.L.disp_coords.sort(key=lambda d: d.timestamp)
        disp_map = {(d.row, d.col): (idx + 1, d) for idx, d in enumerate(self.L.disp_coords)}
        blocked_set = set(map(tuple, self.L.blocked_blocks))
        nylium_key = "warped" if self.L.nylium_type == WARPED else "crimson"
        tile_px = self._compute_tile_size(rows, cols)

        for r in range(rows):
            for c in range(cols):
                btn = self.grid_buttons[r][c]
                if (r, c) in disp_map:
                    order_num, disp = disp_map[(r, c)]
                    self.grid_states[r][c] = 1
                    kind = "cleared" if disp.cleared == CLEARED else "dispenser"
                    photo = self._get_tile_photo(kind, tile_px, order_num)
                elif (r, c) in blocked_set:
                    self.grid_states[r][c] = 0
                    photo = self._get_tile_photo("blocked", tile_px)
                else:
                    self.grid_states[r][c] = 0
                    photo = self._get_tile_photo(nylium_key, tile_px)
                btn.config(image=photo)
                btn._photo = photo

    @staticmethod
    def _pointer_inside_widget(widget, event) -> bool:
        try:
            w = widget.winfo_width()
            h = widget.winfo_height()
            if not (isinstance(w, int) and isinstance(h, int)) or w <= 1 or h <= 1:
                return True
            return 0 <= event.x <= w and 0 <= event.y <= h
        except Exception:
            return True

    def _dismiss_order_popup(self):
        if self._order_popup_unbind is not None:
            try:
                self._order_popup_unbind()
            except Exception:
                pass
            self._order_popup_unbind = None
        if self._order_popup_win is not None:
            try:
                self._order_popup_win.destroy()
            except Exception:
                pass
            self._order_popup_win = None
        self._order_popup_buttons.clear()
        if self._order_popup_menu is not None:
            try:
                self._order_popup_menu.unpost()
            except Exception:
                pass
            try:
                self._order_popup_menu.destroy()
            except Exception:
                pass
            self._order_popup_menu = None

    def _on_order_cell_click(self, row: int, col: int, target_order: int):
        """Execute order swap first, then dismiss the borderless order picker."""
        self.swap_dispenser_order(row, col, target_order)
        self._dismiss_order_popup()

    def _open_dispenser_order_menu(self, event, row: int, col: int):
        """Open a compact borderless 1..M grid popover to swap the firing order of (row, col)."""
        self._dismiss_order_popup()
        self.L.disp_coords.sort(key=lambda d: d.timestamp)
        m = len(self.L.disp_coords)
        if m < 2:
            return
        cur_idx = next((i for i, d in enumerate(self.L.disp_coords) if (d.row, d.col) == (row, col)), None)
        if cur_idx is None:
            return

        popup = tk.Toplevel(self.host_window)
        try:
            popup.withdraw()
        except Exception:
            pass
        try:
            popup.overrideredirect(True)
        except Exception:
            pass
        popup.configure(bg=CARD_BORDER)
        try:
            popup.attributes("-topmost", True)
        except Exception:
            pass

        inner = tk.Frame(popup, bg=CARD_BG, padx=self._pad(3), pady=self._pad(3))
        inner.pack(fill=tk.BOTH, expand=True)

        num_cols = 1 if m <= 6 else min(6, max(2, math.ceil(math.sqrt(m))))
        num_rows = math.ceil(m / num_cols)
        for c_i in range(num_cols):
            inner.grid_columnconfigure(c_i, weight=1, uniform="order_cell")
        for r_i in range(num_rows):
            inner.grid_rowconfigure(r_i, weight=1, uniform="order_cell")

        self._order_popup_buttons = {}
        cell_font = self._scaled_font("Segoe UI Semibold", 9)
        for k in range(1, m + 1):
            r_i, c_i = divmod(k - 1, num_cols)
            is_cur = k == cur_idx + 1
            btn = tk.Button(
                inner,
                text=str(k),
                width=3,
                height=1,
                padx=0,
                pady=0,
                command=lambda target=k: self._on_order_cell_click(row, col, target),
                bg=colours.warped if is_cur else colours.bg_widget,
                fg=BTN_DARK_FG if is_cur else colours.fg,
                activebackground=colours.warped if is_cur else "#444443",
                activeforeground=BTN_DARK_FG if is_cur else colours.fg,
                relief=tk.SUNKEN if is_cur else tk.RAISED,
                bd=2,
                highlightthickness=0,
                font=cell_font,
                cursor="hand2",
            )
            btn.grid(row=r_i, column=c_i, padx=1, pady=1, sticky="nsew")
            self._order_popup_buttons[k] = btn

        self._order_popup_win = popup

        try:
            bind_target = self.host_window.winfo_toplevel()
        except Exception:
            bind_target = self.host_window
        popup_prefix = str(popup)

        def _on_outside_press(ev):
            if self._order_popup_win is not popup:
                return
            w = getattr(ev, "widget", None)
            if w is popup or (popup_prefix and str(w).startswith(popup_prefix + ".")):
                return
            try:
                px = popup.winfo_rootx()
                py = popup.winfo_rooty()
                pw = popup.winfo_width()
                ph = popup.winfo_height()
                xr = getattr(ev, "x_root", None)
                yr = getattr(ev, "y_root", None)
                if all(isinstance(v, (int, float)) for v in (px, py, pw, ph, xr, yr)) and pw > 1 and ph > 1:
                    if px <= xr <= px + pw and py <= yr <= py + ph:
                        return
            except Exception:
                pass
            self._dismiss_order_popup()

        bindings = []
        for seq, handler in (
            ("<ButtonPress-1>", _on_outside_press),
            ("<ButtonPress-3>", _on_outside_press),
            ("<Escape>", lambda _e: self._dismiss_order_popup()),
        ):
            try:
                fid = bind_target.bind(seq, handler, add="+")
                bindings.append((bind_target, seq, fid))
            except Exception:
                pass
        try:
            fid = popup.bind("<Escape>", lambda _e: self._dismiss_order_popup(), add="+")
            bindings.append((popup, "<Escape>", fid))
        except Exception:
            pass

        def _unbind():
            for tgt, seq, fid in bindings:
                try:
                    tgt.unbind(seq, fid)
                except Exception:
                    pass

        self._order_popup_unbind = _unbind

        x_root = getattr(event, "x_root", 0)
        y_root = getattr(event, "y_root", 0)
        try:
            popup.update_idletasks()
            pw = popup.winfo_reqwidth()
            ph = popup.winfo_reqheight()
            sw = popup.winfo_screenwidth()
            sh = popup.winfo_screenheight()
            cur_r, cur_c = divmod(cur_idx, num_cols)
            if isinstance(pw, (int, float)) and isinstance(ph, (int, float)) and pw > 0 and ph > 0:
                cell_w = pw / max(1, num_cols)
                cell_h = ph / max(1, num_rows)
                pos_x = int(round(x_root - (cur_c + 0.5) * cell_w))
                pos_y = int(round(y_root - (cur_r + 0.5) * cell_h))
                if isinstance(sw, (int, float)) and isinstance(sh, (int, float)) and sw > 0 and sh > 0:
                    pos_x = max(4, min(int(sw) - int(pw) - 4, pos_x))
                    pos_y = max(4, min(int(sh) - int(ph) - 4, pos_y))
                popup.geometry(f"+{pos_x}+{pos_y}")
            popup.deiconify()
            popup.lift()
        except Exception:
            pass

    def swap_dispenser_order(self, row: int, col: int, target_order: int):
        """Swap firing timestamps between dispenser at (row, col) and the dispenser at 1-based target_order."""
        try:
            if self._is_optimising:
                return
            self.L.disp_coords.sort(key=lambda d: d.timestamp)
            cur_idx = next((i for i, d in enumerate(self.L.disp_coords) if (d.row, d.col) == (row, col)), None)
            tgt_idx = int(target_order) - 1
            if cur_idx is None or tgt_idx < 0 or tgt_idx >= len(self.L.disp_coords) or cur_idx == tgt_idx:
                return

            cur_disp = self.L.disp_coords[cur_idx]
            tgt_disp = self.L.disp_coords[tgt_idx]
            if abs(cur_disp.timestamp - tgt_disp.timestamp) > 1e-12:
                self.L.disp_coords[cur_idx] = Dispenser(cur_disp.row, cur_disp.col, tgt_disp.timestamp, cur_disp.cleared)
                self.L.disp_coords[tgt_idx] = Dispenser(tgt_disp.row, tgt_disp.col, cur_disp.timestamp, tgt_disp.cleared)
                self.L.disp_coords.sort(key=lambda d: d.timestamp)
            else:
                # Equal timestamps fallback: reorder in list and assign strictly increasing timestamps
                self.L.disp_coords[cur_idx], self.L.disp_coords[tgt_idx] = tgt_disp, cur_disp
                base_ts = time.time()
                self.L.disp_coords = [
                    Dispenser(d.row, d.col, base_ts + i * 1e-4, d.cleared)
                    for i, d in enumerate(self.L.disp_coords)
                ]

            self._refresh_grid_tile_images()
            self.recalculate_all()
        finally:
            self._dismiss_order_popup()

    def _on_tile_left_release(self, event, row: int, col: int, btn: tk.Button):
        self._dismiss_order_popup()
        if self._is_optimising or not self._pointer_inside_widget(btn, event):
            return "break"
        if getattr(event, "state", 0) & 0x0004:
            return self.set_cleared_or_blocked(row, col)
        if self.grid_states[row][col] == 1 and self.L.num_disps >= 2:
            tile_px = self._compute_tile_size(self.L.size.length, self.L.size.width)
            ordered_coords = sorted(self.L.disp_coords, key=lambda d: d.timestamp)
            order_num = next(
                (idx + 1 for idx, d in enumerate(ordered_coords) if (d.row, d.col) == (row, col)),
                None,
            )
            rect = self._badge_rects.get((tile_px, order_num)) if order_num is not None else None
            if rect is not None:
                x0, y0, _x1, _y1 = rect
            else:
                x0 = max(0, tile_px - 18)
                y0 = max(0, tile_px - 18)
            try:
                bw = btn.winfo_width()
                bh = btn.winfo_height()
            except Exception:
                bw, bh = tile_px, tile_px
            off_x = max(0.0, (bw - tile_px) / 2.0) if isinstance(bw, (int, float)) and bw > tile_px else 0.0
            off_y = max(0.0, (bh - tile_px) / 2.0) if isinstance(bh, (int, float)) and bh > tile_px else 0.0
            img_x = getattr(event, "x", 0) - off_x
            img_y = getattr(event, "y", 0) - off_y
            if img_x >= x0 and img_y >= y0:
                self._open_dispenser_order_menu(event, row, col)
                return "break"
        self.add_dispenser(row, col)
        return "break"

    def add_dispenser(self, row: int, col: int, cleared: bool = False):
        """Toggle a dispenser at (row, col), updating order numbers without label overlay bugs."""
        if self._is_optimising:
            return
        if (row, col) in self.L.blocked_blocks:
            self.L.blocked_blocks.remove((row, col))

        if self.grid_states[row][col] == 1:
            self.grid_states[row][col] = 0
            self.L.disp_coords = [d for d in self.L.disp_coords if (d.row, d.col) != (row, col)]
        else:
            self.grid_states[row][col] = 1
            status = CLEARED if cleared else UNCLEARED
            self.L.disp_coords.append(Dispenser(row, col, time.time(), status))

        self.L.num_disps = len(self.L.disp_coords)
        self._refresh_grid_tile_images()
        self.schedule_recalculate()

    def set_cleared_or_blocked(self, row: int, col: int):
        """Middle-click / Ctrl+click toggles cleared status (dispenser) or blocked block (nylium)."""
        if self._is_optimising:
            return "break"
        if self.grid_states[row][col] == 0:
            if (row, col) in self.L.blocked_blocks:
                self.L.blocked_blocks.remove((row, col))
            else:
                self.L.blocked_blocks.append((row, col))
        else:
            for idx, disp in enumerate(self.L.disp_coords):
                if (disp.row, disp.col) == (row, col):
                    new_status = UNCLEARED if disp.cleared == CLEARED else CLEARED
                    self.L.disp_coords[idx] = Dispenser(row, col, disp.timestamp, new_status)
                    break
        self._refresh_grid_tile_images()
        self.schedule_recalculate()
        return "break"

    def reset_grid(self, remove_blocked: bool = True):
        """Clear placed dispensers (and optionally blocked blocks)."""
        if self._is_optimising:
            return
        if remove_blocked:
            self.L.blocked_blocks = []
        self.L.disp_coords = []
        self.L.num_disps = 0
        self.D.selected_block = ()
        self._refresh_grid_tile_images()
        self.recalculate_all()

    def _on_shift_reset(self, _event=None):
        self.reset_all()
        return "break"

    def reset_all(self, _event=None):
        """Reset grid and all parameters to Crimson defaults."""
        if self._is_optimising:
            return "break"
        self.L = build_default_core()
        self.D.selected_block = ()
        self._sync_controls_from_layout()
        self.rebuild_grid()
        self.recalculate_all()
        return "break"

    # --- Evaluation & Inspector ---

    def _fmt_num(self, value: float) -> str:
        """Format floating-point metrics using the user's Config -> Decimal Places setting."""
        try:
            dp = max(1, min(5, int(self.dp_var.get())))
        except Exception:
            dp = DEFAULT_DP
        val = float(value)
        if abs(val) < 0.5 * (10 ** (-dp)):
            val = 0.0
        return f"{val:.{dp}f}"

    def schedule_recalculate(self):
        """Coalesce rapid tile clicks before running calculation."""
        if self.update_job is not None:
            try:
                self.host_window.after_cancel(self.update_job)
            except Exception:
                pass
            self.update_job = None
        delay = max(10, min(120, self.L.cycles * max(1, self.L.num_disps) * 4))
        self.update_job = self.host_window.after(delay, self.recalculate_all)

    def recalculate_all(self):
        """Compute outputs, block stats, and compute-time estimate."""
        self.update_job = None
        self.update_compute_estimate()
        eval_layout = self.L

        t0 = time.perf_counter()
        try:
            dist_data = calculate_fungus_distribution(eval_layout)
        except ValueError as err:
            self.progress_text_var.set(str(err))
            return None
        dt_ms = (time.perf_counter() - t0) * 1000.0
        self._last_eval_ms = dt_ms
        self._last_dist_data = dist_data
        ms_str = f"{dt_ms:.2f}" if dt_ms < 10.0 else f"{dt_ms:.1f}"
        self.evals_status_var.set(f"Last calc: 1 eval ({ms_str} ms)")

        self._sync_hide_wb_pref_from_disk(refresh_ui=False)
        self.calculate(dist_data)
        self._refresh_bm_efficiency_band(dist_data)
        if self.D.selected_block:
            self.display_block_info(dist_data=dist_data)
        else:
            self._clear_block_stats()
        return dist_data

    def calculate(self, dist_data: Optional[PlayerlessCoreOutput] = None):
        """Update persistent Output rows without recreating widgets."""
        if dist_data is None:
            dist_data = calculate_fungus_distribution(self.L)
        self._last_dist_data = dist_data

        total_foliage = dist_data.total_foliage
        total_des_fungi = dist_data.total_des_fungi
        bm_for_prod = dist_data.bm_for_prod
        bm_for_grow = dist_data.bm_for_grow
        bm_total = dist_data.bm_total
        total_wart_blocks, *_ = calc_huge_fungus_distribution(self.L, dist_data)
        net_bm = total_wart_blocks / WARTS_PER_BM - bm_total

        fungi_word = "Warped" if self.L.nylium_type == WARPED else "Crimson"
        names = [
            f"  \u2022 {fungi_word} Fungi",
            "  \u2022 to Produce a Fungus",
            "  \u2022 for Production",
            "  \u2022 for Growth",
            "  \u2022 Foliage",
            "  \u2022 Wart Blocks",
            "Net Bone Meal",
        ]
        bm_per_fung = (bm_for_prod / total_des_fungi) if total_des_fungi > 1e-12 else 0.0
        show_wb = bool(self._show_wb_in_outputs)
        if getattr(self, "_bm_section_hdr_lbl", None) is not None:
            self._bm_section_hdr_lbl.config(
                text="Bone Meal (Wart Blocks):" if show_wb else "Bone Meal:"
            )

        def _fmt_bm_row(bm_val: float) -> str:
            bm_text = self._fmt_num(bm_val)
            if not show_wb:
                return bm_text
            wb_text = self._fmt_num(bm_val * WARTS_PER_BM)
            return f"{bm_text} ({wb_text})"

        vals = [
            self._fmt_num(total_des_fungi),
            _fmt_bm_row(bm_per_fung),
            _fmt_bm_row(bm_for_prod),
            _fmt_bm_row(bm_for_grow),
            self._fmt_num(total_foliage),
            self._fmt_num(total_wart_blocks),
            _fmt_bm_row(net_bm),
        ]
        for idx, row_pair in enumerate(self._output_rows):
            if row_pair is None:
                continue
            lbl, val_lbl = row_pair
            lbl.config(text=names[idx])
            val_fg = colours.fg
            if idx == 6:
                val_fg = colours.aqua_green if net_bm >= 0 else colours.vermillion
            val_lbl.config(text=vals[idx], fg=val_fg)

    def _clear_block_stats(self):
        self.D.selected_block = ()
        self.block_hint_lbl.grid()
        for lbl, val in self._block_rows:
            lbl.grid_remove()
            val.grid_remove()

    def display_block_info(self, row: Optional[int] = None, col: Optional[int] = None, dist_data: Optional[PlayerlessCoreOutput] = None):
        """Show per-block and per-dispenser stats cleanly, guarding zero-output dispensers."""
        length, width = self.L.size.length, self.L.size.width
        if row is not None and col is not None:
            if (row, col) == self.D.selected_block:
                self._clear_block_stats()
                return None
            self.D.selected_block = (row, col)
        elif self.D.selected_block:
            row, col = self.D.selected_block
            if row >= length or col >= width:
                self._clear_block_stats()
                return None
        else:
            self._clear_block_stats()
            return None

        if dist_data is None:
            self.update_compute_estimate()
            dist_data = calculate_fungus_distribution(self.L)

        disp_foliage_grids = dist_data.disp_foliage_grids
        disp_des_fungi_grids = dist_data.disp_des_fungi_grids
        sel_fungi_amount = float(np.sum(disp_des_fungi_grids, axis=(0, 1))[row, col]) if self.L.num_disps > 0 else 0.0
        sel_foliage_amount = (
            float(np.sum(disp_foliage_grids, axis=(0, 1))[row, col]) - sel_fungi_amount
            if self.L.num_disps > 0
            else 0.0
        )

        fungi_word = "Warped" if self.L.nylium_type == WARPED else "Crimson"
        rows_data: List[Tuple[str, str]] = [
            (f"{fungi_word} Fungi at ({row}, {col})", self._fmt_num(sel_fungi_amount)),
            (f"Foliage at ({row}, {col})", self._fmt_num(max(0.0, sel_foliage_amount))),
        ]

        disp_idx = next(
            (i for i, coord in enumerate(self.L.disp_coords) if (row, col) == (coord.row, coord.col)),
            None,
        )
        if disp_idx is not None:
            disp_bm_used = getattr(dist_data, "disp_bm_used", None)
            if disp_bm_used is not None and len(disp_bm_used) > disp_idx:
                bone_meal_used = float(disp_bm_used[disp_idx])
            else:
                bone_meal_used = 0.0
                for cyc in range(self.L.cycles):
                    if cyc == 0:
                        if disp_idx == 0:
                            prior_occ = 0.0
                        else:
                            prior_occ = float(np.sum(disp_foliage_grids[:disp_idx, cyc, row, col]))
                    else:
                        prior_occ = float(np.sum(disp_foliage_grids[:, :cyc, row, col])) + (
                            float(np.sum(disp_foliage_grids[:disp_idx, cyc, row, col])) if disp_idx > 0 else 0.0
                        )
                    bone_meal_used += max(0.0, 1.0 - prior_occ)

            fungi_produced = float(np.sum(disp_des_fungi_grids[disp_idx]))
            bm_per_fungus = (bone_meal_used / fungi_produced) if fungi_produced > 1e-12 else 0.0
            rows_data.extend([
                (f"{fungi_word} Fungi Produced", self._fmt_num(fungi_produced)),
                ("Bone Meal Used", self._fmt_num(bone_meal_used)),
                ("Bone Meal per Fungi", self._fmt_num(bm_per_fungus)),
                ("Position", f"{disp_idx + 1}"),
                ("Cleared", "Yes" if self.L.disp_coords[disp_idx].cleared == CLEARED else "No"),
            ])

        self.block_hint_lbl.grid_remove()
        for idx, (lbl, val_lbl) in enumerate(self._block_rows):
            if idx < len(rows_data):
                lbl.config(text=rows_data[idx][0])
                val_lbl.config(text=rows_data[idx][1])
                lbl.grid()
                val_lbl.grid()
            else:
                lbl.grid_remove()
                val_lbl.grid_remove()
        return dist_data

    # --- Asynchronous Optimisation with Progress Bar & Cancellation ---

    def _configure_pause_button(self, mode: str):
        """Apply consistent raised styling to Pause/Resume across idle, active, and paused states."""
        if mode == "active":
            self.pause_button.configure(
                state=tk.NORMAL,
                text="Pause",
                bg="#4DA6FF",
                fg=BTN_DARK_FG,
                activebackground="#358CE6",
                activeforeground=BTN_DARK_FG,
                relief=tk.RAISED,
                bd=2,
                cursor="hand2",
            )
        elif mode == "paused":
            self.pause_button.configure(
                state=tk.NORMAL,
                text="Resume",
                bg=colours.aqua_green,
                fg=BTN_DARK_FG,
                activebackground="#009574",
                activeforeground=BTN_DARK_FG,
                relief=tk.RAISED,
                bd=2,
                cursor="hand2",
            )
        else:
            self.pause_button.configure(
                state=tk.DISABLED,
                text="Pause",
                bg="#222220",
                fg="#585856",
                disabledforeground="#585856",
                relief=tk.RAISED,
                bd=2,
                cursor="arrow",
            )

    def _set_running_ui_state(self, running: bool):
        self._is_optimising = running
        ctrl_state = tk.DISABLED if running else tk.NORMAL
        combo_state = "disabled" if running else "readonly"
        for stepper in (self.row_spin, self.col_spin, self.cycles_spin):
            for child_attr in ("_entry", "_minus_btn", "_plus_btn"):
                w = getattr(stepper, child_attr, None)
                if w is not None:
                    try:
                        w.configure(state=ctrl_state)
                        if child_attr != "_entry":
                            w.configure(cursor="arrow" if running else "hand2")
                    except Exception:
                        pass
        for w in (
            self.wb_per_fungus_slider,
            self.wb_readout_entry,
            self.disable_bm_check_chk,
            self.bc_effic_slider,
            self.bc_readout_entry,
            self.reset_grid_btn,
            self.reset_all_btn,
            self.import_yaml_btn,
            self.optimise_button,
            self.preview_heatmap_button,
            self.heatmap_button,
            self.include_cleared_chk,
        ):
            try:
                w.configure(state=ctrl_state)
            except Exception:
                pass
        for menu, item_labels in (
            (self._config_menu, ("Foliage Model", "Optimiser Mode")),
            (self._file_menu, ("Import Layout...", "Preview Heatmap...", "Export Custom Heatmaps...")),
        ):
            if menu is not None:
                for label in item_labels:
                    try:
                        menu.entryconfigure(_i18n.tr(label), state=ctrl_state)
                    except Exception:
                        pass
        for cbox in (self.solver_combo, self.optimiser_combo):
            try:
                cbox.configure(state=combo_state)
            except Exception:
                pass
        try:
            self.nylium_switch.set_enabled(not running)
        except Exception:
            pass
        if not running:
            self._is_paused = False
            self._update_optimiser_controls_state()
        else:
            self.run_time_slider.configure(state=tk.DISABLED)
            self._refresh_rt_unit_buttons()

        if running:
            self.preview_heatmap_button.configure(
                state=tk.DISABLED,
                bg="#222220",
                fg=DISABLED_FG,
                disabledforeground=DISABLED_FG,
                cursor="arrow",
            )
            self.heatmap_button.configure(
                state=tk.DISABLED,
                bg="#222220",
                fg=DISABLED_FG,
                disabledforeground=DISABLED_FG,
                cursor="arrow",
            )
            self._configure_pause_button("active")
            self.cancel_button.configure(
                state=tk.NORMAL,
                bg=colours.dark_orange,
                fg=BTN_DARK_FG,
                activeforeground=BTN_DARK_FG,
                relief=tk.RAISED,
                bd=2,
                cursor="hand2",
            )
        else:
            self.preview_heatmap_button.configure(
                state=tk.NORMAL,
                bg="#4DA6FF",
                fg=BTN_DARK_FG,
                disabledforeground=BTN_DARK_FG,
                cursor="hand2",
            )
            self.heatmap_button.configure(
                state=tk.NORMAL,
                bg=colours.aqua_green,
                fg=BTN_DARK_FG,
                disabledforeground=BTN_DARK_FG,
                cursor="hand2",
            )
            self._configure_pause_button("idle")
            self.cancel_button.configure(
                state=tk.DISABLED,
                bg=colours.bg_widget,
                fg=DISABLED_FG,
                relief=tk.RAISED,
                bd=2,
                cursor="arrow",
            )

    @staticmethod
    def _viable_coords_layout(L_opt: PlayerlessCore, chosen_mode: str) -> PlayerlessCore:
        """Return the optimised layout for viable-placement enumeration."""
        return L_opt

    @staticmethod
    def _call_with_supported_kwargs(fn, *args, **kwargs):
        """Invoke fn passing only kwargs accepted by its signature (handles test stubs cleanly)."""
        try:
            sig = inspect.signature(fn)
            has_var_kw = any(p.kind == inspect.Parameter.VAR_KEYWORD for p in sig.parameters.values())
            if has_var_kw:
                filtered = kwargs
            else:
                filtered = {k: v for k, v in kwargs.items() if k in sig.parameters}
        except Exception:
            filtered = kwargs
        return fn(*args, **filtered)

    @staticmethod
    def _fallback_unique_d4_layouts(best_coords, best_val: float) -> list:
        placements = [[int(d.row), int(d.col), int(d.cleared)] for d in best_coords]
        return [(float(best_val), 0.0, placements)]

    def _reattach_background_optimisation(self):
        """Reattach an active or recently finished embedded background optimisation."""
        if not self.embedded:
            return
        mgr = get_optimiser_manager()
        job = mgr.get_embedded_job()
        if job is None:
            return
        if job.status in ("running", "paused"):
            mgr.poll_job(finalize_done=True)

        if job.status in ("running", "paused"):
            self._active_job = job
            self._cancel_event = job.cancel_event
            self._pause_event = job.pause_event
            self._progress_queue = job.progress_queue
            self._worker_thread = job.worker_thread
            self._opt_start_time = job.start_time
            self._paused_total_sec = job.paused_total_sec
            self._pause_started_at = job.pause_started_at
            self._active_run_time = job.active_run_time
            self._active_opt_mode = job.chosen_mode
            self._last_progress_item = job.last_progress_item
            self._is_paused = job.is_paused

            self._set_running_ui_state(True)
            if job.is_paused:
                self._configure_pause_button("paused")
            elif job.cancelling:
                self._configure_pause_button("idle")
                self.cancel_button.configure(state=tk.DISABLED, cursor="arrow")

            self.progress_pct_var.set(job.last_pct)
            self.progress_text_var.set(job.last_text)
            if getattr(job, "alt_active", False):
                self._show_alt_progress(job.alt_pct, job.alt_text)
            else:
                self._hide_alt_progress()
            if job.last_evals > 0:
                self.evals_status_var.set(f"Evals done: {job.last_evals:,}")
            self._poll_job = self.host_window.after(60, self._poll_optimise_queue)
        elif job.done_payload is not None and not job.result_delivered:
            payload = job.done_payload
            already_applied = bool(job.saved_state_applied)
            mgr.mark_delivered(job)
            if already_applied:
                self.progress_pct_var.set(job.last_pct)
                self.progress_text_var.set(job.last_text)
                if job.last_evals > 0:
                    self.evals_status_var.set(f"Evals done: {job.last_evals:,}")
                _, _mode, best_coords, best_val, _cnt, alt_count, unique_layouts, was_cancelled, error = payload
                if best_coords and error is None:
                    self._record_last_optimal_layouts(
                        unique_layouts or self._fallback_unique_d4_layouts(best_coords, best_val),
                        best_val,
                    )
                if error is not None:
                    self.host_window.after(
                        20,
                        lambda err=error: messagebox.showwarning("Optimisation Error", str(err), parent=self.host_window),
                    )
                elif not best_coords:
                    notice = job.last_text
                    self.host_window.after(
                        20,
                        lambda msg=notice: messagebox.showinfo("Optimisation Notice", msg, parent=self.host_window),
                    )
                elif not was_cancelled and alt_count is not None:
                    self.host_window.after(
                        20,
                        lambda ac=alt_count, ul=unique_layouts, bv=best_val: self.print_viable_coords(
                            ac, unique_layouts=ul, optimal_fungi=bv
                        ),
                    )
            else:
                self.host_window.after(10, lambda p=payload: self._finish_optimisation(p))

    def optimise(self):
        """Launch Branch-and-Bound or Simulated Annealing in a worker thread with progress bar."""
        if self._is_optimising:
            return
        mgr = get_optimiser_manager()
        can_start, running_job = mgr.can_start_new()
        if not can_start:
            active_desc = running_job.platform_label if running_job is not None else "Background job"
            messagebox.showinfo(
                "Optimisation Already Running",
                f"An optimisation is already running ({active_desc}).\n\n"
                "Only one optimisation runs at a time so CPU cores and progress tracking stay fast and uncluttered.\n"
                "Pause, cancel, or wait for the active optimisation to finish first.",
                parent=self.host_window,
            )
            return
        mgr.dismiss_if_finished()

        self._dismiss_order_popup()
        self._on_dimension_edit()
        self._on_cycles_edit()
        if self.L.num_disps == 0:
            messagebox.showinfo(
                "No Dispensers",
                "Place at least 1 dispenser on the grid to specify how many dispensers to optimise.",
                parent=self.host_window,
            )
            return

        # Sync latest scalar slider/input state before freezing
        if self._disable_bm_check or bool(self.disable_bm_check_var.get()):
            self.L.wb_per_fungus = UNCONSTRAINED_WB_PER_FUNGUS
        else:
            slider_bm = self._quantize_bm_step(float(self.wb_per_fungus_slider.get()))
            if abs(slider_bm - self._wb_to_bm(self.L.wb_per_fungus)) >= 0.025 or float(self.L.wb_per_fungus) >= UNCONSTRAINED_WB_THRESHOLD:
                self.L.wb_per_fungus = self._bm_to_wb(slider_bm)

        # Brute Force reuses the Branch-and-Bound pipeline (same progress/results plumbing) with pruning off.
        brute_force = self.L.optimiser_mode == OPTIMISER_BRUTE
        chosen_mode = OPTIMISER_BNB if brute_force else self.L.optimiser_mode
        eff_solver = self.L.solver_type

        eval_nylium = self.L.nylium_type if chosen_mode == OPTIMISER_SA else CRIMSON
        L_opt = PlayerlessCore(
            num_disps=self.L.num_disps,
            disp_coords=[d.copy() for d in self.L.disp_coords],
            size=Dimensions(self.L.size.length, self.L.size.width),
            nylium_type=eval_nylium,
            cycles=self.L.cycles,
            blocked_blocks=list(self.L.blocked_blocks),
            wb_per_fungus=self.L.wb_per_fungus,
            blast_chamber_effic=self.L.blast_chamber_effic,
            run_time=self.L.run_time,
            additional_property=False,
            solver_type=eff_solver,
            optimiser_mode=chosen_mode,
        )

        if chosen_mode == OPTIMISER_BNB:
            feasible, reason = check_bnb_feasibility(L_opt)
            if not feasible:
                use_sa = messagebox.askyesno(
                    "Branch-and-Bound Not Applicable",
                    f"{reason}\n\nRun Simulated Annealing for {self.run_time_label_var.get()} instead?",
                    parent=self.host_window,
                )
                if not use_sa:
                    return
                chosen_mode = OPTIMISER_SA
                eval_nylium = self.L.nylium_type
                L_opt = replace(L_opt, nylium_type=eval_nylium, optimiser_mode=OPTIMISER_SA)

        self._cancel_event = threading.Event()
        self._pause_event = threading.Event()
        self._progress_queue = queue.Queue()
        self._is_paused = False
        self._opt_start_time = time.monotonic()
        self._paused_total_sec = 0.0
        self._pause_started_at = None
        self._active_run_time = max(1, int(L_opt.run_time))
        self._active_opt_mode = chosen_mode
        self._last_progress_item = None

        if self.L.nylium_type == WARPED:
            warped_prefix = (
                "Using native Warped evaluation \u2022 "
                if chosen_mode == OPTIMISER_SA
                else "Using Crimson maths for Warped core \u2022 "
            )
        else:
            warped_prefix = ""
        if chosen_mode == OPTIMISER_BNB:
            start_text = f"{warped_prefix}Starting " + ("Brute Force..." if brute_force else "Exact Branch-and-Bound...")
        else:
            start_text = f"{warped_prefix}Starting Simulated Annealing ({self.run_time_label_var.get()})..."
        self.progress_pct_var.set(0.0)
        self.progress_text_var.set(start_text)
        self._hide_alt_progress()

        nylium_word = "Warped" if self.L.nylium_type == WARPED else "Crimson"
        mode_word = ("Brute Force" if brute_force else "BnB") if chosen_mode == OPTIMISER_BNB else "Annealing"
        job = BackgroundOptimisationJob(
            job_id=mgr.next_job_id(),
            session_key="embedded" if self.embedded else f"window:{self.window_id}",
            embedded=bool(self.embedded),
            platform_label=f"{self.L.size.length}x{self.L.size.width} {nylium_word} \u2022 {mode_word}",
            chosen_mode=chosen_mode,
            eval_nylium=int(eval_nylium),
            nylium_type=int(self.L.nylium_type),
            include_cleared=bool(self._include_cleared),
            cancel_event=self._cancel_event,
            pause_event=self._pause_event,
            progress_queue=self._progress_queue,
            start_time=self._opt_start_time,
            active_run_time=self._active_run_time,
            last_text=start_text,
        )
        self._active_job = job
        mgr.register_job(job)

        self._set_running_ui_state(True)

        pq = self._progress_queue
        cancel_ev = self._cancel_event
        pause_ev = self._pause_event

        def _on_bnb_progress(checked: int, total: int, best_val: float, pruned: int):
            pq.put(("progress", "bnb", checked, total, best_val, pruned))

        def _on_sa_progress(checked: int, total: int, best_val: float):
            pq.put(("progress", "sa", checked, total, best_val, 0))

        def _on_alt_progress(pct: float, checked: int, total: int, found: int):
            pq.put(("alt_progress", int(checked), int(total), int(found), float(pct)))

        def _worker():
            try:
                search_cleared = bool(job.include_cleared)
                solver_candidates: List[Dispenser] = []
                if chosen_mode == OPTIMISER_BNB:
                    best_coords, best_val, count = self._call_with_supported_kwargs(
                        optimise_bnb,
                        L_opt,
                        progress_callback=_on_bnb_progress,
                        cancel_event=cancel_ev,
                        pause_event=pause_ev,
                        include_cleared=search_cleared,
                        candidate_out=solver_candidates,
                        brute_force=brute_force,
                    )
                else:
                    best_coords, best_val, count = self._call_with_supported_kwargs(
                        start_optimisation,
                        L_opt,
                        solver_type=L_opt.solver_type,
                        eval_nylium_type=eval_nylium,
                        progress_callback=_on_sa_progress,
                        cancel_event=cancel_ev,
                        pause_event=pause_ev,
                        include_cleared=search_cleared,
                        candidate_out=solver_candidates,
                    )
                alt_count = None
                unique_layouts = None
                if best_coords and not cancel_ev.is_set():
                    if chosen_mode == OPTIMISER_SA:
                        pq.put(("alt_progress", 0, 0, 0, 0.0))
                    L_viable = self._viable_coords_layout(L_opt, chosen_mode)
                    all_metrics = None
                    try:
                        discover_fn = getattr(_backend_mod, "discover_optimal_layouts", None)
                        if callable(discover_fn):
                            all_metrics, unique_layouts = self._call_with_supported_kwargs(
                                discover_fn,
                                L_viable,
                                best_coords,
                                best_val,
                                seed_layouts=solver_candidates,
                                cancel_event=cancel_ev,
                                progress_callback=_on_alt_progress if chosen_mode == OPTIMISER_SA else None,
                            )
                    except Exception:
                        all_metrics = None
                        unique_layouts = None
                    try:
                        alt_count = self._call_with_supported_kwargs(
                            output_viable_coords,
                            L_viable,
                            best_coords,
                            best_val,
                            metrics_override=all_metrics,
                        )
                    except Exception:
                        alt_count = None
                    if not unique_layouts:
                        try:
                            collect_fn = getattr(_backend_mod, "collect_viable_coords", None) or collect_viable_coords
                            filter_fn = getattr(_backend_mod, "filter_unique_d4_layouts", None) or filter_unique_d4_layouts
                            if callable(collect_fn) and callable(filter_fn):
                                collected = collect_fn(L_viable, best_coords, best_val)
                                metrics_list = (
                                    collected[0]
                                    if isinstance(collected, tuple) and len(collected) >= 1 and isinstance(collected[0], list)
                                    else collected
                                )
                                unique_layouts = filter_fn(metrics_list, L_viable.size)
                        except Exception:
                            unique_layouts = None
                    if not unique_layouts:
                        unique_layouts = self._fallback_unique_d4_layouts(best_coords, best_val)
                pq.put(("done", chosen_mode, best_coords, best_val, count, alt_count, unique_layouts, cancel_ev.is_set(), None))
            except Exception as exc:
                pq.put(("done", chosen_mode, [], 0.0, 0, None, None, cancel_ev.is_set(), exc))

        self._worker_thread = threading.Thread(target=_worker, daemon=True)
        job.worker_thread = self._worker_thread
        self._worker_thread.start()
        self._poll_job = self.host_window.after(60, self._poll_optimise_queue)

    def _show_alt_progress(self, pct: float, text: str) -> None:
        if not self._alt_progress_visible:
            try:
                self.alt_progress_frame.pack(fill=tk.X, pady=(self._pad(2), 0))
            except Exception:
                pass
            self._alt_progress_visible = True
        self.alt_progress_pct_var.set(min(100.0, max(0.0, float(pct))))
        self.alt_progress_text_var.set(str(text))

    def _hide_alt_progress(self) -> None:
        if self._alt_progress_visible:
            try:
                self.alt_progress_frame.pack_forget()
            except Exception:
                pass
            self._alt_progress_visible = False
        self.alt_progress_pct_var.set(0.0)
        self.alt_progress_text_var.set("")

    def _active_elapsed_seconds(self) -> float:
        now = time.monotonic()
        paused_extra = (now - self._pause_started_at) if self._pause_started_at is not None else 0.0
        return max(0.0, now - self._opt_start_time - self._paused_total_sec - paused_extra)

    def _format_progress_status(self, item: tuple) -> Tuple[float, str]:
        _, mode, checked, total, best_val, pruned = item
        pct = (100.0 * checked / total) if total > 0 else 0.0
        elapsed = self._active_elapsed_seconds()
        el_int = int(elapsed)
        elapsed_str = f"{el_int}s" if el_int < 60 else f"{el_int // 60}m {el_int % 60}s"

        if mode == "bnb":
            if checked > 0 and total > checked and elapsed >= 0.2:
                rem_sec = (total - checked) / (checked / elapsed)
                eta_str = format_eta(rem_sec)
            elif total > 0 and checked >= total:
                eta_str = "~0s left"
            else:
                eta_str = "estimating..."
        else:
            rem_sec = max(0.0, self._active_run_time - elapsed)
            eta_str = format_eta(rem_sec)

        paused_prefix = "Paused \u2022 " if self._is_paused else ""
        if mode == "bnb":
            text = (
                f"{paused_prefix}Checked {checked:,} / {total:,} positions ({pct:.1f}%)  \u2022  "
                f"{elapsed_str} elapsed, {eta_str}  \u2022  Pruned: {pruned:,}  \u2022  Best: {best_val:.5f}"
            )
        else:
            text = (
                f"{paused_prefix}Checked {checked:,} / ~{total:,} layouts ({pct:.1f}%)  \u2022  "
                f"{elapsed_str} elapsed, {eta_str}  \u2022  Best: {best_val:.5f}"
            )
        return min(100.0, pct), text

    def toggle_pause_optimisation(self):
        """Pause or resume the active optimisation worker without losing elapsed/ETA accuracy."""
        if not self._is_optimising or self._pause_event is None:
            return
        if self._active_job is not None:
            job = get_optimiser_manager().toggle_pause()
            if job is not None:
                self._is_paused = job.is_paused
                self._paused_total_sec = job.paused_total_sec
                self._pause_started_at = job.pause_started_at
                self._configure_pause_button("paused" if job.is_paused else "active")
                self.progress_pct_var.set(job.last_pct)
                self.progress_text_var.set(job.last_text)
            return
        if self._pause_event.is_set():
            if self._pause_started_at is not None:
                self._paused_total_sec += max(0.0, time.monotonic() - self._pause_started_at)
                self._pause_started_at = None
            self._is_paused = False
            self._pause_event.clear()
            self._configure_pause_button("active")
            if self._last_progress_item is not None:
                pct, text = self._format_progress_status(self._last_progress_item)
                self.progress_pct_var.set(pct)
                self.progress_text_var.set(text)
            else:
                self.progress_text_var.set("Resuming optimisation...")
        else:
            self._pause_started_at = time.monotonic()
            self._is_paused = True
            self._pause_event.set()
            self._configure_pause_button("paused")
            if self._last_progress_item is not None:
                pct, text = self._format_progress_status(self._last_progress_item)
                self.progress_pct_var.set(pct)
                self.progress_text_var.set(text)
            else:
                self.progress_text_var.set("Paused \u2022 Optimisation paused...")

    def cancel_optimisation(self):
        """Request early cancellation of a running optimisation."""
        if self._active_job is not None:
            get_optimiser_manager().cancel_active()
            self._is_paused = False
            self._pause_started_at = None
            self.progress_text_var.set("Cancelling optimisation...")
            self._configure_pause_button("idle")
            self.cancel_button.configure(state=tk.DISABLED, cursor="arrow")
            return
        if self._cancel_event is not None:
            self._cancel_event.set()
            if self._pause_event is not None:
                self._pause_event.clear()
            self._is_paused = False
            self._pause_started_at = None
            self.progress_text_var.set("Cancelling optimisation...")
            self._configure_pause_button("idle")
            self.cancel_button.configure(state=tk.DISABLED, cursor="arrow")

    def _poll_optimise_queue(self):
        self._poll_job = None
        if self._cleaned_up or self._progress_queue is None:
            return

        if self._active_job is not None:
            job, latest_progress, done_payload = get_optimiser_manager().poll_job(finalize_done=True)
            if job is not None:
                self._last_progress_item = job.last_progress_item
                if job.last_evals > 0:
                    self.evals_status_var.set(f"Evals done: {job.last_evals:,}")
                if job.alt_active:
                    self.progress_pct_var.set(100.0)
                    self.progress_text_var.set(job.last_text)
                    self._show_alt_progress(job.alt_pct, job.alt_text)
                elif latest_progress is not None or (job.last_progress_item is not None and not self._is_paused and done_payload is None):
                    self.progress_pct_var.set(job.last_pct)
                    self.progress_text_var.set(job.last_text)
            if done_payload is not None:
                self._finish_optimisation(done_payload)
                return
            if not self._cleaned_up:
                self._poll_job = self.host_window.after(60, self._poll_optimise_queue)
            return

        done_payload = None
        latest_progress = None
        latest_alt = None
        while True:
            try:
                item = self._progress_queue.get_nowait()
            except queue.Empty:
                break
            if item[0] == "progress":
                latest_progress = item
                self._last_progress_item = item
                self.evals_status_var.set(f"Evals done: {item[2]:,}")
            elif item[0] == "alt_progress":
                latest_alt = item
            elif item[0] == "done":
                done_payload = item

        if latest_alt is not None:
            alt_pct, alt_text = BackgroundOptimisationJob.format_alt_progress_status(latest_alt)
            self.progress_pct_var.set(100.0)
            self.progress_text_var.set("Annealing complete — checking for other optimal layout versions...")
            self._show_alt_progress(alt_pct, alt_text)
        elif latest_progress is not None:
            pct, text = self._format_progress_status(latest_progress)
            self.progress_pct_var.set(pct)
            self.progress_text_var.set(text)
        elif self._last_progress_item is not None and not self._is_paused and done_payload is None:
            pct, text = self._format_progress_status(self._last_progress_item)
            self.progress_pct_var.set(pct)
            self.progress_text_var.set(text)

        if done_payload is not None:
            self._finish_optimisation(done_payload)
            return

        if not self._cleaned_up:
            self._poll_job = self.host_window.after(60, self._poll_optimise_queue)

    def _finish_optimisation(self, done_payload):
        _, mode, best_coords, best_val, count, alt_count, unique_layouts, was_cancelled, error = done_payload
        if self._active_job is not None:
            get_optimiser_manager().mark_delivered(self._active_job)
            self._active_job = None
        self._set_running_ui_state(False)
        self._worker_thread = None

        if error is not None:
            self._hide_alt_progress()
            self.progress_pct_var.set(0.0)
            self.progress_text_var.set(f"Optimisation error: {error}")
            messagebox.showwarning("Optimisation Error", str(error), parent=self.host_window)
            return

        if not best_coords or len(best_coords) == 0:
            self._hide_alt_progress()
            self.progress_pct_var.set(0.0)
            msg = (
                "Cancelled before a feasible layout was found."
                if was_cancelled
                else "No feasible layout found for the current wart block efficiency target."
            )
            self.progress_text_var.set(msg)
            messagebox.showinfo("Optimisation Notice", msg, parent=self.host_window)
            return

        self.progress_pct_var.set(100.0 if not was_cancelled else self.progress_pct_var.get())
        self.L.disp_coords = [
            Dispenser(d.row, d.col, time.time() + i * 1e-4, d.cleared) for i, d in enumerate(best_coords)
        ]
        self.L.num_disps = len(self.L.disp_coords)
        self._refresh_grid_tile_images()
        self.recalculate_all()
        self.evals_status_var.set(f"Evals done: {count:,}")
        self._record_last_optimal_layouts(
            unique_layouts or self._fallback_unique_d4_layouts(best_coords, best_val),
            best_val,
        )

        warped_tail = (
            " (Crimson objective used; Warped metrics shown)"
            if self.L.nylium_type == WARPED and mode == OPTIMISER_BNB
            else ""
        )
        unit_word = "positions" if mode == OPTIMISER_BNB else "layouts"
        if was_cancelled:
            self._hide_alt_progress()
            self.progress_text_var.set(
                f"Cancelled after {count:,} {unit_word} — applied best found ({best_val:.5f}){warped_tail}"
            )
        else:
            mode_name = "BnB" if mode == OPTIMISER_BNB else "Annealing"
            self.progress_text_var.set(
                f"{mode_name} complete: {count:,} {unit_word} checked, best {best_val:.5f}{warped_tail}"
            )
            if mode == OPTIMISER_SA:
                n_u = len(unique_layouts) if unique_layouts is not None else (int(alt_count) if alt_count is not None else 1)
                ver_word = "version" if n_u == 1 else "versions"
                self._show_alt_progress(
                    100.0,
                    f"Finished generating layout versions: {n_u:,} unique optimal {ver_word} found.",
                )
            else:
                self._hide_alt_progress()
            if alt_count is not None:
                self.print_viable_coords(alt_count, unique_layouts=unique_layouts, optimal_fungi=best_val)

    # --- Import / Export & Dialogs ---

    def _resolve_layouts_dir(self) -> str:
        if os.path.isdir("layouts"):
            return "layouts"
        pkg_layouts = _resolve_asset_path("layouts")
        return pkg_layouts if os.path.isdir(pkg_layouts) else "."

    def _apply_imported_layout(self, loaded: PlayerlessCore, source_label: str):
        loaded.blocked_blocks = [tuple(b) for b in loaded.blocked_blocks]
        loaded.size = Dimensions(
            max(1, min(MAX_SIDE_LEN, int(loaded.size.length))),
            max(1, min(MAX_SIDE_LEN, int(loaded.size.width))),
        )
        loaded.cycles = max(1, min(SLIDER_MAX_CYCLES, int(loaded.cycles)))
        loaded.solver_type = self._normalize_solver(getattr(loaded, "solver_type", DEFAULT_SOLVER))
        loaded.optimiser_mode = self._normalize_optimiser(getattr(loaded, "optimiser_mode", DEFAULT_OPTIMISER))
        if float(loaded.wb_per_fungus) >= UNCONSTRAINED_WB_THRESHOLD or abs(float(loaded.wb_per_fungus) - 120.0) < 0.5:
            loaded.wb_per_fungus = UNCONSTRAINED_WB_PER_FUNGUS
        self.L = loaded
        self.D.selected_block = ()
        self._sync_controls_from_layout()
        self.rebuild_grid()
        self.recalculate_all()
        self.progress_text_var.set(f"Imported layout: {source_label}")

    def import_layout(self):
        """Import a layout YAML file, supporting older files missing newer fields."""
        if self._is_optimising:
            return
        init_dir = self._resolve_layouts_dir()
        file_path = filedialog.askopenfilename(
            title="Import Layout",
            initialdir=init_dir,
            filetypes=(("YAML files", "*.yaml"), ("All files", "*.*")),
            parent=self.host_window,
        )
        if not file_path:
            return
        try:
            loaded = PlayerlessCore.from_yaml(file_path)
            self._apply_imported_layout(loaded, os.path.basename(file_path))
        except Exception as err:
            messagebox.showerror("Import Error", f"Could not load layout:\n{err}", parent=self.host_window)
            return

    def import_layout_from_clipboard(self):
        """Paste a YAML layout directly from the system clipboard."""
        if self._is_optimising:
            return
        try:
            clip_text = self.host_window.clipboard_get()
        except Exception:
            clip_text = ""
        if not clip_text or not str(clip_text).strip():
            messagebox.showerror("Import Error", "Clipboard is empty or does not contain text.", parent=self.host_window)
            return
        try:
            loaded = PlayerlessCore.from_yaml_str(clip_text)
            self._apply_imported_layout(loaded, "clipboard")
        except Exception as err:
            messagebox.showerror("Import Error", f"Could not parse clipboard YAML:\n{err}", parent=self.host_window)

    def export_layout(self):
        """Export the current layout to YAML."""
        self._on_dimension_edit()
        self._on_cycles_edit()
        init_dir = self._resolve_layouts_dir()
        file_path = filedialog.asksaveasfilename(
            title="Export Layout",
            initialdir=init_dir,
            defaultextension=".yaml",
            filetypes=(("YAML files", "*.yaml"), ("All files", "*.*")),
            parent=self.host_window,
        )
        if not file_path:
            return
        try:
            self.L.to_yaml(file_path)
            self.progress_text_var.set(f"Exported layout to {os.path.basename(file_path)}")
        except Exception as err:
            messagebox.showerror("Export Error", f"Could not save layout:\n{err}", parent=self.host_window)

    def export_layout_to_clipboard(self):
        """Copy the serialized YAML layout straight to the system clipboard."""
        self._on_dimension_edit()
        self._on_cycles_edit()
        try:
            yaml_str = self.L.to_yaml_str()
            self.host_window.clipboard_clear()
            self.host_window.clipboard_append(yaml_str)
            self.host_window.update_idletasks()
            self.progress_text_var.set("Copied layout YAML to clipboard")
        except Exception as err:
            messagebox.showerror("Export Error", f"Could not copy layout to clipboard:\n{err}", parent=self.host_window)

    def preview_heatmap(self):
        """Open an interactive matplotlib 3D/2D heatmap preview for the active platform."""
        if self._is_optimising:
            return
        self._on_dimension_edit()
        self._on_cycles_edit()
        if self._heatmap_preview_win is not None:
            try:
                if self._heatmap_preview_win.winfo_exists():
                    self._heatmap_preview_win.destroy()
            except Exception:
                pass
            self._heatmap_preview_win = None
        if self._optimal_gallery_win is not None:
            try:
                if self._optimal_gallery_win.winfo_exists():
                    self._optimal_gallery_win.destroy()
            except Exception:
                pass
            self._optimal_gallery_win = None
        try:
            from src.Heatmap_Preview import open_heatmap_preview

            win = open_heatmap_preview(
                self.host_window,
                self.L,
                ui_scale=self.ui_scale,
                on_export_excel=self.export_heatmaps,
            )
            self._heatmap_preview_win = win
            return win
        except Exception as err:
            messagebox.showwarning(
                "Heatmap Preview Error",
                f"Could not render heatmap preview:\n{err}",
                parent=self.host_window,
            )
            return None

    def export_heatmaps(self):
        """Export custom huge fungus heatmaps to a user-chosen Excel workbook."""
        if self._is_optimising:
            return
        self._on_dimension_edit()
        self._on_cycles_edit()
        out_path = filedialog.asksaveasfilename(
            title="Export Custom Heatmaps",
            initialfile="weighted_fungi_heatmap.xlsx",
            defaultextension=".xlsx",
            filetypes=(("Excel Workbook", "*.xlsx"), ("All files", "*.*")),
            parent=self.host_window,
        )
        if not out_path:
            return
        disp_des_fungi_grids = calculate_fungus_distribution(self.L).disp_des_fungi_grids
        platform_dims = Dimensions(self.L.size.length, self.L.size.width)
        result = export_custom_heatmaps(platform_dims, np.sum(disp_des_fungi_grids, axis=(0, 1)), output_path=out_path)
        if result == 0:
            messagebox.showinfo("Success", f"Heatmaps successfully exported to:\n{out_path}", parent=self.host_window)
        else:
            messagebox.showwarning("Export Error", f"An error occurred:\n{result}", parent=self.host_window)

    @staticmethod
    def _extract_gallery_placements(entry) -> List[Tuple[int, int, int]]:
        """Extract [(row, col, cleared), ...] from a viable-layout metric entry."""
        raw = entry
        if isinstance(entry, dict):
            raw = entry.get("coords", entry.get("placements", []))
        elif isinstance(entry, tuple) and len(entry) >= 3:
            raw = entry[2]
        out: List[Tuple[int, int, int]] = []
        for pos in raw or ():
            if hasattr(pos, "row") and hasattr(pos, "col"):
                out.append((int(pos.row), int(pos.col), int(getattr(pos, "cleared", UNCLEARED))))
            elif isinstance(pos, (list, tuple)) and len(pos) >= 2:
                clr = int(pos[2]) if len(pos) >= 3 else UNCLEARED
                out.append((int(pos[0]), int(pos[1]), clr))
        return out

    @staticmethod
    def _display_labels_for_layout(
        placements: List[Tuple[int, int, int]], fixed_k: Optional[int] = None
    ) -> List[Optional[int]]:
        """Return display badge numbers per dispenser (None when order is irrelevant, k+1 for unordered tails)."""
        m = len(placements)
        if m == 0:
            return []
        if fixed_k is None:
            fixed_k = m
        k = max(0, min(m, int(fixed_k)))
        if k == 0:
            return [None] * m
        if k < m - 1:
            return [i + 1 if i < k else k + 1 for i in range(m)]
        return [i + 1 for i in range(m)]

    @staticmethod
    def _compute_arrow_segments(
        placements: List[Tuple[int, int, int]],
        tile_px: int,
        fixed_k: Optional[int] = None,
    ) -> List[Tuple[float, float, float, float, float, float, float, float, float, float, bool]]:
        """Compute firing-order arrow segments ``(..., is_unordered_tail)`` in board pixels."""
        m = len(placements)
        if m < 2:
            return []
        k = m if fixed_k is None else max(0, min(m, int(fixed_k)))
        if k == 0:
            return []

        edges: List[Tuple[int, int, bool]] = []
        if k < m - 1:
            for i in range(k - 1):
                edges.append((i, i + 1, False))
            for j in range(k, m):
                edges.append((k - 1, j, True))
        else:
            for i in range(m - 1):
                edges.append((i, i + 1, False))

        segs = []
        trim_start = float(tile_px) * 0.22
        trim_end = float(tile_px) * 0.26
        head_len = max(5.0, float(tile_px) * 0.21)
        for src_i, dst_i, is_unordered in edges:
            r1, c1, _ = placements[src_i]
            r2, c2, _ = placements[dst_i]
            x1 = (c1 + 0.5) * tile_px
            y1 = (r1 + 0.5) * tile_px
            x2 = (c2 + 0.5) * tile_px
            y2 = (r2 + 0.5) * tile_px
            dx, dy = x2 - x1, y2 - y1
            dist = math.hypot(dx, dy)
            if dist < 4.0:
                continue
            ux, uy = dx / dist, dy / dist
            px, py = -uy, ux
            s_off = min(trim_start, dist * 0.25)
            e_off = min(trim_end, dist * 0.28)
            sx, sy = x1 + ux * s_off, y1 + uy * s_off
            tip_x, tip_y = x2 - ux * e_off, y2 - uy * e_off
            if math.hypot(tip_x - sx, tip_y - sy) < 4.0:
                sx, sy, tip_x, tip_y = x1, y1, x2, y2
            base_x = tip_x - ux * head_len
            base_y = tip_y - uy * head_len
            segs.append((sx, sy, tip_x, tip_y, base_x, base_y, ux, uy, px, py, is_unordered))
        return segs

    @staticmethod
    def _dist_box_to_segment(
        bx0: float, by0: float, bx1: float, by1: float, ax: float, ay: float, bx: float, by: float
    ) -> float:
        """Exact Euclidean distance between axis-aligned box [bx0..bx1]x[by0..by1] and segment [A, B]."""
        dx, dy = bx - ax, by - ay
        # Sample dense t plus Liang-Barsky intersection check so crossing the box returns 0.0
        t0, t1 = 0.0, 1.0
        for p, q in ((-dx, ax - bx0), (dx, bx1 - ax), (-dy, ay - by0), (dy, by1 - ay)):
            if abs(p) < 1e-12:
                if q < 0.0:
                    t0 = 2.0
                    break
            else:
                r = q / p
                if p < 0.0:
                    if r > t1:
                        t0 = 2.0
                        break
                    t0 = max(t0, r)
                else:
                    if r < t0:
                        t0 = 2.0
                        break
                    t1 = min(t1, r)
        if t0 <= t1:
            return 0.0

        def _pt_to_box(qx: float, qy: float) -> float:
            cx = max(bx0, min(bx1, qx))
            cy = max(by0, min(by1, qy))
            return math.hypot(qx - cx, qy - cy)

        def _pt_to_seg(qx: float, qy: float) -> float:
            l2 = dx * dx + dy * dy
            if l2 <= 1e-12:
                return math.hypot(qx - ax, qy - ay)
            t = max(0.0, min(1.0, ((qx - ax) * dx + (qy - ay) * dy) / l2))
            return math.hypot(qx - (ax + t * dx), qy - (ay + t * dy))

        best = min(_pt_to_box(ax, ay), _pt_to_box(bx, by))
        for cx in (bx0, bx1):
            for cy in (by0, by1):
                best = min(best, _pt_to_seg(cx, cy))
        return best

    @classmethod
    def _pick_badge_corner(
        cls,
        row: int,
        col: int,
        order_num: int,
        tile_px: int,
        arrow_segs: List[Tuple[float, float, float, float, float, float, float, float, float, float]],
        compact: bool = True,
    ) -> str:
        """Choose the tile corner ('br'|'tl'|'tr'|'bl') with maximum clearance from all arrows."""
        if not arrow_segs:
            return "br"
        shaft_w = max(1, int(round(tile_px * 0.055)))
        outline_half = (shaft_w + 2) * 0.5
        head_half_w = max(2.6, float(tile_px) * 0.11)
        min_safe = outline_half + 1.5

        tile_x = col * tile_px
        tile_y = row * tile_px
        scores: Dict[str, float] = {}
        for corner in ("br", "tl", "tr", "bl"):
            x0, y0, x1, y1, *_ = cls._measure_order_badge(order_num, tile_px, corner=corner, compact=compact)
            gx0, gy0, gx1, gy1 = tile_x + x0, tile_y + y0, tile_x + x1, tile_y + y1
            best_clear = float("inf")
            for sx, sy, tip_x, tip_y, base_x, base_y, _ux, _uy, _px, _py, *_rest in arrow_segs:
                d_shaft = cls._dist_box_to_segment(gx0, gy0, gx1, gy1, sx, sy, tip_x, tip_y) - outline_half
                d_head = cls._dist_box_to_segment(gx0, gy0, gx1, gy1, base_x, base_y, tip_x, tip_y) - (head_half_w + 1.2)
                best_clear = min(best_clear, d_shaft, d_head)
            scores[corner] = best_clear

        if scores["br"] >= min_safe:
            return "br"
        return max(("br", "tl", "tr", "bl"), key=lambda k: scores[k])

    @classmethod
    def _draw_firing_arrows(
        cls,
        board_img: Image.Image,
        placements: List[Tuple[int, int, int]],
        tile_px: int,
        fixed_k: Optional[int] = None,
    ) -> Image.Image:
        """Overlay sleek firing-order arrows onto a board sprite respecting invariant tail prefix ``fixed_k``."""
        segs = cls._compute_arrow_segments(placements, tile_px, fixed_k=fixed_k)
        if not segs:
            return board_img
        img = board_img.convert("RGBA")
        overlay = Image.new("RGBA", img.size, (0, 0, 0, 0))
        draw = ImageDraw.Draw(overlay)

        shaft_w = max(1, int(round(tile_px * 0.055)))
        outline_w = shaft_w + 2
        head_half_w = max(2.6, float(tile_px) * 0.11)

        for sx, sy, tip_x, tip_y, base_x, base_y, ux, uy, px, py, is_unordered in segs:
            arrow_fill = (86, 186, 98, 245) if is_unordered else (255, 214, 70, 245)
            draw.line([(sx, sy), (base_x, base_y)], fill=(15, 15, 18, 220), width=outline_w)
            head_outer = [
                (tip_x + ux * 1.2, tip_y + uy * 1.2),
                (base_x - ux * 0.9 + px * (head_half_w + 1.1), base_y - uy * 0.9 + py * (head_half_w + 1.1)),
                (base_x - ux * 0.9 - px * (head_half_w + 1.1), base_y - uy * 0.9 - py * (head_half_w + 1.1)),
            ]
            draw.polygon(head_outer, fill=(15, 15, 18, 220))

            draw.line([(sx, sy), (base_x, base_y)], fill=arrow_fill, width=shaft_w)
            head_inner = [
                (tip_x, tip_y),
                (base_x + px * head_half_w, base_y + py * head_half_w),
                (base_x - px * head_half_w, base_y - py * head_half_w),
            ]
            draw.polygon(head_inner, fill=arrow_fill)

        return Image.alpha_composite(img, overlay)

    def show_unique_layouts_gallery(
        self,
        unique_layouts,
        optimal_fungi: Optional[float] = None,
        *,
        size_override: Optional[Tuple[int, int]] = None,
        nylium_override: Optional[int] = None,
        blocked_override: Optional[list] = None,
    ):
        """Open a paginated gallery modal displaying symmetry-unique optimal layouts via composite sprites."""
        layouts = list(unique_layouts or [])
        if not layouts and self.L.disp_coords:
            layouts = [
                (
                    optimal_fungi or 0.0,
                    0.0,
                    [[d.row, d.col, d.cleared] for d in self.L.disp_coords],
                )
            ]

        rows = max(1, int(size_override[0] if size_override is not None else self.L.size.length))
        cols = max(1, int(size_override[1] if size_override is not None else self.L.size.width))
        nylium_val = int(nylium_override if nylium_override is not None else self.L.nylium_type)
        blocked_src = blocked_override if blocked_override is not None else self.L.blocked_blocks
        pos_buckets: Dict[tuple, list] = {}
        for entry in layouts:
            pts = self._extract_gallery_placements(entry)
            gkey, _ = _backend_mod._align_and_key_geom_d4(pts, rows, cols)
            pos_buckets.setdefault(gkey, []).append(entry)

        grouped_layouts: list = []
        pos_totals: Dict[int, int] = {}
        pos_first_idx: Dict[int, int] = {}
        pos_coords_str: Dict[int, str] = {}
        layout_pos_nums: List[int] = []
        for pos_idx, group_entries in enumerate(pos_buckets.values(), start=1):
            pos_totals[pos_idx] = len(group_entries)
            pos_first_idx[pos_idx] = len(grouped_layouts)
            pts0 = sorted(self._extract_gallery_placements(group_entries[0]))
            pos_coords_str[pos_idx] = ", ".join(
                f"{{{r}, {c}}}" if clr == CLEARED else f"[{r}, {c}]" for r, c, clr in pts0
            )
            for entry in group_entries:
                grouped_layouts.append(entry)
                layout_pos_nums.append(pos_idx)
        layouts = grouped_layouts
        num_positions = len(pos_totals)

        win = tk.Toplevel(self.host_window)
        self._optimal_gallery_win = win
        try:
            top_parent = self.host_window.winfo_toplevel() if hasattr(self.host_window, "winfo_toplevel") else self.host_window
            win.transient(top_parent)
        except Exception:
            pass
        try:
            win.withdraw()
        except Exception:
            pass
        set_title_and_icon(win, "Unique Optimal Layouts", skip_prg_name=True)
        win.configure(bg=colours.bg)
        win._keep_images = []

        fungi_word = "Warped" if nylium_val == WARPED else "Crimson"
        nylium_key = "warped" if nylium_val == WARPED else "crimson"
        blocked_set = set(map(tuple, blocked_src))

        try:
            mon_l, mon_t, mon_r, mon_b = get_monitor_work_area(self.host_window)
            sw = int(mon_r - mon_l)
            sh = int(mon_b - mon_t)
        except Exception:
            mon_l, mon_t, mon_r, mon_b = 0, 0, 1920, 1080
            sw, sh = 1920, 1080
        if sw <= 1 or sh <= 1:
            mon_l, mon_t, mon_r, mon_b = 0, 0, 1920, 1080
            sw, sh = 1920, 1080

        count = len(layouts)
        pos_suffix = f" ({num_positions:,} Position{'s' if num_positions != 1 else ''})" if num_positions > 0 else ""
        opt_str = f"  \u2022  Optimal: {self._fmt_num(optimal_fungi)} {fungi_word} Fungi" if optimal_fungi is not None else ""
        hdr_frame = tk.Frame(win, bg=CARD_BG, highlightbackground=CARD_BORDER, highlightthickness=1, padx=self._pad(12), pady=self._pad(8))
        hdr_frame.pack(fill=tk.X, padx=self._pad(10), pady=(self._pad(10), self._pad(6)))
        hdr_title_lbl = tk.Label(
            hdr_frame,
            text=f"{count:,} Unique Optimal Layout{'s' if count != 1 else ''}{pos_suffix}{opt_str}",
            bg=CARD_BG,
            fg=colours.fg,
            font=self._scaled_font("Segoe UI Semibold", 11),
            wraplength=max(420, int(sw * 0.78)),
            justify=tk.LEFT,
            anchor="w",
        )
        hdr_title_lbl.pack(fill=tk.X)
        disp_word = "dispenser" if self.L.num_disps == 1 else "dispensers"
        cyc_word = "cycle" if self.L.cycles == 1 else "cycles"
        hdr_sub_lbl = tk.Label(
            hdr_frame,
            text=(
                f"{rows}x{cols} {fungi_word} platform  \u2022  {self.L.num_disps} {disp_word}  \u2022  "
                f"{self.L.cycles} {cyc_word}  \u2022  Grouped by Position  \u2022  "
                "Unlabelled / shared numbers & green arrows = order does not matter"
            ),
            bg=CARD_BG,
            fg=MUTED_FG,
            font=self._scaled_font("Segoe UI", 9),
            wraplength=max(360, int(sw * 0.56)),
            justify=tk.LEFT,
            anchor="w",
        )
        hdr_sub_lbl.pack(fill=tk.X, pady=(self._pad(2), 0))

        body = tk.Frame(win, bg=colours.bg)
        body.pack(fill=tk.BOTH, expand=True, padx=self._pad(10), pady=(0, self._pad(6)))
        body.grid_rowconfigure(0, weight=1)
        body.grid_columnconfigure(0, weight=0)
        body.grid_columnconfigure(1, weight=1)
        body.grid_columnconfigure(2, weight=0)

        sidebar_w = int(round(190 * self.ui_scale))
        sidebar_outer = tk.Frame(
            body,
            bg=CARD_BG,
            highlightbackground=CARD_BORDER,
            highlightthickness=1,
            width=sidebar_w,
        )
        sidebar_outer.grid(row=0, column=0, rowspan=2, sticky="ns", padx=(0, self._pad(8)))
        try:
            sidebar_outer.grid_propagate(False)
        except Exception:
            pass
        sidebar_outer.grid_rowconfigure(1, weight=1)
        sidebar_outer.grid_columnconfigure(0, weight=1)

        tk.Label(
            sidebar_outer,
            text=f"Positions ({num_positions:,})" if num_positions else "Positions",
            bg=HEADER_BG,
            fg=colours.fg,
            font=self._scaled_font("Segoe UI Semibold", 9),
            anchor="w",
            padx=self._pad(8),
            pady=self._pad(4),
        ).grid(row=0, column=0, columnspan=2, sticky="ew")

        sb_canvas = tk.Canvas(sidebar_outer, bg=CARD_BG, highlightthickness=0, bd=0, width=max(80, sidebar_w - 16))
        sb_vbar = tk.Scrollbar(sidebar_outer, orient="vertical", command=sb_canvas.yview)
        sb_canvas.configure(yscrollcommand=sb_vbar.set)
        sb_canvas.grid(row=1, column=0, sticky="nsew")
        sb_vbar.grid(row=1, column=1, sticky="ns")

        sb_inner = tk.Frame(sb_canvas, bg=CARD_BG)
        sb_win_id = sb_canvas.create_window((0, 0), window=sb_inner, anchor="nw")
        sb_inner.bind("<Configure>", lambda _e: sb_canvas.configure(scrollregion=sb_canvas.bbox("all")))
        sb_canvas.bind("<Configure>", lambda e: sb_canvas.itemconfigure(sb_win_id, width=e.width))
        unbind_sb_wheel = bind_canvas_mousewheel(sidebar_outer, sb_canvas)

        canvas = tk.Canvas(body, bg=colours.bg, highlightthickness=0)
        vbar = tk.Scrollbar(body, orient="vertical", command=canvas.yview)
        hbar = tk.Scrollbar(body, orient="horizontal", command=canvas.xview)
        canvas.configure(yscrollcommand=vbar.set, xscrollcommand=hbar.set)
        canvas.grid(row=0, column=1, sticky="nsew")
        vbar.grid(row=0, column=2, sticky="ns")
        hbar.grid(row=1, column=1, sticky="ew")

        inner = tk.Frame(canvas, bg=colours.bg)
        canvas.create_window((0, 0), window=inner, anchor="nw")
        inner.bind("<Configure>", lambda _e: canvas.configure(scrollregion=canvas.bbox("all")))
        unbind_wheel = bind_canvas_mousewheel(canvas, canvas)

        tile_px = max(26, min(38, int(round(270 * self.ui_scale)) // max(rows, cols)))
        grid_px_w = cols * tile_px
        card_outer_w = grid_px_w + 2 * self._pad(8) + 2 * self._pad(7) + 6

        def _compute_cols_for_width(avail_w: int) -> int:
            usable = max(1, int(avail_w) - self._pad(14))
            fit = max(1, usable // max(1, card_outer_w))
            return max(1, min(fit, max(1, count)))

        max_init_w = max(520, int(sw * 0.64) - sidebar_w)
        desired_init_cols = max(
            1,
            min(
                4,
                max(1, count),
                max(2 if count >= 2 else 1, (max_init_w - 40) // max(1, card_outer_w)),
            ),
        )
        cols_per_row = [desired_init_cols]

        page_size = GALLERY_PAGE_SIZE
        total_pages = max(1, math.ceil(count / page_size))
        current_page = [0]
        page_cards: List[tk.Frame] = []
        page_sections: List[tk.Frame] = []
        page_card_groups: List[List[tk.Frame]] = []
        collapsed_positions: set = set()
        page_sec_meta: Dict[int, dict] = {}
        sidebar_buttons: Dict[int, tk.Button] = {}
        active_sidebar_pos: List[Optional[int]] = [1 if num_positions > 0 else None]
        sprite_cache: Dict[Tuple[str, Optional[int], str], Optional[Image.Image]] = {}
        prefix_cache: Dict[Tuple[Tuple[int, int, int], ...], int] = {}
        page_var = tk.StringVar(value="")
        show_arrows_var = tk.BooleanVar(value=True)

        def _get_fixed_k_for_card(placements: List[Tuple[int, int, int]]) -> int:
            key = tuple(placements)
            if key not in prefix_cache:
                try:
                    prefix_cache[key] = compute_fixed_firing_prefix(self.L, placements)
                except Exception:
                    prefix_cache[key] = len(placements)
            return prefix_cache[key]

        def _cached_pil_sprite(
            kind: str, order_num: Optional[int] = None, corner: str = "br"
        ) -> Optional[Image.Image]:
            s_key = (kind, order_num, corner)
            if s_key not in sprite_cache:
                sprite_cache[s_key] = self._get_pil_tile(kind, tile_px, order_num, corner=corner)
            return sprite_cache[s_key]

        def _build_composite_photo(
            placements: List[Tuple[int, int, int]],
            labels: List[Optional[int]],
            fixed_k: int,
        ):
            base_sprite = _cached_pil_sprite(nylium_key)
            if base_sprite is None:
                return None
            try:
                segs = (
                    self._compute_arrow_segments(placements, tile_px, fixed_k=fixed_k)
                    if show_arrows_var.get()
                    else []
                )
                draw_arrows = len(segs) > 0
                disp_pos_map = {
                    (r, c): (labels[i], clr)
                    for i, (r, c, clr) in enumerate(placements)
                }
                board_img = Image.new("RGBA", (cols * tile_px, rows * tile_px), (20, 48, 36, 255))
                for r in range(rows):
                    y_px = r * tile_px
                    for c in range(cols):
                        if (r, c) in disp_pos_map:
                            lbl_num, clr = disp_pos_map[(r, c)]
                            kind = "cleared" if clr == CLEARED else "dispenser"
                            sprite = _cached_pil_sprite(kind, None if draw_arrows else lbl_num)
                        elif (r, c) in blocked_set:
                            sprite = _cached_pil_sprite("blocked")
                        else:
                            sprite = base_sprite
                        if sprite is None:
                            return None
                        board_img.paste(sprite, (c * tile_px, y_px))
                if draw_arrows:
                    board_img = self._draw_firing_arrows(board_img, placements, tile_px, fixed_k=fixed_k)
                    draw_board = ImageDraw.Draw(board_img)
                    for i, (dr, dc, _clr) in enumerate(placements):
                        lbl_num = labels[i]
                        if lbl_num is not None and 0 <= dr < rows and 0 <= dc < cols:
                            corner = self._pick_badge_corner(dr, dc, lbl_num, tile_px, segs, compact=True)
                            x0, y0, x1, y1, ox, oy, pad_x, pad_y, font_obj, text = self._measure_order_badge(
                                lbl_num, tile_px, corner=corner, draw_obj=draw_board, compact=True
                            )
                            tx, ty = dc * tile_px, dr * tile_px
                            draw_board.rectangle(
                                [(tx + x0, ty + y0), (tx + x1, ty + y1)],
                                fill=(16, 16, 18, 235),
                                outline=(95, 95, 100, 255),
                            )
                            draw_board.text(
                                (tx + x0 + pad_x - ox, ty + y0 + pad_y - oy),
                                text,
                                fill=(248, 248, 248, 255),
                                font=font_obj,
                            )
                return _create_pil_photo(board_img, master=win)
            except Exception:
                return None

        footer = tk.Frame(win, bg=colours.bg)
        footer.pack(fill=tk.X, padx=self._pad(10), pady=(0, self._pad(10)))

        nav_box = tk.Frame(footer, bg=colours.bg)
        nav_box.pack(side=tk.LEFT)
        nav_btn_kwargs = dict(
            bg=colours.bg_widget,
            fg=colours.fg,
            activebackground="#444443",
            activeforeground=colours.fg,
            disabledforeground=DISABLED_FG,
            relief=tk.RAISED,
            bd=2,
            highlightthickness=0,
            font=self._scaled_font("Segoe UI Semibold", 9),
            padx=self._pad(10),
            pady=self._pad(3),
            cursor="hand2",
        )
        prev_btn = tk.Button(nav_box, text="< Prev", command=lambda: _render_page(current_page[0] - 1), **nav_btn_kwargs)
        prev_btn.pack(side=tk.LEFT, padx=(0, self._pad(6)))
        page_lbl = tk.Label(
            nav_box,
            textvariable=page_var,
            bg=colours.bg,
            fg=MUTED_FG,
            font=self._scaled_font("Segoe UI Semibold", 9),
            padx=self._pad(6),
        )
        page_lbl.pack(side=tk.LEFT)
        next_btn = tk.Button(nav_box, text="Next >", command=lambda: _render_page(current_page[0] + 1), **nav_btn_kwargs)
        next_btn.pack(side=tk.LEFT, padx=(self._pad(6), 0))

        arrows_chk = tk.Checkbutton(
            footer,
            text="Show firing order arrows",
            variable=show_arrows_var,
            command=lambda: _render_page(current_page[0]),
            bg=colours.bg,
            fg=colours.fg,
            selectcolor=colours.bg_widget,
            activebackground=colours.bg,
            activeforeground=colours.fg,
            font=self._scaled_font("Segoe UI", 9),
            highlightthickness=0,
            bd=0,
            cursor="hand2",
        )
        arrows_chk.pack(side=tk.LEFT, padx=(self._pad(16), self._pad(8)))

        close_btn = tk.Button(
            footer,
            text="Close",
            command=win.destroy,
            bg=colours.bg_widget,
            fg=colours.fg,
            activebackground="#444443",
            activeforeground=colours.fg,
            relief=tk.RAISED,
            bd=2,
            highlightthickness=0,
            font=self._scaled_font("Segoe UI Semibold", 10),
            padx=self._pad(14),
            pady=self._pad(4),
            cursor="hand2",
        )
        close_btn.pack(side=tk.RIGHT)

        def _relayout_cards(target_cols: int):
            cols_per_row[0] = max(1, int(target_cols))
            n_cols = cols_per_row[0]
            for sec_cards in page_card_groups:
                for local_i, card in enumerate(sec_cards):
                    try:
                        card.grid_configure(
                            row=local_i // n_cols,
                            column=local_i % n_cols,
                            padx=self._pad(7),
                            pady=self._pad(7),
                            sticky="n",
                        )
                    except Exception:
                        pass
            try:
                inner.update_idletasks()
                canvas.configure(scrollregion=canvas.bbox("all"))
            except Exception:
                pass

        def _on_canvas_configure(event):
            w_ev = getattr(event, "width", 0)
            if not isinstance(w_ev, int) or w_ev <= 40:
                return
            try:
                hdr_title_lbl.configure(wraplength=max(320, int(w_ev) - self._pad(24)))
                hdr_sub_lbl.configure(wraplength=max(320, int(w_ev) - self._pad(24)))
            except Exception:
                pass
            new_cols = _compute_cols_for_width(w_ev)
            if new_cols != cols_per_row[0] and page_cards:
                _relayout_cards(new_cols)

        try:
            canvas.bind("<Configure>", _on_canvas_configure, add="+")
        except Exception:
            pass

        def _sync_sidebar_highlights():
            on_page_positions = set(page_sec_meta.keys())
            focused = active_sidebar_pos[0]
            for p_idx, sbtn in sidebar_buttons.items():
                if p_idx == focused:
                    bg_c = HEADER_BG
                    fg_c = colours.fg
                elif p_idx in on_page_positions:
                    bg_c = "#2B2C2C"
                    fg_c = colours.fg
                else:
                    bg_c = CARD_BG
                    fg_c = MUTED_FG
                try:
                    sbtn.configure(bg=bg_c, fg=fg_c)
                except Exception:
                    pass

        def _set_position_collapsed(p_num: int, collapse: bool):
            if collapse:
                collapsed_positions.add(p_num)
            else:
                collapsed_positions.discard(p_num)
            meta = page_sec_meta.get(p_num)
            if meta is not None:
                holder = meta["holder"]
                chev = meta["chevron"]
                try:
                    if collapse:
                        holder.pack_forget()
                        chev.configure(text="\u25b6")
                    else:
                        holder.pack(anchor="w")
                        chev.configure(text="\u25bc")
                    inner.update_idletasks()
                    canvas.configure(scrollregion=canvas.bbox("all"))
                except Exception:
                    pass

        def _toggle_position_collapse(p_num: int):
            _set_position_collapsed(p_num, p_num not in collapsed_positions)

        def _jump_to_position(p_num: int):
            collapsed_positions.discard(p_num)
            active_sidebar_pos[0] = p_num
            first_idx = pos_first_idx.get(p_num, 0)
            target_page = max(0, min(total_pages - 1, first_idx // page_size))
            if target_page != current_page[0]:
                _render_page(target_page)
            elif p_num in page_sec_meta and page_sec_meta[p_num]["holder"]:
                _set_position_collapsed(p_num, False)
            _sync_sidebar_highlights()
            meta = page_sec_meta.get(p_num)
            if meta is not None:
                try:
                    inner.update_idletasks()
                    y_off = int(meta["sec_frame"].winfo_y())
                    total_h = max(1, int(inner.winfo_reqheight()))
                    canvas.yview_moveto(min(1.0, max(0.0, y_off / total_h)))
                except Exception:
                    pass

        for p_idx in range(1, num_positions + 1):
            c_full = pos_coords_str.get(p_idx, "")
            c_short = c_full if len(c_full) <= 24 else f"{c_full[:21]}..."
            cnt_p = pos_totals.get(p_idx, 1)
            btn_text = f"Pos {p_idx} ({cnt_p})\n{c_short}" if c_short else f"Pos {p_idx} ({cnt_p})"
            sbtn = tk.Button(
                sb_inner,
                text=btn_text,
                command=lambda target_p=p_idx: _jump_to_position(target_p),
                bg=CARD_BG,
                fg=MUTED_FG,
                activebackground="#3E3E3D",
                activeforeground=colours.fg,
                relief=tk.FLAT,
                bd=0,
                highlightthickness=1,
                highlightbackground=CARD_BORDER,
                font=self._scaled_font("Segoe UI", 8),
                anchor="w",
                justify=tk.LEFT,
                padx=self._pad(6),
                pady=self._pad(4),
                cursor="hand2",
            )
            sbtn.pack(fill=tk.X, padx=self._pad(4), pady=(self._pad(3), 0))
            sidebar_buttons[p_idx] = sbtn

        def _render_page(target_page: int):
            p = max(0, min(total_pages - 1, int(target_page)))
            current_page[0] = p
            for old_sec in page_sections:
                try:
                    old_sec.destroy()
                except Exception:
                    pass
            page_sections.clear()
            page_cards.clear()
            page_card_groups.clear()
            page_sec_meta.clear()
            win._keep_images.clear()

            n_cols = max(1, cols_per_row[0])
            start_idx = p * page_size
            end_idx = min(count, start_idx + page_size)
            pos_accent = colours.warped if self.L.nylium_type == WARPED else colours.crimson

            # Partition the current page's slice into consecutive Position runs
            runs: List[Tuple[int, List[Tuple[int, object]]]] = []
            for offset, entry in enumerate(layouts[start_idx:end_idx]):
                global_idx = start_idx + offset
                p_num = layout_pos_nums[global_idx] if global_idx < len(layout_pos_nums) else 1
                if not runs or runs[-1][0] != p_num:
                    runs.append((p_num, []))
                runs[-1][1].append((global_idx, entry))

            for run_idx, (p_num, items) in enumerate(runs):
                sec_frame = tk.Frame(inner, bg=colours.bg)
                sec_frame.grid(row=run_idx, column=0, sticky="w", pady=(self._pad(4 if run_idx == 0 else 10), 0))
                page_sections.append(sec_frame)

                first_global = items[0][0]
                is_cont = first_global > 0 and layout_pos_nums[first_global - 1] == p_num
                total_for_pos = pos_totals.get(p_num, len(items))
                variant_word = "layout" if total_for_pos == 1 else "firing-order layouts"
                coords_label = pos_coords_str.get(p_num, "")
                coords_part = f"  \u2022  {coords_label}" if coords_label else ""
                cont_part = " (cont.)" if is_cont else ""
                pos_title = f"Position {p_num}{cont_part}{coords_part}  \u2022  {total_for_pos} {variant_word}"

                is_collapsed = p_num in collapsed_positions
                pos_banner = tk.Frame(
                    sec_frame,
                    bg=CARD_BG,
                    highlightbackground=pos_accent if p_num > 1 else CARD_BORDER,
                    highlightthickness=1,
                    cursor="hand2",
                )
                pos_banner.pack(fill=tk.X, padx=self._pad(7), pady=(0, self._pad(4)))
                strip = tk.Frame(pos_banner, bg=pos_accent, width=self._pad(4), cursor="hand2")
                strip.pack(side=tk.LEFT, fill=tk.Y)
                chev_lbl = tk.Label(
                    pos_banner,
                    text="\u25b6" if is_collapsed else "\u25bc",
                    bg=CARD_BG,
                    fg=MUTED_FG,
                    font=self._scaled_font("Segoe UI Semibold", 8),
                    padx=self._pad(6),
                    cursor="hand2",
                )
                chev_lbl.pack(side=tk.LEFT)
                banner_lbl = tk.Label(
                    pos_banner,
                    text=pos_title,
                    bg=CARD_BG,
                    fg=colours.fg,
                    font=self._scaled_font("Segoe UI Semibold", 9),
                    anchor="w",
                    padx=self._pad(2),
                    pady=self._pad(3),
                    cursor="hand2",
                )
                banner_lbl.pack(side=tk.LEFT, fill=tk.X, expand=True)
                for clickable in (pos_banner, strip, chev_lbl, banner_lbl):
                    clickable.bind("<Button-1>", lambda _e, pn=p_num: _toggle_position_collapse(pn), add="+")
                    ToolTip(clickable, "Click to collapse or expand layouts for this position.")

                cards_holder = tk.Frame(sec_frame, bg=colours.bg)
                if not is_collapsed:
                    cards_holder.pack(anchor="w")
                page_sec_meta[p_num] = {
                    "sec_frame": sec_frame,
                    "holder": cards_holder,
                    "chevron": chev_lbl,
                }
                sec_cards: List[tk.Frame] = []
                page_card_groups.append(sec_cards)

                for local_j, (global_idx, entry) in enumerate(items):
                    placements = self._extract_gallery_placements(entry)
                    fixed_k = _get_fixed_k_for_card(placements)
                    labels = self._display_labels_for_layout(placements, fixed_k)
                    disp_map = {(r, c): (labels[idx], clr) for idx, (r, c, clr) in enumerate(placements)}

                    card = tk.Frame(
                        cards_holder,
                        bg=CARD_BG,
                        highlightbackground=CARD_BORDER,
                        highlightthickness=1,
                        padx=self._pad(8),
                        pady=self._pad(8),
                    )
                    card.grid(
                        row=local_j // n_cols,
                        column=local_j % n_cols,
                        padx=self._pad(7),
                        pady=self._pad(7),
                        sticky="n",
                    )
                    page_cards.append(card)
                    sec_cards.append(card)
                    tk.Label(
                        card,
                        text=f"#{global_idx + 1} (Pos {p_num})" if num_positions > 1 else f"#{global_idx + 1}",
                        bg=CARD_BG,
                        fg=MUTED_FG,
                        font=self._scaled_font("Segoe UI Semibold", 9),
                        anchor="w",
                    ).pack(fill=tk.X, pady=(0, self._pad(4)))

                    composite_photo = _build_composite_photo(placements, labels, fixed_k)
                    if composite_photo is not None:
                        win._keep_images.append(composite_photo)
                        board_lbl = tk.Label(card, image=composite_photo, bd=1, relief=tk.SOLID, bg=colours.phtalo_green)
                        board_lbl._photo = composite_photo
                        board_lbl.pack()
                    else:
                        tile_grid = tk.Frame(card, bg=colours.phtalo_green, bd=1, relief=tk.SOLID)
                        tile_grid.pack()
                        for r in range(rows):
                            for c in range(cols):
                                if (r, c) in disp_map:
                                    order_num, clr = disp_map[(r, c)]
                                    kind = "cleared" if clr == CLEARED else "dispenser"
                                    photo = self._get_tile_photo(kind, tile_px, order_num)
                                elif (r, c) in blocked_set:
                                    photo = self._get_tile_photo("blocked", tile_px)
                                else:
                                    photo = self._get_tile_photo(nylium_key, tile_px)
                                if photo is not None:
                                    win._keep_images.append(photo)
                                cell = tk.Label(tile_grid, image=photo, bd=0, bg=colours.phtalo_green)
                                cell._photo = photo
                                cell.grid(row=r, column=c, padx=0, pady=0)

            if count > 0:
                page_var.set(f"Page {p + 1} / {total_pages} (#{start_idx + 1}\u2013#{end_idx} of {count:,})")
            else:
                page_var.set("Page 1 / 1 (0 layouts)")

            prev_btn.configure(state=tk.DISABLED if p <= 0 else tk.NORMAL, cursor="arrow" if p <= 0 else "hand2")
            next_btn.configure(
                state=tk.DISABLED if p >= total_pages - 1 else tk.NORMAL,
                cursor="arrow" if p >= total_pages - 1 else "hand2",
            )
            try:
                canvas.yview_moveto(0.0)
                canvas.configure(scrollregion=canvas.bbox("all"))
            except Exception:
                pass
            _sync_sidebar_highlights()

        _render_page(0)
        win._page_size = page_size
        win._total_pages = total_pages
        win._page_var = page_var
        win._prev_btn = prev_btn
        win._next_btn = next_btn
        win._page_cards = page_cards
        win._render_page = _render_page
        win._current_page = lambda: current_page[0]
        win._cols_per_row = lambda: cols_per_row[0]
        win._relayout_cards = _relayout_cards
        win._show_arrows_var = show_arrows_var
        win._arrows_chk = arrows_chk
        win._toggle_position_collapse = _toggle_position_collapse
        win._jump_to_position = _jump_to_position
        win._collapsed_positions = collapsed_positions
        win._sidebar_buttons = sidebar_buttons

        def _on_gallery_destroy(event=None):
            if event is None or getattr(event, "widget", None) is win:
                for fn in (unbind_wheel, unbind_sb_wheel):
                    if callable(fn):
                        try:
                            fn()
                        except Exception:
                            pass
                win._keep_images.clear()
                if self._optimal_gallery_win is win:
                    self._optimal_gallery_win = None

        try:
            win.bind("<Destroy>", _on_gallery_destroy, add="+")
            win.bind("<Escape>", lambda _e: win.destroy(), add="+")
        except Exception:
            pass

        try:
            win.update_idletasks()
            inner_rw = int(inner.winfo_reqwidth())
            inner_rh = int(inner.winfo_reqheight())
            hdr_rw = int(hdr_frame.winfo_reqwidth())
            hdr_rh = int(hdr_frame.winfo_reqheight())
            ftr_rh = int(footer.winfo_reqheight())
            req_w = max(sidebar_w + inner_rw + 64, hdr_rw + 44, sidebar_w + desired_init_cols * card_outer_w + 64)
            req_h = inner_rh + hdr_rh + ftr_rh + 54
            min_w = min(int(round(740 * self.ui_scale)), int(sw * 0.66))
            w = max(min_w, min(req_w, int(sw * 0.66)))
            max_h = min(int(sh * 0.80), int(round(820 * self.ui_scale)))
            min_h = min(max_h, int(round(560 * self.ui_scale)))
            h = max(min_h, min(req_h, max(min_h, max_h)))
            px = max(mon_l, mon_l + (sw - w) // 2)
            py = max(mon_t + 12, min(mon_t + (sh - h) // 2, max(mon_t + 12, mon_b - h - 68)))
            win.geometry(f"{w}x{h}+{px}+{py}")
            win.deiconify()
            win.lift()
            try:
                win.attributes("-topmost", True)
                win.after(
                    80,
                    lambda g_win=win: (
                        g_win.winfo_exists() and g_win.attributes("-topmost", False),
                        g_win.winfo_exists() and g_win.lift(),
                    ),
                )
            except Exception:
                pass
            try:
                win.focus_force()
            except Exception:
                pass
        except Exception:
            pass
        return win

    def _record_last_optimal_layouts(self, unique_layouts, optimal_fungi: Optional[float] = None) -> None:
        """Store a lightweight snapshot of the most recent optimal layouts and enable View menu."""
        if not unique_layouts:
            return
        serialized = []
        for entry in unique_layouts:
            pts = self._extract_gallery_placements(entry)
            if isinstance(entry, dict):
                f_val = float(entry.get("fungi", optimal_fungi or 0.0))
                bm_val = float(entry.get("bm", 0.0))
            elif isinstance(entry, (tuple, list)) and len(entry) >= 2:
                f_val = float(entry[0])
                bm_val = float(entry[1])
            else:
                f_val = float(optimal_fungi or 0.0)
                bm_val = 0.0
            serialized.append((f_val, bm_val, [[r, c, clr] for r, c, clr in pts]))
        self._last_optimal_snapshot = {
            "layouts": serialized,
            "optimal_fungi": float(optimal_fungi) if optimal_fungi is not None else None,
            "size": (int(self.L.size.length), int(self.L.size.width)),
            "nylium_type": int(self.L.nylium_type),
            "blocked_blocks": [(int(r), int(c)) for r, c in self.L.blocked_blocks],
        }
        if self._view_menu is not None:
            try:
                self._view_menu.entryconfigure(_i18n.tr("Optimal Layouts..."), state=tk.NORMAL)
            except Exception:
                pass

    def reopen_last_optimal_layouts(self):
        """Reopen the most recent Optimal Layouts gallery window (or bring it to front)."""
        if self._optimal_gallery_win is not None:
            try:
                if self._optimal_gallery_win.winfo_exists():
                    self._optimal_gallery_win.deiconify()
                    self._optimal_gallery_win.lift()
                    return self._optimal_gallery_win
            except Exception:
                pass
            self._optimal_gallery_win = None

        snap = self._last_optimal_snapshot
        if not snap or not snap.get("layouts"):
            messagebox.showinfo(
                "Optimal Layouts",
                "No optimal layout results are available yet. Run Optimise first.",
                parent=self.host_window,
            )
            return None
        return self.show_unique_layouts_gallery(
            snap["layouts"],
            snap.get("optimal_fungi"),
            size_override=snap.get("size"),
            nylium_override=snap.get("nylium_type"),
            blocked_override=snap.get("blocked_blocks"),
        )

    def print_viable_coords(self, result, unique_layouts=None, optimal_fungi: Optional[float] = None):
        if isinstance(result, (int, float)) and not isinstance(result, BaseException):
            n_layouts = int(result)
            transforms = 8 if self.L.size.length == self.L.size.width else 4
            trimmed_count = max(0, transforms * math.factorial(self.L.num_disps) - transforms)
            trimmed_string = (
                f"\n\nNote {trimmed_count:,} possible "
                "alternate placements (permutations of firing order) were trimmed "
                "for computational reasons."
            )
            file_path = "Alternate Dispenser Placements.txt"
            if n_layouts <= 0:
                message = (
                    "Optimisation complete. No additional matching placements within 0.1% of the best "
                    "were found; the best layout found has been applied on the grid."
                )
            elif n_layouts == 1:
                message = f"Optimisation complete: found 1 optimal layout (exported to {file_path})."
            else:
                message = (
                    f"Optimisation complete: found {n_layouts:,} equivalent optimal layouts within 0.1% "
                    f"of the best (exported to {file_path})."
                )
            message = f"{message}{trimmed_string if self.L.num_disps > 8 else ''}"
            layouts_for_gallery = (
                unique_layouts
                if unique_layouts
                else self._fallback_unique_d4_layouts(self.L.disp_coords, optimal_fungi or 0.0)
            )
            self._record_last_optimal_layouts(layouts_for_gallery, optimal_fungi)
            self._call_with_supported_kwargs(
                show_custom_message,
                title="Success",
                message=message,
                file_path=file_path,
                open_button_colour=colours.aqua_green,
                close_button_colour=colours.crimson,
                bg_colour=colours.bg,
                fg_colour=colours.fg,
                fg_button_colour=None,
                parent=self.host_window,
                extra_button_text="View Unique Layouts",
                extra_button_colour=colours.warped,
                extra_button_command=lambda: self.show_unique_layouts_gallery(layouts_for_gallery, optimal_fungi),
            )

    def _show_help(self, title: str, message: str):
        def _open():
            if self._cleaned_up:
                return
            help_fn = getattr(_helpers_mod, "show_help_dialog", None)
            if callable(help_fn):
                help_fn(title, message, parent=self.host_window, width=600)
            else:
                messagebox.showinfo(title, message, icon="info", parent=self.host_window)

        if isinstance(self.host_window, tk.Misc):
            try:
                self.host_window.after(15, _open)
                return
            except Exception:
                pass
        _open()

    def show_info_message(self):
        self._show_help(
            "Information",
            "This tool evaluates and optimises dispenser placement and firing order on a platform of nylium "
            "to maximise fungus production while satisfying a bone meal efficiency threshold.",
        )

    def show_use_message(self):
        self._show_help(
            "How to Use this Tool",
            "Each playerless nether tree farm core uses a platform of nylium with 1 or more dispensers.\n\n"
            "1. Set Length, Width, and Cycles using the - / + buttons or text boxes.\n"
            "2. Left-click tiles to place dispensers (in firing order) and check live outputs on the right. "
            "Click a placed dispenser's bottom-right order number to swap firing order.\n"
            "3. Choose Foliage Model "
            f"({SOLVER_DISPLAY_NAMES[SOLVER_KIRKWOOD]}, {SOLVER_DISPLAY_NAMES[SOLVER_EXACT]}, or "
            f"{SOLVER_DISPLAY_NAMES[SOLVER_LIGHT]}) and Optimiser Mode "
            "(Exact Branch-and-Bound or Simulated Annealing) before clicking Optimise.\n"
            "4. Use Pause / Resume or Cancel while optimising, and adjust Config -> Decimal Places (1-5) at any time.",
        )

    def show_advanced_features(self):
        self._show_help(
            "Advanced Features",
            "Middle-click or Ctrl+Left-click a dispenser to toggle a clearing dispenser, or on nylium to toggle a blocked block.\n\n"
            "Right-click any tile to inspect block and dispenser stats.\n\n"
            "Click the bottom-right corner badge of a placed dispenser (when 2+ dispensers are placed) to swap its firing order.\n\n"
            "Shift-click Reset Grid (or use Reset All) to restore Crimson defaults.\n\n"
            "Shift-click Export YAML / Import YAML to copy or paste layout YAML via clipboard.\n\n"
            "Double-click the Bone Meal / Fungus or Blast Chamber Eff. slider to reset it to its default.",
        )

    def cleanup(self):
        """Cancel scheduled callbacks, stop active worker, unbind events and prune tracking."""
        if self._cleaned_up:
            return
        self._cleaned_up = True

        self._dismiss_order_popup()
        if self._heatmap_preview_win is not None:
            try:
                if self._heatmap_preview_win.winfo_exists():
                    self._heatmap_preview_win.destroy()
            except Exception:
                pass
            self._heatmap_preview_win = None
        if self._optimal_gallery_win is not None:
            try:
                if self._optimal_gallery_win.winfo_exists():
                    self._optimal_gallery_win.destroy()
            except Exception:
                pass
            self._optimal_gallery_win = None
        detach_running_embedded = (
            self.embedded
            and self._active_job is not None
            and self._active_job.status in ("running", "paused")
        )
        if not detach_running_embedded:
            if self._cancel_event is not None:
                self._cancel_event.set()
            if self._pause_event is not None:
                self._pause_event.clear()
            if self._active_job is not None:
                get_optimiser_manager().mark_delivered(self._active_job)
        self._active_job = None
        for job_attr in ("update_job", "_bc_recalc_job", "_poll_job"):
            job_id = getattr(self, job_attr, None)
            if job_id is not None:
                try:
                    self.host_window.after_cancel(job_id)
                except Exception:
                    pass
                setattr(self, job_attr, None)

        for attr in ("_unbind_mousewheel", "_unbind_grid_zoom_wheel", "_unbind_right_mousewheel"):
            unbinder = getattr(self, attr, None)
            if callable(unbinder):
                try:
                    unbinder()
                except Exception:
                    pass
                setattr(self, attr, None)

        unsub_fn = getattr(_helpers_mod, "unsubscribe_preference_changes", None)
        if callable(unsub_fn):
            try:
                unsub_fn(self._pref_listener)
            except Exception:
                pass
        if self._focus_in_bind_id is not None:
            try:
                self.host_window.unbind("<FocusIn>", self._focus_in_bind_id)
            except Exception:
                pass
            self._focus_in_bind_id = None
        if self._destroy_bind_id is not None:
            try:
                self.container.unbind("<Destroy>", self._destroy_bind_id)
            except Exception:
                pass
            self._destroy_bind_id = None

        self._tile_photo_cache.clear()
        self._fallback_photos.clear()
        self._keep_images.clear()
        all_program_instances.pop(self.window_id, None)


# Preserve legacy class alias
App = PlayerlessCoreToolsApp


def mount(
    container,
    *,
    host_window=None,
    embedded: bool = True,
    on_back: Optional[Callable[[], None]] = None,
    initial_layout: Optional[PlayerlessCore] = None,
    saved_state: Optional[dict] = None,
) -> dict:
    """Mount Playerless Core Tools into an existing frame or standalone window."""
    _helpers_mod.program_window_counter += 1
    win_id = _helpers_mod.program_window_counter
    target_host = host_window if host_window is not None else container
    ui_scale = get_ui_scale(target_host)
    layout = initial_layout if initial_layout is not None else build_default_core()

    app = PlayerlessCoreToolsApp(
        container,
        win_id,
        layout,
        host_window=target_host,
        embedded=embedded,
        on_back=on_back,
        saved_state=saved_state,
    )
    all_program_instances[win_id] = app
    return {
        "menu": app.menu_bar,
        "cleanup": app.cleanup,
        "get_state": app.get_state,
        "app": app,
        "title": "Playerless Core Tools",
        "size": (int(round(1080 * ui_scale)), int(round(835 * ui_scale))),
        "minsize": (int(round(880 * ui_scale)), int(round(580 * ui_scale))),
    }


def start(root, embedded: bool = False, on_back: Optional[Callable[[], None]] = None):
    """Open Playerless Core Tools inside a new Toplevel window (no nested mainloop)."""
    child = tk.Toplevel(root)
    set_title_and_icon(child, "Playerless Core Tools")
    child.configure(bg=colours.bg)

    view = mount(child, host_window=child, embedded=embedded, on_back=on_back)
    swap_window_menu(child, view["menu"], prev_menu=None)

    try:
        sw = child.winfo_screenwidth()
        sh = child.winfo_screenheight()
        if isinstance(sw, (int, float)) and isinstance(sh, (int, float)) and sw > 0 and sh > 0:
            req_w, req_h = view["size"]
            min_w, min_h = view["minsize"]
            max_w = max(320, int(sw * 0.92))
            max_h = max(240, int(sh * 0.90))
            child.minsize(min(min_w, max_w), min(min_h, max_h))
            child.geometry(f"{min(req_w, max_w)}x{min(req_h, max_h)}")
    except Exception:
        pass
    place_window_safely(child, root)

    def _on_close():
        view["cleanup"]()
        try:
            child.destroy()
        except Exception:
            pass

    try:
        child.protocol("WM_DELETE_WINDOW", _on_close)
    except Exception:
        pass
    return view
