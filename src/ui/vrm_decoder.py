"""A program that outputs the efficiency and VRM count information \nfor a given encoded ntf layout schematic file"""

import os
import queue
import threading
import tkinter as tk
from tkinter import filedialog, messagebox

from src.ui.common import colours, helpers
from src.ui.common.helpers import (
    create_view_header,
    get_ui_scale,
    place_window_safely,
    set_title_and_icon,
    swap_window_menu,
)
from src.model.vrm import schem_layout_to_efficiency_and_vrms
from src.core.settings import (
    get_preference,
    save_preference,
    subscribe_preference_changes,
    unsubscribe_preference_changes,
)


def _saved_dp(default):
    """The shared Decimal Places preference, or *default* if it is missing or not a number."""
    try:
        return max(1, min(5, int(get_preference("decimal_places", default))))
    except (TypeError, ValueError):
        return default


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


def _unpack_layout_values(layout_values):
    """Support both PlayerfulCoreOutput dataclasses and 10-element tuples."""
    if hasattr(layout_values, "avg_stems"):
        return (
            layout_values.avg_stems,
            layout_values.avg_shrooms,
            layout_values.avg_warts,
            layout_values.stems_effic,
            layout_values.shrooms_effic,
            layout_values.wb_per_fungus,
            layout_values.vrm0s,
            layout_values.vrm1s,
            layout_values.vrm2s,
            layout_values.vrm3s,
        )
    return tuple(layout_values[:10])


def mount(container, *, host_window, embedded=True, on_back=None, saved_state=None):
    """Mount the VRM Decoder UI into `container`."""
    ui_scale = get_ui_scale(container)
    pad = max(6, int(round(10 * ui_scale)))

    container.configure(bg=colours.bg)

    if embedded or on_back is not None:
        header = create_view_header(
            container,
            "VRM Decoder",
            on_back=on_back,
        )
        header.pack(fill=tk.X, side=tk.TOP)

    is_alive = [True]
    poll_job = [None]
    dp = tk.IntVar(value=_saved_dp(2))
    last_result = {"file_path": None, "values": None}

    if isinstance(saved_state, dict):
        if saved_state.get("dp") is not None and get_preference("decimal_places") is None:
            try:
                dp.set(max(1, min(5, int(saved_state["dp"]))))
            except (TypeError, ValueError):
                pass
        restored_path = saved_state.get("schematic_path", saved_state.get("file_path"))
        if restored_path is not None:
            last_result["file_path"] = restored_path
        restored_values = saved_state.get("values")
        if (
            restored_values is None
            and saved_state.get("stats") is not None
            and saved_state.get("vrm_counts") is not None
        ):
            restored_values = tuple(saved_state["stats"][:6]) + tuple(saved_state["vrm_counts"][:4])
        if restored_values is not None:
            last_result["values"] = _unpack_layout_values(restored_values)

    def _on_pref_change(key, value):
        if key != "decimal_places" or not is_alive[0]:
            return
        try:
            new_dp = max(1, min(5, int(value)))
        except (TypeError, ValueError):
            return
        if new_dp != dp.get():
            dp.set(new_dp)
            _render_result()

    subscribe_preference_changes(_on_pref_change)

    def cleanup():
        is_alive[0] = False
        unsubscribe_preference_changes(_on_pref_change)
        if poll_job[0] is not None:
            try:
                container.after_cancel(poll_job[0])
            except Exception:
                pass
            poll_job[0] = None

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

    def _render_result():
        if not is_alive[0]:
            return
        try:
            if not container.winfo_exists():
                return
        except Exception:
            return
        if last_result["values"] is None:
            return

        (
            avg_stems,
            avg_shroomlights,
            avg_wart_blocks,
            stem_e,
            shroomlight_e,
            wart_block_e,
            vrm0,
            vrm1,
            vrm2,
            vrm3,
        ) = last_result["values"]

        try:
            d_p = max(1, min(5, int(dp.get())))
        except (TypeError, ValueError):
            d_p = 2
        block_values = [
            f"{avg_stems:.{d_p}f}",
            f"{avg_shroomlights:.{d_p}f}",
            f"{avg_wart_blocks:.{d_p}f}",
            f"{100 * stem_e:.{d_p}f}%",
            f"{100 * shroomlight_e:.{d_p}f}%",
            f"{100 * wart_block_e:.{d_p}f}%",
        ]
        vrm_values = [
            f"{vrm0:.{d_p}f}",
            f"{vrm1:.{d_p}f}",
            f"{vrm2:.{d_p}f}",
            f"{vrm3:.{d_p}f}",
        ]

        for idx, val in enumerate(block_values):
            block_value_labels[idx].configure(text=val)
        for idx, val in enumerate(vrm_values):
            vrm_value_labels[idx].configure(text=val)

        filename = os.path.basename(last_result["file_path"] or "")
        name, _ = os.path.splitext(filename)
        schematic_label.configure(text=f"Schematic: {name}" if name else "Schematic: None")

    def _set_dp(value):
        dp.set(value)
        save_preference("decimal_places", int(value))
        if last_result["values"] is not None:
            _render_result()

    for dp_row in range(1, 6):
        dp_menu.add_radiobutton(
            label=str(dp_row).rjust(5),
            variable=dp,
            value=dp_row,
            command=lambda row=dp_row: _set_dp(row),
        )

    body = tk.Frame(container, bg=colours.bg)
    body.pack(fill=tk.BOTH, expand=True, padx=pad * 2, pady=pad * 2)

    heading_font = _scaled_font("Segoe UI Semibold", 11)
    value_font = _scaled_font("Segoe UI", 11)
    button_font = _scaled_font("Segoe UI Semibold", 11)

    def _apply_worker_success(file_path, raw_values):
        if not is_alive[0]:
            return
        try:
            if not container.winfo_exists():
                return
        except Exception:
            return
        last_result["file_path"] = file_path
        last_result["values"] = _unpack_layout_values(raw_values)
        select_button.configure(state=tk.NORMAL, text="Select Schematic")
        _render_result()

    def _apply_worker_error(exc):
        if not is_alive[0]:
            return
        try:
            if not container.winfo_exists():
                return
        except Exception:
            return
        select_button.configure(state=tk.NORMAL, text="Select Schematic")
        last_result["file_path"] = None
        last_result["values"] = None
        for lbl in (*block_value_labels.values(), *vrm_value_labels.values()):
            lbl.configure(text="\u2014")
        schematic_label.configure(text="Schematic: Failed to load")
        messagebox.showerror(
            "Schematic Error",
            f"Could not analyse the selected schematic:\n{exc}",
            parent=host_window,
        )

    result_queue = queue.Queue()

    def _poll_result():
        poll_job[0] = None
        if not is_alive[0]:
            return
        try:
            item = result_queue.get_nowait()
        except queue.Empty:
            try:
                if container.winfo_exists():
                    poll_job[0] = container.after(60, _poll_result)
            except Exception:
                pass
            return
        kind, payload = item
        if kind == "ok":
            _apply_worker_success(*payload)
        else:
            _apply_worker_error(payload)

    def _analyse_file(file_path):
        try:
            raw_values = schem_layout_to_efficiency_and_vrms(file_path)
            result_queue.put(("ok", (file_path, raw_values)))
        except Exception as exc:
            result_queue.put(("err", exc))

    def select_file():
        file_path = filedialog.askopenfilename(
            parent=host_window,
            title="Select Encoded Layout Schematic",
            filetypes=[("Litematic files", "*.litematic"), ("All files", "*.*")],
        )
        try:
            host_window.lift()
        except Exception:
            pass
        if not file_path:
            return
        select_button.configure(state=tk.DISABLED, text="Analysing...")
        schematic_label.configure(text=f"Analysing: {os.path.basename(file_path)}")
        threading.Thread(target=_analyse_file, args=(file_path,), daemon=True).start()
        try:
            if container.winfo_exists():
                poll_job[0] = container.after(60, _poll_result)
        except Exception:
            pass

    top_row = tk.Frame(body, bg=colours.bg)
    top_row.pack(fill=tk.X, pady=(0, pad))

    select_button = tk.Button(
        top_row,
        text="Select Schematic",
        bg=colours.warped,
        fg="#111111",
        activebackground="#00C4BF",
        activeforeground="#111111",
        relief=tk.RAISED,
        bd=2,
        highlightthickness=0,
        padx=pad * 2,
        pady=max(5, pad // 2),
        font=button_font,
        cursor="hand2",
        command=select_file,
    )
    select_button.pack()

    # Block efficiency card
    blocks_card = tk.Frame(
        body,
        bg=colours.off_black,
        highlightbackground=colours.bg_widget,
        highlightthickness=1,
        padx=pad,
        pady=pad,
    )
    blocks_card.pack(fill=tk.X, pady=(0, pad))

    block_headers = ["Stems", "Shroomlights", "Wart Blocks"]
    block_value_labels = {}

    for col_idx, title in enumerate(block_headers):
        blocks_card.grid_columnconfigure(col_idx, weight=1, uniform="block_cols")
        tk.Label(
            blocks_card,
            text=title,
            bg=colours.dark_orange,
            fg=colours.fg,
            font=heading_font,
            padx=pad,
            pady=max(4, pad // 2),
        ).grid(row=0, column=col_idx, padx=4, pady=(0, pad // 2), sticky="ew")

        avg_lbl = tk.Label(
            blocks_card,
            text="—",
            bg=colours.off_black,
            fg=colours.fg,
            font=value_font,
            pady=4,
        )
        avg_lbl.grid(row=1, column=col_idx, sticky="ew")
        block_value_labels[col_idx] = avg_lbl

        eff_lbl = tk.Label(
            blocks_card,
            text="—",
            bg=colours.off_black,
            fg=colours.fg,
            font=value_font,
            pady=4,
        )
        eff_lbl.grid(row=2, column=col_idx, sticky="ew")
        block_value_labels[col_idx + 3] = eff_lbl

    # VRM counts card
    vrm_card = tk.Frame(
        body,
        bg=colours.off_black,
        highlightbackground=colours.bg_widget,
        highlightthickness=1,
        padx=pad,
        pady=pad,
    )
    vrm_card.pack(fill=tk.X, pady=(0, pad))

    vrm_headers = ["VRM 0", "VRM 1", "VRM 2", "VRM 3"]
    vrm_value_labels = {}

    for col_idx, title in enumerate(vrm_headers):
        vrm_card.grid_columnconfigure(col_idx, weight=1, uniform="vrm_cols")
        tk.Label(
            vrm_card,
            text=title,
            bg=colours.dark_blue_grey,
            fg=colours.fg,
            font=heading_font,
            padx=pad,
            pady=max(4, pad // 2),
        ).grid(row=0, column=col_idx, padx=4, pady=(0, pad // 2), sticky="ew")

        cnt_lbl = tk.Label(
            vrm_card,
            text="—",
            bg=colours.off_black,
            fg=colours.fg,
            font=value_font,
            pady=4,
        )
        cnt_lbl.grid(row=1, column=col_idx, sticky="ew")
        vrm_value_labels[col_idx] = cnt_lbl

    schematic_pill = tk.Frame(
        body,
        bg=colours.off_black,
        highlightbackground=colours.bg_widget,
        highlightthickness=1,
        padx=pad,
        pady=max(4, pad // 2),
    )
    schematic_pill.pack(fill=tk.X)

    schematic_label = tk.Label(
        schematic_pill,
        text="Schematic: None",
        bg=colours.off_black,
        fg=colours.fg,
        font=heading_font,
    )
    schematic_label.pack()

    if last_result["values"] is not None:
        _render_result()
    elif last_result["file_path"]:
        filename = os.path.basename(last_result["file_path"] or "")
        name, _ = os.path.splitext(filename)
        schematic_label.configure(text=f"Schematic: {name}" if name else "Schematic: None")

    def get_state():
        vals = last_result["values"]
        return {
            "schematic_path": last_result["file_path"],
            "dp": dp.get(),
            "values": tuple(vals) if vals is not None else None,
            "stats": tuple(vals[:6]) if vals is not None else None,
            "vrm_counts": tuple(vals[6:10]) if vals is not None else None,
        }

    return {
        "menu": toolbar,
        "cleanup": cleanup,
        "get_state": get_state,
        "title": "VRM Decoder",
        "size": (int(620 * ui_scale), int(430 * ui_scale)),
        "minsize": (int(560 * ui_scale), int(395 * ui_scale)),
    }


def start(root, embedded=False, on_back=None):
    """Open the VRM Decoder in a standalone Toplevel window."""
    child = tk.Toplevel(root)
    child.configure(bg=colours.bg)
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
