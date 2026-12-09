import src.ui.common.helpers as _helpers_mod
import tkinter as tk
from typing import (
    Callable,
    Optional,
)
from src.core.data_classes import PlayerlessCore
from src.ui.common.helpers import (
    all_program_instances,
    get_ui_scale,
    place_window_safely,
    set_title_and_icon,
    swap_window_menu,
)
from src.ui.common import colours
from .app import PlayerlessCoreToolsApp
from .utils import build_default_core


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
        "keep_windows": app.keep_windows,
        "live_fonts": True,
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
    _helpers_mod.track_tool_window(child, view, mount, embedded=embedded, on_back=on_back)
    return view
