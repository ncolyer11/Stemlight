"""Shows credits"""

import tkinter as tk

from src.assets import colours, helpers
from src.assets.helpers import (
    create_view_header,
    get_ui_scale,
    place_window_safely,
    set_title_and_icon,
    swap_window_menu,
)
from src.assets.version import version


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


def mount(container, *, host_window, embedded=True, on_back=None, saved_state=None):
    """Mount the Credits view into `container`."""
    ui_scale = get_ui_scale(container)
    pad = max(8, int(round(12 * ui_scale)))

    container.configure(bg=colours.bg)

    if embedded or on_back is not None:
        header = create_view_header(container, "Credits", on_back=on_back)
        header.pack(fill=tk.X, side=tk.TOP)

    body = tk.Frame(container, bg=colours.bg)
    body.pack(fill=tk.BOTH, expand=True, padx=pad * 2, pady=pad * 2)

    stack = tk.Frame(body, bg=colours.bg)
    stack.pack(expand=True)

    title_lbl = tk.Label(
        stack,
        text="Stemlight",
        bg=colours.dark_orange,
        fg="#111111",
        font=_scaled_font("Segoe UI Semibold", 20),
        justify=tk.CENTER,
        padx=pad * 2,
        pady=pad,
    )
    title_lbl.pack(pady=(0, pad * 2))

    version_text = f"Version:{version}" if str(version).startswith(" ") else f"Version: {version}"
    credits_text = (
        "Created: May 11, 2023\n"
        f"{version_text}\n"
        "Made by: ncolyer"
    )
    details_lbl = tk.Label(
        stack,
        text=credits_text,
        bg=colours.menu_gradient[1],
        fg="#111111",
        font=_scaled_font("Segoe UI Semibold", 13),
        justify=tk.CENTER,
        padx=pad * 2,
        pady=pad,
    )
    details_lbl.pack(pady=(0, pad))

    esc_bind_id = [None]

    def _close_host(event=None):
        if embedded and on_back is not None:
            on_back()
            return
        cleanup()
        try:
            if host_window.winfo_exists():
                host_window.destroy()
        except Exception:
            pass

    if not (embedded and on_back is not None):
        action_btn = tk.Button(
            stack,
            text="Close (Esc)",
            command=_close_host,
            bg=colours.bg_widget,
            fg=colours.fg,
            activebackground="#444443",
            activeforeground=colours.fg,
            relief=tk.RAISED,
            bd=2,
            highlightthickness=0,
            padx=pad,
            pady=max(4, pad // 3),
            font=_scaled_font("Segoe UI Semibold", 10),
            cursor="hand2",
        )
        action_btn.pack(pady=(pad, 0))
        esc_bind_id[0] = host_window.bind("<Escape>", _close_host, add="+")

    def cleanup():
        if esc_bind_id[0] is not None:
            try:
                if host_window.winfo_exists():
                    host_window.unbind("<Escape>", esc_bind_id[0])
            except Exception:
                pass
            esc_bind_id[0] = None

    def get_state():
        return dict(saved_state) if isinstance(saved_state, dict) else {}

    return {
        "menu": None,
        "cleanup": cleanup,
        "get_state": get_state,
        "title": "Credits",
        "size": (int(420 * ui_scale), int(340 * ui_scale)),
        "minsize": (int(360 * ui_scale), int(300 * ui_scale)),
    }


def start(root, embedded=False, on_back=None):
    """Open Credits in a standalone Toplevel window."""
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
