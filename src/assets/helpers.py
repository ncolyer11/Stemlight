import json
import math
import os
from pathlib import Path
import subprocess
import webbrowser
import shutil
import sys
import time
import itertools
from collections import Counter
import re

import xlsxwriter
import numpy as np
import tkinter as tk
from tkinter import font

from litemapy import Schematic

from src.assets import heatmap_loader
from src.assets.constants import (
    AVG_SHROOMS, AVG_STEMS, AVG_WARTS, BLOCK_TYPES, NT_MAX_HT, NT_MAX_RAD,
    NT_MAX_WD, RSF, FOLIAGE_COLLECTION_EFFIC, TICKS_PER_HR
)
from src.assets.version import version
from src.assets.data_classes import PlayerfulCoreOutput, Dimensions

try:
    from ctypes import windll
    windll.shcore.SetProcessDpiAwareness(1)
except (ImportError, AttributeError, OSError):
    pass

program_window_counter = 0
all_program_instances = {}

VALID_ENCODING_BLOCKS = {'minecraft:red_concrete', 'minecraft:blue_concrete',
                         'minecraft:cyan_concrete','minecraft:light_blue_concrete'}
STEMS_SHEET_IDX = 0
SHROOMS_SHEET_IDX = 1
WARTS_SHEET_IDX = 2  # No VRM, sheets 3 to 5 are VRM 1 to 3

class ToolTip:
    def __init__(self, widget, tooltip_text):
        self.widget = widget
        self.tooltip_text = tooltip_text
        self.tip_window = None
        self.timer = None
        self._bind_ids = [
            ("Enter", self.widget.bind("<Enter>", self.enter, add="+")),
            ("Leave", self.widget.bind("<Leave>", self.leave, add="+")),
            ("ButtonPress", self.widget.bind("<ButtonPress>", self.leave, add="+")),
            ("KeyPress", self.widget.bind("<KeyPress>", self.leave, add="+")),
            ("Destroy", self.widget.bind("<Destroy>", self._on_destroy, add="+")),
        ]

    def _dropdown_open(self) -> bool:
        """True while a combobox's list is showing: a tooltip then would cover it or close it."""
        try:
            if str(self.widget.winfo_class()) != "TCombobox":
                return False
            popdown = f"{self.widget}.popdown"
            call = self.widget.tk.call
            return bool(int(call("winfo", "exists", popdown)) and int(call("winfo", "ismapped", popdown)))
        except Exception:
            return False

    def enter(self, event):
        if self.tip_window or not self.tooltip_text or self._dropdown_open():
            return
        try:
            if not self.widget.winfo_exists():
                return
            self.timer = self.widget.after(500, self.show_tip, event.x_root, event.y_root)
        except Exception:
            self.timer = None

    def leave(self, event=None):
        if self.timer:
            try:
                self.widget.after_cancel(self.timer)
            except Exception:
                pass
            self.timer = None
        self.hide_tip()

    def _on_destroy(self, event=None):
        self.leave()

    def show_tip(self, x, y):
        """Display text in an opaque tooltip window without waiting on heavy work."""
        self.timer = None
        if self.tip_window or not self.tooltip_text or self._dropdown_open():
            return
        try:
            if not self.widget.winfo_exists():
                return
        except Exception:
            return

        tw = None
        try:
            tw = tk.Toplevel(self.widget)
            self.tip_window = tw
            tw.withdraw()
            tw.configure(bg="#111111")
            tw.wm_overrideredirect(True)
            if sys.platform.startswith("win"):  # X11 override-redirect windows are already on top
                try:
                    tw.attributes("-topmost", True)
                except Exception:
                    pass

            try:
                main_font = font.Font(family="Segoe UI", size=int((RSF ** 1.765) * 8))
            except Exception:
                main_font = ("Segoe UI", max(8, int((RSF ** 1.765) * 8)))

            label = tk.Label(
                tw,
                text=self.tooltip_text,
                justify=tk.LEFT,
                bg="#ffffe0",
                fg="#111111",
                relief=tk.SOLID,
                borderwidth=1,
                wraplength=320,
                font=main_font,
            )
            label.pack(ipadx=3, ipady=1)
            tw.update_idletasks()

            if not self.widget.winfo_exists() or not tw.winfo_exists():
                self.hide_tip()
                return

            tip_w = max(1, int(tw.winfo_reqwidth()))
            tip_h = max(1, int(tw.winfo_reqheight()))
            left, top, right, bottom = popup_bounds(tw, x, y)
            pos_x = max(left, min(int(x) + 14, max(left, right - tip_w - 8)))
            pos_y = max(top, min(int(y) + 14, max(top, bottom - tip_h - 8)))
            if str(self.widget.winfo_class()) == "TCombobox":
                # above the box, clear of where its list drops down
                pos_y = max(top, int(self.widget.winfo_rooty()) - tip_h - 4)
            tw.wm_geometry(f"+{pos_x}+{pos_y}")
            tw.deiconify()
            tw.lift()
        except Exception:
            if tw is not None:
                try:
                    tw.destroy()
                except Exception:
                    pass
            self.tip_window = None

    def hide_tip(self):
        if self.tip_window:
            try:
                self.tip_window.destroy()
            except Exception:
                pass
            self.tip_window = None

def _fallback_preferences_path() -> Path:
    """Return the fallback per-user preferences file path in the home directory."""
    return Path.home() / ".stemlight_prefs.json"


def _preferences_path() -> Path:
    """Return the cross-session JSON preferences file path for the current OS."""
    try:
        if os.name == "nt" or sys.platform.startswith("win"):
            appdata = os.environ.get("APPDATA", "").strip()
            if appdata:
                return Path(appdata) / "Stemlight" / "preferences.json"
            return Path.home() / "AppData" / "Roaming" / "Stemlight" / "preferences.json"

        xdg_cfg = os.environ.get("XDG_CONFIG_HOME", "").strip()
        config_dir = Path(xdg_cfg) if xdg_cfg else (Path.home() / ".config")
        primary = config_dir / "Stemlight" / "preferences.json"
        fallback = _fallback_preferences_path()
        if (config_dir.exists() and not config_dir.is_dir()) or (
            fallback.exists() and not primary.exists()
        ):
            return fallback
        return primary
    except Exception:
        return Path(".stemlight_prefs.json")


_PREF_LISTENERS: list = []


def subscribe_preference_changes(callback) -> None:
    """Register an in-process listener invoked as callback(key, value) on save_preference."""
    if callable(callback) and callback not in _PREF_LISTENERS:
        _PREF_LISTENERS.append(callback)


def unsubscribe_preference_changes(callback) -> None:
    """Unregister a previously subscribed preference-change listener."""
    try:
        _PREF_LISTENERS.remove(callback)
    except ValueError:
        pass


def load_preferences() -> dict:
    """Load persisted user preferences from JSON, returning {} on error."""
    try:
        path = _preferences_path()
        if not path.is_file():
            return {}
        data = json.loads(path.read_text(encoding="utf-8"))
        return dict(data) if isinstance(data, dict) else {}
    except Exception:
        return {}


def get_preference(key: str, default=None):
    """Return a persisted preference value for *key*, or *default* if absent."""
    return load_preferences().get(key, default)


def save_preference(key: str, value) -> dict:
    """Persist *key* = *value* atomically to JSON and notify live listeners."""
    prefs = load_preferences()
    prefs[key] = value
    try:
        payload = json.dumps(prefs, indent=2, sort_keys=True)
    except Exception:
        return prefs

    candidates = []
    try:
        primary = _preferences_path()
        candidates.append(primary)
        fallback = _fallback_preferences_path()
        if fallback not in candidates:
            candidates.append(fallback)
    except Exception:
        pass

    for path in candidates:
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp_path = path.with_name(f".{path.name}.{os.getpid()}.tmp")
            tmp_path.write_text(payload, encoding="utf-8")
            os.replace(tmp_path, path)
            break
        except Exception:
            try:
                path.write_text(payload, encoding="utf-8")
                break
            except Exception:
                continue

    for listener in list(_PREF_LISTENERS):
        try:
            listener(key, value)
        except Exception:
            pass
    return prefs


_IS_WINDOWS = os.name == "nt" or sys.platform.startswith("win")
_LINUX_FONT_SIZE_PRESETS = {"small": 0.85, "medium": 1.0, "large": 1.18}
_WINDOWS_FONT_SIZE_PRESETS = {"small": 0.94, "medium": 1.1, "large": 1.3}


def font_size_presets_for_platform(is_windows: bool | None = None) -> dict[str, float]:
    """Return font scale presets tuned for Windows vs non-Windows text sizing."""
    win = _IS_WINDOWS if is_windows is None else bool(is_windows)
    return dict(_WINDOWS_FONT_SIZE_PRESETS if win else _LINUX_FONT_SIZE_PRESETS)


FONT_SIZE_PRESETS = font_size_presets_for_platform()
_init_font_pref = str(get_preference("font_size", "medium") or "medium").strip().lower()
_font_size_preset = _init_font_pref if _init_font_pref in FONT_SIZE_PRESETS else "medium"


def set_font_size_preset(preset: str, *, persist: bool = False) -> str:
    """Set the active global font size preset ('small', 'medium', or 'large')."""
    global _font_size_preset
    key = str(preset).strip().lower()
    if key not in FONT_SIZE_PRESETS:
        raise ValueError(f"Unknown font size preset: {preset!r}")
    _font_size_preset = key
    if persist:
        save_preference("font_size", _font_size_preset)
    return _font_size_preset


def get_font_size_preset() -> str:
    """Return the active global font size preset name."""
    return _font_size_preset


def get_font_scale_factor() -> float:
    """Return the font scale multiplier for the active font size preset."""
    return FONT_SIZE_PRESETS.get(_font_size_preset, 1.0)


def scaled_font(family: str, base_pt: int, weight: str = None) -> tuple[str, int]:
    """Return a `(font_family, scaled_pt)` tuple scaled by the active font preset."""
    size = max(7, int(round(base_pt * get_font_scale_factor())))
    if weight and str(weight).strip():
        return (f"{family} {str(weight).strip()}", size)
    return (family, size)


_PX_PER_POINT_96_DPI = 96 / 72


def target_tk_scaling(current: float, screen_height: int, platform: str) -> float:
    """Tk scaling (pixels per point) that gives a similar sized UI on Windows and Linux.

    Windows display scaling made everything a bit large, so it is trimmed (never below 100%).
    Linux (and WSLg) usually reports 96 DPI whatever the screen is, so it is enlarged: by 1.35 on
    1440p and above, less on smaller screens so the windows still fit.
    """
    if platform.startswith("win"):
        return min(current, max(_PX_PER_POINT_96_DPI, current * 0.9))
    if platform.startswith("linux"):
        factor = max(1.18, min(1.35, screen_height / 1070))
        return max(current, _PX_PER_POINT_96_DPI * factor)
    return current


def apply_ui_scaling(root) -> None:
    """Apply `target_tk_scaling` once, before any widgets are built."""
    if getattr(root, "_stemlight_scaled", False) is True:
        return
    try:
        current = float(root.tk.call("tk", "scaling"))
        target = target_tk_scaling(current, int(root.winfo_screenheight()), sys.platform)
        root.tk.call("tk", "scaling", target)
        root._stemlight_scaled = True
    except (tk.TclError, TypeError, ValueError, AttributeError):
        pass


def get_ui_scale(widget=None) -> float:
    """Return physical-pixel UI scale relative to 96 DPI without scaling point fonts."""
    if widget is None:
        return 1.0
    try:
        dpi = float(widget.winfo_fpixels("1i"))
        if dpi <= 0:
            return 1.0
        return max(1.0, min(2.0, dpi / 96.0))
    except Exception:
        return 1.0


class ClickMenuBar:
    """Compact dark top menu bar whose cascade menus open strictly on click."""

    _POPUP_BG = "#242424"
    _POPUP_BORDER = "#454544"
    _POPUP_SEP = "#3A3A38"
    _POPUP_HOVER_BG = "#008989"
    _POPUP_FG = "#F0F0F0"
    _POPUP_MUTED_FG = "#6E6E6C"
    _POPUP_ACCEL_FG = "#B0B0AE"

    def __init__(self, parent, bg="#1c1c1c", fg="#F0F0F0", active_bg="#323231"):
        self.parent = parent
        self.bg = bg
        self.fg = fg
        self.active_bg = active_bg
        self._cascades = []
        self._active_menu = None
        self._active_button = None
        self._popup_stack = []
        self._dismiss_bindings = []
        self._custom_popups_enabled = None

        # Avoid calling real tkinter.Frame(MagicMock) when only caller tk is mocked.
        use_tk = not isinstance(tk.Frame, type) or isinstance(parent, tk.Misc)
        if use_tk:
            self._tk = tk
            self.frame = tk.Frame(parent, bg=bg, bd=0, highlightthickness=0)
        else:
            from unittest.mock import MagicMock

            self._tk = MagicMock()
            self.frame = self._tk.Frame(parent, bg=bg, bd=0, highlightthickness=0)

        try:
            self.frame.bind("<Destroy>", lambda _e: self._close_active_menu(), add="+")
        except Exception:
            pass

    @property
    def master(self):
        return self.frame.master

    def _root(self):
        return self.frame._root()

    @property
    def _w(self):
        return self.frame._w

    @property
    def tk(self):
        return self.frame.tk

    @property
    def children(self):
        return self.frame.children

    @property
    def _last_child_ids(self):
        return self.frame._last_child_ids

    @_last_child_ids.setter
    def _last_child_ids(self, value):
        self.frame._last_child_ids = value

    def _nametowidget(self, name):
        return self.frame._nametowidget(name)

    def __getattr__(self, name):
        return getattr(self.frame, name)

    @property
    def _popup_windows(self):
        return [entry["window"] for entry in self._popup_stack]

    def _should_use_custom_popups(self) -> bool:
        if self._custom_popups_enabled is not None:
            return bool(self._custom_popups_enabled)
        widget_cls = getattr(self._tk, "Widget", None)
        return (
            isinstance(widget_cls, type)
            and self._tk is tk
            and isinstance(self.frame, widget_cls)
        )

    @staticmethod
    def _safe_menu_cget(menu, idx: int, option: str, default=""):
        try:
            return menu.entrycget(idx, option)
        except Exception:
            return default

    @staticmethod
    def _menu_var_matches(menu, var_name, expected) -> bool:
        if not var_name:
            return False
        try:
            current = menu.getvar(var_name)
        except Exception:
            return False
        if current == expected:
            return True
        if isinstance(current, bool):
            exp_str = str(expected).strip().lower()
            if exp_str in ("1", "true", "yes", "on"):
                return current is True
            if exp_str in ("0", "false", "no", "off"):
                return current is False
            return ("1" if current else "0") == str(expected)
        if isinstance(expected, bool):
            cur_str = str(current).strip().lower()
            if cur_str in ("1", "true", "yes", "on"):
                return expected is True
            if cur_str in ("0", "false", "no", "off"):
                return expected is False
            return str(current) == ("1" if expected else "0")
        return str(current) == str(expected)

    def _widget_in_subtree(self, widget, root_widget) -> bool:
        if widget is None or root_widget is None:
            return False
        if widget is root_widget:
            return True

        misc_cls = getattr(tk, "Misc", None)
        if isinstance(misc_cls, type) and isinstance(widget, misc_cls) and isinstance(root_widget, misc_cls):
            try:
                if widget.winfo_toplevel() is not root_widget.winfo_toplevel():
                    return False
            except Exception:
                pass
            cur = widget
            for _ in range(64):
                if cur is None:
                    break
                if cur is root_widget:
                    return True
                cur = getattr(cur, "master", None)
            return False

        cur = widget
        seen = set()
        for _ in range(16):
            if cur is None or id(cur) in seen:
                break
            seen.add(id(cur))
            if cur is root_widget:
                return True
            parent = getattr(cur, "_test_parent", None)
            if parent is None:
                master = getattr(cur, "master", None)
                if master is not None and type(master).__name__ != "MagicMock":
                    parent = master
            cur = parent
        return False

    def _is_event_inside_menu_ui(self, event) -> bool:
        widget = getattr(event, "widget", None)
        if widget is None:
            return False
        for entry in self._cascades:
            btn = entry.get("button")
            if btn is not None and self._widget_in_subtree(widget, btn):
                return True
        for entry in self._popup_stack:
            if self._widget_in_subtree(widget, entry.get("window")):
                return True
        return False

    def _on_toplevel_click(self, event=None):
        if not self._popup_stack and self._active_menu is None:
            return
        if self._is_event_inside_menu_ui(event):
            return
        self._close_active_menu()

    def _on_escape_key(self, _event=None):
        if self._popup_stack or self._active_menu is not None:
            self._close_active_menu()

    def _on_window_deactivate(self, _event=None):
        if self._popup_stack or self._active_menu is not None:
            self._close_active_menu()

    def _on_window_focus_out(self, _event=None):
        if not self._popup_stack and self._active_menu is None:
            return
        try:
            top = self.frame.winfo_toplevel()
        except Exception:
            return
        if not hasattr(top, "after"):
            return

        def _check():
            if not self._popup_stack and self._active_menu is None:
                return
            try:
                focused = top.focus_get()
            except Exception:
                focused = None
            if focused is None:
                self._close_active_menu()
                return
            if self._widget_in_subtree(focused, top) or self._widget_in_subtree(focused, self.frame):
                return
            for entry in self._popup_stack:
                if self._widget_in_subtree(focused, entry.get("window")):
                    return
            self._close_active_menu()

        try:
            top.after(20, _check)
        except Exception:
            pass

    def _bind_dismiss_handlers(self):
        if self._dismiss_bindings:
            return
        try:
            top = self.frame.winfo_toplevel()
        except Exception:
            top = None
        if top is None:
            return
        for seq, handler in (
            ("<Button-1>", self._on_toplevel_click),
            ("<Escape>", self._on_escape_key),
            ("<Deactivate>", self._on_window_deactivate),
            ("<Unmap>", self._on_window_deactivate),
            ("<FocusOut>", self._on_window_focus_out),
        ):
            try:
                funcid = top.bind(seq, handler, add="+")
                self._dismiss_bindings.append((top, seq, funcid))
            except Exception:
                pass

    def _unbind_dismiss_handlers(self):
        for target, seq, funcid in self._dismiss_bindings:
            try:
                if target.winfo_exists():
                    target.unbind(seq, funcid)
            except Exception:
                pass
        self._dismiss_bindings.clear()

    def _close_popups_from(self, min_level: int = 0):
        kept = []
        to_close = []
        for entry in self._popup_stack:
            if entry.get("level", 0) >= min_level:
                to_close.append(entry)
            else:
                kept.append(entry)
        self._popup_stack = kept
        for entry in reversed(to_close):
            win = entry.get("window")
            if win is not None:
                try:
                    if win.winfo_exists():
                        win.destroy()
                except Exception:
                    pass

    def _close_active_menu(self):
        active = self._active_menu
        active_btn = self._active_button
        self._active_menu = None
        self._active_button = None
        self._unbind_dismiss_handlers()
        self._close_popups_from(0)
        if active is not None:
            try:
                active.unpost()
            except Exception:
                pass
        if active_btn is not None:
            try:
                if active_btn.winfo_exists():
                    active_btn.configure(bg=self.bg)
            except Exception:
                pass

    def _on_menu_unmap(self, menu):
        if self._active_menu is menu and not self._popup_stack:
            self._close_active_menu()

    def _open_submenu_for_row(self, row_widget, parent_popup, sub_menu, sub_level: int):
        if sub_menu is None:
            return
        for entry in self._popup_stack:
            if entry.get("level") == sub_level and entry.get("menu") is sub_menu:
                return
        try:
            px = int(parent_popup.winfo_rootx())
            pw = int(parent_popup.winfo_width())
            if pw <= 1:
                pw = int(parent_popup.winfo_reqwidth())
            ry = int(row_widget.winfo_rooty())
            sx = px + max(1, pw) - 2
            sy = ry - 2
        except Exception:
            sx, sy = 0, 0
        self._render_popup_menu(
            sub_menu,
            sx,
            sy,
            level=sub_level,
            parent_popup=parent_popup,
        )

    def _render_popup_menu(self, menu, x: int, y: int, level: int = 0, parent_popup=None):
        """Render *menu* entries inside a dark borderless Toplevel positioned at (*x*, *y*)."""
        self._close_popups_from(level)
        if menu is None:
            return None
        try:
            postcmd = menu.cget("postcommand")
            if postcmd:
                menu.tk.call(postcmd)
        except Exception:
            pass
        try:
            end_idx = menu.index("end")
        except Exception:
            return None
        if end_idx is None:
            return None

        popup = self._tk.Toplevel(self.frame)
        try:
            popup.withdraw()
        except Exception:
            pass
        try:
            top = self.frame.winfo_toplevel()
            popup.transient(top)
        except Exception:
            pass
        try:
            popup.overrideredirect(True)
        except Exception:
            pass
        try:
            popup.configure(
                bg=self._POPUP_BG,
                highlightbackground=self._POPUP_BORDER,
                highlightthickness=1,
            )
        except Exception:
            pass
        try:
            popup.bind("<Escape>", lambda _e: self._close_active_menu(), add="+")
            popup.bind("<Deactivate>", lambda _e: self._close_active_menu(), add="+")
        except Exception:
            pass

        x_fill = getattr(self._tk, "X", "x")
        both_fill = getattr(self._tk, "BOTH", "both")
        left_side = getattr(self._tk, "LEFT", "left")
        right_side = getattr(self._tk, "RIGHT", "right")

        container = self._tk.Frame(popup, bg=self._POPUP_BG, bd=0, highlightthickness=0)
        container.pack(fill=both_fill, expand=True, pady=3)

        item_font = scaled_font("Segoe UI", 10)
        small_font = scaled_font("Segoe UI", 9)

        for idx in range(int(end_idx) + 1):
            try:
                item_type = str(menu.type(idx) or "command")
            except Exception:
                continue
            if item_type == "tearoff":
                continue
            if item_type == "separator":
                sep = self._tk.Frame(
                    container,
                    bg=self._POPUP_SEP,
                    height=1,
                    bd=0,
                    highlightthickness=0,
                )
                sep.pack(fill=x_fill, padx=6, pady=4)
                continue

            label = str(self._safe_menu_cget(menu, idx, "label", "") or "")
            state = str(self._safe_menu_cget(menu, idx, "state", "normal") or "normal").lower()
            is_disabled = state == "disabled"
            accel = str(self._safe_menu_cget(menu, idx, "accelerator", "") or "")

            indicator = ""
            if item_type == "radiobutton":
                var_name = self._safe_menu_cget(menu, idx, "variable", "")
                val = self._safe_menu_cget(menu, idx, "value", label)
                if self._menu_var_matches(menu, var_name, val):
                    indicator = "\u25cf"
            elif item_type == "checkbutton":
                var_name = self._safe_menu_cget(menu, idx, "variable", "")
                on_val = self._safe_menu_cget(menu, idx, "onvalue", "1")
                if self._menu_var_matches(menu, var_name, on_val):
                    indicator = "\u2713"

            submenu = None
            right_text = accel
            if item_type == "cascade":
                right_text = "\u25b8"
                sub_ref = self._safe_menu_cget(menu, idx, "menu", "")
                if sub_ref:
                    if hasattr(sub_ref, "index") and hasattr(sub_ref, "type"):
                        submenu = sub_ref
                    else:
                        try:
                            submenu = menu._nametowidget(sub_ref)
                        except Exception:
                            submenu = None

            base_fg = self._POPUP_MUTED_FG if is_disabled else self._POPUP_FG
            base_right_fg = self._POPUP_MUTED_FG if is_disabled else (
                self._POPUP_FG if item_type == "cascade" else self._POPUP_ACCEL_FG
            )

            row = self._tk.Frame(
                container,
                bg=self._POPUP_BG,
                bd=0,
                highlightthickness=0,
                cursor="" if is_disabled else "hand2",
            )
            row.pack(fill=x_fill)

            ind_lbl = self._tk.Label(
                row,
                text=indicator,
                width=2,
                anchor="center",
                bg=self._POPUP_BG,
                fg=base_fg,
                font=small_font,
                bd=0,
                highlightthickness=0,
            )
            ind_lbl.pack(side=left_side, padx=(6, 2), pady=4)

            text_lbl = self._tk.Label(
                row,
                text=label,
                anchor="w",
                bg=self._POPUP_BG,
                fg=base_fg,
                font=item_font,
                bd=0,
                highlightthickness=0,
            )
            text_lbl.pack(side=left_side, fill=x_fill, expand=True, padx=(0, 14), pady=4)
            icon_name = str(self._safe_menu_cget(menu, idx, "image", "") or "")
            if icon_name:
                try:
                    text_lbl.configure(image=icon_name, compound="right", text=f"{label} ")
                except Exception:
                    pass

            row_widgets = [row, ind_lbl, text_lbl]
            right_lbl = None
            if right_text:
                right_lbl = self._tk.Label(
                    row,
                    text=right_text,
                    anchor="e",
                    bg=self._POPUP_BG,
                    fg=base_right_fg,
                    font=item_font if item_type == "cascade" else small_font,
                    bd=0,
                    highlightthickness=0,
                )
                right_lbl.pack(side=right_side, padx=(8, 10), pady=4)
                row_widgets.append(right_lbl)

            if is_disabled:
                def _on_disabled_enter(_event=None, cur_lvl=level):
                    self._close_popups_from(cur_lvl + 1)

                for w in row_widgets:
                    w.bind("<Enter>", _on_disabled_enter, add="+")
                    w.bind("<Button-1>", lambda _e: "break", add="+")
                continue

            def _apply_hover(
                hovered: bool,
                r=row,
                il=ind_lbl,
                tl=text_lbl,
                rl=right_lbl,
                orig_fg=base_fg,
                orig_rfg=base_right_fg,
            ):
                bg_col = self._POPUP_HOVER_BG if hovered else self._POPUP_BG
                fg_col = "#FFFFFF" if hovered else orig_fg
                rfg_col = "#F0F0F0" if hovered else orig_rfg
                for widget in (r, il, tl):
                    try:
                        widget.configure(bg=bg_col)
                    except Exception:
                        pass
                for lbl in (il, tl):
                    try:
                        lbl.configure(fg=fg_col)
                    except Exception:
                        pass
                if rl is not None:
                    try:
                        rl.configure(bg=bg_col, fg=rfg_col)
                    except Exception:
                        pass

            def _on_row_enter(
                _event=None,
                r=row,
                p=popup,
                sm=submenu,
                it=item_type,
                cur_lvl=level,
                hover_fn=_apply_hover,
            ):
                hover_fn(True)
                if it == "cascade" and sm is not None:
                    self._open_submenu_for_row(r, p, sm, cur_lvl + 1)
                else:
                    self._close_popups_from(cur_lvl + 1)

            def _on_row_leave(_event=None, hover_fn=_apply_hover):
                hover_fn(False)

            def _on_row_release(
                event=None,
                r=row,
                it=item_type,
                sm=submenu,
                m=menu,
                i=idx,
            ):
                if it == "cascade" and sm is not None:
                    return "break"
                x_root = getattr(event, "x_root", None)
                if x_root is not None:  # released after dragging off the row: do nothing
                    under = r.winfo_containing(x_root, event.y_root)
                    if under is None or not (str(under) == str(r) or str(under).startswith(f"{r}.")):
                        return "break"
                self._close_active_menu()
                try:
                    m.invoke(i)
                except Exception:
                    pass
                return "break"

            def _on_row_click(
                _event=None,
                r=row,
                p=popup,
                sm=submenu,
                it=item_type,
                cur_lvl=level,
            ):
                if it == "cascade" and sm is not None:
                    self._open_submenu_for_row(r, p, sm, cur_lvl + 1)
                return "break"

            for w in row_widgets:
                w.bind("<Enter>", _on_row_enter, add="+")
                w.bind("<Leave>", _on_row_leave, add="+")
                w.bind("<Button-1>", _on_row_click, add="+")
                w.bind("<ButtonRelease-1>", _on_row_release, add="+")

        try:
            popup.update_idletasks()
        except Exception:
            pass

        try:
            req_w = int(popup.winfo_reqwidth())
            req_h = int(popup.winfo_reqheight())
        except Exception:
            req_w, req_h = 180, 120
        pop_w = max(160, req_w)
        pop_h = max(1, req_h)

        pos_x = int(x)
        pos_y = int(y)
        mon_l, mon_t, mon_r, mon_b = get_monitor_work_area(popup, x=pos_x, y=pos_y)
        if parent_popup is not None and pos_x + pop_w > mon_r - 4:
            try:
                pos_x = int(parent_popup.winfo_rootx()) - pop_w + 2
            except Exception:
                pass

        max_x = max(mon_l + 4, mon_r - pop_w - 4)
        max_y = max(mon_t + 4, mon_b - pop_h - 4)
        pos_x = max(mon_l + 4, min(pos_x, max_x))
        pos_y = max(mon_t + 4, min(pos_y, max_y))
        try:
            popup.geometry(f"{pop_w}x{pop_h}+{pos_x}+{pos_y}")
            popup.deiconify()
            popup.lift()
        except Exception:
            pass

        self._popup_stack.append({"window": popup, "menu": menu, "level": level})
        if level == 0:
            self._bind_dismiss_handlers()
        return popup

    def _on_cascade_click(self, index: int):
        if index < 0 or index >= len(self._cascades):
            return
        entry = self._cascades[index]
        if str(entry.get("state", "normal")).lower() == "disabled":
            return
        menu = entry.get("menu")
        if menu is None:
            return
        btn = entry["button"]

        was_same = self._active_menu is menu
        self._close_active_menu()
        if was_same:
            return

        try:
            rx = int(btn.winfo_rootx())
            ry = int(btn.winfo_rooty())
            bh = int(btn.winfo_height())
            if bh <= 1:
                bh = int(btn.winfo_reqheight())
            x, y = rx, ry + max(1, bh)
        except Exception:
            x, y = 0, 0

        self._active_menu = menu
        self._active_button = btn
        try:
            btn.configure(bg=self.active_bg)
        except Exception:
            pass

        if self._should_use_custom_popups():
            rendered = self._render_popup_menu(menu, x, y, level=0)
            if rendered is None:
                self._close_active_menu()
            return

        try:
            menu.tk_popup(x, y)
        except tk.TclError:
            self._close_active_menu()

    def add_cascade(self, label="", menu=None, **kwargs):
        """Append a click-only menu cascade button to the bar."""
        idx = len(self._cascades)
        state = kwargs.get("state", tk.NORMAL)
        btn = self._tk.Button(
            self.frame,
            text=label,
            command=lambda i=idx: self._on_cascade_click(i),
            bg=self.bg,
            fg=self.fg,
            activebackground=self.active_bg,
            activeforeground=self.fg,
            relief=tk.FLAT,
            bd=0,
            highlightthickness=0,
            padx=10,
            pady=3,
            font=scaled_font("Segoe UI", 10),
            cursor="hand2",
            state=state,
        )
        btn.pack(side=tk.LEFT, padx=(2, 0), pady=1)

        def _on_enter(_event, b=btn):
            if b is not self._active_button:
                try:
                    b.configure(bg=self.active_bg)
                except Exception:
                    pass

        def _on_leave(_event, b=btn):
            if b is not self._active_button:
                try:
                    b.configure(bg=self.bg)
                except Exception:
                    pass

        btn.bind("<Enter>", _on_enter, add="+")
        btn.bind("<Leave>", _on_leave, add="+")

        if menu is not None and hasattr(menu, "bind"):
            try:
                menu.bind("<Unmap>", lambda _e, m=menu: self._on_menu_unmap(m), add="+")
            except Exception:
                pass

        self._cascades.append(
            {
                "label": label,
                "menu": menu,
                "button": btn,
                "state": state,
            }
        )

    def entryconfigure(self, index_or_label, **kwargs):
        """Configure a cascade entry by 0-based index or label text."""
        target = None
        if isinstance(index_or_label, int):
            if 0 <= index_or_label < len(self._cascades):
                target = self._cascades[index_or_label]
        else:
            for entry in self._cascades:
                if entry["label"] == index_or_label:
                    target = entry
                    break
        if target is None:
            return

        btn = target["button"]
        if "label" in kwargs:
            target["label"] = kwargs["label"]
            btn.configure(text=kwargs["label"])
        if "state" in kwargs:
            target["state"] = kwargs["state"]
            btn.configure(state=kwargs["state"])
        if "menu" in kwargs:
            target["menu"] = kwargs["menu"]
            if kwargs["menu"] is not None and hasattr(kwargs["menu"], "bind"):
                try:
                    kwargs["menu"].bind(
                        "<Unmap>",
                        lambda _e, m=kwargs["menu"]: self._on_menu_unmap(m),
                        add="+",
                    )
                except Exception:
                    pass

    def get_menus(self):
        """Return the ordered list of attached cascade tk.Menu objects."""
        return [entry["menu"] for entry in self._cascades if entry["menu"] is not None]

    def pack(self, *args, **kwargs):
        return self.frame.pack(*args, **kwargs)

    def pack_forget(self):
        self._close_active_menu()
        return self.frame.pack_forget()

    def winfo_exists(self):
        try:
            return bool(self.frame.winfo_exists())
        except Exception:
            return False

    def winfo_ismapped(self):
        try:
            return bool(self.frame.winfo_ismapped())
        except Exception:
            return False

    def winfo_children(self):
        return self.frame.winfo_children()

    def destroy(self):
        self._close_active_menu()
        for entry in list(self._cascades):
            menu = entry.get("menu")
            if menu is not None:
                try:
                    if menu.winfo_exists():
                        menu.destroy()
                except Exception:
                    pass
        self._cascades.clear()
        try:
            if self.frame.winfo_exists():
                self.frame.destroy()
        except Exception:
            pass


def swap_window_menu(window, new_menu=None, prev_menu=None):
    """Attach new_menu (ClickMenuBar, tk.Menu, or None) to host window and clean up prev_menu."""
    prior_bar = getattr(window, "_active_click_menu_bar", None)
    if not isinstance(prior_bar, ClickMenuBar):
        prior_bar = None

    if isinstance(new_menu, ClickMenuBar):
        try:
            window.config(menu="")
        except Exception:
            pass

        if prior_bar is not None and prior_bar is not new_menu:
            try:
                prior_bar.pack_forget()
            except Exception:
                pass

        new_frame = getattr(new_menu, "frame", new_menu)
        first_slave = None
        try:
            slaves = window.pack_slaves()
            if isinstance(slaves, (list, tuple)):
                for slave in slaves:
                    if slave is not new_menu and slave is not new_frame:
                        first_slave = slave
                        break
        except Exception:
            first_slave = None

        pack_kw = {"side": tk.TOP, "fill": tk.X}
        if first_slave is not None:
            pack_kw["before"] = first_slave
        try:
            new_menu.pack(**pack_kw)
        except Exception:
            try:
                new_menu.pack(side=tk.TOP, fill=tk.X)
            except Exception:
                pass

        try:
            window._active_click_menu_bar = new_menu
        except Exception:
            pass
    else:
        if prior_bar is not None:
            try:
                prior_bar.pack_forget()
            except Exception:
                pass
            try:
                window._active_click_menu_bar = None
            except Exception:
                pass

        try:
            window.config(menu=new_menu if new_menu is not None else "")
        except Exception:
            pass

    if prev_menu is not None and prev_menu is not new_menu:
        is_preserved = (
            getattr(prev_menu, "preserve_on_swap", False) is True
            or prev_menu is getattr(window, "menu_bar", None)
        )
        if isinstance(prev_menu, ClickMenuBar):
            try:
                prev_menu.pack_forget()
            except Exception:
                pass
            if not is_preserved:
                try:
                    prev_menu.destroy()
                except Exception:
                    pass
        elif not is_preserved:
            try:
                prev_menu.destroy()
            except Exception:
                pass

    return new_menu

def bind_canvas_mousewheel(scope_widget, canvas):
    """Bind cross-platform vertical mousewheel scrolling scoped to scope_widget; returns unbind()."""
    toplevel = scope_widget.winfo_toplevel()
    scope_prefix = str(scope_widget)

    def _scroll(event):
        try:
            if not canvas.winfo_exists() or not canvas.winfo_ismapped():
                return
            widget_path = str(getattr(event, "widget", ""))
            if not (widget_path == scope_prefix or widget_path.startswith(scope_prefix + ".")):
                return
            first, last = canvas.yview()
            if last - first >= 1.0:
                return
            num = getattr(event, "num", None)
            delta = getattr(event, "delta", 0)
            if num == 4 or delta > 0:
                step = -3 if num == 4 else -max(1, abs(int(delta)) // 120)
            elif num == 5 or delta < 0:
                step = 3 if num == 5 else max(1, abs(int(delta)) // 120)
            else:
                return
            canvas.yview_scroll(step, "units")
        except Exception:
            pass

    bindings = []
    for seq in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
        funcid = toplevel.bind(seq, _scroll, add="+")
        bindings.append((seq, funcid))

    def _unbind():
        for seq, funcid in bindings:
            try:
                if toplevel.winfo_exists():
                    toplevel.unbind(seq, funcid)
            except Exception:
                pass

    return _unbind

def create_view_header(parent, title, on_back=None, bg="#191919", bar_bg="#1c1c1c",
                       border_bg="#323231", fg="#F0F0F0", btn_bg="#323231"):
    """Create a dark header strip with an optional 'Back to Menu' button when embedded."""
    bar = tk.Frame(parent, bg=bar_bg, highlightbackground=border_bg, highlightthickness=1)
    if on_back is not None:
        back_btn = tk.Button(
            bar,
            text="\u2190 Back to Menu",
            command=on_back,
            bg=btn_bg,
            fg=fg,
            activebackground="#444443",
            activeforeground=fg,
            relief=tk.RAISED,
            bd=2,
            highlightthickness=0,
            padx=int(RSF * 10),
            pady=int(RSF * 3),
            font=scaled_font("Segoe UI", int((RSF ** 1.2) * 10), "Semibold"),
            cursor="hand2",
        )
        back_btn.pack(side=tk.LEFT, padx=(int(RSF * 8), int(RSF * 10)), pady=int(RSF * 6))
    title_lbl = tk.Label(
        bar,
        text=title,
        bg=bar_bg,
        fg=fg,
        font=scaled_font("Segoe UI", int((RSF ** 1.2) * 12), "Semibold"),
    )
    title_lbl.pack(side=tk.LEFT, padx=int(RSF * 6), pady=int(RSF * 6))
    return bar

# Assumed taskbar height on Linux, where the work area can't be asked for
LINUX_TASKBAR_RESERVE = 48

def pick_monitor(monitors, x: int, y: int):
    """Return the `(x, y, width, height)` monitor containing the point, or the one nearest to it."""
    def _distance(monitor):
        mx, my, mw, mh = monitor
        return max(mx - x, 0, x - (mx + mw - 1)) ** 2 + max(my - y, 0, y - (my + mh - 1)) ** 2

    return min(monitors, key=_distance)


def x11_monitors(widget) -> list[tuple[int, int, int, int]]:
    """Each monitor's `(x, y, width, height)` from Xinerama; empty if it can't be asked.

    Tk on X11 only reports the size of the whole desktop, which spans every monitor.
    """
    if not sys.platform.startswith("linux"):
        return []

    import ctypes

    class _ScreenInfo(ctypes.Structure):
        _fields_ = [("screen_number", ctypes.c_int)] + [
            (name, ctypes.c_short) for name in ("x_org", "y_org", "width", "height")
        ]

    try:
        xlib = ctypes.CDLL("libX11.so.6")
        xinerama = ctypes.CDLL("libXinerama.so.1")
        xlib.XOpenDisplay.argtypes = [ctypes.c_char_p]
        xlib.XOpenDisplay.restype = ctypes.c_void_p
        xlib.XCloseDisplay.argtypes = [ctypes.c_void_p]
        xlib.XFree.argtypes = [ctypes.c_void_p]
        xinerama.XineramaQueryScreens.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_int)]
        xinerama.XineramaQueryScreens.restype = ctypes.POINTER(_ScreenInfo)

        display = xlib.XOpenDisplay(str(widget.winfo_screen()).encode())
        if not display:
            return []
        try:
            count = ctypes.c_int(0)
            screens = xinerama.XineramaQueryScreens(display, ctypes.byref(count))
            if not screens:
                return []
            found = [
                (s.x_org, s.y_org, s.width, s.height)
                for s in screens[: count.value]
                if s.width > 0 and s.height > 0
            ]
            xlib.XFree(screens)
            return found
        finally:
            xlib.XCloseDisplay(display)
    except Exception:
        return []


def get_monitor_work_area(widget=None, x=None, y=None):
    """Return (left, top, right, bottom) work-area bounds for the target monitor."""
    if sys.platform == "win32":
        try:
            import ctypes
            import ctypes.wintypes as wintypes

            class _RECT(ctypes.Structure):
                _fields_ = [
                    ("left", ctypes.c_long),
                    ("top", ctypes.c_long),
                    ("right", ctypes.c_long),
                    ("bottom", ctypes.c_long),
                ]

            class _POINT(ctypes.Structure):
                _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]

            class _MONITORINFO(ctypes.Structure):
                _fields_ = [
                    ("cbSize", wintypes.DWORD),
                    ("rcMonitor", _RECT),
                    ("rcWork", _RECT),
                    ("dwFlags", wintypes.DWORD),
                ]

            user32 = ctypes.windll.user32
            user32.MonitorFromPoint.argtypes = [_POINT, wintypes.DWORD]
            user32.MonitorFromPoint.restype = wintypes.HMONITOR
            user32.MonitorFromWindow.argtypes = [wintypes.HWND, wintypes.DWORD]
            user32.MonitorFromWindow.restype = wintypes.HMONITOR
            user32.GetMonitorInfoW.argtypes = [wintypes.HMONITOR, ctypes.POINTER(_MONITORINFO)]
            user32.GetMonitorInfoW.restype = wintypes.BOOL

            MONITOR_DEFAULTTONEAREST = 2
            hmon = None
            if x is not None and y is not None:
                hmon = user32.MonitorFromPoint(_POINT(int(x), int(y)), MONITOR_DEFAULTTONEAREST)
            elif widget is not None:
                try:
                    hwnd = int(widget.winfo_id())
                except Exception:
                    hwnd = 0
                if hwnd:
                    hmon = user32.MonitorFromWindow(hwnd, MONITOR_DEFAULTTONEAREST)
                if not hmon:
                    rx = int(widget.winfo_rootx())
                    ry = int(widget.winfo_rooty())
                    hmon = user32.MonitorFromPoint(_POINT(rx, ry), MONITOR_DEFAULTTONEAREST)
            if hmon:
                mi = _MONITORINFO()
                mi.cbSize = ctypes.sizeof(_MONITORINFO)
                if user32.GetMonitorInfoW(hmon, ctypes.byref(mi)):
                    rc = mi.rcWork
                    if rc.right > rc.left and rc.bottom > rc.top:
                        return (int(rc.left), int(rc.top), int(rc.right), int(rc.bottom))
        except Exception:
            pass

    # Tk on Linux reports every monitor as one big screen, so ask for the monitors themselves
    monitors = x11_monitors(widget) if widget is not None else []
    if monitors:
        try:
            if x is None or y is None:
                top = widget.winfo_toplevel()
                x = int(top.winfo_rootx()) + int(top.winfo_width()) // 2
                y = int(top.winfo_rooty()) + int(top.winfo_height()) // 2
            mx, my, mw, mh = pick_monitor(monitors, int(x), int(y))
            return (mx, my, mx + mw, my + mh - LINUX_TASKBAR_RESERVE)
        except Exception:
            pass

    sw, sh = 1920, 1080
    if widget is not None:
        try:
            w_sw = int(widget.winfo_screenwidth())
            w_sh = int(widget.winfo_screenheight())
            if w_sw > 1 and w_sh > 1:
                sw, sh = w_sw, w_sh
        except Exception:
            pass

    if widget is not None:
        try:
            vx = int(widget.winfo_vrootx())
            vy = int(widget.winfo_vrooty())
            vw = int(widget.winfo_vrootwidth())
            vh = int(widget.winfo_vrootheight())
            if vw > sw or vh > sh or vx != 0 or vy != 0:
                px = int(x) if x is not None else int(widget.winfo_rootx())
                py = int(y) if y is not None else int(widget.winfo_rooty())
                if vx <= px < vx + vw and vy <= py < vy + vh:
                    return (vx, vy, vx + vw, vy + vh)
        except Exception:
            pass

    return (0, 0, sw, sh)


def popup_bounds(widget, x, y):
    """(left, top, right, bottom) to keep a popup at (x, y) inside.

    On Windows Tk's screen is only the primary monitor, and monitors left of or above it have
    negative coordinates, so ask for the monitor the point is on.
    """
    if sys.platform == "win32":
        return get_monitor_work_area(widget, x=int(x), y=int(y))
    return 0, 0, int(widget.winfo_screenwidth()), int(widget.winfo_screenheight())


def place_window_safely(window, parent=None, offset_x=24, offset_y=24):
    """Position a child Toplevel window without placing it off-screen or over the taskbar."""
    try:
        window.update_idletasks()
        cur_w = window.winfo_width() if window.winfo_width() > 1 else 0
        cur_h = window.winfo_height() if window.winfo_height() > 1 else 0
        req_w = max(window.winfo_reqwidth(), cur_w, 200)
        req_h = max(window.winfo_reqheight(), cur_h, 150)
        if parent is not None and parent.winfo_exists():
            px = parent.winfo_x() + offset_x
            py = parent.winfo_y() + offset_y
            mon_l, mon_t, mon_r, mon_b = get_monitor_work_area(parent, x=px, y=py)
        else:
            mon_l, mon_t, mon_r, mon_b = get_monitor_work_area(window)
            mon_w = mon_r - mon_l
            mon_h = mon_b - mon_t
            px = mon_l + (mon_w - req_w) // 2
            py = mon_t + (mon_h - req_h) // 2
        px = max(mon_l, min(px, max(mon_l, mon_r - req_w - 20)))
        py = max(mon_t, min(py, max(mon_t, mon_b - req_h - 56)))
        window.geometry(f"+{px}+{py}")
    except Exception:
        pass

def get_default_schematics_dir():
    """Return the user's .minecraft/schematics folder if it exists, else current working directory."""
    home = os.path.expanduser("~")
    candidates = []
    if sys.platform == "win32":
        appdata = os.environ.get("APPDATA") or os.path.join(home, "AppData", "Roaming")
        mc_win = os.path.join(appdata, ".minecraft")
        candidates.extend([os.path.join(mc_win, "schematics"), mc_win])
    elif sys.platform == "darwin":
        mc_mac = os.path.join(home, "Library", "Application Support", "minecraft")
        candidates.extend([os.path.join(mc_mac, "schematics"), mc_mac])
    mc_home = os.path.join(home, ".minecraft")
    candidates.extend([os.path.join(mc_home, "schematics"), mc_home])
    for path in candidates:
        try:
            if path and os.path.isdir(path):
                return path
        except Exception:
            pass
    return os.getcwd()


def resource_path(relative_path):
    """Get absolute path to resource, works for dev (any CWD) and PyInstaller bundles."""
    bundle_dir = getattr(sys, "_MEIPASS", None)
    if bundle_dir is not None:
        return os.path.join(bundle_dir, relative_path)

    cwd_candidate = os.path.abspath(relative_path)
    if os.path.exists(cwd_candidate):
        return cwd_candidate

    repo_root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    return os.path.join(repo_root, relative_path)

FOLIAGE_COLLECTION_PREF = "foliage_collection_percent"
_foliage_collection_effic = None  # cached 0..1 value; worker processes load it from the preferences


def _clamp_fraction_from_percent(percent) -> float:
    try:
        value = float(percent)
    except (TypeError, ValueError):
        return FOLIAGE_COLLECTION_EFFIC
    if value != value:  # NaN
        return FOLIAGE_COLLECTION_EFFIC
    return max(0.0, min(100.0, value)) / 100.0


def get_foliage_collection_effic() -> float:
    """Fraction (0..1) of excess foliage that gets collected and composted into bone meal."""
    global _foliage_collection_effic
    if _foliage_collection_effic is None:
        _foliage_collection_effic = _clamp_fraction_from_percent(
            get_preference(FOLIAGE_COLLECTION_PREF, FOLIAGE_COLLECTION_EFFIC * 100.0)
        )
    return _foliage_collection_effic


def set_foliage_collection_effic(percent) -> float:
    """Set and persist the collected foliage percentage (0..100); returns the new fraction."""
    global _foliage_collection_effic
    _foliage_collection_effic = _clamp_fraction_from_percent(percent)
    save_preference(FOLIAGE_COLLECTION_PREF, round(_foliage_collection_effic * 100.0, 4))
    return _foliage_collection_effic


# Overrides the default outputs folder (used by the tests)
OUTPUTS_ROOT = None


def outputs_dir(*parts):
    """Folder for generated files: outputs/ in the repo, or beside the executable in a built app."""
    if OUTPUTS_ROOT is not None:
        root = str(OUTPUTS_ROOT)
    elif getattr(sys, "frozen", False):
        root = os.path.join(os.path.dirname(sys.executable), "outputs")
    else:
        root = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "outputs")
    path = os.path.join(root, *parts)
    try:
        os.makedirs(path, exist_ok=True)
    except OSError:
        return os.getcwd()
    return path

def set_title_and_icon(root, program_name, skip_prg_name=False):
    """Set the title and icon of the tkinter window"""
    from src import Gpu_Scoring  # not at the top: it imports modules that import this one
    research = f" {i18n.tr('Research Edition')}" if getattr(Gpu_Scoring, "RESEARCH", False) else ""
    version_string = f"Stemlight{version}{research}: "
    root.title(f"{'' if skip_prg_name else version_string}"
               f"{i18n.tr(program_name)}")
    try:
        # Try to use the .ico file
        icon_path = resource_path('src/assets/icon.ico')
        root.iconbitmap(icon_path)
    except Exception:
        # If that fails, try to use the .xbm file
        try:
            icon_path = resource_path('src/assets/icon.xbm')
            root.iconbitmap('@' + icon_path)
        except Exception:
            pass  # If that also fails, don't bother setting an icon

def open_url(url: str, parent=None):
    """Open a web page in the user's browser, showing the address if that isn't possible."""
    try:
        # Under WSL there's usually no Linux browser, so hand the address to Windows
        if sys.platform.startswith("linux") and "microsoft" in os.uname().release.lower() \
                and shutil.which("explorer.exe"):
            subprocess.Popen(["explorer.exe", url])
            return
        if webbrowser.open(url):
            return
    except (OSError, webbrowser.Error):
        pass
    from tkinter import messagebox
    messagebox.showinfo("Link", url, parent=parent)

def open_file(path):
    """Open a file with the default program for the current platform"""
    if sys.platform.startswith("win"):
        os.startfile(path)
    elif sys.platform == "darwin":
        subprocess.Popen(["open", path])
    else:
        subprocess.Popen(["xdg-open", path])

def _center_dialog_over_parent(dialog, width, height, parent=None):
    """Centre `dialog` over `parent` (or screen when `parent` is None), clamped to safe bounds."""
    sw = int(dialog.winfo_screenwidth())
    sh = int(dialog.winfo_screenheight())
    w = min(int(width), max(200, sw - 16))
    h = min(int(height), max(150, sh - 48))

    left, top, right, bottom = 0, 0, sw, sh
    use_parent = False
    if parent is not None:
        try:
            if parent.winfo_exists():
                pw = parent.winfo_width()
                ph = parent.winfo_height()
                px = parent.winfo_rootx()
                py = parent.winfo_rooty()
                if (
                    isinstance(pw, (int, float))
                    and isinstance(ph, (int, float))
                    and isinstance(px, (int, float))
                    and isinstance(py, (int, float))
                    and pw > 1
                    and ph > 1
                ):
                    x = int(px) + (int(pw) - w) // 2
                    y = int(py) + (int(ph) - h) // 2
                    use_parent = True
                    left, top, right, bottom = popup_bounds(dialog, int(px) + int(pw) // 2, int(py) + int(ph) // 2)
        except Exception:
            use_parent = False

    if not use_parent:
        x = (sw // 2) - (w // 2)
        y = (sh // 2) - (h // 2)

    x = max(left, min(x, max(left, right - w - 16)))
    y = max(top, min(y, max(top, bottom - h - 48)))
    dialog.geometry(f"{w}x{h}+{x}+{y}")


def show_custom_message(
    title,
    message,
    file_path,
    open_button_colour,
    close_button_colour,
    bg_colour,
    fg_colour,
    fg_button_colour,
    parent=None,
    extra_button_text=None,
    extra_button_command=None,
    extra_button_colour=None,
):
    """Show a custom dark-themed file export dialog with Open File, optional 3rd action, and Close."""
    def open_and_close():
        open_file(file_path)
        dialog.destroy()

    def extra_and_close():
        try:
            dialog.grab_release()
        except Exception:
            pass
        dialog.destroy()
        if extra_button_command is not None:
            extra_button_command()

    dialog = tk.Toplevel(parent) if parent is not None else tk.Toplevel()
    dialog.withdraw()
    dialog.title(title)
    set_title_and_icon(dialog, title, skip_prg_name=True)
    dialog.configure(bg=bg_colour)

    label = tk.Label(
        dialog,
        text=message,
        wraplength=380,
        bg=bg_colour,
        fg=fg_colour,
        font=("Segoe UI", 10),
        justify=tk.LEFT,
    )
    label.pack(padx=14, pady=12)

    button_frame = tk.Frame(dialog, bg=bg_colour)
    button_frame.pack(pady=(0, 12))

    open_fg = fg_button_colour if fg_button_colour is not None else "#111111"
    close_fg = fg_button_colour if fg_button_colour is not None else "#111111"

    open_button = tk.Button(
        button_frame,
        text="Open File",
        command=open_and_close,
        bg=open_button_colour,
        fg=open_fg,
        font=("Segoe UI Semibold", 10),
        relief=tk.RAISED,
        bd=2,
        highlightthickness=0,
        padx=12,
        pady=4,
        cursor="hand2",
    )
    open_button.pack(side=tk.LEFT, padx=6)

    if extra_button_text:
        extra_bg = extra_button_colour if extra_button_colour is not None else "#323231"
        if fg_button_colour is not None:
            extra_fg = fg_button_colour
        elif isinstance(extra_bg, str) and extra_bg.lower() in {
            "#323231", "#1c1c1c", "#191919", "#1f3b4d", "#123524"
        }:
            extra_fg = "#F0F0F0"
        else:
            extra_fg = "#111111"
        extra_button = tk.Button(
            button_frame,
            text=extra_button_text,
            command=extra_and_close,
            bg=extra_bg,
            fg=extra_fg,
            font=("Segoe UI Semibold", 10),
            relief=tk.RAISED,
            bd=2,
            highlightthickness=0,
            padx=12,
            pady=4,
            cursor="hand2",
        )
        extra_button.pack(side=tk.LEFT, padx=6)

    close_button = tk.Button(
        button_frame,
        text="Close",
        command=dialog.destroy,
        bg=close_button_colour,
        fg=close_fg,
        font=("Segoe UI Semibold", 10),
        relief=tk.RAISED,
        bd=2,
        highlightthickness=0,
        padx=12,
        pady=4,
        cursor="hand2",
    )
    close_button.pack(side=tk.LEFT, padx=6)

    dialog.update_idletasks()
    width = max(420, int(label.winfo_reqwidth()) + 28, int(button_frame.winfo_reqwidth()) + 28)
    height = max(180, int(label.winfo_reqheight()) + 90)
    _center_dialog_over_parent(dialog, width, height, parent=parent)

    dialog.bind("<Escape>", lambda _e: dialog.destroy(), add="+")
    if parent is not None:
        dialog.transient(parent)
    else:
        dialog.transient()
    dialog.deiconify()
    dialog.grab_set()
    dialog.wait_window(dialog)


def _render_help_card_lines(card_inner, message: str, wrap_len: int, line_gap: int = 0) -> None:
    """Render structured paragraphs, headings, bullets, and numbered lines inside the help card."""
    lines = str(message or "").splitlines()
    if not lines:
        lines = [""]

    numbered_re = re.compile(r"^\d+[.)]\s+")
    pending_gap = 0
    for raw_line in lines:
        stripped = raw_line.strip()
        if not stripped:
            pending_gap = 8
            continue

        if line_gap and card_inner.winfo_children():
            pending_gap = max(pending_gap, line_gap)
        is_bullet = stripped.startswith(("\u2022 ", "- ", "* "))
        is_numbered = bool(numbered_re.match(stripped))
        is_heading = stripped.endswith(":") and not is_bullet and not is_numbered

        if is_heading:
            lbl = tk.Label(
                card_inner,
                text=stripped,
                bg="#202020",
                fg="#00a7a3",
                font=scaled_font("Segoe UI", 10, "Semibold"),
                justify=tk.LEFT,
                anchor="nw",
                wraplength=wrap_len,
            )
            lbl.pack(fill=tk.X, pady=(pending_gap, 4))
        elif is_bullet or is_numbered:
            lbl = tk.Label(
                card_inner,
                text=stripped,
                bg="#202020",
                fg="#F0F0F0",
                font=scaled_font("Segoe UI", 10),
                justify=tk.LEFT,
                anchor="nw",
                wraplength=max(120, wrap_len - 12),
            )
            lbl.pack(fill=tk.X, padx=(12, 0), pady=(pending_gap, 3))
        else:
            lbl = tk.Label(
                card_inner,
                text=stripped,
                bg="#202020",
                fg="#F0F0F0",
                font=scaled_font("Segoe UI", 10),
                justify=tk.LEFT,
                anchor="nw",
                wraplength=wrap_len,
            )
            lbl.pack(fill=tk.X, pady=(pending_gap, 4))
        pending_gap = 0


def show_help_dialog(title, message, parent=None, width=600, one_per_line=False):
    """Display a non-flickering dark-themed modal help dialog with card layout.

    `one_per_line` widens the dialog instead of wrapping and spaces the lines apart.
    """
    # Translate whole before it's split into lines: the catalogues hold complete messages
    title, message = i18n.tr(title), i18n.tr(message)
    dialog = tk.Toplevel(parent) if parent is not None else tk.Toplevel()
    dialog.withdraw()
    dialog.title(title)
    set_title_and_icon(dialog, title, skip_prg_name=True)
    dialog.configure(bg="#191919")
    if parent is not None:
        dialog.transient(parent)
    else:
        dialog.transient()

    scale = get_ui_scale(parent if parent is not None else dialog)
    pad_x = max(16, int(round(20 * scale)))
    card_pad_x = max(12, int(round(16 * scale)))
    card_pad_y = max(10, int(round(14 * scale)))
    wrap_len = max(200, int(round((width - 72) * scale)))
    line_gap = 0
    if one_per_line:  # only wrap if a line is wider than the screen
        wrap_len = max(wrap_len, int(dialog.winfo_screenwidth()) - int(round(120 * scale)))
        line_gap = max(8, int(round(10 * scale)))

    header_bar = tk.Frame(dialog, bg="#222222")
    header_bar.pack(fill=tk.X)
    title_lbl = tk.Label(
        header_bar,
        text=title,
        bg="#222222",
        fg="#F0F0F0",
        font=scaled_font("Segoe UI", 12, "Semibold"),
        anchor="w",
    )
    title_lbl.pack(
        fill=tk.X,
        padx=pad_x,
        pady=(max(10, int(round(12 * scale))), max(8, int(round(10 * scale)))),
    )

    accent_strip = tk.Frame(dialog, bg="#008989", height=2)
    accent_strip.pack(fill=tk.X)
    try:
        accent_strip.pack_propagate(False)
    except Exception:
        pass

    body = tk.Frame(dialog, bg="#191919")
    body.pack(
        fill=tk.BOTH,
        expand=True,
        padx=pad_x,
        pady=(max(12, int(round(14 * scale))), max(8, int(round(10 * scale)))),
    )

    card = tk.Frame(
        body,
        bg="#202020",
        highlightbackground="#323231",
        highlightthickness=1,
    )
    card.pack(fill=tk.BOTH, expand=True)

    card_inner = tk.Frame(card, bg="#202020")
    card_inner.pack(fill=tk.BOTH, expand=True, padx=card_pad_x, pady=card_pad_y)
    _render_help_card_lines(card_inner, message, wrap_len, line_gap)

    button_frame = tk.Frame(dialog, bg="#191919")
    button_frame.pack(fill=tk.X, padx=pad_x, pady=(0, max(12, int(round(14 * scale)))))

    close_button = tk.Button(
        button_frame,
        text="Close",
        command=dialog.destroy,
        bg="#323231",
        fg="#F0F0F0",
        activebackground="#444443",
        activeforeground="#F0F0F0",
        font=scaled_font("Segoe UI", 10, "Semibold"),
        relief=tk.RAISED,
        bd=2,
        highlightthickness=0,
        padx=16,
        pady=4,
        cursor="hand2",
    )
    close_button.pack(side=tk.RIGHT)

    dialog.update_idletasks()
    dialog_w = max(int(round(width * scale)), int(dialog.winfo_reqwidth()))
    dialog_h = max(200, int(dialog.winfo_reqheight()))
    _center_dialog_over_parent(dialog, dialog_w, dialog_h, parent=parent)

    dialog.bind("<Escape>", lambda _e: dialog.destroy(), add="+")
    dialog.resizable(False, False)

    # Reveal and raise before grabbing focus so menu dismissal never pushes dialog behind parent.
    dialog.deiconify()
    dialog.lift()
    # Only Windows needs this. On Linux the transient hint keeps the dialog above its parent, and
    # flipping "topmost" makes some window managers restack it under the pointer.
    if sys.platform.startswith("win"):
        try:
            dialog.attributes("-topmost", True)
            dialog.after(
                80,
                lambda: dialog.winfo_exists() and dialog.attributes("-topmost", False),
            )
        except Exception:
            pass
    dialog.grab_set()
    try:
        close_button.focus_force()
    except Exception:
        try:
            close_button.focus_set()
        except Exception:
            pass
    dialog.wait_window(dialog)
    return dialog

def export_custom_heatmaps(p: Dimensions, des_fungi_grid, output_path: str = r"weighted_fungi_heatmap.xlsx"):
    """
    Export the custom nether tree heatmap data, generated\n 
    from the dispenser placements, to an Excel file.
    Params:
    - p: Dimensions object containing the dimensions of the platform
    - des_fungi_grid: 2D array of the des fungi grid
    """
    try:
        outSheet = []
        outWorkbook = xlsxwriter.Workbook(output_path)
        start_time = time.time()
        
        from src.backend import compute_custom_heatmap_grids

        hf = Dimensions(
            NT_MAX_RAD + p.length + NT_MAX_RAD,
            NT_MAX_RAD + p.width + NT_MAX_RAD
        )
        hf_grids = compute_custom_heatmap_grids(p.length, p.width, des_fungi_grid)

        # Write data to Excel file for each block type
        y_range, z_range, x_range = range(NT_MAX_HT), range(hf.width), range(hf.length)
        for b, block_type in enumerate(BLOCK_TYPES):   # 0 = stems, 1 = shrooms, 2 = vrm0/warts
            outSheet.append(outWorkbook.add_worksheet(block_type))
            for y, z, x in itertools.product(y_range, z_range, x_range):
                col = z + (hf.width * x)
                row = NT_MAX_HT - 1 - y
                heatmap_data_point = hf_grids[b][x][z][y]
                outSheet[b].write(row, col, heatmap_data_point)
                        
        end_time = time.time()
        elapsed_time = end_time - start_time
        print(f"Heatmap data calculated and output to excel file in {elapsed_time} seconds")
        outWorkbook.close()
        return 0
    except Exception as e:
        print(f"Error occurred whilst exporting heatmaps: {e}")
        return e

TRUNK_COL = NT_MAX_RAD * (NT_MAX_WD + 1)  # X = Z = 3, as col = X + NT_MAX_WD * Z
VRM_SHEETS = {"minecraft:red_concrete": WARTS_SHEET_IDX, "minecraft:blue_concrete": WARTS_SHEET_IDX + 1,
              "minecraft:cyan_concrete": WARTS_SHEET_IDX + 2, "minecraft:light_blue_concrete": WARTS_SHEET_IDX + 3}


def _chance_maps():
    """Each heatmap sheet as an array. Stem chances are whole 120ths (see TRUNK_DIST) but stored rounded to 5 places."""
    maps = np.array(heatmap_loader.heatmap_array, dtype=float)
    maps[STEMS_SHEET_IDX] = np.round(maps[STEMS_SHEET_IDX] * 120) / 120
    return maps


def hourly_drop_maps(growth_chance, disp_period, trunk_period, hat_period):
    """Long run hourly output of one fungus spot, for periods in whole game ticks.

    `growth_chance` is the chance that one firing grows the fungus into a tree.

    Assumptions:
    - all three clocks start together
    - on a shared tick, harvesting happens before the dispensers fire
    - at most one tree grows between two trunk harvests, as its layer 1 stem occupies the nylium
    - the trunk harvest clears the centre column (stems and the wart on top); the hat harvest clears
      every other position, which holds one block however many trees try to fill it before then

    Returns (trees per hour, drops per hour harvested from each position), the latter an array shaped
    like the heatmaps: [sheet, row, col].
    """
    cycle = math.lcm(disp_period, trunk_period, hat_period)
    tree_chances = {}  # per hat interval with a firing: {trunk window: chance}
    window = no_tree_yet = None
    for fire in range(0, cycle, disp_period):
        if fire // trunk_period != window:
            window, no_tree_yet = fire // trunk_period, 1.0
        by_window = tree_chances.setdefault(fire // hat_period, {})
        by_window[window] = by_window.get(window, 0.0) + no_tree_yet * growth_chance
        no_tree_yet *= 1.0 - growth_chance
    # the clocks repeat every `cycle`, so one cycle gives the long run rates
    per_hr = TICKS_PER_HR / cycle
    trees = per_hr * math.fsum(c for by_window in tree_chances.values() for c in by_window.values())
    chances = _chance_maps()
    # a hat position is empty at harvest only if every trunk window's tree missed it. Windows with the same
    # chance are raised to a power and equal intervals done once, as an interval can span thousands of windows
    intervals = Counter(frozenset(Counter(by_window.values()).items()) for by_window in tree_chances.values())
    hat = per_hr * sum(count * (1 - np.prod([(1 - chances * c) ** k for c, k in window_chances], axis=0))
                       for window_chances, count in intervals.items())
    return trees, np.where(np.arange(chances.shape[-1]) == TRUNK_COL, trees * chances, hat)

NYLIUM_BLOCKS = {"minecraft:crimson_nylium", "minecraft:warped_nylium"}


def _read_region_block_id(reg, x: int, y: int, z: int) -> str:
    """Return block ID at (x, y, z) across litemapy versions and mock regions."""
    try:
        blk = reg[x, y, z]
        bid = getattr(blk, "id", None) or getattr(blk, "blockid", None)
        if bid:
            return str(bid)
    except Exception:
        pass
    blk = reg.getblock(x, y, z)
    return str(getattr(blk, "id", None) or getattr(blk, "blockid", ""))


def _validate_and_load_encoding_grid(path: str) -> list[tuple[int, int, int, int, int, str]]:
    """Validate an encoded 7x27x7 or 7x28x7 (center-nylium-base) NTF schematic and extract encoding blocks."""
    if not path:
        return []
    schem = Schematic.load(path)
    regions = list(getattr(schem, "regions", {}).values())
    if not regions:
        raise ValueError("Invalid schematic: no regions found in the .litematic file.")
    reg = regions[0]

    Xrange = list(reg.xrange())
    Yrange = list(reg.yrange())
    Zrange = list(reg.zrange())
    if not Xrange or not Yrange or not Zrange:
        raise ValueError("Invalid schematic: empty region bounds.")

    x_len, y_len, z_len = len(Xrange), len(Yrange), len(Zrange)
    if x_len != NT_MAX_WD or z_len != NT_MAX_WD or y_len not in (NT_MAX_HT, NT_MAX_HT + 1):
        raise ValueError(
            f"Invalid schematic dimensions {x_len}x{y_len}x{z_len} (X x Y x Z): "
            f"expected {NT_MAX_WD}x{NT_MAX_HT}x{NT_MAX_WD} (above nylium) or "
            f"{NT_MAX_WD}x{NT_MAX_HT + 1}x{NT_MAX_WD} (including center nylium at base)."
        )

    min_x, min_y, min_z = min(Xrange), min(Yrange), min(Zrange)
    has_base_nylium_layer = y_len == NT_MAX_HT + 1
    if has_base_nylium_layer:
        center_bid = _read_region_block_id(reg, min_x + NT_MAX_RAD, min_y, min_z + NT_MAX_RAD)
        if center_bid not in NYLIUM_BLOCKS:
            raise ValueError(
                "Invalid 7x28x7 schematic: missing Crimson or Warped Nylium at center base position (3, 0, 3)."
            )

    encoded_blocks: list[tuple[int, int, int, int, int, str]] = []
    for y in Yrange:
        Y_raw = y - min_y
        if has_base_nylium_layer:
            if Y_raw == 0:
                continue
            Y = Y_raw - 1
        else:
            Y = Y_raw
        row = NT_MAX_HT - 1 - Y
        for x in Xrange:
            X = x - min_x
            for z in Zrange:
                Z = z - min_z
                bid = _read_region_block_id(reg, x, y, z)
                if bid in NYLIUM_BLOCKS:
                    raise ValueError(
                        "Invalid schematic: unexpected Nylium inside the 7x27x7 concrete encoding volume "
                        "(check bottom Y alignment)."
                    )
                if bid in VALID_ENCODING_BLOCKS:
                    col = X + (NT_MAX_WD * Z)
                    encoded_blocks.append((X, Y, Z, row, col, bid))

    if not encoded_blocks:
        raise ValueError(
            "Invalid schematic: missing encoded concrete blocks "
            "(red, blue, cyan, or light blue concrete) in the 7x27x7 encoding volume."
        )
    return encoded_blocks


def schem_layout_to_rates_data(path, drop_maps=None, layer2_dispenser=False):
    """Decode a 7x27x7 or 7x28x7 (XYZ) encoded layout .litematic and total its stems, shroomlights and wart
    blocks from `drop_maps` (see hourly_drop_maps; per tree if omitted), then each as a share of harvesting
    every position (warts against VRM 0, so VRM layouts can exceed 100%). A layer 2 dispenser takes the
    place of the stem above the fungus."""
    if not path:
        return 0, 0, 0, 0, 0, 0
    maps = _chance_maps() if drop_maps is None else drop_maps
    totals = ([], [], [])
    for _X, Y, _Z, row, col, blockid in _validate_and_load_encoding_grid(path):
        if layer2_dispenser and col == TRUNK_COL and Y == 1:
            continue
        for total, sheet in zip(totals, (STEMS_SHEET_IDX, SHROOMS_SHEET_IDX, VRM_SHEETS[blockid])):
            total.append(maps[sheet, row, col])
    sums = [math.fsum(total) for total in totals]
    # Against the heatmaps' own totals: they're rounded, so AVG_SHROOMS and AVG_WARTS would put a full layout
    # slightly over or under 100%
    fulls = [math.fsum(maps[sheet].flat) for sheet in (STEMS_SHEET_IDX, SHROOMS_SHEET_IDX, WARTS_SHEET_IDX)]
    return (*sums, *(part / full if full else 0.0 for part, full in zip(sums, fulls)))

def get_cell_value(sheet_name: int, row_number: int, column_number: int) -> float:
    """
    Return the value of the cell at the given row and column in the given sheet.
    """
    return heatmap_loader.heatmap_array[sheet_name][row_number][column_number]

def schem_layout_to_efficiency_and_vrms(path: str | None) -> PlayerfulCoreOutput:
    """
    A helper function that takes an input of a 7x27x7 or 7x28x7 (XYZ) schematic in the .litematic format, representing the blocks a
    given nether tree farm layout harvests per cycle, and decodes the 3D data inside that file to compare it to
    pre-calculated heatmaps in a python array to work out the average stems, shroomlights and wart blocks harvested per
    cycle for that nether tree farm layout.
    For more info on how this & the heatmaps were made visit the huge fungi huggers discord: https://discord.gg/EKKkyfcPPV

    The efficiencies are fractions of what a layout harvesting every position without VRM gets, so only wart
    blocks can go above 1 (VRM positions yield more than that). All values are returned unrounded.
    """
    start_time = time.time()
    out = PlayerfulCoreOutput(0, 0, 0, 0, 0, 0, 0, 0, 0, 0)
    if not path:
        return out

    encoded_blocks = _validate_and_load_encoding_grid(path)
    stem_values, shroom_values, wart_values = [], [], []
    for _X, _Y, _Z, row, col, blockid in encoded_blocks:
        if blockid == "minecraft:red_concrete":  # vrm 0
            vrm = 2
            if get_cell_value(vrm, row, col) > 0:
                out.vrm0s += 1
        elif blockid == "minecraft:blue_concrete":  # vrm 1
            vrm = 3
            if get_cell_value(vrm, row, col) > 0:
                out.vrm1s += 1
        elif blockid == "minecraft:cyan_concrete":  # vrm 2
            vrm = 4
            if get_cell_value(vrm, row, col) > 0:
                out.vrm2s += 1
        elif blockid == "minecraft:light_blue_concrete":  # vrm 3
            vrm = 5
            if get_cell_value(vrm, row, col) > 0:
                out.vrm3s += 1
        else:
            continue
        stem_values.append(get_cell_value(STEMS_SHEET_IDX, row, col))
        shroom_values.append(get_cell_value(SHROOMS_SHEET_IDX, row, col))
        wart_values.append(get_cell_value(vrm, row, col))

    # calculating average stem, shroomlight and wart block values
    # Stem chances are whole 120ths (see TRUNK_DIST) but the heatmap stores them rounded to 5 places,
    # so recover the real values, which add up to exactly AVG_STEMS
    out.avg_stems = sum(round(float(value) * 120) for value in stem_values) / 120  # exact 120ths
    # fsum doesn't depend on the order of the blocks, so a full layout matches the maximum exactly
    out.avg_shrooms = math.fsum(shroom_values)
    out.avg_warts = math.fsum(wart_values)

    # The shroomlight and wart block heatmaps are rounded too, so compare them against their own totals
    # rather than AVG_SHROOMS and AVG_WARTS, which would put a full layout slightly over or under 100%
    out.stems_effic = out.avg_stems / AVG_STEMS
    out.shrooms_effic = out.avg_shrooms / math.fsum(heatmap_loader.heatmap_array[SHROOMS_SHEET_IDX].flat)
    out.wb_per_fungus = out.avg_warts / math.fsum(heatmap_loader.heatmap_array[WARTS_SHEET_IDX].flat)
    # wart blocks max doesn't take into account vrm and the actual max warts including VRM is around 82 but that's infeasible in reality

    print(f"Elapsed time: {time.time() - start_time} seconds")
    return out

def create_dispenser_distribution(size):
    """Create the dispenser distribution matrix for foliage generated after bone-mealing nylium.
    \n Note that the matrix is padded with 0's surrounding the centred distribution for sizes > 5"""
    # Selection probabilities for blocks offset around a centred dispenser on a 5x5 grid of nylium
    sp = [
        0.10577931226910778, 0.20149313967509574,
        0.28798973593014715, 0.3660553272880777,
        0.4997510328685407, 0.6535605838853813
    ]
    
    dist_5x5 = np.array([
        [sp[0], sp[1], sp[2], sp[1], sp[0]],
        [sp[1], sp[3], sp[4], sp[3], sp[1]],
        [sp[2], sp[4], sp[5], sp[4], sp[2]],
        [sp[1], sp[3], sp[4], sp[3], sp[1]],
        [sp[0], sp[1], sp[2], sp[1], sp[0]],
    ])
    
    padded_dist = np.zeros((size, size))
    # Find the start indices for centering the 5x5 matrix within the SIZE x SIZE matrix
    offset = (size - 5) // 2
    # Insert the 5x5 matrix into the SIZE x SIZE matrix
    padded_dist[offset:offset+5, offset:offset+5] = dist_5x5
    
    return padded_dist


_ui_reload_handler = None


def set_ui_reload_handler(handler) -> None:
    """Register the main window's "rebuild with the new font/language" callback (or None)."""
    global _ui_reload_handler
    _ui_reload_handler = handler


_tool_windows = []  # tools opened in their own window


def _ui_settings():
    return i18n.get_language(), get_font_size_preset()


def track_tool_window(window, view, mount, **mount_kwargs) -> None:
    """Remember a separate tool window so a new language or font size can rebuild it."""
    if isinstance(window, tk.Misc):
        _tool_windows.append(
            {"window": window, "view": view, "mount": mount, "kwargs": mount_kwargs, "built": _ui_settings()}
        )


def _tool_window_alive(window) -> bool:
    try:
        return bool(window.winfo_exists())
    except tk.TclError:  # the whole app is gone
        return False


def _reload_tool_window(entry) -> None:
    """Mount the tool again in the same window, keeping its state."""
    entry["pending"] = False
    window, view = entry["window"], entry["view"]
    if not _tool_window_alive(window):
        return
    language, font_size = _ui_settings()
    built_language, built_font_size = entry["built"]
    # a view with "live_fonts" rescales its own fonts, so only a language change rebuilds it
    if language == built_language and (font_size == built_font_size or view.get("live_fonts")):
        return
    entry["built"] = (language, font_size)
    get_state, keep_windows = view.get("get_state"), view.get("keep_windows")
    state = get_state() if get_state else None
    restore_windows = keep_windows() if keep_windows else None
    view["cleanup"]()
    for child in window.winfo_children():
        child.destroy()
    window._active_click_menu_bar = None
    new_view = entry["mount"](window, host_window=window, saved_state=state, **entry["kwargs"])
    view.clear()  # the window's close handler holds this same dict
    view.update(new_view)
    swap_window_menu(window, view.get("menu"))
    set_title_and_icon(window, view["title"])
    size = grow_to_fit(window, int(window.winfo_screenwidth() * 0.92), int(window.winfo_screenheight() * 0.90))
    if size:
        window.geometry(f"{size[0]}x{size[1]}")
    if restore_windows:
        restore_windows(view)


def request_ui_reload(source=None) -> bool:
    """Apply a font or language change live. False if the window holding `source` isn't rebuilt."""
    applied = bool(_ui_reload_handler(source)) if _ui_reload_handler is not None else False
    _tool_windows[:] = [entry for entry in _tool_windows if _tool_window_alive(entry["window"])]
    for entry in _tool_windows:
        if not entry.get("pending"):  # after_idle: the menu that asked is about to be replaced
            entry["pending"] = True
            entry["window"].after_idle(_reload_tool_window, entry)
    if isinstance(source, ClickMenuBar):
        source = source.frame
    if isinstance(source, tk.Misc):
        top = str(source.winfo_toplevel())
        applied = applied or any(str(entry["window"]) == top for entry in _tool_windows)
    return applied


def windows_side_buttons(window):
    """(back, forward) mouse button state on Windows, only while `window` has focus."""
    try:
        from ctypes import windll

        user32 = windll.user32
        if user32.GetForegroundWindow() != user32.GetAncestor(window.winfo_id(), 2):
            return False, False
        # VK_XBUTTON1 / VK_XBUTTON2
        return tuple(bool(user32.GetAsyncKeyState(key) & 0x8000) for key in (0x05, 0x06))
    except (ImportError, AttributeError, OSError, tk.TclError):
        return False, False


def grow_to_fit(window, max_w: int, max_h: int):
    """New (width, height) if the window's content doesn't fit it (large fonts, long translations)."""
    window.update_idletasks()
    cur_w, cur_h = int(window.winfo_width()), int(window.winfo_height())
    new_w = max(cur_w, min(int(window.winfo_reqwidth()), max_w))
    new_h = max(cur_h, min(int(window.winfo_reqheight()), max_h))
    return (new_w, new_h) if (new_w, new_h) != (cur_w, cur_h) else None


def add_gpu_setting(menu, on_change=None):
    """The "Use NVIDIA GPU" tick box for a Config menu, greyed out outside the research version.

    Returns a function that brings the tick up to date, for the menu's postcommand.
    """
    from src import Gpu_Scoring  # not at the top: it imports modules that import this one

    research = bool(Gpu_Scoring.RESEARCH)
    try:
        var = tk.BooleanVar(value=research and Gpu_Scoring.gpu_preferred())
    except Exception:  # headless / stubbed toolkits: the setting is optional chrome
        return lambda: None

    def _changed():
        save_preference("use_gpu", bool(var.get()))
        if on_change is not None:
            on_change()

    menu.add_checkbutton(
        label="Use NVIDIA GPU" if research else "Use NVIDIA GPU (needs the Research Edition)",
        variable=var, command=_changed, state=tk.NORMAL if research else tk.DISABLED,
    )
    return lambda: var.set(research and Gpu_Scoring.gpu_preferred())


def add_global_config_menu(toolbar, menu_parent, menu_font):
    """Add a Config cascade (Font Size + Language) to a tool window's menu bar.

    Both settings are global preferences shared with the main menu and the Playerless tool.
    A change rebuilds the main window and every separate tool window (see `request_ui_reload`).
    """
    from tkinter import messagebox

    try:
        font_var = tk.StringVar(master=menu_parent, value=get_font_size_preset().capitalize())
        lang_var = tk.StringVar(master=menu_parent, value=i18n.get_language())
    except Exception:  # headless / stubbed toolkits: the Config menu is optional chrome
        return None

    config_menu = tk.Menu(menu_parent, tearoff=0, font=menu_font)
    toolbar.add_cascade(label="Config", menu=config_menu)

    font_menu = tk.Menu(config_menu, tearoff=0, font=menu_font)
    config_menu.add_cascade(label="Font Size", menu=font_menu)

    def _notify(msg):
        try:
            messagebox.showinfo("Config", msg)
        except Exception:
            pass

    def _on_font(preset):
        if preset.lower() == get_font_size_preset():
            return
        set_font_size_preset(preset.lower(), persist=True)
        font_var.set(preset)
        if request_ui_reload(menu_parent):
            return
        _notify("Font size updated. Reopen this tool (or restart Stemlight) to apply it to open windows.")

    for preset in ("Small", "Medium", "Large"):
        font_menu.add_radiobutton(
            label=preset, variable=font_var, value=preset, command=lambda p=preset: _on_font(p)
        )

    language_menu = tk.Menu(config_menu, tearoff=0, font=menu_font)
    add_language_cascade(config_menu, language_menu)

    def _on_language(code):
        if i18n.normalise_language(code) == i18n.get_language():
            return
        i18n.set_language(code, persist=True)
        lang_var.set(i18n.get_language())
        if request_ui_reload(menu_parent):
            return
        try:
            prompt_language_restart(menu_parent)
        except Exception:
            pass

    for code, name in i18n.LANGUAGES.items():
        language_menu.add_radiobutton(
            label=name, variable=lang_var, value=code, command=lambda c=code: _on_language(c)
        )
    return config_menu


LANGUAGE_UPDATED_MESSAGE = "Language updated. Restart Stemlight to apply it to windows that are already open."


def _globe_icon(master):
    """Small globe image for the Language menu entry (drawn, as many systems lack a globe emoji font)."""
    if not isinstance(master, tk.Misc):
        return None
    try:
        from PIL import Image, ImageDraw, ImageTk

        size = max(14, int(round(15 * get_font_scale_factor())))
        big = size * 4
        image = Image.new("RGBA", (big, big), (0, 0, 0, 0))
        draw = ImageDraw.Draw(image)
        line, colour = 5, (64, 190, 190, 255)
        edge, mid = 3, big // 2
        draw.ellipse((edge, edge, big - edge, big - edge), outline=colour, width=line)
        draw.ellipse((big * 0.30, edge, big * 0.70, big - edge), outline=colour, width=line)
        draw.line((edge, mid, big - edge, mid), fill=colour, width=line)
        for y in (big * 0.27, big * 0.73):
            draw.line((big * 0.12, y, big * 0.88, y), fill=colour, width=line)
        return ImageTk.PhotoImage(image.resize((size, size), Image.LANCZOS), master=master)
    except Exception:
        return None


def add_language_cascade(config_menu, language_menu):
    """Add the Language submenu to a Config menu, with a globe icon beside its label."""
    icon = _globe_icon(language_menu)
    if icon is None:
        config_menu.add_cascade(label="Language", menu=language_menu)
        return
    language_menu._globe_icon = icon  # keep a reference so Tk doesn't drop the image
    config_menu.add_cascade(label="Language", menu=language_menu, image=icon, compound="right")


def restart_app(parent):
    """Start a fresh copy of Stemlight and close this one. Returns False if it was not restarted."""
    from tkinter import messagebox
    from src.Optimiser_Manager import get_optimiser_manager

    if get_optimiser_manager().is_running() and not messagebox.askyesno(
        "Restart", "An optimisation is still running. Restart anyway and cancel it?", parent=parent
    ):
        return False
    frozen = getattr(sys, "frozen", False)
    command = [sys.executable] + (sys.argv[1:] if frozen else sys.orig_argv[1:])
    env = dict(os.environ)
    if frozen:
        env["PYINSTALLER_RESET_ENVIRONMENT"] = "1"
    try:
        subprocess.Popen(command, env=env)
    except OSError as err:
        messagebox.showerror("Restart", f"Could not restart Stemlight:\n{err}", parent=parent)
        return False
    root = parent._root()
    close_handler = root.protocol("WM_DELETE_WINDOW")
    if close_handler:
        root.tk.call(close_handler)  # same clean-up as closing the window by hand
    else:
        root.destroy()
    return True


def prompt_language_restart(parent):
    """Tell the user a restart is needed, offering OK or Restart Now."""
    from tkinter import messagebox

    parent = getattr(parent, "frame", parent)  # some tools pass their ClickMenuBar
    if not isinstance(parent, tk.Misc):
        messagebox.showinfo("Language", LANGUAGE_UPDATED_MESSAGE)
        return
    parent = parent.winfo_toplevel()
    dialog = tk.Toplevel(parent)
    dialog.withdraw()
    set_title_and_icon(dialog, "Language", skip_prg_name=True)
    dialog.title("Language")
    dialog.configure(bg="#1c1c1c")
    dialog.resizable(False, False)
    tk.Label(
        dialog, text=LANGUAGE_UPDATED_MESSAGE, wraplength=380, justify=tk.LEFT,
        bg="#1c1c1c", fg="#F0F0F0", font=scaled_font("Segoe UI", 10),
    ).pack(padx=18, pady=(16, 12))
    buttons = tk.Frame(dialog, bg="#1c1c1c")
    buttons.pack(pady=(0, 14))
    choice = {"restart": False}

    def _restart():
        choice["restart"] = True
        dialog.destroy()

    for text, command, bg in (("OK", dialog.destroy, "#C9C9C9"), ("Restart Now", _restart, "#40BEBE")):
        tk.Button(
            buttons, text=text, command=command, bg=bg, fg="#111111",
            font=scaled_font("Segoe UI Semibold", 10), padx=14, pady=4, cursor="hand2",
        ).pack(side=tk.LEFT, padx=6)
    dialog.bind("<Escape>", lambda _e: dialog.destroy(), add="+")
    dialog.update_idletasks()
    _center_dialog_over_parent(dialog, dialog.winfo_reqwidth(), dialog.winfo_reqheight(), parent=parent)
    dialog.transient(parent)
    dialog.deiconify()
    try:
        dialog.grab_set()
    except tk.TclError:
        pass
    parent.wait_window(dialog)
    if choice["restart"]:
        restart_app(parent)


# Apply the persisted UI language and make Tk widgets translate their text transparently.
from src.assets import i18n  # noqa: E402

i18n.init_from_preferences()
i18n.install_tk_hooks()
