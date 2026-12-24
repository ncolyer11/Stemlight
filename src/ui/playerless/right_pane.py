import tkinter as tk
from src.core.constants import (
    OPTIMISER_DISPLAY_NAMES,
    SOLVER_DISPLAY_NAMES,
)
from typing import (
    List,
    Optional,
    Tuple,
)
from src.ui.common.helpers import ToolTip, bind_canvas_mousewheel
from src import i18n as _i18n
from src.ui.common import colours
from tkinter import ttk
from .constants import (
    right_pane_width,
    CARD_BG,
    CARD_BORDER,
    DISABLED_FG,
    MAX_RT_SLIDER,
    MUTED_FG,
    NET_BM_DEFAULT,
    NET_BM_SLIDER_MAX,
    NET_BM_SLIDER_MIN,
    NET_BM_SLIDER_STEP,
    _OPTIMISER_KEY_ORDER,
    _RT_UNITS,
    _SOLVER_KEY_ORDER,
)


from .results import FULL_REALISM_NOTE
from .selectable import add_copy_menu, selectable_label


class RightPaneMixin:
    def _fit_right_pane_width(self):
        """Widen the right pane when its dropdowns would cut their longest entry off (large fonts, long translations)."""
        if self._cleaned_up:
            return
        try:
            from tkinter import font as tkfont
            combos = (self.solver_combo, self.optimiser_combo)
            self.right_outer.update_idletasks()
            font = tkfont.Font(font=combos[0].cget("font"))
            longest = max(font.measure(str(v)) for c in combos for v in c.cget("values"))
            wanted = longest + int(round(40 * self.ui_scale))
            width = max(right_pane_width(self.ui_scale),
                        int(self.right_outer.winfo_width()) - int(combos[0].winfo_width()) + wanted)
            if width != int(self.right_outer.winfo_width()):
                self.right_outer.configure(width=width)
                self.workspace.grid_columnconfigure(1, minsize=width)
                self.host_window.after_idle(self._fit_window_to_content)
        except tk.TclError:
            pass  # the window is going away

    def _fit_window_to_content(self):
        """Grow the window (and its minimum size) to the width the tool needs at this font size."""
        if self._cleaned_up:
            return
        try:
            top = self.host_window.winfo_toplevel()
            top.update_idletasks()
            max_w = int(top.winfo_screenwidth() * 0.92)
            need = min(int(top.winfo_reqwidth()), max_w)
            min_w, min_h = top.minsize()
            # tall enough that the grid viewport shows about five rows of tiles at this font size and zoom
            rows = max(1, min(5, int(self.L.size.length)))
            tile_h = self.grid_frame.winfo_reqheight() / max(1, int(self.L.size.length))
            lack = int(rows * tile_h) + 2 * self._pad(16) - self.grid_canvas.winfo_height()
            max_h = int(top.winfo_screenheight() * 0.9)
            want_h = min(max_h, max(min_h, top.winfo_height() + lack))
            top.minsize(max(min_w, need), want_h)
            if top.winfo_width() < need or top.winfo_height() < want_h:
                top.geometry(f"{max(need, top.winfo_width())}x{max(want_h, top.winfo_height())}")
        except tk.TclError:
            pass  # the window is going away

    def _build_right_pane(self):
        right_w = right_pane_width(self.ui_scale)
        self.right_outer = tk.Frame(self.workspace, bg=colours.bg, width=right_w)
        self.right_outer.configure(width=right_w)
        self.right_outer.grid(row=0, column=1, sticky="nsew")
        self.right_outer.grid_propagate(False)
        self.right_outer.grid_rowconfigure(0, weight=1)
        self.right_outer.grid_columnconfigure(0, weight=1)

        self.right_canvas = tk.Canvas(self.right_outer, bg=colours.bg, highlightthickness=0)
        self.right_vbar = tk.Scrollbar(self.right_outer, orient="vertical", command=self.right_canvas.yview)
        self.right_canvas.configure(yscrollcommand=self.right_vbar.set)
        self.right_canvas.grid(row=0, column=0, sticky="nsew")
        self.right_vbar.grid(row=0, column=1, sticky="ns")

        self.right_pane = tk.Frame(self.right_canvas, bg=colours.bg)
        self.right_pane.grid_columnconfigure(0, weight=1)
        self.right_window_id = self.right_canvas.create_window((0, 0), window=self.right_pane, anchor="nw")
        self.right_pane.bind(
            "<Configure>",
            lambda _e: self.right_canvas.configure(scrollregion=self.right_canvas.bbox("all")),
        )
        self.right_canvas.bind(
            "<Configure>",
            lambda e: self.right_canvas.itemconfigure(self.right_window_id, width=e.width),
        )
        self._unbind_right_mousewheel = bind_canvas_mousewheel(self.right_outer, self.right_canvas)

        # Card 1: Parameters, Foliage Model & Compute Estimate
        _, params_body = self._build_and_place_card(self.right_pane, "Parameters & Model", row=0)
        params_body.grid_columnconfigure(1, weight=1)

        # Minimum Net Bone Meal slider + live numerical readout
        wb_head = tk.Frame(params_body, bg=CARD_BG)
        wb_head.grid(row=0, column=0, columnspan=2, sticky="ew")
        wb_lbl = tk.Label(
            wb_head,
            text="Min. Net Bone Meal",
            bg=CARD_BG,
            fg=colours.fg,
            font=self._scaled_font("Segoe UI Semibold", 9),
        )
        wb_lbl.pack(side=tk.LEFT)
        ToolTip(
            wb_lbl,
            "Minimum per-harvest Net Bone Meal surplus required for optimal layouts\n"
            "(0 = self-sustaining, 1–3 = safety buffer for blast chamber & collection losses).\n"
            f"Double-click the slider to reset to {NET_BM_DEFAULT:.1f}.",
        )
        self.wb_readout_entry = self._make_readout_entry(
            wb_head,
            self.wb_readout_var,
            self._commit_wb_entry,
            tooltip_text="Type a minimum Net Bone Meal buffer (e.g. 0, 1.5, -2) or 'Off', then press Enter.",
        )
        self.wb_readout_entry.configure(width=max(7, len(_i18n.tr("Off")) + 1))  # some words for "Off" are long
        self.wb_readout_entry.pack(side=tk.RIGHT)

        self.wb_per_fungus_slider = self._make_scale(
            params_body,
            from_=NET_BM_SLIDER_MIN,
            to=NET_BM_SLIDER_MAX,
            resolution=NET_BM_SLIDER_STEP,
            command=self._on_wb_slider_change,
        )
        self.wb_per_fungus_slider.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(self._pad(2), self._pad(1)))
        self.wb_per_fungus_slider.bind("<ButtonPress-1>", lambda _e: setattr(self, "_programmatic_wb_val", None), add="+")
        self.wb_per_fungus_slider.bind("<Double-Button-1>", self._reset_wb_slider)
        # a faint line down the slider at 0 net bone meal (break-even), kept in place as the slider resizes
        self.net_zero_bar = tk.Frame(self.wb_per_fungus_slider, bg="#7C7C7A", width=1, bd=0, highlightthickness=0)
        self.wb_per_fungus_slider.bind("<Configure>", self._place_net_zero_bar, add="+")
        self._place_net_zero_bar()

        self.bm_band_canvas = tk.Canvas(
            params_body,
            height=max(10, int(round(11 * self.ui_scale))),
            bg=CARD_BG,
            highlightthickness=0,
            bd=0,
            cursor="hand2",
        )
        self.bm_band_canvas.grid(row=2, column=0, columnspan=2, sticky="ew", pady=(0, self._pad(1)))
        self.bm_band_canvas.bind("<Configure>", self._redraw_bm_band_canvas, add="+")
        self.bm_band_canvas.bind("<Button-1>", self._on_bm_band_click, add="+")
        ToolTip(
            self.bm_band_canvas,
            "Highlighted band shows where changing Min. Net Bone Meal actually affects layouts:\n"
            "  • Left (red): higher fungi yield / lower net bone meal surplus\n"
            "  • Middle (orange): balanced efficiency vs yield\n"
            "  • Right (green): higher net bone meal surplus / more efficient\n"
            "  • Blue tick: current grid layout",
        )

        self.bm_band_lbl = tk.Label(
            params_body,
            textvariable=self.bm_band_var,
            bg=CARD_BG,
            fg=MUTED_FG,
            font=self._scaled_font("Segoe UI", 8),
            anchor="w",
        )
        self.bm_band_lbl.grid(row=3, column=0, columnspan=2, sticky="ew", pady=(0, self._pad(2)))

        self.disable_bm_check_chk = tk.Checkbutton(
            params_body,
            text="Disable Net BM check",
            variable=self.disable_bm_check_var,
            command=self._on_disable_bm_check_toggle,
            bg=CARD_BG,
            fg=colours.fg,
            selectcolor=colours.bg_widget,
            activebackground=CARD_BG,
            activeforeground=colours.fg,
            disabledforeground=DISABLED_FG,
            highlightthickness=0,
            bd=0,
            font=self._scaled_font("Segoe UI", 8),
            anchor="w",
            cursor="hand2",
        )
        self.disable_bm_check_chk.grid(row=4, column=0, columnspan=2, sticky="w", pady=(0, self._pad(5)))

        # Blast Chamber Efficiency Slider + synced percentage badge
        bc_head = tk.Frame(params_body, bg=CARD_BG)
        bc_head.grid(row=5, column=0, columnspan=2, sticky="ew")
        bc_lbl = tk.Label(
            bc_head,
            text="Blast Chamber Eff.",
            bg=CARD_BG,
            fg=colours.fg,
            font=self._scaled_font("Segoe UI Semibold", 9),
        )
        bc_lbl.pack(side=tk.LEFT)
        ToolTip(
            bc_lbl,
            "Percentage of wart blocks recovered by the blast chamber (0-100%).\n"
            "Double-click the slider to reset to 100%.",
        )
        self.bc_readout_entry = self._make_readout_entry(
            bc_head,
            self.bc_effic_label_var,
            self._commit_bc_entry,
            tooltip_text="Type Blast Chamber efficiency percentage (0–100%), then press Enter.",
        )
        self.bc_readout_entry.pack(side=tk.RIGHT)
        self.bc_readout_lbl = self.bc_readout_entry

        self.bc_effic_slider = self._make_scale(
            params_body,
            from_=0,
            to=100,
            resolution=1,
            command=self._on_bc_slider_change,
        )
        self.bc_effic_slider.grid(row=6, column=0, columnspan=2, sticky="ew", pady=(self._pad(2), self._pad(6)))
        self.bc_effic_slider.bind("<ButtonPress-1>", lambda _e: setattr(self, "_programmatic_bc_val", None), add="+")
        self.bc_effic_slider.bind("<ButtonRelease-1>", self._flush_bc_recalculate, add="+")
        self.bc_effic_slider.bind("<Double-Button-1>", self._reset_bc_slider)

        # Foliage Model Dropdown
        tk.Label(
            params_body,
            text="Foliage Model",
            bg=CARD_BG,
            fg=colours.fg,
            font=self._scaled_font("Segoe UI", 9),
            anchor="w",
        ).grid(row=7, column=0, sticky="w", pady=self._pad(3), padx=(0, self._pad(8)))
        self.solver_combo = ttk.Combobox(
            params_body,
            textvariable=self.solver_label_var,
            values=[_i18n.tr(SOLVER_DISPLAY_NAMES[k]) for k in _SOLVER_KEY_ORDER],
            state="readonly",
            style="Stemlight.TCombobox",
            postcommand=self._style_solver_dropdown,
        )
        self.solver_combo.configure(font=self._scaled_font("Segoe UI", 9))  # else it ignores the font size setting
        self.solver_combo.grid(row=7, column=1, sticky="ew", pady=self._pad(3))
        self.solver_combo.bind("<<ComboboxSelected>>", self._on_solver_combo_change)
        ToolTip(
            self.solver_combo,
            "Kirkwood (recommended) tracks overlaps between pairs of dispensers.\n"
            "Exact Tracking tracks every combination and gets slow with many overlapping dispensers.\n"
            "Light treats dispensers as independent and is the fastest.",
        )

        # Compute-Time Estimate Box
        est_box = tk.Frame(params_body, bg=colours.bg, highlightbackground=CARD_BORDER, highlightthickness=1, padx=self._pad(8), pady=self._pad(5))
        est_box.grid(row=8, column=0, columnspan=2, sticky="ew", pady=self._pad(4))
        self.est_headline_lbl = tk.Label(
            est_box,
            textvariable=self.solver_est_headline_var,
            bg=colours.bg,
            fg=colours.aqua_green,
            font=self._scaled_font("Segoe UI Semibold", 9),
            wraplength=int(round(295 * self.ui_scale)),
            anchor="w",
            justify=tk.LEFT,
        )
        self.est_headline_lbl.pack(fill=tk.X)
        self.est_detail_lbl = tk.Label(
            est_box,
            textvariable=self.solver_est_detail_var,
            bg=colours.bg,
            fg=MUTED_FG,
            font=self._scaled_font("Segoe UI", 8),
            wraplength=int(round(295 * self.ui_scale)),
            anchor="w",
            justify=tk.LEFT,
        )
        self.est_detail_lbl.pack(fill=tk.X)
        est_box.bind("<Configure>", lambda e: [
            label.configure(wraplength=max(1, e.width - 2 * self._pad(8) - 8))
            for label in (self.est_headline_lbl, self.est_detail_lbl)])

        # Optimiser Mode Dropdown
        tk.Label(
            params_body,
            text="Optimiser",
            bg=CARD_BG,
            fg=colours.fg,
            font=self._scaled_font("Segoe UI", 9),
            anchor="w",
        ).grid(row=9, column=0, sticky="w", pady=self._pad(3), padx=(0, self._pad(8)))
        self.optimiser_combo = ttk.Combobox(
            params_body,
            postcommand=self._style_optimiser_dropdown,
            textvariable=self.optimiser_label_var,
            values=[_i18n.tr(OPTIMISER_DISPLAY_NAMES[k]) for k in _OPTIMISER_KEY_ORDER],
            state="readonly",
            style="Stemlight.TCombobox",
        )
        self.optimiser_combo.configure(font=self._scaled_font("Segoe UI", 9))  # else it ignores the font size setting
        self.optimiser_combo.grid(row=9, column=1, sticky="ew", pady=self._pad(3))
        self.optimiser_combo.bind("<<ComboboxSelected>>", self._on_optimiser_combo_change)
        self.optimiser_tooltip = ToolTip(self.optimiser_combo, "")
        self.right_outer.after_idle(self._fit_right_pane_width)
        self.right_outer.after(300, self._fit_window_to_content)  # the grid and panes have their real sizes by then

        # Run Time Slider (1..60) + [ s | min | hr ] unit selector (enabled for Simulated Annealing)
        rt_head = tk.Frame(params_body, bg=CARD_BG)
        rt_head.grid(row=10, column=0, columnspan=2, sticky="ew", pady=(self._pad(3), 0))
        self.rt_title_lbl = tk.Label(
            rt_head,
            text="Annealing Run Time",
            bg=CARD_BG,
            fg=colours.fg,
            font=self._scaled_font("Segoe UI Semibold", 9),
            anchor="w",
        )
        self.rt_title_lbl.pack(side=tk.LEFT)
        ToolTip(
            self.rt_title_lbl,
            "How long Simulated Annealing searches. Other optimisers ignore it.\n"
            "A suggested time follows your settings until you pick one.",
        )
        self.rt_readout_lbl = tk.Label(
            rt_head,
            textvariable=self.run_time_label_var,
            bg=colours.bg_widget,
            fg=colours.fg,
            font=self._scaled_font("Segoe UI Semibold", 9),
            padx=self._pad(8),
            pady=self._pad(1),
        )
        self.rt_readout_lbl.pack(side=tk.RIGHT)

        rt_ctrl_row = tk.Frame(params_body, bg=CARD_BG)
        rt_ctrl_row.grid(row=11, column=0, columnspan=2, sticky="ew", pady=(self._pad(2), self._pad(3)))
        self.run_time_slider = self._make_scale(
            rt_ctrl_row,
            from_=1,
            to=MAX_RT_SLIDER,
            resolution=1,
            command=self._on_rt_slider_change,
        )
        self.run_time_slider.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, self._pad(6)))

        rt_units_box = tk.Frame(rt_ctrl_row, bg=CARD_BG)
        rt_units_box.pack(side=tk.RIGHT)
        for unit in _RT_UNITS:
            ubtn = tk.Button(
                rt_units_box,
                text=unit,
                command=lambda u=unit: self._select_rt_unit(u),
                bg=colours.bg_widget,
                fg=colours.fg,
                activebackground="#444443",
                activeforeground=colours.fg,
                disabledforeground="#585856",
                relief=tk.RAISED,
                bd=2,
                highlightthickness=0,
                font=self._scaled_font("Segoe UI Semibold", 8),
                padx=self._pad(6),
                pady=1,
                cursor="hand2",
            )
            ubtn.pack(side=tk.LEFT, padx=1)
            self.rt_unit_buttons[unit] = ubtn

        self.rt_note_lbl = tk.Label(
            params_body,
            textvariable=self.run_time_note_var,
            bg=CARD_BG,
            fg=MUTED_FG,
            font=self._scaled_font("Segoe UI", 8),
            wraplength=int(round(295 * self.ui_scale)),
            anchor="w",
            justify=tk.LEFT,
        )
        self.rt_note_lbl.grid(row=12, column=0, columnspan=2, sticky="ew")
        self._wrap_to_width(self.rt_note_lbl)

        self.include_cleared_chk = tk.Checkbutton(
            params_body,
            text="Include cleared in search",
            variable=self.include_cleared_var,
            command=self._on_include_cleared_toggle,
            bg=CARD_BG,
            fg=colours.fg,
            selectcolor=colours.bg_widget,
            activebackground=CARD_BG,
            activeforeground=colours.fg,
            disabledforeground=DISABLED_FG,
            highlightthickness=0,
            bd=0,
            font=self._scaled_font("Segoe UI", 9),
            anchor="w",
            cursor="hand2",
        )
        self.include_cleared_chk.grid(row=13, column=0, columnspan=2, sticky="w", pady=(self._pad(4), 0))
        self.cleared_tooltip = ToolTip(self.include_cleared_chk, "")
        self._build_range_row(params_body, 14)

        # Post-Round Growth Cycles (-1 = Unlimited, 0..10 = finite 4gt cycles before reset)
        pg_head = tk.Frame(params_body, bg=CARD_BG)
        pg_head.grid(row=15, column=0, columnspan=2, sticky="ew", pady=(self._pad(4), 0))
        pg_lbl = tk.Label(
            pg_head, text="Post-Round Growth", bg=CARD_BG, fg=colours.fg,
            font=self._scaled_font("Segoe UI Semibold", 9),
        )
        pg_lbl.pack(side=tk.LEFT)
        ToolTip(
            pg_lbl,
            "Extra 4gt growth cycles after the K foliage cycles before reset activates.\n"
            "Leftmost ('Unlim') assumes unlimited growth attempts (gamma_fin = 1).\n"
            "Finite values (0..10) apply cycle-indexed growth efficiencies gamma_c(x).\n"
            "On 'Unlim', Stems/hr counts only what grows before a reset straight after the last cycle.",
        )
        tk.Label(
            pg_head, textvariable=self.post_growth_var, bg=colours.bg_widget, fg=colours.fg,
            font=self._scaled_font("Segoe UI Semibold", 9), padx=self._pad(8), pady=1,
        ).pack(side=tk.RIGHT)
        self.post_growth_slider = self._make_scale(
            params_body, from_=-1, to=10, resolution=1, command=self._on_post_growth_slider,
        )
        self.post_growth_slider.set(-1 if getattr(self.L, "post_growth_cycles", None) is None else int(self.L.post_growth_cycles))
        self.post_growth_slider.grid(row=16, column=0, columnspan=2, sticky="ew", pady=(self._pad(2), self._pad(2)))

        # Reset Duration Slider (0..60 gt)
        rst_head = tk.Frame(params_body, bg=CARD_BG)
        rst_head.grid(row=17, column=0, columnspan=2, sticky="ew", pady=(self._pad(2), 0))
        rst_lbl = tk.Label(
            rst_head, text="Reset Duration (gt)", bg=CARD_BG, fg=colours.fg,
            font=self._scaled_font("Segoe UI Semibold", 9),
        )
        rst_lbl.pack(side=tk.LEFT)
        ToolTip(
            rst_lbl,
            "Stage-2 piston reset duration in game ticks (0..60 gt; 1 gt = 0.05 s).\n"
            "Determines full core rounds/hr = 72000 / (4K + 4*post_growth + reset_gt) and Stems/hr.",
        )
        tk.Label(
            rst_head, textvariable=self.reset_ticks_var, bg=colours.bg_widget, fg=colours.fg,
            font=self._scaled_font("Segoe UI Semibold", 9), padx=self._pad(8), pady=1,
        ).pack(side=tk.RIGHT)
        self.reset_ticks_slider = self._make_scale(
            params_body, from_=0, to=60, resolution=1, command=self._on_reset_ticks_slider,
        )
        self.reset_ticks_slider.set(int(getattr(self.L, "reset_ticks", 0)))
        self.reset_ticks_slider.grid(row=18, column=0, columnspan=2, sticky="ew", pady=(self._pad(2), self._pad(2)))

        # Card 2: Grouped Persistent Outputs (preserving self.D.output_label/value[0..6] indices)
        _, out_body = self._build_and_place_card(self.right_pane, "Outputs", row=1)
        out_body.grid_columnconfigure(0, weight=1)
        out_body.grid_columnconfigure(1, weight=0)

        self._output_rows: List[Optional[Tuple[tk.Label, tk.Label]]] = [None] * 7
        tk.Label(
            out_body,
            text="Total:",
            bg=CARD_BG,
            fg=MUTED_FG,
            font=self._scaled_font("Segoe UI Semibold", 9),
            anchor="w",
        ).grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, self._pad(1)))

        self._bm_section_hdr_lbl = tk.Label(
            out_body,
            text="Bone Meal (Wart Blocks):" if self._show_wb_in_outputs else "Bone Meal:",
            bg=CARD_BG,
            fg=MUTED_FG,
            font=self._scaled_font("Segoe UI Semibold", 9),
            anchor="w",
        )
        self._bm_section_hdr_lbl.grid(row=5, column=0, columnspan=2, sticky="w", pady=(self._pad(5), self._pad(1)))

        grouped_output_specs = [
            # (logical_idx, grid_row, default_name, is_bold_row)
            (0, 1, "  \u2022 Crimson Fungi", False),
            (4, 2, "  \u2022 Foliage", False),
            (5, 3, "  \u2022 Wart Blocks", False),
            (1, 6, "  \u2022 to Produce a Fungus", False),
            (2, 7, "  \u2022 for Production", False),
            (3, 8, "  \u2022 for Growth", False),
            (6, 9, "Net Bone Meal", True),
        ]
        stems_lbl = selectable_label(out_body, "  \u2022 Stems / hr", bg=CARD_BG, fg=colours.fg,
                                     font=self._scaled_font("Segoe UI", 9))
        stems_val = selectable_label(out_body, "0.00", bg=CARD_BG, fg=colours.fg,
                                     font=self._scaled_font("Segoe UI Semibold", 9), anchor="e")
        stems_lbl.grid(row=4, column=0, sticky="w", pady=self._pad(1))
        stems_val.grid(row=4, column=1, sticky="e", pady=self._pad(1), padx=(self._pad(10), 0))
        self._stems_hr_row = (stems_lbl, stems_val)
        self._stems_hr_tooltip = ToolTip(stems_lbl, "Expected huge-fungus stems harvested per hour.")
        for idx, grid_row, name, is_bold in grouped_output_specs:
            lbl_font = self._scaled_font("Segoe UI Semibold", 9) if is_bold else self._scaled_font("Segoe UI", 9)
            top_pad = self._pad(5) if is_bold else self._pad(1)
            lbl = selectable_label(out_body, name, bg=CARD_BG, fg=colours.fg, font=lbl_font)
            val = selectable_label(out_body, "0.00", bg=CARD_BG, fg=colours.fg,
                                   font=self._scaled_font("Segoe UI Semibold", 9), anchor="e")
            lbl.grid(row=grid_row, column=0, sticky="w", pady=top_pad)
            val.grid(row=grid_row, column=1, sticky="e", pady=top_pad, padx=(self._pad(10), 0))
            self.D.output_label[idx] = lbl
            self.D.output_value[idx] = val
            self._output_rows[idx] = (lbl, val)

        self._realism_note_lbl = tk.Label(
            out_body, text=FULL_REALISM_NOTE, bg=CARD_BG, fg=MUTED_FG, font=self._scaled_font("Segoe UI", 8),
            wraplength=int(round(295 * self.ui_scale)), anchor="w", justify=tk.LEFT,
        )
        self._realism_note_lbl.grid(row=10, column=0, columnspan=2, sticky="ew", pady=(self._pad(5), 0))
        self._wrap_to_width(self._realism_note_lbl)
        self._realism_note_lbl.grid_remove()
        ToolTip(
            self._realism_note_lbl,
            "View > Show Results With Full Realism: the numbers in Outputs, Block Stats and the heatmap preview "
            "are worked out with wart occlusion and root popping on, even if you searched without them. "
            "Searches, exports and saved layouts still use your own settings.",
        )

        add_copy_menu(
            [w for pair in self._output_rows for w in pair],
            lambda: [self._output_rows[idx] for idx, *_ in grouped_output_specs],
        )
        self._bm_tooltip = ToolTip(self.D.output_label[2], self._bm_tooltip_text())
        ToolTip(
            self.D.output_label[3],
            "Average bone meal required to grow the generated desired fungi into huge fungi.",
        )
        ToolTip(
            self.D.output_label[4],
            "Total compostable foliage produced excluding sprouts and desired fungi.",
        )
        ToolTip(
            self.D.output_label[6],
            "Surplus bone meal after 1 global cycle of the core and harvest.\n"
            "Takes bone meal from composted wart blocks minus production and growth bone meal.",
        )

        # Card 3: Block Inspector (persistent rows + empty state hint)
        _, blk_body = self._build_and_place_card(self.right_pane, "Block Stats", row=2)
        blk_body.grid_columnconfigure(0, weight=1)
        blk_body.grid_columnconfigure(1, weight=0)

        self.block_hint_lbl = tk.Label(
            blk_body,
            text="Right-click any tile in the grid to inspect block & dispenser stats.",
            bg=CARD_BG,
            fg=MUTED_FG,
            font=self._scaled_font("Segoe UI", 9),
            wraplength=int(round(295 * self.ui_scale)),
            anchor="w",
            justify=tk.LEFT,
        )
        self.block_hint_lbl.grid(row=0, column=0, columnspan=2, sticky="ew")
        self._wrap_to_width(self.block_hint_lbl)

        self._block_rows: List[Tuple[tk.Label, tk.Label]] = []
        for idx in range(7):
            lbl = selectable_label(blk_body, bg=CARD_BG, fg=colours.fg, font=self._scaled_font("Segoe UI", 9))
            val = selectable_label(blk_body, bg=CARD_BG, fg=colours.fg,
                                   font=self._scaled_font("Segoe UI Semibold", 9), anchor="e")
            lbl.grid(row=idx + 1, column=0, sticky="w", pady=self._pad(1))
            val.grid(row=idx + 1, column=1, sticky="e", pady=self._pad(1), padx=(self._pad(10), 0))
            lbl.grid_remove()
            val.grid_remove()
            self._block_rows.append((lbl, val))
        add_copy_menu(
            [w for pair in self._block_rows for w in pair],
            lambda: [pair for pair in self._block_rows if pair[0].cget("text") and pair[0].winfo_ismapped()],
        )
        ToolTip(
            self._block_rows[1][0],
            "All other foliage generated at this position (excluding desired fungi).",
        )
        ToolTip(
            self._block_rows[5][0],
            "On the edge (a side touching the platform's border) a growth dispenser fits beside a cleared "
            "dispenser. A fungus that generates there has a 40% chance to grow each cycle, and its stem then "
            "jams the clearing piston until the core resets. Inside the platform there's no room for one, so "
            "it never jams, but its fungi never grow and all its foliage is composted.",
        )
