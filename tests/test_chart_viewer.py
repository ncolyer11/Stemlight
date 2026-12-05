"""Unit and headless UI tests for the redesigned Chart Viewer."""

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from PIL import Image

from src import Chart_Display
from src.Assets import colours, helpers
from src.Assets.helpers import resource_path


def _fake_tk_module():
    """Create a fresh MagicMock tkinter-like module with callable widget factories."""
    tk_mod = MagicMock()
    tk_mod._pack_log = []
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

        def _pack(*_p_args, **p_kwargs):
            tk_mod._pack_log.append((w, dict(p_kwargs)))

        w.bind.side_effect = _bind
        w.unbind.side_effect = _unbind
        w.pack.side_effect = _pack
        w._test_bindings = bindings
        w._test_parent = _args[0] if _args else None
        w._test_kwargs = dict(_kwargs)
        w.winfo_exists.return_value = True
        w.winfo_ismapped.return_value = True
        w.winfo_width.return_value = 820
        w.winfo_height.return_value = 600
        w.winfo_reqwidth.return_value = 600
        w.winfo_reqheight.return_value = 400
        w.winfo_x.return_value = 50
        w.winfo_y.return_value = 50
        w.winfo_rootx.return_value = 50
        w.winfo_rooty.return_value = 50
        w.winfo_screenwidth.return_value = 1920
        w.winfo_screenheight.return_value = 1080
        w.geometry.return_value = "1160x760+50+50"
        return w

    for cls_name in (
        "Tk",
        "Toplevel",
        "Frame",
        "Label",
        "Button",
        "Entry",
        "Canvas",
        "Scrollbar",
        "Menu",
    ):
        setattr(tk_mod, cls_name, MagicMock(side_effect=_make_widget))

    def _make_var(value="", **_kwargs):
        state = {"val": value}
        traces = []
        var = MagicMock()
        var.get.side_effect = lambda: state["val"]
        var.set.side_effect = lambda v: state.__setitem__("val", v)
        var.trace_add.side_effect = lambda _mode, cb: (traces.append(cb), f"trace_{len(traces)}")[-1]
        var._traces = traces
        return var

    tk_mod.StringVar.side_effect = lambda value="", **kw: _make_var(value, **kw)
    return tk_mod


def _mock_chart_display_tk(monkeypatch):
    """Patch Chart_Display's tkinter and helper bindings for headless testing."""
    fake_tk = _fake_tk_module()
    monkeypatch.setattr(Chart_Display, "tk", fake_tk)
    monkeypatch.setattr(Chart_Display, "set_title_and_icon", MagicMock())
    monkeypatch.setattr(Chart_Display, "place_window_safely", MagicMock())
    monkeypatch.setattr(Chart_Display, "swap_window_menu", MagicMock())
    monkeypatch.setattr(Chart_Display, "get_ui_scale", lambda _w=None: 1.0)
    monkeypatch.setattr(
        Chart_Display,
        "create_view_header",
        lambda parent, title, on_back=None: fake_tk.Frame(parent),
    )
    monkeypatch.setattr(Chart_Display, "ToolTip", MagicMock())
    monkeypatch.setattr(Chart_Display, "bind_canvas_mousewheel", lambda _s, _c: MagicMock())
    return fake_tk


# ---------------------------------------------------------------------------
# Metadata, paths, filtering, grid, and viewer math unit tests
# ---------------------------------------------------------------------------

def test_image_files_catalog_categories_and_paths_exist():
    assert len(Chart_Display.IMAGE_FILES) == 20
    counts = {cat: 0 for cat in Chart_Display.VALID_CATEGORIES}

    for filename, details in Chart_Display.IMAGE_FILES.items():
        assert details["category"] in Chart_Display.VALID_CATEGORIES
        assert isinstance(details["caption"], str) and details["caption"].strip()
        assert isinstance(details["notes"], str) and details["notes"].strip()
        counts[details["category"]] += 1

        disk_path = Path(resource_path(f"src/Images/{filename}"))
        assert disk_path.is_file(), f"Missing chart file: {disk_path}"

    assert sum(counts.values()) == 20
    assert all(count > 0 for count in counts.values())


def test_filter_charts_by_category_and_query():
    all_charts = Chart_Display.filter_charts("All", "")
    assert len(all_charts) == 20
    assert all_charts == list(Chart_Display.IMAGE_FILES.keys())

    # Category totals add up to 20
    categorised = []
    for cat in Chart_Display.VALID_CATEGORIES:
        cat_list = Chart_Display.filter_charts(cat, "")
        assert len(cat_list) > 0
        assert all(Chart_Display.IMAGE_FILES[fn]["category"] == cat for fn in cat_list)
        categorised.extend(cat_list)
    assert len(categorised) == 20

    # Caption match (case-insensitive)
    vrm_hits = Chart_Display.filter_charts("All", "vrm")
    assert "vrm optimal placements heatmap.png" in vrm_hits
    assert "vrm raw placements heatmap.png" in vrm_hits

    # Notes match (case-insensitive)
    notes_hits = Chart_Display.filter_charts("Growth & Heights", "1 block higher")
    assert notes_hits == ["hat_height_probability_distribution.png"]

    # Whitespace / None tolerance & empty match
    assert Chart_Display.filter_charts(None, "   ") == all_charts
    assert Chart_Display.filter_charts("Spread & Rates", "nonexistent_term_xyz") == []


def test_zoom_and_rotation_math():
    assert Chart_Display.clamp_zoom(0.01) == pytest.approx(Chart_Display.MIN_ZOOM)
    assert Chart_Display.clamp_zoom(99.0) == pytest.approx(Chart_Display.MAX_ZOOM)
    assert Chart_Display.clamp_zoom(1.5) == pytest.approx(1.5)
    assert Chart_Display.clamp_zoom("bad") == pytest.approx(1.0)
    assert Chart_Display.clamp_zoom(float("nan")) == pytest.approx(1.0)

    angle = 0
    expected_cycle = [90, 180, 270, 0]
    for expected in expected_cycle:
        angle = Chart_Display.rotate_angle_cw(angle)
        assert angle == expected
    assert Chart_Display.rotate_angle_cw(270, 2) == 90

    # 2000x1000 image in 1000x1000 viewport -> 0.5 at 0/180 deg;
    # rotated 90/270 deg becomes 1000x2000 -> also limited by height -> 0.5,
    # whereas in 1000x500 viewport: 0 deg fits at 0.5, 90 deg fits at 0.25.
    assert Chart_Display.compute_fit_zoom(2000, 1000, 1000, 500, angle=0) == pytest.approx(0.5)
    assert Chart_Display.compute_fit_zoom(2000, 1000, 1000, 500, angle=180) == pytest.approx(0.5)
    assert Chart_Display.compute_fit_zoom(2000, 1000, 1000, 500, angle=90) == pytest.approx(0.25)
    assert Chart_Display.compute_fit_zoom(2000, 1000, 1000, 500, angle=270) == pytest.approx(0.25)


def test_compute_grid_columns_supports_three_to_four_library_columns():
    assert Chart_Display.compute_grid_columns(800, 200) >= 3
    assert Chart_Display.compute_grid_columns(800, 200) == 4
    assert Chart_Display.compute_grid_columns(640, 200) == 3
    assert Chart_Display.compute_grid_columns(120, 200) == 1
    assert Chart_Display.compute_grid_columns(800, 0) == 1


def test_save_chart_copy_writes_and_rotates(tmp_path):
    src_img = Image.new("RGBA", (40, 20), (10, 150, 140, 255))
    src_path = tmp_path / "sample_chart.png"
    src_img.save(src_path)

    plain_copy = tmp_path / "plain_copy.png"
    Chart_Display.save_chart_copy(str(src_path), str(plain_copy), angle=0)
    with Image.open(plain_copy) as check_plain:
        assert check_plain.size == (40, 20)

    rotated_jpg = tmp_path / "rotated_copy.jpg"
    Chart_Display.save_chart_copy(str(src_path), str(rotated_jpg), angle=90)
    with Image.open(rotated_jpg) as check_rot:
        assert check_rot.size == (20, 40)
        assert check_rot.mode == "RGB"


# ---------------------------------------------------------------------------
# Headless UI & Pop-out Photo Viewer tests
# ---------------------------------------------------------------------------

def test_headless_mount_selection_filtering_and_button_styling(monkeypatch):
    fake_tk = _mock_chart_display_tk(monkeypatch)
    root = fake_tk.Tk()
    container = fake_tk.Frame(root)

    view = Chart_Display.mount(container, host_window=root, embedded=True, on_back=lambda: None)
    ctrl = view["controller"]

    # Auto-selects Chart #1 on mount and never creates ToolTips on gallery cards/thumbnails
    first_chart = next(iter(Chart_Display.IMAGE_FILES))
    assert ctrl["state"]["selected"] == first_chart
    assert len(ctrl["state"]["visible"]) == 20
    assert Chart_Display.ToolTip.call_count == 0

    # No constructor tuple padx/pady anywhere
    for widget_cls in (fake_tk.Frame, fake_tk.Label, fake_tk.Button, fake_tk.Entry):
        for call in widget_cls.call_args_list:
            for key in ("padx", "pady"):
                if key in call.kwargs:
                    assert not isinstance(call.kwargs[key], tuple)

    # All buttons use embossed RAISED styling and proper fg contrast
    assert fake_tk.Button.call_count >= 7
    for call in fake_tk.Button.call_args_list:
        kw = call.kwargs
        assert kw.get("relief") == fake_tk.RAISED
        assert kw.get("bd") == 2
        assert kw.get("highlightthickness") == 0
        if kw.get("bg") == colours.warped:
            assert kw.get("fg") == "#111111"
        elif kw.get("bg") == colours.bg_widget:
            assert kw.get("fg") == colours.fg

    # Filtering updates visible charts and auto-selects a valid match
    ctrl["set_category"]("Spread & Rates")
    assert ctrl["state"]["category"] == "Spread & Rates"
    assert len(ctrl["state"]["visible"]) == 4
    assert ctrl["state"]["selected"] in ctrl["state"]["visible"]

    ctrl["set_query"]("crimson")
    assert ctrl["state"]["visible"] == [
        "crimson_fungus_distribution_5x5_dispenser.png",
        "warped_vs_crimson_distribution_repeated_bone_meals.png",
    ]
    assert ctrl["state"]["selected"] == "crimson_fungus_distribution_5x5_dispenser.png"

    ctrl["set_query"]("crimson fungi spread")
    assert ctrl["state"]["visible"] == ["crimson_fungus_distribution_5x5_dispenser.png"]

    # Empty search handles gracefully without crashing
    ctrl["set_query"]("definitely_no_such_chart")
    assert ctrl["state"]["visible"] == []
    assert ctrl["state"]["selected"] is None

    ctrl["clear_filters"]()
    assert len(ctrl["state"]["visible"]) == 20
    assert ctrl["state"]["selected"] == first_chart

    view["cleanup"]()


def test_headless_open_image_viewer_controls_and_cleanup(monkeypatch, tmp_path):
    fake_tk = _mock_chart_display_tk(monkeypatch)
    monkeypatch.setattr(Chart_Display.ImageTk, "PhotoImage", MagicMock(return_value=MagicMock()))
    monkeypatch.setattr(Chart_Display.messagebox, "showerror", MagicMock())

    dest_file = tmp_path / "saved_chart.png"
    asksave_mock = MagicMock(return_value=str(dest_file))
    monkeypatch.setattr(Chart_Display.filedialog, "asksaveasfilename", asksave_mock)

    open_file_mock = MagicMock()
    monkeypatch.setattr(Chart_Display, "open_file", open_file_mock)

    root = fake_tk.Tk()
    container = fake_tk.Frame(root)
    view = Chart_Display.mount(container, host_window=root, embedded=True, on_back=lambda: None)
    ctrl = view["controller"]

    # Capture popup Toplevel & control bar buttons
    created_popups = []
    orig_toplevel = fake_tk.Toplevel.side_effect
    fake_tk.Toplevel.side_effect = lambda *a, **kw: (created_popups.append(orig_toplevel(*a, **kw)) or created_popups[-1])

    # Capture created Menu instances to verify menu item commands
    created_menus = []
    orig_menu = fake_tk.Menu.side_effect
    fake_tk.Menu.side_effect = lambda *a, **kw: (created_menus.append(orig_menu(*a, **kw)) or created_menus[-1])

    fake_tk.Button.reset_mock()
    popup = ctrl["open_selected"]()
    assert popup is created_popups[0]
    viewer = popup._chart_viewer

    # Verify all popup control bar buttons are embossed RAISED
    popup_btn_texts = []
    for call in fake_tk.Button.call_args_list:
        kw = call.kwargs
        assert kw.get("relief") == fake_tk.RAISED
        assert kw.get("bd") == 2
        assert kw.get("highlightthickness") == 0
        popup_btn_texts.append(kw.get("text"))
    assert popup_btn_texts == ["< Prev", "Next >", "-", "Fit", "100%", "+", "Rotate 90\u00b0", "Save As..."]

    # Verify required keyboard shortcuts are bound on the popup window
    for seq in ("<Escape>", "<Left>", "<Right>", "<plus>", "<minus>", "<Key-0>", "<Key-1>", "<r>", "<Control-s>"):
        assert seq in popup._test_bindings

    # Navigation Next / Prev
    initial_name = viewer["state"]["filename"]
    viewer["next"]()
    assert viewer["state"]["index"] == 1
    assert viewer["state"]["filename"] != initial_name
    viewer["prev"]()
    assert viewer["state"]["index"] == 0
    assert viewer["state"]["filename"] == initial_name

    # Zoom 100%, Zoom In, Zoom Out, Fit
    viewer["zoom_actual"]()
    assert viewer["state"]["fit_mode"] is False
    assert viewer["state"]["zoom"] == pytest.approx(1.0)

    viewer["zoom_in"]()
    assert viewer["state"]["zoom"] == pytest.approx(Chart_Display.ZOOM_STEP)

    viewer["zoom_out"]()
    assert viewer["state"]["zoom"] == pytest.approx(1.0)

    viewer["zoom_fit"]()
    assert viewer["state"]["fit_mode"] is True

    # Rotate 90 degrees CW cycles through 90/180/270/0
    viewer["rotate_cw"]()
    assert viewer["state"]["angle"] == 90
    viewer["rotate_cw"]()
    assert viewer["state"]["angle"] == 180

    # Save copy via mocked filedialog writes rotated image
    viewer["save_copy"]()
    asksave_mock.assert_called_once()
    assert dest_file.is_file()

    # Trigger keyboard shortcuts directly on popup bindings
    for fn in popup._test_bindings["<Right>"]:
        fn(SimpleNamespace())
    assert viewer["state"]["index"] == 1
    for fn in popup._test_bindings["<Left>"]:
        fn(SimpleNamespace())
    assert viewer["state"]["index"] == 0

    for fn in popup._test_bindings["<Key-1>"]:
        fn(SimpleNamespace())
    assert viewer["state"]["zoom"] == pytest.approx(1.0)
    for fn in popup._test_bindings["<plus>"]:
        fn(SimpleNamespace())
    assert viewer["state"]["zoom"] == pytest.approx(Chart_Display.ZOOM_STEP)
    for fn in popup._test_bindings["<minus>"]:
        fn(SimpleNamespace())
    assert viewer["state"]["zoom"] == pytest.approx(1.0)
    for fn in popup._test_bindings["<Key-0>"]:
        fn(SimpleNamespace())
    assert viewer["state"]["fit_mode"] is True

    # Open in system viewer menu action invokes open_file cleanly
    sys_viewer_cmds = [
        call.kwargs["command"]
        for menu in created_menus
        for call in menu.add_command.call_args_list
        if call.kwargs.get("label") == "Open in System Viewer"
    ]
    assert len(sys_viewer_cmds) == 1
    sys_viewer_cmds[0]()
    open_file_mock.assert_called_once_with(viewer["state"]["path"])

    # Card click selects chart; double-click opens a second pop-out window
    second_chart = list(Chart_Display.IMAGE_FILES.keys())[1]
    second_card = ctrl["cards"][second_chart]["card"]
    for fn in second_card._test_bindings["<Button-1>"]:
        fn(SimpleNamespace())
    assert ctrl["state"]["selected"] == second_chart

    for fn in second_card._test_bindings["<Double-Button-1>"]:
        fn(SimpleNamespace())
    assert len(created_popups) == 2

    # Cleanup destroys all open popups cleanly
    view["cleanup"]()
    for p in created_popups:
        p.destroy.assert_called()
    assert len(ctrl["open_popups"]) == 0


def test_inspector_action_row_packed_before_notes_and_search_no_double_bind(monkeypatch):
    fake_tk = _mock_chart_display_tk(monkeypatch)

    created_buttons = []
    orig_btn = fake_tk.Button.side_effect
    fake_tk.Button.side_effect = lambda *a, **kw: (created_buttons.append(orig_btn(*a, **kw)) or created_buttons[-1])

    created_labels = []
    orig_lbl = fake_tk.Label.side_effect
    fake_tk.Label.side_effect = lambda *a, **kw: (created_labels.append(orig_lbl(*a, **kw)) or created_labels[-1])

    created_entries = []
    orig_entry = fake_tk.Entry.side_effect
    fake_tk.Entry.side_effect = lambda *a, **kw: (created_entries.append(orig_entry(*a, **kw)) or created_entries[-1])

    created_vars = []
    orig_var = fake_tk.StringVar.side_effect
    fake_tk.StringVar.side_effect = lambda *a, **kw: (created_vars.append(orig_var(*a, **kw)) or created_vars[-1])

    root = fake_tk.Tk()
    container = fake_tk.Frame(root)
    view = Chart_Display.mount(container, host_window=root, embedded=True, on_back=lambda: None)

    assert view["minsize"] == (880, 580)

    # action_row must be packed (side=BOTTOM) BEFORE the expanding notes_box
    open_btn = next(b for b in created_buttons if b._test_kwargs.get("text") == "Open Photo Window")
    notes_heading = next(lbl for lbl in created_labels if lbl._test_kwargs.get("text") == "Notes")
    assert all(lbl._test_kwargs.get("text") != "NOTES" for lbl in created_labels)
    action_row = open_btn._test_parent
    notes_box = notes_heading._test_parent
    assert action_row._test_parent is notes_box._test_parent

    pack_index = {widget: (idx, kw) for idx, (widget, kw) in enumerate(fake_tk._pack_log)}
    action_idx, action_kw = pack_index[action_row]
    notes_idx, notes_kw = pack_index[notes_box]
    assert action_kw.get("side") == fake_tk.BOTTOM
    assert notes_kw.get("expand") is True
    assert action_idx < notes_idx

    # Compact filter bar button padding and search entry width
    cat_btns = [b for b in created_buttons if b._test_kwargs.get("text") in Chart_Display.CATEGORIES]
    assert len(cat_btns) == len(Chart_Display.CATEGORIES)
    for b in cat_btns:
        assert b._test_kwargs.get("padx") == 6

    assert len(created_entries) == 1
    search_entry = created_entries[0]
    assert search_entry._test_kwargs.get("width") == 16

    # Search uses trace_add("write", ...) without redundant <KeyRelease> binding
    assert len(created_vars) == 1
    search_var = created_vars[0]
    search_var.trace_add.assert_called_once()
    assert search_var.trace_add.call_args.args[0] == "write"
    assert "<KeyRelease>" not in search_entry._test_bindings

    # Verify trace callback updates query and Escape clears search
    search_var.set("vrm")
    search_var._traces[0]()
    assert view["controller"]["state"]["query"] == "vrm"
    assert view["controller"]["state"]["visible"] == Chart_Display.filter_charts("All", "vrm")
    assert "<Escape>" in search_entry._test_bindings
    search_entry._test_bindings["<Escape>"][0](SimpleNamespace())
    assert search_var.get() == ""

    view["cleanup"]()


def test_popup_status_bar_separate_from_ctrl_bar_and_clamped_sizes(monkeypatch):
    fake_tk = _mock_chart_display_tk(monkeypatch)
    monkeypatch.setattr(Chart_Display.ImageTk, "PhotoImage", MagicMock(return_value=MagicMock()))

    root = fake_tk.Tk()
    container = fake_tk.Frame(root)
    view = Chart_Display.mount(container, host_window=root, embedded=True, on_back=lambda: None)
    ctrl = view["controller"]

    created_buttons = []
    orig_btn = fake_tk.Button.side_effect
    fake_tk.Button.side_effect = lambda *a, **kw: (created_buttons.append(orig_btn(*a, **kw)) or created_buttons[-1])

    created_labels = []
    orig_lbl = fake_tk.Label.side_effect
    fake_tk.Label.side_effect = lambda *a, **kw: (created_labels.append(orig_lbl(*a, **kw)) or created_labels[-1])

    created_popups = []
    orig_toplevel = fake_tk.Toplevel.side_effect
    fake_tk.Toplevel.side_effect = lambda *a, **kw: (created_popups.append(orig_toplevel(*a, **kw)) or created_popups[-1])

    popup = ctrl["open_selected"]()
    save_btn = next(b for b in created_buttons if b._test_kwargs.get("text") == "Save As...")
    ctrl_bar = save_btn._test_parent

    status_lbl = next(
        lbl
        for lbl in created_labels
        if lbl._test_kwargs.get("anchor") == "e" and lbl._test_kwargs.get("fg") == "#D0D0D0"
    )
    status_bar = status_lbl._test_parent
    assert status_bar is not ctrl_bar
    assert status_bar._test_kwargs.get("bg") == colours.off_black

    # No label lives inside ctrl_bar
    for lbl in created_labels:
        assert lbl._test_parent is not ctrl_bar

    pack_index = {widget: kw for widget, kw in fake_tk._pack_log}
    assert pack_index[ctrl_bar].get("side") == fake_tk.TOP
    assert pack_index[status_bar].get("side") == fake_tk.BOTTOM
    assert pack_index[status_bar].get("fill") == fake_tk.X

    popup.minsize.assert_called_with(640, 460)
    geom_arg = popup.geometry.call_args.args[0]
    geom_w, geom_h = (int(v) for v in geom_arg.split("x"))
    assert 640 <= geom_w <= int(1920 * 0.84)
    assert 460 <= geom_h <= int(1080 * 0.82)
    Chart_Display.place_window_safely.assert_called_with(popup, parent=root)

    # Medium screen (1280x720) clamping well below taskbar
    root.winfo_screenwidth.return_value = 1280
    root.winfo_screenheight.return_value = 720
    med_popup = ctrl["open_selected"]()
    med_geom = med_popup.geometry.call_args.args[0]
    mw, mh = (int(v) for v in med_geom.split("x"))
    assert mw <= int(1280 * 0.84)
    assert mh <= int(720 * 0.82)

    # Small screen clamping on pop-out viewer
    root.winfo_screenwidth.return_value = 700
    root.winfo_screenheight.return_value = 500
    small_popup = ctrl["open_selected"]()
    small_popup.minsize.assert_called_with(574, 420)
    small_geom = small_popup.geometry.call_args.args[0]
    sw, sh = (int(v) for v in small_geom.split("x"))
    assert sw <= 574
    assert sh <= 420

    view["cleanup"]()


def test_start_clamps_minsize_and_size_on_high_dpi_small_screen(monkeypatch):
    fake_tk = _mock_chart_display_tk(monkeypatch)
    monkeypatch.setattr(Chart_Display, "get_ui_scale", lambda _w=None: 1.5)

    created_toplevels = []
    orig_toplevel = fake_tk.Toplevel.side_effect

    def _make_small_screen_toplevel(*a, **kw):
        tl = orig_toplevel(*a, **kw)
        tl.winfo_screenwidth.return_value = 1280
        tl.winfo_screenheight.return_value = 720
        created_toplevels.append(tl)
        return tl

    fake_tk.Toplevel.side_effect = _make_small_screen_toplevel

    root = fake_tk.Tk()
    child = Chart_Display.start(root)
    assert child is created_toplevels[0]

    expected_w = int(1280 * 0.92)
    expected_h = int(720 * 0.90)
    child.minsize.assert_called_once_with(expected_w, expected_h)
    child.geometry.assert_called_once_with(f"{expected_w}x{expected_h}")


def test_chart_help_uses_show_help_dialog_and_helpers_help_dialog(monkeypatch):
    fake_tk = _mock_chart_display_tk(monkeypatch)
    help_spy = MagicMock()
    monkeypatch.setattr(Chart_Display, "show_help_dialog", help_spy)

    root = fake_tk.Tk()
    container = fake_tk.Frame(root)
    view = Chart_Display.mount(container, host_window=root, embedded=True, on_back=lambda: None)
    view["controller"]["show_help"]()
    help_spy.assert_called_once()
    assert help_spy.call_args.args[0] == "Chart Viewer Help"
    assert help_spy.call_args.kwargs.get("parent") is root
    assert help_spy.call_args.kwargs.get("width") == 580
    view["cleanup"]()

    # Exercise helpers.show_help_dialog directly
    helpers_tk = _fake_tk_module()
    monkeypatch.setattr(helpers, "tk", helpers_tk)
    monkeypatch.setattr(helpers, "set_title_and_icon", MagicMock())
    monkeypatch.setattr(helpers, "get_ui_scale", lambda _w=None: 1.0)

    parent = helpers_tk.Tk()
    parent.winfo_rootx.return_value = 200
    parent.winfo_rooty.return_value = 100
    parent.winfo_width.return_value = 1000
    parent.winfo_height.return_value = 700

    dlg = helpers.show_help_dialog("Help Title", "Detailed help text", parent=parent, width=580)
    dlg.configure.assert_called_with(bg="#191919")
    dlg.transient.assert_called_once_with(parent)
    dlg.grab_set.assert_called_once()
    assert "<Escape>" in dlg._test_bindings

    lbl_call = helpers_tk.Label.call_args
    assert lbl_call.kwargs.get("bg") == "#191919"
    assert lbl_call.kwargs.get("fg") == "#F0F0F0"
    assert lbl_call.kwargs.get("wraplength") == 524

    btn_call = helpers_tk.Button.call_args
    assert btn_call.kwargs.get("text") == "Close"
    assert btn_call.kwargs.get("relief") == helpers_tk.RAISED
    assert btn_call.kwargs.get("bd") == 2
    assert btn_call.kwargs.get("highlightthickness") == 0


def test_show_custom_message_centers_over_parent_and_supports_extra_button(monkeypatch):
    fake_tk = _fake_tk_module()
    monkeypatch.setattr(helpers, "tk", fake_tk)
    monkeypatch.setattr(helpers, "set_title_and_icon", MagicMock())

    created_dialogs = []
    orig_tl = fake_tk.Toplevel.side_effect
    fake_tk.Toplevel.side_effect = lambda *a, **kw: (created_dialogs.append(orig_tl(*a, **kw)) or created_dialogs[-1])

    created_buttons = []
    orig_btn = fake_tk.Button.side_effect
    fake_tk.Button.side_effect = lambda *a, **kw: (created_buttons.append(orig_btn(*a, **kw)) or created_buttons[-1])

    parent = fake_tk.Tk()
    parent.winfo_rootx.return_value = 100
    parent.winfo_rooty.return_value = 80
    parent.winfo_width.return_value = 1000
    parent.winfo_height.return_value = 800

    extra_cb = MagicMock()
    helpers.show_custom_message(
        title="Success",
        message="Export complete.",
        file_path="out.txt",
        open_button_colour=colours.aqua_green,
        close_button_colour=colours.crimson,
        bg_colour=colours.bg,
        fg_colour=colours.fg,
        fg_button_colour=None,
        parent=parent,
        extra_button_text="Open Folder",
        extra_button_command=extra_cb,
        extra_button_colour=colours.warped,
    )

    dlg = created_dialogs[0]
    geom_str = dlg.geometry.call_args.args[0]
    size_part, x_str, y_str = geom_str.split("+")
    w_val, h_val = (int(v) for v in size_part.split("x"))
    expected_x = max(0, min(100 + (1000 - w_val) // 2, 1920 - w_val - 16))
    expected_y = max(0, min(80 + (800 - h_val) // 2, 1080 - h_val - 48))
    assert int(x_str) == expected_x
    assert int(y_str) == expected_y

    assert [b._test_kwargs.get("text") for b in created_buttons] == ["Open File", "Open Folder", "Close"]
    for b in created_buttons:
        assert b._test_kwargs.get("relief") == fake_tk.RAISED
        assert b._test_kwargs.get("bd") == 2
        assert b._test_kwargs.get("highlightthickness") == 0

    extra_btn = created_buttons[1]
    assert extra_btn._test_kwargs.get("fg") == "#111111"
    extra_btn._test_kwargs["command"]()
    dlg.destroy.assert_called_once()
    extra_cb.assert_called_once()

    # Fallback to screen center when parent is None
    helpers.show_custom_message(
        title="Info",
        message="Screen centred.",
        file_path="out.txt",
        open_button_colour=colours.aqua_green,
        close_button_colour=colours.crimson,
        bg_colour=colours.bg,
        fg_colour=colours.fg,
        fg_button_colour=None,
        parent=None,
    )
    dlg2 = created_dialogs[1]
    geom2 = dlg2.geometry.call_args.args[0]
    size2, x2_str, y2_str = geom2.split("+")
    w2, h2 = (int(v) for v in size2.split("x"))
    assert int(x2_str) == max(0, min((1920 // 2) - (w2 // 2), 1920 - w2 - 16))
    assert int(y2_str) == max(0, min((1080 // 2) - (h2 // 2), 1080 - h2 - 48))


def test_tooltip_show_tip_withdraws_updates_and_deiconifies(monkeypatch):
    fake_tk = _fake_tk_module()
    monkeypatch.setattr(helpers, "tk", fake_tk)

    widget = fake_tk.Label()
    tip = helpers.ToolTip(widget, "Opaque tooltip text")
    tip.show_tip(300, 200)

    tw = tip.tip_window
    assert tw is not None
    call_names = [c[0] for c in tw.mock_calls]
    for required in ("withdraw", "update_idletasks", "deiconify", "lift"):
        assert required in call_names
    assert (
        call_names.index("withdraw")
        < call_names.index("update_idletasks")
        < call_names.index("deiconify")
        < call_names.index("lift")
    )
    tw.configure.assert_called_with(bg="#111111")
    tw.wm_overrideredirect.assert_called_with(True)
    tw.attributes.assert_called_with("-topmost", True)

    lbl_call = fake_tk.Label.call_args
    assert lbl_call.kwargs.get("bg") == "#ffffe0"
    assert lbl_call.kwargs.get("fg") == "#111111"
    assert lbl_call.kwargs.get("wraplength") == 320

    # Positioned at (x + 14, y + 14) clamped within screen
    tw.wm_geometry.assert_called_with("+314+214")
    tip.hide_tip()

    # Edge-of-screen clamping
    tip.show_tip(1900, 1070)
    tw2 = tip.tip_window
    geom2 = tw2.wm_geometry.call_args.args[0]
    gx, gy = (int(v) for v in geom2.lstrip("+").split("+"))
    assert gx <= 1920 - 600 - 8
    assert gy <= 1080 - 400 - 8
