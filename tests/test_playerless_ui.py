"""Tests for Playerless Core Tools UI helpers, legacy YAML compatibility, and headless view lifecycle."""

from pathlib import Path
import threading
import sys
from unittest.mock import MagicMock

import pytest

from src import i18n
from src.core.constants import (
    CLEARED,
    CRIMSON,
    OPTIMISER_BNB,
    OPTIMISER_DISPLAY_NAMES,
    OPTIMISER_SA,
    SOLVER_DISPLAY_NAMES,
    SOLVER_EXACT,
    SOLVER_KIRKWOOD,
    SOLVER_LIGHT,
    WARPED,
)
from src.core.data_classes import Dimensions, Dispenser, PlayerlessCore
from src.ui import playerless as pct_ui
import stemlight


def _patch_frontend(monkeypatch, name, value):
    """Patch ``name`` in every frontend submodule that uses it (the old single module is now a package)."""
    for key, mod in list(sys.modules.items()):
        if key.startswith("src.ui.playerless") and key != "src.ui.playerless.heatmap_preview" and hasattr(mod, name):
            monkeypatch.setattr(mod, name, value)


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
    # the developer's own saved preferences (e.g. opening the Live View automatically) must not change a test
    from src.core import settings as _settings
    monkeypatch.setattr(_settings, "get_preference", lambda key, default=None: default)
    wf = _make_widget_factory()
    monkeypatch.setattr(pct_ui.tk, "StringVar", lambda master=None, value="": _FakeVar(value))
    monkeypatch.setattr(pct_ui.tk, "DoubleVar", lambda master=None, value=0.0: _FakeVar(value))
    monkeypatch.setattr(pct_ui.tk, "IntVar", lambda master=None, value=0: _FakeVar(value))
    monkeypatch.setattr(pct_ui.tk, "BooleanVar", lambda master=None, value=False: _FakeVar(bool(value)))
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


def _host():
    """A fake host window at 96 DPI on a 1920x1080 screen."""
    host = _make_widget_factory()()
    host.winfo_fpixels.return_value = 96.0
    host.winfo_screenwidth.return_value = 1920
    host.winfo_screenheight.return_value = 1080
    return host


def test_all_shipped_layouts_load_with_backward_compatible_defaults():
    import yaml

    layouts_dir = Path(__file__).resolve().parent.parent / "outputs" / "layouts"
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


def test_headless_mount_model_optimiser_and_zero_div_guard(monkeypatch):
    _patch_headless_tk(monkeypatch)
    container = _make_widget_factory()()
    host = _host()

    view = pct_ui.mount(container, host_window=host, embedded=True, on_back=lambda: None)
    app = view["app"]

    try:
        # 1. Defaults are Crimson + Kirkwood + BnB
        assert (app.L.nylium_type, app.L.solver_type, app.L.optimiser_mode) == (CRIMSON, SOLVER_KIRKWOOD,
                                                                               OPTIMISER_BNB)

        # 2. Switching model and optimiser updates the layout and the dropdown labels
        app.select_solver(SOLVER_EXACT)
        assert app.L.solver_type == SOLVER_EXACT
        assert app.solver_label_var.get() == SOLVER_DISPLAY_NAMES[SOLVER_EXACT]
        app.select_solver(SOLVER_LIGHT)
        app.select_optimiser_mode(OPTIMISER_SA)
        assert (app.L.solver_type, app.L.optimiser_mode) == (SOLVER_LIGHT, OPTIMISER_SA)
        assert app.optimiser_label_var.get() == OPTIMISER_DISPLAY_NAMES[OPTIMISER_SA]
        app.select_optimiser_mode(OPTIMISER_BNB)
        assert app.L.optimiser_mode == OPTIMISER_BNB

        # 4. Placing a single cleared dispenser produces 0 fungi at end -> display_block_info must not ZeroDivisionError
        app.add_dispenser(2, 2, cleared=True)
        assert app.L.num_disps == 1
        reveals = []
        app._reveal_block_stats = lambda: reveals.append(True)
        app.display_block_info(2, 2)
        assert app.D.selected_block == (2, 2) and len(reveals) == 1
        # recalculating (a slider drag, a middle-click) refreshes the stats without scrolling the right pane to them
        relabelled = []
        app._block_rows[0][0].config = lambda **kwargs: relabelled.append(kwargs)
        app.recalculate_all()
        assert relabelled and len(reveals) == 1

        # 5. Warped toggle shows Warped notice without error
        app._warped_notice_hidden = False  # whatever the machine's saved preference says
        app.update_nylium_type(WARPED)
        assert app.L.nylium_type == WARPED
        app.warped_notice_frame.grid.assert_called()

        app.update_nylium_type(CRIMSON)
        app.warped_notice_frame.grid_remove.assert_called()
    finally:
        view["cleanup"]()


def test_main_menu_embeds_and_unmounts_playerless_core_tools(monkeypatch):
    """The real main menu (banner, menu bar swap) hosting the real tool."""
    _patch_headless_tk(monkeypatch)
    for name in ("Frame", "Label", "Menu", "Canvas"):
        monkeypatch.setattr(stemlight.tk, name, _make_widget_factory())
    root = _host()
    root.geometry.return_value = "720x540+50+50"
    root.winfo_x.return_value = root.winfo_y.return_value = 50

    menu_app = stemlight.MainMenuApp(root)
    pct_prog = next(p for p in menu_app.programs if p.label == "Playerless Core Tools")
    menu_app.open_embedded(pct_prog)
    assert menu_app.active_view is not None and menu_app.active_program is pct_prog
    menu_app.back_to_menu()
    assert menu_app.active_view is None and menu_app.active_program is None


def test_export_custom_heatmaps_non_square_grid(tmp_path):
    from src.model.vrm import export_custom_heatmaps
    import numpy as np

    out_xlsx = tmp_path / "heatmap_9x1.xlsx"
    res = export_custom_heatmaps(Dimensions(9, 1), np.ones((9, 1)) * 0.1, output_path=str(out_xlsx))
    assert res == 0
    assert out_xlsx.exists() and out_xlsx.stat().st_size > 0


def test_running_ui_state_locks_menus_slider_radios_and_exports(monkeypatch):
    _patch_headless_tk(monkeypatch)
    container = _make_widget_factory()()
    host = _host()

    asksave = MagicMock(return_value="")
    monkeypatch.setattr(pct_ui.filedialog, "asksaveasfilename", asksave)

    view = pct_ui.mount(container, host_window=host, embedded=True, on_back=lambda: None)
    app = view["app"]
    try:
        app._set_running_ui_state(True)
        assert app.wb_per_fungus_slider.cget("state") == pct_ui.tk.DISABLED
        assert app.bc_effic_slider.cget("state") == pct_ui.tk.DISABLED
        assert app.post_growth_slider.cget("state") == app.reset_ticks_slider.cget("state") == pct_ui.tk.DISABLED
        assert app.pause_button.cget("state") == pct_ui.tk.NORMAL
        app._config_menu.entryconfigure.assert_any_call("Foliage Model", state=pct_ui.tk.DISABLED)
        app._config_menu.entryconfigure.assert_any_call("Optimiser Mode", state=pct_ui.tk.DISABLED)
        app._file_menu.entryconfigure.assert_any_call("Import Layout...", state=pct_ui.tk.DISABLED)
        app._file_menu.entryconfigure.assert_any_call("Export Heatmap...", state=pct_ui.tk.DISABLED)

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
        orig_net = app.L.min_net_bm
        app._on_wb_slider_change("4.5")
        assert app.L.min_net_bm == orig_net
        app.export_heatmaps()
        asksave.assert_not_called()

        app._set_running_ui_state(False)
        assert app.wb_per_fungus_slider.cget("state") == pct_ui.tk.NORMAL
        assert app.bc_effic_slider.cget("state") == pct_ui.tk.NORMAL
        assert app.pause_button.cget("state") == pct_ui.tk.DISABLED
        app._config_menu.entryconfigure.assert_any_call("Foliage Model", state=pct_ui.tk.NORMAL)
        app._config_menu.entryconfigure.assert_any_call("Optimiser Mode", state=pct_ui.tk.NORMAL)
        app._file_menu.entryconfigure.assert_any_call("Import Layout...", state=pct_ui.tk.NORMAL)
        app._file_menu.entryconfigure.assert_any_call("Export Heatmap...", state=pct_ui.tk.NORMAL)
    finally:
        view["cleanup"]()


def test_display_block_info_uses_disp_bm_used_for_cleared_dispenser(monkeypatch):
    import numpy as np
    from src.core.data_classes import PlayerlessCoreOutput

    _patch_headless_tk(monkeypatch)
    container = _make_widget_factory()()
    host = _host()

    view = pct_ui.mount(container, host_window=host, embedded=True, on_back=lambda: None)
    app = view["app"]
    try:
        app.L.cycles = 3
        app.L.solver_type = SOLVER_LIGHT  # any model handles cleared dispensers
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
        assert stats["Bone Meal Used"] == app._fmt_bm(1.375)  # with its worth in wart blocks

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
        assert fallback_stats["Bone Meal Used"] == app._fmt_bm(3.0)
    finally:
        view["cleanup"]()


def test_bnb_with_light_solver_uses_kirkwood_for_viable_coords_and_status(monkeypatch):
    _patch_headless_tk(monkeypatch)
    container = _make_widget_factory()()
    host = _host()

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

    _patch_frontend(monkeypatch, "optimise_bnb", _fake_bnb)
    _patch_frontend(monkeypatch, "output_viable_coords", _fake_viable)
    monkeypatch.setattr(pct_ui.threading, "Thread", _SyncThread)
    _patch_frontend(monkeypatch, "show_custom_message", lambda **kw: None)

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


def test_print_viable_coords_counts_what_the_gallery_shows(monkeypatch, tmp_path):
    import math

    _patch_headless_tk(monkeypatch)
    container = _make_widget_factory()()
    host = _host()

    shown = []
    _patch_frontend(monkeypatch, "show_custom_message", lambda **kw: shown.append(kw["message"]))

    view = pct_ui.mount(container, host_window=host, embedded=True, on_back=lambda: None)
    app = view["app"]
    try:
        app.L.size = Dimensions(5, 6)
        app.L.num_disps = 9
        # the popup counts what the gallery shows: 3 layouts in 2 positions (the first two differ only in firing order),
        # not the optimiser's raw candidate count, and says nothing about trimmed permutations
        layouts = [{"coords": [(0, 0, 0), (1, 1, 0)]}, {"coords": [(1, 1, 0), (0, 0, 0)]}, {"coords": [(2, 2, 0), (2, 3, 0)]}]
        app.print_viable_coords(9, unique_layouts=layouts, optimal_fungi=1.0)
        assert shown and "found 3 optimal layouts in 2 positions" in shown[0] and "trimmed" not in shown[0]

        shown.clear()
        app.L.num_disps = 2
        app.print_viable_coords(0)
        assert shown and "0 alternate" not in shown[0].lower()
        assert "best layout found has been applied" in shown[0].lower()

        shown.clear()
        app.print_viable_coords(1)
        assert shown and "found 1 optimal layout" in shown[0].lower()

        # the alternate placements stay in memory; only the dialog's Save button writes them, where the user picks
        from src.optimiser.discovery import AltPlacements
        saves = []
        _patch_frontend(monkeypatch, "show_custom_message", lambda **kw: saves.append(kw))
        report = AltPlacements(2, "Number of alternate placements: 2\n")
        app._last_alt_placements_text = report.text
        app.print_viable_coords(report)
        out = tmp_path / "picked.txt"
        monkeypatch.setattr(pct_ui.filedialog, "asksaveasfilename", lambda **kw: str(out))
        monkeypatch.setattr(pct_ui.messagebox, "showinfo", lambda *a, **kw: None)
        assert not out.exists()
        saves[0]["open_command"]()
        assert out.read_text() == report.text
    finally:
        view["cleanup"]()


def test_import_and_export_layout_roundtrip(monkeypatch, tmp_path):
    _patch_headless_tk(monkeypatch)
    container = _make_widget_factory()()
    host = _host()

    yaml_path = tmp_path / "roundtrip.yaml"
    monkeypatch.setattr(pct_ui.filedialog, "asksaveasfilename", lambda **kw: str(yaml_path))
    monkeypatch.setattr(pct_ui.filedialog, "askopenfilename", lambda **kw: str(yaml_path))

    view = pct_ui.mount(container, host_window=host, embedded=True, on_back=lambda: None)
    app = view["app"]
    try:
        app.length_var.set("7")  # non-square: catches length/width swaps
        app.width_var.set("9")
        app._on_dimension_edit()
        app.add_dispenser(1, 2, cleared=True)
        app.set_cleared_or_blocked(2, 5)
        app._include_cleared = True
        app.export_layout()
        assert yaml_path.exists()

        app.reset_all()
        assert app.L.num_disps == 0
        app._include_cleared = False

        app.import_layout()
        assert app._include_cleared is True
        assert app.L.num_disps == 1
        assert (app.L.disp_coords[0].row, app.L.disp_coords[0].col) == (1, 2)
        assert app.L.disp_coords[0].cleared == CLEARED
        assert (app.L.size.length, app.L.size.width) == (7, 9)
        assert app.L.blocked_blocks == [(2, 5)]

        # a file from before the setting was saved still imports and leaves the checkbox alone
        old = "".join(ln for ln in yaml_path.read_text().splitlines(True) if "include_cleared" not in ln)
        yaml_path.write_text(old)
        app._include_cleared = False
        app.import_layout()
        assert app.L.num_disps == 1 and app._include_cleared is False
    finally:
        view["cleanup"]()


def test_pause_resume_toggle_and_progress_eta_text(monkeypatch):
    _patch_headless_tk(monkeypatch)
    container = _make_widget_factory()()
    host = _host()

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


def test_state_persistence_get_state_and_saved_state_roundtrip(monkeypatch):
    _patch_headless_tk(monkeypatch)
    container = _make_widget_factory()()
    host = _host()

    view1 = pct_ui.mount(container, host_window=host, embedded=True, on_back=lambda: None)
    app1 = view1["app"]
    try:
        app1.L.size = Dimensions(7, 9)
        app1.L.cycles = 4
        app1.rebuild_grid()
        app1.add_dispenser(1, 2, cleared=True)
        app1.add_dispenser(3, 4, cleared=False)
        app1.set_cleared_or_blocked(2, 5)  # asymmetric: catches row/col swaps
        app1.L.min_net_bm = 2.35
        app1._disable_bm_check = False
        app1.set_bce(0.85)
        app1.select_optimiser_mode(OPTIMISER_SA)
        app1.select_solver(SOLVER_LIGHT)
        app1.set_decimal_places(4)
        app1.update_nylium_type(WARPED)
        app1.set_rt(120)  # after the problem edits, which each recommend a run time
        app1._hide_warped_notice()
        app1.set_grid_zoom(1.4)

        saved = view1["get_state"]()
    finally:
        view1["cleanup"]()

    container2 = _make_widget_factory()()
    host2 = _host()
    view2 = pct_ui.mount(container2, host_window=host2, embedded=True, on_back=lambda: None, saved_state=saved)
    app2 = view2["app"]
    try:
        assert (app2.L.size.length, app2.L.size.width) == (7, 9)
        assert app2.L.cycles == 4
        assert app2.L.nylium_type == WARPED
        assert app2.L.num_disps == 2
        assert [(d.row, d.col, d.cleared) for d in app2.L.disp_coords] == [(1, 2, CLEARED), (3, 4, pct_ui.UNCLEARED)]
        assert app2.L.blocked_blocks == [(2, 5)]
        assert app2.L.min_net_bm == pytest.approx(2.35)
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


def test_unique_layouts_gallery_2500_layouts_paginated_composite(monkeypatch):
    _patch_headless_tk(monkeypatch)
    container = _make_widget_factory()()
    host = _host()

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


def test_gallery_header_describes_the_results_not_the_current_grid(monkeypatch):
    _patch_headless_tk(monkeypatch)
    container = _make_widget_factory()()
    view = pct_ui.mount(container, host_window=_host(), embedded=True, on_back=lambda: None)
    app = view["app"]
    try:
        app.L.size = Dimensions(5, 5)
        app.L.cycles = 2
        app._record_last_optimal_layouts([(3.0, 1.0, [[0, 0, pct_ui.UNCLEARED], [1, 2, pct_ui.UNCLEARED]])], 3.0)
        app.L.cycles = 9
        app.L.num_disps = 7
        header = app.reopen_last_optimal_layouts()._hdr_sub_lbl.cget("text")
        assert "2 dispensers" in header and "2 cycles" in header and "9 cycles" not in header
        # a snapshot saved before cycles were recorded falls back to the current value
        del app._last_optimal_snapshot["cycles"]
        app._optimal_gallery_win = None
        assert "9 cycles" in app.reopen_last_optimal_layouts()._hdr_sub_lbl.cget("text")
    finally:
        view["cleanup"]()


def test_invalid_layout_import_keeps_the_current_layout(monkeypatch):
    _patch_headless_tk(monkeypatch)
    container = _make_widget_factory()()
    view = pct_ui.mount(container, host_window=_host(), embedded=True, on_back=lambda: None)
    app = view["app"]
    try:
        app.add_dispenser(1, 2, cleared=False)
        app.progress_pct_var.set(100.0)  # as after a finished search
        app.progress_text_var.set("BnB complete")
        bad = PlayerlessCore.from_dict({**app.L.to_payload(), "nylium_type": "purple"})
        with pytest.raises(ValueError, match="nylium"):
            app._apply_imported_layout(bad, "bad.yaml")
        assert app.L.nylium_type in (WARPED, CRIMSON) and app.L.num_disps == 1
        assert (app.progress_pct_var.get(), app.progress_text_var.get()) == (100.0, "BnB complete")
        app.recalculate_all()

        dup = PlayerlessCore.from_dict({**app.L.to_payload(), "disp_coords": [
            {"row": 1, "col": 2, "timestamp": 1, "cleared": 0}, {"row": 1, "col": 2, "timestamp": 2, "cleared": 0},
            {"row": 40, "col": 40, "timestamp": 3, "cleared": 0}]})
        app._apply_imported_layout(dup, "dup.yaml")
        assert app.L.num_disps == 1 and "outside the grid" in app.progress_text_var.get()
        assert app.progress_pct_var.get() == 0.0
        app.progress_pct_var.set(100.0)
        app.reset_grid()
        assert (app.progress_pct_var.get(), app.progress_text_var.get()) == (0.0, "Ready.")

        # a percentage and empty values, as a hand-edited file might have
        odd = PlayerlessCore.from_dict({**app.L.to_payload(), "blast_chamber_effic": 85, "reset_ticks": None,
                                        "overhead_occluded_layers": None})
        app._apply_imported_layout(odd, "odd.yaml")
        assert (app.L.blast_chamber_effic, app.L.reset_ticks, app.L.overhead_occluded_layers) == (1.0, 0, 0)

        app._include_cleared, app._last_bm_cap = True, 5.5
        app.reset_all()
        assert (app._include_cleared, app._last_bm_cap) == (False, 1.0)
    finally:
        view["cleanup"]()


def test_compute_custom_heatmap_grids_matches_reference():
    import itertools
    import numpy as np
    from src.core.constants import BLOCK_TYPES, NT_MAX_HT, NT_MAX_RAD, NT_MAX_WD
    from src.model.vrm import get_cell_value
    from src.model.heatmaps import compute_custom_heatmap_grids

    # fungi grow in no fixed order, so the grids are the average over every growth order
    grid = np.array([[0.2, 0.0, 0.9], [0.05, 0.6, 0.3]])
    fast = compute_custom_heatmap_grids(2, 3, grid, cleared_cells=[(1, 1)], overhead_occluded_layers=1)
    assert fast.shape == (len(BLOCK_TYPES) + 1, 2 + 2 * NT_MAX_RAD, 3 + 2 * NT_MAX_RAD, NT_MAX_HT)

    kernel = np.zeros((len(BLOCK_TYPES), NT_MAX_WD, NT_MAX_WD, NT_MAX_HT))
    for b, y, z, x in itertools.product(range(len(BLOCK_TYPES)), range(NT_MAX_HT), range(NT_MAX_WD), range(NT_MAX_WD)):
        kernel[b, x, z, y] = get_cell_value(b, NT_MAX_HT - 1 - y, x + NT_MAX_WD * z)
    orders = list(itertools.permutations([(r, c) for r in range(2) for c in range(3) if grid[r, c]]))
    ref = np.zeros_like(fast)
    for order in orders:
        occ = np.zeros(fast.shape[1:])
        occ[NT_MAX_RAD:NT_MAX_RAD + 2, NT_MAX_RAD:NT_MAX_RAD + 3, 1] = 1.0  # growth dispensers overhead
        occ[NT_MAX_RAD + 1, NT_MAX_RAD + 1, 1] = 1.0  # clearing piston
        for nx, nz in order:
            win = (slice(nx, nx + NT_MAX_WD), slice(nz, nz + NT_MAX_WD))
            gen = grid[nx, nz] * (1.0 - occ[win])[None] * kernel  # only earlier fungi block this one
            ref[(slice(0, 3),) + win] += gen / len(orders)
            ref[(3,) + win] += gen.sum(axis=0) / len(orders)
            occ[win] += gen.sum(axis=0)

    assert np.max(np.abs(fast - ref)) < 1e-12
    empty = compute_custom_heatmap_grids(4, 3, np.zeros((4, 3)))
    assert float(np.sum(empty)) == 0.0

    # one certain fungus on its own gives exactly the heatmap's stems, shroomlights and wart blocks
    from src.model.heatmaps import _HEATMAP_KERNEL_XZY
    single = compute_custom_heatmap_grids(1, 1, np.array([[1.0]]))
    for b in range(len(BLOCK_TYPES)):
        assert abs(float(single[b].sum()) - float(_HEATMAP_KERNEL_XZY[b].sum())) < 1e-12


def test_heatmap_preview_figures_all_modes_and_empty_grid(tmp_path):
    import numpy as np
    from src.core.constants import CLEARED, CRIMSON, SOLVER_EXACT, SOLVER_KIRKWOOD, UNCLEARED, WARPED
    from src.ui.playerless.heatmap_preview import (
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


def test_single_active_optimisation_blocks_second_window(monkeypatch):
    import threading
    from src.optimiser.manager import get_optimiser_manager, reset_optimiser_manager

    _patch_headless_tk(monkeypatch)
    reset_optimiser_manager()

    gate = threading.Event()
    calls = []

    def _slow_bnb(layout, progress_callback=None, cancel_event=None, pause_event=None, include_cleared=False):
        calls.append(1)
        gate.wait(timeout=2.0)
        return [Dispenser(0, 0, 0.0, 0)], 1.0, 10

    info_dialogs = []
    _patch_frontend(monkeypatch, "optimise_bnb", _slow_bnb)
    _patch_frontend(monkeypatch, "output_viable_coords", lambda *a, **kw: None)
    monkeypatch.setattr(pct_ui.messagebox, "showinfo", lambda title, msg, **kw: info_dialogs.append((title, msg)))

    c1, h1 = _make_widget_factory()(), _host()
    c2, h2 = _make_widget_factory()(), _host()

    v1 = pct_ui.mount(c1, host_window=h1, embedded=True, on_back=lambda: None)
    v2 = pct_ui.mount(c2, host_window=h2, embedded=False, on_back=None)
    try:
        app1, app2 = v1["app"], v2["app"]
        # a search that Exact Tracking could never score is refused with the reason
        full = PlayerlessCore.from_dict({**app1.L.to_payload(), "size": {"length": 6, "width": 6}, "num_disps": 30,
                                         "solver_type": SOLVER_EXACT, "optimiser_mode": OPTIMISER_SA, "disp_coords": [
            {"row": i // 6, "col": i % 6, "timestamp": i, "cleared": 0} for i in range(30)]})
        app1._apply_imported_layout(full, "full.yaml")
        app1.optimise()
        assert not get_optimiser_manager().is_running()
        assert "this many overlapping dispensers" in info_dialogs.pop()[1]
        app1.reset_all()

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
    from src.optimiser.manager import get_optimiser_manager, reset_optimiser_manager

    _patch_headless_tk(monkeypatch)
    reset_optimiser_manager()

    # Reuse the fake tk factory pattern for stemlight headless testing
    fake_tk = pct_ui.tk
    monkeypatch.setattr(stemlight, "tk", fake_tk)
    monkeypatch.setattr(stemlight, "ttk", pct_ui.ttk)
    monkeypatch.setattr(stemlight, "set_title_and_icon", MagicMock())
    monkeypatch.setattr(stemlight, "swap_window_menu", lambda _r, new_m, prev_menu=None: new_m)
    monkeypatch.setattr(stemlight, "load_cropped_banner", lambda _p: None)
    monkeypatch.setattr(stemlight, "_create_menu_bar", lambda _r: MagicMock())
    _patch_frontend(monkeypatch, "show_custom_message", lambda **kw: None)
    _patch_frontend(monkeypatch, "output_viable_coords", lambda *a, **kw: 1)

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

    _patch_frontend(monkeypatch, "optimise_bnb", _controlled_bnb)

    root = _host()
    menu = stemlight.MainMenuApp(root)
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


def test_selections_are_independent_and_warped_locks_the_model_to_light():
    """Picking one dropdown never changes the other, even if its labels are in an unknown language."""
    app = MagicMock()
    combo = MagicMock()
    combo.current.return_value = 2
    order = pct_ui._OPTIMISER_KEY_ORDER
    assert pct_ui.PlayerlessCoreToolsApp._picked_key(combo, order, {}, "Fuerza bruta", "bnb") == order[2]
    combo.current.return_value = -1
    assert pct_ui.PlayerlessCoreToolsApp._picked_key(combo, order, {}, "???", "sa") == "sa"

    app.L.nylium_type = WARPED
    app.L.solver_type = "exact"
    assert pct_ui.PlayerlessCoreToolsApp._effective_solver(app) == "light"
    app._is_optimising = False
    pct_ui.PlayerlessCoreToolsApp.select_solver(app, "kirkwood")
    assert app.L.solver_type == "exact"  # a locked dropdown ignores picks


def test_warped_switches_the_model_and_optimiser_and_they_stay(monkeypatch):
    _patch_headless_tk(monkeypatch)
    host = _host()
    view = pct_ui.mount(_make_widget_factory()(), host_window=host, embedded=True, on_back=lambda: None,
                        saved_state={"nylium_type": WARPED, "solver_type": SOLVER_KIRKWOOD})
    app = view["app"]
    try:
        assert app.L.solver_type == SOLVER_LIGHT  # restored Warped state
        app.update_nylium_type(CRIMSON)
        app.select_solver(SOLVER_KIRKWOOD)
        app.select_optimiser_mode("bnb")
        app.update_nylium_type(WARPED)
        app.update_nylium_type(CRIMSON)
        assert (app.L.solver_type, app.L.optimiser_mode) == (SOLVER_LIGHT, "sa")
    finally:
        view["cleanup"]()


def test_recommended_run_time_and_estimate_cap():
    from src.optimiser.estimates import recommended_anneal_seconds as rec

    small = rec(4, 25, 1, False, False)
    big = rec(30, 121, 2, False, False)
    assert 1 <= small < big
    assert big >= 60 and big % 60 == 0
    assert rec(14, 81, 3, False, True) > rec(14, 81, 3, False, False)
    # dearer foliage models get longer
    assert rec(8, 49, 2, False, False, "light") < rec(8, 49, 2, False, False, "kirkwood") < rec(8, 49, 2, False, False, "exact")
    assert rec(400, 400, 5, True, True) % 3600 == 0

    # the suggestion is always rounded up to the next whole second, minute or hour
    import src.optimiser.estimates as est
    factor = est.ANNEAL_STEP_FACTOR.get("light", 2.0)
    real = est._rule_of_thumb_eval_seconds
    try:
        for seconds, expected in ((132, 180), (60.5, 120), (12.2, 13), (3601, 7200), (7200, 7200)):
            est._rule_of_thumb_eval_seconds = lambda *args, _s=seconds: (_s / 30 - 3e-5) / factor
            assert rec(1, 1, 1, False, False, "light") == expected, seconds
    finally:
        est._rule_of_thumb_eval_seconds = real

    # time estimates stop counting at 50 hours
    from src.optimiser.estimates import _format_eval_duration
    from src.optimiser.manager import format_eta

    assert _format_eval_duration(49 * 3600) == "~49.0 hr"
    assert _format_eval_duration(50 * 3600) == "≥ 50 hours (too long!!)"
    assert _format_eval_duration(1e18) == "≥ 50 hours (too long!!)"
    assert format_eta(1e12) == "≥ 50 hours left (too long!!)"


def test_model_options_reach_the_search_core_and_survive_a_reopen(monkeypatch):
    _patch_headless_tk(monkeypatch)
    _patch_frontend(monkeypatch, "messagebox", MagicMock())
    seen = []
    done = threading.Event()

    def _fake_sa(L, **_kw):
        seen.append(L)
        done.set()
        return [], 0.0, 0

    _patch_frontend(monkeypatch, "start_optimisation", _fake_sa)
    view = pct_ui.mount(_make_widget_factory()(), host_window=_host(), embedded=True, on_back=lambda: None)
    app = view["app"]
    try:
        app.add_dispenser(1, 1)
        app.L.post_growth_cycles, app.L.reset_ticks = 3, 12
        app.L.wart_occlusion, app.L.root_popping, app.L.overhead_occluded_layers = True, True, 2
        app.L.optimiser_mode = OPTIMISER_BNB
        app.cycles_var.set("3")
        app._on_cycles_edit()
        assert app._effective_optimiser() == OPTIMISER_BNB  # Branch-and-Bound takes the y+1 options too
        app.L.optimiser_mode = OPTIMISER_SA  # annealing is what this fake sees
        app.optimise()
        assert done.wait(10)
        core = seen[0]
        assert (core.post_growth_cycles, core.reset_ticks, core.wart_occlusion, core.root_popping,
                core.overhead_occluded_layers) == (3, 12, True, True, 2)
        saved = view["get_state"]()
    finally:
        view["cleanup"]()

    view2 = pct_ui.mount(_make_widget_factory()(), host_window=_host(), embedded=True, on_back=lambda: None,
                         saved_state=saved)
    try:
        L = view2["app"].L
        assert (L.post_growth_cycles, L.reset_ticks, L.wart_occlusion, L.root_popping,
                L.overhead_occluded_layers) == (3, 12, True, True, 2)
    finally:
        view2["cleanup"]()


def test_brute_force_runs_with_blocked_blocks_without_the_bnb_warning(monkeypatch):
    _patch_headless_tk(monkeypatch)
    dialogs = MagicMock()
    _patch_frontend(monkeypatch, "messagebox", dialogs)
    _patch_frontend(monkeypatch, "optimise_bnb", lambda L, **_kw: ([], 0.0, 0))
    host = _host()
    view = pct_ui.mount(_make_widget_factory()(), host_window=host, embedded=True, on_back=lambda: None)
    app = view["app"]
    try:
        app.add_dispenser(1, 1)
        app.set_cleared_or_blocked(2, 2)
        app.select_optimiser_mode("brute")
        app.optimise()
        dialogs.askyesno.assert_not_called()
    finally:
        view["cleanup"]()


def test_where_cleared_and_branch_and_bound_are_unavailable():
    cls = pct_ui.PlayerlessCoreToolsApp
    app = MagicMock()
    app._include_cleared = True
    app._normalize_optimiser = lambda mode: mode
    app._effective_optimiser = lambda: cls._effective_optimiser(app)
    app._cleared_reasons = lambda: cls._cleared_reasons(app)
    app._cleared_unavailable = lambda: cls._cleared_unavailable(app)
    app._search_cleared = lambda: cls._search_cleared(app)
    app._optimiser_unavailable = lambda mode: cls._optimiser_unavailable(app, mode)
    app.L.wart_occlusion = app.L.root_popping = False
    app.L.post_growth_cycles = None
    app.L.no_clear_blocks = []
    for nylium, mode, solver, cycles, optimiser, reasons in (
        (CRIMSON, "bnb", "light", 2, "bnb", 0),
        (CRIMSON, "bnb", "exact", 2, "bnb", 0),
        (CRIMSON, "bnb", "exact", 1, "bnb", 1),
        (CRIMSON, "brute", "kirkwood", 2, "brute", 0),
        (CRIMSON, "brute", "exact", 2, "brute", 0),
        (CRIMSON, "brute", "light", 1, "brute", 1),
        (CRIMSON, "brute", "light", 2, "brute", 0),
        (CRIMSON, "sa", "light", 2, "sa", 0),
        (CRIMSON, "sa", "kirkwood", 2, "sa", 0),
        (WARPED, "bnb", "light", 2, "sa", 0),
    ):
        app.L.nylium_type, app.L.optimiser_mode, app.L.cycles = nylium, mode, cycles
        app._effective_solver = lambda: solver
        assert cls._effective_optimiser(app) == optimiser
        assert len(cls._cleared_reasons(app)) == reasons
        assert cls._search_cleared(app) is (reasons == 0)
    assert app._include_cleared is True  # the choice is kept for where it does apply
    # blocks marked as unable to be cleared: every optimiser honours them, so none steps aside
    app.L.nylium_type, app.L.cycles, app.L.no_clear_blocks = CRIMSON, 2, [(1, 1)]
    for mode, effective in (("bnb", "bnb"), ("brute", "brute"), ("sa", "sa")):
        app.L.optimiser_mode = mode
        assert cls._effective_optimiser(app) == effective
    app.L.cycles = 1  # no cleared dispensers to avoid
    app.L.optimiser_mode = "bnb"
    assert cls._effective_optimiser(app) == "bnb"
    app.L.cycles, app.L.no_clear_blocks = 2, []
    # the y+1 options and post-round growth rule out neither Branch-and-Bound nor Brute Force
    for opts in ({"root_popping": True}, {"wart_occlusion": True}, {"post_growth_cycles": 1}):
        app.L.wart_occlusion, app.L.root_popping, app.L.post_growth_cycles = False, False, None
        for key, value in opts.items():
            setattr(app.L, key, value)
        for mode in ("bnb", "brute"):
            app.L.optimiser_mode = mode
            assert cls._effective_optimiser(app) == mode


def test_which_layouts_each_foliage_model_can_calculate():
    from src.optimiser.estimates import unsupported_model_reason

    cleared, plain, blocked = [Dispenser(0, 0, 0, CLEARED)], [Dispenser(0, 0, 0, 0)], [(1, 1)]
    for solver, disps, blocks, supported in (
        (SOLVER_LIGHT, cleared, blocked, True),
        (SOLVER_KIRKWOOD, plain, [], True),
        (SOLVER_KIRKWOOD, plain, blocked, True),
        (SOLVER_KIRKWOOD, cleared, [], True),
        (SOLVER_EXACT, plain, blocked, True),
        (SOLVER_EXACT, plain, [], True),
        (SOLVER_EXACT, cleared, [], True),
    ):
        assert (unsupported_model_reason(5, 5, CRIMSON, solver, disps, blocks) == "") is supported
        assert unsupported_model_reason(5, 5, WARPED, solver, disps, blocks) == ""


def test_exported_schematic_has_dispensers_signs_concrete_and_pistons(tmp_path):
    from litemapy import Schematic
    from src.core.constants import CLEARED, UNCLEARED
    from src.core.data_classes import Dimensions, Dispenser, PlayerlessCore
    from src.model.schematic_export import save_core_schematic

    # two neighbouring dispensers (the second has no room for a sign to its north) and a blocked block
    core = PlayerlessCore(
        num_disps=2, disp_coords=[Dispenser(0, 0, 1, UNCLEARED), Dispenser(0, 1, 2, CLEARED)],
        size=Dimensions(3, 3), nylium_type=CRIMSON, cycles=2, blocked_blocks=[(2, 2)],
        wb_per_fungus=120.0, blast_chamber_effic=1.0, run_time=1, additional_property=False,
    )
    path = tmp_path / "core.litematic"
    save_core_schematic(core, str(path))
    schematic = Schematic.load(str(path))
    region = next(iter(schematic.regions.values()))
    # stamped with the current version, so the NBT must already be in that format (nothing upgrades it)
    assert (int(schematic.mc_version), int(schematic.lm_version), int(schematic.lm_subversion)) == (5023, 7, 1)
    number_sign = next(t.data for t in region.tile_entities if str(t.data["id"]) == "minecraft:hanging_sign")
    assert [str(line) for line in number_sign["front_text"]["messages"]] == ["", "2", "", ""]

    # the cleared dispenser is on the edge, so everything sits one along to fit its growth dispenser
    assert region[1, 1, 1].id == region[1, 1, 2].id == "minecraft:dispenser"
    assert region[1, 2, 1].id == "minecraft:crimson_nylium"
    assert (region[3, 2, 3].id, region[3, 3, 3].id) == ("minecraft:crimson_nylium", "minecraft:white_stained_glass")
    assert region[0, 3, 2].id == "minecraft:dispenser" and region[0, 3, 2]["facing"] == "east"
    assert region[1, 3, 2].id == "minecraft:air"  # the cleared dispenser's piston is a block further up
    assert region[1, 4, 2].id == "minecraft:piston" and region[1, 4, 2]["facing"] == "down"
    assert region[2, 2, 0].id == region[1, 2, 0].id == "minecraft:dark_oak_wall_sign"  # the stats
    assert region[1, 1, 0].id == "minecraft:dark_oak_wall_sign"
    assert region[1, 0, 2].id == "minecraft:dark_oak_hanging_sign"
    assert len(region.tile_entities) == 7  # bone meal and number per dispenser, the grower, two stat signs
    stacks = [t.data["Items"] for t in region.tile_entities if "Items" in t.data]
    assert [[int(i["count"]) for i in items] for items in stacks] == [[64] * 9] * 3

    # Warped counts the fungi a growth dispenser grows there too, so it gets one as well
    core.nylium_type = WARPED
    save_core_schematic(core, str(path))
    region = next(iter(Schematic.load(str(path)).regions.values()))
    assert region[0, 3, 2].id == "minecraft:dispenser"


def test_a_run_time_the_user_picked_is_kept_and_the_recommendation_shown(monkeypatch):
    _patch_headless_tk(monkeypatch)
    view = pct_ui.mount(_make_widget_factory()(), host_window=_host(), embedded=True, on_back=lambda: None)
    app = view["app"]
    try:
        app.select_optimiser_mode("sa")
        app.add_dispenser(1, 1)
        app.recalculate_all()
        assert app.run_time_note_var.get().endswith("(recommended).")
        app._on_rt_slider_change("40")  # the user dragging the slider
        app.add_dispenser(3, 3)
        app.recalculate_all()
        assert app.L.run_time == 40
        assert "(recommended: " in app.run_time_note_var.get()
    finally:
        view["cleanup"]()



def test_min_net_bm_entry_slider_state_and_yaml_roundtrip(monkeypatch):
    _patch_headless_tk(monkeypatch)
    container = _make_widget_factory()()
    host = _host()
    view = pct_ui.mount(container, host_window=host, embedded=True, on_back=lambda: None)
    app = view["app"]
    try:
        # the minimum starts switched off, and opens at the default value when it is switched on
        assert app.L.min_net_bm is None and app._disable_bm_check and app.wb_readout_var.get() == "Off"
        app.disable_bm_check_var.set(False)
        app._on_disable_bm_check_toggle()
        assert app.L.min_net_bm == pytest.approx(pct_ui.constants.NET_BM_DEFAULT)
        assert app.wb_readout_var.get() == "1.00"

        # typed values are kept as typed, negative or past the slider's ends
        for typed, expected in (("-2", -2.0), ("30", 30.0), ("2.345", 2.35), ("0", 0.0)):
            app.wb_readout_var.set(typed)
            app._commit_wb_entry()
            assert app.L.min_net_bm == pytest.approx(expected) and not app._disable_bm_check
        # ... and 'Off' removes the minimum, keeping the last one for the checkbox to bring back
        app.wb_readout_var.set("2.5")
        app._commit_wb_entry()
        app.wb_readout_var.set("Off")
        app._commit_wb_entry()
        assert app.L.min_net_bm is None and app._disable_bm_check and app.disable_bm_check_var.get()
        app.disable_bm_check_var.set(False)
        app._on_disable_bm_check_toggle()
        assert app.L.min_net_bm is not None and not app._disable_bm_check
        # a typo changes nothing
        before = app.L.min_net_bm
        app.wb_readout_var.set("abc")
        app._commit_wb_entry()
        assert app.L.min_net_bm == before
        # double-click resets to the default
        app._reset_wb_slider()
        assert app.L.min_net_bm == pytest.approx(pct_ui.constants.NET_BM_DEFAULT)

        # "Off" is shown and read in the app's language
        with monkeypatch.context() as german:
            german.setattr(i18n, "_language", "de")
            app.wb_readout_var.set("aus")
            app._commit_wb_entry()
            assert app.L.min_net_bm is None and app.wb_readout_var.get() == "Aus"
        app._reset_wb_slider()

        # a value typed past the slider's end survives switching the minimum off and on again
        app.wb_readout_var.set("30")
        app._commit_wb_entry()
        app.wb_per_fungus_slider.get.return_value = pct_ui.constants.NET_BM_SLIDER_MAX  # a real Scale clamps
        for off in (True, False):
            app.disable_bm_check_var.set(off)
            app._on_disable_bm_check_toggle()
        assert app.L.min_net_bm == pytest.approx(30.0)

        saved_values = []
        for value in (-4.25, 31.0, None):
            app.L.min_net_bm = value
            app._disable_bm_check = value is None
            saved_values.append((value, view["get_state"]()))
    finally:
        view["cleanup"]()

    for value, saved in saved_values:
        assert saved["min_net_bm"] == value
        view2 = pct_ui.mount(_make_widget_factory()(), host_window=_host(), embedded=True, on_back=lambda: None,
                             saved_state=saved)
        try:
            app2 = view2["app"]
            assert app2.L.min_net_bm == value
            assert app2._disable_bm_check == (value is None)
            assert app2.wb_readout_var.get() == ("Off" if value is None else f"{value:.2f}")
            # exported / imported layout files carry it too
            loaded = PlayerlessCore.from_yaml_str(app2.L.to_yaml_str())
            assert loaded.min_net_bm == value
        finally:
            view2["cleanup"]()


def test_default_blast_chamber_is_100_whatever_the_size_until_the_user_sets_it(monkeypatch):
    _patch_headless_tk(monkeypatch)
    view = pct_ui.mount(_make_widget_factory()(), host_window=_host(), embedded=True, on_back=lambda: None)
    app = view["app"]
    try:
        app.recalculate_all()
        assert app.L.blast_chamber_effic == pytest.approx(1.0) and not app._bce_manual  # 5x5
        for (length, width), expected in (((2, 7), 1.0), ((9, 1), 1.0), ((2, 2), 1.0), ((3, 3), 1.0), ((4, 8), 1.0)):
            app.L.size = Dimensions(length, width)
            app.rebuild_grid()
            app.recalculate_all()
            assert app.L.blast_chamber_effic == pytest.approx(expected), (length, width)
            assert app.bc_effic_label_var.get() == f"{int(expected * 100)}%"
        assert not app._bce_manual

        # once set by hand (slider, typed or set_bce) it is left alone, whatever the size
        app.set_bce(0.9)
        assert app._bce_manual
        app.L.size = Dimensions(2, 2)
        app.rebuild_grid()
        app.recalculate_all()
        assert app.L.blast_chamber_effic == pytest.approx(0.9)
        saved = view["get_state"]()
        assert saved["bc_effic_manual"] is True

        # a reset starts following the size again
        app.reset_all()
        assert not app._bce_manual and app.L.blast_chamber_effic == pytest.approx(1.0)
        # typing a value counts as touching it, even the default one
        app.bc_effic_label_var.set("100")
        app._commit_bc_entry()
        assert app._bce_manual
    finally:
        view["cleanup"]()

    # the choice is remembered with the saved state, as is leaving it alone
    for manual, effic, expected in ((True, 0.9, 0.9), (False, 0.65, 1.0)):
        state = dict(saved, blast_chamber_effic=effic, bc_effic_manual=manual, size=(2, 6))
        view2 = pct_ui.mount(_make_widget_factory()(), host_window=_host(), embedded=True, on_back=lambda: None,
                             saved_state=state)
        try:
            view2["app"].recalculate_all()
            assert view2["app"].L.blast_chamber_effic == pytest.approx(expected)
        finally:
            view2["cleanup"]()


def test_net_zero_line_sits_halfway_along_the_net_bone_meal_slider(monkeypatch):
    _patch_headless_tk(monkeypatch)
    view = pct_ui.mount(_make_widget_factory()(), host_window=_host(), embedded=True, on_back=lambda: None)
    app = view["app"]
    try:
        app.wb_per_fungus_slider.winfo_width.return_value = 218
        app._place_net_zero_bar()
        kwargs = app.net_zero_bar.place.call_args.kwargs
        # 0 is halfway from -10 to 10, within the 1 px border and the 18 px thumb
        assert kwargs["x"] == round(1 + 9 + 0.5 * (218 - 2 - 18))
        assert kwargs["relheight"] == 1.0 and kwargs["width"] == 1
    finally:
        view["cleanup"]()


def test_show_results_with_full_realism_changes_only_the_shown_numbers(monkeypatch):
    from src.model.foliage import calculate_fungus_distribution
    _patch_headless_tk(monkeypatch)
    _patch_frontend(monkeypatch, "messagebox", MagicMock())
    saved_prefs = {}
    view = pct_ui.mount(_make_widget_factory()(), host_window=_host(), embedded=True, on_back=lambda: None)
    app = view["app"]
    app._save_pref = lambda key, value: saved_prefs.__setitem__(key, value)
    try:
        for r, c in ((1, 1), (1, 3), (3, 2)):
            app.add_dispenser(r, c)
        app.L.cycles = 3
        app.L.wart_occlusion = app.L.root_popping = False
        app.full_realism_results_var.set(False)  # it starts on
        app._toggle_full_realism_results()
        saved_prefs.clear()
        plain = calculate_fungus_distribution(app.L).total_des_fungi
        full = calculate_fungus_distribution(
            PlayerlessCore(**{**app.L.__dict__, "wart_occlusion": True, "root_popping": True})).total_des_fungi
        assert abs(plain - full) > 1e-9  # the options really change this layout
        state_before = view["get_state"]()

        assert app._display_layout() is app.L  # off: shown as set
        app.full_realism_results_var.set(True)
        app._toggle_full_realism_results()
        assert saved_prefs == {"results_full_realism": True}
        shown = app._display_layout()
        assert shown is not app.L and shown.wart_occlusion and shown.root_popping
        assert abs(app._last_dist_data.total_des_fungi - full) < 1e-9
        assert (app.L.wart_occlusion, app.L.root_popping) == (False, False)  # the layout itself is untouched
        assert view["get_state"]() == state_before  # nothing about it reaches a saved layout

        app.L.wart_occlusion = app.L.root_popping = True  # both already on: nothing to add
        assert app._display_layout() is app.L
    finally:
        view["cleanup"]()



def test_menu_tooltips_show_and_hide_on_a_real_menu():
    import sys
    import tkinter
    if sys.platform.startswith("win"):
        pytest.skip("Menu.post() runs a modal loop on Windows; the hover tips are checked by hand there")
    from src.ui.common.helpers import add_menu_tooltips
    try:
        root = tkinter.Tk()
    except tkinter.TclError:
        pytest.skip("no display")
    try:
        menu = tkinter.Menu(root, tearoff=0)
        menu.add_command(label="Alpha")
        menu.add_separator()
        helper = add_menu_tooltips(menu, {"Alpha": "Some tip"})
        root.update()
        menu.post(100, 100)
        root.update()
        menu.activate(0)
        helper._on_event()
        helper._show()
        assert helper.tip_window is not None
        menu.activate(1)
        helper._on_event()
        assert helper.tip_window is None

        # the app's own dark popup draws the entries itself
        from src.ui.common.helpers import ClickMenuBar
        menu.unpost()
        popup = ClickMenuBar(root)._render_popup_menu(menu, 100, 100)
        root.update()
        row = next(w for w in popup.winfo_children()[0].winfo_children() if w.winfo_children())
        label = row.winfo_children()[1]
        label.event_generate("<Enter>")
        root.after(700, root.quit)
        root.mainloop()
        tip = next(w for w in label.winfo_children() if w.winfo_class() == "Toplevel")
        assert tip.winfo_children()[0].cget("text") == "Some tip"
    finally:
        root.destroy()


def test_no_clear_brush_is_hidden_until_the_v1_1_features_are_on(monkeypatch):
    from src.core import constants
    from src.ui.playerless import v110
    cls = pct_ui.PlayerlessCoreToolsApp
    monkeypatch.setattr(constants, "FEATURES_V1_1", False)
    assert "No-clear" not in cls._advanced_features_text()
    assert "Alt+click" not in v110.LEGEND_TOOLTIP
    app = MagicMock()
    app._features_on = lambda: False
    app._is_optimising = False
    app.L.size.length = app.L.size.width = 5
    app.L.no_clear_blocks = []
    assert cls.set_no_clear_block(app, 1, 1, True) is False and app.L.no_clear_blocks == []
    app.no_clear_brush_var.get.return_value = True
    assert cls._no_clear_brush_on(app) is False
    monkeypatch.setattr(constants, "FEATURES_V1_1", True)
    assert "No-clear brush" in cls._advanced_features_text()
