import inspect
import multiprocessing
import os
import sys
import threading
import time
import tkinter as tk
from tkinter import messagebox, ttk

from PIL import Image, ImageTk

# "python stemlight.py --research" runs the Research Edition from source. Set before anything under src
# reads it, and inherited by the search processes. A built app is one edition or the other already.
if "--research" in sys.argv[1:] and not getattr(sys, "frozen", False):
    os.environ["STEMLIGHT_RESEARCH"] = "1"

from src import i18n
from src.core import releases, settings
from src.ui.common import colours, helpers
from src.ui.common.helpers import all_program_instances, get_monitor_work_area, get_ui_scale, set_title_and_icon, swap_window_menu
from src.core.settings import resource_path
from src.core.version import version
from src.optimiser.manager import get_optimiser_manager

from src.optimiser import gpu_scoring
from src.ui import chart_viewer, vrm_decoder
from src.ui import playerless as Playerless_Core_Tools_Frontend
from src.ui.playerful import rates_calculator

BANNER_BG = "#120E1A"
BANNER_CROP_BOX = (0, 160, 1280, 480)  # 4:1 crop around wordmark & warped fungus stem
BANNER_ASPECT = 4.0
CTRL_STATE_MASK = 0x0004
CARD_DEFAULT_BG = colours.bg_widget
CARD_HOVER_BG = "#3E3E3D"
CARD_SUBTITLE_FG = "#C4C4C4"
FOOTER_FG = "#707070"
FOOTER_AUTHOR_FG = "#3FC1C9"
FOOTER_VERSION_FG = "#E0852F"  # shroomlight orange
FOOTER_HOVER_FG = "#E8E8E8"
AUTHOR_URL = "https://www.youtube.com/@ncolyer"
COMING_SOON = "Coming soon!"
COMING_SOON_TM = "Coming soon\u2122!"

_LANCZOS = getattr(getattr(Image, "Resampling", Image), "LANCZOS", Image.LANCZOS)
FONT_SIZE_PRESETS = ("Small", "Medium", "Large")
_FALLBACK_FONT_SCALES = (
    {"Small": 0.85, "Medium": 1.0, "Large": 1.18}
    if (getattr(helpers, "_IS_WINDOWS", False))
    else {"Small": 0.85, "Medium": 1.0, "Large": 1.18}
)
_fallback_font_preset = ["Medium"]


def _clean_docstring(doc: str | None, fallback: str = "") -> str:
    """Normalise a module docstring into single-line readable prose."""
    if not doc:
        return fallback
    cleaned = " ".join(str(doc).split()).strip()
    return cleaned or fallback


def _get_font_size_preset() -> str:
    fn = getattr(helpers, "get_font_size_preset", None)
    if callable(fn):
        try:
            preset = str(fn()).strip().capitalize()
            if preset in FONT_SIZE_PRESETS:
                return preset
        except Exception:
            pass
    return _fallback_font_preset[0]


def _set_font_size_preset(preset: str, *, persist: bool = False) -> None:
    if preset in FONT_SIZE_PRESETS:
        _fallback_font_preset[0] = preset
    fn = getattr(helpers, "set_font_size_preset", None)
    if callable(fn):
        try:
            if persist:
                try:
                    fn(preset, persist=True)
                except TypeError:
                    fn(preset)
                    save_fn = getattr(settings, "save_preference", None)
                    if callable(save_fn):
                        save_fn("font_size", preset.lower())
            else:
                fn(preset)
        except Exception:
            pass
    elif persist:
        save_fn = getattr(settings, "save_preference", None)
        if callable(save_fn):
            try:
                save_fn("font_size", preset.lower())
            except Exception:
                pass


def _get_font_scale_factor() -> float:
    fn = getattr(helpers, "get_font_scale_factor", None)
    if callable(fn):
        try:
            scale = float(fn())
            if scale > 0:
                return scale
        except Exception:
            pass
    return _FALLBACK_FONT_SCALES.get(_fallback_font_preset[0], 1.0)


def _scaled_font(family: str, base_size: int) -> tuple[str, int]:
    return (family, max(7, int(round(base_size * _get_font_scale_factor()))))


def _create_menu_bar(parent):
    click_menu_cls = getattr(helpers, "ClickMenuBar", None)
    if callable(click_menu_cls):
        return click_menu_cls(parent)
    return tk.Menu(parent)


class Program:
    """Metadata for a tool entry shown on the Main Menu."""

    def __init__(self, id, program, label, subtitle="", accent=colours.warped):
        self.id = id
        self.program = program
        self.label = label
        self.subtitle = subtitle
        self.accent = accent
        # `program` is None for tools that aren't written yet
        doc = None if program is None else getattr(program, "__doc__", None)
        self.description = _clean_docstring(doc, subtitle)


def build_programs():
    """Return the ordered list of 6 Stemlight tools for the 2x3 menu grid (row by row)."""
    return [
        Program(
            1,
            rates_calculator,
            "Playerful Core Tools",
            "Hourly drops, bonemeal balance, and layout efficiency",
            colours.dark_orange,
        ),
        Program(
            3,
            Playerless_Core_Tools_Frontend,
            "Playerless Core Tools",
            "Dispenser layout solver, optimiser, and heatmap export",
            colours.crimson,
        ),
        Program(6, None, "Dual Core Tools", COMING_SOON, colours.menu_gradient[1]),
        Program(5, None, "Ncore VUNTF Tools", COMING_SOON_TM, colours.dark_blue_grey),
        Program(
            4,
            vrm_decoder,
            "VRM Decoder",
            "Analyse encoded .litematic layouts and VRM counts",
            colours.warped,
        ),
        Program(
            2,
            chart_viewer,
            "Chart Viewer",
            "Reference heatmaps and nether fungus distributions",
            colours.aqua_green,
        ),
    ]


def resolve_card_click_action(button_num: int, event_state: int = 0):
    """Map pointer click event to 'embedded', 'new_window', or None."""
    if button_num == 2:
        return "new_window"
    if button_num == 1:
        if int(event_state) & CTRL_STATE_MASK:
            return "new_window"
        return "embedded"
    return None


def resolve_tool_key(keysym: str, event_state: int = 0, platform: str = sys.platform):
    """Map a key press to (card index, 'embedded' or 'new_window') for the number keys 1 to 6, or None."""
    state = int(event_state)
    if state & (0x20000 if platform.startswith("win") else 0x8):  # leave Alt shortcuts alone
        return None
    number = keysym[3:] if keysym.startswith("KP_") else keysym
    if len(number) != 1 or number not in "123456":
        return None
    return int(number) - 1, "new_window" if state & CTRL_STATE_MASK else "embedded"


def load_cropped_banner(banner_path: str):
    """Load and crop stemlight_banner.png to BANNER_CROP_BOX; return None on mock/failure."""
    try:
        img = Image.open(banner_path)
        size = getattr(img, "size", None)
        if not isinstance(size, tuple) or len(size) != 2:
            return None
        w, h = size
        if not (isinstance(w, (int, float)) and isinstance(h, (int, float))):
            return None
        if w >= BANNER_CROP_BOX[2] and h >= BANNER_CROP_BOX[3]:
            return img.crop(BANNER_CROP_BOX)
        return img
    except Exception:
        return None


def compute_banner_dimensions(container_width: int, aspect_ratio: float = BANNER_ASPECT) -> tuple[int, int]:
    """Compute target (width, height) for the cropped banner preserving aspect_ratio."""
    target_w = max(1, int(container_width))
    target_h = max(1, int(round(target_w / aspect_ratio)))
    return target_w, target_h


def clamp_window_geometry(req_w: int, req_h: int, screen_w: int, screen_h: int, x=None, y=None, bounds=None) -> str:
    """Clamp requested window dimensions to 92% width / 90% height of the target monitor."""
    if bounds is not None:
        mon_l, mon_t, mon_r, mon_b = bounds
        mon_w = max(320, int(mon_r - mon_l))
        mon_h = max(240, int(mon_b - mon_t))
    else:
        mon_l, mon_t = 0, 0
        mon_w, mon_h = int(screen_w), int(screen_h)
        mon_r, mon_b = mon_w, mon_h
    max_w = max(320, int(mon_w * 0.92))
    max_h = max(240, int(mon_h * 0.90))
    w = min(max(1, int(req_w)), max_w)
    h = min(max(1, int(req_h)), max_h)
    if x is not None and y is not None:
        clamped_x = max(mon_l, min(int(x), max(mon_l, mon_r - w - 16)))
        clamped_y = max(mon_t, min(int(y), max(mon_t, mon_b - h - 40)))
        return f"{w}x{h}+{clamped_x}+{clamped_y}"
    return f"{w}x{h}"


def show_navigation_help(parent=None):
    """Show navigation controls for opening tools and returning to the Main Menu."""
    title = "Controls & Navigation"
    message = (
        "Left-click any tool: Open inside the main window\n"
        "Middle-click or Ctrl+Left-click any tool: Open in a separate window\n"
        "Number keys 1 to 6: Open that tool, or with Ctrl in a separate window\n"
        "Mouse back button or Alt+Left: Return to the menu\n"
        "Mouse forward button or Alt+Right: Reopen the last tool"
    )
    help_dialog = getattr(helpers, "show_help_dialog", None)
    if callable(help_dialog):
        help_dialog(title, message, parent=parent, width=580, one_per_line=True)
        return
    messagebox.showinfo(
        title,
        message,
        icon="info",
        parent=parent,
    )


class MainMenuApp:
    """Single-window Stemlight Main Menu controller with Middle/Ctrl-click popups."""

    def __init__(self, root):
        self.root = root
        helpers.apply_ui_scaling(root)
        self.ui_scale = get_ui_scale(root)
        self.programs = build_programs()

        self.active_view = None
        self.active_program = None
        self.active_tool_menu = None
        self.tool_host_frame = None
        self.last_program = None
        self._side_button_job = None
        self._side_buttons_down = (False, False)
        self.tool_states: dict = {}
        self._closing = False
        self._position_hold_id = None
        self._position_target = (0, 0)
        self._reload_job = None
        self.update_dialog = None
        self._update_tag = None  # a newer release, once the check has found one

        try:
            sw = int(self.root.winfo_screenwidth())
            sh = int(self.root.winfo_screenheight())
        except Exception:
            sw, sh = 1920, 1080
        if sw <= 1 or sh <= 1:
            sw, sh = 1920, 1080
        max_w = max(320, int(sw * 0.92))
        max_h = max(240, int(sh * 0.90))

        self.menu_minsize = (
            min(int(700 * self.ui_scale), max_w),
            min(int(675 * self.ui_scale), max_h),
        )
        init_w = min(int(810 * self.ui_scale), max_w)
        init_h = min(int(730 * self.ui_scale), max_h)
        self.menu_geometry = clamp_window_geometry(init_w, init_h, sw, sh, x=50, y=50)

        set_title_and_icon(self.root, "Main Menu")
        self.root.configure(bg=colours.bg)
        self.root.minsize(*self.menu_minsize)
        self.root.geometry(self.menu_geometry)

        self._build_menu_bar()
        swap_window_menu(self.root, self.menu_bar)

        self.root.protocol("WM_DELETE_WINDOW", self.on_close)
        self._bind_navigation()
        self.root.bind("<FocusIn>", lambda _e: self._sync_config_menu_vars(), add="+")
        self.root.bind("<Destroy>", self._on_root_destroy, add="+")
        self._pref_listener = self._on_global_pref_change
        sub_fn = getattr(settings, "subscribe_preference_changes", None)
        if callable(sub_fn):
            sub_fn(self._pref_listener)

        self._banner_source = load_cropped_banner(resource_path("src/assets/images/sprites/stemlight_banner.png"))
        self._banner_photo = None
        self._banner_resize_after_id = None
        self._last_banner_width = 0
        self._banner_trim = 0  # banner rows cut so the cards fit a short screen
        self._bg_poll_job = None

        self._configure_ttk_styles()

        self._build_menu_frame(init_w)
        self.menu_frame.pack(fill=tk.BOTH, expand=True)
        self._grow_window_to_fit()
        helpers.set_ui_reload_handler(self._request_ui_reload)
        self._sync_bg_optimiser_bar()
        if get_optimiser_manager().has_visible_job():
            self._start_bg_poll()

    def _build_menu_bar(self):
        # Main menu bar (preserved across embedded view swaps)
        menu_font = _scaled_font("Segoe UI", 10)
        self.menu_bar = _create_menu_bar(self.root)

        file_menu = tk.Menu(self.menu_bar, tearoff=0, font=menu_font)
        self.menu_bar.add_cascade(label="File", menu=file_menu)
        file_menu.add_command(label="Update Now", command=self._download_update)
        file_menu.add_separator()
        file_menu.add_command(label="Exit", command=self.on_close)
        self._file_menu = file_menu
        self._sync_update_menu()

        config_menu = tk.Menu(
            self.menu_bar,
            tearoff=0,
            font=menu_font,
            postcommand=self._sync_config_menu_vars,
        )
        self.menu_bar.add_cascade(label="Config", menu=config_menu)
        font_size_menu = tk.Menu(config_menu, tearoff=0, font=menu_font)
        config_menu.add_cascade(label="Font Size", menu=font_size_menu)
        self.font_size_var = tk.StringVar(value=_get_font_size_preset())
        for preset in FONT_SIZE_PRESETS:
            font_size_menu.add_radiobutton(
                label=preset,
                variable=self.font_size_var,
                value=preset,
                command=lambda p=preset: self._on_select_font_size(p),
            )
        language_menu = tk.Menu(config_menu, tearoff=0, font=menu_font)
        helpers.add_language_cascade(config_menu, language_menu)
        self.language_var = tk.StringVar(value=i18n.get_language())
        for code, name in i18n.LANGUAGES.items():
            language_menu.add_radiobutton(
                label=name,
                variable=self.language_var,
                value=code,
                command=lambda c=code: self._on_select_language(c),
            )
        self._sync_gpu_setting = helpers.add_gpu_setting(config_menu)
        self._config_menu = config_menu

        help_menu = tk.Menu(self.menu_bar, tearoff=0, font=menu_font)
        self.menu_bar.add_cascade(label="Help", menu=help_menu)
        help_menu.add_command(
            label="Controls & Navigation",
            command=lambda: show_navigation_help(self.root),
        )

    def _build_menu_frame(self, width: int):
        self._card_labels = []
        self._bg_bar_visible = False
        self._bg_bar_added_h = 0
        self.grid_frame = None
        self.menu_frame = tk.Frame(self.root, bg=colours.bg)
        self._build_banner(self.menu_frame, width)
        self._build_footer(self.menu_frame)  # packed before the grid so it is never squeezed out
        self._build_card_grid(self.menu_frame)
        self._build_bg_optimiser_bar(self.menu_frame)

    def _request_ui_reload(self, source=None) -> bool:
        """Rebuild once Tk is idle (the menu that asked is one of the things being replaced)."""
        if self._closing:
            return False
        if self._reload_job is None:
            self._reload_job = self.root.after_idle(self.reload_ui)
        widget = source if isinstance(source, tk.Misc) else getattr(source, "frame", None)
        if not isinstance(widget, tk.Misc):
            return True
        return str(widget.winfo_toplevel()) == str(self.root)

    def reload_ui(self):
        """Rebuild the menu, and the open tool if any, so a new font size or language applies."""
        self._reload_job = None
        if self._closing:
            return
        program = self.active_program
        menu_geometry = self.menu_geometry
        restore_windows = None
        if program is not None:
            keep_windows = self.active_view.get("keep_windows")
            restore_windows = keep_windows() if keep_windows else None
            self._close_active_tool()
        elif self._bg_bar_visible:
            self._adjust_menu_height_for_bg_bar(show=False)

        old_bar, old_frame = self.menu_bar, self.menu_frame
        width = max(int(self._last_banner_width or 0), self.menu_minsize[0])
        old_frame.destroy()
        self._build_menu_bar()
        swap_window_menu(self.root, self.menu_bar, prev_menu=None)
        try:
            getattr(old_bar, "frame", old_bar).destroy()
        except Exception:
            pass
        self._build_menu_frame(width)

        if program is None:
            set_title_and_icon(self.root, "Main Menu")
            self.menu_frame.pack(fill=tk.BOTH, expand=True)
            self._grow_window_to_fit()
            self._sync_bg_optimiser_bar()
        else:
            self.open_embedded(program)
            self.menu_geometry = menu_geometry
            if restore_windows and self.active_view is not None:
                restore_windows(self.active_view)

    def _grow_window_to_fit(self):
        """Enlarge the window (never shrink it) if large fonts or translations would be clipped."""
        try:
            x, y = self.root.winfo_x(), self.root.winfo_y()
            bounds = get_monitor_work_area(self.root, x=x, y=y)
            mon_w = max(320, bounds[2] - bounds[0])
            mon_h = max(240, bounds[3] - bounds[1])
            max_h = int(mon_h * 0.90)
            self._fit_banner_to_height(max_h)
            size = helpers.grow_to_fit(self.root, int(mon_w * 0.92), max_h)
            if size:
                self._resize_window(size[0], size[1], mon_w, mon_h, x, y, bounds)
        except Exception:
            pass

    def _fit_banner_to_height(self, max_h: int):
        """Trim the banner by whatever the cards still need, so large fonts and long translations fit."""
        if self._banner_source is None or self.active_view is not None:
            return
        for _ in range(3):  # the cards' text wraps again once the window is laid out, so check a few times
            self.root.update_idletasks()
            trim = max(0, int(self.root.winfo_reqheight()) + self._banner_trim - max_h)
            if trim == self._banner_trim:
                break
            self._banner_trim = trim
            self._render_banner(self._last_banner_width)

    def _build_banner(self, parent, initial_width: int):
        banner_container = tk.Frame(parent, bg=BANNER_BG)
        banner_container.pack(fill=tk.X, side=tk.TOP)

        self.banner_label = tk.Label(
            banner_container,
            bg=BANNER_BG,
            borderwidth=0,
            highlightthickness=0,
        )
        self.banner_label.pack(fill=tk.X, expand=True)

        divider = tk.Frame(parent, bg=colours.warped, height=2)
        divider.pack(fill=tk.X, side=tk.TOP)

        if self._banner_source is not None:
            self._render_banner(initial_width)
            banner_container.bind("<Configure>", self._on_banner_configure, add="+")
        else:
            self.banner_label.configure(
                text="STEMLIGHT",
                fg=colours.fg,
                font=("Segoe UI Semibold", 22),
                pady=max(12, int(18 * self.ui_scale)),
            )

    def _render_banner(self, width: int):
        if self._banner_source is None:
            return
        try:
            target_w, target_h = compute_banner_dimensions(width, BANNER_ASPECT)
            resized = self._banner_source.resize((target_w, target_h), _LANCZOS)
            trim = min(max(0, int(self._banner_trim)), target_h * 60 // 100)
            if trim:  # the banner has empty bands top and bottom, so a short screen can lose some of them
                resized = resized.crop((0, trim // 2, target_w, target_h - (trim - trim // 2)))
            photo = ImageTk.PhotoImage(resized)
            self._banner_photo = photo
            self.banner_label.configure(image=photo)
            self._last_banner_width = target_w
        except Exception:
            pass

    def _on_banner_configure(self, event):
        width = getattr(event, "width", 0)
        if not isinstance(width, int) or width <= 16:
            return
        if abs(width - self._last_banner_width) < 8:
            return
        if self._banner_resize_after_id is not None:
            try:
                self.root.after_cancel(self._banner_resize_after_id)
            except Exception:
                pass
        self._banner_resize_after_id = self.root.after(40, lambda w=width: self._debounced_banner_resize(w))

    def _debounced_banner_resize(self, width: int):
        self._banner_resize_after_id = None
        if self._closing:
            return
        try:
            if self.banner_label.winfo_exists():
                self._render_banner(width)
                if self.active_view is None:  # a narrower window wraps the card text onto more lines
                    self.root.after(60, self._grow_window_to_fit)
        except Exception:
            pass

    def check_for_update(self):
        """Ask GitHub in the background whether a newer full release is out."""
        releases.check_for_update(version, self.root, self._on_update_found)

    def _sync_update_menu(self):
        """File > Update Now is greyed out until there is a newer release."""
        self._file_menu.entryconfigure(0, state=tk.NORMAL if self._update_tag else tk.DISABLED)

    def _download_update(self):
        if self._update_tag:
            helpers.open_url(releases.tag_page_url(self._update_tag), self.root)

    def _on_update_found(self, tag: str):
        """Offer a newer release, popping up a prompt unless the user chose to skip that version."""
        if self._closing:
            return
        self._update_tag = tag
        self._sync_update_menu()
        if self.update_dialog is None and settings.get_preference("skipped_update") != tag:
            self._show_update_dialog(tag)

    def _show_update_dialog(self, tag: str):
        """The new version prompt, which has to be answered before carrying on."""
        dialog = tk.Toplevel(self.root, bg=colours.bg)
        dialog.withdraw()
        set_title_and_icon(dialog, i18n.tr("Update available"), skip_prg_name=True)
        dialog.resizable(False, False)
        self.update_dialog = dialog
        pad = max(8, int(round(14 * self.ui_scale)))

        def _close():
            self.update_dialog = None
            dialog.destroy()

        def _download():
            _close()
            self._download_update()

        def _skip():
            settings.save_preference("skipped_update", tag)
            _close()

        tk.Frame(dialog, bg=colours.menu_gradient[1], height=3).pack(fill=tk.X)
        tk.Label(dialog, text=i18n.tr(f"Stemlight {tag} is available!"), bg=colours.bg, fg=colours.fg,
                 font=_scaled_font("Segoe UI Semibold", 13)).pack(padx=pad * 2, pady=(pad, 2))
        tk.Label(dialog, text=i18n.tr(f"You now have {version.strip()}."), bg=colours.bg, fg=FOOTER_FG,
                 font=_scaled_font("Segoe UI", 9)).pack(padx=pad * 2)
        buttons = tk.Frame(dialog, bg=colours.bg)
        buttons.pack(pady=pad)
        for text, bg, fg, command in (
            ("Download", colours.menu_gradient[1], "#111111", _download),
            ("Not now", colours.aqua_green, "#111111", _close),
            ("Skip this version", FOOTER_VERSION_FG, "#111111", _skip),
        ):
            tk.Button(buttons, text=i18n.tr(text), command=command, bg=bg, fg=fg, activebackground=bg,
                      activeforeground=fg, font=_scaled_font("Segoe UI Semibold", 10), bd=2,
                      highlightthickness=0, padx=pad, pady=3, cursor="hand2").pack(side=tk.LEFT, padx=pad // 2)

        dialog.protocol("WM_DELETE_WINDOW", _close)
        dialog.bind("<Escape>", lambda _e: _close())
        dialog.bind("<Return>", lambda _e: _download())
        dialog.update_idletasks()
        helpers._center_dialog_over_parent(
            dialog, max(int(340 * self.ui_scale), dialog.winfo_reqwidth()), dialog.winfo_reqheight(),
            parent=self.root,
        )
        dialog.transient(self.root)
        dialog.deiconify()

        def _grab():
            if self.update_dialog is not dialog:
                return
            try:
                dialog.grab_set()
                dialog.focus_set()
            except tk.TclError:  # not on screen yet
                dialog.after(50, _grab)

        _grab()

    def _build_footer(self, parent):
        """"Created by ncolyer 2023  •  v1.0.0", with the name and version as links."""
        footer = tk.Frame(parent, bg=colours.bg)
        footer.pack(side=tk.BOTTOM, pady=(0, max(4, int(round(6 * self.ui_scale)))))
        before, name, after = i18n.tr("Created by ncolyer 2023").partition("ncolyer")
        shown_version = version.strip()
        if getattr(gpu_scoring, "RESEARCH", False):
            shown_version += f" {i18n.tr('Research Edition')}"
        self._footer_labels = []
        self._footer_links = []
        for text, colour, on_click in (
            (before, FOOTER_FG, None),
            (name, FOOTER_AUTHOR_FG, lambda: helpers.open_url(AUTHOR_URL, self.root)),
            (f"{after}  \u2022  ", FOOTER_FG, None),
            (shown_version, FOOTER_VERSION_FG,
             lambda: releases.open_release_page(version, self.root, helpers.open_url)),
        ):
            label = tk.Label(
                footer, text=text, bg=colours.bg, fg=colour, font=_scaled_font("Segoe UI", 8),
                bd=0, padx=0, pady=0, highlightthickness=0,
            )
            label.pack(side=tk.LEFT)
            self._footer_labels.append(label)
            if on_click:
                self._make_link(label, on_click, colour)

    @staticmethod
    def _link_font():
        return (*_scaled_font("Segoe UI", 8), "underline")

    def _make_link(self, label, on_click, colour: str):
        label.configure(cursor="hand2", font=self._link_font())
        self._footer_links.append(label)
        label.bind("<Enter>", lambda _e: label.configure(fg=FOOTER_HOVER_FG))
        label.bind("<Leave>", lambda _e: label.configure(fg=colour))
        label.bind("<Button-1>", lambda _e: on_click())

    @staticmethod
    def _card_fonts():
        return (
            _scaled_font("Segoe UI Semibold", 12),
            _scaled_font("Segoe UI", 9),
        )

    def _refresh_card_fonts(self):
        title_font, subtitle_font = self._card_fonts()
        for title_lbl, subtitle_lbl in self._card_labels:
            try:
                title_lbl.configure(font=title_font)
                subtitle_lbl.configure(font=subtitle_font)
            except Exception:
                pass
        try:
            for label in self._footer_labels:
                is_link = label in self._footer_links
                label.configure(font=self._link_font() if is_link else _scaled_font("Segoe UI", 8))
            self.bg_title_label.configure(font=_scaled_font("Segoe UI Semibold", 10))
            self.bg_detail_label.configure(font=_scaled_font("Segoe UI", 9))
            btn_font = _scaled_font("Segoe UI Semibold", 9)
            for b in (self.bg_pause_btn, self.bg_cancel_btn, self.bg_open_btn, self.bg_dismiss_btn):
                b.configure(font=btn_font)
        except Exception:
            pass

    def _configure_ttk_styles(self):
        try:
            style = ttk.Style(self.root)
            style.configure(
                "MenuBg.Horizontal.TProgressbar",
                troughcolor=colours.bg,
                background=colours.crimson,
                bordercolor=colours.bg_widget,
                lightcolor=colours.crimson,
                darkcolor=colours.crimson,
                thickness=max(9, int(round(11 * self.ui_scale))),
            )
            style.configure(
                "MenuBgDone.Horizontal.TProgressbar",
                troughcolor=colours.bg,
                background=colours.aqua_green,
                bordercolor=colours.bg_widget,
                lightcolor=colours.aqua_green,
                darkcolor=colours.aqua_green,
                thickness=max(9, int(round(11 * self.ui_scale))),
            )
        except Exception:
            pass

    def _build_bg_optimiser_bar(self, parent):
        """Build the docked background optimisation status card (hidden until a job is active)."""
        pad = max(6, int(round(8 * self.ui_scale)))
        self.bg_status_frame = tk.Frame(
            parent,
            bg=CARD_DEFAULT_BG,
            bd=0,
            highlightbackground="#454549",
            highlightthickness=1,
        )
        self.bg_accent_bar = tk.Frame(
            self.bg_status_frame,
            bg=colours.crimson,
            width=max(4, int(round(4 * self.ui_scale))),
            highlightthickness=0,
            bd=0,
        )
        self.bg_accent_bar.pack(side=tk.LEFT, fill=tk.Y)

        body = tk.Frame(self.bg_status_frame, bg=CARD_DEFAULT_BG, padx=pad, pady=max(5, int(round(6 * self.ui_scale))))
        body.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        top_row = tk.Frame(body, bg=CARD_DEFAULT_BG)
        top_row.pack(fill=tk.X)

        self.bg_title_var = tk.StringVar(value="Background Optimisation")
        self.bg_title_label = tk.Label(
            top_row,
            textvariable=self.bg_title_var,
            bg=CARD_DEFAULT_BG,
            fg=colours.fg,
            font=_scaled_font("Segoe UI Semibold", 10),
            anchor="w",
        )
        self.bg_title_label.pack(side=tk.LEFT, fill=tk.X, expand=True)

        btn_font = _scaled_font("Segoe UI Semibold", 9)
        btn_padx = max(6, int(round(8 * self.ui_scale)))
        btn_pady = max(1, int(round(2 * self.ui_scale)))

        self.bg_dismiss_btn = tk.Button(
            top_row,
            text="Dismiss",
            command=self._on_bg_dismiss_click,
            bg="#444446",
            fg=colours.fg,
            activebackground="#5A5A5E",
            activeforeground=colours.fg,
            font=btn_font,
            padx=btn_padx,
            pady=btn_pady,
            bd=1,
            highlightthickness=0,
            cursor="hand2",
        )

        self.bg_open_btn = tk.Button(
            top_row,
            text="Open Tool",
            command=self._on_bg_open_click,
            bg=colours.aqua_green,
            fg="#111111",
            activebackground="#009574",
            activeforeground="#111111",
            font=btn_font,
            padx=btn_padx,
            pady=btn_pady,
            bd=1,
            highlightthickness=0,
            cursor="hand2",
        )
        self.bg_open_btn.pack(side=tk.RIGHT, padx=(max(4, int(round(5 * self.ui_scale))), 0))

        self.bg_cancel_btn = tk.Button(
            top_row,
            text="Cancel",
            command=self._on_bg_cancel_click,
            bg=colours.dark_orange,
            fg="#111111",
            activebackground="#B85600",
            activeforeground="#111111",
            font=btn_font,
            padx=btn_padx,
            pady=btn_pady,
            bd=1,
            highlightthickness=0,
            cursor="hand2",
        )
        self.bg_cancel_btn.pack(side=tk.RIGHT, padx=(max(4, int(round(5 * self.ui_scale))), 0))

        self.bg_pause_btn = tk.Button(
            top_row,
            text="Pause",
            command=self._on_bg_pause_click,
            bg="#4DA6FF",
            fg="#111111",
            activebackground="#358CE6",
            activeforeground="#111111",
            font=btn_font,
            padx=btn_padx,
            pady=btn_pady,
            bd=1,
            highlightthickness=0,
            cursor="hand2",
        )
        self.bg_pause_btn.pack(side=tk.RIGHT)

        self.bg_progress_var = tk.DoubleVar(value=0.0)
        try:
            self.bg_progress_bar = ttk.Progressbar(
                body,
                orient="horizontal",
                mode="determinate",
                maximum=100.0,
                variable=self.bg_progress_var,
                style="MenuBg.Horizontal.TProgressbar",
            )
            self.bg_progress_bar.pack(fill=tk.X, pady=(max(4, int(round(5 * self.ui_scale))), max(2, int(round(3 * self.ui_scale)))))
        except Exception:
            self.bg_progress_bar = tk.Frame(body, bg=colours.bg, height=10)
            self.bg_progress_bar.pack(fill=tk.X, pady=(4, 3))

        self.bg_detail_var = tk.StringVar(value="")
        self.bg_detail_label = tk.Label(
            body,
            textvariable=self.bg_detail_var,
            bg=CARD_DEFAULT_BG,
            fg=CARD_SUBTITLE_FG,
            font=_scaled_font("Segoe UI", 9),
            anchor="w",
        )
        self.bg_detail_label.pack(fill=tk.X)

    def _adjust_menu_height_for_bg_bar(self, show: bool) -> None:
        """Expand or restore Main Menu height so the background bar never cramps card descriptions."""
        if self.active_view is not None:
            return
        try:
            self.root.update_idletasks()
            geom = str(self.root.geometry())
            if "x" not in geom:
                return
            size_part = geom.split("+", 1)[0]
            cur_w, cur_h = (int(v) for v in size_part.split("x", 1))
            sw = int(self.root.winfo_screenwidth())
            sh = int(self.root.winfo_screenheight())
            max_h = max(320, int(sh * 0.90))
            if show and self._bg_bar_added_h == 0:
                pad_b = max(8, int(round(12 * self.ui_scale)))
                req_bar = int(self.bg_status_frame.winfo_reqheight()) + pad_b
                target_add = max(max(86, int(round(92 * self.ui_scale))), req_bar)
                new_h = min(cur_h + target_add, max_h)
                added = max(0, new_h - cur_h)
                if added > 0:
                    self._bg_bar_added_h = added
                    min_w, min_h = self.menu_minsize
                    self.root.minsize(min_w, min(min_h + added, max_h))
                    self._set_size_in_place(f"{cur_w}x{new_h}")
            elif not show and self._bg_bar_added_h > 0:
                added = self._bg_bar_added_h
                self._bg_bar_added_h = 0
                new_h = max(self.menu_minsize[1], cur_h - added)
                self.root.minsize(*self.menu_minsize)
                self._set_size_in_place(f"{cur_w}x{new_h}")
        except Exception:
            pass

    def _find_playerless_program(self):
        for prog in self.programs:
            if getattr(prog, "id", None) == 3 or getattr(prog, "program", None) is Playerless_Core_Tools_Frontend:
                return prog
        return None

    def _apply_bg_done_to_tool_state(self, job, done_payload) -> None:
        """Persist solved optimal coordinates into tool_states[3] when finishing while detached."""
        if done_payload is None or job.saved_state_applied:
            return
        _, _mode, best_coords, _best_val, _count, _alt_count, _unique_layouts, _was_cancelled, error = done_payload
        job.saved_state_applied = True
        if error is not None or not best_coords:
            return
        now_ts = time.time()
        state = dict(self.tool_states.get(3) or {})
        state["disp_coords"] = [
            (int(d.row), int(d.col), float(now_ts + i * 1e-4), int(d.cleared))
            for i, d in enumerate(best_coords)
        ]
        self.tool_states[3] = state

    def _sync_bg_optimiser_bar(self) -> None:
        """Show, update, or hide the Main Menu background optimisation progress card."""
        mgr = get_optimiser_manager()
        job = mgr.active_job
        if job is None or job.result_delivered:
            if self._bg_bar_visible:
                try:
                    self.bg_status_frame.pack_forget()
                except Exception:
                    pass
                self._bg_bar_visible = False
                self._adjust_menu_height_for_bg_bar(show=False)
            return

        if not self._bg_bar_visible:
            pad_x = max(12, int(round(24 * self.ui_scale)))
            pad_b = max(8, int(round(12 * self.ui_scale)))
            try:
                pack_kw = {"side": tk.BOTTOM, "fill": tk.X, "padx": pad_x, "pady": (0, pad_b)}
                if self.grid_frame is not None:
                    pack_kw["before"] = self.grid_frame
                self.bg_status_frame.pack(**pack_kw)
            except Exception:
                try:
                    self.bg_status_frame.pack(side=tk.BOTTOM, fill=tk.X, padx=pad_x, pady=(0, pad_b))
                except Exception:
                    pass
            self._bg_bar_visible = True
            self._adjust_menu_height_for_bg_bar(show=True)

        self.bg_progress_var.set(max(0.0, min(100.0, float(job.last_pct))))
        self.bg_detail_var.set(job.alt_text if getattr(job, "alt_active", False) else job.last_text)

        running = job.status in ("running", "paused")
        if job.status == "paused":
            self.bg_title_var.set(f"Background Optimisation Paused \u2014 {job.platform_label}")
            self.bg_accent_bar.configure(bg="#4DA6FF")
            self.bg_pause_btn.configure(
                text="Resume",
                bg=colours.aqua_green,
                fg="#111111",
                activebackground="#009574",
                activeforeground="#111111",
                state=tk.NORMAL,
                cursor="hand2",
            )
            self.bg_cancel_btn.configure(state=tk.NORMAL, cursor="hand2")
            self.bg_open_btn.configure(text="Open Tool")
            try:
                self.bg_progress_bar.configure(style="MenuBg.Horizontal.TProgressbar")
            except Exception:
                pass
        elif job.status == "running":
            self.bg_title_var.set(f"Optimising in Background \u2014 {job.platform_label}")
            self.bg_accent_bar.configure(bg=colours.crimson)
            self.bg_pause_btn.configure(
                text="Pause",
                bg="#4DA6FF",
                fg="#111111",
                activebackground="#358CE6",
                activeforeground="#111111",
                state=tk.DISABLED if job.cancelling else tk.NORMAL,
                cursor="arrow" if job.cancelling else "hand2",
            )
            self.bg_cancel_btn.configure(
                state=tk.DISABLED if job.cancelling else tk.NORMAL,
                cursor="arrow" if job.cancelling else "hand2",
            )
            self.bg_open_btn.configure(text="Open Tool")
            try:
                self.bg_progress_bar.configure(style="MenuBg.Horizontal.TProgressbar")
            except Exception:
                pass
        elif job.status == "completed":
            self.bg_title_var.set(f"Background Optimisation Complete \u2014 {job.platform_label}")
            self.bg_accent_bar.configure(bg=colours.aqua_green)
            self.bg_open_btn.configure(text="View Results")
            try:
                self.bg_progress_bar.configure(style="MenuBgDone.Horizontal.TProgressbar")
            except Exception:
                pass
        else:
            status_word = "Error" if job.status == "error" else "Cancelled"
            self.bg_title_var.set(f"Background Optimisation {status_word} \u2014 {job.platform_label}")
            self.bg_accent_bar.configure(bg=colours.dark_orange)
            self.bg_open_btn.configure(text="Open Tool")
            try:
                self.bg_progress_bar.configure(style="MenuBg.Horizontal.TProgressbar")
            except Exception:
                pass

        try:
            if running:
                self.bg_dismiss_btn.pack_forget()
                if not self.bg_pause_btn.winfo_manager():
                    self.bg_pause_btn.pack(side=tk.RIGHT)
                if not self.bg_cancel_btn.winfo_manager():
                    self.bg_cancel_btn.pack(side=tk.RIGHT, padx=(max(4, int(round(5 * self.ui_scale))), 0))
            else:
                self.bg_pause_btn.pack_forget()
                self.bg_cancel_btn.pack_forget()
                if not self.bg_dismiss_btn.winfo_manager():
                    self.bg_dismiss_btn.pack(side=tk.RIGHT, padx=(max(4, int(round(5 * self.ui_scale))), 0))
        except Exception:
            pass

    def _start_bg_poll(self):
        if self._closing or self._bg_poll_job is not None:
            return
        if not get_optimiser_manager().has_visible_job():
            return
        try:
            self._bg_poll_job = self.root.after(120, self._poll_bg_optimiser)
        except Exception:
            self._bg_poll_job = None

    def _stop_bg_poll(self):
        if self._bg_poll_job is not None:
            try:
                self.root.after_cancel(self._bg_poll_job)
            except Exception:
                pass
            self._bg_poll_job = None

    def _poll_bg_optimiser(self):
        self._bg_poll_job = None
        if self._closing:
            return
        mgr = get_optimiser_manager()
        job = mgr.active_job
        if job is None or job.result_delivered:
            if self.active_view is None:
                self._sync_bg_optimiser_bar()
            return

        # Drain queue only when embedded Playerless Core Tools is NOT currently owning the UI
        pct_owner_active = (
            self.active_view is not None
            and self.active_program is not None
            and getattr(self.active_program, "id", None) == 3
        )
        if job.embedded and not pct_owner_active:
            job, _lp, done_payload = mgr.poll_job(finalize_done=True, job=job)
            if done_payload is not None and job is not None:
                self._apply_bg_done_to_tool_state(job, done_payload)

        if self.active_view is None:
            self._sync_bg_optimiser_bar()

        if job is not None and not job.result_delivered and job.status in ("running", "paused"):
            try:
                self._bg_poll_job = self.root.after(120, self._poll_bg_optimiser)
            except Exception:
                self._bg_poll_job = None

    def _on_bg_pause_click(self):
        get_optimiser_manager().toggle_pause()
        self._sync_bg_optimiser_bar()

    def _on_bg_cancel_click(self):
        get_optimiser_manager().cancel_active()
        self._sync_bg_optimiser_bar()

    def _on_bg_dismiss_click(self):
        get_optimiser_manager().dismiss_if_finished()
        self._sync_bg_optimiser_bar()

    def _on_bg_open_click(self):
        mgr = get_optimiser_manager()
        job = mgr.active_job
        if job is not None and not job.embedded:
            # Raise the standalone Toplevel window if it is still alive
            try:
                for inst in all_program_instances.values():
                    if getattr(inst, "_active_job", None) is job:
                        win = getattr(inst, "host_window", None)
                        if win is not None and win.winfo_exists():
                            win.deiconify()
                            win.lift()
                            win.focus_force()
                            return
            except Exception:
                pass
        prog = self._find_playerless_program()
        if prog is not None:
            self.open_embedded(prog)

    def _on_select_font_size(self, preset: str):
        if str(preset).strip().lower() == _get_font_size_preset():
            return
        _set_font_size_preset(preset, persist=True)
        self.font_size_var.set(_get_font_size_preset())
        self._refresh_card_fonts()
        helpers.request_ui_reload(self.root)

    def _on_select_language(self, code: str):
        if i18n.normalise_language(code) == i18n.get_language():
            return
        i18n.set_language(code, persist=True)
        self.language_var.set(i18n.get_language())
        helpers.request_ui_reload(self.root)

    def _on_global_pref_change(self, key: str, value):
        if self._closing:
            return
        if key == "language":
            try:
                self.language_var.set(i18n.normalise_language(value))
            except Exception:
                pass
        elif key == "font_size":
            try:
                preset = str(value).strip().capitalize()
                if preset in FONT_SIZE_PRESETS:
                    _set_font_size_preset(preset, persist=False)
                    self.font_size_var.set(preset)
                    self._refresh_card_fonts()
            except Exception:
                pass

    def _sync_config_menu_vars(self):
        if self._closing:
            return
        self._sync_gpu_setting()
        try:
            disk_font = settings.get_preference("font_size", None)
            if disk_font is not None:
                preset = str(disk_font).strip().capitalize()
                if preset in FONT_SIZE_PRESETS:
                    _set_font_size_preset(preset, persist=False)
            self.font_size_var.set(_get_font_size_preset())
        except Exception:
            pass

    def _build_card_grid(self, parent):
        pad = max(8, int(round(12 * self.ui_scale)))
        grid_frame = tk.Frame(parent, bg=colours.bg)
        grid_frame.pack(fill=tk.BOTH, expand=True, padx=pad * 2, pady=(pad, 0))  # footer sits close below
        self.grid_frame = grid_frame

        cols = 2
        rows = (len(self.programs) + cols - 1) // cols
        for c in range(cols):
            grid_frame.grid_columnconfigure(c, weight=1, uniform="menu_cols")
        for r in range(rows):
            grid_frame.grid_rowconfigure(r, weight=1, uniform="menu_rows")

        title_font, subtitle_font = self._card_fonts()

        for idx, program in enumerate(self.programs):
            row = idx // cols
            col = idx % cols

            card = tk.Frame(
                grid_frame,
                bg=CARD_DEFAULT_BG,
                relief=tk.RAISED,
                bd=2,
                highlightthickness=0,
                cursor="hand2",
                takefocus=1,
            )
            card.grid(row=row, column=col, padx=pad // 2, pady=max(4, pad // 2), sticky="nsew")

            accent_bar = tk.Frame(
                card,
                bg=program.accent,
                width=max(4, int(round(4 * self.ui_scale))),
                highlightthickness=0,
                bd=0,
            )
            accent_bar.pack(side=tk.LEFT, fill=tk.Y)

            text_box = tk.Frame(card, bg=CARD_DEFAULT_BG, highlightthickness=0, bd=0)
            text_box.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=pad, pady=pad)

            title_lbl = tk.Label(
                text_box,
                text=program.label,
                bg=CARD_DEFAULT_BG,
                fg=colours.fg,
                font=title_font,
                anchor="w",
                justify=tk.LEFT,
            )
            title_lbl.pack(fill=tk.X, anchor="w")

            subtitle_lbl = tk.Label(
                text_box,
                text=program.description,
                bg=CARD_DEFAULT_BG,
                fg=CARD_SUBTITLE_FG,
                font=subtitle_font,
                anchor="w",
                justify=tk.LEFT,
                wraplength=int(285 * self.ui_scale),
            )
            subtitle_lbl.pack(fill=tk.X, anchor="w", pady=(max(2, int(3 * self.ui_scale)), 0))
            # Wrap the description to the card's real width so longer (translated) text uses all of it.
            text_box.bind(
                "<Configure>",
                lambda e, lbl=subtitle_lbl: lbl.configure(wraplength=max(120, int(e.width) - 6)),
                add="+",
            )

            self._card_labels.append((title_lbl, subtitle_lbl))
            self._bind_card_interactions(
                card,
                [card, accent_bar, text_box, title_lbl, subtitle_lbl],
                [card, text_box, title_lbl, subtitle_lbl],
                program,
            )

    def _bind_card_interactions(self, card, interactive_widgets, hover_bg_widgets, program):
        def _set_hover(active: bool):
            bg = CARD_HOVER_BG if active else CARD_DEFAULT_BG
            try:
                if not active:
                    card.configure(relief=tk.RAISED)
                for widget in hover_bg_widgets:
                    widget.configure(bg=bg)
            except Exception:
                pass

        def _on_enter(_event):
            _set_hover(True)

        def _on_leave(_event):
            try:
                if self._pointer_inside_card(card):
                    return
            except Exception:
                pass
            _set_hover(False)

        def _on_left_press(_event):
            try:
                card.configure(relief=tk.SUNKEN)
            except Exception:
                pass

        def _on_left_release(event):
            try:
                card.configure(relief=tk.RAISED)
            except Exception:
                pass
            if not self._pointer_inside_card(card):
                return
            action = resolve_card_click_action(1, getattr(event, "state", 0))
            if action == "new_window":
                self.open_new_window(program)
            elif action == "embedded":
                self.open_embedded(program)

        def _on_middle_click(_event):
            self.open_new_window(program)

        def _on_activate_key(_event):
            self.open_embedded(program)

        for widget in interactive_widgets:
            widget.bind("<Enter>", _on_enter, add="+")
            widget.bind("<Leave>", _on_leave, add="+")
            widget.bind("<ButtonPress-1>", _on_left_press, add="+")
            widget.bind("<ButtonRelease-1>", _on_left_release, add="+")
            widget.bind("<Button-2>", _on_middle_click, add="+")

        card.bind("<FocusIn>", lambda _e: _set_hover(True), add="+")
        card.bind("<FocusOut>", lambda _e: _set_hover(False), add="+")
        card.bind("<Return>", _on_activate_key, add="+")
        card.bind("<space>", _on_activate_key, add="+")

    @staticmethod
    def _pointer_inside_card(card) -> bool:
        try:
            w = card.winfo_width()
            h = card.winfo_height()
            if not (isinstance(w, int) and isinstance(h, int)) or w <= 1 or h <= 1:
                return True
            rx = card.winfo_pointerx() - card.winfo_rootx()
            ry = card.winfo_pointery() - card.winfo_rooty()
            return 0 <= rx <= w and 0 <= ry <= h
        except Exception:
            return True

    def _build_embedded_fallback_menu(self):
        menu = _create_menu_bar(self.root)
        file_menu = tk.Menu(menu, tearoff=0, font=_scaled_font("Segoe UI", 10))
        menu.add_cascade(label="File", menu=file_menu)
        file_menu.add_command(label="Back to Main Menu", accelerator="Alt+Left", command=self.back_to_menu)
        file_menu.add_separator()
        file_menu.add_command(label="Exit", command=self.on_close)
        return menu

    def open_new_window(self, program: Program):
        """Launch a tool in its own standalone Toplevel window."""
        if program.program is None:
            self._show_coming_soon(program)
            return
        program.program.start(self.root)
        self._sync_bg_optimiser_bar()
        self._start_bg_poll()

    def _show_coming_soon(self, program: Program):
        messagebox.showinfo(program.label, program.subtitle, parent=self.root)

    def _restore_menu_from_failed_mount(self):
        """Clean up a half-mounted tool frame and restore the Main Menu."""
        if self.tool_host_frame is not None:
            try:
                self.tool_host_frame.destroy()
            except Exception:
                pass
            self.tool_host_frame = None

        swap_window_menu(self.root, self.menu_bar, prev_menu=self.active_tool_menu)
        self.active_tool_menu = None
        self.active_view = None
        self.active_program = None

        set_title_and_icon(self.root, "Main Menu")
        self._restore_menu_window_geometry()

        self.menu_frame.pack(fill=tk.BOTH, expand=True)
        try:
            self.root.focus_set()
        except Exception:
            pass

    def open_embedded(self, program: Program):
        """Open a tool inside the main window, swapping menus and geometry cleanly."""
        if program.program is None:
            self._show_coming_soon(program)
            return

        if self.active_view is not None:
            self.back_to_menu()

        if not hasattr(program.program, "mount"):
            program.program.start(self.root)
            return

        try:
            geom = self.root.geometry()
            if isinstance(geom, str) and "x" in geom:
                self.menu_geometry = geom
        except Exception:
            pass

        self.menu_frame.pack_forget()
        self.tool_host_frame = tk.Frame(self.root, bg=colours.bg)
        self.tool_host_frame.pack(fill=tk.BOTH, expand=True)

        view = None
        try:
            mount_fn = program.program.mount
            mount_kwargs = {
                "host_window": self.root,
                "embedded": True,
                "on_back": self.back_to_menu,
            }
            try:
                sig = inspect.signature(mount_fn)
                accepts_saved_state = (
                    "saved_state" in sig.parameters
                    or any(
                        p.kind == inspect.Parameter.VAR_KEYWORD
                        for p in sig.parameters.values()
                    )
                )
            except (TypeError, ValueError):
                accepts_saved_state = False
            if accepts_saved_state:
                mount_kwargs["saved_state"] = self.tool_states.get(program.id)

            view = self._mount_tool(program, mount_fn, mount_kwargs)
            if not isinstance(view, dict):
                raise TypeError("Tool mount() must return a view dictionary.")

            tool_menu = view.get("menu")
            if tool_menu is None:
                tool_menu = self._build_embedded_fallback_menu()
            # Pass prev_menu=None so self.menu_bar is preserved for back_to_menu()
            self.active_tool_menu = swap_window_menu(self.root, tool_menu, prev_menu=None)
            self.active_view = view
            self.active_program = program
            self.last_program = program
        except Exception as exc:
            if isinstance(view, dict):
                cleanup = view.get("cleanup")
                if callable(cleanup):
                    try:
                        cleanup()
                    except Exception:
                        pass
            self._restore_menu_from_failed_mount()
            messagebox.showerror(
                "Error",
                f"Could not open {program.label}:\n{exc}",
                parent=self.root,
            )
            try:
                self.root.focus_set()
            except Exception:
                pass
            return

        set_title_and_icon(self.root, view.get("title", program.label))

        try:
            x = self.root.winfo_x()
            y = self.root.winfo_y()
            bounds = get_monitor_work_area(self.root, x=x if isinstance(x, int) else None, y=y if isinstance(y, int) else None)
            mon_w = max(320, bounds[2] - bounds[0])
            mon_h = max(240, bounds[3] - bounds[1])
            max_w = max(320, int(mon_w * 0.92))
            max_h = max(240, int(mon_h * 0.90))

            minsize = view.get("minsize")
            if minsize:
                self.root.minsize(min(int(minsize[0]), max_w), min(int(minsize[1]), max_h))

            size = view.get("size")
            if size:
                self._resize_window(size[0], size[1], mon_w, mon_h, x, y, bounds)

            size_to_fit = helpers.grow_to_fit(self.root, max_w, max_h)
            if size_to_fit:
                self._resize_window(size_to_fit[0], size_to_fit[1], mon_w, mon_h, x, y, bounds)
        except Exception:
            pass

    def _mount_tool(self, program: Program, mount_fn, mount_kwargs: dict):
        """Mount a tool; if it fails on a saved state, drop that state and try once more without it.

        A mount that raises half way leaves its instance, preference listeners and timers behind,
        and a bad saved state would make every later open fail the same way.
        """
        before = self._mount_footprint()
        try:
            return mount_fn(self.tool_host_frame, **mount_kwargs)
        except Exception:
            self._discard_failed_mount(before)
            if mount_kwargs.get("saved_state") is None:
                raise
        self.tool_states.pop(program.id, None)
        mount_kwargs["saved_state"] = None
        for child in list(self.tool_host_frame.winfo_children()):
            child.destroy()
        before = self._mount_footprint()
        try:
            return mount_fn(self.tool_host_frame, **mount_kwargs)
        except Exception:
            self._discard_failed_mount(before)
            raise

    def _mount_footprint(self):
        try:
            timers = set(self.root.tk.call("after", "info"))
        except Exception:
            timers = set()
        return set(all_program_instances), list(settings._PREF_LISTENERS), timers

    def _discard_failed_mount(self, before):
        instances, listeners, timers = before
        for key in [k for k in all_program_instances if k not in instances]:
            all_program_instances.pop(key, None)
        for listener in [fn for fn in settings._PREF_LISTENERS if fn not in listeners]:
            settings.unsubscribe_preference_changes(listener)
        try:
            for timer in set(self.root.tk.call("after", "info")) - timers:
                self.root.after_cancel(timer)
        except Exception:
            pass  # not every host is a real Tk root (tests); the leak is then only a stale timer

    def _resize_window(self, width, height, mon_w, mon_h, x, y, bounds):
        """Resize the window without moving it, unless it has to move to stay on screen.

        winfo_x/y can include the window manager's title bar and border offset, so writing them
        back on every resize would creep the window down and to the right.
        """
        geometry = clamp_window_geometry(width, height, mon_w, mon_h, x=x, y=y, bounds=bounds)
        size, *position = geometry.split("+")
        if position == [str(x), str(y)]:
            self._set_size_in_place(size)
            return
        self._cancel_position_hold()
        self.root.geometry(geometry)

    def _set_size_in_place(self, size: str):
        """Change the window size and keep its top-left corner where it is.

        Some window managers (WSLg's) move the window on every size change even though no position
        was asked for, so check afterwards and move it back.
        """
        if self._position_hold_id is None:  # else keep the target from before the first resize
            self._position_target = (self.root.winfo_rootx(), self.root.winfo_rooty())
        else:
            self._cancel_position_hold()
        self.root.geometry(size)
        self._position_hold_id = self.root.after(80, self._hold_position, 4)

    def _hold_position(self, tries: int):
        self._position_hold_id = None
        if self._closing:
            return
        dx = self._position_target[0] - self.root.winfo_rootx()
        dy = self._position_target[1] - self.root.winfo_rooty()
        if tries <= 0 or (dx, dy) == (0, 0):
            return
        x, y = (int(v) for v in self.root.geometry().split("+")[1:])
        self.root.geometry(f"+{x + dx}+{y + dy}")
        self._position_hold_id = self.root.after(80, self._hold_position, tries - 1)

    def _cancel_position_hold(self):
        if self._position_hold_id is not None:
            self.root.after_cancel(self._position_hold_id)
            self._position_hold_id = None

    def _restore_menu_window_geometry(self):
        """Restore Main Menu window size while staying on its current monitor."""
        try:
            self.root.minsize(*self.menu_minsize)
            if not self.menu_geometry:
                return
            size_part = str(self.menu_geometry).split("+", 1)[0]
            if "x" in size_part:
                w_str, h_str = size_part.split("x", 1)
                cur_x = self.root.winfo_x()
                cur_y = self.root.winfo_y()
                if type(cur_x) is int and type(cur_y) is int:
                    bounds = get_monitor_work_area(self.root, x=cur_x, y=cur_y)
                    mon_w = max(320, bounds[2] - bounds[0])
                    mon_h = max(240, bounds[3] - bounds[1])
                    self._resize_window(int(w_str), int(h_str), mon_w, mon_h, cur_x, cur_y, bounds)
                    return
            self._set_size_in_place(size_part)
        except Exception:
            pass

    def _close_active_tool(self):
        """Save the open tool's state, remove it, and put the main menu bar back."""
        if self.active_program is not None:
            get_state = self.active_view.get("get_state")
            if callable(get_state):
                try:
                    state = get_state()
                    if state is not None:
                        self.tool_states[self.active_program.id] = state
                except Exception:
                    pass

        cleanup = self.active_view.get("cleanup")
        if callable(cleanup):
            try:
                cleanup()
            except Exception:
                pass

        if self.tool_host_frame is not None:
            try:
                self.tool_host_frame.destroy()
            except Exception:
                pass
            self.tool_host_frame = None

        swap_window_menu(self.root, self.menu_bar, prev_menu=self.active_tool_menu)
        self.active_tool_menu = None
        self.active_view = None
        self.active_program = None

    def back_to_menu(self):
        """Return from an embedded tool view back to the Main Menu."""
        if self.active_view is None:
            return

        self._close_active_tool()

        set_title_and_icon(self.root, "Main Menu")
        self._restore_menu_window_geometry()

        self._refresh_card_fonts()
        mgr = get_optimiser_manager()
        if mgr.active_job is not None and mgr.active_job.embedded and mgr.active_job.status in ("running", "paused"):
            job, _lp, done_payload = mgr.poll_job(finalize_done=True)
            if done_payload is not None and job is not None:
                self._apply_bg_done_to_tool_state(job, done_payload)
        self._sync_bg_optimiser_bar()
        self.menu_frame.pack(fill=tk.BOTH, expand=True)
        if mgr.has_visible_job():
            self._start_bg_poll()
        try:
            self.root.focus_set()
        except Exception:
            pass

    def _on_alt_left(self, _event=None):
        if self.active_view is not None:
            self.back_to_menu()
            return "break"
        return None

    def _on_forward(self, _event=None):
        """From the menu, reopen the tool that was last open."""
        if self.active_view is None and self.last_program is not None:
            self.open_embedded(self.last_program)
            return "break"
        return None

    def _on_tool_key(self, event):
        """1 to 6 open the tools in the order the menu shows them, only while the menu is showing."""
        if self.active_view is not None:
            return None
        found = resolve_tool_key(str(getattr(event, "keysym", "")), getattr(event, "state", 0))
        if found is None or found[0] >= len(self.programs):
            return None
        index, action = found
        if action == "new_window":
            self.open_new_window(self.programs[index])
        else:
            self.open_embedded(self.programs[index])
        return "break"

    def _bind_navigation(self):
        """Number keys, Alt+Left / Alt+Right and the mouse's back / forward buttons."""
        self.root.bind("<KeyPress>", self._on_tool_key, add="+")
        self.root.bind("<Alt-Left>", self._on_alt_left, add="+")
        self.root.bind("<Alt-Right>", self._on_forward, add="+")
        # Tk 8.6 has no pattern for the side buttons; X11 reports them as buttons 8 and 9
        self.root.bind("<ButtonPress>", self._on_side_button, add="+")
        if sys.platform.startswith("win"):  # and Windows Tk doesn't report them at all
            self._poll_side_buttons()

    def _on_side_button(self, event):
        if event.num == 8:
            return self._on_alt_left()
        if event.num == 9:
            return self._on_forward()
        return None

    def _poll_side_buttons(self):
        if self._closing:
            return
        back, forward = helpers.windows_side_buttons(self.root)
        was_back, was_forward = self._side_buttons_down
        self._side_buttons_down = (back, forward)
        if back and not was_back:
            self._on_alt_left()
        elif forward and not was_forward:
            self._on_forward()
        self._side_button_job = self.root.after(30, self._poll_side_buttons)

    def _on_root_destroy(self, event=None):
        if event is not None and getattr(event, "widget", None) is not self.root:
            return
        if self._closing:
            return
        self._closing = True
        helpers.set_ui_reload_handler(None)
        unsub_fn = getattr(settings, "unsubscribe_preference_changes", None)
        if callable(unsub_fn):
            unsub_fn(self._pref_listener)
        self._stop_bg_poll()
        get_optimiser_manager().cancel_all()
        if self.active_view is not None:
            cleanup = self.active_view.get("cleanup")
            if callable(cleanup):
                try:
                    cleanup()
                except Exception:
                    pass
            self.active_view = None

    def on_close(self):
        """Clean up active view and timers before destroying root."""
        if self._closing:
            return
        self._closing = True
        helpers.set_ui_reload_handler(None)
        unsub_fn = getattr(settings, "unsubscribe_preference_changes", None)
        if callable(unsub_fn):
            unsub_fn(self._pref_listener)
        self._stop_bg_poll()
        get_optimiser_manager().cancel_all()
        if self._side_button_job is not None:
            self.root.after_cancel(self._side_button_job)
            self._side_button_job = None

        if self._banner_resize_after_id is not None:
            try:
                self.root.after_cancel(self._banner_resize_after_id)
            except Exception:
                pass
            self._banner_resize_after_id = None

        if self.active_view is not None:
            cleanup = self.active_view.get("cleanup")
            if callable(cleanup):
                try:
                    cleanup()
                except Exception:
                    pass
            self.active_view = None

        try:
            self.root.destroy()
        except Exception:
            pass


def main():
    root = tk.Tk()
    if getattr(gpu_scoring, "RESEARCH", False):
        # CuPy takes seconds to import and compile, so look for the GPU before it's wanted
        threading.Thread(target=gpu_scoring.gpu_status, daemon=True).start()
    MainMenuApp(root).check_for_update()  # only for the real app, so nothing else touches the network
    root.mainloop()


if __name__ == "__main__":
    # Needed so the optimiser's worker processes work in a frozen (pyinstaller) windows build
    multiprocessing.freeze_support()
    main()
