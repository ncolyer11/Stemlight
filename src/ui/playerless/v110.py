"""Pinned dispensers and the dispenser-count range (v1.1.0).

Everything here stays hidden, and changes no result, until ``constants.FEATURES_V1_1`` is on."""
import tkinter as tk

from src.ui.common import colours
from src.core import constants as _constants
from src import i18n as _i18n
from src.core.constants import PIN_FREE, PIN_FULL
from src.ui.common.helpers import ToolTip

from .constants import CARD_BG, MUTED_FG

LEGEND_TOOLTIP = (
    "Middle-click (or Ctrl+click): toggle a dispenser's cleared state, or a nylium block's blocked state."
)
LEGEND_TOOLTIP_V1_1 = (
    LEGEND_TOOLTIP + "\n"
    "Alt+click: mark a block as unable to hold a cleared dispenser (or use the No-clear brush)."
)
RESET_GRID_TOOLTIP = "Clear placed dispensers and blocked blocks.\nShift-click: reset all parameters too."
RESET_GRID_TOOLTIP_V1_1 = "Clear placed dispensers, blocked blocks & no-clear marks.\nShift-click: reset all parameters too."
LOCK_TOOLTIP = (
    "Shift+click a placed dispenser to cycle its lock:\n"
    "Unlocked: nothing is fixed.\n"
    "Position Locked (outline padlock): the block stays put, its firing order and, when cleared dispensers "
    "are searched, its cleared state can still change.\n"
    "Fully Locked (solid padlock): the block and its cleared state stay put, only its firing order can change."
)
RANGE_TOOLTIP = (
    "Search every number of dispensers from the first to the second value and keep the single best layout. "
    "Equal to the number placed means no range. It can't go below the number of locked dispensers."
)


class V110Mixin:
    @staticmethod
    def _features_on() -> bool:
        return bool(_constants.FEATURES_V1_1)

    def _lock_count(self) -> int:
        return sum(1 for d in self.L.disp_coords if d.pin != PIN_FREE) if self._features_on() else 0

    def _active_range(self):
        """``(M_min, M_max)`` while a range is set and the features are on, else None."""
        if not self._features_on() or self.L.min_disps is None or self.L.max_disps is None:
            return None
        cells = self.L.size.length * self.L.size.width - len(self.L.blocked_blocks)
        low = max(1, self._lock_count(), min(int(self.L.min_disps), cells))
        # placing more dispensers than the range's top raises it, so the range never ends below what is on the grid
        high = max(low, min(max(int(self.L.max_disps), len(self.L.disp_coords)), cells))
        return low, high

    def _disp_span(self):
        """``(fewest, most)`` dispensers the search will use: the range when one is set, else the number placed."""
        active = self._active_range()
        return active if active else (self.L.num_disps, self.L.num_disps)

    def _v110_estimate_args(self) -> dict:
        """What the time estimate needs to know about locked dispensers and a range (nothing with the switch off)."""
        active = self._active_range()
        args = {}
        if self._lock_count():
            args["pinned"] = self._lock_count()
            args["fixed_cleared"] = sum(1 for d in self.L.disp_coords if d.pin == PIN_FULL)
        if active:
            args["min_disps"], args["max_disps"] = active
        return args

    def _build_range_row(self, parent, row: int):
        """The M_min..M_max boxes under 'Include cleared in search'."""
        self.range_min_var, self.range_max_var = tk.StringVar(), tk.StringVar()
        self._range_row = tk.Frame(parent, bg=CARD_BG)
        self._range_row.grid(row=row, column=0, columnspan=2, sticky="w", pady=(self._pad(4), 0))
        label = tk.Label(self._range_row, text="Dispenser range:", bg=CARD_BG, fg=colours.fg,
                         font=self._scaled_font("Segoe UI", 9))
        label.pack(side=tk.LEFT)
        spin = dict(from_=1, to=99, width=3, justify="center", bg=colours.bg_widget, fg=colours.fg,
                    buttonbackground=colours.bg_widget, insertbackground=colours.fg, relief=tk.FLAT,
                    highlightthickness=0, font=self._scaled_font("Segoe UI", 9))
        self.range_min_spin = tk.Spinbox(self._range_row, textvariable=self.range_min_var,
                                         command=lambda: self._commit_range(which="min"), **spin)
        self.range_min_spin.pack(side=tk.LEFT, padx=(self._pad(6), 0))
        tk.Label(self._range_row, text="to", bg=CARD_BG, fg=MUTED_FG,
                 font=self._scaled_font("Segoe UI", 9)).pack(side=tk.LEFT, padx=self._pad(4))
        self.range_max_spin = tk.Spinbox(self._range_row, textvariable=self.range_max_var,
                                         command=lambda: self._commit_range(which="max"), **spin)
        self.range_max_spin.pack(side=tk.LEFT)
        for widget in (self.range_min_spin, self.range_max_spin):
            widget.bind("<Return>", self._commit_range)
            widget.bind("<FocusOut>", self._commit_range)
        for widget in (label, self.range_min_spin, self.range_max_spin):
            ToolTip(widget, RANGE_TOOLTIP)

    def _commit_range(self, _event=None, which=None):
        """Take the two boxes as the range: kept at or above the locked dispensers, and none when both are the
        number placed."""
        if self._is_optimising or not self._features_on() or not hasattr(self, "range_min_var"):
            return
        placed = len(self.L.disp_coords)
        cells = self.L.size.length * self.L.size.width - len(self.L.blocked_blocks)
        try:
            low, high = int(self.range_min_var.get()), int(self.range_max_var.get())
        except ValueError:
            self._update_range_controls()
            return
        low = max(1, self._lock_count(), min(low, cells))
        high = max(1, min(high, cells))
        if low > high:
            # whichever box was edited pushes the other: the left one raised drags the right up, the right one
            # lowered drags the left down (but never under the locked dispensers)
            if which is None and getattr(_event, "widget", None) is self.range_max_spin:
                which = "max"
            if which == "max":
                low = max(1, self._lock_count(), high)
                high = max(low, high)
            else:
                high = low
        if low == high == placed:
            self.L.min_disps = self.L.max_disps = None
        else:
            self.L.min_disps, self.L.max_disps = low, high
        self._update_range_controls()
        self.update_compute_estimate()

    def _update_range_controls(self):
        """Show or hide the range row and the lock hint with the switch, and keep the boxes in line."""
        row = getattr(self, "_range_row", None)
        if row is None:
            return
        on = self._features_on()
        if on:
            row.grid()
            active = self._active_range()
            low, high = active if active else (len(self.L.disp_coords),) * 2
            self.range_min_var.set(str(low))
            self.range_max_var.set(str(high))
            if active and (self.L.min_disps, self.L.max_disps) != active:
                self.L.min_disps, self.L.max_disps = active
        else:
            row.grid_remove()
        legend = getattr(self, "legend_lbl", None)
        if legend is not None:
            base = _i18n.tr(self._legend_base)
            legend.config(text=base)
            if not hasattr(self, "_legend_tooltip"):
                self._legend_tooltip = ToolTip(legend, "")
            tip = _i18n.tr(LEGEND_TOOLTIP_V1_1 if on else LEGEND_TOOLTIP)
            self._legend_tooltip.tooltip_text = tip + ("\n\n" + _i18n.tr(LOCK_TOOLTIP) if on else "")

    def _update_no_clear_visibility(self):
        """The No-clear brush button only exists in the footer while the v1.1.0 features are on."""
        tip = getattr(self, "reset_grid_tooltip", None)
        if tip is not None:
            tip.tooltip_text = _i18n.tr(RESET_GRID_TOOLTIP_V1_1 if self._features_on() else RESET_GRID_TOOLTIP)
        btn = getattr(self, "no_clear_btn", None)
        if btn is None:
            return
        if self._features_on():
            if not btn.winfo_manager():
                btn.pack(side=tk.RIGHT, padx=(self._pad(2), self._pad(2)), pady=self._pad(3))
            self._refresh_no_clear_control()
        elif btn.winfo_manager():
            btn.pack_forget()

    def _apply_features_v1_1(self):
        """The testing switch was flipped: show or hide everything v1.1.0 adds, and recount."""
        if not self._features_on():
            self.L.no_clear_blocks = []
            self.no_clear_brush_var.set(False)
        self._update_no_clear_visibility()
        self._refresh_grid_tile_images()
        self._update_range_controls()
        self.update_compute_estimate()
        self.schedule_recalculate()
