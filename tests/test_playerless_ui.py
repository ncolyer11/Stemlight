"""Tests for Playerless Core Tools UI helpers, legacy YAML compatibility, and headless view lifecycle."""

from pathlib import Path
import sys
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from src.Assets.constants import (
    CLEARED,
    CRIMSON,
    DEFAULT_OPTIMISER,
    DEFAULT_SOLVER,
    OPTIMISER_BNB,
    OPTIMISER_DISPLAY_NAMES,
    OPTIMISER_SA,
    SOLVER_DISPLAY_NAMES,
    SOLVER_EXACT,
    SOLVER_KIRKWOOD,
    SOLVER_LIGHT,
    WARPED,
    WARTS_PER_BM,
)
from src.Assets.data_classes import Dimensions, Dispenser, PlayerlessCore
from src import Playerless_Core_Tools_Frontend as pct_ui
from src.Playerless_Core_Tools_Backend import estimate_optimiser_compute_info
import Main_Menu


class _FakeVar:
    def __init__(self, value=None):
        self._val = value

    def get(self):
        return self._val

    def set(self, value):
        self._val = value


def _make_widget_factory():
    """Create lightweight MagicMock widgets whose StringVar/DoubleVar behave like real Tk vars."""
    def _widget(*args, **kwargs):
        w = MagicMock()
        state = dict(kwargs)
        state.setdefault("values", ())
        state.setdefault("state", "normal")
        w.cget.side_effect = lambda key: state.get(key)

        def _cfg(**kw):
            state.update(kw)

        w.configure.side_effect = _cfg
        w.config.side_effect = _cfg
        w.after.return_value = "after_1"
        return w
    return _widget


def _patch_headless_tk(monkeypatch):
    wf = _make_widget_factory()
    monkeypatch.setattr(pct_ui.tk, "StringVar", lambda value="": _FakeVar(value))
    monkeypatch.setattr(pct_ui.tk, "DoubleVar", lambda value=0.0: _FakeVar(value))
    monkeypatch.setattr(pct_ui.tk, "IntVar", lambda value=0: _FakeVar(value))
    monkeypatch.setattr(pct_ui.tk, "BooleanVar", lambda value=False: _FakeVar(bool(value)))
    monkeypatch.setattr(pct_ui.tk, "Frame", wf)
    monkeypatch.setattr(pct_ui.tk, "Label", wf)
    monkeypatch.setattr(pct_ui.tk, "Button", wf)
    monkeypatch.setattr(pct_ui.tk, "Checkbutton", wf)
    monkeypatch.setattr(pct_ui.tk, "Entry", wf)
    monkeypatch.setattr(pct_ui.tk, "Spinbox", wf)
    monkeypatch.setattr(pct_ui.tk, "Scale", wf)
    monkeypatch.setattr(pct_ui.tk, "Canvas", wf)
    monkeypatch.setattr(pct_ui.tk, "Scrollbar", wf)
    monkeypatch.setattr(pct_ui.tk, "Menu", wf)
    monkeypatch.setattr(pct_ui.tk, "Toplevel", wf)
    monkeypatch.setattr(pct_ui.tk, "PhotoImage", lambda *a, **kw: MagicMock())
    monkeypatch.setattr(pct_ui.ttk, "Combobox", wf)
    monkeypatch.setattr(pct_ui.ttk, "Progressbar", wf)
    monkeypatch.setattr(pct_ui.ttk, "Style", lambda *a, **kw: MagicMock())
    monkeypatch.setattr(pct_ui.ImageTk, "PhotoImage", lambda *a, **kw: MagicMock())


def test_default_core_uses_crimson_kirkwood_and_bnb():
    core = pct_ui.build_default_core()
    assert core.nylium_type == CRIMSON
    assert core.solver_type == SOLVER_KIRKWOOD == DEFAULT_SOLVER
    assert core.optimiser_mode == OPTIMISER_BNB == DEFAULT_OPTIMISER
    assert core.run_time == 7
    assert core.blast_chamber_effic == 1.0


def test_all_shipped_layouts_load_with_backward_compatible_defaults():
    import yaml

    layouts_dir = Path(__file__).resolve().parent.parent / "layouts"
    yamls = sorted(layouts_dir.glob("*.yaml"))
    assert yamls, "Expected at least one layout YAML in layouts/"
    for path in yamls:
        raw = yaml.load(path.read_text(encoding="utf-8"), Loader=yaml.FullLoader) or {}
        core = PlayerlessCore.from_yaml(str(path))
        if "solver_type" in raw:
            assert core.solver_type == raw["solver_type"]
        else:
            assert core.solver_type == SOLVER_KIRKWOOD
        if "optimiser_mode" in raw:
            assert core.optimiser_mode == raw["optimiser_mode"]
        else:
            assert core.optimiser_mode == OPTIMISER_BNB


def test_efficiency_label_roundtrip():
    for val in pct_ui.BC_EFFIC_VALS:
        label = pct_ui.format_efficiency_label(val)
        assert pct_ui.parse_efficiency_label(label) == pytest.approx(val)
    assert pct_ui.format_efficiency_label(0.875) == "87.5%"


def test_headless_mount_solver_estimator_optimiser_and_zero_div_guard(monkeypatch):
    _patch_headless_tk(monkeypatch)
    container = _make_widget_factory()()
    host = _make_widget_factory()()
    host.winfo_screenwidth.return_value = 1920
    host.winfo_screenheight.return_value = 1080

    view = pct_ui.mount(container, host_window=host, embedded=True, on_back=lambda: None)
    app = view["app"]

    try:
        # 1. Default Crimson + Kirkwood + BnB with 0 dispensers gives clear BnB guidance
        assert app.L.nylium_type == CRIMSON
        assert app.L.solver_type == SOLVER_KIRKWOOD
        assert "kirkwood" in app.solver_est_detail_var.get().lower()
        assert "ignores run time" in app.run_time_note_var.get().lower()

        # 2. Switching solvers updates compute estimate & L.solver_type
        app.select_solver(SOLVER_EXACT)
        assert app.L.solver_type == SOLVER_EXACT
        assert app.solver_label_var.get() == SOLVER_DISPLAY_NAMES[SOLVER_EXACT]
        assert "2^n" in app.solver_est_detail_var.get().lower() or "exact" in app.solver_est_detail_var.get().lower()

        app.select_solver(SOLVER_LIGHT)
        assert app.L.solver_type == SOLVER_LIGHT
        assert "light math" in app.solver_est_detail_var.get().lower()

        # 3. Switching optimiser mode enables SA Run Time note vs BnB note
        app.select_optimiser_mode(OPTIMISER_SA)
        assert app.L.optimiser_mode == OPTIMISER_SA
        assert app.optimiser_label_var.get() == OPTIMISER_DISPLAY_NAMES[OPTIMISER_SA]
        assert "light" in app.solver_est_headline_var.get().lower()
        assert "timed cooling" in app.run_time_note_var.get().lower()

        app.select_optimiser_mode(OPTIMISER_BNB)
        assert app.L.optimiser_mode == OPTIMISER_BNB
        assert "ignores run time" in app.run_time_note_var.get().lower()

        # 4. Placing a single cleared dispenser produces 0 fungi at end -> display_block_info must not ZeroDivisionError
        app.add_dispenser(2, 2, cleared=True)
        assert app.L.num_disps == 1
        app.display_block_info(2, 2)
        assert app.D.selected_block == (2, 2)

        # 5. Warped toggle shows Warped notice without error
        app.update_nylium_type(WARPED)
        assert app.L.nylium_type == WARPED
        app.warped_notice_frame.grid.assert_called()

        app.update_nylium_type(CRIMSON)
        app.warped_notice_frame.grid_remove.assert_called()
    finally:
        view["cleanup"]()


def test_main_menu_embeds_and_unmounts_playerless_core_tools(monkeypatch):
    _patch_headless_tk(monkeypatch)
    monkeypatch.setattr(Main_Menu.tk, "Frame", _make_widget_factory())
    monkeypatch.setattr(Main_Menu.tk, "Label", _make_widget_factory())
    monkeypatch.setattr(Main_Menu.tk, "Menu", _make_widget_factory())
    monkeypatch.setattr(Main_Menu.tk, "Canvas", _make_widget_factory())

    root = _make_widget_factory()()
    root.geometry.return_value = "720x540+50+50"
    root.winfo_fpixels.return_value = 96.0
    root.winfo_screenwidth.return_value = 1920
    root.winfo_screenheight.return_value = 1080
    root.winfo_x.return_value = 50
    root.winfo_y.return_value = 50

    menu_app = Main_Menu.MainMenuApp(root)
    pct_prog = next(p for p in menu_app.programs if p.label == "Playerless Core Tools")

    menu_app.open_embedded(pct_prog)
    assert menu_app.active_view is not None
    assert menu_app.active_program is pct_prog

    menu_app.back_to_menu()
    assert menu_app.active_view is None
    assert menu_app.active_program is None


def test_grid_canvas_anchor_nw_and_optimising_guards(monkeypatch, tmp_path):
    _patch_headless_tk(monkeypatch)
    container = _make_widget_factory()()
    host = _make_widget_factory()()
    host.winfo_screenwidth.return_value = 1920
    host.winfo_screenheight.return_value = 1080

    view = pct_ui.mount(container, host_window=host, embedded=True, on_back=lambda: None)
    app = view["app"]
    try:
        # P0 #2: grid canvas window must use anchor='nw' to avoid clipping with top-left coords
        app.grid_canvas.create_window.assert_called()
        assert app.grid_canvas.create_window.call_args.kwargs.get("anchor") == "nw"

        # P1 #4: solver/optimiser/nylium mutations blocked while optimising
        app._is_optimising = True
        orig_solver = app.L.solver_type
        orig_mode = app.L.optimiser_mode
        orig_nyl = app.L.nylium_type
        app.select_solver(SOLVER_LIGHT)
        app.select_optimiser_mode(OPTIMISER_SA)
        app.update_nylium_type(WARPED)
        assert app.L.solver_type == orig_solver
        assert app.L.optimiser_mode == orig_mode
        assert app.L.nylium_type == orig_nyl
        app._is_optimising = False
    finally:
        view["cleanup"]()


def test_export_custom_heatmaps_non_square_grid(tmp_path):
    from src.Assets.helpers import export_custom_heatmaps
    import numpy as np

    out_xlsx = tmp_path / "heatmap_9x1.xlsx"
    res = export_custom_heatmaps(Dimensions(9, 1), np.ones((9, 1)) * 0.1, output_path=str(out_xlsx))
    assert res == 0
    assert out_xlsx.exists() and out_xlsx.stat().st_size > 0


def test_tile_images_and_slideswitch_textures_attached_and_cached(monkeypatch):
    _patch_headless_tk(monkeypatch)
    container = _make_widget_factory()()
    host = _make_widget_factory()()
    host.winfo_fpixels.return_value = 96.0
    host.winfo_screenwidth.return_value = 1920
    host.winfo_screenheight.return_value = 1080

    view = pct_ui.mount(container, host_window=host, embedded=True, on_back=lambda: None)
    app = view["app"]
    try:
        # All 5 textures loaded & strongly referenced
        for key in ("dispenser", "cleared", "crimson", "warped", "blocked"):
            assert app._base_pil_tiles[key] is not None
            assert app._fallback_photos[key] is not None
        assert len(app._keep_images) >= 5

        # Native 54x54 sizing up to 8x8 (matching subsample(3, 3) of 160x160 PNGs), smooth scaling down to 28px at 20x20
        assert pct_ui.NATIVE_TILE_PX == 54
        assert app._compute_tile_size(5, 5) == 54
        assert app._compute_tile_size(8, 8) == 54
        assert app._compute_tile_size(20, 20) == 28
        assert 28 <= app._compute_tile_size(12, 12) < 54

        # Grid tiles are raised with phtalo_green background and attached images
        for row in app.grid_buttons:
            for btn in row:
                assert btn.cget("image") is not None
                assert btn._photo is not None
                assert btn.cget("relief") == pct_ui.tk.RAISED
                assert btn.cget("bd") == 1
                assert btn.cget("bg") == pct_ui.colours.phtalo_green

        # Adding normal/cleared dispensers and switching nylium keeps non-None images
        app.add_dispenser(0, 0, cleared=False)
        app.add_dispenser(1, 1, cleared=True)
        app.update_nylium_type(WARPED)
        for row in app.grid_buttons:
            for btn in row:
                assert btn.cget("image") is not None
                assert btn._photo is not None

        # SlideSwitch restores 92x46 geometry and netherrack_circle texture
        sw = app.nylium_switch
        assert (pct_ui.WDTH, pct_ui.HGHT, pct_ui.RAD) == (92, 46, 23)
        assert (sw._switch_w, sw._switch_h, sw._switch_r) == (92, 46, 23)
        assert sw.switch_image is not None
        assert sw._warped_bg is not None
        assert sw._crimson_bg is not None
    finally:
        view["cleanup"]()


def test_raised_button_styling_dark_fg_and_no_global_clam_theme(monkeypatch):
    _patch_headless_tk(monkeypatch)
    style_mock = MagicMock()
    monkeypatch.setattr(pct_ui.ttk, "Style", lambda *a, **kw: style_mock)

    header_calls = []
    orig_create_header = pct_ui.create_view_header

    def _spy_header(*args, **kwargs):
        header_calls.append(kwargs)
        return orig_create_header(*args, **kwargs)

    monkeypatch.setattr(pct_ui, "create_view_header", _spy_header)

    container = _make_widget_factory()()
    host = _make_widget_factory()()
    host.winfo_fpixels.return_value = 96.0
    host.winfo_screenwidth.return_value = 1920
    host.winfo_screenheight.return_value = 1080

    view = pct_ui.mount(container, host_window=host, embedded=True, on_back=lambda: None)
    app = view["app"]
    try:
        # Global ttk theme must NOT be mutated via style.theme_use("clam")
        style_mock.theme_use.assert_not_called()

        # Header back button uses #323231 (colours.bg_widget)
        assert header_calls and header_calls[0].get("btn_bg") == pct_ui.colours.bg_widget

        # Coloured action buttons use relief=raised, bd=2, fg="#111111"
        for btn in (app.optimise_button, app.heatmap_button, app.reset_grid_btn):
            assert btn.cget("relief") == pct_ui.tk.RAISED
            assert btn.cget("bd") == 2
            assert btn.cget("fg") == "#111111"

        # Cancel button starts disabled with cursor="arrow", raises orange/#111111 while running
        assert app.cancel_button.cget("relief") == pct_ui.tk.RAISED
        assert app.cancel_button.cget("bd") == 2
        assert app.cancel_button.cget("cursor") == "arrow"
        app._set_running_ui_state(True)
        assert app.cancel_button.cget("bg") == pct_ui.colours.dark_orange
        assert app.cancel_button.cget("fg") == "#111111"
        assert app.cancel_button.cget("cursor") == "hand2"
        app._set_running_ui_state(False)
        assert app.cancel_button.cget("cursor") == "arrow"

        # Dark utility buttons (#323231) use relief=raised, bd=2, light fg
        for btn in app._utility_buttons:
            assert btn.cget("relief") == pct_ui.tk.RAISED
            assert btn.cget("bd") == 2
            assert btn.cget("bg") == pct_ui.colours.bg_widget
            assert btn.cget("fg") == pct_ui.colours.fg
    finally:
        view["cleanup"]()


def test_compact_spinbox_labels_non_default_cwd_and_start_lifecycle(monkeypatch, tmp_path):
    _patch_headless_tk(monkeypatch)

    # Simulate mocks that reject master= kwarg to verify graceful fallback
    def _strict_tk_photo(file=None):
        assert file is not None
        return MagicMock()

    def _strict_pil_photo(img):
        assert img is not None
        return MagicMock()

    monkeypatch.setattr(pct_ui.tk, "PhotoImage", _strict_tk_photo)
    monkeypatch.setattr(pct_ui.ImageTk, "PhotoImage", _strict_pil_photo)

    monkeypatch.chdir(tmp_path)
    root = _make_widget_factory()()
    root.winfo_fpixels.return_value = 96.0
    root.winfo_screenwidth.return_value = 1920
    root.winfo_screenheight.return_value = 1080
    root.winfo_x.return_value = 100
    root.winfo_y.return_value = 100

    view = pct_ui.start(root)
    app = view["app"]
    try:
        assert app.row_spin._label.cget("text") == "Length:"
        assert app.col_spin._label.cget("text") == "Width:"
        assert app.cycles_spin._label.cget("text") == "Cycles:"
        assert app.nylium_switch.switch_image is not None
        assert app.grid_buttons[0][0].cget("image") is not None
        assert app.window_id in pct_ui.all_program_instances
    finally:
        view["cleanup"]()
        assert app.window_id not in pct_ui.all_program_instances


def test_no_tuple_screen_distances_in_widget_constructors():
    """Guard against Tkinter 'bad screen distance' crashes from tuple padx/pady on widget constructors."""
    import ast
    repo_root = Path(__file__).resolve().parent.parent
    py_files = [repo_root / "Main_Menu.py", *sorted((repo_root / "src").rglob("*.py"))]
    offenders = []
    distance_keys = {"padx", "pady", "bd", "borderwidth", "highlightthickness", "width", "height", "wraplength"}
    for path in py_files:
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                fn = getattr(node.func, "attr", getattr(node.func, "id", ""))
                if fn not in ("pack", "grid"):
                    for kw in node.keywords:
                        if kw.arg in distance_keys and isinstance(kw.value, (ast.Tuple, ast.List)):
                            offenders.append(f"{path.name}:{node.lineno} {fn}({kw.arg}=tuple/list)")
    assert offenders == []


def test_action_and_utility_buttons_have_zero_white_highlight_ring(monkeypatch):
    _patch_headless_tk(monkeypatch)
    container = _make_widget_factory()()
    host = _make_widget_factory()()
    host.winfo_fpixels.return_value = 96.0
    host.winfo_screenwidth.return_value = 1920
    host.winfo_screenheight.return_value = 1080
    view = pct_ui.mount(container, host_window=host, embedded=True, on_back=lambda: None)
    app = view["app"]
    try:
        for btn in (app.optimise_button, app.heatmap_button, app.reset_grid_btn, app.cancel_button, *app._utility_buttons):
            assert btn.cget("highlightthickness") == 0
    finally:
        view["cleanup"]()


def test_running_ui_state_locks_menus_slider_radios_and_exports(monkeypatch):
    _patch_headless_tk(monkeypatch)
    container = _make_widget_factory()()
    host = _make_widget_factory()()
    host.winfo_fpixels.return_value = 96.0
    host.winfo_screenwidth.return_value = 1920
    host.winfo_screenheight.return_value = 1080

    asksave = MagicMock(return_value="")
    monkeypatch.setattr(pct_ui.filedialog, "asksaveasfilename", asksave)

    view = pct_ui.mount(container, host_window=host, embedded=True, on_back=lambda: None)
    app = view["app"]
    try:
        app._set_running_ui_state(True)
        assert app.wb_per_fungus_slider.cget("state") == pct_ui.tk.DISABLED
        assert app.bc_effic_slider.cget("state") == pct_ui.tk.DISABLED
        assert app.pause_button.cget("state") == pct_ui.tk.NORMAL
        app._config_menu.entryconfigure.assert_any_call("Foliage Model", state=pct_ui.tk.DISABLED)
        app._config_menu.entryconfigure.assert_any_call("Optimiser Mode", state=pct_ui.tk.DISABLED)
        app._file_menu.entryconfigure.assert_any_call("Import Layout...", state=pct_ui.tk.DISABLED)
        app._file_menu.entryconfigure.assert_any_call("Export Custom Heatmaps...", state=pct_ui.tk.DISABLED)

        # Simulate Tk radiobutton setting its StringVar before invoking command during optimisation
        orig_solver = app.L.solver_type
        orig_mode = app.L.optimiser_mode
        app.solver_key_var.set(SOLVER_LIGHT)
        app.optimiser_key_var.set(OPTIMISER_SA)
        app.select_solver(SOLVER_LIGHT)
        app.select_optimiser_mode(OPTIMISER_SA)
        assert app.solver_key_var.get() == orig_solver
        assert app.optimiser_key_var.get() == orig_mode

        # Slider & heatmap export must not mutate or open dialogs while optimising
        orig_wb = app.L.wb_per_fungus
        app._on_wb_slider_change("45.0")
        assert app.L.wb_per_fungus == orig_wb
        app.export_heatmaps()
        asksave.assert_not_called()

        app._set_running_ui_state(False)
        assert app.wb_per_fungus_slider.cget("state") == pct_ui.tk.NORMAL
        assert app.bc_effic_slider.cget("state") == pct_ui.tk.NORMAL
        assert app.pause_button.cget("state") == pct_ui.tk.DISABLED
        app._config_menu.entryconfigure.assert_any_call("Foliage Model", state=pct_ui.tk.NORMAL)
        app._config_menu.entryconfigure.assert_any_call("Optimiser Mode", state=pct_ui.tk.NORMAL)
        app._file_menu.entryconfigure.assert_any_call("Import Layout...", state=pct_ui.tk.NORMAL)
        app._file_menu.entryconfigure.assert_any_call("Export Custom Heatmaps...", state=pct_ui.tk.NORMAL)
    finally:
        view["cleanup"]()


def test_wraplength_bounds_for_minsize_and_legend(monkeypatch):
    _patch_headless_tk(monkeypatch)
    container = _make_widget_factory()()
    host = _make_widget_factory()()
    host.winfo_fpixels.return_value = 96.0
    host.winfo_screenwidth.return_value = 1920
    host.winfo_screenheight.return_value = 1080

    view = pct_ui.mount(container, host_window=host, embedded=True, on_back=lambda: None)
    app = view["app"]
    try:
        assert app.legend_lbl.cget("wraplength") == 440
        assert app.est_detail_lbl.cget("wraplength") == 295
        assert app.block_hint_lbl.cget("wraplength") == 295
        assert app.rt_note_lbl.cget("wraplength") == 295
    finally:
        view["cleanup"]()


def test_display_block_info_uses_disp_bm_used_for_cleared_dispenser(monkeypatch):
    import numpy as np
    from src.Assets.data_classes import PlayerlessCoreOutput

    _patch_headless_tk(monkeypatch)
    container = _make_widget_factory()()
    host = _make_widget_factory()()
    host.winfo_fpixels.return_value = 96.0
    host.winfo_screenwidth.return_value = 1920
    host.winfo_screenheight.return_value = 1080

    view = pct_ui.mount(container, host_window=host, embedded=True, on_back=lambda: None)
    app = view["app"]
    try:
        app.L.cycles = 3
        app.add_dispenser(2, 2, cleared=True)

        # Zeroed disp_foliage_grids at (2, 2) would overcount as 3.0 without disp_bm_used
        zero_grids = np.zeros((1, 3, 5, 5), dtype=float)
        populated = PlayerlessCoreOutput(
            total_foliage=4.0,
            total_des_fungi=0.5,
            bm_for_prod=1.0,
            bm_for_grow=1.25,
            bm_total=2.25,
            disp_foliage_grids=zero_grids,
            disp_des_fungi_grids=zero_grids,
            disp_bm_used=[1.375],
        )
        app.display_block_info(2, 2, dist_data=populated)
        stats = {lbl.cget("text"): val.cget("text") for lbl, val in app._block_rows}
        assert stats["Bone Meal Used"] == app._fmt_num(1.375)
        assert stats["Cleared"] == "Yes"

        # Toggle selection off, then test fallback when disp_bm_used is None
        app.display_block_info(2, 2)
        fallback = PlayerlessCoreOutput(
            total_foliage=4.0,
            total_des_fungi=0.5,
            bm_for_prod=1.0,
            bm_for_grow=1.25,
            bm_total=2.25,
            disp_foliage_grids=zero_grids,
            disp_des_fungi_grids=zero_grids,
            disp_bm_used=None,
        )
        app.display_block_info(2, 2, dist_data=fallback)
        fallback_stats = {lbl.cget("text"): val.cget("text") for lbl, val in app._block_rows}
        assert fallback_stats["Bone Meal Used"] == app._fmt_num(3.0)
    finally:
        view["cleanup"]()


def test_bnb_with_light_solver_uses_kirkwood_for_viable_coords_and_status(monkeypatch):
    _patch_headless_tk(monkeypatch)
    container = _make_widget_factory()()
    host = _make_widget_factory()()
    host.winfo_fpixels.return_value = 96.0
    host.winfo_screenwidth.return_value = 1920
    host.winfo_screenheight.return_value = 1080

    captured_viable_solvers = []

    def _fake_bnb(layout, progress_callback=None, cancel_event=None):
        return [Dispenser(1, 1, 0.0, 0)], 1.25, 10

    def _fake_viable(layout, best_coords, best_val):
        captured_viable_solvers.append(layout.solver_type)
        return 1

    class _SyncThread:
        def __init__(self, target=None, daemon=None):
            self._target = target

        def start(self):
            self._target()

    monkeypatch.setattr(pct_ui, "optimise_bnb", _fake_bnb)
    monkeypatch.setattr(pct_ui, "output_viable_coords", _fake_viable)
    monkeypatch.setattr(pct_ui.threading, "Thread", _SyncThread)
    monkeypatch.setattr(pct_ui, "show_custom_message", lambda **kw: None)

    view = pct_ui.mount(container, host_window=host, embedded=True, on_back=lambda: None)
    app = view["app"]
    try:
        app.select_solver(SOLVER_LIGHT)
        app.select_optimiser_mode(OPTIMISER_BNB)
        app.add_dispenser(0, 0, cleared=False)
        app.optimise()
        app._poll_optimise_queue()

        assert captured_viable_solvers == [SOLVER_LIGHT]
        assert "BnB complete: 10 positions checked" in app.progress_text_var.get()
    finally:
        view["cleanup"]()


def test_print_viable_coords_subtracts_transforms_not_hardcoded_eight(monkeypatch):
    import math

    _patch_headless_tk(monkeypatch)
    container = _make_widget_factory()()
    host = _make_widget_factory()()
    host.winfo_fpixels.return_value = 96.0
    host.winfo_screenwidth.return_value = 1920
    host.winfo_screenheight.return_value = 1080

    shown = []
    monkeypatch.setattr(pct_ui, "show_custom_message", lambda **kw: shown.append(kw["message"]))

    view = pct_ui.mount(container, host_window=host, embedded=True, on_back=lambda: None)
    app = view["app"]
    try:
        app.L.size = Dimensions(5, 6)
        app.L.num_disps = 9
        app.print_viable_coords(2)
        expected = 4 * math.factorial(9) - 4
        assert shown and f"{expected:,}" in shown[0]

        shown.clear()
        app.L.num_disps = 2
        app.print_viable_coords(0)
        assert shown and "0 alternate" not in shown[0].lower()
        assert "best layout found has been applied" in shown[0].lower()

        shown.clear()
        app.print_viable_coords(1)
        assert shown and "found 1 optimal layout" in shown[0].lower()
    finally:
        view["cleanup"]()


def test_import_and_export_layout_roundtrip(monkeypatch, tmp_path):
    _patch_headless_tk(monkeypatch)
    container = _make_widget_factory()()
    host = _make_widget_factory()()
    host.winfo_fpixels.return_value = 96.0
    host.winfo_screenwidth.return_value = 1920
    host.winfo_screenheight.return_value = 1080

    yaml_path = tmp_path / "roundtrip.yaml"
    monkeypatch.setattr(pct_ui.filedialog, "asksaveasfilename", lambda **kw: str(yaml_path))
    monkeypatch.setattr(pct_ui.filedialog, "askopenfilename", lambda **kw: str(yaml_path))

    view = pct_ui.mount(container, host_window=host, embedded=True, on_back=lambda: None)
    app = view["app"]
    try:
        app.add_dispenser(1, 2, cleared=True)
        app.export_layout()
        assert yaml_path.exists()

        app.reset_all()
        assert app.L.num_disps == 0

        app.import_layout()
        assert app.L.num_disps == 1
        assert (app.L.disp_coords[0].row, app.L.disp_coords[0].col) == (1, 2)
        assert app.L.disp_coords[0].cleared == CLEARED
    finally:
        view["cleanup"]()


def test_terminology_headers_legend_and_solver_display_names(monkeypatch):
    _patch_headless_tk(monkeypatch)
    container = _make_widget_factory()()
    host = _make_widget_factory()()
    host.winfo_fpixels.return_value = 96.0
    host.winfo_screenwidth.return_value = 1920
    host.winfo_screenheight.return_value = 1080

    card_titles = []
    orig_build_card = pct_ui.PlayerlessCoreToolsApp._build_card

    def _spy_card(self, parent, title, accent=pct_ui.HEADER_BG):
        card_titles.append(title)
        return orig_build_card(self, parent, title, accent=accent)

    monkeypatch.setattr(pct_ui.PlayerlessCoreToolsApp, "_build_card", _spy_card)

    view = pct_ui.mount(container, host_window=host, embedded=True, on_back=lambda: None)
    app = view["app"]
    try:
        assert SOLVER_DISPLAY_NAMES[SOLVER_KIRKWOOD] == "Kirkwood (Recommended)"
        assert SOLVER_DISPLAY_NAMES[SOLVER_EXACT] == "Exact (2^N, Very Slow)"
        assert SOLVER_DISPLAY_NAMES[SOLVER_LIGHT] == "Light (Uncorrelated Fast)"

        assert card_titles == ["Parameters & Model", "Outputs", "Block Stats"]
        assert app.legend_lbl.cget("text") == (
            "Left-click: Dispenser   •   Right-click: Inspect Block\n"
            "Middle (or Ctrl+click): Cleared / Blocked"
        )

        # Config menu uses Foliage Model & Decimal Places
        config_cascades = [call.kwargs.get("label") for call in app._config_menu.add_cascade.call_args_list]
        assert "Foliage Model" in config_cascades
        assert "Foliage Solver" not in config_cascades
        assert "Decimal Places" in config_cascades
    finally:
        view["cleanup"]()


def test_warped_notice_persistent_hide_and_updated_copy(monkeypatch):
    _patch_headless_tk(monkeypatch)
    container = _make_widget_factory()()
    host = _make_widget_factory()()
    host.winfo_fpixels.return_value = 96.0
    host.winfo_screenwidth.return_value = 1920
    host.winfo_screenheight.return_value = 1080

    view = pct_ui.mount(container, host_window=host, embedded=True, on_back=lambda: None)
    app = view["app"]
    try:
        body_text = app.warped_notice_body_lbl.cget("text")
        assert "Simulated Annealing" in body_text
        assert "subset of optimal layouts" in body_text
        assert "all optimal layouts" in body_text
        assert "firing orders" in body_text
        assert "Branch-and-Bound" in body_text
        assert "Crimson" in body_text
        assert app.warped_notice_body_lbl.cget("wraplength") >= 580

        app.update_nylium_type(WARPED)
        assert app.warped_notice_frame.grid.call_count == 1

        # Hide persists across Warped -> Crimson -> Warped
        app._hide_warped_notice()
        assert app._warped_notice_hidden is True
        app.update_nylium_type(CRIMSON)
        app.update_nylium_type(WARPED)
        assert app.warped_notice_frame.grid.call_count == 1
    finally:
        view["cleanup"]()


def test_square_steppers_clamping_and_raised_styling(monkeypatch):
    _patch_headless_tk(monkeypatch)
    container = _make_widget_factory()()
    host = _make_widget_factory()()
    host.winfo_fpixels.return_value = 96.0
    host.winfo_screenwidth.return_value = 1920
    host.winfo_screenheight.return_value = 1080

    view = pct_ui.mount(container, host_window=host, embedded=True, on_back=lambda: None)
    app = view["app"]
    try:
        for stepper in (app.row_spin, app.col_spin, app.cycles_spin):
            for btn in (stepper._minus_btn, stepper._plus_btn):
                assert btn.cget("relief") == pct_ui.tk.RAISED
                assert btn.cget("bd") == 2
                assert btn.cget("highlightthickness") == 0
                assert btn.cget("bg") == pct_ui.colours.bg_widget
                assert btn.cget("fg") == pct_ui.colours.fg

        # Step + and - on Length and clamping to 1..MAX_SIDE_LEN
        app.row_spin._plus_btn.cget("command")()
        assert app.L.size.length == 6
        app.length_var.set("999")
        app._on_dimension_edit()
        assert app.L.size.length == pct_ui.MAX_SIDE_LEN
        app.length_var.set("0")
        app._on_dimension_edit()
        assert app.L.size.length == 1

        # Cycles step and clamp 1..20
        app.cycles_spin._plus_btn.cget("command")()
        assert app.L.cycles == 2
        app.cycles_var.set("25")
        app._on_cycles_edit()
        assert app.L.cycles == 20
        app.cycles_var.set("-3")
        app._on_cycles_edit()
        assert app.L.cycles == 1
    finally:
        view["cleanup"]()


def test_sliders_contrast_bc_slider_and_run_time_units(monkeypatch):
    _patch_headless_tk(monkeypatch)
    container = _make_widget_factory()()
    host = _make_widget_factory()()
    host.winfo_fpixels.return_value = 96.0
    host.winfo_screenwidth.return_value = 1920
    host.winfo_screenheight.return_value = 1080

    view = pct_ui.mount(container, host_window=host, embedded=True, on_back=lambda: None)
    app = view["app"]
    try:
        for sld in (app.wb_per_fungus_slider, app.bc_effic_slider, app.run_time_slider):
            assert sld.cget("troughcolor") == "#121212"
            assert sld.cget("bg") == "#555553"
            assert sld.cget("activebackground") == pct_ui.colours.warped
            assert sld.cget("sliderrelief") == pct_ui.tk.RAISED
            assert sld.cget("sliderlength") == 18
            assert sld.cget("width") == 11
            assert sld.cget("highlightthickness") == 0

        # Blast chamber slider 0..100% + set_bce compatibility
        app._on_bc_slider_change("85")
        assert app.L.blast_chamber_effic == pytest.approx(0.85)
        assert app.bc_effic_label_var.get() == "85%"
        app.set_bce(0.75)
        assert app.bc_effic_label_var.get() == "75%"

        # Run Time 1..30 slider + s / min / hr unit buttons
        app.select_optimiser_mode(OPTIMISER_SA)
        assert app.run_time_slider.cget("state") == pct_ui.tk.NORMAL
        app._on_rt_slider_change("5")
        assert app.L.run_time == 5
        assert app.run_time_label_var.get() == "5 s"

        app._select_rt_unit("min")
        app.run_time_slider.get.return_value = 5
        app._on_rt_slider_change("5")
        assert app.L.run_time == 300
        assert app.run_time_label_var.get() == "5 min"

        app.set_rt(3600)
        assert app.L.run_time == 3600
        assert app._rt_unit == "hr"
        assert app.run_time_label_var.get() == "1 hr"

        app.select_optimiser_mode(OPTIMISER_BNB)
        assert app.run_time_slider.cget("state") == pct_ui.tk.DISABLED
        for ubtn in app.rt_unit_buttons.values():
            assert ubtn.cget("state") == pct_ui.tk.DISABLED
    finally:
        view["cleanup"]()


def test_config_decimal_places_updates_grouped_outputs_and_block_stats(monkeypatch):
    _patch_headless_tk(monkeypatch)
    container = _make_widget_factory()()
    host = _make_widget_factory()()
    host.winfo_fpixels.return_value = 96.0
    host.winfo_screenwidth.return_value = 1920
    host.winfo_screenheight.return_value = 1080

    view = pct_ui.mount(container, host_window=host, embedded=True, on_back=lambda: None)
    app = view["app"]
    try:
        assert app.dp_var.get() == 2
        app.add_dispenser(2, 2, cleared=False)
        app.recalculate_all()
        app.display_block_info(2, 2)

        # Grouped labels preserved on D.output_label[0..6]
        assert "Crimson Fungi" in app.D.output_label[0].cget("text")
        assert "for Production" in app.D.output_label[2].cget("text")
        assert app.D.output_label[6].cget("text") == "Net Bone Meal"

        val_2dp = app.D.output_value[0].cget("text")
        assert len(val_2dp.split(".")[1]) == 2

        app.set_decimal_places(4)
        val_4dp = app.D.output_value[0].cget("text")
        assert len(val_4dp.split(".")[1]) == 4
        stats = {lbl.cget("text"): val.cget("text") for lbl, val in app._block_rows}
        assert len(stats["Crimson Fungi Produced"].split(".")[1]) == 4
    finally:
        view["cleanup"]()


def test_bnb_compute_estimate_and_evals_readout_no_jargon(monkeypatch):
    _patch_headless_tk(monkeypatch)
    container = _make_widget_factory()()
    host = _make_widget_factory()()
    host.winfo_fpixels.return_value = 96.0
    host.winfo_screenwidth.return_value = 1920
    host.winfo_screenheight.return_value = 1080

    view = pct_ui.mount(container, host_window=host, embedded=True, on_back=lambda: None)
    app = view["app"]
    try:
        app.add_dispenser(1, 1, cleared=False)
        app.add_dispenser(2, 2, cleared=False)
        app.recalculate_all()

        headline = app.solver_est_headline_var.get()
        detail = app.solver_est_detail_var.get()
        combined = (headline + " " + detail).lower()

        assert "estimated optimisation time for current layout:" in headline.lower()
        assert "eval:" not in headline.lower()
        assert "last calc: 1 eval" in app.evals_status_var.get().lower()
        for jargon in ("active cell", "component", "cluster", "m_comp="):
            assert jargon not in combined
    finally:
        view["cleanup"]()


def test_pause_resume_toggle_and_progress_eta_text(monkeypatch):
    _patch_headless_tk(monkeypatch)
    container = _make_widget_factory()()
    host = _make_widget_factory()()
    host.winfo_fpixels.return_value = 96.0
    host.winfo_screenwidth.return_value = 1920
    host.winfo_screenheight.return_value = 1080

    view = pct_ui.mount(container, host_window=host, embedded=True, on_back=lambda: None)
    app = view["app"]
    try:
        import threading
        app._is_optimising = True
        app._pause_event = threading.Event()
        app._cancel_event = threading.Event()
        app._opt_start_time = pct_ui.time.monotonic() - 10.0
        app._paused_total_sec = 0.0
        app._pause_started_at = None
        app._set_running_ui_state(True)

        app._last_progress_item = ("progress", "bnb", 50, 100, 1.23456, 12)
        pct, text = app._format_progress_status(app._last_progress_item)
        assert pct == pytest.approx(50.0)
        assert "left" in text
        assert "elapsed" in text

        # Pause toggles button text to Resume and sets pause_event
        app.toggle_pause_optimisation()
        assert app._pause_event.is_set()
        assert app.pause_button.cget("text") == "Resume"
        assert "Paused" in app.progress_text_var.get()

        # Resume clears pause_event and restores Pause
        app.toggle_pause_optimisation()
        assert not app._pause_event.is_set()
        assert app.pause_button.cget("text") == "Pause"

        # Cancel clears pause_event so worker unblocks immediately
        app.toggle_pause_optimisation()
        app.cancel_optimisation()
        assert app._cancel_event.is_set()
        assert not app._pause_event.is_set()
    finally:
        view["cleanup"]()


def test_dispenser_corner_badge_click_opens_menu_and_swaps_order(monkeypatch):
    _patch_headless_tk(monkeypatch)
    container = _make_widget_factory()()
    host = _make_widget_factory()()
    host.winfo_fpixels.return_value = 96.0
    host.winfo_screenwidth.return_value = 1920
    host.winfo_screenheight.return_value = 1080

    view = pct_ui.mount(container, host_window=host, embedded=True, on_back=lambda: None)
    app = view["app"]
    try:
        app.L.disp_coords = [
            Dispenser(0, 0, 1.0, pct_ui.UNCLEARED),
            Dispenser(1, 1, 2.0, pct_ui.CLEARED),
            Dispenser(2, 2, 3.0, pct_ui.UNCLEARED),
        ]
        app.L.num_disps = 3
        app.rebuild_grid()

        # Bottom-right corner click opens custom borderless 1..M popover
        btn = app.grid_buttons[0][0]
        btn.winfo_width.return_value = 54
        btn.winfo_height.return_value = 54
        ev = SimpleNamespace(x=45, y=45, x_root=200, y_root=200, state=0)
        app._on_tile_left_release(ev, 0, 0, btn)
        assert app._order_popup_win is not None
        app._order_popup_win.overrideredirect.assert_called_with(True)
        assert list(app._order_popup_buttons.keys()) == [1, 2, 3]

        # Clicking button 3 runs swap_dispenser_order FIRST and closes the popover
        app._order_popup_buttons[3].cget("command")()
        ordered = [(d.row, d.col) for d in sorted(app.L.disp_coords, key=lambda d: d.timestamp)]
        assert ordered == [(2, 2), (1, 1), (0, 0)]
        assert app._order_popup_win is None
    finally:
        view["cleanup"]()


def test_unique_layouts_gallery_modal_and_third_popup_button(monkeypatch):
    _patch_headless_tk(monkeypatch)
    container = _make_widget_factory()()
    host = _make_widget_factory()()
    host.winfo_fpixels.return_value = 96.0
    host.winfo_screenwidth.return_value = 1920
    host.winfo_screenheight.return_value = 1080

    captured = {}
    monkeypatch.setattr(pct_ui, "show_custom_message", lambda **kw: captured.update(kw))

    view = pct_ui.mount(container, host_window=host, embedded=True, on_back=lambda: None)
    app = view["app"]
    try:
        app.L.num_disps = 2
        app.L.disp_coords = [Dispenser(0, 0, 1.0, pct_ui.UNCLEARED), Dispenser(1, 2, 2.0, pct_ui.CLEARED)]
        unique = [
            (2.5, 1.0, [[0, 0, pct_ui.UNCLEARED], [1, 2, pct_ui.CLEARED]]),
            (2.5, 1.1, [[0, 1, pct_ui.UNCLEARED], [2, 2, pct_ui.UNCLEARED]]),
        ]
        app.print_viable_coords(4, unique_layouts=unique, optimal_fungi=2.5)
        assert captured["extra_button_text"] == "View Unique Layouts"
        assert captured["extra_button_colour"] == pct_ui.colours.warped
        assert callable(captured["extra_button_command"])

        seen_labels = []
        orig_label = pct_ui.tk.Label

        def _spy_label(*args, **kwargs):
            seen_labels.append(str(kwargs.get("text", "")))
            return orig_label(*args, **kwargs)

        monkeypatch.setattr(pct_ui.tk, "Label", _spy_label)
        gallery = captured["extra_button_command"]()
        assert gallery is not None
        header_texts = [t for t in seen_labels if "Unique Optimal Layout" in t]
        assert header_texts
        assert "D4/D2" not in header_texts[-1]
        assert "Deduplicated" not in header_texts[-1]
        # Each card uses ONE composite Pillow board image rather than rows * cols label widgets
        assert len(gallery._keep_images) == 2
    finally:
        view["cleanup"]()


def test_help_dialogs_use_wide_show_help_dialog_with_fallback(monkeypatch):
    _patch_headless_tk(monkeypatch)
    container = _make_widget_factory()()
    host = _make_widget_factory()()
    host.winfo_fpixels.return_value = 96.0
    host.winfo_screenwidth.return_value = 1920
    host.winfo_screenheight.return_value = 1080

    view = pct_ui.mount(container, host_window=host, embedded=True, on_back=lambda: None)
    app = view["app"]
    try:
        calls = []
        monkeypatch.setattr(pct_ui._helpers_mod, "show_help_dialog", lambda t, m, parent=None, width=580: calls.append((t, m, parent, width)))
        app.show_info_message()
        app.show_use_message()
        app.show_advanced_features()
        assert len(calls) == 3
        assert all(w == 600 and p is host for _, _, p, w in calls)
        assert "Foliage Model" in calls[1][1]

        # Fallback to messagebox when show_help_dialog unavailable
        monkeypatch.setattr(pct_ui._helpers_mod, "show_help_dialog", None)
        mb_calls = []
        monkeypatch.setattr(pct_ui.messagebox, "showinfo", lambda t, m, **kw: mb_calls.append((t, m)))
        app.show_info_message()
        assert len(mb_calls) == 1
    finally:
        view["cleanup"]()


def test_max_side_len_11_and_taller_default_window(monkeypatch):
    _patch_headless_tk(monkeypatch)
    assert pct_ui.MAX_SIDE_LEN == 11

    container = _make_widget_factory()()
    host = _make_widget_factory()()
    host.winfo_fpixels.return_value = 96.0
    host.winfo_screenwidth.return_value = 1920
    host.winfo_screenheight.return_value = 1080

    view = pct_ui.mount(container, host_window=host, embedded=True, on_back=lambda: None)
    app = view["app"]
    try:
        assert view["size"] == (1080, 835)
        assert view["minsize"] == (880, 580)
        app.length_var.set("20")
        app.width_var.set("15")
        app._on_dimension_edit()
        assert app.L.size.length == 11
        assert app.L.size.width == 11
    finally:
        view["cleanup"]()

    # Smaller screen still clamps height inside 0.90 * sh
    small_root = _make_widget_factory()()
    small_root.winfo_fpixels.return_value = 96.0
    small_root.winfo_x.return_value = 0
    small_root.winfo_y.return_value = 0
    small_child = _make_widget_factory()()
    small_child.winfo_fpixels.return_value = 96.0
    small_child.winfo_screenwidth.return_value = 1366
    small_child.winfo_screenheight.return_value = 768
    monkeypatch.setattr(pct_ui.tk, "Toplevel", lambda *a, **kw: small_child)
    small_view = pct_ui.start(small_root)
    try:
        small_view["app"].host_window.geometry.assert_called_with(f"1080x{int(768 * 0.90)}")
    finally:
        small_view["cleanup"]()


def test_grid_zoom_controls_and_ctrl_mousewheel(monkeypatch):
    _patch_headless_tk(monkeypatch)
    container = _make_widget_factory()()
    host = _make_widget_factory()()
    host.winfo_fpixels.return_value = 96.0
    host.winfo_screenwidth.return_value = 1920
    host.winfo_screenheight.return_value = 1080

    view = pct_ui.mount(container, host_window=host, embedded=True, on_back=lambda: None)
    app = view["app"]
    try:
        assert app._grid_zoom == pytest.approx(1.0)
        assert app.grid_zoom_var.get() == "100%"
        assert app._compute_tile_size(5, 5) == 54

        app.zoom_in_btn.cget("command")()
        assert app._grid_zoom == pytest.approx(1.1)
        assert app.grid_zoom_var.get() == "110%"
        assert app._compute_tile_size(5, 5) == 59

        # Ctrl+MouseWheel zoom in & out (Windows delta and X11 Button-4/5)
        app._on_grid_ctrl_wheel(SimpleNamespace(delta=120))
        assert app._grid_zoom == pytest.approx(1.2)
        app._on_grid_ctrl_wheel(SimpleNamespace(num=5, delta=0))
        assert app._grid_zoom == pytest.approx(1.1)

        # Clamped to 0.5..2.0
        app.set_grid_zoom(0.1)
        assert app._grid_zoom == pytest.approx(0.5)
        assert app.grid_zoom_var.get() == "50%"
        assert app._compute_tile_size(5, 5) == 27

        app.set_grid_zoom(5.0)
        assert app._grid_zoom == pytest.approx(2.0)
        assert app.grid_zoom_var.get() == "200%"
        assert app._compute_tile_size(5, 5) == 108

        # Clicking percentage resets to 100%
        app.zoom_reset_btn.cget("command")()
        assert app._grid_zoom == pytest.approx(1.0)
        assert app.grid_zoom_var.get() == "100%"
    finally:
        view["cleanup"]()


def test_fixed_middle_divider_and_debounced_bc_slider(monkeypatch):
    _patch_headless_tk(monkeypatch)
    container = _make_widget_factory()()
    host = _make_widget_factory()()
    host.winfo_fpixels.return_value = 96.0
    host.winfo_screenwidth.return_value = 1920
    host.winfo_screenheight.return_value = 1080

    view = pct_ui.mount(container, host_window=host, embedded=True, on_back=lambda: None)
    app = view["app"]
    try:
        app.workspace.grid_columnconfigure.assert_any_call(0, weight=1, minsize=460)
        app.workspace.grid_columnconfigure.assert_any_call(1, weight=0, minsize=395)
        assert app.right_outer.cget("width") == 395
        app.right_outer.grid_propagate.assert_called_with(False)
        assert app.progress_label.cget("wraplength") == 440

        recalc_calls = []
        monkeypatch.setattr(app, "recalculate_all", lambda: recalc_calls.append(1))
        host.after.reset_mock()

        app._on_bc_slider_change("85")
        assert app.L.blast_chamber_effic == pytest.approx(0.85)
        assert app.bc_effic_label_var.get() == "85%"
        assert recalc_calls == []
        assert any(call.args[0] == 60 for call in host.after.call_args_list)

        # ButtonRelease-1 flushes the debounced recalc immediately
        app._flush_bc_recalculate()
        assert len(recalc_calls) == 1
        assert app._bc_recalc_job is None
    finally:
        view["cleanup"]()


def test_max_rt_slider_60_disabled_contrast_and_sa_estimate_updates_live(monkeypatch):
    _patch_headless_tk(monkeypatch)
    container = _make_widget_factory()()
    host = _make_widget_factory()()
    host.winfo_fpixels.return_value = 96.0
    host.winfo_screenwidth.return_value = 1920
    host.winfo_screenheight.return_value = 1080

    view = pct_ui.mount(container, host_window=host, embedded=True, on_back=lambda: None)
    app = view["app"]
    try:
        assert pct_ui.MAX_RT_SLIDER == 60
        assert app.run_time_slider.cget("to") == 60

        # Disabled BnB contrast for s / min / hr
        for ubtn in app.rt_unit_buttons.values():
            assert ubtn.cget("state") == pct_ui.tk.DISABLED
            assert ubtn.cget("bg") == "#222220"
            assert ubtn.cget("fg") == "#585856"
            assert ubtn.cget("disabledforeground") == "#585856"

        # SA supports 1..60 for s, min, hr and hides optimisation time estimate
        app.select_optimiser_mode(OPTIMISER_SA)
        app.set_rt(45)
        assert app.run_time_label_var.get() == "45 s"
        app.set_rt(45 * 60)
        assert app.run_time_label_var.get() == "45 min"
        app.set_rt(45 * 3600)
        assert app.run_time_label_var.get() == "45 hr"

        # Switching Light / Kirkwood / Exact updates estimate box IMMEDIATELY before idle recalc
        recalc_calls = []
        monkeypatch.setattr(app, "_schedule_idle_recalculate", lambda: recalc_calls.append("idle"))
        app.select_solver(SOLVER_LIGHT, defer_recalc=True)
        assert "light" in app.solver_est_headline_var.get().lower()
        assert "~" not in app.solver_est_headline_var.get()
        assert recalc_calls == ["idle"]

        app.select_solver(SOLVER_EXACT, defer_recalc=True)
        assert "exact" in app.solver_est_headline_var.get().lower()
        assert "~" not in app.solver_est_headline_var.get()

        app.update_nylium_type(WARPED)
        assert "(it just takes a bit longer versus Crimson)" in app.solver_est_detail_var.get()
    finally:
        view["cleanup"]()


def test_order_popup_multicolumn_layout_and_no_unmap_race(monkeypatch):
    _patch_headless_tk(monkeypatch)
    container = _make_widget_factory()()
    host = _make_widget_factory()()
    host.winfo_fpixels.return_value = 96.0
    host.winfo_screenwidth.return_value = 1920
    host.winfo_screenheight.return_value = 1080

    view = pct_ui.mount(container, host_window=host, embedded=True, on_back=lambda: None)
    app = view["app"]
    try:
        app.L.disp_coords = [
            Dispenser(r, c, float(i + 1), pct_ui.UNCLEARED)
            for i, (r, c) in enumerate(
                [(0, 0), (0, 1), (0, 2), (1, 0), (1, 1), (1, 2), (2, 0), (2, 1), (2, 2)]
            )
        ]
        app.L.num_disps = 9
        app.rebuild_grid()

        btn = app.grid_buttons[0][0]
        btn.winfo_width.return_value = 54
        btn.winfo_height.return_value = 54
        ev = SimpleNamespace(x=45, y=45, x_root=300, y_root=300, state=0)
        app._on_tile_left_release(ev, 0, 0, btn)

        popup = app._order_popup_win
        assert popup is not None
        bound_seqs = [call.args[0] for call in popup.bind.call_args_list]
        assert "<Unmap>" not in bound_seqs
        assert "<FocusOut>" not in bound_seqs
        assert list(app._order_popup_buttons.keys()) == list(range(1, 10))

        # 9 dispensers split symmetrically into 3x3 columns rather than 9 tall rows
        grid_coords = [
            (b.grid.call_args.kwargs["row"], b.grid.call_args.kwargs["column"])
            for b in app._order_popup_buttons.values()
        ]
        assert max(r for r, _ in grid_coords) == 2
        assert max(c for _, c in grid_coords) == 2

        app._order_popup_buttons[5].cget("command")()
        ordered = [(d.row, d.col) for d in sorted(app.L.disp_coords, key=lambda d: d.timestamp)]
        assert ordered[4] == (0, 0)
        assert ordered[0] == (1, 1)
        assert app._order_popup_win is None
    finally:
        view["cleanup"]()


def test_state_persistence_get_state_and_saved_state_roundtrip(monkeypatch):
    _patch_headless_tk(monkeypatch)
    container = _make_widget_factory()()
    host = _make_widget_factory()()
    host.winfo_fpixels.return_value = 96.0
    host.winfo_screenwidth.return_value = 1920
    host.winfo_screenheight.return_value = 1080

    view1 = pct_ui.mount(container, host_window=host, embedded=True, on_back=lambda: None)
    app1 = view1["app"]
    try:
        app1.L.size = Dimensions(7, 9)
        app1.L.cycles = 4
        app1.rebuild_grid()
        app1.add_dispenser(1, 2, cleared=True)
        app1.add_dispenser(3, 4, cleared=False)
        app1.set_cleared_or_blocked(0, 0)
        app1.L.wb_per_fungus = 88.5
        app1.set_bce(0.85)
        app1.select_optimiser_mode(OPTIMISER_SA)
        app1.set_rt(120)
        app1.select_solver(SOLVER_LIGHT)
        app1.set_decimal_places(4)
        app1.update_nylium_type(WARPED)
        app1._hide_warped_notice()
        app1.set_grid_zoom(1.4)

        saved = view1["get_state"]()
    finally:
        view1["cleanup"]()

    container2 = _make_widget_factory()()
    host2 = _make_widget_factory()()
    host2.winfo_fpixels.return_value = 96.0
    host2.winfo_screenwidth.return_value = 1920
    host2.winfo_screenheight.return_value = 1080
    view2 = pct_ui.mount(container2, host_window=host2, embedded=True, on_back=lambda: None, saved_state=saved)
    app2 = view2["app"]
    try:
        assert (app2.L.size.length, app2.L.size.width) == (7, 9)
        assert app2.L.cycles == 4
        assert app2.L.nylium_type == WARPED
        assert app2.L.num_disps == 2
        assert [(d.row, d.col, d.cleared) for d in app2.L.disp_coords] == [(1, 2, CLEARED), (3, 4, pct_ui.UNCLEARED)]
        assert app2.L.blocked_blocks == [(0, 0)]
        assert app2.L.wb_per_fungus == pytest.approx(88.5)
        assert app2.L.blast_chamber_effic == pytest.approx(0.85)
        assert app2.L.run_time == 120
        assert app2.L.solver_type == SOLVER_LIGHT
        assert app2.L.optimiser_mode == OPTIMISER_SA
        assert app2.dp_var.get() == 4
        assert app2._warped_notice_hidden is True
        assert app2._grid_zoom == pytest.approx(1.4)
        assert app2.grid_zoom_var.get() == "140%"
        app2.warped_notice_frame.grid.assert_not_called()
    finally:
        view2["cleanup"]()


def test_click_menubar_font_scale_and_help_after_unwind(monkeypatch):
    _patch_headless_tk(monkeypatch)
    monkeypatch.setattr(pct_ui._helpers_mod, "get_font_scale_factor", lambda: 1.25)
    monkeypatch.setattr(
        pct_ui._helpers_mod,
        "scaled_font",
        lambda fam, pt, *w: (f"{fam} {w[0]}" if w else fam, int(round(pt * 1.25))),
    )

    container = _make_widget_factory()()
    host = _make_widget_factory()()
    host.winfo_fpixels.return_value = 96.0
    host.winfo_screenwidth.return_value = 1920
    host.winfo_screenheight.return_value = 1080

    view = pct_ui.mount(container, host_window=host, embedded=True, on_back=lambda: None)
    app = view["app"]
    try:
        assert isinstance(app.menu_bar, pct_ui._helpers_mod.ClickMenuBar)
        assert app.legend_lbl.cget("font")[1] == 11
        assert app.optimise_button.cget("font")[1] == 12

        # When host_window is a real tk.Misc, _show_help schedules via after(15, ...)
        real_misc = MagicMock(spec=pct_ui.tk.Misc)
        app.host_window = real_misc
        app.show_info_message()
        real_misc.after.assert_called_once()
        assert real_misc.after.call_args.args[0] == 15
    finally:
        view["cleanup"]()


def test_unique_layouts_gallery_2500_layouts_paginated_composite(monkeypatch):
    _patch_headless_tk(monkeypatch)
    container = _make_widget_factory()()
    host = _make_widget_factory()()
    host.winfo_fpixels.return_value = 96.0
    host.winfo_screenwidth.return_value = 1920
    host.winfo_screenheight.return_value = 1080

    view = pct_ui.mount(container, host_window=host, embedded=True, on_back=lambda: None)
    app = view["app"]
    try:
        app.L.size = Dimensions(5, 5)
        app.L.num_disps = 2
        layouts = [
            (3.14, 1.0, [[(i // 5) % 5, i % 5, pct_ui.UNCLEARED], [(i + 1) % 5, (i + 2) % 5, pct_ui.CLEARED]])
            for i in range(2500)
        ]

        gallery = app.show_unique_layouts_gallery(layouts, optimal_fungi=3.14)
        assert gallery._page_size == 24
        assert gallery._total_pages == 105
        assert len(gallery._page_cards) == 24
        assert len(gallery._keep_images) == 24
        assert "Page 1 / 105 (#1\u2013#24 of 2,500)" == gallery._page_var.get()
        assert gallery._prev_btn.cget("state") == pct_ui.tk.DISABLED
        assert gallery._next_btn.cget("state") == pct_ui.tk.NORMAL

        # Navigate to Page 2
        gallery._next_btn.cget("command")()
        assert gallery._current_page() == 1
        assert len(gallery._page_cards) == 24
        assert len(gallery._keep_images) == 24
        assert "Page 2 / 105 (#25\u2013#48 of 2,500)" == gallery._page_var.get()
        assert gallery._prev_btn.cget("state") == pct_ui.tk.NORMAL
    finally:
        view["cleanup"]()


def test_warped_notice_dont_show_again_and_config_menu_reshow(monkeypatch):
    _patch_headless_tk(monkeypatch)
    prefs = {}
    monkeypatch.setattr(
        pct_ui._helpers_mod,
        "get_preference",
        lambda key, default=None: prefs.get(key, default),
        raising=False,
    )
    monkeypatch.setattr(
        pct_ui._helpers_mod,
        "save_preference",
        lambda key, value: prefs.__setitem__(key, value),
        raising=False,
    )

    container1 = _make_widget_factory()()
    host1 = _make_widget_factory()()
    host1.winfo_fpixels.return_value = 96.0
    host1.winfo_screenwidth.return_value = 1920
    host1.winfo_screenheight.return_value = 1080

    view1 = pct_ui.mount(container1, host_window=host1, embedded=True, on_back=lambda: None)
    app1 = view1["app"]
    try:
        assert app1.warped_dont_show_btn.cget("relief") == pct_ui.tk.RAISED
        assert app1.warped_dont_show_btn.cget("bd") == 2
        assert app1.show_warped_notice_var.get() is True

        check_calls = [
            call.kwargs
            for call in app1._config_menu.add_checkbutton.call_args_list
            if call.kwargs.get("label") == "Show Warped Notice"
        ]
        assert len(check_calls) == 1
        assert check_calls[0]["variable"] is app1.show_warped_notice_var

        app1.update_nylium_type(WARPED)
        assert app1.warped_notice_frame.grid.call_count == 1

        # Clicking "Don't show again" hides notice, persists preference, and unchecks Config menu item
        app1.warped_dont_show_btn.cget("command")()
        assert prefs.get("hide_warped_notice") is True
        assert app1._warped_notice_hidden is True
        assert app1.show_warped_notice_var.get() is False
        app1.warped_notice_frame.grid_remove.assert_called()
    finally:
        view1["cleanup"]()

    # Fresh mount respects saved hide_warped_notice=True even on Warped
    container2 = _make_widget_factory()()
    host2 = _make_widget_factory()()
    host2.winfo_fpixels.return_value = 96.0
    host2.winfo_screenwidth.return_value = 1920
    host2.winfo_screenheight.return_value = 1080

    view2 = pct_ui.mount(container2, host_window=host2, embedded=True, on_back=lambda: None)
    app2 = view2["app"]
    try:
        assert app2._warped_notice_hidden is True
        assert app2.show_warped_notice_var.get() is False
        app2.update_nylium_type(WARPED)
        app2.warped_notice_frame.grid.assert_not_called()

        # Re-enabling via Config -> Show Warped Notice persists False and displays immediately on Warped
        app2.show_warped_notice_var.set(True)
        app2._toggle_show_warped_notice_pref()
        assert prefs.get("hide_warped_notice") is False
        assert app2._warped_notice_hidden is False
        assert app2.warped_notice_frame.grid.call_count == 1

        # Unchecking Config -> Show Warped Notice persists True and hides immediately
        app2.show_warped_notice_var.set(False)
        app2._toggle_show_warped_notice_pref()
        assert prefs.get("hide_warped_notice") is True
        assert app2._warped_notice_hidden is True
        app2.warped_notice_frame.grid_remove.assert_called()
    finally:
        view2["cleanup"]()


def test_dispenser_corner_badge_exact_hitbox_excludes_nearby_clicks(monkeypatch):
    _patch_headless_tk(monkeypatch)
    container = _make_widget_factory()()
    host = _make_widget_factory()()
    host.winfo_fpixels.return_value = 96.0
    host.winfo_screenwidth.return_value = 1920
    host.winfo_screenheight.return_value = 1080

    view = pct_ui.mount(container, host_window=host, embedded=True, on_back=lambda: None)
    app = view["app"]
    try:
        app.L.disp_coords = [
            Dispenser(0, 0, 1.0, pct_ui.UNCLEARED),
            Dispenser(1, 1, 2.0, pct_ui.CLEARED),
        ]
        app.L.num_disps = 2
        app.rebuild_grid()

        tile_px = app._compute_tile_size(app.L.size.length, app.L.size.width)
        assert (tile_px, 1) in app._badge_rects
        x0, y0, _x1, _y1 = app._badge_rects[(tile_px, 1)]
        assert x0 > tile_px * 0.52
        assert y0 > tile_px * 0.52

        order_calls = []
        orig_open = app._open_dispenser_order_menu
        monkeypatch.setattr(
            app,
            "_open_dispenser_order_menu",
            lambda ev, r, c: (order_calls.append((r, c)), orig_open(ev, r, c)),
        )

        # Simulate a real bd=1 button (tile_px + 2 total width/height -> 1px border offset)
        btn = app.grid_buttons[0][0]
        btn.winfo_width.return_value = tile_px + 2
        btn.winfo_height.return_value = tile_px + 2

        # Click 3px left of rendered badge -> toggles/removes dispenser instead of opening order menu
        ev_left = SimpleNamespace(x=(x0 - 3) + 1, y=(y0 + 2) + 1, x_root=200, y_root=200, state=0)
        app._on_tile_left_release(ev_left, 0, 0, btn)
        assert order_calls == []
        assert app.grid_states[0][0] == 0

        # Re-add dispenser at (0, 0) and click 3px above rendered badge -> removes dispenser
        app.add_dispenser(0, 0)
        assert app.grid_states[0][0] == 1
        btn = app.grid_buttons[0][0]
        btn.winfo_width.return_value = tile_px + 2
        btn.winfo_height.return_value = tile_px + 2
        ev_above = SimpleNamespace(x=(x0 + 2) + 1, y=(y0 - 3) + 1, x_root=200, y_root=200, state=0)
        app._on_tile_left_release(ev_above, 0, 0, btn)
        assert order_calls == []
        assert app.grid_states[0][0] == 0

        # Re-add dispenser at (0, 0) and click strictly inside rendered badge -> opens order picker
        app.add_dispenser(0, 0)
        assert app.grid_states[0][0] == 1
        btn = app.grid_buttons[0][0]
        btn.winfo_width.return_value = tile_px + 2
        btn.winfo_height.return_value = tile_px + 2
        ev_inside = SimpleNamespace(x=(x0 + 2) + 1, y=(y0 + 2) + 1, x_root=200, y_root=200, state=0)
        app._on_tile_left_release(ev_inside, 0, 0, btn)
        assert order_calls == [(0, 0)]
        assert app.grid_states[0][0] == 1
        assert app._order_popup_win is not None
    finally:
        view["cleanup"]()


def test_heatmap_disabled_contrast_and_pause_resume_colours(monkeypatch):
    _patch_headless_tk(monkeypatch)
    container = _make_widget_factory()()
    host = _make_widget_factory()()
    host.winfo_fpixels.return_value = 96.0
    host.winfo_screenwidth.return_value = 1920
    host.winfo_screenheight.return_value = 1080

    view = pct_ui.mount(container, host_window=host, embedded=True, on_back=lambda: None)
    app = view["app"]
    try:
        # Idle initial states
        assert app.heatmap_button.cget("bg") == pct_ui.colours.aqua_green
        assert app.heatmap_button.cget("fg") == pct_ui.BTN_DARK_FG
        assert app.heatmap_button.cget("disabledforeground") == pct_ui.BTN_DARK_FG
        assert app.pause_button.cget("state") == pct_ui.tk.DISABLED
        assert app.pause_button.cget("bg") == "#222220"
        assert app.pause_button.cget("fg") == "#585856"
        assert app.pause_button.cget("disabledforeground") == "#585856"

        import threading
        app._pause_event = threading.Event()
        app._cancel_event = threading.Event()
        app._set_running_ui_state(True)

        # Running: Export Heatmap switches to dark disabled styling; Pause uses sky blue
        assert app.heatmap_button.cget("state") == pct_ui.tk.DISABLED
        assert app.heatmap_button.cget("bg") == "#222220"
        assert app.heatmap_button.cget("fg") == pct_ui.DISABLED_FG
        assert app.heatmap_button.cget("disabledforeground") == pct_ui.DISABLED_FG
        assert app.pause_button.cget("state") == pct_ui.tk.NORMAL
        assert app.pause_button.cget("text") == "Pause"
        assert app.pause_button.cget("bg") == "#4DA6FF"
        assert app.pause_button.cget("fg") == pct_ui.BTN_DARK_FG
        assert app.pause_button.cget("activebackground") == "#358CE6"
        assert app.pause_button.cget("activeforeground") == pct_ui.BTN_DARK_FG

        # Paused: Resume uses aqua_green with dark text
        app.toggle_pause_optimisation()
        assert app.pause_button.cget("text") == "Resume"
        assert app.pause_button.cget("bg") == pct_ui.colours.aqua_green
        assert app.pause_button.cget("fg") == pct_ui.BTN_DARK_FG
        assert app.pause_button.cget("activebackground") == "#009574"
        assert app.pause_button.cget("activeforeground") == pct_ui.BTN_DARK_FG

        # Resumed: back to sky blue Pause
        app.toggle_pause_optimisation()
        assert app.pause_button.cget("text") == "Pause"
        assert app.pause_button.cget("bg") == "#4DA6FF"
        assert app.pause_button.cget("fg") == pct_ui.BTN_DARK_FG

        # Finished/idle: Export Heatmap restored to aqua_green; Pause restored to dark inactive
        app._set_running_ui_state(False)
        assert app.heatmap_button.cget("state") == pct_ui.tk.NORMAL
        assert app.heatmap_button.cget("bg") == pct_ui.colours.aqua_green
        assert app.heatmap_button.cget("fg") == pct_ui.BTN_DARK_FG
        assert app.heatmap_button.cget("disabledforeground") == pct_ui.BTN_DARK_FG
        assert app.pause_button.cget("state") == pct_ui.tk.DISABLED
        assert app.pause_button.cget("bg") == "#222220"
        assert app.pause_button.cget("fg") == "#585856"
        assert app.pause_button.cget("disabledforeground") == "#585856"
    finally:
        view["cleanup"]()


def test_include_cleared_checkbox_wiring_persistence_and_estimate(monkeypatch):
    _patch_headless_tk(monkeypatch)
    container = _make_widget_factory()()
    host = _make_widget_factory()()
    host.winfo_fpixels.return_value = 96.0
    host.winfo_screenwidth.return_value = 1920
    host.winfo_screenheight.return_value = 1080

    bnb_flags = []
    sa_flags = []

    def _fake_bnb(layout, progress_callback=None, cancel_event=None, pause_event=None, include_cleared=False):
        bnb_flags.append(bool(include_cleared))
        return [Dispenser(1, 1, 0.0, 1)], 0.9, 1

    def _fake_sa(layout, solver_type=None, eval_nylium_type=None, progress_callback=None, cancel_event=None, pause_event=None, include_cleared=False):
        sa_flags.append(bool(include_cleared))
        return [Dispenser(1, 1, 0.0, 1)], 0.9, 1

    class _SyncThread:
        def __init__(self, target=None, daemon=None):
            self._target = target

        def start(self):
            self._target()

    monkeypatch.setattr(pct_ui, "optimise_bnb", _fake_bnb)
    monkeypatch.setattr(pct_ui, "start_optimisation", _fake_sa)
    monkeypatch.setattr(pct_ui, "output_viable_coords", lambda *a, **kw: 1)
    monkeypatch.setattr(pct_ui, "show_custom_message", lambda **kw: None)
    monkeypatch.setattr(pct_ui.threading, "Thread", _SyncThread)

    view = pct_ui.mount(container, host_window=host, embedded=True, on_back=lambda: None)
    app = view["app"]
    try:
        assert app._include_cleared is False
        assert app.include_cleared_var.get() is False
        assert "Include cleared" in app.include_cleared_chk.cget("text")

        app.add_dispenser(0, 0, cleared=False)
        app.cycles_var.set("3")
        app._on_cycles_edit()
        est_off = app.solver_est_headline_var.get()

        # Enable checkbox -> updates compute estimate, locks during run, passes flag to BnB & SA
        app.include_cleared_var.set(True)
        app._on_include_cleared_toggle()
        assert app._include_cleared is True
        est_on = app.solver_est_headline_var.get()
        assert est_on != est_off

        app._set_running_ui_state(True)
        assert app.include_cleared_chk.cget("state") == pct_ui.tk.DISABLED
        app._set_running_ui_state(False)
        assert app.include_cleared_chk.cget("state") == pct_ui.tk.NORMAL

        app.select_optimiser_mode(OPTIMISER_BNB)
        app.optimise()
        app._poll_optimise_queue()
        assert bnb_flags == [True]

        app.select_optimiser_mode(OPTIMISER_SA)
        app.optimise()
        app._poll_optimise_queue()
        assert sa_flags == [True]

        saved = app.get_state()
        assert saved["include_cleared"] is True
    finally:
        view["cleanup"]()

    view2 = pct_ui.mount(container, host_window=host, embedded=True, on_back=lambda: None, saved_state=saved)
    app2 = view2["app"]
    try:
        assert app2._include_cleared is True
        assert app2.include_cleared_var.get() is True
    finally:
        view2["cleanup"]()


def test_compute_custom_heatmap_grids_matches_reference():
    import itertools
    import numpy as np
    from src.Assets.constants import BLOCK_TYPES, NT_MAX_HT, NT_MAX_RAD, NT_MAX_WD
    from src.Assets.helpers import get_cell_value
    from src.Playerless_Core_Tools_Backend import compute_custom_heatmap_grids

    rng = np.random.default_rng(123)
    grid = rng.uniform(0.0, 0.25, size=(4, 3))
    fast = compute_custom_heatmap_grids(4, 3, grid)
    assert fast.shape == (len(BLOCK_TYPES) + 1, 4 + 2 * NT_MAX_RAD, 3 + 2 * NT_MAX_RAD, NT_MAX_HT)

    ref = np.zeros_like(fast)
    for nx, nz in itertools.product(range(4), range(3)):
        fc = float(grid[nx, nz])
        for b in range(len(BLOCK_TYPES)):
            for y, z, x in itertools.product(range(NT_MAX_HT), range(NT_MAX_WD), range(NT_MAX_WD)):
                w = fc * get_cell_value(b, NT_MAX_HT - 1 - y, x + NT_MAX_WD * z)
                c = ref[3, nx + x, nz + z, y]
                g = (1.0 - c) * w
                ref[b, nx + x, nz + z, y] += g
                ref[3, nx + x, nz + z, y] += g

    assert np.max(np.abs(fast - ref)) < 1e-13
    empty = compute_custom_heatmap_grids(4, 3, np.zeros((4, 3)))
    assert float(np.sum(empty)) == 0.0


def test_heatmap_preview_figures_all_modes_and_empty_grid(tmp_path):
    import numpy as np
    from src.Assets.constants import CLEARED, CRIMSON, SOLVER_EXACT, SOLVER_KIRKWOOD, UNCLEARED, WARPED
    from src.Heatmap_Preview import (
        BLOCK_MODE_ORDER,
        build_heatmap_preview_figure,
        compute_heatmap_preview_data,
    )

    # Empty grid (0 dispensers) renders safely with zeroed volumes
    empty_layout = PlayerlessCore(
        num_disps=0,
        disp_coords=[],
        size=Dimensions(4, 3),
        nylium_type=WARPED,
        cycles=1,
        blocked_blocks=[],
        wb_per_fungus=50.0,
        blast_chamber_effic=1.0,
        run_time=10,
        additional_property=False,
        solver_type=SOLVER_KIRKWOOD,
    )
    empty_data = compute_heatmap_preview_data(empty_layout)
    assert float(np.sum(empty_data.hf_grids)) == 0.0
    fig_empty = build_heatmap_preview_figure(empty_data, hide_empty_air=False)
    assert len(fig_empty.axes) == 5

    # Active layout across all block modes + isolated slice + PNG export
    active_layout = PlayerlessCore(
        num_disps=3,
        disp_coords=[
            Dispenser(1, 1, 0, UNCLEARED),
            Dispenser(3, 2, 1, CLEARED),
            Dispenser(2, 0, 2, UNCLEARED),
        ],
        size=Dimensions(5, 4),
        nylium_type=CRIMSON,
        cycles=2,
        blocked_blocks=[(0, 3)],
        wb_per_fungus=50.0,
        blast_chamber_effic=0.85,
        run_time=10,
        additional_property=False,
        solver_type=SOLVER_EXACT,
    )
    data = compute_heatmap_preview_data(active_layout)
    assert float(np.sum(data.hf_grids[2])) > 0.0

    for mode in BLOCK_MODE_ORDER:
        fig = build_heatmap_preview_figure(data, block_mode=mode, active_slice_ix=4, hide_empty_air=True)
        assert len(fig.axes) == 5

    out_png = tmp_path / "preview.png"
    fig.savefig(str(out_png), dpi=90)
    assert out_png.exists() and out_png.stat().st_size > 1000


def test_preview_heatmap_button_and_state_locking(monkeypatch):
    import threading
    _patch_headless_tk(monkeypatch)
    container = _make_widget_factory()()
    host = _make_widget_factory()()
    host.winfo_fpixels.return_value = 96.0
    host.winfo_screenwidth.return_value = 1920
    host.winfo_screenheight.return_value = 1080

    opened = []
    import src.Heatmap_Preview as hp_mod

    class _FakePreviewWin:
        def __init__(self):
            self.destroyed = False

        def winfo_exists(self):
            return not self.destroyed

        def destroy(self):
            self.destroyed = True

    def _fake_open(parent_window, layout, ui_scale=1.0, on_export_excel=None):
        win = _FakePreviewWin()
        opened.append((parent_window, layout, ui_scale, callable(on_export_excel), win))
        return win

    monkeypatch.setattr(hp_mod, "open_heatmap_preview", _fake_open)

    view = pct_ui.mount(container, host_window=host, embedded=True, on_back=lambda: None)
    app = view["app"]
    try:
        assert app.preview_heatmap_button.cget("text") == "Preview Heatmap"
        assert app.preview_heatmap_button.cget("state") == pct_ui.tk.NORMAL
        assert app.preview_heatmap_button.cget("bg") == "#4DA6FF"

        # Running locks both Preview Heatmap and Export Heatmap buttons cleanly
        app._pause_event = threading.Event()
        app._cancel_event = threading.Event()
        app._set_running_ui_state(True)
        assert app.preview_heatmap_button.cget("state") == pct_ui.tk.DISABLED
        assert app.preview_heatmap_button.cget("bg") == "#222220"
        assert app.preview_heatmap() is None  # Guarded during optimisation

        app._set_running_ui_state(False)
        assert app.preview_heatmap_button.cget("state") == pct_ui.tk.NORMAL
        assert app.preview_heatmap_button.cget("bg") == "#4DA6FF"

        # Opening preview twice replaces the previous window instance cleanly
        win1 = app.preview_heatmap()
        win2 = app.preview_heatmap()
        assert len(opened) == 2
        assert win1.destroyed is True
        assert win2.destroyed is False
        assert opened[0][3] is True
    finally:
        view["cleanup"]()
    assert win2.destroyed is True


def test_single_active_optimisation_blocks_second_window(monkeypatch):
    import threading
    from src.Optimiser_Manager import get_optimiser_manager, reset_optimiser_manager

    _patch_headless_tk(monkeypatch)
    reset_optimiser_manager()

    gate = threading.Event()
    calls = []

    def _slow_bnb(layout, progress_callback=None, cancel_event=None, pause_event=None, include_cleared=False):
        calls.append(1)
        gate.wait(timeout=2.0)
        return [Dispenser(0, 0, 0.0, 0)], 1.0, 10

    info_dialogs = []
    monkeypatch.setattr(pct_ui, "optimise_bnb", _slow_bnb)
    monkeypatch.setattr(pct_ui, "output_viable_coords", lambda *a, **kw: None)
    monkeypatch.setattr(pct_ui.messagebox, "showinfo", lambda title, msg, **kw: info_dialogs.append((title, msg)))

    c1, h1 = _make_widget_factory()(), _make_widget_factory()()
    c2, h2 = _make_widget_factory()(), _make_widget_factory()()
    for h in (h1, h2):
        h.winfo_fpixels.return_value = 96.0
        h.winfo_screenwidth.return_value = 1920
        h.winfo_screenheight.return_value = 1080

    v1 = pct_ui.mount(c1, host_window=h1, embedded=True, on_back=lambda: None)
    v2 = pct_ui.mount(c2, host_window=h2, embedded=False, on_back=None)
    try:
        app1, app2 = v1["app"], v2["app"]
        app1.add_dispenser(0, 0, cleared=False)
        app2.add_dispenser(1, 1, cleared=False)
        app1.optimise()
        assert get_optimiser_manager().is_running()

        # Second window must be blocked cleanly without launching another worker
        app2.optimise()
        assert len(calls) == 1
        assert len(info_dialogs) == 1
        assert "Already Running" in info_dialogs[0][0]
    finally:
        gate.set()
        v2["cleanup"]()
        v1["cleanup"]()
        reset_optimiser_manager()


def test_main_menu_background_progress_detach_reattach_and_completion(monkeypatch):
    import threading
    import time
    import Main_Menu
    from src.Optimiser_Manager import get_optimiser_manager, reset_optimiser_manager

    _patch_headless_tk(monkeypatch)
    reset_optimiser_manager()

    # Reuse the fake tk factory pattern for Main_Menu headless testing
    fake_tk = pct_ui.tk
    monkeypatch.setattr(Main_Menu, "tk", fake_tk)
    monkeypatch.setattr(Main_Menu, "ttk", pct_ui.ttk)
    monkeypatch.setattr(Main_Menu, "set_title_and_icon", MagicMock())
    monkeypatch.setattr(Main_Menu, "swap_window_menu", lambda _r, new_m, prev_menu=None: new_m)
    monkeypatch.setattr(Main_Menu, "load_cropped_banner", lambda _p: None)
    monkeypatch.setattr(Main_Menu, "_create_menu_bar", lambda _r: MagicMock())
    monkeypatch.setattr(pct_ui, "show_custom_message", lambda **kw: None)
    monkeypatch.setattr(pct_ui, "output_viable_coords", lambda *a, **kw: 1)

    stage1 = threading.Event()
    stage2 = threading.Event()

    def _controlled_bnb(layout, progress_callback=None, cancel_event=None, pause_event=None, include_cleared=False):
        if progress_callback is not None:
            progress_callback(250, 1000, 1.5, 50)
        stage1.set()
        stage2.wait(timeout=3.0)
        if cancel_event is not None and cancel_event.is_set():
            return [], 0.0, 250
        return [Dispenser(2, 2, 0.0, 0)], 2.25, 1000

    monkeypatch.setattr(pct_ui, "optimise_bnb", _controlled_bnb)

    root = _make_widget_factory()()
    root.winfo_fpixels.return_value = 96.0
    root.winfo_screenwidth.return_value = 1920
    root.winfo_screenheight.return_value = 1080
    menu = Main_Menu.MainMenuApp(root)
    try:
        pct_prog = menu._find_playerless_program()
        menu.open_embedded(pct_prog)
        app = menu.active_view["app"]
        app.add_dispenser(0, 0, cleared=False)
        app.optimise()
        assert stage1.wait(timeout=2.0)

        # Back to Main Menu detaches WITHOUT cancelling worker & displays live bar
        menu.back_to_menu()
        mgr = get_optimiser_manager()
        assert mgr.is_running()
        assert not mgr.active_job.cancel_event.is_set()
        menu._poll_bg_optimiser()
        assert menu._bg_bar_visible is True
        assert menu.bg_progress_var.get() == pytest.approx(25.0)
        assert "1.50000" in menu.bg_detail_var.get()

        # Pause & Resume directly from Main Menu
        menu._on_bg_pause_click()
        assert mgr.active_job.is_paused is True
        assert "Paused" in menu.bg_title_var.get()
        menu._on_bg_pause_click()
        assert mgr.active_job.is_paused is False

        # Re-open while still running -> reattaches seamlessly and locks controls
        menu.open_embedded(pct_prog)
        app_reattached = menu.active_view["app"]
        assert app_reattached._is_optimising is True
        assert app_reattached.optimise_button.cget("state") == pct_ui.tk.DISABLED
        assert app_reattached.progress_pct_var.get() == pytest.approx(25.0)

        # Go back to menu again, then let job finish in background
        menu.back_to_menu()
        stage2.set()
        deadline = time.monotonic() + 2.0
        while time.monotonic() < deadline:
            menu._poll_bg_optimiser()
            if mgr.active_job.status == "completed":
                break
            time.sleep(0.02)

        assert mgr.active_job.status == "completed"
        assert menu.bg_progress_var.get() == pytest.approx(100.0)
        assert "Complete" in menu.bg_title_var.get()
        assert 3 in menu.tool_states
        assert [(d[0], d[1]) for d in menu.tool_states[3]["disp_coords"]] == [(2, 2)]

        # Clicking Open Tool loads completed optimal layout and clears delivered banner
        menu._on_bg_open_click()
        app_done = menu.active_view["app"]
        assert [(d.row, d.col) for d in app_done.L.disp_coords] == [(2, 2)]
        menu.back_to_menu()
        assert menu._bg_bar_visible is False
    finally:
        stage2.set()
        menu.on_close()
        reset_optimiser_manager()


def test_gallery_reflow_sizing_and_firing_order_arrows(monkeypatch):
    from PIL import Image
    import numpy as np

    _patch_headless_tk(monkeypatch)
    container = _make_widget_factory()()
    host = _make_widget_factory()()
    host.winfo_fpixels.return_value = 96.0
    host.winfo_screenwidth.return_value = 1920
    host.winfo_screenheight.return_value = 1080

    view = pct_ui.mount(container, host_window=host, embedded=True, on_back=lambda: None)
    app = view["app"]
    try:
        app.L.size = Dimensions(5, 5)
        layouts = [
            (2.5, 1.0, [[0, 0, pct_ui.UNCLEARED], [4, 4, pct_ui.UNCLEARED], [0, 4, pct_ui.CLEARED]])
            for _ in range(12)
        ]

        gallery = app.show_unique_layouts_gallery(layouts, optimal_fungi=2.5)
        # Wide screen opens more than 2 cards per row cleanly
        assert gallery._cols_per_row() >= 4
        # Initial geometry respects narrower balanced width and taller bounded height (clear of bottom)
        geom_arg = gallery.geometry.call_args_list[-1].args[0]
        size_part, x_part, y_part = geom_arg.split("+")
        gw, gh = (int(v) for v in size_part.split("x"))
        assert 740 <= gw <= int(1920 * 0.66)
        assert gh <= int(1080 * 0.80)
        assert int(y_part) + gh <= 1080 - 60

        # Reflow updates grid column count cleanly when canvas width changes
        gallery._relayout_cards(2)
        assert gallery._cols_per_row() == 2

        # Arrows checkbox toggles sequential firing-order arrows cleanly
        assert gallery._show_arrows_var.get() is True
        assert "arrows" in gallery._arrows_chk.cget("text").lower()

        pts = [(0, 0, pct_ui.UNCLEARED), (4, 4, pct_ui.UNCLEARED), (0, 4, pct_ui.CLEARED)]
        segs = pct_ui.PlayerlessCoreToolsApp._compute_arrow_segments(pts, 30)
        assert pct_ui.PlayerlessCoreToolsApp._pick_badge_corner(0, 0, 1, 30, segs, compact=True) != "br"

        # Label simplification: k=0 -> unlabelled + no arrows; k=2 on 4 disps -> 1, 2, 3, 3 + 3 branching arrows
        assert pct_ui.PlayerlessCoreToolsApp._display_labels_for_layout(pts, fixed_k=0) == [None, None, None]
        assert pct_ui.PlayerlessCoreToolsApp._compute_arrow_segments(pts, 30, fixed_k=0) == []
        four_pts = [(0, 0, 0), (1, 1, 0), (3, 0, 0), (3, 3, 0)]
        assert pct_ui.PlayerlessCoreToolsApp._display_labels_for_layout(four_pts, fixed_k=2) == [1, 2, 3, 3]
        branch_segs = pct_ui.PlayerlessCoreToolsApp._compute_arrow_segments(four_pts, 30, fixed_k=2)
        assert len(branch_segs) == 3
        assert [bool(s[10]) for s in branch_segs] == [False, True, True]

        blank_branch = Image.new("RGBA", (150, 150), (0, 0, 0, 0))
        with_branch = pct_ui.PlayerlessCoreToolsApp._draw_firing_arrows(blank_branch, four_pts, 30, fixed_k=2)
        arr_px = np.asarray(with_branch)
        # Sequential edge renders gold (R=255, G=214, B=70); unordered branches render deeper sage green (R=86, G=186, B=98)
        assert np.any((arr_px[:, :, 0] == 255) & (arr_px[:, :, 1] == 214) & (arr_px[:, :, 2] == 70))
        assert np.any((arr_px[:, :, 0] == 86) & (arr_px[:, :, 1] == 186) & (arr_px[:, :, 2] == 98))

        # Compact dodging handles tight 26px (11x11) square loop cleanly across all 4 directions
        loop_pts = [(1, 1, 0), (1, 3, 0), (3, 3, 0), (3, 1, 0)]
        loop_segs = pct_ui.PlayerlessCoreToolsApp._compute_arrow_segments(loop_pts, 26)
        loop_corners = [
            pct_ui.PlayerlessCoreToolsApp._pick_badge_corner(r, c, i, 26, loop_segs, compact=True)
            for i, (r, c, _) in enumerate(loop_pts, 1)
        ]
        assert loop_corners == ["tl", "tr", "br", "tl"]

        blank = Image.new("RGBA", (150, 150), (120, 25, 30, 255))
        with_arrows = pct_ui.PlayerlessCoreToolsApp._draw_firing_arrows(blank, pts, 30)
        diff = np.abs(np.asarray(with_arrows, dtype=np.int16) - np.asarray(blank, dtype=np.int16))
        assert int(np.sum(diff > 10)) > 50

        gallery._show_arrows_var.set(False)
        gallery._render_page(0)
        assert len(gallery._keep_images) == 12
    finally:
        view["cleanup"]()


def test_bm_slider_outputs_brackets_annealing_label_clipboard_and_position_terminology(monkeypatch):
    _patch_headless_tk(monkeypatch)
    prefs = {}
    monkeypatch.setattr(pct_ui._helpers_mod, "get_preference", lambda k, d=None: prefs.get(k, d), raising=False)
    monkeypatch.setattr(pct_ui._helpers_mod, "save_preference", lambda k, v: prefs.__setitem__(k, v), raising=False)
    container = _make_widget_factory()()
    host = _make_widget_factory()()
    host.winfo_fpixels.return_value = 96.0
    host.winfo_screenwidth.return_value = 1920
    host.winfo_screenheight.return_value = 1080

    clip_buf = [""]
    host.clipboard_clear = lambda: clip_buf.__setitem__(0, "")
    host.clipboard_append = lambda s: clip_buf.__setitem__(0, clip_buf[0] + str(s))
    host.clipboard_get = lambda: clip_buf[0]

    tooltip_texts = []
    monkeypatch.setattr(pct_ui, "ToolTip", lambda _w, txt, *_a, **_kw: tooltip_texts.append(str(txt)))

    view = pct_ui.mount(container, host_window=host, embedded=True, on_back=lambda: None)
    app = view["app"]
    try:
        # 1. Annealing Run Time rename, Bone Meal / Fungus 2.5..10.0 slider & Disable BM check default
        assert app.rt_title_lbl.cget("text") == "Annealing Run Time"
        assert pct_ui.BM_SLIDER_MIN == 2.5
        assert pct_ui.BM_SLIDER_MAX == 10.0
        assert app.wb_per_fungus_slider.cget("from_") == 2.5
        assert app.wb_per_fungus_slider.cget("to") == 10.0
        assert app.wb_per_fungus_slider.cget("resolution") == pytest.approx(0.05)
        assert app.disable_bm_check_var.get() is False
        assert app.wb_readout_var.get() == "10.00"
        assert app.L.wb_per_fungus == pytest.approx(round(10.0 * WARTS_PER_BM, 2), rel=1e-2)
        app._on_wb_slider_change("5.05")
        assert app.disable_bm_check_var.get() is False
        assert app.wb_readout_var.get() == "5.05"
        assert app.L.wb_per_fungus == pytest.approx(round(5.05 * WARTS_PER_BM, 2), rel=1e-2)
        app.disable_bm_check_var.set(True)
        app._on_disable_bm_check_toggle()
        assert app.wb_readout_var.get() == "Off"
        assert app.L.wb_per_fungus == pytest.approx(pct_ui.UNCONSTRAINED_WB_PER_FUNGUS)
        app._reset_wb_slider()
        assert app.disable_bm_check_var.get() is False
        assert app.wb_readout_var.get() == "10.00"
        assert app.L.wb_per_fungus == pytest.approx(round(10.0 * WARTS_PER_BM, 2), rel=1e-2)

        # Manual typed entries for BM/Fungus and Blast Chamber Efficiency (including Enter save & deselect)
        wb_bind_map = {c.args[0]: c.args[1] for c in app.wb_readout_entry.bind.call_args_list if len(c.args) >= 2}
        bc_bind_map = {c.args[0]: c.args[1] for c in app.bc_readout_entry.bind.call_args_list if len(c.args) >= 2}
        assert "<Return>" in wb_bind_map and "<KP_Enter>" in wb_bind_map
        assert "<Return>" in bc_bind_map and "<KP_Enter>" in bc_bind_map

        desel_calls = []
        orig_deselect = app._deselect_entry
        app._deselect_entry = lambda ent: (desel_calls.append(ent), orig_deselect(ent))

        app.wb_readout_var.set("6.45")
        assert wb_bind_map["<Return>"](None) == "break"
        assert desel_calls == [app.wb_readout_entry]
        assert app.disable_bm_check_var.get() is False
        assert app.wb_readout_var.get() == "6.45"
        assert app.L.wb_per_fungus == pytest.approx(round(6.45 * WARTS_PER_BM, 2), rel=1e-2)
        app.wb_readout_var.set("off")
        app._commit_wb_entry()
        assert app.disable_bm_check_var.get() is True
        assert app.wb_readout_var.get() == "Off"

        app.bc_effic_label_var.set("87.5%")
        assert bc_bind_map["<Return>"](None) == "break"
        assert desel_calls[-1] == app.bc_readout_entry
        assert app.L.blast_chamber_effic == pytest.approx(0.875)
        assert app.bc_effic_label_var.get() == "87.5%"
        app.bc_effic_label_var.set("bad")
        app._commit_bc_entry()
        assert app.bc_effic_label_var.get() == "87.5%"
        app.bc_effic_label_var.set("100")
        app._commit_bc_entry()
        assert app.L.blast_chamber_effic == pytest.approx(1.0)
        assert app.bc_effic_label_var.get() == "100%"

        # 2. Wart Blocks in brackets are shown by default and Config 'Hide Wart Blocks in Output' toggles them off
        app.add_dispenser(1, 1, cleared=False)
        app.recalculate_all()
        assert app.hide_wb_in_outputs_var.get() is False
        assert app._bm_section_hdr_lbl.cget("text") == "Bone Meal (Wart Blocks):"
        assert "(" in app.D.output_value[1].cget("text")
        assert "(" in app.D.output_value[6].cget("text")

        bm_tooltips = [t for t in tooltip_texts if "self-sustainability threshold" in t]
        assert bm_tooltips and "8.06" not in bm_tooltips[-1]

        app.hide_wb_in_outputs_var.set(True)
        app._toggle_hide_wb_in_outputs_pref()
        assert prefs.get("hide_wb_in_outputs") is True
        assert app._bm_section_hdr_lbl.cget("text") == "Bone Meal:"
        assert "(" not in app.D.output_value[1].cget("text")
        assert "(" not in app.D.output_value[6].cget("text")

        # Multi-window & cross-instance global sync of 'Hide Wart Blocks in Output'
        c2 = _make_widget_factory()()
        h2 = _make_widget_factory()()
        h2.winfo_fpixels.return_value = 96.0
        h2.winfo_screenwidth.return_value = 1920
        h2.winfo_screenheight.return_value = 1080
        view2 = pct_ui.mount(c2, host_window=h2, embedded=False, saved_state={"show_wb_in_outputs": True})
        app2 = view2["app"]
        try:
            # Saved global pref overrides stale saved_state when launching a new window
            assert app2.hide_wb_in_outputs_var.get() is True
            assert app2._bm_section_hdr_lbl.cget("text") == "Bone Meal:"
            # Toggling in window 2 immediately updates already-open window 1
            app2.hide_wb_in_outputs_var.set(False)
            app2._toggle_hide_wb_in_outputs_pref()
            assert prefs.get("hide_wb_in_outputs") is False
            assert app.hide_wb_in_outputs_var.get() is False
            assert app._bm_section_hdr_lbl.cget("text") == "Bone Meal (Wart Blocks):"
            assert "(" in app.D.output_value[1].cget("text")
            # Disk sync simulates another separate Stemlight process persisting True
            prefs["hide_wb_in_outputs"] = True
            app._sync_hide_wb_pref_from_disk()
            assert app.hide_wb_in_outputs_var.get() is True
            assert app._bm_section_hdr_lbl.cget("text") == "Bone Meal:"
            app.hide_wb_in_outputs_var.set(False)
            app._toggle_hide_wb_in_outputs_pref()
        finally:
            view2["cleanup"]()

        # 3. Shift-click Export / Import YAML clipboard roundtrip (including blocked blocks)
        app.cycles_var.set("3")
        app.L.blocked_blocks = [(0, 2)]
        app.export_layout_to_clipboard()
        assert "cycles: 3" in clip_buf[0]
        app.cycles_var.set("1")
        app._on_cycles_edit()
        app.L.blocked_blocks = []
        app.import_layout_from_clipboard()
        assert app.L.cycles == 3
        assert app.cycles_var.get() == "3"
        assert app.L.blocked_blocks == [(0, 2)]

        # 4. Exact solver include_cleared estimate scales up for C>=2 and notes C=1 behavior
        app.L.blocked_blocks = []
        app.select_optimiser_mode(OPTIMISER_BNB)
        app.select_solver(SOLVER_EXACT)
        app.cycles_var.set("1")
        app._on_cycles_edit()
        app.include_cleared_var.set(True)
        app._on_include_cleared_toggle()
        assert "2+ cycles" in app.solver_est_detail_var.get().lower()

        app.cycles_var.set("2")
        app._on_cycles_edit()
        est_c2_on = estimate_optimiser_compute_info(
            5, 5, 3, 2, solver_type=SOLVER_EXACT, optimiser_mode=OPTIMISER_BNB, include_cleared=True
        )
        est_c2_off = estimate_optimiser_compute_info(
            5, 5, 3, 2, solver_type=SOLVER_EXACT, optimiser_mode=OPTIMISER_BNB, include_cleared=False
        )
        assert est_c2_on["estimated_seconds"] > est_c2_off["estimated_seconds"]

        # 5. BnB reports "positions" while Simulated Annealing reports "layouts"
        _, bnb_prog = app._format_progress_status(("progress", "bnb", 3, 10, 2.5, 1))
        _, sa_prog = app._format_progress_status(("progress", "sa", 300, 1000, 2.5, 0))
        assert "positions" in bnb_prog.lower()
        assert "layouts" in sa_prog.lower()

        # 6. Gallery groups all firing orders by Position and labels transitions clearly
        app.L.size = Dimensions(5, 5)
        mixed_positions = [
            (2.5, 1.0, [[0, 0, 0], [4, 4, 0]]),
            (2.5, 1.0, [[1, 1, 0], [3, 3, 0]]),
            (2.5, 1.0, [[4, 4, 0], [0, 0, 0]]),  # Same Position as first entry!
        ]
        orig_lbl = pct_ui.tk.Label
        label_texts = []

        def _spy_lbl(*a, **kw):
            if isinstance(kw.get("text"), str):
                label_texts.append(kw["text"])
            return orig_lbl(*a, **kw)

        monkeypatch.setattr(pct_ui.tk, "Label", _spy_lbl)
        gal = app.show_unique_layouts_gallery(mixed_positions, optimal_fungi=2.5)
        pos1_banner = [t for t in label_texts if "Position 1" in t and "[0, 0], [4, 4]" in t]
        pos2_banner = [t for t in label_texts if t.startswith("Position 2") and "[1, 1], [3, 3]" in t]
        assert pos1_banner and "2 firing-order layouts" in pos1_banner[-1]
        assert pos2_banner and not any(t.startswith("Next Position:") for t in label_texts)
        assert set(gal._sidebar_buttons.keys()) == {1, 2}
        gal._toggle_position_collapse(1)
        assert 1 in gal._collapsed_positions
        gal._jump_to_position(1)
        assert 1 not in gal._collapsed_positions
        band_tooltips = [t for t in tooltip_texts if "actually affects layouts" in t]
        assert band_tooltips and "muted" not in band_tooltips[-1].lower()
        assert "orange" in band_tooltips[-1].lower()
        assert not any("Click to jump to this position." in t for t in tooltip_texts)
        assert not any("(s)" in t for t in label_texts)
        small_geom = gal.geometry.call_args_list[-1].args[0]
        small_h = int(small_geom.split("+")[0].split("x")[1])
        assert small_h >= 540
        gal.destroy()

        # 7. BM efficiency subwindow estimation & slider bar highlighting (green -> orange -> red)
        from src.Playerless_Core_Tools_Backend import estimate_bm_efficiency_window
        from src.Exact_BnB_Optimiser import _meets_bm

        band_empty = estimate_bm_efficiency_window(5, 5, 0, 1)
        assert band_empty["feasible"] is False

        band_5x5 = estimate_bm_efficiency_window(5, 5, 4, 3)
        assert band_5x5["feasible"] is True
        assert 2.5 <= band_5x5["bm_min"] <= band_5x5["bm_max"] <= 10.0

        # Regression: 6x2 M=7 with include_cleared=True stays tight between cycles 5 and 6 (no cleared jump to 18+)
        band_6x2_c5 = estimate_bm_efficiency_window(6, 2, 7, 5, CRIMSON, [], include_cleared=True)
        band_6x2_c6 = estimate_bm_efficiency_window(6, 2, 7, 6, CRIMSON, [], include_cleared=True)
        assert band_6x2_c5["bm_max"] < 7.5
        assert band_6x2_c6["bm_max"] < 7.5

        # Unconstrained BM threshold accepts even ultra-tight 1x1 (~13 BM/fungus)
        tiny_unconstrained = PlayerlessCore(
            1, [Dispenser(0, 0, 0, 0)], Dimensions(1, 1), CRIMSON, 1, [],
            pct_ui.UNCONSTRAINED_WB_PER_FUNGUS, 1.0, 7, False, SOLVER_KIRKWOOD, OPTIMISER_BNB,
        )
        assert _meets_bm(tiny_unconstrained, 0.1, 1.5) is True

        app.L.num_disps = 0
        app.L.disp_coords = []
        app.recalculate_all()
        assert "place" in app.bm_band_var.get().lower()

        app.add_dispenser(1, 1, cleared=False)
        app.add_dispenser(2, 2, cleared=False)
        app.cycles_var.set("3")
        app._on_cycles_edit()
        app.recalculate_all()
        assert app._bm_band_info["feasible"] is True
        assert "efficient" in app.bm_band_var.get().lower()
        fill_colors = [
            call.kwargs.get("fill")
            for call in app.bm_band_canvas.create_rectangle.call_args_list
            if call.kwargs.get("fill")
        ]
        # Green (#4A845D) -> orange (#A86C38) -> red (#8E4845)
        assert "#4A845D" in fill_colors
        assert "#A86C38" in fill_colors
        assert "#8E4845" in fill_colors
    finally:
        view["cleanup"]()


def test_sa_post_optimisation_alt_progress_bar(monkeypatch):
    import time
    from src.Playerless_Core_Tools_Backend import discover_optimal_layouts

    _patch_headless_tk(monkeypatch)
    container = _make_widget_factory()()
    host = _make_widget_factory()()
    host.winfo_fpixels.return_value = 96.0
    host.winfo_screenwidth.return_value = 1920
    host.winfo_screenheight.return_value = 1080

    # Verify discover_optimal_layouts emits real monotonic progress callbacks
    probe_core = PlayerlessCore(
        num_disps=2,
        disp_coords=[Dispenser(2, 2, 0, 0), Dispenser(1, 2, 1, 0)],
        size=Dimensions(5, 5),
        nylium_type=CRIMSON,
        cycles=1,
        blocked_blocks=[],
        wb_per_fungus=120.0,
        blast_chamber_effic=1.0,
        run_time=1,
        additional_property=False,
        solver_type=SOLVER_KIRKWOOD,
        optimiser_mode=OPTIMISER_SA,
    )
    prog_events = []
    _all_m, uniq = discover_optimal_layouts(
        probe_core,
        probe_core.disp_coords,
        1.0,
        time_budget_sec=0.15,
        progress_callback=lambda pct, chk, tot, found: prog_events.append((pct, chk, tot, found)),
    )
    assert len(prog_events) >= 2
    assert prog_events[-1][0] == pytest.approx(100.0)
    assert len(uniq) >= 1

    sa_calls = []

    def _fake_sa(layout, solver_type=None, eval_nylium_type=None, progress_callback=None, cancel_event=None, pause_event=None, include_cleared=False, candidate_out=None):
        sa_calls.append(True)
        if progress_callback:
            progress_callback(10, 10, 1.5)
        return [Dispenser(1, 1, 0, 0)], 1.5, 10

    def _slow_discover(L_v, best_coords, best_val, seed_layouts=None, cancel_event=None, progress_callback=None):
        if progress_callback is not None:
            progress_callback(25.0, 4, 16, 1)
            time.sleep(0.05)
            progress_callback(75.0, 12, 16, 2)
            time.sleep(0.05)
            progress_callback(100.0, 16, 16, 2)
        return [(best_val, 2.0, [(1, 1, 0)]), (best_val, 2.0, [(3, 3, 0)])], [
            (best_val, 2.0, [(1, 1, 0)]),
            (best_val, 2.0, [(3, 3, 0)]),
        ]

    monkeypatch.setattr(pct_ui, "start_optimisation", _fake_sa)
    monkeypatch.setattr(pct_ui._backend_mod, "discover_optimal_layouts", _slow_discover, raising=False)
    monkeypatch.setattr(pct_ui, "output_viable_coords", lambda *a, **kw: 2)
    monkeypatch.setattr(pct_ui.messagebox, "askyesno", lambda *a, **kw: False)
    monkeypatch.setattr(pct_ui.messagebox, "showinfo", lambda *a, **kw: None)

    view = pct_ui.mount(container, host_window=host, embedded=True, on_back=lambda: None)
    app = view["app"]
    try:
        # Initially View -> Optimal Layouts... is disabled before an optimisation finishes
        app._view_menu.add_command.assert_any_call(
            label="Optimal Layouts...",
            command=app.reopen_last_optimal_layouts,
            state=pct_ui.tk.DISABLED,
        )
        app.add_dispenser(1, 1, cleared=False)
        app.select_optimiser_mode(OPTIMISER_SA)
        app.optimise()
        saw_alt_running = False
        deadline = time.monotonic() + 2.0
        while time.monotonic() < deadline:
            app._poll_optimise_queue()
            if app._alt_progress_visible and not app._is_optimising:
                break
            if app._alt_progress_visible and app.alt_progress_pct_var.get() > 0.0:
                saw_alt_running = True
            time.sleep(0.015)

        assert sa_calls == [True]
        assert app._alt_progress_visible is True
        assert app.alt_progress_pct_var.get() == pytest.approx(100.0)
        assert "2 unique optimal versions found" in app.alt_progress_text_var.get()
        assert saw_alt_running or "Finished generating layout versions" in app.alt_progress_text_var.get()

        # View -> Optimal Layouts... is enabled and reopens the most recent optimal layouts
        app._view_menu.entryconfigure.assert_any_call("Optimal Layouts...", state=pct_ui.tk.NORMAL)
        opened_galleries = []
        orig_gallery_fn = app.show_unique_layouts_gallery
        monkeypatch.setattr(
            app,
            "show_unique_layouts_gallery",
            lambda ul, of=None, **kw: opened_galleries.append((ul, of, kw)) or orig_gallery_fn(ul, of, **kw),
        )
        app.reopen_last_optimal_layouts()
        assert len(opened_galleries) == 1
        assert len(opened_galleries[0][0]) == 2
        saved_snapshot_state = app.get_state()
        assert saved_snapshot_state["last_optimal_snapshot"] is not None

        # BnB does not show the SA post-optimisation bar
        app.select_optimiser_mode(OPTIMISER_BNB)
        monkeypatch.setattr(pct_ui, "optimise_bnb", lambda *a, **kw: ([Dispenser(1, 1, 0, 0)], 1.5, 4))
        app.optimise()
        assert app._alt_progress_visible is False
        deadline = time.monotonic() + 2.0
        while time.monotonic() < deadline and app._is_optimising:
            app._poll_optimise_queue()
            time.sleep(0.01)
        assert app._alt_progress_visible is False
    finally:
        view["cleanup"]()

    # Preserved across view navigation / saved_state restoration
    c2 = _make_widget_factory()()
    h2 = _make_widget_factory()()
    h2.winfo_fpixels.return_value = 96.0
    h2.winfo_screenwidth.return_value = 1920
    h2.winfo_screenheight.return_value = 1080
    view2 = pct_ui.mount(c2, host_window=h2, embedded=True, on_back=lambda: None, saved_state=saved_snapshot_state)
    try:
        view2["app"]._view_menu.add_command.assert_any_call(
            label="Optimal Layouts...",
            command=view2["app"].reopen_last_optimal_layouts,
            state=pct_ui.tk.NORMAL,
        )
    finally:
        view2["cleanup"]()


def test_config_font_size_in_playerless_and_gallery_top_lift(monkeypatch):
    import src.Assets.helpers as helpers_mod

    _patch_headless_tk(monkeypatch)
    prefs = {}
    monkeypatch.setattr(helpers_mod, "get_preference", lambda k, d=None: prefs.get(k, d))
    monkeypatch.setattr(helpers_mod, "save_preference", lambda k, v: (prefs.__setitem__(k, v), prefs)[1])

    c1 = _make_widget_factory()()
    h1 = _make_widget_factory()()
    h1.winfo_fpixels.return_value = 96.0
    h1.winfo_screenwidth.return_value = 1920
    h1.winfo_screenheight.return_value = 1080
    c2 = _make_widget_factory()()
    h2 = _make_widget_factory()()
    h2.winfo_fpixels.return_value = 96.0
    h2.winfo_screenwidth.return_value = 1920
    h2.winfo_screenheight.return_value = 1080

    orig_preset = helpers_mod.get_font_size_preset()
    view1 = pct_ui.mount(c1, host_window=h1, embedded=True, on_back=lambda: None)
    view2 = pct_ui.mount(c2, host_window=h2, embedded=False)
    app1, app2 = view1["app"], view2["app"]
    try:
        config_cascades = [call.kwargs.get("label") for call in app1._config_menu.add_cascade.call_args_list]
        assert "Font Size" in config_cascades

        app1._on_select_font_size("Large")
        assert helpers_mod.get_font_size_preset() == "large"
        assert prefs.get("font_size") == "large"
        assert app1.font_size_var.get() == "Large"
        assert app2.font_size_var.get() == "Large"

        # Gallery sets transient + topmost lift so Windows doesn't bury it behind main screen
        gal = app1.show_unique_layouts_gallery([(2.0, 4.0, [[1, 1, 0]])], 2.0)
        gal.transient.assert_called()
        gal.lift.assert_called()
        assert any(
            call.args == ("-topmost", True) for call in gal.attributes.call_args_list
        )
    finally:
        helpers_mod.set_font_size_preset(orig_preset)
        view1["cleanup"]()
        view2["cleanup"]()
