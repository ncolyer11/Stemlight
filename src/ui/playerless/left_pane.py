import tkinter as tk
from src.core.constants import (
    CRIMSON,
    WARPED,
)
from src.ui.common.helpers import ToolTip, bind_canvas_mousewheel
from src.ui.common import colours
from tkinter import ttk
from .constants import (
    BTN_DARK_FG,
    CARD_BG,
    CARD_BORDER,
    DISABLED_FG,
    MAX_SIDE_LEN,
    MUTED_FG,
    SLIDER_MAX_CYCLES,
)
from .widgets import SlideSwitch
from .constants import CANCEL_PROMPT


class LeftPaneMixin:
    def _render_legend(self):
        """Lay the click legend out in the footer: two lines when the left- and right-click items fit side by side
        next to the grid controls, otherwise one item per line, so it never gets clipped."""
        lbl = getattr(self, "legend_lbl", None)
        if lbl is None or getattr(self, "_cleaned_up", False):
            return
        try:
            from tkinter import font as tkfont
            from src import i18n as _i18n
            first, *rest = _i18n.tr(self._legend_base).split("\n")
            items = [part.strip().replace(" ", "\u00a0") for part in first.split("\u2022")] + [
                r.strip().replace(" ", "\u00a0") for r in rest
            ]
            sep = "   \u2022   "
            footer = lbl.master
            ctrl = getattr(self, "_grid_controls", None)
            width = footer.winfo_width()
            fits = True  # until the footer has a real width, assume the compact two lines
            if isinstance(width, int) and width > 1:
                avail = width - (ctrl.winfo_reqwidth() if ctrl is not None else 0) - 2 * self._pad(14)
                fits = tkfont.Font(font=lbl.cget("font")).measure(items[0] + sep + items[1]) <= avail
            if len(items) == 3 and fits:
                items = [items[0] + sep + items[1], items[2]]
            text = "\n".join(items)
            if text != self._legend_text:
                self._legend_text = text
                lbl.config(text=text)
        except tk.TclError:
            pass  # the window is going away

    def _build_left_pane(self):
        self.left_pane = tk.Frame(self.workspace, bg=colours.bg)
        self.left_pane.grid(row=0, column=0, sticky="nsew", padx=(0, self._pad(6)))
        self.left_pane.grid_columnconfigure(0, weight=1)
        self.left_pane.grid_rowconfigure(1, weight=1)

        # Top control strip card (Length, Width, Cycles, Nylium switch, Reset Grid)
        top_card = tk.Frame(self.left_pane, bg=CARD_BG, highlightbackground=CARD_BORDER, highlightthickness=1)
        top_card.grid(row=0, column=0, sticky="ew", pady=(0, self._pad(6)))

        dims_row = tk.Frame(top_card, bg=CARD_BG, padx=self._pad(10), pady=self._pad(7))
        dims_row.pack(fill=tk.X)

        self.row_spin = self._make_stepper(
            dims_row,
            "Length:",
            self.length_var,
            1,
            MAX_SIDE_LEN,
            self._on_dimension_edit,
            tooltip_text="Nylium platform length (1-11 blocks).",
        )
        self.col_spin = self._make_stepper(
            dims_row,
            "Width:",
            self.width_var,
            1,
            MAX_SIDE_LEN,
            self._on_dimension_edit,
            tooltip_text="Nylium platform width (1-11 blocks).",
        )
        self.cycles_spin = self._make_stepper(
            dims_row,
            "Cycles:",
            self.cycles_var,
            1,
            SLIDER_MAX_CYCLES,
            self._on_cycles_edit,
            tooltip_text="Number of dispenser activation cycles before reset (1-20).",
        )

        self.reset_grid_btn = tk.Button(
            dims_row,
            text="Reset Grid",
            command=lambda: self.reset_grid(remove_blocked=True),
            bg=colours.dark_orange,
            fg=BTN_DARK_FG,
            activebackground="#EC5B26",
            activeforeground=BTN_DARK_FG,
            relief=tk.RAISED,
            bd=2,
            highlightthickness=0,
            font=self._scaled_font("Segoe UI Semibold", 9),
            padx=self._pad(10),
            pady=self._pad(3),
            cursor="hand2",
        )
        self._flow_row(
            dims_row, [self.row_spin, self.col_spin, self.cycles_spin], self._pad(8), self._pad(4),
            right_items=[self.reset_grid_btn], pad_x=self._pad(10), pad_y=self._pad(7),
        )
        self.reset_grid_btn.bind("<Shift-Button-1>", self._on_shift_reset)
        self.reset_grid_tooltip = ToolTip(self.reset_grid_btn, "")
        self._update_no_clear_visibility()  # also sets the Reset Grid tip

        # Second row inside top card: Nylium switch with explicit Crimson / Warped labels
        nylium_row = tk.Frame(top_card, bg=CARD_BG, padx=self._pad(10))
        nylium_row.pack(fill=tk.X, pady=(0, self._pad(7)))

        tk.Label(
            nylium_row,
            text="Nylium Platform:",
            bg=CARD_BG,
            fg=colours.fg,
            font=self._scaled_font("Segoe UI Semibold", 10),
        ).pack(side=tk.LEFT, padx=(0, self._pad(10)))

        self.warped_lbl = tk.Label(
            nylium_row,
            text="Warped",
            bg=CARD_BG,
            fg=MUTED_FG,
            font=self._scaled_font("Segoe UI Semibold", 10),
            cursor="hand2",
        )
        self.warped_lbl.pack(side=tk.LEFT, padx=(0, self._pad(6)))
        self.warped_lbl.bind("<Button-1>", lambda _e: self._set_nylium_and_refresh(WARPED))

        self.nylium_switch = SlideSwitch(
            nylium_row,
            callback=self.update_nylium_type,
            ui_scale=self.ui_scale,
            initial_state=self.L.nylium_type,
            bg=CARD_BG,
        )
        self.nylium_switch.pack(side=tk.LEFT)

        self.crimson_lbl = tk.Label(
            nylium_row,
            text="Crimson",
            bg=CARD_BG,
            fg=colours.fg,
            font=self._scaled_font("Segoe UI Semibold", 10),
            cursor="hand2",
        )
        self.crimson_lbl.pack(side=tk.LEFT, padx=(self._pad(6), self._pad(10)))
        self.crimson_lbl.bind("<Button-1>", lambda _e: self._set_nylium_and_refresh(CRIMSON))

        # Grid viewport card with H/V scrollbars for grids up to 11x11
        grid_card = tk.Frame(
            self.left_pane,
            bg=CARD_BG,
            highlightbackground=CARD_BORDER,
            highlightthickness=1,
            width=int(round(460 * self.ui_scale)),
            height=int(round(310 * self.ui_scale)),
        )
        grid_card.grid(row=1, column=0, sticky="nsew", pady=(0, self._pad(6)))
        grid_card.grid_propagate(False)
        grid_card.grid_rowconfigure(0, weight=1)
        grid_card.grid_columnconfigure(0, weight=1)

        self.grid_canvas = tk.Canvas(grid_card, bg=colours.bg, highlightthickness=0)
        self.grid_vbar = tk.Scrollbar(grid_card, orient="vertical", command=self.grid_canvas.yview)
        self.grid_hbar = tk.Scrollbar(grid_card, orient="horizontal", command=self.grid_canvas.xview)
        self.grid_canvas.configure(yscrollcommand=self.grid_vbar.set, xscrollcommand=self.grid_hbar.set)

        self.grid_canvas.grid(row=0, column=0, sticky="nsew", padx=self._pad(6), pady=self._pad(6))
        self.grid_vbar.grid(row=0, column=1, sticky="ns")
        self.grid_hbar.grid(row=1, column=0, sticky="ew")

        self.grid_holder = tk.Frame(self.grid_canvas, bg=colours.bg)
        self.grid_frame = tk.Frame(self.grid_holder, bg=colours.bg)
        self.grid_frame.pack(padx=self._pad(10), pady=self._pad(10))
        self.grid_window_id = self.grid_canvas.create_window((0, 0), window=self.grid_holder, anchor="nw")

        self.grid_holder.bind("<Configure>", self._on_grid_content_configure)
        self.grid_canvas.bind("<Configure>", self._center_grid_in_canvas)
        self._unbind_mousewheel = bind_canvas_mousewheel(grid_card, self.grid_canvas)
        self._unbind_grid_zoom_wheel = self._bind_grid_zoom_wheel(self.grid_canvas)

        # One footer strip under the grid: the click legend on the left, the grid controls on the right (the
        # No-clear brush above the zoom group when the v1.1.0 features are on), a hairline above it all
        tk.Frame(grid_card, bg=CARD_BORDER, height=1).grid(row=2, column=0, columnspan=2, sticky="ew")
        grid_footer = tk.Frame(grid_card, bg=CARD_BG)
        grid_footer.grid(row=3, column=0, columnspan=2, sticky="ew")
        grid_footer.grid_columnconfigure(0, weight=1)

        self._legend_base = "Left-click: Dispenser   \u2022   Right-click: Inspect Block\nMiddle (or Ctrl+click): Cleared / Blocked"
        self._legend_text = ""
        self.legend_lbl = tk.Label(
            grid_footer,
            text=self._legend_base,
            bg=CARD_BG,
            fg=MUTED_FG,
            font=self._scaled_font("Segoe UI", 9),
            anchor="w",
            justify=tk.LEFT,
        )
        self.legend_lbl.grid(row=0, column=0, sticky="w", padx=(self._pad(8), self._pad(6)), pady=self._pad(4))

        zoom_box = tk.Frame(grid_footer, bg=CARD_BG)
        self._grid_controls = zoom_box
        zoom_box.grid(row=0, column=1, sticky="e", padx=(0, self._pad(8)), pady=self._pad(4))
        grid_footer.bind("<Configure>", lambda _e: self._render_legend())
        # the brush that marks blocks unable to support a cleared dispenser (left-click and drag on tiles while on)
        self.no_clear_btn = tk.Button(
            zoom_box,
            text="No-clear brush",
            command=self._on_no_clear_brush_toggle,
            bg=colours.bg_widget,
            fg=colours.fg,
            activebackground="#444443",
            activeforeground=colours.fg,
            disabledforeground=DISABLED_FG,
            relief=tk.RAISED,
            bd=2,
            highlightthickness=0,
            font=self._scaled_font("Segoe UI Semibold", 8),
            padx=self._pad(6),
            pady=1,
            cursor="hand2",
        )
        if self._features_on():  # v1.1.0: hidden (not packed) until the features are on
            self.no_clear_btn.grid(row=0, column=0, sticky="e", pady=(0, self._pad(3)))
        self._utility_buttons.append(self.no_clear_btn)
        self.no_clear_tooltip = ToolTip(self.no_clear_btn, "")
        zoom_group = tk.Frame(zoom_box, bg=CARD_BG)
        zoom_group.grid(row=1, column=0, sticky="e")
        zoom_btn_kwargs = dict(
            bg=colours.bg_widget,
            fg=colours.fg,
            activebackground="#444443",
            activeforeground=colours.fg,
            relief=tk.RAISED,
            bd=2,
            highlightthickness=0,
            font=self._scaled_font("Segoe UI Semibold", 8),
            pady=1,
            cursor="hand2",
        )
        self.zoom_out_btn = tk.Button(
            zoom_group,
            text="-",
            width=3,
            padx=self._pad(2),
            command=lambda: self._adjust_grid_zoom(-0.1),
            **zoom_btn_kwargs,
        )
        self.zoom_out_btn.pack(side=tk.LEFT)
        self.zoom_reset_btn = tk.Button(
            zoom_group,
            textvariable=self.grid_zoom_var,
            width=5,
            padx=self._pad(3),
            command=lambda: self.set_grid_zoom(1.0),
            **zoom_btn_kwargs,
        )
        self.zoom_reset_btn.pack(side=tk.LEFT, padx=self._pad(3))
        self.zoom_in_btn = tk.Button(
            zoom_group,
            text="+",
            width=3,
            padx=self._pad(2),
            command=lambda: self._adjust_grid_zoom(0.1),
            **zoom_btn_kwargs,
        )
        self.zoom_in_btn.pack(side=tk.LEFT)
        self._utility_buttons.extend([self.zoom_out_btn, self.zoom_reset_btn, self.zoom_in_btn])
        ToolTip(self.zoom_out_btn, "Zoom grid out (or Ctrl+MouseWheel down).")
        ToolTip(self.zoom_reset_btn, "Grid zoom. Click to reset to 100%.")
        ToolTip(self.zoom_in_btn, "Zoom grid in (or Ctrl+MouseWheel up).")

        # Warped inline notice (compact fixed-width strip in row 2 ONLY when Nylium == WARPED)
        self.warped_notice_frame = tk.Frame(
            self.left_pane,
            bg=CARD_BG,
            highlightbackground=colours.dark_orange,
            highlightthickness=1,
            padx=self._pad(8),
            pady=self._pad(4),
        )
        notice_hdr = tk.Frame(self.warped_notice_frame, bg=CARD_BG)
        notice_hdr.pack(fill=tk.X)
        tk.Label(
            notice_hdr,
            text="Warped Nylium Optimisation Note",
            bg=CARD_BG,
            fg="#F5B089",
            font=self._scaled_font("Segoe UI Semibold", 9),
            anchor="w",
        ).pack(side=tk.LEFT)

        def _make_notice_btn(label: str, cmd, padx_right: int = 0) -> tk.Button:
            btn = tk.Button(
                notice_hdr,
                text=label,
                command=cmd,
                bg=colours.bg_widget,
                fg=colours.fg,
                activebackground="#444443",
                activeforeground=colours.fg,
                relief=tk.RAISED,
                bd=2,
                highlightthickness=0,
                font=self._scaled_font("Segoe UI", 8),
                padx=self._pad(6),
                pady=0,
                cursor="hand2",
            )
            btn.pack(side=tk.RIGHT, padx=(0, padx_right))
            self._utility_buttons.append(btn)
            return btn

        self.warped_hide_btn = _make_notice_btn("Hide", self._hide_warped_notice)
        self.warped_dont_show_btn = _make_notice_btn(
            "Don't show again",
            self._dont_show_warped_notice_again,
            padx_right=self._pad(4),
        )

        self.warped_notice_body_lbl = tk.Label(
            self.warped_notice_frame,
            text=(
                "Warped is optimised with Simulated Annealing or Brute Force using native Warped calculations. "
                "Annealing tries different firing orders across runs, so it shows a subset of optimal layouts. "
                "Branch-and-Bound (Exact) is not available for Warped yet. "
                "Crimson also produces more fungi for most multi-dispenser/multi-cycle layouts."
            ),
            bg=CARD_BG,
            fg=MUTED_FG,
            font=self._scaled_font("Segoe UI", 8),
            wraplength=int(round(610 * self.ui_scale)),
            justify=tk.LEFT,
            anchor="w",
        )
        self.warped_notice_body_lbl.pack(fill=tk.X, pady=(self._pad(2), 0))
        self.warped_notice_frame.bind(
            "<Configure>",
            lambda e: self.warped_notice_body_lbl.configure(
                wraplength=max(int(round(320 * self.ui_scale)), int(e.width) - self._pad(18))
            ),
            add="+",
        )

        # Action & Progress Card
        action_card = tk.Frame(self.left_pane, bg=CARD_BG, highlightbackground=CARD_BORDER, highlightthickness=1)
        action_card.grid(row=3, column=0, sticky="ew")

        btn_row = tk.Frame(action_card, bg=CARD_BG, padx=self._pad(10), pady=self._pad(8))
        btn_row.pack(fill=tk.X)

        self.optimise_button = tk.Button(
            btn_row,
            text="Optimise",
            command=self.optimise,
            bg=colours.crimson,
            fg=BTN_DARK_FG,
            activebackground="#B51B1B",
            activeforeground=BTN_DARK_FG,
            relief=tk.RAISED,
            bd=2,
            highlightthickness=0,
            font=self._scaled_font("Segoe UI Semibold", 10),
            padx=self._pad(11),
            pady=self._pad(5),
            cursor="hand2",
        )

        self.pause_button = tk.Button(
            btn_row,
            text="Pause",
            command=self.toggle_pause_optimisation,
            bg="#222220",
            fg="#585856",
            disabledforeground="#585856",
            activebackground="#358CE6",
            activeforeground=BTN_DARK_FG,
            relief=tk.RAISED,
            bd=2,
            highlightthickness=0,
            font=self._scaled_font("Segoe UI Semibold", 10),
            padx=self._pad(10),
            pady=self._pad(5),
            state=tk.DISABLED,
            cursor="arrow",
        )

        self.cancel_button = tk.Button(
            btn_row,
            text="Cancel",
            command=self.request_cancel,
            bg=colours.bg_widget,
            fg=DISABLED_FG,
            activebackground=colours.dark_orange,
            activeforeground=BTN_DARK_FG,
            relief=tk.RAISED,
            bd=2,
            highlightthickness=0,
            font=self._scaled_font("Segoe UI Semibold", 10),
            padx=self._pad(10),
            pady=self._pad(5),
            state=tk.DISABLED,
            cursor="arrow",
        )
        self.cancel_button.bind("<Shift-Button-1>", self.cancel_now, add="+")

        self.live_view_button = tk.Button(
            btn_row,
            text="Live",
            command=self.show_live_view,
            bg=colours.bg_widget,
            fg=BTN_DARK_FG,
            disabledforeground=DISABLED_FG,
            activebackground="#9B74D6",
            activeforeground=BTN_DARK_FG,
            relief=tk.RAISED,
            bd=2,
            highlightthickness=0,
            font=self._scaled_font("Segoe UI Semibold", 10),
            padx=self._pad(9),
            pady=self._pad(5),
            state=tk.DISABLED,
            cursor="arrow",
        )

        self.preview_heatmap_button = tk.Button(
            btn_row,
            text="Preview Heatmap",
            command=self.preview_heatmap,
            bg="#4DA6FF",
            fg=BTN_DARK_FG,
            disabledforeground=BTN_DARK_FG,
            activebackground="#358CE6",
            activeforeground=BTN_DARK_FG,
            relief=tk.RAISED,
            bd=2,
            highlightthickness=0,
            font=self._scaled_font("Segoe UI Semibold", 10),
            padx=self._pad(9),
            pady=self._pad(5),
            cursor="hand2",
        )

        self.heatmap_button = tk.Button(
            btn_row,
            text="Export Heatmap",
            command=self.export_heatmaps,
            bg=colours.aqua_green,
            fg=BTN_DARK_FG,
            disabledforeground=BTN_DARK_FG,
            activebackground="#009574",
            activeforeground=BTN_DARK_FG,
            relief=tk.RAISED,
            bd=2,
            highlightthickness=0,
            font=self._scaled_font("Segoe UI Semibold", 10),
            padx=self._pad(9),
            pady=self._pad(5),
            cursor="hand2",
        )
        self._flow_row(
            btn_row,
            [self.optimise_button, self.pause_button, self.cancel_button, self.live_view_button,
             self.preview_heatmap_button, self.heatmap_button],
            self._pad(5), self._pad(5), pad_x=self._pad(10), pad_y=self._pad(8),
        )

        # packed under the buttons only while Cancel is waiting for its second click
        self.cancel_prompt = tk.Label(
            action_card, text=CANCEL_PROMPT, bg=CARD_BG, fg="#FF9D5C", anchor="w", justify=tk.LEFT,
            font=self._scaled_font("Segoe UI Semibold", 9), padx=self._pad(10),
        )
        # one line, wrapping only if the card really is too narrow for it
        self.cancel_prompt.bind("<Configure>", lambda e: e.widget.configure(
            wraplength=max(1, e.width - 2 * self._pad(10))))

        prog_box = tk.Frame(action_card, bg=CARD_BG, padx=self._pad(10), pady=self._pad(6))
        prog_box.pack(fill=tk.X)

        self.progress_bar = ttk.Progressbar(
            prog_box,
            orient="horizontal",
            mode="determinate",
            maximum=100.0,
            variable=self.progress_pct_var,
            style="Stemlight.Horizontal.TProgressbar",
        )
        self.progress_bar.pack(fill=tk.X)

        self.progress_label = tk.Label(
            prog_box,
            textvariable=self.progress_text_var,
            bg=CARD_BG,
            fg=MUTED_FG,
            font=self._scaled_font("Segoe UI", 9),
            wraplength=int(round(440 * self.ui_scale)),
            justify=tk.LEFT,
            anchor="w",
            pady=self._pad(2),
        )
        self.progress_label.pack(fill=tk.X)
        self._wrap_to_width(self.progress_label)
        self._build_gpu_indicator(prog_box)

        self.alt_progress_frame = tk.Frame(prog_box, bg=CARD_BG)
        self.alt_progress_bar = ttk.Progressbar(
            self.alt_progress_frame,
            orient="horizontal",
            mode="determinate",
            maximum=100.0,
            variable=self.alt_progress_pct_var,
            style="Stemlight.Horizontal.TProgressbar",
        )
        self.alt_progress_bar.pack(fill=tk.X, pady=(self._pad(4), 0))
        self.alt_progress_label = tk.Label(
            self.alt_progress_frame,
            textvariable=self.alt_progress_text_var,
            bg=CARD_BG,
            fg=MUTED_FG,
            font=self._scaled_font("Segoe UI", 9),
            wraplength=int(round(440 * self.ui_scale)),
            justify=tk.LEFT,
            anchor="w",
            pady=self._pad(2),
        )
        self.alt_progress_label.pack(fill=tk.X)
        self._wrap_to_width(self.alt_progress_label)
