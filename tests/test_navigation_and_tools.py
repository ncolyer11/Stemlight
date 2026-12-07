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
    Credits,
    Nether_Tree_Farm_Layout_Efficiency_Calculator,
    Nether_Tree_Farm_Rates_Calculator,
    Trunk_Distribution_Calculator,
)
from src.Assets import constants as const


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
# Trunk Distribution Calculator tests
# ---------------------------------------------------------------------------

def test_trunk_efficiency_clamps_zero_layer_without_off_by_one():
    stems_0_1, eff_0_1 = Trunk_Distribution_Calculator.compute_trunk_efficiency(0, 1, False)
    stems_1_1, eff_1_1 = Trunk_Distribution_Calculator.compute_trunk_efficiency(1, 1, False)
    assert stems_0_1 == pytest.approx(1.0)
    assert stems_0_1 == pytest.approx(stems_1_1)
    assert eff_0_1 == pytest.approx(eff_1_1)

    stems_0_0, _ = Trunk_Distribution_Calculator.compute_trunk_efficiency(0, 0, False)
    assert stems_0_0 == pytest.approx(1.0)


def test_trunk_efficiency_full_range_1_to_27():
    stems, eff = Trunk_Distribution_Calculator.compute_trunk_efficiency(1, const.NT_MAX_HT, False)
    assert stems == pytest.approx(const.AVG_STEMS)
    assert eff == pytest.approx(1.0)

    # Reversed bounds produce identical result
    stems_rev, eff_rev = Trunk_Distribution_Calculator.compute_trunk_efficiency(const.NT_MAX_HT, 1, False)
    assert stems_rev == pytest.approx(stems)
    assert eff_rev == pytest.approx(eff)


def test_trunk_efficiency_layer2_dispenser():
    stems_without, _ = Trunk_Distribution_Calculator.compute_trunk_efficiency(1, 5, False)
    stems_with, eff_with = Trunk_Distribution_Calculator.compute_trunk_efficiency(1, 5, True)
    assert stems_without - stems_with == pytest.approx(const.CUML_TRUNK_DIST[1])
    assert eff_with == pytest.approx(stems_with / const.AVG_STEMS)

    # Layer 1 only is unaffected by a 2nd-layer dispenser
    stems_l1_only, _ = Trunk_Distribution_Calculator.compute_trunk_efficiency(1, 1, True)
    assert stems_l1_only == pytest.approx(1.0)


@pytest.mark.parametrize("bad_first,bad_second", [("abc", 5), (1, ""), (None, 3), (True, 2)])
def test_trunk_efficiency_rejects_invalid_inputs(bad_first, bad_second):
    with pytest.raises(ValueError):
        Trunk_Distribution_Calculator.compute_trunk_efficiency(bad_first, bad_second, False)


# ---------------------------------------------------------------------------
# Nether Tree Farm Rates Calculator tests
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

def test_banner_crop_box_and_dimensions():
    assert Main_Menu.BANNER_CROP_BOX == (0, 160, 1280, 480)
    banner_path = Path(__file__).resolve().parent.parent / "src" / "Images" / "stemlight_banner.png"
    cropped = Main_Menu.load_cropped_banner(str(banner_path))
    assert cropped is not None
    assert cropped.size == (1280, 320)

    assert Main_Menu.compute_banner_dimensions(720) == (720, 180)
    assert Main_Menu.load_cropped_banner("nonexistent_banner.png") is None


def test_clamp_window_geometry():
    geom = Main_Menu.clamp_window_geometry(2000, 1200, 1000, 800, x=900, y=750)
    w_h, x_str, y_str = geom.split("+")
    w, h = map(int, w_h.split("x"))
    assert w == 920
    assert h == 720
    assert 0 <= int(x_str) <= 1000 - w
    assert 0 <= int(y_str) <= 800 - h


@pytest.mark.parametrize(
    "button_num,state,expected",
    [
        (1, 0, "embedded"),
        (1, 0x0010, "embedded"),
        (1, 0x0004, "new_window"),
        (1, 0x0014, "new_window"),
        (2, 0, "new_window"),
        (2, 0x0004, "new_window"),
        (3, 0, None),
    ],
)
def test_resolve_card_click_action(button_num, state, expected):
    assert Main_Menu.resolve_card_click_action(button_num, state) == expected


def test_main_menu_click_routing_no_double_launch_and_lifecycle(monkeypatch):
    fake_tk = _fake_tk_module()
    monkeypatch.setattr(Main_Menu, "tk", fake_tk)
    monkeypatch.setattr(Main_Menu, "set_title_and_icon", MagicMock())
    monkeypatch.setattr(Main_Menu, "get_ui_scale", lambda _w=None: 1.0)
    monkeypatch.setattr(Main_Menu, "load_cropped_banner", lambda _p: None)

    root = fake_tk.Tk()
    app = Main_Menu.MainMenuApp(root)

    # Track calls on the first program (Farm Rates)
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


def test_main_menu_and_secondary_tools_embossed_button_styles(monkeypatch):
    from src.Assets import colours

    fake_tk = _fake_tk_module()
    monkeypatch.setattr(Main_Menu, "tk", fake_tk)
    monkeypatch.setattr(Main_Menu, "set_title_and_icon", MagicMock())
    monkeypatch.setattr(Main_Menu, "get_ui_scale", lambda _w=None: 1.0)
    monkeypatch.setattr(Main_Menu, "load_cropped_banner", lambda _p: None)

    root = fake_tk.Tk()
    Main_Menu.MainMenuApp(root)

    # All 6 menu cards should use raised embossed bg_widget styling without white outline
    card_frames = [
        call.kwargs
        for call in fake_tk.Frame.call_args_list
        if call.kwargs.get("relief") == fake_tk.RAISED
    ]
    assert len(card_frames) == 6
    for kw in card_frames:
        assert kw["bg"] == colours.bg_widget
        assert kw["bd"] == 2
        assert kw["highlightthickness"] == 0
        assert "highlightbackground" not in kw

    for widget_cls in (fake_tk.Frame, fake_tk.Label, fake_tk.Button):
        for call in widget_cls.call_args_list:
            assert not isinstance(call.kwargs.get("padx"), tuple)
            assert not isinstance(call.kwargs.get("pady"), tuple)

    # Secondary calculator buttons must all be RAISED with bd=2, highlightthickness=0, and dark #111111 fg on coloured bg
    coloured_bgs = {colours.crimson, colours.warped, colours.aqua_green, colours.dark_orange}
    calc_modules = [
        Nether_Tree_Farm_Rates_Calculator,
        Nether_Tree_Farm_Layout_Efficiency_Calculator,
        Trunk_Distribution_Calculator,
    ]
    for mod in calc_modules:
        fake_tk.Frame.reset_mock()
        fake_tk.Label.reset_mock()
        fake_tk.Button.reset_mock()
        monkeypatch.setattr(mod, "tk", fake_tk)
        if hasattr(mod, "Menu"):
            monkeypatch.setattr(mod, "Menu", fake_tk.Menu)
        monkeypatch.setattr(mod, "set_title_and_icon", MagicMock())
        monkeypatch.setattr(mod, "get_ui_scale", lambda _w=None: 1.0)
        monkeypatch.setattr(mod, "create_view_header", lambda parent, title, on_back=None: fake_tk.Frame(parent))
        if hasattr(mod, "ToolTip"):
            monkeypatch.setattr(mod, "ToolTip", MagicMock())

        container = fake_tk.Frame(root)
        view = mod.mount(container, host_window=root, embedded=True, on_back=lambda: None)
        assert fake_tk.Button.call_count >= 1
        for call in fake_tk.Button.call_args_list:
            kw = call.kwargs
            assert kw.get("relief") == fake_tk.RAISED
            assert kw.get("bd") == 2
            assert kw.get("highlightthickness") == 0
            if kw.get("bg") in coloured_bgs:
                assert kw.get("fg") == "#111111"
        for widget_cls in (fake_tk.Frame, fake_tk.Label, fake_tk.Button):
            for call in widget_cls.call_args_list:
                assert not isinstance(call.kwargs.get("padx"), tuple)
                assert not isinstance(call.kwargs.get("pady"), tuple)
        view["cleanup"]()


def test_main_menu_help_menu_and_no_footer(monkeypatch):
    fake_tk = _fake_tk_module()
    created_menus = []
    orig_menu_side_effect = fake_tk.Menu.side_effect

    def _capture_menu(*args, **kwargs):
        m = orig_menu_side_effect(*args, **kwargs)
        created_menus.append(m)
        return m

    fake_tk.Menu.side_effect = _capture_menu
    monkeypatch.setattr(Main_Menu, "tk", fake_tk)
    monkeypatch.setattr(Main_Menu, "set_title_and_icon", MagicMock())
    monkeypatch.setattr(Main_Menu, "get_ui_scale", lambda _w=None: 1.0)
    monkeypatch.setattr(Main_Menu, "load_cropped_banner", lambda _p: None)

    showinfo_mock = MagicMock()
    help_dialog_mock = MagicMock()
    monkeypatch.setattr(Main_Menu.messagebox, "showinfo", showinfo_mock)
    monkeypatch.setattr(Main_Menu.helpers, "show_help_dialog", help_dialog_mock)

    assert not hasattr(Main_Menu, "show_help_message")

    root = fake_tk.Tk()
    app = Main_Menu.MainMenuApp(root)

    assert app.menu_minsize == (700, 650)
    assert app.menu_geometry == "810x705+50+50"
    assert not hasattr(app, "_build_footer")

    # Subtitle wraplength fits cleanly inside 680px width at 1x scale
    subtitle_wraplengths = [
        call.kwargs["wraplength"]
        for call in fake_tk.Label.call_args_list
        if "wraplength" in call.kwargs
    ]
    assert len(subtitle_wraplengths) == len(app.programs)
    assert all(wl <= 290 for wl in subtitle_wraplengths)

    # Verify no footer label was created on menu_frame
    for call in fake_tk.Label.call_args_list:
        assert "Left-click: Open in window" not in str(call.kwargs.get("text", ""))

    # Verify Help menu has "Controls & Navigation" and NOT "Module Not Found Error"
    commands = {}
    for m in created_menus:
        for call in m.add_command.call_args_list:
            lbl = call.kwargs.get("label")
            if lbl:
                commands[lbl] = call.kwargs.get("command")

    assert "Module Not Found Error" not in commands
    assert "Controls & Navigation" in commands

    commands["Controls & Navigation"]()
    help_dialog_mock.assert_called_once()
    showinfo_mock.assert_not_called()
    title_arg, msg_arg = help_dialog_mock.call_args.args[:2]
    assert help_dialog_mock.call_args.kwargs.get("width") == 580
    assert help_dialog_mock.call_args.kwargs.get("parent") is root
    assert title_arg == "Controls & Navigation"
    assert "Left-click" in msg_arg
    assert "Middle-click" in msg_arg
    assert "Ctrl+Left-click" in msg_arg
    assert "Back to Menu" in msg_arg
    assert "Alt+Left" in msg_arg

    # Fallback to messagebox.showinfo if helper is unavailable
    monkeypatch.setattr(Main_Menu.helpers, "show_help_dialog", None)
    commands["Controls & Navigation"]()
    showinfo_mock.assert_called_once()
    assert showinfo_mock.call_args.kwargs.get("parent") is root


def test_credits_stacked_orange_and_blue_blocks(monkeypatch):
    from src.Assets import colours

    fake_tk = _fake_tk_module()
    monkeypatch.setattr(Credits, "tk", fake_tk)
    monkeypatch.setattr(Credits, "set_title_and_icon", MagicMock())
    monkeypatch.setattr(Credits, "get_ui_scale", lambda _w=None: 1.0)
    header_spy = MagicMock(side_effect=lambda parent, title, on_back=None: fake_tk.Frame(parent))
    monkeypatch.setattr(Credits, "create_view_header", header_spy)

    root = fake_tk.Tk()
    container = fake_tk.Frame(root)
    view = Credits.mount(container, host_window=root, embedded=True, on_back=lambda: None)

    header_spy.assert_called_once()
    assert fake_tk.Button.call_count == 0

    label_kwargs = [call.kwargs for call in fake_tk.Label.call_args_list]
    orange_labels = [kw for kw in label_kwargs if kw.get("bg") == colours.dark_orange]
    blue_labels = [kw for kw in label_kwargs if kw.get("bg") == colours.menu_gradient[1]]
    assert len(orange_labels) == 1
    assert orange_labels[0]["text"] == "Stemlight"
    assert len(blue_labels) == 1
    assert "Created: May 11, 2023" in blue_labels[0]["text"]
    assert "Made by: ncolyer" in blue_labels[0]["text"]
    view["cleanup"]()

    # Standalone mode shows Close (Esc) button with raised bd=2 and no white border
    fake_tk.Button.reset_mock()
    header_spy.reset_mock()
    standalone_container = fake_tk.Frame(root)
    standalone_view = Credits.mount(standalone_container, host_window=root, embedded=False, on_back=None)
    header_spy.assert_not_called()
    assert fake_tk.Button.call_count == 1
    btn_kw = fake_tk.Button.call_args.kwargs
    assert btn_kw["text"] == "Close (Esc)"
    assert btn_kw["relief"] == fake_tk.RAISED
    assert btn_kw["bd"] == 2
    assert btn_kw["highlightthickness"] == 0
    standalone_view["cleanup"]()


def test_chart_display_open_image_error_and_popup_cleanup(monkeypatch):
    fake_tk = _fake_tk_module()
    monkeypatch.setattr(Chart_Display, "tk", fake_tk)
    monkeypatch.setattr(Chart_Display, "set_title_and_icon", MagicMock())
    monkeypatch.setattr(Chart_Display, "place_window_safely", MagicMock())
    monkeypatch.setattr(Chart_Display, "get_ui_scale", lambda _w=None: 1.0)
    monkeypatch.setattr(Chart_Display, "create_view_header", lambda parent, title, on_back=None: fake_tk.Frame(parent))
    monkeypatch.setattr(Chart_Display, "ToolTip", MagicMock())
    monkeypatch.setattr(Chart_Display, "bind_canvas_mousewheel", lambda _s, _c: MagicMock())

    showerror_mock = MagicMock()
    monkeypatch.setattr(Chart_Display.messagebox, "showerror", showerror_mock)

    root = fake_tk.Tk()
    container = fake_tk.Frame(root)
    view = Chart_Display.mount(container, host_window=root, embedded=True, on_back=lambda: None)

    # Trigger a card button command with a missing image path via the mocked Button command
    missing_btn_cmd = fake_tk.Button.call_args_list[0].kwargs["command"]
    monkeypatch.setattr(Chart_Display.Image, "open", MagicMock(side_effect=FileNotFoundError("missing.png")))
    missing_btn_cmd()
    showerror_mock.assert_called_once()

    # Now open a valid mocked image and verify popup close & cleanup
    fake_img = MagicMock()
    fake_img.size = (800, 600)
    fake_img.resize.return_value = MagicMock()
    cm_img = MagicMock()
    cm_img.__enter__.return_value = fake_img
    cm_img.__exit__.return_value = False
    monkeypatch.setattr(Chart_Display.Image, "open", MagicMock(return_value=cm_img))
    monkeypatch.setattr(Chart_Display.ImageTk, "PhotoImage", MagicMock(return_value=MagicMock()))

    created_popups = []
    orig_toplevel_side_effect = fake_tk.Toplevel.side_effect

    def _capture_toplevel(*args, **kwargs):
        w = orig_toplevel_side_effect(*args, **kwargs)
        created_popups.append(w)
        return w

    fake_tk.Toplevel.side_effect = _capture_toplevel
    missing_btn_cmd()
    assert len(created_popups) == 1
    popup = created_popups[0]
    assert "<Escape>" in popup._test_bindings
    assert "<Destroy>" in popup._test_bindings

    # Cleanup closes any open popups
    view["cleanup"]()
    popup.destroy.assert_called()


# ---------------------------------------------------------------------------
# Headless import & standard tool view contract tests
# ---------------------------------------------------------------------------

def test_headless_imports_with_mocked_tkinter(monkeypatch):
    fake_tk = _fake_tk_module()
    mod_names = (
        "src.Trunk_Distribution_Calculator",
        "src.Credits",
        "src.Nether_Tree_Farm_Layout_Efficiency_Calculator",
        "src.Nether_Tree_Farm_Rates_Calculator",
        "src.Chart_Display",
        "Main_Menu",
    )
    with monkeypatch.context() as ctx:
        ctx.setitem(sys.modules, "tkinter", fake_tk)
        ctx.setitem(sys.modules, "tkinter.font", MagicMock())
        ctx.setitem(sys.modules, "tkinter.messagebox", MagicMock())
        ctx.setitem(sys.modules, "tkinter.filedialog", MagicMock())
        ctx.setitem(sys.modules, "tkinter.ttk", MagicMock())
        for mod_name in mod_names:
            mod = importlib.reload(importlib.import_module(mod_name))
            assert mod is not None
    # Restore real tkinter bindings on the reloaded modules
    for mod_name in mod_names:
        importlib.reload(importlib.import_module(mod_name))


def test_secondary_tools_view_contract_and_no_nested_mainloop(monkeypatch):
    fake_tk = _fake_tk_module()
    modules = [
        Trunk_Distribution_Calculator,
        Credits,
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


def test_chart_display_has_no_circular_main_menu_import_and_clamps_columns():
    from src.Assets.helpers import ToolTip as HelpersToolTip

    assert Chart_Display.ToolTip is HelpersToolTip
    chart_source = Path(Chart_Display.__file__).read_text(encoding="utf-8")
    assert "Main_Menu" not in chart_source
    assert Chart_Display.compute_grid_columns(100, 400) == 1
    assert Chart_Display.compute_grid_columns(10000, 400) == Chart_Display.MAX_COL


def test_secondary_tools_updated_sizes_and_screen_clamping(monkeypatch):
    expected_1x = {
        Trunk_Distribution_Calculator: ((480, 400), (440, 365)),
        Nether_Tree_Farm_Rates_Calculator: ((880, 620), (780, 580)),
        Nether_Tree_Farm_Layout_Efficiency_Calculator: ((620, 430), (560, 395)),
        Credits: ((420, 340), (360, 300)),
    }

    # 1. Verify exact 1x size and minsize values on mount()
    fake_tk = _fake_tk_module()
    root = fake_tk.Tk()
    for mod, (exp_size, exp_minsize) in expected_1x.items():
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

        container = fake_tk.Frame(root)
        view = mod.mount(container, host_window=root, embedded=True, on_back=lambda: None)
        assert view["size"] == exp_size
        assert view["minsize"] == exp_minsize
        view["cleanup"]()

    # 2. Verify clamping in start() under small screen (640x480 @ 1x) and high-DPI (1280x720 @ 2x)
    scenarios = [
        (640, 480, 1.0),
        (1280, 720, 2.0),
    ]
    for sw, sh, scale in scenarios:
        max_w = int(sw * 0.92)
        max_h = int(sh * 0.90)

        sc_tk = _fake_tk_module()
        orig_toplevel = sc_tk.Toplevel.side_effect

        def _make_screen_toplevel(*args, **kwargs):
            w = orig_toplevel(*args, **kwargs)
            w.winfo_screenwidth.return_value = sw
            w.winfo_screenheight.return_value = sh
            return w

        sc_tk.Toplevel.side_effect = _make_screen_toplevel
        sc_root = sc_tk.Tk()
        sc_root.winfo_screenwidth.return_value = sw
        sc_root.winfo_screenheight.return_value = sh

        # Main_Menu clamps menu_minsize and initial geometry
        monkeypatch.setattr(Main_Menu, "tk", sc_tk)
        monkeypatch.setattr(Main_Menu, "set_title_and_icon", MagicMock())
        monkeypatch.setattr(Main_Menu, "get_ui_scale", lambda _w=None, s=scale: s)
        monkeypatch.setattr(Main_Menu, "load_cropped_banner", lambda _p: None)
        app = Main_Menu.MainMenuApp(sc_root)
        assert app.menu_minsize[0] <= max_w
        assert app.menu_minsize[1] <= max_h
        gw, gh = map(int, app.menu_geometry.split("+")[0].split("x"))
        assert gw <= max_w
        assert gh <= max_h

        for mod, (base_size, base_minsize) in expected_1x.items():
            monkeypatch.setattr(mod, "tk", sc_tk)
            if hasattr(mod, "Menu"):
                monkeypatch.setattr(mod, "Menu", sc_tk.Menu)
            monkeypatch.setattr(mod, "set_title_and_icon", MagicMock())
            monkeypatch.setattr(mod, "place_window_safely", MagicMock())
            monkeypatch.setattr(mod, "swap_window_menu", MagicMock())
            monkeypatch.setattr(mod, "get_ui_scale", lambda _w=None, s=scale: s)
            monkeypatch.setattr(mod, "create_view_header", lambda parent, title, on_back=None: sc_tk.Frame(parent))
            if hasattr(mod, "ToolTip"):
                monkeypatch.setattr(mod, "ToolTip", MagicMock())

            child = mod.start(sc_root)
            mw, mh = child.minsize.call_args.args
            assert mw == min(int(base_minsize[0] * scale), max_w)
            assert mh == min(int(base_minsize[1] * scale), max_h)

            geom_arg = child.geometry.call_args.args[0]
            cw, ch = map(int, geom_arg.split("x"))
            assert cw == min(int(base_size[0] * scale), max_w)
            assert ch == min(int(base_size[1] * scale), max_h)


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


def test_version_is_v1_0_0_and_consistent(monkeypatch):
    import tomllib
    from pathlib import Path
    from src.Assets import helpers, version as version_mod

    pyproject_path = Path(__file__).resolve().parent.parent / "pyproject.toml"
    with pyproject_path.open("rb") as f:
        pyproject_data = tomllib.load(f)

    assert version_mod.version == " v1.0.0"
    assert pyproject_data["tool"]["poetry"]["version"] == "1.0.0"

    fake_root = MagicMock()
    helpers.set_title_and_icon(fake_root, "Main Menu")
    fake_root.title.assert_called_once_with("Stemlight v1.0.0: Main Menu")

    fake_tk = _fake_tk_module()
    monkeypatch.setattr(Credits, "tk", fake_tk)
    monkeypatch.setattr(Credits, "set_title_and_icon", MagicMock())
    monkeypatch.setattr(Credits, "get_ui_scale", lambda _w=None: 1.0)
    monkeypatch.setattr(Credits, "create_view_header", lambda parent, title, on_back=None: fake_tk.Frame(parent))

    root = fake_tk.Tk()
    container = fake_tk.Frame(root)
    view = Credits.mount(container, host_window=root, embedded=True, on_back=lambda: None)
    details = [c.kwargs["text"] for c in fake_tk.Label.call_args_list if "Version:" in c.kwargs.get("text", "")]
    assert len(details) == 1
    assert "Version: v1.0.0" in details[0]
    view["cleanup"]()


def test_steppers_replace_spinbox_and_clamp_1_to_27(monkeypatch):
    from src.Assets import colours

    for mod in (Nether_Tree_Farm_Rates_Calculator, Trunk_Distribution_Calculator):
        source = Path(mod.__file__).read_text(encoding="utf-8")
        assert "Spinbox" not in source

        fake_tk = _fake_tk_module()
        created_entries = []
        orig_entry = fake_tk.Entry.side_effect

        def _capture_entry(*args, **kwargs):
            w = orig_entry(*args, **kwargs)
            w._kwargs = kwargs
            created_entries.append(w)
            return w

        fake_tk.Entry.side_effect = _capture_entry

        monkeypatch.setattr(mod, "tk", fake_tk)
        if hasattr(mod, "Menu"):
            monkeypatch.setattr(mod, "Menu", fake_tk.Menu)
        monkeypatch.setattr(mod, "set_title_and_icon", MagicMock())
        monkeypatch.setattr(mod, "get_ui_scale", lambda _w=None: 1.0)
        monkeypatch.setattr(mod, "create_view_header", lambda parent, title, on_back=None: fake_tk.Frame(parent))
        if hasattr(mod, "ToolTip"):
            monkeypatch.setattr(mod, "ToolTip", MagicMock())

        root = fake_tk.Tk()
        container = fake_tk.Frame(root)
        view = mod.mount(container, host_window=root, embedded=True, on_back=lambda: None)

        assert fake_tk.Spinbox.call_count == 0

        minus_btns = [c.kwargs for c in fake_tk.Button.call_args_list if c.kwargs.get("text") == "-"]
        plus_btns = [c.kwargs for c in fake_tk.Button.call_args_list if c.kwargs.get("text") == "+"]
        assert len(minus_btns) == 2
        assert len(plus_btns) == 2

        for btn_kw in minus_btns + plus_btns:
            assert btn_kw["relief"] == fake_tk.RAISED
            assert btn_kw["bd"] == 2
            assert btn_kw["highlightthickness"] == 0
            assert btn_kw["width"] == 2
            assert btn_kw["padx"] == 4
            assert btn_kw["bg"] == colours.bg_widget
            assert btn_kw["fg"] == colours.fg

        # Identify stepper entries (those with justify=CENTER and width=4)
        stepper_entries = [e for e in created_entries if e._kwargs.get("justify") == fake_tk.CENTER]
        assert len(stepper_entries) == 2
        if mod is Trunk_Distribution_Calculator:
            assert stepper_entries[0]._kwargs["textvariable"].get() == "1"
            assert stepper_entries[1]._kwargs["textvariable"].get() == "13"
        elif mod is Nether_Tree_Farm_Rates_Calculator:
            assert stepper_entries[0]._kwargs["textvariable"].get() == "13"
            assert stepper_entries[1]._kwargs["textvariable"].get() == "1"

        for idx, entry in enumerate(stepper_entries):
            var = entry._kwargs["textvariable"]
            dec_cmd = minus_btns[idx]["command"]
            inc_cmd = plus_btns[idx]["command"]

            # Clamp at lower bound (1)
            var.set("1")
            dec_cmd()
            assert var.get() == "1"

            # Step up from 1 -> 2
            inc_cmd()
            assert var.get() == "2"

            # Clamp at upper bound (26)
            var.set(str(mod.MAX_TRUNK_LAYER))
            inc_cmd()
            assert var.get() == str(mod.MAX_TRUNK_LAYER)

            # Step down from 26 -> 25
            dec_cmd()
            assert var.get() == str(mod.MAX_TRUNK_LAYER - 1)

            # Invalid/empty text falls back safely to 1
            var.set("invalid")
            inc_cmd()
            assert var.get() == "1"

            # Direct typing clamped on FocusOut / Return
            var.set("99")
            entry._test_bindings["<FocusOut>"][0](None)
            assert var.get() == str(mod.MAX_TRUNK_LAYER)

            var.set("0")
            entry._test_bindings["<Return>"][0](None)
            assert var.get() == "1"

        view["cleanup"]()


def test_rates_calculator_schematic_pill_click_and_drag_drop(monkeypatch):
    mod = Nether_Tree_Farm_Rates_Calculator
    fake_tk = _fake_tk_module()
    created_labels = []
    orig_label = fake_tk.Label.side_effect

    def _capture_label(*args, **kwargs):
        w = orig_label(*args, **kwargs)
        w._kwargs = kwargs
        created_labels.append(w)
        return w

    fake_tk.Label.side_effect = _capture_label

    monkeypatch.setattr(mod, "tk", fake_tk)
    monkeypatch.setattr(mod, "set_title_and_icon", MagicMock())
    monkeypatch.setattr(mod, "get_ui_scale", lambda _w=None: 1.0)
    monkeypatch.setattr(mod, "create_view_header", lambda parent, title, on_back=None: fake_tk.Frame(parent))
    monkeypatch.setattr(mod, "ToolTip", MagicMock())

    compute_calls = []

    def _fake_compute_rates(**kwargs):
        compute_calls.append(kwargs)
        return {
            "stem_rates": 100.0,
            "shroom_rates": 10.0,
            "wart_rates": 50.0,
            "fungus": 200.0,
            "bm_produced": 6.0,
            "bm_used": 500.0,
            "bm_required": 494.0,
            "stem_eff": 0.5,
            "shroom_eff": 0.2,
            "wart_eff": 0.3,
            "total_rates": 160.0,
        }

    monkeypatch.setattr(mod, "compute_rates", _fake_compute_rates)
    showerror_mock = MagicMock()
    monkeypatch.setattr(mod.messagebox, "showerror", showerror_mock)
    askopen_mock = MagicMock(return_value="C:/picked/layout_from_click.litematic")
    monkeypatch.setattr(mod.filedialog, "askopenfilename", askopen_mock)

    root = fake_tk.Tk()
    container = fake_tk.Frame(root)
    view = mod.mount(container, host_window=root, embedded=True, on_back=lambda: None)

    pill_labels = [
        lbl for lbl in created_labels
        if "Schematic: None (drop or click .litematic)" in str(lbl._kwargs.get("text", ""))
    ]
    assert len(pill_labels) == 1
    pill_lbl = pill_labels[0]
    assert "<Button-1>" in pill_lbl._test_bindings

    # Clicking the pill opens the file picker and updates the label
    compute_calls.clear()
    pill_lbl._test_bindings["<Button-1>"][0](None)
    askopen_mock.assert_called_once()
    assert compute_calls[-1]["schematic_path"] == "C:/picked/layout_from_click.litematic"
    pill_lbl.configure.assert_any_call(text="Schematic: layout_from_click", fg=mod.col.fg)

    # Dropping braced Tcl path strips braces, selects .litematic, updates label, and calculates
    accept_drop = view["accept_dropped_schematic_paths"]
    assert accept_drop(["{C:/my farms/dropped_tree.litematic}"]) is True
    assert compute_calls[-1]["schematic_path"] == "C:/my farms/dropped_tree.litematic"
    pill_lbl.configure.assert_any_call(text="Schematic: dropped_tree", fg=mod.col.fg)

    # Dropping multiple paths picks the first .litematic file and strips quotes
    assert accept_drop(["readme.txt", '"C:\\farms\\second_farm.litematic"']) is True
    assert compute_calls[-1]["schematic_path"] == "C:\\farms\\second_farm.litematic"

    # Dropping only non-.litematic files shows an error and does not replace current schematic
    prev_call_count = len(compute_calls)
    assert accept_drop(["notes.txt", "preview.png"]) is False
    showerror_mock.assert_called_once()
    assert showerror_mock.call_args.kwargs.get("parent") is root
    assert len(compute_calls) == prev_call_count

    # Empty drop list is a silent no-op
    assert accept_drop([]) is False

    view["cleanup"]()


def test_rates_calculator_widened_help_dialog_and_fallback(monkeypatch):
    mod = Nether_Tree_Farm_Rates_Calculator
    fake_tk = _fake_tk_module()
    created_menus = []
    orig_menu = fake_tk.Menu.side_effect

    def _capture_menu(*args, **kwargs):
        m = orig_menu(*args, **kwargs)
        created_menus.append(m)
        return m

    fake_tk.Menu.side_effect = _capture_menu
    monkeypatch.setattr(mod, "tk", fake_tk)
    monkeypatch.setattr(mod, "set_title_and_icon", MagicMock())
    monkeypatch.setattr(mod, "get_ui_scale", lambda _w=None: 1.0)
    monkeypatch.setattr(mod, "create_view_header", lambda parent, title, on_back=None: fake_tk.Frame(parent))
    monkeypatch.setattr(mod, "ToolTip", MagicMock())

    help_dialog_mock = MagicMock()
    showinfo_mock = MagicMock()
    monkeypatch.setattr(mod.helpers, "show_help_dialog", help_dialog_mock)
    monkeypatch.setattr(mod.messagebox, "showinfo", showinfo_mock)

    root = fake_tk.Tk()
    container = fake_tk.Frame(root)
    view = mod.mount(container, host_window=root, embedded=True, on_back=lambda: None)

    commands = {}
    for m in created_menus:
        for call in m.add_command.call_args_list:
            lbl = call.kwargs.get("label")
            if lbl:
                commands[lbl] = call.kwargs.get("command")

    assert "How to Use This Tool" in commands
    commands["How to Use This Tool"]()
    help_dialog_mock.assert_called_once()
    showinfo_mock.assert_not_called()
    assert help_dialog_mock.call_args.kwargs.get("width") == 580
    assert help_dialog_mock.call_args.kwargs.get("parent") is root
    assert "VRM1" in help_dialog_mock.call_args.args[1]

    # Fallback to messagebox.showinfo if helper unavailable
    monkeypatch.setattr(mod.helpers, "show_help_dialog", None)
    commands["How to Use This Tool"]()
    showinfo_mock.assert_called_once()
    assert showinfo_mock.call_args.kwargs.get("parent") is root

    view["cleanup"]()


def test_section_headers_use_normal_capitalisation(monkeypatch):
    fake_tk = _fake_tk_module()
    mod = Nether_Tree_Farm_Layout_Efficiency_Calculator
    monkeypatch.setattr(mod, "tk", fake_tk)
    monkeypatch.setattr(mod, "set_title_and_icon", MagicMock())
    monkeypatch.setattr(mod, "get_ui_scale", lambda _w=None: 1.0)
    monkeypatch.setattr(mod, "create_view_header", lambda parent, title, on_back=None: fake_tk.Frame(parent))

    root = fake_tk.Tk()
    container = fake_tk.Frame(root)
    view = mod.mount(container, host_window=root, embedded=True, on_back=lambda: None)

    label_texts = [str(c.kwargs.get("text", "")) for c in fake_tk.Label.call_args_list]
    for expected in ("Stems", "Shroomlights", "Wart Blocks", "VRM 0", "VRM 1", "VRM 2", "VRM 3"):
        assert expected in label_texts
    assert not any("vrm0's" in t for t in label_texts)
    view["cleanup"]()


def test_main_menu_cards_show_docstring_descriptions_and_no_tooltips(monkeypatch):
    fake_tk = _fake_tk_module()
    tooltip_spy = MagicMock()
    monkeypatch.setattr(Main_Menu, "tk", fake_tk)
    monkeypatch.setattr(Main_Menu, "set_title_and_icon", MagicMock())
    monkeypatch.setattr(Main_Menu, "get_ui_scale", lambda _w=None: 1.0)
    monkeypatch.setattr(Main_Menu, "load_cropped_banner", lambda _p: None)
    monkeypatch.setattr(Main_Menu.helpers, "ToolTip", tooltip_spy)

    assert not hasattr(Main_Menu, "ToolTip")

    root = fake_tk.Tk()
    app = Main_Menu.MainMenuApp(root)

    tooltip_spy.assert_not_called()

    label_texts = [str(c.kwargs.get("text", "")) for c in fake_tk.Label.call_args_list]
    for prog in app.programs:
        expected_desc = " ".join((prog.program.__doc__ or prog.subtitle).split()).strip()
        assert prog.description == expected_desc
        assert "\n" not in prog.description
        assert prog.description in label_texts


def test_main_menu_config_font_size_updates_preset_and_card_fonts(monkeypatch):
    fake_tk = _fake_tk_module()
    created_menus = []
    orig_menu = fake_tk.Menu.side_effect

    def _capture_menu(*args, **kwargs):
        m = orig_menu(*args, **kwargs)
        created_menus.append(m)
        return m

    fake_tk.Menu.side_effect = _capture_menu

    monkeypatch.setattr(Main_Menu, "tk", fake_tk)
    monkeypatch.setattr(Main_Menu, "set_title_and_icon", MagicMock())
    monkeypatch.setattr(Main_Menu, "get_ui_scale", lambda _w=None: 1.0)
    monkeypatch.setattr(Main_Menu, "load_cropped_banner", lambda _p: None)

    preset_state = {"preset": "Medium"}
    scale_map = {"Small": 0.85, "Medium": 1.0, "Large": 1.2}
    real_get = getattr(Main_Menu.helpers, "get_font_size_preset", None)
    real_set = getattr(Main_Menu.helpers, "set_font_size_preset", None)
    real_scale = getattr(Main_Menu.helpers, "get_font_scale_factor", None)

    if callable(real_get) and callable(real_set) and callable(real_scale):
        prev_preset = real_get()
        get_preset_fn = real_get
    else:
        monkeypatch.setattr(
            Main_Menu.helpers,
            "set_font_size_preset",
            lambda p: preset_state.__setitem__("preset", p),
            raising=False,
        )
        monkeypatch.setattr(
            Main_Menu.helpers,
            "get_font_size_preset",
            lambda: preset_state["preset"],
            raising=False,
        )
        monkeypatch.setattr(
            Main_Menu.helpers,
            "get_font_scale_factor",
            lambda: scale_map[preset_state["preset"]],
            raising=False,
        )
        get_preset_fn = lambda: Main_Menu.helpers.get_font_size_preset()
        prev_preset = None

    try:
        root = fake_tk.Tk()
        app = Main_Menu.MainMenuApp(root)

        cascades = []
        if hasattr(app.menu_bar, "_cascades"):
            cascades.extend(c.get("label") for c in app.menu_bar._cascades if c.get("label"))
        radios = {}
        for m in created_menus:
            for call in m.add_cascade.call_args_list:
                if "label" in call.kwargs:
                    cascades.append(call.kwargs["label"])
            for call in m.add_radiobutton.call_args_list:
                lbl = call.kwargs.get("label")
                if lbl:
                    radios[lbl] = call.kwargs.get("command")

        assert "Config" in cascades
        assert "Font Size" in cascades
        assert {"Small", "Medium", "Large"}.issubset(radios.keys())

        first_title_lbl, first_sub_lbl = app._card_labels[0]
        sizes_by_preset = {}
        for preset in ("Large", "Small", "Medium"):
            first_title_lbl.configure.reset_mock()
            first_sub_lbl.configure.reset_mock()
            radios[preset]()
            assert get_preset_fn().lower() == preset.lower()
            title_font = first_title_lbl.configure.call_args.kwargs["font"]
            sub_font = first_sub_lbl.configure.call_args.kwargs["font"]
            sizes_by_preset[preset] = (title_font[1], sub_font[1])

        assert sizes_by_preset["Small"][0] < sizes_by_preset["Medium"][0] < sizes_by_preset["Large"][0]
        assert sizes_by_preset["Small"][1] < sizes_by_preset["Medium"][1] < sizes_by_preset["Large"][1]
    finally:
        if prev_preset is not None and callable(real_set):
            real_set(prev_preset)


def test_click_menubar_used_when_available(monkeypatch):
    fake_tk = _fake_tk_module()
    click_bars = []

    class _FakeClickMenuBar:
        def __init__(self, parent):
            self.parent = parent
            self.cascades = []

        def add_cascade(self, **kwargs):
            self.cascades.append(kwargs)

    monkeypatch.setattr(Main_Menu.helpers, "ClickMenuBar", _FakeClickMenuBar, raising=False)
    monkeypatch.setattr(Main_Menu, "tk", fake_tk)
    monkeypatch.setattr(Main_Menu, "set_title_and_icon", MagicMock())
    monkeypatch.setattr(Main_Menu, "get_ui_scale", lambda _w=None: 1.0)
    monkeypatch.setattr(Main_Menu, "load_cropped_banner", lambda _p: None)
    monkeypatch.setattr(Main_Menu, "swap_window_menu", lambda w, m=None, prev_menu=None: m)

    root = fake_tk.Tk()
    app = Main_Menu.MainMenuApp(root)
    assert isinstance(app.menu_bar, _FakeClickMenuBar)
    assert [c["label"] for c in app.menu_bar.cascades] == ["File", "Config", "Help"]

    for mod in (
        Nether_Tree_Farm_Rates_Calculator,
        Nether_Tree_Farm_Layout_Efficiency_Calculator,
        Trunk_Distribution_Calculator,
    ):
        monkeypatch.setattr(mod, "tk", fake_tk)
        monkeypatch.setattr(mod, "set_title_and_icon", MagicMock())
        monkeypatch.setattr(mod, "get_ui_scale", lambda _w=None: 1.0)
        monkeypatch.setattr(mod, "create_view_header", lambda parent, title, on_back=None: fake_tk.Frame(parent))
        if hasattr(mod, "ToolTip"):
            monkeypatch.setattr(mod, "ToolTip", MagicMock())
        container = fake_tk.Frame(root)
        view = mod.mount(container, host_window=root, embedded=True, on_back=lambda: None)
        assert isinstance(view["menu"], _FakeClickMenuBar)
        click_bars.append(view["menu"])
        view["cleanup"]()

    assert len(click_bars) == 3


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


def test_trunk_distribution_state_round_trip(monkeypatch):
    mod = Trunk_Distribution_Calculator
    fake_tk = _fake_tk_module()
    created_entries = []
    created_menus = []
    orig_entry = fake_tk.Entry.side_effect
    orig_menu = fake_tk.Menu.side_effect

    def _cap_entry(*args, **kwargs):
        w = orig_entry(*args, **kwargs)
        w._kwargs = kwargs
        created_entries.append(w)
        return w

    def _cap_menu(*args, **kwargs):
        m = orig_menu(*args, **kwargs)
        created_menus.append(m)
        return m

    fake_tk.Entry.side_effect = _cap_entry
    fake_tk.Menu.side_effect = _cap_menu
    monkeypatch.setattr(mod, "tk", fake_tk)
    monkeypatch.setattr(mod, "set_title_and_icon", MagicMock())
    monkeypatch.setattr(mod, "get_ui_scale", lambda _w=None: 1.0)
    monkeypatch.setattr(mod, "create_view_header", lambda parent, title, on_back=None: fake_tk.Frame(parent))

    root = fake_tk.Tk()
    container1 = fake_tk.Frame(root)
    view1 = mod.mount(container1, host_window=root, embedded=True, on_back=lambda: None)

    created_entries[0]._kwargs["textvariable"].set("2")
    created_entries[1]._kwargs["textvariable"].set("8")
    fake_tk.Checkbutton.call_args.kwargs["variable"].set(True)
    dp_cmds = {}
    for m in created_menus:
        for call in m.add_radiobutton.call_args_list:
            dp_cmds[call.kwargs.get("value")] = call.kwargs.get("command")
    dp_cmds[4]()

    # Recalculate dynamically when toggling Exclude layer 2 (no Calculate button)
    fake_tk.Checkbutton.call_args.kwargs["command"]()

    state = view1["get_state"]()
    assert state["trunk_start_var"] == "2"
    assert state["trunk_end_var"] == "8"
    assert state["layer2_dispenser_var"] is True
    assert state["dp"] == 4
    assert state["last_values"] is not None
    view1["cleanup"]()

    created_entries.clear()
    fake_tk.Checkbutton.reset_mock()

    container2 = fake_tk.Frame(root)
    view2 = mod.mount(container2, host_window=root, embedded=True, on_back=lambda: None, saved_state=state)
    assert created_entries[0]._kwargs["textvariable"].get() == "2"
    assert created_entries[1]._kwargs["textvariable"].get() == "8"
    assert fake_tk.Checkbutton.call_args.kwargs["variable"].get() is True
    assert view2["get_state"]() == state
    view2["cleanup"]()


def test_credits_saved_state_and_font_scaling(monkeypatch):
    fake_tk = _fake_tk_module()
    monkeypatch.setattr(Credits, "tk", fake_tk)
    monkeypatch.setattr(Credits, "set_title_and_icon", MagicMock())
    monkeypatch.setattr(Credits, "get_ui_scale", lambda _w=None: 1.0)
    monkeypatch.setattr(Credits, "create_view_header", lambda parent, title, on_back=None: fake_tk.Frame(parent))
    monkeypatch.setattr(Credits.helpers, "get_font_scale_factor", lambda: 1.2, raising=False)

    root = fake_tk.Tk()
    container = fake_tk.Frame(root)
    view = Credits.mount(container, host_window=root, embedded=True, on_back=lambda: None, saved_state={"seen": True})
    assert callable(view["get_state"])
    assert view["get_state"]() == {"seen": True}

    fonts = [c.kwargs.get("font") for c in fake_tk.Label.call_args_list]
    assert ("Segoe UI Semibold", 24) in fonts
    assert ("Segoe UI Semibold", 16) in fonts
    view["cleanup"]()


def test_trunk_calculator_auto_recalc_checkbox_and_outputs_header(monkeypatch):
    from src.Assets import colours

    mod = Trunk_Distribution_Calculator
    fake_tk = _fake_tk_module()
    monkeypatch.setattr(mod, "tk", fake_tk)
    monkeypatch.setattr(mod, "set_title_and_icon", MagicMock())
    monkeypatch.setattr(mod, "get_ui_scale", lambda _w=None: 1.0)
    monkeypatch.setattr(mod, "create_view_header", lambda parent, title, on_back=None: fake_tk.Frame(parent))

    root = fake_tk.Tk()
    container = fake_tk.Frame(root)
    view = mod.mount(container, host_window=root, embedded=True, on_back=lambda: None)

    button_texts = [c.kwargs.get("text") for c in fake_tk.Button.call_args_list]
    assert "Calculate" not in button_texts

    outputs_headers = [c.kwargs for c in fake_tk.Label.call_args_list if c.kwargs.get("text") == "Outputs"]
    assert len(outputs_headers) == 1
    assert outputs_headers[0]["bg"] == colours.crimson

    chk_kw = fake_tk.Checkbutton.call_args.kwargs
    assert chk_kw["text"] == "Exclude layer 2"
    assert callable(chk_kw["command"])

    # Step To Layer from 1 -> 2 so layer 2 contributes before excluding it
    plus_cmds = [c.kwargs["command"] for c in fake_tk.Button.call_args_list if c.kwargs.get("text") == "+"]
    plus_cmds[1]()

    initial_state = view["get_state"]()
    initial_vals = initial_state["last_values"]
    chk_kw["variable"].set(True)
    chk_kw["command"]()
    updated_vals = view["get_state"]()["last_values"]
    assert updated_vals != initial_vals

    view["cleanup"]()


def test_rates_calculator_advanced_checkboxes_auto_update_and_schematics_dir(monkeypatch, tmp_path):
    from src.Assets import helpers

    mod = Nether_Tree_Farm_Rates_Calculator
    fake_tk = _fake_tk_module()
    monkeypatch.setattr(mod, "tk", fake_tk)
    monkeypatch.setattr(mod, "set_title_and_icon", MagicMock())
    monkeypatch.setattr(mod, "get_ui_scale", lambda _w=None: 1.0)
    monkeypatch.setattr(mod, "create_view_header", lambda parent, title, on_back=None: fake_tk.Frame(parent))
    monkeypatch.setattr(mod, "ToolTip", MagicMock())

    mc_dir = tmp_path / ".minecraft" / "schematics"
    mc_dir.mkdir(parents=True)
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    monkeypatch.setenv("APPDATA", str(tmp_path))
    assert helpers.get_default_schematics_dir() == str(mc_dir)

    asked_dirs = []
    monkeypatch.setattr(mod.filedialog, "askopenfilename", lambda **kw: asked_dirs.append(kw.get("initialdir")) or "")

    root = fake_tk.Tk()
    container = fake_tk.Frame(root)
    view = mod.mount(container, host_window=root, embedded=True, on_back=lambda: None)

    assert fake_tk.Checkbutton.call_count == 2
    l2_kw = fake_tk.Checkbutton.call_args_list[0].kwargs
    inf_kw = fake_tk.Checkbutton.call_args_list[1].kwargs
    assert callable(l2_kw["command"])
    assert callable(inf_kw["command"])

    base_rates = view["get_state"]()["last_rates"]
    inf_kw["variable"].set(True)
    inf_kw["command"]()
    inf_rates = view["get_state"]()["last_rates"]
    assert inf_rates["stem_rates"] > base_rates["stem_rates"]

    # Clicking Exclude layer 2 (layer2_dispenser) updates rates when layer 2 is within range
    inf_kw["variable"].set(False)
    inf_kw["command"]()
    state_before_l2 = view["get_state"]()["last_rates"]
    # Step top layer to 26 and bottom to 1
    plus_cmds = [c.kwargs["command"] for c in fake_tk.Button.call_args_list if c.kwargs.get("text") == "+"]
    plus_cmds[0]()  # trunk_height 1 -> 2
    rates_before_l2 = view["get_state"]()["last_rates"]
    l2_kw["variable"].set(True)
    l2_kw["command"]()
    rates_after_l2 = view["get_state"]()["last_rates"]
    assert rates_after_l2["stem_rates"] < rates_before_l2["stem_rates"]

    schem_btn_cmd = [
        c.kwargs["command"] for c in fake_tk.Button.call_args_list if c.kwargs.get("text") == "Encoded Layout .litematic"
    ][0]
    schem_btn_cmd()
    assert asked_dirs == [str(mc_dir)]
    view["cleanup"]()


def test_multimonitor_window_and_popup_clamping(monkeypatch):
    from src.Assets import helpers

    # Negative-X left monitor and positive right monitor bounds are preserved
    left_bounds = (-1920, 0, 0, 1080)
    geom_left = Main_Menu.clamp_window_geometry(900, 700, 1920, 1080, x=-1500, y=100, bounds=left_bounds)
    assert geom_left == "900x700+-1500+100"

    right_bounds = (1920, 0, 3840, 1080)
    geom_right = Main_Menu.clamp_window_geometry(900, 700, 1920, 1080, x=2400, y=120, bounds=right_bounds)
    assert geom_right == "900x700+2400+120"

    # ClickMenuBar opens popup on target monitor rather than forcing onto [0, 1920)
    fake_tk = _fake_tk_module()
    monkeypatch.setattr(helpers, "tk", fake_tk)
    parent = fake_tk.Tk()
    bar = helpers.ClickMenuBar(parent)
    menu = MagicMock()
    menu.index.return_value = 0
    menu.type.return_value = "command"
    menu.entrycget.side_effect = lambda _i, opt: "Back to Menu" if opt == "label" else ""

    monkeypatch.setattr(helpers, "get_monitor_work_area", lambda _w=None, x=None, y=None: (-1920, 0, 0, 1080))
    popup = bar._render_popup_menu(menu, x=-1200, y=80)
    geom_call = popup.geometry.call_args[0][0]
    px_str = geom_call.split("+")[1]
    assert int(px_str) < 0

    # place_window_safely stays on parent monitor
    child = MagicMock()
    child.winfo_width.return_value = 400
    child.winfo_height.return_value = 300
    child.winfo_reqwidth.return_value = 400
    child.winfo_reqheight.return_value = 300
    mon_parent = MagicMock()
    mon_parent.winfo_exists.return_value = True
    mon_parent.winfo_x.return_value = 2100
    mon_parent.winfo_y.return_value = 120
    monkeypatch.setattr(helpers, "get_monitor_work_area", lambda _w=None, x=None, y=None: (1920, 0, 3840, 1080))
    helpers.place_window_safely(child, parent=mon_parent)
    child.geometry.assert_called_with("+2124+144")


def test_schematic_validation_detects_missing_nylium_and_concrete(tmp_path):
    from litemapy import BlockState, Region, Schematic
    from src.Assets import helpers

    def _save(reg, name: str) -> str:
        out = tmp_path / name
        schem = Schematic(name=name, author="test", description="", regions={"main": reg})
        schem.save(str(out))
        return str(out)

    # 1. Existing 7x27x7 full_vrm0_layout.litematic stays valid
    full_path = helpers.resource_path("src/Assets/full_vrm0_layout.litematic")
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
