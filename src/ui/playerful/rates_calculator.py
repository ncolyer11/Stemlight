"""A program that calculates the rates of a nether tree farm \nfrom basic info or an encoded ntf layout schematic file"""

import math
import os
import sys
import tkinter as tk
from tkinter import filedialog, messagebox
from urllib.parse import unquote, urlparse

from src.core import constants as const
from src.model import vrm
from src.ui.common import colours as col, helpers
from src.ui.layer_preview import LayerPreview, load_layers
from src.ui.common.helpers import (
    ToolTip,
    create_view_header,
    get_ui_scale,
    place_window_safely,
    set_title_and_icon,
    swap_window_menu,
)
from src.core.settings import (
    get_default_schematics_dir,
    get_preference,
    save_preference,
    subscribe_preference_changes,
    unsubscribe_preference_changes,
)
from src.model.vrm import schem_layout_to_rates_data


MAX_TRUNK_LAYER = 26


def _saved_dp(default):
    """The shared Decimal Places preference, or *default* if it is missing or not a number."""
    try:
        return max(1, min(5, int(get_preference("decimal_places", default))))
    except (TypeError, ValueError):
        return default


def _as_bool(value) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return bool(value)
    return str(value).strip().lower() in const.YES_OPTIONS


def clamp_layer_value(value, min_layer: int = 1, max_layer: int = MAX_TRUNK_LAYER) -> int:
    """Clamp an integer layer value to [min_layer, max_layer]."""
    return max(min_layer, min(max_layer, int(value)))


def step_layer_var(
    var,
    delta: int,
    min_layer: int = 1,
    max_layer: int = MAX_TRUNK_LAYER,
) -> int:
    """Adjust a layer StringVar by `delta` and clamp the result to [min_layer, max_layer]."""
    try:
        current = int(str(var.get()).strip())
    except (TypeError, ValueError):
        target = min_layer
    else:
        target = clamp_layer_value(current + delta, min_layer, max_layer)
    var.set(str(target))
    return target


def _strip_wrapping_delimiters(text: str) -> str:
    s = text.strip()
    while len(s) >= 2 and (
        (s[0] == "{" and s[-1] == "}")
        or (s[0] == '"' and s[-1] == '"')
        or (s[0] == "'" and s[-1] == "'")
    ):
        s = s[1:-1].strip()
    return s


def _normalise_dropped_path(raw: str) -> str:
    s = _strip_wrapping_delimiters(str(raw))
    if not s:
        return ""
    if s.lower().startswith("file://"):
        parsed = urlparse(s)
        path = unquote(parsed.path or "")
        if parsed.netloc and parsed.netloc.lower() != "localhost":
            path = f"//{parsed.netloc}{path}"
        elif len(path) >= 3 and path[0] == "/" and path[2] == ":":
            path = path[1:]
        s = path
    return s.strip()


def _parse_dropped_paths(paths) -> list[str]:
    """Parse dropped file paths from OS/Tcl strings or sequences into clean path strings."""
    if paths is None:
        return []
    if isinstance(paths, str):
        tokens = []
        i = 0
        n = len(paths)
        while i < n:
            while i < n and paths[i].isspace():
                i += 1
            if i >= n:
                break
            ch = paths[i]
            if ch == "{":
                depth = 1
                j = i + 1
                while j < n and depth > 0:
                    if paths[j] == "{":
                        depth += 1
                    elif paths[j] == "}":
                        depth -= 1
                    j += 1
                tokens.append(paths[i:j])
                i = j
            elif ch in ('"', "'"):
                quote = ch
                j = i + 1
                while j < n and paths[j] != quote:
                    j += 1
                if j < n:
                    j += 1
                tokens.append(paths[i:j])
                i = j
            else:
                j = i
                while j < n and not paths[j].isspace():
                    j += 1
                tokens.append(paths[i:j])
                i = j
        raw_items = tokens
    else:
        raw_items = list(paths)

    cleaned = []
    for item in raw_items:
        norm = _normalise_dropped_path(item)
        if norm:
            cleaned.append(norm)
    return cleaned


def _pick_litematic_path(cleaned_paths: list[str]) -> str | None:
    """Return the first .litematic/.litematica path from `cleaned_paths`, or None."""
    for path in cleaned_paths:
        if path.lower().endswith((".litematic", ".litematica")):
            return path
    return None


def _attach_tkdnd(widgets, on_drop_paths):
    """Register `widgets` with optional tkinterdnd2 DND_FILES if installed and active."""
    try:
        from tkinterdnd2 import DND_FILES
    except Exception:
        return
    for widget in widgets:
        try:
            if hasattr(widget, "drop_target_register") and hasattr(widget, "dnd_bind"):
                widget.drop_target_register(DND_FILES)
                widget.dnd_bind(
                    "<<Drop>>",
                    lambda event: (on_drop_paths(getattr(event, "data", "")), "break")[1],
                )
        except Exception:
            pass


def _attach_win32_drop_hook(widget, on_drop_paths, is_alive_fn):
    """Attach a 64-bit-safe Win32 WM_DROPFILES hook to `widget`; return a cleanup callable."""
    if sys.platform != "win32":
        return lambda: None

    try:
        import ctypes
        from ctypes import wintypes

        hwnd_raw = widget.winfo_id()
        if not isinstance(hwnd_raw, int) or hwnd_raw <= 0:
            return lambda: None
        hwnd = wintypes.HWND(hwnd_raw)

        user32 = ctypes.windll.user32
        shell32 = ctypes.windll.shell32

        long_ptr_t = ctypes.c_ssize_t
        wparam_t = ctypes.c_size_t
        lparam_t = ctypes.c_ssize_t
        wndproc_t = ctypes.WINFUNCTYPE(long_ptr_t, wintypes.HWND, wintypes.UINT, wparam_t, lparam_t)

        get_wnd_long = getattr(user32, "GetWindowLongPtrW", user32.GetWindowLongW)
        set_wnd_long = getattr(user32, "SetWindowLongPtrW", user32.SetWindowLongW)
        call_wnd_proc = user32.CallWindowProcW

        get_wnd_long.argtypes = [wintypes.HWND, ctypes.c_int]
        get_wnd_long.restype = long_ptr_t
        set_wnd_long.argtypes = [wintypes.HWND, ctypes.c_int, long_ptr_t]
        set_wnd_long.restype = long_ptr_t
        call_wnd_proc.argtypes = [long_ptr_t, wintypes.HWND, wintypes.UINT, wparam_t, lparam_t]
        call_wnd_proc.restype = long_ptr_t

        shell32.DragAcceptFiles.argtypes = [wintypes.HWND, wintypes.BOOL]
        shell32.DragAcceptFiles.restype = None
        shell32.DragQueryFileW.argtypes = [wintypes.HANDLE, wintypes.UINT, wintypes.LPWSTR, wintypes.UINT]
        shell32.DragQueryFileW.restype = wintypes.UINT
        shell32.DragFinish.argtypes = [wintypes.HANDLE]
        shell32.DragFinish.restype = None

        GWLP_WNDPROC = -4
        WM_DROPFILES = 0x0233

        old_wndproc = get_wnd_long(hwnd, GWLP_WNDPROC)
        if not old_wndproc:
            return lambda: None

        state = {"restored": False, "wndproc_ref": None}

        def _wndproc(cb_hwnd, msg, wparam, lparam):
            if msg == WM_DROPFILES:
                hdrop = wintypes.HANDLE(wparam)
                dropped = []
                try:
                    count = shell32.DragQueryFileW(hdrop, 0xFFFFFFFF, None, 0)
                    for idx in range(count):
                        length = shell32.DragQueryFileW(hdrop, idx, None, 0)
                        if length > 0:
                            buf = ctypes.create_unicode_buffer(length + 1)
                            shell32.DragQueryFileW(hdrop, idx, buf, length + 1)
                            dropped.append(buf.value)
                finally:
                    shell32.DragFinish(hdrop)
                if dropped and is_alive_fn():
                    try:
                        widget.after(0, lambda p=dropped: on_drop_paths(p))
                    except Exception:
                        pass
                return 0
            return call_wnd_proc(old_wndproc, cb_hwnd, msg, wparam, lparam)

        cb = wndproc_t(_wndproc)
        state["wndproc_ref"] = cb
        cb_addr = ctypes.cast(cb, ctypes.c_void_p).value
        set_wnd_long(hwnd, GWLP_WNDPROC, long_ptr_t(cb_addr))
        shell32.DragAcceptFiles(hwnd, True)

        def _restore():
            if state["restored"]:
                return
            state["restored"] = True
            try:
                set_wnd_long(hwnd, GWLP_WNDPROC, old_wndproc)
            except Exception:
                pass
            try:
                shell32.DragAcceptFiles(hwnd, False)
            except Exception:
                pass
            state["wndproc_ref"] = None

        return _restore
    except Exception:
        return lambda: None


MAX_FIRINGS = 2 * 10**5  # dispenser firings before the clocks line up again, to keep the calculation quick


class InvalidInput(ValueError):
    """A farm setting is out of range, as opposed to a bad schematic."""


def compute_rates(
    dispensers: float,
    dispenser_period: float,
    hat_period: float,
    trunk_period: float,
    trunk_height: int,
    layer2_dispenser,
    trunk_start: int,
    infinite_dispensers,
    schematic_path: str = "",
) -> dict[str, float]:
    """Compute hourly rates and efficiencies for a nether tree farm configuration (periods in whole ticks).

    Raises InvalidInput on out-of-range settings and ValueError on a bad schematic.
    """
    if dispenser_period <= 0:
        raise InvalidInput("Dispenser fire period must be greater than 0.")
    if hat_period <= 0 or trunk_period <= 0:
        raise InvalidInput("Hat and trunk harvesting periods must be greater than 0.")
    if dispensers < 0:
        raise InvalidInput("Dispensers cannot be negative.")
    periods = int(dispenser_period), int(trunk_period), int(hat_period)
    if math.lcm(*periods) // periods[0] > MAX_FIRINGS:
        raise InvalidInput("These periods take too long to line up to calculate. Try periods with a common factor.")

    has_layer2_dispenser = _as_bool(layer2_dispenser)
    if _as_bool(infinite_dispensers):
        growth_chance = 1.0
    else:
        growth_chance = 1.0 - (1.0 - const.FUNG_GROWTH_CHANCE) ** dispensers

    fungus, drop_maps = vrm.hourly_drop_maps(growth_chance, *periods)
    bm_used = (const.AVG_BM_TO_GROW_FUNG + const.BM_FOR_CRMS_FUNG) * fungus

    if schematic_path:
        stem_rates, shroom_rates, wart_rates, stem_eff, shroom_eff, wart_eff = schem_layout_to_rates_data(
            schematic_path, drop_maps, has_layer2_dispenser)
    else:
        shroom_rates = wart_rates = shroom_eff = wart_eff = 0.0
        first = max(1, min(int(trunk_start), MAX_TRUNK_LAYER))
        second = max(1, min(int(trunk_height), MAX_TRUNK_LAYER))
        stems_per_tree = math.fsum(
            const.CUML_TRUNK_DIST[layer] for layer in range(min(first, second) - 1, max(first, second))
            if not (has_layer2_dispenser and layer == 1))
        stem_rates = fungus * stems_per_tree
        stem_eff = stems_per_tree / const.AVG_STEMS if fungus else 0.0

    bm_produced = wart_rates / const.WARTS_PER_BM
    bm_required = bm_used - bm_produced
    total_rates = stem_rates + shroom_rates + wart_rates

    return {
        "stem_rates": stem_rates,
        "shroom_rates": shroom_rates,
        "wart_rates": wart_rates,
        "fungus": fungus,
        "bm_produced": bm_produced,
        "bm_used": bm_used,
        "bm_required": bm_required,
        "stem_eff": stem_eff,
        "shroom_eff": shroom_eff,
        "wart_eff": wart_eff,
        "total_rates": total_rates,
    }


def _font_scale_factor() -> float:
    fn = getattr(helpers, "get_font_scale_factor", None)
    if callable(fn):
        try:
            scale = float(fn())
            if scale > 0:
                return scale
        except Exception:
            pass
    return 1.0


def _scaled_font(family: str, base_size: int) -> tuple[str, int]:
    return (family, max(7, int(round(base_size * _font_scale_factor()))))


def _create_menu_bar(parent):
    click_menu_cls = getattr(helpers, "ClickMenuBar", None)
    if callable(click_menu_cls):
        return click_menu_cls(parent)
    return tk.Menu(parent)


def mount(container, *, host_window, embedded=True, on_back=None, saved_state=None):
    """Mount the Playerful Core Tools UI into `container`."""
    ui_scale = get_ui_scale(container)
    pad = max(6, int(round(8 * ui_scale)))

    container.configure(bg=col.bg)

    if embedded or on_back is not None:
        header = create_view_header(
            container,
            "Playerful Core Tools",
            on_back=on_back,
        )
        header.pack(fill=tk.X, side=tk.TOP)

    main_font = _scaled_font("Segoe UI", 10)
    button_font = _scaled_font("Segoe UI Semibold", 10)
    subheading_font = _scaled_font("Segoe UI Semibold", 11)
    hint_font = _scaled_font("Segoe UI", 9)

    dp = tk.IntVar(value=_saved_dp(1))
    schematic_path_val = tk.StringVar(value="")
    dispenser_val = tk.StringVar(value="3")
    dispenser_period_val = tk.StringVar(value="4")
    hat_period_val = tk.StringVar(value="4")
    trunk_period_val = tk.StringVar(value="4")
    trunk_height_val = tk.StringVar(value="13")
    layer2_dispenser_val = tk.BooleanVar(value=False)
    trunk_start_val = tk.StringVar(value="1")
    infinite_dispenser_val = tk.BooleanVar(value=False)

    if isinstance(saved_state, dict):
        if saved_state.get("dp") is not None and get_preference("decimal_places") is None:
            try:
                dp.set(max(1, min(5, int(saved_state["dp"]))))
            except (TypeError, ValueError):
                pass
        restored_path = saved_state.get("schematic_path_val", saved_state.get("schematic_path"))
        if restored_path is not None:
            schematic_path_val.set(str(restored_path))
        for key, var in (
            ("dispenser_val", dispenser_val),
            ("dispenser_period_val", dispenser_period_val),
            ("hat_period_val", hat_period_val),
            ("trunk_period_val", trunk_period_val),
            ("trunk_height_val", trunk_height_val),
            ("trunk_start_val", trunk_start_val),
        ):
            if saved_state.get(key) is not None:
                var.set(str(saved_state[key]))
        if saved_state.get("layer2_dispenser_val") is not None:
            layer2_dispenser_val.set(bool(saved_state["layer2_dispenser_val"]))
        if saved_state.get("infinite_dispenser_val") is not None:
            infinite_dispenser_val.set(bool(saved_state["infinite_dispenser_val"]))

    last_rates = [None]
    clamp_note_jobs = {}  # layer name -> pending after() job restoring that layer's hint
    layer_hint_labels = {}
    is_alive = [True]
    dnd_hook_job = [None]
    win32_restore_cbs = []

    def _on_pref_change(key, value):
        if key != "decimal_places" or not is_alive[0]:
            return
        try:
            new_dp = max(1, min(5, int(value)))
        except (TypeError, ValueError):
            return
        if new_dp != dp.get():
            dp.set(new_dp)
            _render_rates()

    subscribe_preference_changes(_on_pref_change)

    def cleanup():
        is_alive[0] = False
        unsubscribe_preference_changes(_on_pref_change)
        for job in list(clamp_note_jobs.values()):
            try:
                container.after_cancel(job)
            except Exception:
                pass
        clamp_note_jobs.clear()
        if dnd_hook_job[0] is not None:
            try:
                container.after_cancel(dnd_hook_job[0])
            except Exception:
                pass
            dnd_hook_job[0] = None
        for restore_fn in win32_restore_cbs:
            try:
                restore_fn()
            except Exception:
                pass
        win32_restore_cbs.clear()

    def _close_host():
        cleanup()
        try:
            if host_window.winfo_exists():
                host_window.destroy()
        except Exception:
            pass

    def show_use_message():
        """Provide information about how to encode and import a schematic."""
        title = "How to Use This Tool"
        message = (
            "Schematics should be created and imported with the following format:\n"
            " - No VRM: Red concrete (a position such as the trunk region or any spot not 3 blocks above a pre-placed wart block).\n"
            " - VRM1: Dark blue concrete (1 block above a pre-placed wart block).\n"
            " - VRM2: Cyan concrete (2 blocks above a pre-placed wart block).\n"
            " - VRM3: Light blue concrete (3 blocks above a pre-placed wart block).\n\n"
            "Note in some layouts there may be intermediary types of VRM which can generally be approximated by selecting the closest integer VRM.\n\n"
            "Once you've encoded all your layout with concrete, take either a 7x27x7 schematic centred just above the base nylium block, or a 7x28x7 schematic including the center Crimson/Warped nylium at the bottom (3, 0, 3)."
        )
        help_dialog = getattr(helpers, "show_help_dialog", None)
        if callable(help_dialog):
            help_dialog(title, message, parent=host_window, width=580)
            return
        messagebox.showinfo(
            title,
            message,
            icon="info",
            parent=host_window,
        )

    menu_font = _scaled_font("Segoe UI", 10)
    toolbar = _create_menu_bar(host_window)
    file_menu = tk.Menu(toolbar, tearoff=0, font=menu_font)
    toolbar.add_cascade(label="File", menu=file_menu)
    if on_back is not None:
        file_menu.add_command(label="Back to Main Menu", accelerator="Alt+Left", command=on_back)
        file_menu.add_separator()
    file_menu.add_command(label="Exit", command=_close_host)
    config_menu = helpers.add_global_config_menu(toolbar, toolbar, menu_font)

    help_menu = tk.Menu(toolbar, tearoff=0, font=menu_font)
    toolbar.add_cascade(label="Help", menu=help_menu)
    help_menu.add_command(label="How to Use This Tool", command=show_use_message)

    dp_menu = tk.Menu(config_menu or toolbar, tearoff=0, font=menu_font)
    if config_menu is not None:  # None only without a real toolkit
        config_menu.add_separator()
        config_menu.add_cascade(label="Decimal Places", menu=dp_menu)

    output_specs = [
        ("Stems/h", "stem_rates", False),
        ("Shrooms/h", "shroom_rates", False),
        ("Wart Blocks/h", "wart_rates", False),
        ("Fungus Used/h", "fungus", False),
        ("Bone Meal Produced/h", "bm_produced", False),
        ("Bone Meal Used/h", "bm_used", False),
        ("Bone Meal Required/h", "bm_required", False),
        ("Stem Efficiency", "stem_eff", True),
        ("Shroomlight Efficiency", "shroom_eff", True),
        ("Wart Block Efficiency", "wart_eff", True),
        ("Total Drops/h", "total_rates", False),
    ]
    output_value_labels = {}

    def _render_rates():
        if last_rates[0] is None:
            return
        try:
            d_p = max(1, min(5, int(dp.get())))
        except (TypeError, ValueError):
            d_p = 1
        rates = last_rates[0]
        for _, key, is_pct in output_specs:
            val = rates[key] * 100.0 if is_pct else rates[key]
            text = f"{val:.{d_p}f}" + ("%" if is_pct else "")
            output_value_labels[key].configure(text=text)

    def _set_dp(value):
        dp.set(value)
        save_preference("decimal_places", int(value))
        _render_rates()

    for dp_row in range(1, 6):
        dp_menu.add_radiobutton(
            label=str(dp_row).rjust(5),
            variable=dp,
            value=dp_row,
            command=lambda row=dp_row: _set_dp(row),
        )

    row_pady = max(2, pad // 3)

    body = tk.Frame(container, bg=col.bg)
    body.pack(fill=tk.BOTH, expand=True, padx=pad, pady=pad)
    body.grid_columnconfigure(0, weight=1)
    body.grid_columnconfigure(1, weight=1)
    body.grid_rowconfigure(0, weight=1)

    # Left card: inputs
    inputs_card = tk.Frame(
        body,
        bg=col.off_black,
        highlightbackground=col.bg_widget,
        highlightthickness=1,
        padx=int(pad * 1.5),
        pady=pad,
    )
    inputs_card.grid(row=0, column=0, sticky="nsew", padx=(0, pad // 2))

    # Right card: outputs
    outputs_card = tk.Frame(
        body,
        bg=col.off_black,
        highlightbackground=col.bg_widget,
        highlightthickness=1,
        padx=int(pad * 1.5),
        pady=pad,
    )
    outputs_card.grid(row=0, column=1, sticky="nsew", padx=(pad // 2, 0))
    outputs_card.grid_columnconfigure(0, weight=1)
    outputs_card.grid_columnconfigure(1, weight=0)

    def _build_layer_stepper(parent, var):
        stepper = tk.Frame(parent, bg=col.off_black)
        stepper.grid_rowconfigure(0, weight=1)
        btn_kwargs = {
            "bg": col.bg_widget,
            "fg": col.fg,
            "activebackground": "#454544",
            "activeforeground": col.fg,
            "relief": tk.RAISED,
            "bd": 2,
            "highlightthickness": 0,
            "width": 2,
            "padx": 4,
            "pady": 0,
            "font": main_font,
            "cursor": "hand2",
        }

        def _flash_clamp_note(layer_var):
            hint = layer_hint_labels.get(str(layer_var))
            if hint is None:
                return
            try:
                hint.configure(text=f"Limited to layers 1-{MAX_TRUNK_LAYER}", fg=col.dark_orange)
                key = str(layer_var)
                if clamp_note_jobs.get(key) is not None:
                    container.after_cancel(clamp_note_jobs[key])

                def _restore():
                    clamp_note_jobs.pop(key, None)
                    try:
                        hint.configure(text=f"layers 1-{MAX_TRUNK_LAYER}", fg="#A0A0A0")
                    except tk.TclError:
                        pass

                clamp_note_jobs[key] = container.after(3500, _restore)
            except tk.TclError:
                pass

        def _on_layer_change():
            if not schematic_path_val.get():
                _run_calculate(silent_error=True)

        def _adjust(delta):
            step_layer_var(var, delta, 1, MAX_TRUNK_LAYER)
            _on_layer_change()

        def _commit_entry(_event=None):
            raw = str(var.get()).strip()
            try:
                parsed = int(raw)
            except ValueError:
                return
            clamped = clamp_layer_value(parsed, 1, MAX_TRUNK_LAYER)
            if str(clamped) != raw:
                var.set(str(clamped))
                _flash_clamp_note(var)
            _on_layer_change()

        minus_btn = tk.Button(stepper, text="-", command=lambda: _adjust(-1), **btn_kwargs)
        entry = tk.Entry(
            stepper,
            width=4,
            justify=tk.CENTER,
            bg=col.bg_widget,
            fg=col.fg,
            insertbackground=col.fg,
            relief=tk.FLAT,
            bd=0,
            highlightbackground="#4A4A48",
            highlightcolor="#6A6A68",
            highlightthickness=1,
            font=main_font,
            textvariable=var,
        )
        plus_btn = tk.Button(stepper, text="+", command=lambda: _adjust(1), **btn_kwargs)

        minus_btn.grid(row=0, column=0, sticky="ns")
        entry.grid(row=0, column=1, padx=3, sticky="ns")
        plus_btn.grid(row=0, column=2, sticky="ns")

        entry.bind("<FocusOut>", _commit_entry, add="+")
        entry.bind("<Return>", _commit_entry, add="+")
        return stepper

    def _make_entry(row_idx, label_text, var, unit_text="", is_stepper=False):
        tk.Label(inputs_card, text=label_text, bg=col.off_black, fg=col.fg, font=main_font).grid(
            row=row_idx, column=0, padx=(0, pad), pady=row_pady, sticky="w"
        )
        if is_stepper:
            widget = _build_layer_stepper(inputs_card, var)
        else:
            widget = tk.Entry(
                inputs_card,
                width=12,
                bg=col.bg_widget,
                fg=col.fg,
                insertbackground=col.fg,
                relief=tk.FLAT,
                font=main_font,
                textvariable=var,
            )
        widget.grid(row=row_idx, column=1, padx=pad // 2, pady=row_pady, sticky="w")
        if unit_text:
            unit_label = tk.Label(inputs_card, text=unit_text, bg=col.off_black, fg="#A0A0A0", font=hint_font)
            unit_label.grid(row=row_idx, column=2, padx=(0, pad // 2), pady=row_pady, sticky="w")
            if is_stepper:
                layer_hint_labels[str(var)] = unit_label
        return widget

    _make_entry(0, "Dispensers", dispenser_val)
    _make_entry(1, "Dispenser Fire Period", dispenser_period_val, "gt")
    _make_entry(2, "Hat Harvesting Period", hat_period_val, "gt")
    _make_entry(3, "Trunk Harvesting Period", trunk_period_val, "gt")
    _make_entry(4, "Trunk Harvesting Top Layer", trunk_height_val, f"layers 1-{MAX_TRUNK_LAYER}", is_stepper=True)

    advanced_label = tk.Label(
        inputs_card,
        text=" Advanced Options ",
        bg=col.dark_orange,
        fg=col.fg,
        font=subheading_font,
    )
    advanced_label.grid(row=5, column=0, columnspan=3, padx=0, pady=(pad // 2, row_pady), sticky="w")

    tk.Label(inputs_card, text="Layer 2 Dispenser", bg=col.off_black, fg=col.fg, font=main_font).grid(
        row=6, column=0, padx=(0, pad), pady=row_pady, sticky="w"
    )
    tk.Checkbutton(
        inputs_card,
        text="Enabled",
        variable=layer2_dispenser_val,
        command=lambda: _run_calculate(silent_error=True),
        bg=col.off_black,
        fg=col.fg,
        selectcolor=col.bg_widget,
        activebackground=col.off_black,
        activeforeground=col.fg,
        highlightthickness=0,
        font=main_font,
    ).grid(row=6, column=1, columnspan=2, padx=pad // 2, pady=row_pady, sticky="w")

    _make_entry(7, "Trunk Harvesting Bottom Layer", trunk_start_val, f"layers 1-{MAX_TRUNK_LAYER}", is_stepper=True)

    tk.Label(inputs_card, text="Infinite Dispensers", bg=col.off_black, fg=col.fg, font=main_font).grid(
        row=8, column=0, padx=(0, pad), pady=row_pady, sticky="w"
    )
    tk.Checkbutton(
        inputs_card,
        text="Enabled",
        variable=infinite_dispenser_val,
        command=lambda: _run_calculate(silent_error=True),
        bg=col.off_black,
        fg=col.fg,
        selectcolor=col.bg_widget,
        activebackground=col.off_black,
        activeforeground=col.fg,
        highlightthickness=0,
        font=main_font,
    ).grid(row=8, column=1, columnspan=2, padx=pad // 2, pady=row_pady, sticky="w")

    # Selected schematic dark pill + Clear button
    pill_frame = tk.Frame(
        inputs_card,
        bg=col.bg,
        highlightbackground=col.bg_widget,
        highlightthickness=1,
        padx=pad,
        pady=max(4, pad // 2),
        cursor="hand2",
    )
    pill_frame.grid(row=9, column=0, columnspan=3, sticky="ew", pady=(pad // 2, row_pady))
    pill_frame.grid_columnconfigure(0, weight=1)

    schematic_pill_label = tk.Label(
        pill_frame,
        text="Schematic: None (drop or click .litematic)",
        bg=col.bg,
        fg="#C8C8C8",
        font=hint_font,
        anchor="w",
        cursor="hand2",
    )
    schematic_pill_label.grid(row=0, column=0, sticky="ew")
    ToolTip(schematic_pill_label, "Click to browse or drop a .litematic layout schematic here.")

    def _update_schematic_pill():
        path = schematic_path_val.get()
        if path:
            base = os.path.splitext(os.path.basename(path))[0]
            schematic_pill_label.configure(text=f"Schematic: {base}", fg=col.fg)
            clear_btn.configure(state=tk.NORMAL)
        else:
            schematic_pill_label.configure(
                text="Schematic: None (drop or click .litematic)",
                fg="#C8C8C8",
            )
            clear_btn.configure(state=tk.DISABLED)

    preview = [None]  # made when there's first something to show

    def _refresh_preview():
        """Show the loaded schematic under the buttons, or nothing without one."""
        path = schematic_path_val.get()
        layers = load_layers(path)
        if not layers:
            if preview[0] is not None:
                preview[0].grid_remove()
            return
        if preview[0] is None:
            preview[0] = LayerPreview(inputs_card, ui_scale=ui_scale, font=hint_font)
            inputs_card.grid_rowconfigure(11, weight=1)
            inputs_card.grid_columnconfigure(3, weight=1)  # so it spans the whole card, unlike the form
        preview[0].grid(row=11, column=0, columnspan=4, sticky="nsew", pady=(pad, 0))
        preview[0].show(path, layers)

    def _use_schematic(path):
        """Load `path`, going back to the previous schematic if it can't be used."""
        prev_path = schematic_path_val.get()
        schematic_path_val.set(path)
        _update_schematic_pill()
        usable = _run_calculate(silent_error=False)
        if not usable:
            schematic_path_val.set(prev_path)
            _update_schematic_pill()
        _refresh_preview()
        return usable

    def _clear_schematic():
        schematic_path_val.set("")
        _update_schematic_pill()
        _refresh_preview()
        _run_calculate(silent_error=True)

    clear_btn = tk.Button(
        pill_frame,
        text="Clear",
        command=_clear_schematic,
        bg=col.bg_widget,
        fg=col.fg,
        activebackground="#454544",
        activeforeground=col.fg,
        disabledforeground="#777777",
        relief=tk.RAISED,
        bd=2,
        highlightthickness=0,
        padx=pad,
        pady=2,
        font=hint_font,
        cursor="hand2",
        state=tk.DISABLED,
    )
    clear_btn.grid(row=0, column=1, padx=(pad, 0))

    def _select_schematic():
        file_path = filedialog.askopenfilename(
            parent=host_window,
            title="Select Encoded Layout Schematic",
            initialdir=get_default_schematics_dir(),
            filetypes=[("Litematic files", "*.litematic"), ("All files", "*.*")],
        )
        try:
            host_window.lift()
        except Exception:
            pass
        if file_path:
            _use_schematic(file_path)

    def _accept_dropped_schematic_paths(paths):
        cleaned = _parse_dropped_paths(paths)
        if not cleaned:
            return False
        chosen = _pick_litematic_path(cleaned)
        if not chosen:
            messagebox.showerror(
                "Invalid File",
                "Please drop a .litematic schematic file.",
                parent=host_window,
            )
            return False
        return _use_schematic(chosen)

    def _on_pill_enter(_event=None):
        try:
            pill_frame.configure(highlightbackground=col.warped)
        except Exception:
            pass

    def _on_pill_leave(_event=None):
        try:
            pill_frame.configure(highlightbackground=col.bg_widget)
        except Exception:
            pass

    for clickable in (pill_frame, schematic_pill_label):
        clickable.bind("<Button-1>", lambda _e: _select_schematic(), add="+")
        clickable.bind("<Enter>", _on_pill_enter, add="+")
        clickable.bind("<Leave>", _on_pill_leave, add="+")

    _attach_tkdnd([container, pill_frame, schematic_pill_label], _accept_dropped_schematic_paths)

    def _install_win32_hooks():
        dnd_hook_job[0] = None
        if not is_alive[0]:
            return
        for target_widget in (container, pill_frame):
            restore_fn = _attach_win32_drop_hook(
                target_widget,
                _accept_dropped_schematic_paths,
                lambda: is_alive[0],
            )
            win32_restore_cbs.append(restore_fn)

    if sys.platform == "win32":
        try:
            dnd_hook_job[0] = container.after(50, _install_win32_hooks)
        except Exception:
            pass

    def _whole(var):
        """The entry as an int, raising ValueError unless it is a whole number."""
        value = float(var.get().strip())
        if not value.is_integer():  # also rejects nan and inf
            raise ValueError(value)
        return int(value)

    def _run_calculate(silent_error=False):
        """Returns False only when the schematic could not be used, so a newly picked one is reverted."""
        try:
            dispensers = _whole(dispenser_val)
            disp_period = _whole(dispenser_period_val)
            hat_period = _whole(hat_period_val)
            trunk_period = _whole(trunk_period_val)
            trunk_height = int(trunk_height_val.get().strip())
            trunk_start = int(trunk_start_val.get().strip())
        except (ValueError, TypeError, AttributeError):
            if not silent_error:
                messagebox.showwarning(
                    "Invalid Input",
                    "Please enter whole numbers for all fields.",
                    parent=host_window,
                )
            return True

        try:
            rates = compute_rates(
                dispensers=dispensers,
                dispenser_period=disp_period,
                hat_period=hat_period,
                trunk_period=trunk_period,
                trunk_height=trunk_height,
                layer2_dispenser=bool(layer2_dispenser_val.get()),
                trunk_start=trunk_start,
                infinite_dispensers=bool(infinite_dispenser_val.get()),
                schematic_path=schematic_path_val.get(),
            )
        except InvalidInput as exc:
            if not silent_error:
                messagebox.showerror("Invalid Input", str(exc), parent=host_window)
            return True
        except ValueError as exc:
            if not silent_error:
                messagebox.showerror("Invalid Schematic", str(exc), parent=host_window)
            return False
        except Exception as exc:
            if not silent_error:
                messagebox.showerror(
                    "Calculation Error",
                    f"Could not calculate rates:\n{exc}",
                    parent=host_window,
                )
            return False

        last_rates[0] = rates
        _render_rates()
        return True

    btn_row = tk.Frame(inputs_card, bg=col.off_black)
    btn_row.grid(row=10, column=0, columnspan=3, sticky="ew", pady=(pad, 0))
    btn_row.grid_columnconfigure(0, weight=1)
    btn_row.grid_columnconfigure(1, weight=1)

    schematic_btn = tk.Button(
        btn_row,
        text="Encoded Layout .litematic",
        bg=col.warped,
        fg="#111111",
        activebackground="#00C4BF",
        activeforeground="#111111",
        relief=tk.RAISED,
        bd=2,
        highlightthickness=0,
        padx=pad,
        pady=max(5, pad // 2),
        font=button_font,
        cursor="hand2",
        command=_select_schematic,
    )
    schematic_btn.grid(row=0, column=0, padx=(0, pad // 2), sticky="ew")

    calculate_btn = tk.Button(
        btn_row,
        text="Calculate!",
        bg=col.crimson,
        fg="#111111",
        activebackground="#E03C3C",
        activeforeground="#111111",
        relief=tk.RAISED,
        bd=2,
        highlightthickness=0,
        padx=pad,
        pady=max(5, pad // 2),
        font=button_font,
        cursor="hand2",
        # the file may have been saved again since it was picked, so redraw it too
        command=lambda: (_run_calculate(silent_error=False), _refresh_preview()),
    )
    calculate_btn.grid(row=0, column=1, padx=(pad // 2, 0), sticky="ew")

    tk.Label(
        outputs_card,
        text="Estimated Farm Output",
        bg=col.off_black,
        fg=col.fg,
        font=subheading_font,
    ).grid(row=0, column=0, columnspan=2, pady=(0, pad), sticky="w")

    for idx, (label_text, key, _) in enumerate(output_specs, start=1):
        tk.Label(
            outputs_card,
            text=label_text,
            bg=col.off_black,
            fg=col.fg,
            font=main_font,
        ).grid(row=idx, column=0, padx=(0, pad), pady=max(3, pad // 2), sticky="w")

        val_lbl = tk.Label(
            outputs_card,
            text="0",
            bg=col.off_black,
            fg=col.fg,
            font=button_font,
            anchor="e",
        )
        val_lbl.grid(row=idx, column=1, pady=max(3, pad // 2), sticky="e")
        output_value_labels[key] = val_lbl

    tk.Label(
        outputs_card,
        text="Made by ncolyer",
        bg=col.off_black,
        fg="#8C8C8C",
        font=hint_font,
    ).grid(row=len(output_specs) + 1, column=0, columnspan=2, pady=(pad, 0), sticky="e")

    _update_schematic_pill()
    _refresh_preview()
    if isinstance(saved_state, dict) and isinstance(saved_state.get("last_rates"), dict):
        last_rates[0] = dict(saved_state["last_rates"])
        _render_rates()
    else:
        # Auto-calculate initial defaults on mount
        _run_calculate(silent_error=True)

    def get_state():
        return {
            "dp": dp.get(),
            "schematic_path_val": schematic_path_val.get(),
            "dispenser_val": dispenser_val.get(),
            "dispenser_period_val": dispenser_period_val.get(),
            "hat_period_val": hat_period_val.get(),
            "trunk_period_val": trunk_period_val.get(),
            "trunk_height_val": trunk_height_val.get(),
            "layer2_dispenser_val": bool(layer2_dispenser_val.get()),
            "trunk_start_val": trunk_start_val.get(),
            "infinite_dispenser_val": bool(infinite_dispenser_val.get()),
            "last_rates": dict(last_rates[0]) if isinstance(last_rates[0], dict) else None,
        }

    return {
        "menu": toolbar,
        "cleanup": cleanup,
        "get_state": get_state,
        "title": "Playerful Core Tools",
        "size": (int(880 * ui_scale), int(620 * ui_scale)),
        "minsize": (int(780 * ui_scale), int(580 * ui_scale)),
        "accept_dropped_schematic_paths": _accept_dropped_schematic_paths,
    }


def start(root, embedded=False, on_back=None):
    """Open Playerful Core Tools in a standalone Toplevel window."""
    child = tk.Toplevel(root)
    child.configure(bg=col.bg)
    view = mount(child, host_window=child, embedded=embedded, on_back=on_back)
    set_title_and_icon(child, view["title"])
    try:
        sw = int(child.winfo_screenwidth())
        sh = int(child.winfo_screenheight())
    except Exception:
        sw, sh = 1920, 1080
    if sw <= 1 or sh <= 1:
        sw, sh = 1920, 1080
    max_w = max(1, int(sw * 0.92))
    max_h = max(1, int(sh * 0.90))

    if view.get("minsize"):
        mw, mh = view["minsize"]
        child.minsize(min(int(mw), max_w), min(int(mh), max_h))
    if view.get("size"):
        w, h = view["size"]
        child.geometry(f"{min(int(w), max_w)}x{min(int(h), max_h)}")
    swap_window_menu(child, view.get("menu"))
    try:
        helpers.fit_minsize(child, max_w, max_h)
        size_to_fit = helpers.grow_to_fit(child, max_w, max_h)
        if size_to_fit:
            child.geometry(f"{size_to_fit[0]}x{size_to_fit[1]}")
    except Exception:
        pass

    def _on_close():
        try:
            view["cleanup"]()
        finally:
            if child.winfo_exists():
                child.destroy()

    child.protocol("WM_DELETE_WINDOW", _on_close)
    helpers.track_tool_window(child, view, mount, embedded=embedded, on_back=on_back)
    place_window_safely(child, root)
    return child
