"""Unit and headless UI tests for the redesigned Chart Viewer."""

from pathlib import Path
import sys
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from PIL import Image

from src import i18n
from src.ui import chart_viewer
from src.core import settings
from src.core.settings import resource_path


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
    """Patch chart_viewer's tkinter and helper bindings for headless testing."""
    fake_tk = _fake_tk_module()
    monkeypatch.setattr(chart_viewer, "tk", fake_tk)
    monkeypatch.setattr(chart_viewer, "set_title_and_icon", MagicMock())
    monkeypatch.setattr(chart_viewer, "place_window_safely", MagicMock())
    monkeypatch.setattr(chart_viewer, "swap_window_menu", MagicMock())
    monkeypatch.setattr(chart_viewer, "get_ui_scale", lambda _w=None: 1.0)
    monkeypatch.setattr(
        chart_viewer,
        "create_view_header",
        lambda parent, title, on_back=None: fake_tk.Frame(parent),
    )
    monkeypatch.setattr(chart_viewer, "ToolTip", MagicMock())
    monkeypatch.setattr(chart_viewer, "bind_canvas_mousewheel", lambda _s, _c: MagicMock())
    return fake_tk


# ---------------------------------------------------------------------------
# Metadata, paths, filtering, grid, and viewer math unit tests
# ---------------------------------------------------------------------------

def test_chart_catalogue_files_exist_and_filter_by_category_and_query():
    assert len(chart_viewer.IMAGE_FILES) == 25
    counts = {cat: 0 for cat in chart_viewer.VALID_CATEGORIES}

    for filename, details in chart_viewer.IMAGE_FILES.items():
        assert details["category"] in chart_viewer.VALID_CATEGORIES
        assert isinstance(details["caption"], str) and details["caption"].strip()
        assert isinstance(details["notes"], str) and details["notes"].strip()
        counts[details["category"]] += 1

        disk_path = Path(resource_path(f"src/assets/images/charts/{filename}"))
        assert disk_path.is_file(), f"Missing chart file: {disk_path}"

    assert sum(counts.values()) == 25
    assert all(count > 0 for count in counts.values())

    all_charts = chart_viewer.filter_charts("All", "")
    assert len(all_charts) == 25
    assert all_charts == list(chart_viewer.IMAGE_FILES.keys())

    # Category totals add up to 25
    categorised = []
    for cat in chart_viewer.VALID_CATEGORIES:
        cat_list = chart_viewer.filter_charts(cat, "")
        assert len(cat_list) > 0
        assert all(chart_viewer.IMAGE_FILES[fn]["category"] == cat for fn in cat_list)
        categorised.extend(cat_list)
    assert len(categorised) == 25

    # Caption match (case-insensitive)
    vrm_hits = chart_viewer.filter_charts("All", "vrm")
    assert "vrm_optimal_placements_heatmap.png" in vrm_hits
    assert "vrm_raw_placements_heatmap.png" in vrm_hits
    assert "vrm_optimal_layout_3d.png" in vrm_hits

    # Notes match (case-insensitive)
    notes_hits = chart_viewer.filter_charts("Growth & Heights", "1 block higher")
    assert notes_hits == ["hat_height_probability_distribution.png"]

    # The translated words on screen match too
    i18n.set_language("de")
    try:
        assert "shroomlight_heatmap_v2_3d.jpg" in chart_viewer.filter_charts("All", "pilzlicht")
    finally:
        i18n.set_language("en")

    # Whitespace / None tolerance & empty match
    assert chart_viewer.filter_charts(None, "   ") == all_charts
    assert chart_viewer.filter_charts("Spread & Rates", "nonexistent_term_xyz") == []


def test_zoom_and_rotation_math():
    assert chart_viewer.clamp_zoom(0.01) == pytest.approx(chart_viewer.MIN_ZOOM)
    assert chart_viewer.clamp_zoom(99.0) == pytest.approx(chart_viewer.MAX_ZOOM)
    assert chart_viewer.clamp_zoom(1.5) == pytest.approx(1.5)
    assert chart_viewer.clamp_zoom("bad") == pytest.approx(1.0)
    assert chart_viewer.clamp_zoom(float("nan")) == pytest.approx(1.0)

    angle = 0
    expected_cycle = [90, 180, 270, 0]
    for expected in expected_cycle:
        angle = chart_viewer.rotate_angle_cw(angle)
        assert angle == expected
    assert chart_viewer.rotate_angle_cw(270, 2) == 90

    # 2000x1000 image in 1000x1000 viewport -> 0.5 at 0/180 deg;
    # rotated 90/270 deg becomes 1000x2000 -> also limited by height -> 0.5,
    # whereas in 1000x500 viewport: 0 deg fits at 0.5, 90 deg fits at 0.25.
    assert chart_viewer.compute_fit_zoom(2000, 1000, 1000, 500, angle=0) == pytest.approx(0.5)
    assert chart_viewer.compute_fit_zoom(2000, 1000, 1000, 500, angle=180) == pytest.approx(0.5)
    assert chart_viewer.compute_fit_zoom(2000, 1000, 1000, 500, angle=90) == pytest.approx(0.25)
    assert chart_viewer.compute_fit_zoom(2000, 1000, 1000, 500, angle=270) == pytest.approx(0.25)


def test_zoomed_view_renders_only_the_visible_tile():
    # a 484% view of a 4347x2312 chart must draw a view-sized tile, not a 21000 px image
    full_w, full_h = int(4347 * 4.84), int(2312 * 4.84)
    for left, top in ((0, 0), (9000, 4000), (full_w, full_h)):
        x0, y0, x1, y1 = chart_viewer.compute_tile_box(left, top, 1200, 800, full_w, full_h)
        assert 0 <= x0 <= x1 <= full_w and 0 <= y0 <= y1 <= full_h
        assert x1 - x0 <= 1200 * 1.5 + 1 and y1 - y0 <= 800 * 1.5 + 1


def test_save_chart_copy_writes_and_rotates(tmp_path):
    src_img = Image.new("RGBA", (40, 20), (10, 150, 140, 255))
    src_path = tmp_path / "sample_chart.png"
    src_img.save(src_path)

    plain_copy = tmp_path / "plain_copy.png"
    chart_viewer.save_chart_copy(str(src_path), str(plain_copy), angle=0)
    with Image.open(plain_copy) as check_plain:
        assert check_plain.size == (40, 20)

    rotated_jpg = tmp_path / "rotated_copy.jpg"
    chart_viewer.save_chart_copy(str(src_path), str(rotated_jpg), angle=90)
    with Image.open(rotated_jpg) as check_rot:
        assert check_rot.size == (20, 40)
        assert check_rot.mode == "RGB"

    # an unknown or missing extension saves a PNG instead of raising
    for name in ("no_extension", "odd.zzz"):
        written = chart_viewer.save_chart_copy(str(src_path), str(tmp_path / name), angle=90)
        with Image.open(written) as check_png:
            assert check_png.format == "PNG" and check_png.size == (20, 40)


# ---------------------------------------------------------------------------
# Headless UI & Pop-out Photo Viewer tests
# ---------------------------------------------------------------------------


def test_headless_open_image_viewer_controls_and_cleanup(monkeypatch, tmp_path):
    fake_tk = _mock_chart_display_tk(monkeypatch)
    monkeypatch.setattr(chart_viewer.ImageTk, "PhotoImage", MagicMock(return_value=MagicMock()))
    monkeypatch.setattr(chart_viewer.messagebox, "showerror", MagicMock())

    dest_file = tmp_path / "saved_chart.png"
    asksave_mock = MagicMock(return_value=str(dest_file))
    monkeypatch.setattr(chart_viewer.filedialog, "asksaveasfilename", asksave_mock)

    open_file_mock = MagicMock()
    monkeypatch.setattr(chart_viewer, "open_file", open_file_mock)

    root = fake_tk.Tk()
    container = fake_tk.Frame(root)
    view = chart_viewer.mount(container, host_window=root, embedded=True, on_back=lambda: None)
    ctrl = view["controller"]

    # Capture popup Toplevel & control bar buttons
    created_popups = []
    orig_toplevel = fake_tk.Toplevel.side_effect
    fake_tk.Toplevel.side_effect = lambda *a, **kw: (created_popups.append(orig_toplevel(*a, **kw)) or created_popups[-1])

    # Capture created Menu instances to verify menu item commands
    created_menus = []
    orig_menu = fake_tk.Menu.side_effect
    fake_tk.Menu.side_effect = lambda *a, **kw: (created_menus.append(orig_menu(*a, **kw)) or created_menus[-1])

    popup = ctrl["open_selected"]()
    assert popup is created_popups[0]
    viewer = popup._chart_viewer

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
    assert viewer["state"]["zoom"] == pytest.approx(chart_viewer.ZOOM_STEP)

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
    assert viewer["state"]["zoom"] == pytest.approx(chart_viewer.ZOOM_STEP)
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
    second_chart = list(chart_viewer.IMAGE_FILES.keys())[1]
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


@pytest.mark.real_prefs_path
@pytest.mark.skipif(sys.platform.startswith("win"), reason="pathlib cannot pretend to be POSIX on Windows")
def test_preferences_load_get_save_and_error_resilience(monkeypatch, tmp_path):
    # POSIX path resolution and fallback when ~/.config is not a directory
    monkeypatch.setattr(settings.os, "name", "posix")
    monkeypatch.setattr(settings.sys, "platform", "linux")
    monkeypatch.setattr(settings.Path, "home", lambda: tmp_path)
    # CI runners (and many desktops) export XDG_CONFIG_HOME, which would override ~/.config
    monkeypatch.delenv("XDG_CONFIG_HOME", raising=False)

    posix_path = settings._preferences_path()
    assert posix_path == tmp_path / ".config" / "Stemlight" / "preferences.json"

    # Empty / absent preferences file returns defaults safely
    assert settings.load_preferences() == {}
    assert settings.get_preference("font_size", "medium") == "medium"

    # Save and reload preferences across calls
    updated = settings.save_preference("font_size", "large")
    assert updated == {"font_size": "large"}
    assert posix_path.is_file()
    assert settings.get_preference("font_size") == "large"

    updated = settings.save_preference("decimal_places", 4)
    assert updated == {"font_size": "large", "decimal_places": 4}
    assert settings.load_preferences() == {"font_size": "large", "decimal_places": 4}

    # Corrupted JSON never crashes load/get/save
    posix_path.write_text("{corrupted json", encoding="utf-8")
    assert settings.load_preferences() == {}
    assert settings.get_preference("font_size", "medium") == "medium"
    recovered = settings.save_preference("font_size", "small")
    assert recovered == {"font_size": "small"}
    assert settings.load_preferences() == {"font_size": "small"}

    # Non-dict JSON payload is ignored cleanly
    posix_path.write_text("[1, 2, 3]", encoding="utf-8")
    assert settings.load_preferences() == {}

    # Fallback to ~/.stemlight_prefs.json when ~/.config is a file
    posix_path.unlink()
    posix_path.parent.rmdir()
    (tmp_path / ".config").rmdir()
    (tmp_path / ".config").write_text("blocker", encoding="utf-8")
    assert settings._preferences_path() == tmp_path / ".stemlight_prefs.json"
    settings.save_preference("theme", "dark")
    assert (tmp_path / ".stemlight_prefs.json").is_file()
    assert settings.get_preference("theme") == "dark"

    # Windows %APPDATA% path resolution
    appdata_dir = tmp_path / "AppData" / "Roaming"
    monkeypatch.setattr(settings.sys, "platform", "win32")
    monkeypatch.setenv("APPDATA", str(appdata_dir))
    assert settings._preferences_path() == appdata_dir / "Stemlight" / "preferences.json"

    # Read-only / unwritable filesystem never crashes save_preference
    ro_path = tmp_path / "readonly" / "prefs.json"
    monkeypatch.setattr(settings, "_preferences_path", lambda: ro_path)
    monkeypatch.setattr(
        settings.Path,
        "write_text",
        lambda *_a, **_kw: (_ for _ in ()).throw(PermissionError("read-only")),
    )
    res = settings.save_preference("safe_key", 123)
    assert res == {"safe_key": 123}


# ---------------------------------------------------------------------------
# Resizable preview pane and photo window sizing
# ---------------------------------------------------------------------------


def test_library_columns_gallery_thumbnails_and_inspector_width():
    assert chart_viewer.compute_grid_columns(800, 200) == 4
    assert chart_viewer.compute_grid_columns(640, 200) == 3
    assert chart_viewer.compute_grid_columns(800, 0) == 1

    # thumbnails narrow to keep three columns, until three cannot fit
    layout = chart_viewer.compute_gallery_layout
    assert layout(930, 275, 208) == (3, 275)
    assert layout(816, 275, 208) == (3, 272)
    assert layout(623, 275, 208) == (2, 275)

    def width(total, desired):
        return chart_viewer.compute_inspector_width(
            total, 12, desired, preferred=580, min_inspector=350, min_gallery=300, three_columns=835
        )

    assert width(1536, None) == 580  # room to spare
    assert width(1300, None) == 1300 - 12 - 835  # thinner so a 3rd column fits
    assert width(900, None) == 350  # too small for 3 columns anyway
    assert width(1536, 900) == 900  # the user's own choice wins
    assert width(1536, 5000) == 1536 - 12 - 300
    assert width(1536, 10) == 350


def test_photo_window_fits_one_monitor_and_matches_windows(monkeypatch):
    widget = MagicMock()
    widget.winfo_screenwidth.return_value = 2560
    widget.winfo_screenheight.return_value = 1440

    # Windows: Tk reports the primary monitor and the work area excludes the taskbar
    monkeypatch.setattr(chart_viewer, "x11_monitors", lambda _w: [])
    monkeypatch.setattr(chart_viewer, "get_monitor_work_area", lambda *_a, **_kw: (0, 0, 2560, 1392))
    windows = chart_viewer.compute_viewer_size(2560, 1440, *chart_viewer._monitor_area(widget))

    # Linux: Tk reports the whole desktop, so the monitor comes from Xinerama
    widget.winfo_screenwidth.return_value = 6200
    widget.winfo_screenheight.return_value = 1920
    monitors = [(2560, 270, 2560, 1440), (0, 270, 2560, 1440), (5120, 0, 1080, 1920)]
    monkeypatch.setattr(chart_viewer, "x11_monitors", lambda _w: monitors)
    linux = chart_viewer.compute_viewer_size(2560, 1440, *chart_viewer._monitor_area(widget))

    # 1883x1152 is what Windows already gave a 16:9 chart on a 1440p screen
    assert linux[:2] == windows[:2] == (1883, 1152)
    assert chart_viewer.pick_monitor(monitors, 5600, 100) == monitors[2]


def test_dragging_the_sash_resizes_and_remembers_the_preview_pane(monkeypatch):
    fake_tk = _mock_chart_display_tk(monkeypatch)
    monkeypatch.setattr(chart_viewer.ImageTk, "PhotoImage", MagicMock(return_value=MagicMock()))
    monkeypatch.setattr(chart_viewer, "get_preference", lambda _k, default=None: default)
    saved = MagicMock()
    monkeypatch.setattr(chart_viewer, "save_preference", saved)

    frames = []
    make_frame = fake_tk.Frame.side_effect
    fake_tk.Frame.side_effect = lambda *a, **kw: (frames.append(make_frame(*a, **kw)) or frames[-1])
    view = chart_viewer.mount(fake_tk.Frame(), host_window=fake_tk.Tk(), saved_state={"inspector_w": 400})
    assert view["get_state"]()["inspector_w"] == 400

    sash = next(f for f in frames if f._test_kwargs.get("cursor") == "sb_h_double_arrow")
    fire = lambda seq, x: [fn(SimpleNamespace(x_root=x)) for fn in sash._test_bindings[seq]]

    # a click without movement changes nothing
    fire("<ButtonPress-1>", 500)
    fire("<ButtonRelease-1>", 500)
    saved.assert_not_called()

    # the fake pane is 820 wide; dragging left makes it wider
    split_pane = sash._test_parent
    split_pane.winfo_width.return_value = 2400
    fire("<ButtonPress-1>", 500)
    fire("<B1-Motion>", 300)
    fire("<ButtonRelease-1>", 300)
    assert view["get_state"]()["inspector_w"] == 1020
    saved.assert_called_once_with(chart_viewer.INSPECTOR_WIDTH_PREF, 1020)

