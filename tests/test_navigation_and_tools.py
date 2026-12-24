"""Unit and headless UI contract tests for stemlight and secondary tools."""

import importlib
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

import stemlight
from src.ui import chart_viewer, vrm_decoder
from src.ui.playerful import rates_calculator
from src.core import constants as const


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

def _rates(**overrides):
    params = dict(dispensers=3, dispenser_period=4, hat_period=4, trunk_period=4, trunk_height=1,
                  layer2_dispenser=False, trunk_start=1, infinite_dispensers=False)
    params.update(overrides)
    return rates_calculator.compute_rates(**params)


def test_compute_rates():
    r1 = _rates()
    expected_growth = 1.0 - (1.0 - const.FUNG_GROWTH_CHANCE) ** 3
    expected_fungus = expected_growth * const.TICKS_PER_HR / 4.0
    assert r1["fungus"] == pytest.approx(expected_fungus)
    assert r1["stem_rates"] == pytest.approx(expected_fungus * 1.0)
    assert r1["stem_eff"] == pytest.approx(1.0 / const.AVG_STEMS)
    assert _rates(trunk_start=0) == pytest.approx(r1)  # layer 0 is clamped to layer 1

    # a stem blocks replanting until the trunk is harvested, so 1 dispenser gets 1 - 0.6^firings trees per harvest
    for trunk_period, stems in ((2, 7200), (4, 7200), (6, 6240), (8, 5760)):
        assert _rates(dispensers=1, trunk_period=trunk_period)["stem_rates"] == pytest.approx(stems)

    inf_rates = _rates(dispensers=0, hat_period=8, trunk_period=8, trunk_height=5, infinite_dispensers=True)
    expected_stems_5 = sum(const.CUML_TRUNK_DIST[0:5])
    assert inf_rates["fungus"] == pytest.approx(const.TICKS_PER_HR / 8.0)
    assert inf_rates["stem_rates"] == pytest.approx(const.TICKS_PER_HR / 8.0 * expected_stems_5)
    assert inf_rates["stem_eff"] == pytest.approx(expected_stems_5 / const.AVG_STEMS)

    # a layer-2 dispenser costs the second trunk layer once per tree
    no_l2 = _rates(trunk_period=8, trunk_height=5)
    with_l2 = _rates(trunk_period=8, trunk_height=5, layer2_dispenser=True)
    assert no_l2["stem_rates"] - with_l2["stem_rates"] == pytest.approx(no_l2["fungus"] * const.CUML_TRUNK_DIST[1])

    # A full layout matches harvesting every trunk layer and is 100% at any periods. A hat block stays until
    # harvested, so later trees can't fill it again, and hat harvests between trunk harvests split a tree's chances
    from src.core import settings
    full_path = settings.resource_path("src/assets/full_vrm0_layout.litematic")
    all_layers = _rates(dispensers=1, trunk_period=8, trunk_height=26)["stem_rates"]
    for hat_period, shrooms, warts in ((8, 11703.8870784, 362693.2233968640), (16, 11631.620868335, 339446.7627029386),
                                       (6, 11692.595483077, 359060.9639134382)):
        full = _rates(dispensers=1, trunk_period=8, hat_period=hat_period, schematic_path=full_path)
        assert (full["stem_rates"], full["shroom_rates"], full["wart_rates"]) == pytest.approx((all_layers, shrooms, warts))
        assert (full["stem_eff"], full["shroom_eff"], full["wart_eff"]) == pytest.approx((1.0, 1.0, 1.0))

    for bad in ({"dispenser_period": 0}, {"dispenser_period": -4}, {"hat_period": 0}, {"trunk_period": -1},
                {"dispensers": -1}, {"hat_period": 997, "trunk_period": 1009}):
        with pytest.raises(ValueError):
            _rates(**bad)


# ---------------------------------------------------------------------------
# stemlight banner, click dispatch, and navigation tests
# ---------------------------------------------------------------------------


def test_window_geometry_clamping_and_resizing_in_place():
    geom = stemlight.clamp_window_geometry(2000, 1200, 1000, 800, x=900, y=750)
    w_h, x_str, y_str = geom.split("+")
    w, h = map(int, w_h.split("x"))
    assert (w, h) == (920, 720)
    assert 0 <= int(x_str) <= 1000 - w and 0 <= int(y_str) <= 800 - h

    # winfo_x/y include title-bar offsets, so re-applying them on each resize made the window creep
    app = MagicMock()
    bounds = (0, 0, 1920, 1080)
    stemlight.MainMenuApp._resize_window(app, 800, 600, 1920, 1080, 201, 140, bounds)
    app._set_size_in_place.assert_called_with("800x600")
    stemlight.MainMenuApp._resize_window(app, 800, 600, 1920, 1080, 1800, 140, bounds)
    app.root.geometry.assert_called_with("800x600+1104+140")

    # a window the window manager shifted on resize is moved back
    app = MagicMock(_closing=False, _position_target=(500, 400))
    app.root.winfo_rootx.return_value, app.root.winfo_rooty.return_value = 468, 368
    app.root.geometry.return_value = "800x600+430+310"
    stemlight.MainMenuApp._hold_position(app, 4)
    app.root.geometry.assert_called_with("+462+342")


def test_main_menu_card_clicks_launch_once_and_coming_soon_only_notifies(monkeypatch):
    fake_tk = _fake_tk_module()
    monkeypatch.setattr(stemlight, "tk", fake_tk)
    monkeypatch.setattr(stemlight, "set_title_and_icon", MagicMock())
    monkeypatch.setattr(stemlight, "get_ui_scale", lambda _w=None: 1.0)
    monkeypatch.setattr(stemlight, "load_cropped_banner", lambda _p: None)

    root = fake_tk.Tk()
    app = stemlight.MainMenuApp(root)

    # "Coming soon" tiles only show a notice, whichever way they are clicked
    showinfo = MagicMock()
    monkeypatch.setattr(stemlight.messagebox, "showinfo", showinfo)
    fake_tk.Toplevel.reset_mock()
    soon = next(p for p in app.programs if p.label == "Dual Core Tools")
    assert soon.description == stemlight.COMING_SOON
    card = fake_tk.Frame()
    app._bind_card_interactions(card, [card], [card], soon)
    for sequence, state in (("<ButtonRelease-1>", 0), ("<ButtonRelease-1>", stemlight.CTRL_STATE_MASK),
                            ("<Button-2>", 0), ("<Return>", 0)):
        showinfo.reset_mock()
        for fn in card._test_bindings[sequence]:
            fn(SimpleNamespace(state=state))
        showinfo.assert_called_once_with("Dual Core Tools", stemlight.COMING_SOON, parent=root)
    assert app.active_view is None and app.tool_host_frame is None
    fake_tk.Toplevel.assert_not_called()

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
        fn(SimpleNamespace(state=stemlight.CTRL_STATE_MASK))
    assert embedded_calls == [target_prog]
    assert popup_calls == [target_prog]

    # Middle click -> new_window ONLY
    for fn in test_card._test_bindings["<Button-2>"]:
        fn(SimpleNamespace(state=0))
    assert embedded_calls == [target_prog]
    assert popup_calls == [target_prog, target_prog]


def test_release_link_goes_to_this_versions_release_only_if_it_exists(monkeypatch):
    from src.core import releases

    def _urlopen(request, timeout):
        if not request.full_url.endswith("/releases/tags/v1.2.0"):
            raise OSError("HTTP Error 404")
        return MagicMock()

    monkeypatch.setattr(releases.urllib.request, "urlopen", _urlopen)
    assert releases.release_page_url(" v1.2.0") == releases.RELEASES_URL + "/tag/v1.2.0"
    assert releases.release_page_url(" v9.9.9") == releases.RELEASES_URL


def test_update_check_offers_only_newer_full_releases(monkeypatch):
    import io
    import json
    from src.core import releases

    def _published(*tags):
        body = json.dumps([{"tag_name": tag, "prerelease": False, "draft": False} for tag in tags]).encode()
        monkeypatch.setattr(releases.urllib.request, "urlopen", lambda *_a, **_k: io.BytesIO(body))

    _published("v1.1.12-beta", "v1.0.0", "v0.3.2-alpha")  # betas aren't flagged as such on GitHub
    assert releases.newer_release(" v1.0.0") is None
    _published("v1.9.0", "v1.10.0", "v2.0.0-beta")
    assert releases.newer_release(" v1.0.0") == "v1.10.0"
    # a pre-release is offered its own full release or higher, never an older one
    for tags, offered in ((("v0.9.9", "v1.0.0-rc2"), None), (("v1.0.0",), "v1.0.0"), (("v1.0.1", "v1.0.0"), "v1.0.1")):
        _published(*tags)
        assert releases.newer_release(" v1.0.0-rc1") == offered
    assert releases.newer_release(" dev") is None
    monkeypatch.setattr(releases.urllib.request, "urlopen", MagicMock(side_effect=OSError("offline")))
    assert releases.newer_release(" v1.0.0") is None


def test_main_menu_embedded_mount_back_and_close_cleanup(monkeypatch):
    fake_tk = _fake_tk_module()
    monkeypatch.setattr(stemlight, "tk", fake_tk)
    monkeypatch.setattr(stemlight, "set_title_and_icon", MagicMock())
    monkeypatch.setattr(stemlight, "get_ui_scale", lambda _w=None: 1.0)
    monkeypatch.setattr(stemlight, "load_cropped_banner", lambda _p: None)
    swap_calls = []
    monkeypatch.setattr(
        stemlight,
        "swap_window_menu",
        lambda win, new_m=None, prev_menu=None: swap_calls.append((new_m, prev_menu)) or new_m,
    )

    root = fake_tk.Tk()
    app = stemlight.MainMenuApp(root)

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
    prog = stemlight.Program(10, fake_module, "Fake Tool", "Sub", "#00a7a3")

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
    legacy_prog = stemlight.Program(11, legacy_mod, "Legacy")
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
    monkeypatch.setattr(stemlight, "tk", fake_tk)
    monkeypatch.setattr(stemlight, "set_title_and_icon", MagicMock())
    monkeypatch.setattr(stemlight, "get_ui_scale", lambda _w=None: 1.0)
    monkeypatch.setattr(stemlight, "load_cropped_banner", lambda _p: None)

    showerror_mock = MagicMock()
    monkeypatch.setattr(stemlight.messagebox, "showerror", showerror_mock)

    swap_calls = []
    monkeypatch.setattr(
        stemlight,
        "swap_window_menu",
        lambda win, new_m=None, prev_menu=None: swap_calls.append((new_m, prev_menu)) or new_m,
    )

    root = fake_tk.Tk()
    app = stemlight.MainMenuApp(root)
    app.menu_frame.pack.reset_mock()
    app.menu_frame.pack_forget.reset_mock()
    root.focus_set.reset_mock()

    broken_mod = SimpleNamespace(
        __doc__="Broken tool",
        mount=MagicMock(side_effect=RuntimeError("mount exploded")),
        start=MagicMock(),
    )
    broken_prog = stemlight.Program(12, broken_mod, "Broken Tool", "Sub", "#00a7a3")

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


def test_failed_mount_with_saved_state_is_retried_without_it(monkeypatch):
    fake_tk = _fake_tk_module()
    monkeypatch.setattr(stemlight, "tk", fake_tk)
    monkeypatch.setattr(stemlight, "set_title_and_icon", MagicMock())
    monkeypatch.setattr(stemlight, "get_ui_scale", lambda _w=None: 1.0)
    monkeypatch.setattr(stemlight, "load_cropped_banner", lambda _p: None)
    monkeypatch.setattr(stemlight, "swap_window_menu", lambda win, new_m=None, prev_menu=None: new_m)
    monkeypatch.setattr(stemlight.messagebox, "showerror", MagicMock())

    root = fake_tk.Tk()
    app = stemlight.MainMenuApp(root)
    seen_states = []

    def flaky_mount(container, saved_state=None, **_kw):
        seen_states.append(saved_state)
        stemlight.all_program_instances[9999] = object()  # what a half-built tool leaves behind
        if saved_state is not None:
            raise RuntimeError("corrupt state")
        return {"menu": None, "cleanup": lambda: None, "title": "Flaky"}

    prog = stemlight.Program(77, SimpleNamespace(__doc__="x", mount=flaky_mount, start=MagicMock()), "Flaky", "S", "#fff")
    app.tool_states[77] = {"bad": True}
    try:
        app.open_embedded(prog)
    finally:
        stemlight.all_program_instances.pop(9999, None)

    assert seen_states == [{"bad": True}, None]
    assert 77 not in app.tool_states
    assert app.active_program is prog


# ---------------------------------------------------------------------------
# Headless import & standard tool view contract tests
# ---------------------------------------------------------------------------


def test_secondary_tools_view_contract_and_no_nested_mainloop(monkeypatch):
    fake_tk = _fake_tk_module()
    modules = [
        vrm_decoder,
        rates_calculator,
        chart_viewer,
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
    mod = vrm_decoder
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
    monkeypatch.setattr(stemlight, "tk", fake_tk)
    monkeypatch.setattr(stemlight, "set_title_and_icon", MagicMock())
    monkeypatch.setattr(stemlight, "get_ui_scale", lambda _w=None: 1.0)
    monkeypatch.setattr(stemlight, "load_cropped_banner", lambda _p: None)
    monkeypatch.setattr(stemlight, "swap_window_menu", lambda w, m=None, prev_menu=None: m)

    root = fake_tk.Tk()
    app = stemlight.MainMenuApp(root)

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
    stateful_prog = stemlight.Program(77, stateful_mod, "Stateful", "Sub", "#00a7a3")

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

    legacy_prog = stemlight.Program(
        78,
        SimpleNamespace(__doc__="No saved_state", mount=_legacy_mount, start=MagicMock()),
        "Legacy",
    )
    app.open_embedded(legacy_prog)
    assert app.active_program is legacy_prog
    app.back_to_menu()


def test_rates_calculator_state_round_trip(monkeypatch):
    mod = rates_calculator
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
    mod = vrm_decoder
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
    assert "50.000%" in configured_texts
    assert "40.000" in configured_texts
    view["cleanup"]()


def test_schematic_validation_detects_missing_nylium_and_concrete(tmp_path):
    from litemapy import BlockState, Region, Schematic
    from src.core import settings
    from src.model import vrm

    def _save(reg, name: str) -> str:
        out = tmp_path / name
        schem = Schematic(name=name, author="test", description="", regions={"main": reg})
        schem.save(str(out))
        return str(out)

    # 1. Existing 7x27x7 full_vrm0_layout.litematic stays valid
    full_path = settings.resource_path("src/assets/full_vrm0_layout.litematic")
    rates_27 = vrm.schem_layout_to_rates_data(full_path)
    eff_27 = vrm.schem_layout_to_efficiency_and_vrms(full_path)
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

    assert vrm.schem_layout_to_rates_data(p28) == pytest.approx(
        vrm.schem_layout_to_rates_data(p27)
    )
    assert vrm.schem_layout_to_efficiency_and_vrms(p28).avg_stems == pytest.approx(
        vrm.schem_layout_to_efficiency_and_vrms(p27).avg_stems
    )

    # 3. 7x28x7 missing nylium at (3, 0, 3) -> ValueError
    r28_no_nylium = Region(0, 0, 0, 7, 28, 7)
    r28_no_nylium[3, 1, 3] = BlockState("minecraft:red_concrete")
    p_no_ny = _save(r28_no_nylium, "missing_nylium.litematic")
    with pytest.raises(ValueError, match="missing Crimson or Warped Nylium"):
        vrm.schem_layout_to_rates_data(p_no_ny)
    with pytest.raises(ValueError, match="missing Crimson or Warped Nylium"):
        vrm.schem_layout_to_efficiency_and_vrms(p_no_ny)

    # 4. 7x27x7 containing nylium (misaligned bottom layer) -> ValueError
    r27_bad_nylium = Region(0, 0, 0, 7, 27, 7)
    r27_bad_nylium[3, 0, 3] = BlockState("minecraft:warped_nylium")
    r27_bad_nylium[3, 1, 3] = BlockState("minecraft:red_concrete")
    p_bad_ny = _save(r27_bad_nylium, "misaligned_nylium.litematic")
    with pytest.raises(ValueError, match="unexpected Nylium"):
        vrm.schem_layout_to_rates_data(p_bad_ny)

    # 5. Missing encoded concrete (e.g. netherrack / air only) -> ValueError
    r28_no_conc = Region(0, 0, 0, 7, 28, 7)
    r28_no_conc[3, 0, 3] = BlockState("minecraft:crimson_nylium")
    r28_no_conc[3, 1, 3] = BlockState("minecraft:netherrack")
    p_no_conc = _save(r28_no_conc, "missing_concrete.litematic")
    with pytest.raises(ValueError, match="missing encoded concrete"):
        vrm.schem_layout_to_efficiency_and_vrms(p_no_conc)

    # 6. Wrong schematic size -> ValueError
    r_bad_size = Region(0, 0, 0, 5, 27, 5)
    r_bad_size[2, 0, 2] = BlockState("minecraft:red_concrete")
    p_bad_size = _save(r_bad_size, "wrong_size.litematic")
    with pytest.raises(ValueError, match="Invalid schematic dimensions"):
        vrm.schem_layout_to_rates_data(p_bad_size)


def test_ui_scaling_brings_windows_and_linux_together():
    from src.ui.common.helpers import target_tk_scaling

    base = 96 / 72
    # 150% Windows display is trimmed a little, 100% is left alone
    assert target_tk_scaling(2.0, 1440, "win32") == pytest.approx(1.8)
    assert target_tk_scaling(base, 1080, "win32") == pytest.approx(base)
    # Linux at 96 DPI matches that on 1440p, and grows less on smaller screens
    assert target_tk_scaling(base, 1440, "linux") == pytest.approx(1.8, abs=0.01)
    assert target_tk_scaling(base, 1080, "linux") == pytest.approx(base * 1.18)
    # an already larger Linux scaling is never reduced
    assert target_tk_scaling(2.5, 1440, "linux") == 2.5


def test_language_change_rebuilds_separate_tool_windows_and_keeps_their_state():
    import tkinter as tk

    from src.ui.playerful import rates_calculator as rates
    from src import i18n
    from src.ui.common import helpers

    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip("needs a display")
    previous = i18n.get_language()
    try:
        # with no main window to rebuild them, tools fall back to a "restart to apply" message
        helpers.set_ui_reload_handler(None)
        assert helpers.request_ui_reload() is False
        i18n.set_language("en")
        window = rates.start(root)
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
