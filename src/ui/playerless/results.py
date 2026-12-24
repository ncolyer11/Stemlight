import tkinter as tk
from dataclasses import replace
import numpy as np
from src.core.constants import (
    CLEARED,
    DSPNR_CLDWN,
    TICKS_PER_HR,
    WARPED,
    WARTS_PER_BM,
)
from src.model.foliage_grid import cleared_growth_chance
from typing import (
    List,
    Optional,
    Tuple,
)
from src.i18n import tr
from src.core.data_classes import PlayerlessCoreOutput
from src.model.foliage import (
    calc_3d_stems_harvested_and_warts, calc_stems_before_reset, calculate_fungus_distribution,
)
from src.optimiser.estimates import unsupported_model_reason
from src.ui.common import colours
from .constants import DEFAULT_DP

FULL_REALISM_PREF = "results_full_realism"
FULL_REALISM_NOTE = "Shown with full realism: wart occlusion and root popping on. The optimiser's best score used your current settings."


class ResultsMixin:
    def _fmt_num(self, value: float) -> str:
        """Format floating-point metrics using the user's View -> Decimal Places setting."""
        try:
            dp = max(1, min(5, int(self.dp_var.get())))
        except Exception:
            dp = DEFAULT_DP
        val = float(value)
        if abs(val) < 0.5 * (10 ** (-dp)):
            val = 0.0
        return f"{val:.{dp}f}"

    def _display_layout(self):
        """The ONE place that picks the model the shown results are worked out with.

        Normally the layout as set. With "Show Results With Full Realism" on, a copy with the wart occlusion and
        root popping options on, so a layout found with lighter options still shows its fully accurate numbers.
        Searches, exports and the live view never use this: they keep the current options."""
        if not self._full_realism_active():
            return self.L
        return replace(self.L, wart_occlusion=True, root_popping=True)

    def _full_realism_active(self) -> bool:
        """Whether the shown results really are worked out with more options on than the layout has."""
        var = getattr(self, "full_realism_results_var", None)
        try:
            picked = bool(var.get()) if var is not None else False
        except Exception:
            picked = False
        if not picked or self._model_option_reasons():
            return False
        if bool(getattr(self.L, "wart_occlusion", False)) and bool(getattr(self.L, "root_popping", False)):
            return False
        # Exact Tracking has a limit on jamming cleared dispensers: where full realism would break it, show as set
        return not unsupported_model_reason(
            self.L.size.length, self.L.size.width, self.L.nylium_type, self._effective_solver(),
            self.L.disp_coords, self.L.blocked_blocks, wart_occlusion=True,
        )

    def _toggle_full_realism_results(self):
        self._save_pref(FULL_REALISM_PREF, bool(self.full_realism_results_var.get()))
        self._apply_full_realism_results()

    def _apply_full_realism_results(self):
        """Show the current layout's results again with the display model that is now picked."""
        if getattr(self, "_cleaned_up", False):
            return
        self._last_dist_data = None
        self.recalculate_all()

    def _update_realism_note(self):
        note = getattr(self, "_realism_note_lbl", None)
        if note is None:
            return
        if self._full_realism_active():
            note.config(text=FULL_REALISM_NOTE)
            note.grid()
        else:
            note.grid_remove()

    def schedule_recalculate(self):
        """Coalesce rapid tile clicks before running calculation."""
        if self.update_job is not None:
            try:
                self.host_window.after_cancel(self.update_job)
            except Exception:
                pass
            self.update_job = None
        delay = max(10, min(120, self.L.cycles * max(1, self.L.num_disps) * 4))
        self.update_job = self.host_window.after(delay, self.recalculate_all)

    def recalculate_all(self):
        """Compute outputs, block stats, and compute-time estimate."""
        self.update_job = None
        self._apply_default_bce()
        self.update_compute_estimate()
        self._show_effective_full_realism()
        eval_layout = self._display_layout()
        if self._unsupported_model_reason():
            self._show_outputs_unavailable()
            return None

        try:
            dist_data = calculate_fungus_distribution(eval_layout)
        except ValueError as err:
            self.progress_text_var.set(str(err))
            return None
        self._last_dist_data = dist_data

        self._sync_hide_wb_pref_from_disk(refresh_ui=False)
        self.calculate(dist_data)
        self._refresh_bm_efficiency_band(dist_data)
        if self.D.selected_block:
            self.display_block_info(dist_data=dist_data)
        else:
            self._clear_block_stats()
        return dist_data

    def _fmt_bm(self, bone_meal: float) -> str:
        """A bone meal amount, followed by its worth in wart blocks unless that's hidden."""
        text = self._fmt_num(bone_meal)
        if not self._show_wb_in_outputs:
            return text
        return f"{text} ({self._fmt_num(bone_meal * WARTS_PER_BM)})"

    def calculate(self, dist_data: Optional[PlayerlessCoreOutput] = None):
        """Update persistent Output rows without recreating widgets."""
        if self._unsupported_model_reason():
            self._show_outputs_unavailable()
            return
        shown = self._display_layout()
        if dist_data is None:
            dist_data = calculate_fungus_distribution(shown)
        self._last_dist_data = dist_data
        self._update_realism_note()

        total_foliage = dist_data.total_foliage
        total_des_fungi = dist_data.total_des_fungi
        bm_for_prod = dist_data.bm_for_prod
        bm_for_grow = dist_data.bm_for_grow
        bm_total = dist_data.bm_total
        _, total_stems, total_wart_blocks, _ = calc_3d_stems_harvested_and_warts(shown, dist_data)
        net_bm = total_wart_blocks / WARTS_PER_BM - bm_total
        pg = getattr(self.L, "post_growth_cycles", None)
        rst = int(getattr(self.L, "reset_ticks", 0))
        round_ticks = DSPNR_CLDWN * int(self.L.cycles) + DSPNR_CLDWN * (0 if pg is None else int(pg)) + rst
        rounds_per_hr = TICKS_PER_HR / max(1, round_ticks)
        if pg is None:  # unlimited growth takes longer than the round, so only count what's grown by the reset
            total_stems = calc_stems_before_reset(shown, dist_data)
        stems_per_hr = total_stems * rounds_per_hr
        if getattr(self, "_stems_hr_row", None) is not None:
            self._stems_hr_row[1].config(text=self._fmt_num(stems_per_hr))
            if getattr(self, "_stems_hr_tooltip", None) is not None:
                self._stems_hr_tooltip.tooltip_text = tr(
                    f"Round = {round_ticks} gt ({rounds_per_hr:.1f} rounds/hr) x {self._fmt_num(total_stems)} 3D stems/round."
                )

        fungi_word = "Warped" if self.L.nylium_type == WARPED else "Crimson"
        names = [
            f"  \u2022 {fungi_word} Fungi",
            "  \u2022 to Produce a Fungus",
            "  \u2022 for Production",
            "  \u2022 for Growth",
            "  \u2022 Foliage",
            "  \u2022 Wart Blocks",
            "Net Bone Meal",
        ]
        bm_per_fung = (bm_for_prod / total_des_fungi) if total_des_fungi > 1e-12 else 0.0
        show_wb = bool(self._show_wb_in_outputs)
        if getattr(self, "_bm_section_hdr_lbl", None) is not None:
            self._bm_section_hdr_lbl.config(
                text="Bone Meal (Wart Blocks):" if show_wb else "Bone Meal:"
            )

        vals = [
            self._fmt_num(total_des_fungi),
            self._fmt_bm(bm_per_fung),
            self._fmt_bm(bm_for_prod),
            self._fmt_bm(bm_for_grow),
            self._fmt_num(total_foliage),
            self._fmt_num(total_wart_blocks),
            self._fmt_bm(net_bm),
        ]
        for idx, row_pair in enumerate(self._output_rows):
            if row_pair is None:
                continue
            lbl, val_lbl = row_pair
            lbl.config(text=names[idx])
            val_fg = colours.fg
            if idx == 6:
                val_fg = colours.aqua_green if net_bm >= 0 else colours.vermillion
            val_lbl.config(text=vals[idx], fg=val_fg)

    def _show_outputs_unavailable(self):
        """Blank every number rather than show one the model can't work out."""
        self._last_dist_data = None
        note = getattr(self, "_realism_note_lbl", None)
        if note is not None:
            note.grid_remove()
        for row_pair in self._output_rows:
            if row_pair is not None:
                row_pair[1].config(text="\u2014", fg=colours.fg)
        if getattr(self, "_stems_hr_row", None) is not None:
            self._stems_hr_row[1].config(text="\u2014", fg=colours.fg)
        self._clear_block_stats()
        self._refresh_bm_efficiency_band()

    def _clear_block_stats(self):
        self.D.selected_block = ()
        self.block_hint_lbl.grid()
        for lbl, val in self._block_rows:
            lbl.grid_remove()
            val.grid_remove()

    def _cleared_role_rows(self, row: int, col: int) -> List[Tuple[str, str]]:
        """What a cleared dispenser here does: on the edge a growth dispenser sits beside it (the same rule the
        calculation uses), inside it can't, so its fungi never grow and only count as compost."""
        grows = cleared_growth_chance(row, col, self.L.size.length, self.L.size.width) > 0.0  # the same edge rule on both
        if self.L.nylium_type == WARPED:  # jams aren't modelled there
            return [("Cleared Dispenser", "Emptied between cycles"),
                    ("Its Fungi", "Counted as grown" if grows else "Only compost, none grown")]
        if grows:
            return [("Cleared Dispenser", "Edge: grows fungi, can jam"), ("Its Fungi", "Counted as grown")]
        return [("Cleared Dispenser", "Inside: foliage only, never jams"), ("Its Fungi", "Only compost, none grown")]

    def display_block_info(self, row: Optional[int] = None, col: Optional[int] = None, dist_data: Optional[PlayerlessCoreOutput] = None):
        """Show per-block and per-dispenser stats cleanly, guarding zero-output dispensers."""
        length, width = self.L.size.length, self.L.size.width
        if self._unsupported_model_reason():
            self._clear_block_stats()
            return None
        picked = row is not None and col is not None  # a recalculation passes neither, and must not scroll the pane
        if picked:
            if (row, col) == self.D.selected_block:
                self._clear_block_stats()
                return None
            self.D.selected_block = (row, col)
        elif self.D.selected_block:
            row, col = self.D.selected_block
            if row >= length or col >= width:
                self._clear_block_stats()
                return None
        else:
            self._clear_block_stats()
            return None

        if dist_data is None:
            self.update_compute_estimate()
            dist_data = calculate_fungus_distribution(self._display_layout())

        disp_foliage_grids = dist_data.disp_foliage_grids
        disp_des_fungi_grids = dist_data.disp_des_fungi_grids
        sel_fungi_amount = float(np.sum(disp_des_fungi_grids, axis=(0, 1))[row, col]) if self.L.num_disps > 0 else 0.0
        sel_foliage_amount = (
            float(np.sum(disp_foliage_grids, axis=(0, 1))[row, col]) - sel_fungi_amount
            if self.L.num_disps > 0
            else 0.0
        )

        fungi_word = "Warped" if self.L.nylium_type == WARPED else "Crimson"
        rows_data: List[Tuple[str, str]] = [
            (f"{fungi_word} Fungi at ({row}, {col})", self._fmt_num(sel_fungi_amount)),
            (f"Foliage at ({row}, {col})", self._fmt_num(max(0.0, sel_foliage_amount))),
        ]

        # The per-dispenser arrays follow the output's own (firing) order, not the layout list's
        fired = getattr(dist_data, "disp_coords", None) or self.L.disp_coords
        disp_idx = next(
            (i for i, coord in enumerate(fired) if (row, col) == (coord.row, coord.col)),
            None,
        )
        if disp_idx is not None:
            disp_bm_used = getattr(dist_data, "disp_bm_used", None)
            if disp_bm_used is not None and len(disp_bm_used) > disp_idx:
                bone_meal_used = float(disp_bm_used[disp_idx])
            else:
                bone_meal_used = 0.0
                for cyc in range(self.L.cycles):
                    if cyc == 0:
                        if disp_idx == 0:
                            prior_occ = 0.0
                        else:
                            prior_occ = float(np.sum(disp_foliage_grids[:disp_idx, cyc, row, col]))
                    else:
                        prior_occ = float(np.sum(disp_foliage_grids[:, :cyc, row, col])) + (
                            float(np.sum(disp_foliage_grids[:disp_idx, cyc, row, col])) if disp_idx > 0 else 0.0
                        )
                    bone_meal_used += max(0.0, 1.0 - prior_occ)

            fungi_produced = float(np.sum(disp_des_fungi_grids[disp_idx]))
            bm_per_fungus = (bone_meal_used / fungi_produced) if fungi_produced > 1e-12 else 0.0
            rows_data.extend([
                (f"{fungi_word} Fungi Produced", self._fmt_num(fungi_produced)),
                ("Bone Meal Used", self._fmt_bm(bone_meal_used)),
                ("Bone Meal per Fungi", self._fmt_bm(bm_per_fungus)),
            ])
            if fired[disp_idx].cleared == CLEARED:
                rows_data.extend(self._cleared_role_rows(row, col))

        self.block_hint_lbl.grid_remove()
        for idx, (lbl, val_lbl) in enumerate(self._block_rows):
            if idx < len(rows_data):
                lbl.config(text=rows_data[idx][0])
                val_lbl.config(text=rows_data[idx][1])
                lbl.grid()
                val_lbl.grid()
            else:
                lbl.grid_remove()
                val_lbl.grid_remove()
        if picked:
            self._reveal_block_stats()
        return dist_data

    def _reveal_block_stats(self):
        """Open the Block Stats card if it is folded and scroll the right pane until it is fully in view."""
        try:
            opener = getattr(self, "_card_openers", {}).get("Block Stats")
            card = getattr(self, "_cards_by_title", {}).get("Block Stats")
            if opener:
                opener()
            if card is None:
                return
            canvas = self.right_canvas
            canvas.update_idletasks()
            total = max(1, self.right_pane.winfo_reqheight())
            view_h = canvas.winfo_height()
            top = card.winfo_y()
            bottom = top + card.winfo_reqheight()
            cur_top = canvas.canvasy(0)
            if bottom > cur_top + view_h:
                new_top = min(bottom - view_h, top)
                canvas.yview_moveto(max(0, new_top) / total)
        except (tk.TclError, TypeError):  # the window is going away
            pass
