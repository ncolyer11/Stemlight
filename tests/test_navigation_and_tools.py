"""Unit and headless UI contract tests for Main_Menu and secondary tools."""

import importlib
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

import Main_Menu
from src import (
    Chart_Display,
    Nether_Tree_Farm_Layout_Efficiency_Calculator,
    Nether_Tree_Farm_Rates_Calculator,
)
from src.assets import constants as const


def _fake_tk_module():
    """Create a fresh MagicMock tkinter-like module with callable widget factories."""
    tk_mod = MagicMock()
    tk_mod.BOTH = "both"
    tk_mod.X = "x"
    tk_mod.Y = "y"
    tk_mod.LEFT = "left"
    tk_mod.RIGHT = "right"
    tk_mod.TOP = "top"
    tk_mod.BOTTOM = "bottom"
    tk_mod.FLAT = "flat"
    tk_mod.RAISED = "raised"
    tk_mod.SUNKEN = "sunken"
    tk_mod.SOLID = "solid"
    tk_mod.CENTER = "center"
    tk_mod.NORMAL = "normal"
    tk_mod.DISABLED = "disabled"

    def _make_widget(*_args, **_kwargs):
        w = MagicMock()
        bindings = {}

        def _bind(seq, func, add=None):
            bindings.setdefault(seq, []).append(func)
            return f"id_{seq}_{len(bindings[seq])}"

        def _unbind(seq, funcid=None):
            if funcid is None:
                bindings.pop(seq, None)

        w.bind.side_effect = _bind
        w.unbind.side_effect = _unbind
        w._test_bindings = bindings
        w.winfo_exists.return_value = True
        w.winfo_ismapped.return_value = True
        w.winfo_width.return_value = 300
        w.winfo_height.return_value = 100
        w.winfo_reqwidth.return_value = 280
        w.winfo_reqheight.return_value = 80
        w.winfo_x.return_value = 50
        w.winfo_y.return_value = 50
        w.winfo_rootx.return_value = 0
        w.winfo_rooty.return_value = 0
        w.winfo_pointerx.return_value = 20
        w.winfo_pointery.return_value = 20
        w.winfo_screenwidth.return_value = 1920
        w.winfo_screenheight.return_value = 1080
        w.geometry.return_value = "720x540+50+50"
        return w

    for cls_name in (
        "Tk",
        "Toplevel",
        "Frame",
        "Label",
        "Button",
        "Entry",
        "Spinbox",
        "Checkbutton",
        "Canvas",
        "Scrollbar",
        "Menu",
    ):
        setattr(tk_mod, cls_name, MagicMock(side_effect=_make_widget))

    def _make_var(value=None, **_kwargs):
        state = {"val": value}
        var = MagicMock()
        var.get.side_effect = lambda: state["val"]
        var.set.side_effect = lambda v: state.__setitem__("val", v)
        return var

    tk_mod.StringVar.side_effect = lambda value="", **kw: _make_var(value, **kw)
    tk_mod.IntVar.side_effect = lambda value=0, **kw: _make_var(value, **kw)
    tk_mod.DoubleVar.side_effect = lambda value=0.0, **kw: _make_var(value, **kw)
    tk_mod.BooleanVar.side_effect = lambda value=False, **kw: _make_var(value, **kw)
    return tk_mod


# ---------------------------------------------------------------------------
# Playerful Core Tools (rates calculator) tests
# ---------------------------------------------------------------------------

def test_compute_rates_baseline_and_layer_clamp():
    r1 = Nether_Tree_Farm_Rates_Calculator.compute_rates(
        dispensers=3,
        dispenser_period=4,
        hat_period=4,
        trunk_period=4,
        trunk_height=1,
        layer2_dispenser=False,
        trunk_start=1,
        infinite_dispensers=False,
    )
    r0 = Nether_Tree_Farm_Rates_Calculator.compute_rates(
        dispensers=3,
        dispenser_period=4,
        hat_period=4,
        trunk_period=4,
        trunk_height=1,
        layer2_dispenser=False,
        trunk_start=0,
        infinite_dispensers=False,
    )
    expected_growth = 1.0 - (1.0 - const.FUNG_GROWTH_CHANCE) ** 3
    expected_fungus = expected_growth * const.TICKS_PER_HR / 4.0
    assert r1["fungus"] == pytest.approx(expected_fungus)
    assert r1["stem_rates"] == pytest.approx(expected_fungus * 1.0)
    assert r1["stem_eff"] == pytest.approx(1.0 / const.AVG_STEMS)
    assert r0 == pytest.approx(r1)


def test_compute_rates_infinite_dispensers_and_layer2_dispenser():
    inf_rates = Nether_Tree_Farm_Rates_Calculator.compute_rates(
        dispensers=0,
        dispenser_period=4,
        hat_period=8,
        trunk_period=8,
        trunk_height=5,
        layer2_dispenser=False,
        trunk_start=1,
        infinite_dispensers=True,
    )
    expected_fungus = const.TICKS_PER_HR / 4.0
    expected_stems_5 = sum(const.CUML_TRUNK_DIST[0:5])
    assert inf_rates["fungus"] == pytest.approx(expected_fungus)
    assert inf_rates["stem_rates"] == pytest.approx(expected_fungus * expected_stems_5)
    assert inf_rates["stem_eff"] == pytest.approx(expected_stems_5 / const.AVG_STEMS)

    no_l2 = Nether_Tree_Farm_Rates_Calculator.compute_rates(
        dispensers=3,
        dispenser_period=4,
        hat_period=4,
        trunk_period=8,
        trunk_height=5,
        layer2_dispenser=False,
        trunk_start=1,
        infinite_dispensers=False,
    )
    with_l2 = Nether_Tree_Farm_Rates_Calculator.compute_rates(
        dispensers=3,
        dispenser_period=4,
        hat_period=4,
        trunk_period=8,
        trunk_height=5,
        layer2_dispenser=True,
        trunk_start=1,
        infinite_dispensers=False,
    )
    trunk_cycles = 8 / 4
    assert no_l2["stem_rates"] - with_l2["stem_rates"] == pytest.approx(
        (no_l2["fungus"] / trunk_cycles) * const.CUML_TRUNK_DIST[1]
    )


@pytest.mark.parametrize(
    "kwargs",
    [
        {"dispenser_period": 0},
        {"dispenser_period": -4},
        {"hat_period": 0},
        {"trunk_period": -1},
        {"dispensers": -1},
    ],
)
def test_compute_rates_invalid_bounds_raise_value_error(kwargs):
    params = {
        "dispensers": 3,
        "dispenser_period": 4,
        "hat_period": 4,
        "trunk_period": 4,
        "trunk_height": 1,
        "layer2_dispenser": False,
        "trunk_start": 1,
        "infinite_dispensers": False,
    }
    params.update(kwargs)
    with pytest.raises(ValueError):
        Nether_Tree_Farm_Rates_Calculator.compute_rates(**params)


# ---------------------------------------------------------------------------
# Main_Menu banner, click dispatch, and navigation tests
# ---------------------------------------------------------------------------


def test_clamp_window_geometry():
    geom = Main_Menu.clamp_window_geometry(2000, 1200, 1000, 800, x=900, y=750)
    w_h, x_str, y_str = geom.split("+")
    w, h = map(int, w_h.split("x"))
    assert w == 920
    assert h == 720
    assert 0 <= int(x_str) <= 1000 - w
    assert 0 <= int(y_str) <= 800 - h


def test_main_menu_click_routing_no_double_launch_and_lifecycle(monkeypatch):
    fake_tk = _fake_tk_module()
    monkeypatch.setattr(Main_Menu, "tk", fake_tk)
    monkeypatch.setattr(Main_Menu, "set_title_and_icon", MagicMock())
    monkeypatch.setattr(Main_Menu, "get_ui_scale", lambda _w=None: 1.0)
    monkeypatch.setattr(Main_Menu, "load_cropped_banner", lambda _p: None)

    root = fake_tk.Tk()
    app = Main_Menu.MainMenuApp(root)

    # Track calls on the first program (Playerful Core Tools)
    target_prog = app.programs[0]
    embedded_calls = []
    popup_calls = []
    monkeypatch.setattr(app, "open_embedded", lambda p: embedded_calls.append(p))
    monkeypatch.setattr(app, "open_new_window", lambda p: popup_calls.append(p))

    # Directly verify click handling through _bind_card_interactions on a fresh mock card
    test_card = fake_tk.Frame()
    test_lbl = fake_tk.Label()
    app._bind_card_interactions(test_card, [test_card, test_lbl], [test_card, test_lbl], target_prog)

    # Left click release without Ctrl -> embedded ONLY
    for fn in test_card._test_bindings["<ButtonRelease-1>"]:
        fn(SimpleNamespace(state=0))
    assert embedded_calls == [target_prog]
    assert popup_calls == []

    # Ctrl + Left click release -> new_window ONLY (no double launch!)
    for fn in test_card._test_bindings["<ButtonRelease-1>"]:
        fn(SimpleNamespace(state=Main_Menu.CTRL_STATE_MASK))
    assert embedded_calls == [target_prog]
    assert popup_calls == [target_prog]

    # Middle click -> new_window ONLY
    for fn in test_card._test_bindings["<Button-2>"]:
        fn(SimpleNamespace(state=0))
    assert embedded_calls == [target_prog]
    assert popup_calls == [target_prog, target_prog]


def test_main_menu_tile_order():
    assert [p.label for p in Main_Menu.build_programs()] == [
        "Playerful Core Tools", "Playerless Core Tools",
        "Dual Core Tools", "Ncore VUNTF Tools",
        "VRM Decoder", "Chart Viewer",
    ]


@pytest.mark.parametrize("label", ["Dual Core Tools", "Ncore VUNTF Tools"])
def test_coming_soon_tiles_only_show_a_notice(monkeypatch, label):
    fake_tk = _fake_tk_module()
    monkeypatch.setattr(Main_Menu, "tk", fake_tk)
    monkeypatch.setattr(Main_Menu, "set_title_and_icon", MagicMock())
    monkeypatch.setattr(Main_Menu, "get_ui_scale", lambda _w=None: 1.0)
    monkeypatch.setattr(Main_Menu, "load_cropped_banner", lambda _p: None)
    showinfo = MagicMock()
    monkeypatch.setattr(Main_Menu.messagebox, "showinfo", showinfo)

    root = fake_tk.Tk()
    app = Main_Menu.MainMenuApp(root)
    prog = next(p for p in app.programs if p.label == label)
    assert prog.description == Main_Menu.COMING_SOON
    previous = app.last_program = app.programs[0]
    app.menu_frame.pack_forget.reset_mock()
    fake_tk.Toplevel.reset_mock()

    card = fake_tk.Frame()
    app._bind_card_interactions(card, [card], [card], prog)
    for sequence, state in (
        ("<ButtonRelease-1>", 0),
        ("<ButtonRelease-1>", Main_Menu.CTRL_STATE_MASK),
        ("<Button-2>", 0),
        ("<Return>", 0),
    ):
        showinfo.reset_mock()
        for fn in card._test_bindings[sequence]:
            fn(SimpleNamespace(state=state))
        showinfo.assert_called_once_with(label, Main_Menu.COMING_SOON, parent=root)

    assert app.active_view is None and app.tool_host_frame is None
    assert app.last_program is previous
    app.menu_frame.pack_forget.assert_not_called()
    fake_tk.Toplevel.assert_not_called()


def test_main_menu_footer_shows_author_and_version(monkeypatch):
    from src.assets.version import version

    fake_tk = _fake_tk_module()
    monkeypatch.setattr(Main_Menu, "tk", fake_tk)
    monkeypatch.setattr(Main_Menu, "set_title_and_icon", MagicMock())
    monkeypatch.setattr(Main_Menu, "get_ui_scale", lambda _w=None: 1.0)
    monkeypatch.setattr(Main_Menu, "load_cropped_banner", lambda _p: None)

    opened = []
    monkeypatch.setattr(Main_Menu.helpers, "open_url", lambda url, _parent=None: opened.append(url))
    monkeypatch.setattr(Main_Menu.releases, "open_release_page",
                        lambda ver, widget, opener: opened.append(("release", ver.strip())))
    made = []
    fake_tk.Label.side_effect = lambda *_a, **kw: made.append((kw.get("text"), MagicMock())) or made[-1][1]
    Main_Menu.MainMenuApp(fake_tk.Tk())
    footer = "".join(text for text, _ in made if text in
                     ("Created by ", "ncolyer", " 2023  \u2022  ", version.strip()))
    assert footer == f"Created by ncolyer 2023  \u2022  {version.strip()}"

    for text, label in made:
        for call in label.bind.call_args_list:
            if text in ("ncolyer", version.strip()) and call.args[0] == "<Button-1>":
                call.args[1](None)
    assert opened == ["https://www.youtube.com/@ncolyer", ("release", version.strip())]


def test_release_link_goes_to_this_versions_release_only_if_it_exists(monkeypatch):
    from src.assets import releases

    def _urlopen(request, timeout):
        if not request.full_url.endswith("/releases/tags/v1.2.0"):
            raise OSError("HTTP Error 404")
        return MagicMock()

    monkeypatch.setattr(releases.urllib.request, "urlopen", _urlopen)
    assert releases.release_page_url(" v1.2.0") == releases.RELEASES_URL + "/tag/v1.2.0"
    assert releases.release_page_url(" v9.9.9") == releases.RELEASES_URL


def test_main_menu_embedded_mount_back_and_close_cleanup(monkeypatch):
    fake_tk = _fake_tk_module()
    monkeypatch.setattr(Main_Menu, "tk", fake_tk)
    monkeypatch.setattr(Main_Menu, "set_title_and_icon", MagicMock())
    monkeypatch.setattr(Main_Menu, "get_ui_scale", lambda _w=None: 1.0)
    monkeypatch.setattr(Main_Menu, "load_cropped_banner", lambda _p: None)
    swap_calls = []
    monkeypatch.setattr(
        Main_Menu,
        "swap_window_menu",
        lambda win, new_m=None, prev_menu=None: swap_calls.append((new_m, prev_menu)) or new_m,
    )

    root = fake_tk.Tk()
    app = Main_Menu.MainMenuApp(root)

    cleanup_spy = MagicMock()
    tool_menu = MagicMock()
    fake_module = SimpleNamespace(
        __doc__="Fake tool",
        mount=MagicMock(
            return_value={
                "menu": tool_menu,
                "cleanup": cleanup_spy,
                "title": "Fake Tool",
                "size": (800, 600),
                "minsize": (500, 400),
            }
        ),
        start=MagicMock(),
    )
    prog = Main_Menu.Program(10, fake_module, "Fake Tool", "Sub", "#00a7a3")

    app.open_embedded(prog)
    fake_module.mount.assert_called_once()
    assert app.active_view is not None
    # Menu swap preserved main menu_bar (prev_menu=None)
    assert swap_calls[-1] == (tool_menu, None)

    host_frame = app.tool_host_frame
    app.back_to_menu()
    cleanup_spy.assert_called_once()
    host_frame.destroy.assert_called_once()
    assert swap_calls[-1] == (app.menu_bar, tool_menu)
    assert app.active_view is None
    root.focus_set.assert_called()

    # Fallback when tool does not yet implement mount()
    legacy_mod = SimpleNamespace(__doc__="Legacy", start=MagicMock())
    legacy_prog = Main_Menu.Program(11, legacy_mod, "Legacy")
    app.open_embedded(legacy_prog)
    legacy_mod.start.assert_called_once_with(root)

    # Window close runs active cleanup before destroying root
    cleanup_spy.reset_mock()
    app.open_embedded(prog)
    app.on_close()
    cleanup_spy.assert_called_once()
    root.destroy.assert_called_once()


def test_main_menu_open_embedded_error_recovery(monkeypatch):
    fake_tk = _fake_tk_module()
    monkeypatch.setattr(Main_Menu, "tk", fake_tk)
    monkeypatch.setattr(Main_Menu, "set_title_and_icon", MagicMock())
    monkeypatch.setattr(Main_Menu, "get_ui_scale", lambda _w=None: 1.0)
    monkeypatch.setattr(Main_Menu, "load_cropped_banner", lambda _p: None)

    showerror_mock = MagicMock()
    monkeypatch.setattr(Main_Menu.messagebox, "showerror", showerror_mock)

    swap_calls = []
    monkeypatch.setattr(
        Main_Menu,
        "swap_window_menu",
        lambda win, new_m=None, prev_menu=None: swap_calls.append((new_m, prev_menu)) or new_m,
    )

    root = fake_tk.Tk()
    app = Main_Menu.MainMenuApp(root)
    app.menu_frame.pack.reset_mock()
    app.menu_frame.pack_forget.reset_mock()
    root.focus_set.reset_mock()

    broken_mod = SimpleNamespace(
        __doc__="Broken tool",
        mount=MagicMock(side_effect=RuntimeError("mount exploded")),
        start=MagicMock(),
    )
    broken_prog = Main_Menu.Program(12, broken_mod, "Broken Tool", "Sub", "#00a7a3")

    app.open_embedded(broken_prog)

    app.menu_frame.pack_forget.assert_called_once()
    assert app.tool_host_frame is None
    assert app.active_view is None
    assert app.active_program is None
    assert app.active_tool_menu is None
    assert swap_calls[-1] == (app.menu_bar, None)
    app.menu_frame.pack.assert_called_once_with(fill=fake_tk.BOTH, expand=True)
    root.focus_set.assert_called()
    showerror_mock.assert_called_once()
    assert showerror_mock.call_args.kwargs.get("parent") is root
    assert "mount exploded" in showerror_mock.call_args.args[1]


# ---------------------------------------------------------------------------
# Headless import & standard tool view contract tests
# ---------------------------------------------------------------------------


def test_secondary_tools_view_contract_and_no_nested_mainloop(monkeypatch):
    fake_tk = _fake_tk_module()
    modules = [
        Nether_Tree_Farm_Layout_Efficiency_Calculator,
        Nether_Tree_Farm_Rates_Calculator,
        Chart_Display,
    ]
    for mod in modules:
        monkeypatch.setattr(mod, "tk", fake_tk)
        if hasattr(mod, "Menu"):
            monkeypatch.setattr(mod, "Menu", fake_tk.Menu)
        monkeypatch.setattr(mod, "set_title_and_icon", MagicMock())
        monkeypatch.setattr(mod, "place_window_safely", MagicMock())
        monkeypatch.setattr(mod, "swap_window_menu", MagicMock())
        monkeypatch.setattr(mod, "get_ui_scale", lambda _w=None: 1.0)
        monkeypatch.setattr(mod, "create_view_header", lambda parent, title, on_back=None: fake_tk.Frame(parent))
        if hasattr(mod, "ToolTip"):
            monkeypatch.setattr(mod, "ToolTip", MagicMock())
        if hasattr(mod, "bind_canvas_mousewheel"):
            monkeypatch.setattr(mod, "bind_canvas_mousewheel", lambda _s, _c: MagicMock())

    root = fake_tk.Tk()
    for mod in modules:
        container = fake_tk.Frame(root)
        view = mod.mount(container, host_window=root, embedded=True, on_back=lambda: None)
        assert {"menu", "cleanup", "title", "size", "minsize"}.issubset(view.keys())
        assert callable(view["cleanup"])
        assert isinstance(view["title"], str) and view["title"]
        assert isinstance(view["size"], tuple) and len(view["size"]) == 2
        assert isinstance(view["minsize"], tuple) and len(view["minsize"]) == 2
        view["cleanup"]()

        child = mod.start(root)
        child.mainloop.assert_not_called()
        assert any(call_args[0][0] == "WM_DELETE_WINDOW" for call_args in child.protocol.call_args_list)


def test_layout_efficiency_cleanup_cancels_pending_poll_job(monkeypatch):
    fake_tk = _fake_tk_module()
    mod = Nether_Tree_Farm_Layout_Efficiency_Calculator
    monkeypatch.setattr(mod, "tk", fake_tk)
    monkeypatch.setattr(mod, "set_title_and_icon", MagicMock())
    monkeypatch.setattr(mod, "get_ui_scale", lambda _w=None: 1.0)
    monkeypatch.setattr(mod, "create_view_header", lambda parent, title, on_back=None: fake_tk.Frame(parent))
    monkeypatch.setattr(mod.filedialog, "askopenfilename", lambda **_kw: "sample_layout.litematic")
    monkeypatch.setattr(mod.threading, "Thread", MagicMock())

    root = fake_tk.Tk()
    container = fake_tk.Frame(root)
    container.after.return_value = "poll_token_42"

    view = mod.mount(container, host_window=root, embedded=True, on_back=lambda: None)

    # Cleanup before any poll is scheduled should not call after_cancel
    view["cleanup"]()
    container.after_cancel.assert_not_called()

    # Trigger Select Schematic button command to schedule poll_job
    select_cmd = fake_tk.Button.call_args.kwargs["command"]
    select_cmd()
    container.after.assert_called_once()

    # Cleanup cancels the scheduled poll_job once and clears it
    view["cleanup"]()
    container.after_cancel.assert_called_once_with("poll_token_42")

    # Second cleanup is idempotent
    view["cleanup"]()
    container.after_cancel.assert_called_once_with("poll_token_42")


def test_main_menu_persists_and_restores_tool_states_across_back_to_menu(monkeypatch):
    fake_tk = _fake_tk_module()
    monkeypatch.setattr(Main_Menu, "tk", fake_tk)
    monkeypatch.setattr(Main_Menu, "set_title_and_icon", MagicMock())
    monkeypatch.setattr(Main_Menu, "get_ui_scale", lambda _w=None: 1.0)
    monkeypatch.setattr(Main_Menu, "load_cropped_banner", lambda _p: None)
    monkeypatch.setattr(Main_Menu, "swap_window_menu", lambda w, m=None, prev_menu=None: m)

    root = fake_tk.Tk()
    app = Main_Menu.MainMenuApp(root)

    seen_saved_states = []
    call_order = []

    def _stateful_mount(container, *, host_window, embedded=True, on_back=None, saved_state=None):
        seen_saved_states.append(saved_state)
        return {
            "menu": None,
            "cleanup": lambda: call_order.append("cleanup"),
            "get_state": lambda: (call_order.append("get_state"), {"answer": 42})[1],
            "title": "Stateful Tool",
            "size": (500, 400),
            "minsize": (400, 300),
        }

    stateful_mod = SimpleNamespace(__doc__="Stateful", mount=_stateful_mount, start=MagicMock())
    stateful_prog = Main_Menu.Program(77, stateful_mod, "Stateful", "Sub", "#00a7a3")

    app.open_embedded(stateful_prog)
    assert seen_saved_states == [None]

    app.back_to_menu()
    assert call_order == ["get_state", "cleanup"]
    assert app.tool_states[77] == {"answer": 42}

    app.open_embedded(stateful_prog)
    assert seen_saved_states == [None, {"answer": 42}]
    app.back_to_menu()

    # Tools without saved_state parameter still mount cleanly
    def _legacy_mount(container, *, host_window, embedded=True, on_back=None):
        return {
            "menu": None,
            "cleanup": lambda: None,
            "title": "Legacy Signature",
            "size": (500, 400),
            "minsize": (400, 300),
        }

    legacy_prog = Main_Menu.Program(
        78,
        SimpleNamespace(__doc__="No saved_state", mount=_legacy_mount, start=MagicMock()),
        "Legacy",
    )
    app.open_embedded(legacy_prog)
    assert app.active_program is legacy_prog
    app.back_to_menu()


def test_rates_calculator_state_round_trip_and_font_scaling(monkeypatch):
    mod = Nether_Tree_Farm_Rates_Calculator
    fake_tk = _fake_tk_module()
    created_labels = []
    created_entries = []
    created_menus = []
    orig_label = fake_tk.Label.side_effect
    orig_entry = fake_tk.Entry.side_effect
    orig_menu = fake_tk.Menu.side_effect

    def _cap_label(*args, **kwargs):
        w = orig_label(*args, **kwargs)
        w._kwargs = kwargs
        created_labels.append(w)
        return w

    def _cap_entry(*args, **kwargs):
        w = orig_entry(*args, **kwargs)
        w._kwargs = kwargs
        created_entries.append(w)
        return w

    def _cap_menu(*args, **kwargs):
        m = orig_menu(*args, **kwargs)
        created_menus.append(m)
        return m

    fake_tk.Label.side_effect = _cap_label
    fake_tk.Entry.side_effect = _cap_entry
    fake_tk.Menu.side_effect = _cap_menu

    monkeypatch.setattr(mod, "tk", fake_tk)
    monkeypatch.setattr(mod, "set_title_and_icon", MagicMock())
    monkeypatch.setattr(mod, "get_ui_scale", lambda _w=None: 1.0)
    monkeypatch.setattr(mod, "create_view_header", lambda parent, title, on_back=None: fake_tk.Frame(parent))
    monkeypatch.setattr(mod, "ToolTip", MagicMock())
    monkeypatch.setattr(mod.helpers, "get_font_scale_factor", lambda: 1.2, raising=False)

    fake_rates = {
        "stem_rates": 1234.567,
        "shroom_rates": 56.789,
        "wart_rates": 432.111,
        "fungus": 900.0,
        "bm_produced": 45.0,
        "bm_used": 2500.0,
        "bm_required": 2455.0,
        "stem_eff": 0.75,
        "shroom_eff": 0.25,
        "wart_eff": 0.5,
        "total_rates": 1723.467,
    }
    compute_spy = MagicMock(return_value=fake_rates)
    monkeypatch.setattr(mod, "compute_rates", compute_spy)

    root = fake_tk.Tk()
    container1 = fake_tk.Frame(root)
    view1 = mod.mount(container1, host_window=root, embedded=True, on_back=lambda: None)

    # Verify font scaling applied (base 10 * 1.2 = 12)
    assert any(lbl._kwargs.get("font") == ("Segoe UI", 12) for lbl in created_labels)

    # Set custom values via the bound StringVars/BooleanVars/dp menu
    entry_vars = [e._kwargs["textvariable"] for e in created_entries]
    entry_vars[0].set("7")
    entry_vars[1].set("8")
    entry_vars[2].set("12")
    entry_vars[3].set("16")
    entry_vars[4].set("15")
    entry_vars[5].set("2")

    check_vars = [c.kwargs["variable"] for c in fake_tk.Checkbutton.call_args_list]
    check_vars[0].set(True)   # layer2_dispenser_val
    check_vars[1].set(True)   # infinite_dispenser_val

    dp_cmds = {}
    for m in created_menus:
        for call in m.add_radiobutton.call_args_list:
            dp_cmds[call.kwargs.get("value")] = call.kwargs.get("command")
    dp_cmds[3]()

    assert view1["accept_dropped_schematic_paths"](["C:/farms/restored_farm.litematic"]) is True
    calc_btn_cmd = [c.kwargs["command"] for c in fake_tk.Button.call_args_list if c.kwargs.get("text") == "Calculate!"][0]
    calc_btn_cmd()

    state = view1["get_state"]()
    assert state["dp"] == 3
    assert state["dispenser_val"] == "7"
    assert state["dispenser_period_val"] == "8"
    assert state["hat_period_val"] == "12"
    assert state["trunk_period_val"] == "16"
    assert state["trunk_height_val"] == "15"
    assert state["trunk_start_val"] == "2"
    assert state["layer2_dispenser_val"] is True
    assert state["infinite_dispenser_val"] is True
    assert state["schematic_path_val"] == "C:/farms/restored_farm.litematic"
    assert state["last_rates"] == fake_rates
    view1["cleanup"]()

    # Restore into a fresh mount without calling compute_rates again
    compute_spy.reset_mock()
    created_labels.clear()
    created_entries.clear()
    fake_tk.Checkbutton.reset_mock()

    container2 = fake_tk.Frame(root)
    view2 = mod.mount(container2, host_window=root, embedded=True, on_back=lambda: None, saved_state=state)
    compute_spy.assert_not_called()

    restored_entry_vals = [e._kwargs["textvariable"].get() for e in created_entries]
    assert restored_entry_vals == ["7", "8", "12", "16", "15", "2"]
    restored_checks = [c.kwargs["variable"].get() for c in fake_tk.Checkbutton.call_args_list]
    assert restored_checks == [True, True]

    pill_lbl = [l for l in created_labels if "Schematic:" in str(l._kwargs.get("text", ""))][0]
    pill_lbl.configure.assert_any_call(text="Schematic: restored_farm", fg=mod.col.fg)
    output_zero_lbls = [l for l in created_labels if l._kwargs.get("text") == "0"]
    assert any(
        call.kwargs.get("text") == "1234.567"
        for lbl in output_zero_lbls
        for call in lbl.configure.call_args_list
    )
    assert view2["get_state"]() == state
    view2["cleanup"]()


def test_layout_efficiency_state_round_trip(monkeypatch):
    mod = Nether_Tree_Farm_Layout_Efficiency_Calculator
    fake_tk = _fake_tk_module()
    created_labels = []
    orig_label = fake_tk.Label.side_effect

    def _cap_label(*args, **kwargs):
        w = orig_label(*args, **kwargs)
        w._kwargs = kwargs
        created_labels.append(w)
        return w

    fake_tk.Label.side_effect = _cap_label
    monkeypatch.setattr(mod, "tk", fake_tk)
    monkeypatch.setattr(mod, "set_title_and_icon", MagicMock())
    monkeypatch.setattr(mod, "get_ui_scale", lambda _w=None: 1.0)
    monkeypatch.setattr(mod, "create_view_header", lambda parent, title, on_back=None: fake_tk.Frame(parent))

    saved_state = {
        "schematic_path": "C:/layouts/test_vrm.litematic",
        "dp": 3,
        "stats": (12.3456, 3.4567, 45.6789, 0.5, 0.25, 0.75),
        "vrm_counts": (10, 20, 30, 40),
    }

    root = fake_tk.Tk()
    container = fake_tk.Frame(root)
    view = mod.mount(container, host_window=root, embedded=True, on_back=lambda: None, saved_state=saved_state)

    state_out = view["get_state"]()
    assert state_out["schematic_path"] == "C:/layouts/test_vrm.litematic"
    assert state_out["dp"] == 3
    assert state_out["stats"] == saved_state["stats"]
    assert state_out["vrm_counts"] == saved_state["vrm_counts"]

    schem_lbl = [l for l in created_labels if l._kwargs.get("text") == "Schematic: None"][0]
    schem_lbl.configure.assert_any_call(text="Schematic: test_vrm")

    dash_labels = [l for l in created_labels if l._kwargs.get("text") == "—"]
    configured_texts = [l.configure.call_args.kwargs["text"] for l in dash_labels]
    assert "12.346" in configured_texts
    assert "50.0%" in configured_texts
    assert "40" in configured_texts
    view["cleanup"]()


def test_schematic_validation_detects_missing_nylium_and_concrete(tmp_path):
    from litemapy import BlockState, Region, Schematic
    from src.assets import helpers

    def _save(reg, name: str) -> str:
        out = tmp_path / name
        schem = Schematic(name=name, author="test", description="", regions={"main": reg})
        schem.save(str(out))
        return str(out)

    # 1. Existing 7x27x7 full_vrm0_layout.litematic stays valid
    full_path = helpers.resource_path("src/assets/full_vrm0_layout.litematic")
    rates_27 = helpers.schem_layout_to_rates_data(full_path, 1.0, 1.0)
    eff_27 = helpers.schem_layout_to_efficiency_and_vrms(full_path)
    assert rates_27[0] > 0.0 and eff_27.vrm0s > 0

    # 2. Valid 7x28x7 with center nylium at (3, 0, 3) + concrete above matches 7x27x7
    r27 = Region(0, 0, 0, 7, 27, 7)
    r27[3, 0, 3] = BlockState("minecraft:red_concrete")
    r27[3, 1, 3] = BlockState("minecraft:red_concrete")
    p27 = _save(r27, "valid_7x27x7.litematic")

    r28 = Region(0, 0, 0, 7, 28, 7)
    r28[3, 0, 3] = BlockState("minecraft:crimson_nylium")
    r28[3, 1, 3] = BlockState("minecraft:red_concrete")
    r28[3, 2, 3] = BlockState("minecraft:red_concrete")
    p28 = _save(r28, "valid_7x28x7.litematic")

    assert helpers.schem_layout_to_rates_data(p28, 1.0, 1.0) == pytest.approx(
        helpers.schem_layout_to_rates_data(p27, 1.0, 1.0)
    )
    assert helpers.schem_layout_to_efficiency_and_vrms(p28).avg_stems == pytest.approx(
        helpers.schem_layout_to_efficiency_and_vrms(p27).avg_stems
    )

    # 3. 7x28x7 missing nylium at (3, 0, 3) -> ValueError
    r28_no_nylium = Region(0, 0, 0, 7, 28, 7)
    r28_no_nylium[3, 1, 3] = BlockState("minecraft:red_concrete")
    p_no_ny = _save(r28_no_nylium, "missing_nylium.litematic")
    with pytest.raises(ValueError, match="missing Crimson or Warped Nylium"):
        helpers.schem_layout_to_rates_data(p_no_ny, 1.0, 1.0)
    with pytest.raises(ValueError, match="missing Crimson or Warped Nylium"):
        helpers.schem_layout_to_efficiency_and_vrms(p_no_ny)

    # 4. 7x27x7 containing nylium (misaligned bottom layer) -> ValueError
    r27_bad_nylium = Region(0, 0, 0, 7, 27, 7)
    r27_bad_nylium[3, 0, 3] = BlockState("minecraft:warped_nylium")
    r27_bad_nylium[3, 1, 3] = BlockState("minecraft:red_concrete")
    p_bad_ny = _save(r27_bad_nylium, "misaligned_nylium.litematic")
    with pytest.raises(ValueError, match="unexpected Nylium"):
        helpers.schem_layout_to_rates_data(p_bad_ny, 1.0, 1.0)

    # 5. Missing encoded concrete (e.g. netherrack / air only) -> ValueError
    r28_no_conc = Region(0, 0, 0, 7, 28, 7)
    r28_no_conc[3, 0, 3] = BlockState("minecraft:crimson_nylium")
    r28_no_conc[3, 1, 3] = BlockState("minecraft:netherrack")
    p_no_conc = _save(r28_no_conc, "missing_concrete.litematic")
    with pytest.raises(ValueError, match="missing encoded concrete"):
        helpers.schem_layout_to_efficiency_and_vrms(p_no_conc)

    # 6. Wrong schematic size -> ValueError
    r_bad_size = Region(0, 0, 0, 5, 27, 5)
    r_bad_size[2, 0, 2] = BlockState("minecraft:red_concrete")
    p_bad_size = _save(r_bad_size, "wrong_size.litematic")
    with pytest.raises(ValueError, match="Invalid schematic dimensions"):
        helpers.schem_layout_to_rates_data(p_bad_size, 1.0, 1.0)


def test_resizing_main_window_does_not_move_it_unless_it_would_leave_the_screen():
    """winfo_x/y include title-bar offsets, so re-applying them on each resize made the window creep."""
    import Main_Menu

    app = MagicMock()
    bounds = (0, 0, 1920, 1080)
    Main_Menu.MainMenuApp._resize_window(app, 800, 600, 1920, 1080, 201, 140, bounds)
    app._set_size_in_place.assert_called_with("800x600")
    Main_Menu.MainMenuApp._resize_window(app, 800, 600, 1920, 1080, 1800, 140, bounds)
    app.root.geometry.assert_called_with("800x600+1104+140")


def test_window_is_moved_back_when_the_window_manager_shifts_it_on_resize():
    import Main_Menu

    app = MagicMock(_closing=False, _position_target=(500, 400))
    app.root.winfo_rootx.return_value, app.root.winfo_rooty.return_value = 468, 368
    app.root.geometry.return_value = "800x600+430+310"
    Main_Menu.MainMenuApp._hold_position(app, 4)
    app.root.geometry.assert_called_with("+462+342")


def test_font_and_language_changes_are_routed_to_the_main_window():
    """Tools ask for a live rebuild, and only show a message if nothing can do it."""
    from src.assets import helpers

    asked = []
    helpers.set_ui_reload_handler(None)
    assert helpers.request_ui_reload() is False
    helpers.set_ui_reload_handler(lambda source: asked.append(source) or True)
    try:
        assert helpers.request_ui_reload("menu") is True
        assert asked == ["menu"]
    finally:
        helpers.set_ui_reload_handler(None)


def test_ui_scaling_brings_windows_and_linux_together():
    from src.assets.helpers import target_tk_scaling

    base = 96 / 72
    # 150% Windows display is trimmed a little, 100% is left alone
    assert target_tk_scaling(2.0, 1440, "win32") == pytest.approx(1.8)
    assert target_tk_scaling(base, 1080, "win32") == pytest.approx(base)
    # Linux at 96 DPI matches that on 1440p, and grows less on smaller screens
    assert target_tk_scaling(base, 1440, "linux") == pytest.approx(1.8, abs=0.01)
    assert target_tk_scaling(base, 1080, "linux") == pytest.approx(base * 1.18)
    # an already larger Linux scaling is never reduced
    assert target_tk_scaling(2.5, 1440, "linux") == 2.5


def test_side_buttons_and_forward_navigation():
    """Back returns to the menu; forward (and Alt+Right) reopens the last tool, only from the menu."""
    import Main_Menu

    app = MagicMock()
    app.active_view, app.last_program = None, "rates"
    Main_Menu.MainMenuApp._on_forward(app)
    app.open_embedded.assert_called_once_with("rates")
    app.active_view = {"open": True}
    assert Main_Menu.MainMenuApp._on_forward(app) is None
    app.open_embedded.assert_called_once()

    for number, method in ((8, app._on_alt_left), (9, app._on_forward)):
        Main_Menu.MainMenuApp._on_side_button(app, MagicMock(num=number))
        method.assert_called_once()
    assert Main_Menu.MainMenuApp._on_side_button(app, MagicMock(num=1)) is None


def test_language_change_rebuilds_separate_tool_windows_and_keeps_their_state():
    import tkinter as tk

    from src import Trunk_Distribution_Calculator as trunk
    from src.assets import helpers, i18n

    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip("needs a display")
    previous = i18n.get_language()
    try:
        i18n.set_language("en")
        window = trunk.start(root)
        entry = next(w for w in _walk(window) if w.winfo_class() == "Entry")
        entry.delete(0, "end")
        entry.insert(0, "5")
        i18n.set_language("de")
        assert helpers.request_ui_reload(window) is True  # no "restart to apply" prompt
        root.update()
        assert window._active_click_menu_bar.get_menus()[1].entrycget(1, "label") == "Sprache"
        assert next(w for w in _walk(window) if w.winfo_class() == "Entry").get() == "5"
    finally:
        i18n.set_language(previous)
        root.destroy()


def _walk(widget):
    yield widget
    for child in widget.winfo_children():
        yield from _walk(child)
