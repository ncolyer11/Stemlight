from src.core import settings as _settings_mod
import queue
import threading
import tkinter as tk
from src.optimiser.manager import (
    BackgroundOptimisationJob,
    get_optimiser_manager,
)
from typing import (
    Callable,
    Dict,
    List,
    Optional,
    Tuple,
)
from src.core.data_classes import (
    DisplayInfo,
    PlayerlessCore,
    PlayerlessCoreOutput,
)
from PIL import Image
from src.core.constants import (
    OPTIMISER_DISPLAY_NAMES,
    SOLVER_DISPLAY_NAMES,
)
from src import i18n as _i18n
from src.ui.common.helpers import all_program_instances, get_ui_scale
from .constants import (
    DEFAULT_DP,
    NET_BM_DEFAULT,
)
from .utils import (
    decompose_run_time,
    format_efficiency_label,
)
from .preferences import PreferencesMixin
from .state import StateMixin
from .tiles import TilesMixin
from .grid_zoom import GridZoomMixin
from .menu import MenuMixin
from .ui_build import UIBuildMixin
from .left_pane import LeftPaneMixin
from .right_pane import RightPaneMixin
from .controls import ControlsMixin
from .grid_interaction import GridInteractionMixin
from .results import ResultsMixin
from .optimisation import OptimisationMixin
from .layout_io import LayoutIOMixin
from .gallery import GalleryMixin
from .help import HelpMixin
from .v110 import V110Mixin
from .gpu_monitor import GpuMonitorMixin


class PlayerlessCoreToolsApp(
    PreferencesMixin,
    StateMixin,
    TilesMixin,
    GridZoomMixin,
    MenuMixin,
    UIBuildMixin,
    LeftPaneMixin,
    RightPaneMixin,
    ControlsMixin,
    GridInteractionMixin,
    ResultsMixin,
    OptimisationMixin,
    LayoutIOMixin,
    GalleryMixin,
    HelpMixin,
    V110Mixin,
    GpuMonitorMixin,
):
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
        self._rt_manual = False  # set once the user picks a run time of their own
        self._rt_slider_value: Optional[int] = None
        self._active_opt_mode: str = self.L.optimiser_mode
        self._active_brute_force = False
        self._last_progress_item: Optional[tuple] = None
        self._last_dist_data: Optional[PlayerlessCoreOutput] = None
        self._warped_notice_hidden = bool(self._get_pref("hide_warped_notice", False))
        self._show_wb_in_outputs = not bool(self._get_pref("hide_wb_in_outputs", False))
        self._disable_bm_check: bool = self.L.min_net_bm is None
        self._last_bm_cap: float = (
            NET_BM_DEFAULT if self._disable_bm_check else float(self.L.min_net_bm)
        )
        self._programmatic_wb_val: Optional[float] = None
        self._programmatic_bc_val: Optional[int] = None
        self._bce_manual: bool = False  # set once the user picks a blast chamber efficiency of their own
        self._grid_zoom: float = 1.0
        self._dp_value: int = self._saved_dp(DEFAULT_DP)
        self._include_cleared: bool = False
        self._active_job: Optional[BackgroundOptimisationJob] = None
        self._heatmap_preview_win: Optional[tk.Toplevel] = None
        self._live_view = None
        self._finished_live_job = None  # the search a reopened Live View shows once it has finished
        self._cancel_armed_until = 0.0
        self._cancel_disarm_job = None
        self._optimal_gallery_win: Optional[tk.Toplevel] = None
        self._last_optimal_snapshot: Optional[dict] = None

        # Grid button matrix & tile image cache
        self.grid_buttons: List[List[tk.Button]] = []
        self._tile_positions: Dict[tk.Button, Tuple[int, int]] = {}  # grid tile button -> (row, col)
        self._brush_stroke: Optional[bool] = None  # while dragging the no-clear brush: True marks, False unmarks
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
            value=_i18n.tr("Off") if self._disable_bm_check else f"{float(self.L.min_net_bm):.2f}"
        )
        self.disable_bm_check_var = tk.BooleanVar(value=bool(self._disable_bm_check))
        self.dp_var = tk.IntVar(value=self._dp_value)
        self.font_size_var = tk.StringVar(value=self._current_font_preset_title())
        self.language_var = tk.StringVar(value=_i18n.get_language())
        self.show_warped_notice_var = tk.BooleanVar(
            value=not bool(self._get_pref("hide_warped_notice", False))
        )
        self.hide_wb_in_outputs_var = tk.BooleanVar(value=not bool(self._show_wb_in_outputs))
        self.auto_live_view_var = tk.BooleanVar(value=bool(self._get_pref("auto_live_view", False)))
        self.include_cleared_var = tk.BooleanVar(value=bool(self._include_cleared))
        self.no_clear_brush_var = tk.BooleanVar(value=False)
        self.wart_occlusion_var = tk.BooleanVar(value=bool(getattr(self.L, "wart_occlusion", True)))
        self.root_popping_var = tk.BooleanVar(value=bool(getattr(self.L, "root_popping", True)))
        self.full_realism_results_var = tk.BooleanVar(value=bool(self._get_pref("results_full_realism", True)))
        self.overhead_layers_var = tk.IntVar(value=int(getattr(self.L, "overhead_occluded_layers", 0)))
        pg_init = getattr(self.L, "post_growth_cycles", None)
        self.post_growth_var = tk.StringVar(value="Unlim" if pg_init is None else f"{int(pg_init)} cyc")
        self.reset_ticks_var = tk.StringVar(value=f"{int(getattr(self.L, 'reset_ticks', 0))} gt")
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
        for _v in (self.progress_text_var, self.alt_progress_text_var):
            _v._glue_values = True  # a wrapping line keeps "Best: 1.234" together
        self._alt_progress_visible: bool = False
        self.solver_est_headline_var = tk.StringVar(value="")
        self.solver_est_detail_var = tk.StringVar(value="")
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
        if isinstance(saved_state, dict) and saved_state.get("status_message"):
            # a rebuild (e.g. a language change) keeps the last message instead of showing "Ready."
            self.progress_text_var.set(saved_state["status_message"])
        self._rt_signature = self._rt_problem()
        self._reattach_background_optimisation()
        if isinstance(saved_state, dict) and saved_state.get("open_windows"):
            self.host_window.after_idle(self._reopen_windows, tuple(saved_state["open_windows"]))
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
        sub_fn = getattr(_settings_mod, "subscribe_preference_changes", None)
        if callable(sub_fn):
            try:
                sub_fn(self._pref_listener)
            except Exception:
                pass

    def _reopen_windows(self, names):
        """Bring back the Live View and Optimal Layouts windows that were open when the tool was left."""
        if self._cleaned_up:
            return
        job = self._active_job or self._finished_live_job
        if "live_view" in names and job is not None and job.status in ("running", "paused", "completed"):
            self.show_live_view(job)
        if "gallery" in names and self._last_optimal_snapshot:
            self.reopen_last_optimal_layouts()

    def cleanup(self):
        """Cancel scheduled callbacks, stop active worker, unbind events and prune tracking."""
        if self._cleaned_up:
            return
        self._cleaned_up = True

        self._dismiss_order_popup()
        self._close_live_view()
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
        for job_attr in ("update_job", "_bc_recalc_job", "_poll_job", "_gpu_job", "_cancel_disarm_job"):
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

        unsub_fn = getattr(_settings_mod, "unsubscribe_preference_changes", None)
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
