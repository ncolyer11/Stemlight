import src.ui.common.helpers as _helpers_mod
import tkinter as tk
from src.core import constants as _constants
from src.core.constants import (
    OPTIMISER_DISPLAY_NAMES,
    SOLVER_DISPLAY_NAMES,
)
from src import i18n as _i18n
from src.core import settings as _settings_mod
from src.ui.common import colours
from .constants import (
    CARD_BG,
    _OPTIMISER_KEY_ORDER,
    _SOLVER_KEY_ORDER,
)


class MenuMixin:
    def _build_menu(self):
        menu_font = self._scaled_font("Segoe UI", 10)
        click_menu_cls = getattr(_helpers_mod, "ClickMenuBar", None)
        toolbar = None
        used_click_menu = False
        if callable(click_menu_cls):
            try:
                toolbar = click_menu_cls(
                    self.host_window,
                    bg=CARD_BG,
                    fg=colours.fg,
                    active_bg=colours.bg_widget,
                )
                used_click_menu = True
            except TypeError:
                try:
                    toolbar = click_menu_cls(self.host_window)
                    used_click_menu = True
                except Exception:
                    toolbar = None
            except Exception:
                toolbar = None
        if toolbar is None:
            toolbar = tk.Menu(self.host_window)

        menu_master = self.host_window if used_click_menu else toolbar
        file_menu = tk.Menu(menu_master, tearoff=0, font=menu_font)
        toolbar.add_cascade(label="File", menu=file_menu)
        if self.on_back is not None:
            file_menu.add_command(label="Back to Main Menu", accelerator="Alt+Left", command=self.on_back)
            file_menu.add_separator()
        file_menu.add_command(label="Import Layout...", command=self.import_layout)
        file_menu.add_command(label="Export Layout...", command=self.export_layout)
        file_menu.add_command(label="Export Schematic...", command=self.export_schematic)
        file_menu.add_command(label="Preview Heatmap...", command=self.preview_heatmap)
        file_menu.add_command(label="Export Custom Heatmaps...", command=self.export_heatmaps)
        # --- v1.1.0 testing switch: delete this block and _toggle_features_v1_1 before release ---
        _constants.FEATURES_V1_1 = bool(self._get_pref("features_v1_1", False))
        self.features_v1_1_var = tk.BooleanVar(value=_constants.FEATURES_V1_1)
        file_menu.add_separator()
        file_menu.add_checkbutton(label="Enable v1.1.0 Features (testing)", variable=self.features_v1_1_var,
                                  command=self._toggle_features_v1_1)
        # --- end of testing switch ---
        file_menu.add_separator()
        file_menu.add_command(
            label="Exit" if self.embedded else "Close Window",
            command=self._handle_file_exit,
        )

        config_menu = tk.Menu(
            menu_master,
            tearoff=0,
            font=menu_font,
            postcommand=self._sync_config_menu_from_disk,
        )
        toolbar.add_cascade(label="Config", menu=config_menu)

        font_menu = tk.Menu(config_menu, tearoff=0, font=menu_font)
        config_menu.add_cascade(label="Font Size", menu=font_menu)
        for preset in ("Small", "Medium", "Large"):
            font_menu.add_radiobutton(
                label=preset,
                variable=self.font_size_var,
                value=preset,
                command=lambda p=preset: self._on_select_font_size(p),
            )

        language_menu = tk.Menu(config_menu, tearoff=0, font=menu_font)
        _helpers_mod.add_language_cascade(config_menu, language_menu)
        for code, name in _i18n.LANGUAGES.items():
            language_menu.add_radiobutton(
                label=name,
                variable=self.language_var,
                value=code,
                command=lambda c=code: self._on_select_language(c),
            )
        self._sync_gpu_setting = _helpers_mod.add_gpu_setting(config_menu, on_change=self._on_gpu_setting)

        config_menu.add_separator()
        solver_menu = tk.Menu(config_menu, tearoff=0, font=menu_font)
        config_menu.add_cascade(label="Foliage Model", menu=solver_menu)
        self.solver_menu = solver_menu
        for key in _SOLVER_KEY_ORDER:
            solver_menu.add_radiobutton(
                label=SOLVER_DISPLAY_NAMES[key],
                variable=self.solver_key_var,
                value=key,
                command=lambda k=key: self.select_solver(k, defer_recalc=True),
            )

        opt_menu = tk.Menu(config_menu, tearoff=0, font=menu_font)
        config_menu.add_cascade(label="Optimiser Mode", menu=opt_menu)
        self.optimiser_menu = opt_menu
        for key in _OPTIMISER_KEY_ORDER:
            opt_menu.add_radiobutton(
                label=OPTIMISER_DISPLAY_NAMES[key],
                variable=self.optimiser_key_var,
                value=key,
                command=lambda k=key: self.select_optimiser_mode(k),
            )

        config_menu.add_command(label="Foliage Collected...", command=self._prompt_foliage_collection)
        config_menu.add_checkbutton(
            label="Use Linear Wart Blocks for Net BM",
            variable=self.use_linear_net_bm_var,
            command=self._toggle_use_linear_net_bm_pref,
        )
        config_menu.add_checkbutton(
            label="3D Wart Occlusion & Jamming (y+1)",
            variable=self.wart_occlusion_var,
            command=self._toggle_wart_occlusion,
        )
        self._y1_menu_entries = {"wart_occlusion": (config_menu, config_menu.index(tk.END))}
        config_menu.add_checkbutton(
            label="3D Air-Space Root Popping (y+1)",
            variable=self.root_popping_var,
            command=self._toggle_root_popping,
        )
        self._y1_menu_entries["root_popping"] = (config_menu, config_menu.index(tk.END))
        overhead_menu = tk.Menu(config_menu, tearoff=0, font=menu_font)
        config_menu.add_cascade(label="Overhead Core Occlusion", menu=overhead_menu)
        for val, lbl in (
            (0, "None (0 layers)"),
            (1, "Layer 2 (Growth Dispensers)"),
            (2, "Layers 2 & 3 (+ Feeder Hoppers)"),
        ):
            overhead_menu.add_radiobutton(
                label=lbl,
                variable=self.overhead_layers_var,
                value=val,
                command=lambda v=val: self._set_overhead_layers(v),
            )

        dp_menu = tk.Menu(config_menu, tearoff=0, font=menu_font)
        config_menu.add_cascade(label="Decimal Places", menu=dp_menu)
        for dp in range(1, 6):
            dp_menu.add_radiobutton(
                label=str(dp),
                variable=self.dp_var,
                value=dp,
                command=lambda d=dp: self.set_decimal_places(d),
            )

        tol_menu = tk.Menu(config_menu, tearoff=0, font=menu_font)
        config_menu.add_cascade(label="Alternate Layout Tolerance", menu=tol_menu)
        self.alt_tol_var = tk.StringVar(value=f"{_settings_mod.get_alt_layout_tolerance_pct():g}")
        for pct in _settings_mod.ALT_LAYOUT_TOLERANCES_PCT:
            tol_menu.add_radiobutton(
                label=f"{pct:g}%",
                variable=self.alt_tol_var,
                value=f"{pct:g}",
                command=lambda p=pct: self._save_pref(_settings_mod.ALT_LAYOUT_TOLERANCE_PREF, p),
            )

        config_menu.add_separator()
        config_menu.add_checkbutton(
            label="Show Warped Notice",
            variable=self.show_warped_notice_var,
            command=self._toggle_show_warped_notice_pref,
        )
        config_menu.add_checkbutton(
            label="Hide Wart Blocks in Output",
            variable=self.hide_wb_in_outputs_var,
            command=self._toggle_hide_wb_in_outputs_pref,
        )
        config_menu.add_separator()
        config_menu.add_checkbutton(
            label="Open Live View When Optimising",
            variable=self.auto_live_view_var,
            command=lambda: self._save_pref("auto_live_view", bool(self.auto_live_view_var.get())),
        )

        view_menu = tk.Menu(menu_master, tearoff=0, font=menu_font)
        toolbar.add_cascade(label="View", menu=view_menu)
        view_menu.add_command(
            label="Optimal Layouts...",
            command=self.reopen_last_optimal_layouts,
            state=tk.NORMAL if self._last_optimal_snapshot else tk.DISABLED,
        )

        help_menu = tk.Menu(menu_master, tearoff=0, font=menu_font)
        toolbar.add_cascade(label="Help", menu=help_menu)
        help_menu.add_command(label="What's this Tool For?", command=self.show_info_message)
        help_menu.add_command(label="How to Use this Tool", command=self.show_use_message)
        help_menu.add_command(label="Advanced Features", command=self.show_advanced_features)
        help_menu.add_command(label="What Does the GPU Do?", command=self.show_gpu_help)

        self._file_menu = file_menu
        self._view_menu = view_menu
        self._config_menu = config_menu
        return toolbar

    def _toggle_features_v1_1(self):
        """Testing switch for pinned dispensers and dispenser-count ranges: applies at once and is remembered."""
        _constants.FEATURES_V1_1 = bool(self.features_v1_1_var.get())
        self._save_pref("features_v1_1", _constants.FEATURES_V1_1)
        self._apply_features_v1_1()

    def _on_gpu_setting(self):
        self.update_compute_estimate()

    def _handle_file_exit(self):
        if self.embedded:
            try:
                self.host_window.destroy()
            except Exception:
                pass
        else:
            self.cleanup()
            try:
                self.host_window.destroy()
            except Exception:
                pass
