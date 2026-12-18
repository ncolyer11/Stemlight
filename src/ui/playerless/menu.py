import src.ui.common.helpers as _helpers_mod
import tkinter as tk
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

_TIP_FULL_REALISM = (
    "Shows Outputs, Block Stats and the heatmap preview as if Wart Occlusion & Jamming and Air-Space Root "
    "Popping were both on, even if you searched with them off. Searches, exports and saved layouts keep your "
    "own settings."
)
_TIP_WART_OCCLUSION = (
    "Counts wart blocks and stems that grown fungi put in the layer above the platform (y+1): they can block "
    "foliage and jam dispensers in later cycles. On by default; Crimson only."
)
_TIP_ROOT_POPPING = (
    "Counts roots and foliage destroyed when a growing fungus takes the air space above them (y+1). "
    "On by default; Crimson only."
)
_TIP_OVERHEAD = (
    "How many layers of the core above the platform (growth dispensers on layer 2, feeder hoppers on layer 3) "
    "block fungi from growing upwards."
)
_TIP_FOLIAGE = (
    "How much of the leftover foliage you collect and compost back into bone meal (default 82.5%). "
    "Used by every Net Bone Meal figure."
)
_TIP_ALT_TOLERANCE = (
    "How close to the best score (in %) a Simulated Annealing layout must be to be listed as an alternative. "
    "Branch-and-Bound lists exact ties only."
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
        file_menu.add_command(label="Export Heatmap...", command=self.export_heatmaps)
        file_menu.add_separator()
        file_menu.add_command(
            label="Exit" if self.embedded else "Close Window",
            command=self._handle_file_exit,
        )

        # Config: what changes the calculation or the search, then the app preferences (font size, language).
        # View: what changes how results are shown.
        config_menu = tk.Menu(
            menu_master,
            tearoff=0,
            font=menu_font,
            postcommand=self._sync_config_menu_from_disk,
        )
        toolbar.add_cascade(label="Config", menu=config_menu)
        view_menu = tk.Menu(
            menu_master,
            tearoff=0,
            font=menu_font,
            postcommand=self._sync_config_menu_from_disk,
        )
        toolbar.add_cascade(label="View", menu=view_menu)

        # --- Config: search ---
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

        self._sync_gpu_setting = _helpers_mod.add_gpu_setting(config_menu, on_change=self._on_gpu_setting)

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

        # --- Config: outputs maths ---
        config_menu.add_separator()
        config_menu.add_command(label="Foliage Collected...", command=self._prompt_foliage_collection)

        # --- Config: realism ---
        config_menu.add_separator()
        config_menu.add_checkbutton(
            label="Wart Occlusion & Jamming",
            variable=self.wart_occlusion_var,
            command=self._toggle_wart_occlusion,
        )
        self._y1_menu_entries = {"wart_occlusion": (config_menu, config_menu.index(tk.END))}
        config_menu.add_checkbutton(
            label="Air-Space Root Popping",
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

        # --- Config: preferences (same place as the Rates and VRM tools) ---
        config_menu.add_separator()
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

        # --- View: results ---
        view_menu.add_command(
            label="Optimal Layouts...",
            command=self.reopen_last_optimal_layouts,
            state=tk.NORMAL if self._last_optimal_snapshot else tk.DISABLED,
        )
        view_menu.add_separator()
        view_menu.add_checkbutton(
            label="Show Results With Full Realism",
            variable=self.full_realism_results_var,
            command=self._toggle_full_realism_results,
        )
        self._y1_menu_entries["full_realism"] = (view_menu, view_menu.index(tk.END))
        dp_menu = tk.Menu(view_menu, tearoff=0, font=menu_font)
        view_menu.add_cascade(label="Decimal Places", menu=dp_menu)
        for dp in range(1, 6):
            dp_menu.add_radiobutton(
                label=str(dp),
                variable=self.dp_var,
                value=dp,
                command=lambda d=dp: self.set_decimal_places(d),
            )
        view_menu.add_checkbutton(
            label="Hide Wart Blocks in Output",
            variable=self.hide_wb_in_outputs_var,
            command=self._toggle_hide_wb_in_outputs_pref,
        )

        # --- View: behaviour and notices ---
        view_menu.add_separator()
        view_menu.add_checkbutton(
            label="Open Live View When Optimising",
            variable=self.auto_live_view_var,
            command=lambda: self._save_pref("auto_live_view", bool(self.auto_live_view_var.get())),
        )
        view_menu.add_checkbutton(
            label="Show Warped Notice",
            variable=self.show_warped_notice_var,
            command=self._toggle_show_warped_notice_pref,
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
        _helpers_mod.add_menu_tooltips(config_menu, {
            "Alternate Layout Tolerance": _TIP_ALT_TOLERANCE,
            "Foliage Collected...": _TIP_FOLIAGE,
            "Wart Occlusion & Jamming": _TIP_WART_OCCLUSION,
            "Air-Space Root Popping": _TIP_ROOT_POPPING,
            "Overhead Core Occlusion": _TIP_OVERHEAD,
        })
        _helpers_mod.add_menu_tooltips(view_menu, {"Show Results With Full Realism": _TIP_FULL_REALISM})
        return toolbar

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
