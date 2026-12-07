"""Calculates the number of stems and stem efficiency for a given trunk distribution."""

import tkinter as tk
from tkinter import messagebox

from src.assets import colours as cols, constants as const, helpers
from src.assets.helpers import (
    create_view_header,
    get_ui_scale,
    place_window_safely,
    set_title_and_icon,
    swap_window_menu,
)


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


MAX_TRUNK_LAYER = 26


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


def compute_trunk_efficiency(first, second, has_layer2_dispenser=False) -> tuple[float, float]:
    """Compute (stems_per_cycle, stem_efficiency_ratio) for trunk layers [first..second].

    Layer indices are 1-based and clamped to [1, NT_MAX_HT].
    Raises ValueError if first or second cannot be parsed as an integer.
    """
    if isinstance(first, bool) or isinstance(second, bool):
        raise ValueError("Layer values must be integers.")
    try:
        start_layer = int(first)
        end_layer = int(second)
    except (TypeError, ValueError) as exc:
        raise ValueError("Layer values must be integers.") from exc

    clamped_first = max(1, min(start_layer, MAX_TRUNK_LAYER))
    clamped_second = max(1, min(end_layer, MAX_TRUNK_LAYER))
    low = min(clamped_first, clamped_second)
    high = max(clamped_first, clamped_second)

    stems = 0.0
    for layer_idx in range(low - 1, high):
        if has_layer2_dispenser and layer_idx == 1:
            continue
        stems += const.CUML_TRUNK_DIST[layer_idx]

    stem_efficiency = stems / const.AVG_STEMS
    return stems, stem_efficiency


def mount(container, *, host_window, embedded=True, on_back=None, saved_state=None):
    """Mount the Trunk Distribution Calculator UI into `container`."""
    ui_scale = get_ui_scale(container)
    pad = max(6, int(round(10 * ui_scale)))

    container.configure(bg=cols.bg)

    if embedded or on_back is not None:
        header = create_view_header(
            container,
            "Trunk Distribution Calculator",
            on_back=on_back,
        )
        header.pack(fill=tk.X, side=tk.TOP)

    dp = tk.IntVar(value=2)
    trunk_start_var = tk.StringVar(value="1")
    trunk_end_var = tk.StringVar(value="13")
    layer2_dispenser_var = tk.BooleanVar(value=False)
    last_values = [None]

    if isinstance(saved_state, dict):
        if saved_state.get("dp") is not None:
            try:
                dp.set(int(saved_state["dp"]))
            except (TypeError, ValueError):
                pass
        if saved_state.get("trunk_start_var") is not None:
            trunk_start_var.set(str(saved_state["trunk_start_var"]))
        if saved_state.get("trunk_end_var") is not None:
            trunk_end_var.set(str(saved_state["trunk_end_var"]))
        if saved_state.get("layer2_dispenser_var") is not None:
            layer2_dispenser_var.set(bool(saved_state["layer2_dispenser_var"]))

    def _close_host():
        cleanup()
        try:
            if host_window.winfo_exists():
                host_window.destroy()
        except Exception:
            pass

    menu_font = _scaled_font("Segoe UI", 10)
    toolbar = _create_menu_bar(host_window)
    file_menu = tk.Menu(toolbar, tearoff=0, font=menu_font)
    toolbar.add_cascade(label="File", menu=file_menu)
    if on_back is not None:
        file_menu.add_command(label="Back to Main Menu", accelerator="Alt+Left", command=on_back)
        file_menu.add_separator()
    file_menu.add_command(label="Exit", command=_close_host)
    config_menu = helpers.add_global_config_menu(toolbar, toolbar, menu_font)

    dp_menu = tk.Menu(config_menu or toolbar, tearoff=0, font=menu_font)
    if config_menu is not None:  # None only without a real toolkit
        config_menu.add_separator()
        config_menu.add_cascade(label="Decimal Places", menu=dp_menu)

    def _refresh_display():
        if last_values[0] is None:
            return
        stems, stem_efficiency = last_values[0]
        try:
            d_p = int(dp.get())
        except (TypeError, ValueError):
            d_p = 2
        stems_fmt = f"{round(stems, d_p):.{d_p}f}" if d_p > 0 else f"{round(stems)}"
        eff_pct = 100.0 * stem_efficiency
        eff_fmt = f"{round(eff_pct, d_p):.{d_p}f}" if d_p > 0 else f"{round(eff_pct)}"
        result_label.config(
            text=f"Stems per Cycle: {stems_fmt}\nStem Efficiency: {eff_fmt}%",
            fg=cols.fg,
        )

    def _set_dp(value):
        dp.set(value)
        _refresh_display()

    for dp_row in range(1, 6):
        dp_menu.add_radiobutton(
            label=str(dp_row).rjust(5),
            variable=dp,
            value=dp_row,
            command=lambda row=dp_row: _set_dp(row),
        )

    body = tk.Frame(container, bg=cols.bg)
    body.pack(fill=tk.BOTH, expand=True, padx=pad, pady=pad)

    card = tk.Frame(
        body,
        bg=cols.off_black,
        highlightbackground=cols.bg_widget,
        highlightthickness=1,
        padx=int(pad * 1.5),
        pady=pad,
    )
    card.pack(expand=True)

    main_font = _scaled_font("Segoe UI", 11)
    bold_font = _scaled_font("Segoe UI Semibold", 11)
    hint_font = _scaled_font("Segoe UI", 9)
    row_pady = max(4, pad // 2)

    def _build_layer_stepper(parent, var):
        stepper = tk.Frame(parent, bg=cols.off_black)
        stepper.grid_rowconfigure(0, weight=1)
        btn_kwargs = {
            "bg": cols.bg_widget,
            "fg": cols.fg,
            "activebackground": "#454544",
            "activeforeground": cols.fg,
            "relief": tk.RAISED,
            "bd": 2,
            "highlightthickness": 0,
            "width": 2,
            "padx": 4,
            "pady": 0,
            "font": main_font,
            "cursor": "hand2",
        }

        def _adjust(delta):
            step_layer_var(var, delta, 1, MAX_TRUNK_LAYER)
            calculate_and_display(silent_error=True)

        def _commit_entry(_event=None):
            raw = str(var.get()).strip()
            try:
                parsed = int(raw)
            except ValueError:
                return
            clamped = clamp_layer_value(parsed, 1, MAX_TRUNK_LAYER)
            if str(clamped) != raw:
                var.set(str(clamped))
            calculate_and_display(silent_error=True)

        minus_btn = tk.Button(stepper, text="-", command=lambda: _adjust(-1), **btn_kwargs)
        entry = tk.Entry(
            stepper,
            width=4,
            justify=tk.CENTER,
            bg=cols.bg_widget,
            fg=cols.fg,
            insertbackground=cols.fg,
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

    tk.Label(card, text="From Layer:", bg=cols.off_black, fg=cols.fg, font=main_font).grid(
        row=0, column=0, padx=(0, pad), pady=row_pady, sticky="w"
    )
    trunk_start_stepper = _build_layer_stepper(card, trunk_start_var)
    trunk_start_stepper.grid(row=0, column=1, padx=pad, pady=row_pady, sticky="w")
    tk.Label(card, text=f"layers 1-{MAX_TRUNK_LAYER}", bg=cols.off_black, fg="#A0A0A0", font=hint_font).grid(
        row=0, column=2, padx=(0, pad), pady=row_pady, sticky="w"
    )

    tk.Label(card, text="...To Layer:", bg=cols.off_black, fg=cols.fg, font=main_font).grid(
        row=1, column=0, padx=(0, pad), pady=row_pady, sticky="w"
    )
    trunk_end_stepper = _build_layer_stepper(card, trunk_end_var)
    trunk_end_stepper.grid(row=1, column=1, padx=pad, pady=row_pady, sticky="w")
    tk.Label(card, text=f"layers 1-{MAX_TRUNK_LAYER}", bg=cols.off_black, fg="#A0A0A0", font=hint_font).grid(
        row=1, column=2, padx=(0, pad), pady=row_pady, sticky="w"
    )

    tk.Label(card, text="2nd Layer Dispenser:", bg=cols.off_black, fg=cols.fg, font=main_font).grid(
        row=2, column=0, padx=(0, pad), pady=row_pady, sticky="w"
    )
    dispenser_check = tk.Checkbutton(
        card,
        text="Exclude layer 2",
        variable=layer2_dispenser_var,
        command=lambda: calculate_and_display(silent_error=True),
        bg=cols.off_black,
        fg=cols.fg,
        selectcolor=cols.bg_widget,
        activebackground=cols.off_black,
        activeforeground=cols.fg,
        highlightthickness=0,
        font=main_font,
    )
    dispenser_check.grid(row=2, column=1, columnspan=2, padx=pad, pady=row_pady, sticky="w")

    error_label = tk.Label(card, text="", bg=cols.off_black, fg="#FF6B6B", font=hint_font)
    error_label.grid(row=3, column=0, columnspan=3, pady=(0, row_pady))

    outputs_header = tk.Label(
        card,
        text="Outputs",
        bg=cols.crimson,
        fg="#111111",
        font=bold_font,
        padx=pad,
        pady=max(3, pad // 3),
    )
    outputs_header.grid(row=4, column=0, columnspan=3, sticky="ew", pady=(row_pady, row_pady // 2))

    result_label = tk.Label(card, text="", bg=cols.off_black, fg=cols.fg, font=bold_font, justify=tk.CENTER)
    result_label.grid(row=5, column=0, columnspan=3, pady=(row_pady, 0))

    def calculate_and_display(silent_error=False):
        try:
            stems, stem_efficiency = compute_trunk_efficiency(
                trunk_start_var.get().strip(),
                trunk_end_var.get().strip(),
                bool(layer2_dispenser_var.get()),
            )
        except ValueError:
            error_label.config(text=f"Please enter whole numbers between 1 and {MAX_TRUNK_LAYER}.")
            if not silent_error:
                messagebox.showwarning(
                    "Invalid Input",
                    f"Please enter whole numbers between 1 and {MAX_TRUNK_LAYER} for layer bounds.",
                    parent=host_window,
                )
            return

        error_label.config(text="")
        last_values[0] = (stems, stem_efficiency)
        _refresh_display()

    if isinstance(saved_state, dict) and saved_state.get("last_values") is not None:
        try:
            last_values[0] = tuple(saved_state["last_values"])
            _refresh_display()
        except Exception:
            calculate_and_display(silent_error=True)
    else:
        # Calculate initial defaults immediately on mount
        calculate_and_display(silent_error=True)

    def cleanup():
        pass

    def get_state():
        return {
            "dp": dp.get(),
            "trunk_start_var": trunk_start_var.get(),
            "trunk_end_var": trunk_end_var.get(),
            "layer2_dispenser_var": bool(layer2_dispenser_var.get()),
            "last_values": tuple(last_values[0]) if last_values[0] is not None else None,
        }

    return {
        "menu": toolbar,
        "cleanup": cleanup,
        "get_state": get_state,
        "title": "Trunk Distribution Calculator",
        "size": (int(480 * ui_scale), int(400 * ui_scale)),
        "minsize": (int(440 * ui_scale), int(365 * ui_scale)),
    }


def start(root, embedded=False, on_back=None):
    """Open the Trunk Distribution Calculator in a standalone Toplevel window."""
    child = tk.Toplevel(root)
    child.configure(bg=cols.bg)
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
