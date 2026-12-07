"""Unit and headless UI tests for the redesigned Chart Viewer."""

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from PIL import Image

from src import Chart_Display
from src.assets import colours, helpers
from src.assets.helpers import resource_path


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

        disk_path = Path(resource_path(f"src/assets/images/charts/{filename}"))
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
    assert "vrm_optimal_placements_heatmap.png" in vrm_hits
    assert "vrm_raw_placements_heatmap.png" in vrm_hits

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


def test_preferences_load_get_save_and_error_resilience(monkeypatch, tmp_path):
    # POSIX path resolution and fallback when ~/.config is not a directory
    monkeypatch.setattr(helpers.os, "name", "posix")
    monkeypatch.setattr(helpers.sys, "platform", "linux")
    monkeypatch.setattr(helpers.Path, "home", lambda: tmp_path)
    # CI runners (and many desktops) export XDG_CONFIG_HOME, which would override ~/.config
    monkeypatch.delenv("XDG_CONFIG_HOME", raising=False)

    posix_path = helpers._preferences_path()
    assert posix_path == tmp_path / ".config" / "Stemlight" / "preferences.json"

    # Empty / absent preferences file returns defaults safely
    assert helpers.load_preferences() == {}
    assert helpers.get_preference("font_size", "medium") == "medium"

    # Save and reload preferences across calls
    updated = helpers.save_preference("font_size", "large")
    assert updated == {"font_size": "large"}
    assert posix_path.is_file()
    assert helpers.get_preference("font_size") == "large"

    updated = helpers.save_preference("decimal_places", 4)
    assert updated == {"font_size": "large", "decimal_places": 4}
    assert helpers.load_preferences() == {"font_size": "large", "decimal_places": 4}

    # Corrupted JSON never crashes load/get/save
    posix_path.write_text("{corrupted json", encoding="utf-8")
    assert helpers.load_preferences() == {}
    assert helpers.get_preference("font_size", "medium") == "medium"
    recovered = helpers.save_preference("font_size", "small")
    assert recovered == {"font_size": "small"}
    assert helpers.load_preferences() == {"font_size": "small"}

    # Non-dict JSON payload is ignored cleanly
    posix_path.write_text("[1, 2, 3]", encoding="utf-8")
    assert helpers.load_preferences() == {}

    # Fallback to ~/.stemlight_prefs.json when ~/.config is a file
    posix_path.unlink()
    posix_path.parent.rmdir()
    (tmp_path / ".config").rmdir()
    (tmp_path / ".config").write_text("blocker", encoding="utf-8")
    assert helpers._preferences_path() == tmp_path / ".stemlight_prefs.json"
    helpers.save_preference("theme", "dark")
    assert (tmp_path / ".stemlight_prefs.json").is_file()
    assert helpers.get_preference("theme") == "dark"

    # Windows %APPDATA% path resolution
    appdata_dir = tmp_path / "AppData" / "Roaming"
    monkeypatch.setattr(helpers.sys, "platform", "win32")
    monkeypatch.setenv("APPDATA", str(appdata_dir))
    assert helpers._preferences_path() == appdata_dir / "Stemlight" / "preferences.json"

    # Read-only / unwritable filesystem never crashes save_preference
    ro_path = tmp_path / "readonly" / "prefs.json"
    monkeypatch.setattr(helpers, "_preferences_path", lambda: ro_path)
    monkeypatch.setattr(
        helpers.Path,
        "write_text",
        lambda *_a, **_kw: (_ for _ in ()).throw(PermissionError("read-only")),
    )
    res = helpers.save_preference("safe_key", 123)
    assert res == {"safe_key": 123}
