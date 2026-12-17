import math
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
import tkinter as tk
from tkinter import messagebox
from src.optimiser.estimates import unsupported_model_reason
from src.optimiser.bnb import uses_3d_y1
from src.model.foliage_grid import y1_unavailable_reasons
from src.core.constants import (
    OPTIMISER_BNB,
    OPTIMISER_BRUTE_CLEARED_TOOLTIP,
    OPTIMISER_BRUTE_TOOLTIP,
    OPTIMISER_BRUTE_CLEARED_NAME,
    CRIMSON,
    DEFAULT_OPTIMISER,
    DEFAULT_SOLVER,
    OPTIMISER_BRUTE,
    OPTIMISER_DISPLAY_NAMES,
    OPTIMISER_SA,
    SOLVER_DISPLAY_NAMES,
    SOLVER_LIGHT,
    WARPED,
)
from src.core.data_classes import (
    Dimensions,
    PlayerlessCoreOutput,
)
from typing import Optional
from src.core.settings import get_net_bm_use_linear
from src.model.foliage import calc_net_bm
from src.optimiser import estimates as _estimates_mod
from src import i18n as _i18n
from src.ui.common import colours
from src.optimiser.estimates import (
    estimate_bm_efficiency_window,
    estimate_optimiser_compute_info,
    estimate_solver_compute_info,
    recommended_anneal_seconds,
)
from .constants import (
    CLEARED_SUMMARY,
    _OPTIMISER_KEY_ORDER,
    _SOLVER_KEY_ORDER,
    BTN_DARK_FG,
    DISABLED_FG,
    MAX_RT_SLIDER,
    MAX_SIDE_LEN,
    MUTED_FG,
    NET_BM_DEFAULT,
    NET_BM_SLIDER_MAX,
    NET_BM_SLIDER_MIN,
    SLIDER_MAX_CYCLES,
    _BNB_FAMILY,
    _OPTIMISER_LABEL_TO_KEY,
    _RT_UNIT_SECONDS,
    _SOLVER_LABEL_TO_KEY,
)
from .utils import (
    decompose_run_time,
    format_efficiency_label,
)


NO_CLEAR_BNB_REASON = (
    "Branch-and-Bound can't avoid cleared dispensers on marked blocks yet; "
    "use Simulated Annealing or Brute Force."
)
NO_CLEAR_TOOLTIP = (
    "No-clear brush: click or drag over blocks to mark them as unable to support a cleared dispenser "
    "(click a marked block to unmark it). Searches never make a dispenser there cleared; an uncleared one "
    "can still go there. Alt+click marks one block without the brush.\n"
    "Only Simulated Annealing and Brute Force avoid marked blocks."
)


_Y1_MENU_LABELS = {
    "wart_occlusion": "3D Wart Occlusion & Jamming (y+1)",
    "root_popping": "3D Air-Space Root Popping (y+1)",
}
# the option's menu label, then why it can't do anything right now
Y1_MENU_UNAVAILABLE = "{} ({})"


class ControlsMixin:
    def _sync_controls_from_layout(self):
        self._syncing_controls = True
        try:
            self.L.solver_type = self._normalize_solver(getattr(self.L, "solver_type", DEFAULT_SOLVER))
            self.L.optimiser_mode = self._normalize_optimiser(getattr(self.L, "optimiser_mode", DEFAULT_OPTIMISER))
            self._apply_warped_choices()
            self.length_var.set(str(self.L.size.length))
            self.width_var.set(str(self.L.size.width))
            self.cycles_var.set(str(self.L.cycles))
            self.wart_occlusion_var.set(bool(getattr(self.L, "wart_occlusion", True)))
            self.root_popping_var.set(bool(getattr(self.L, "root_popping", True)))
            self.overhead_layers_var.set(int(getattr(self.L, "overhead_occluded_layers", 0)))
            pg = getattr(self.L, "post_growth_cycles", None)
            self.post_growth_var.set("Unlim" if pg is None else f"{int(pg)} cyc")
            if getattr(self, "post_growth_slider", None) is not None:
                self.post_growth_slider.set(-1 if pg is None else int(pg))
            rst = int(getattr(self.L, "reset_ticks", 8))
            self.reset_ticks_var.set(f"{rst} gt")
            if getattr(self, "reset_ticks_slider", None) is not None:
                self.reset_ticks_slider.set(rst)
            self._disable_bm_check = self.L.min_net_bm is None
            self.disable_bm_check_var.set(self._disable_bm_check)
            net_val = self._last_bm_cap if self._disable_bm_check else float(self.L.min_net_bm)
            self._last_bm_cap = net_val
            self._programmatic_wb_val = self._quantize_bm_step(net_val)
            self.wb_per_fungus_slider.set(self._programmatic_wb_val)
            self.wb_readout_var.set("Off" if self._disable_bm_check else f"{net_val:.2f}")

            self.nylium_switch.assign(self.L.nylium_type)
            self._refresh_nylium_labels_and_notice()

            bce_label = format_efficiency_label(float(self.L.blast_chamber_effic))
            bc_pct_int = int(round(max(0.0, min(1.0, float(self.L.blast_chamber_effic))) * 100.0))
            self._programmatic_bc_val = bc_pct_int
            self.bc_effic_slider.set(bc_pct_int)
            self.bc_effic_label_var.set(bce_label)

            rt_val, rt_unit = decompose_run_time(int(self.L.run_time))
            self._rt_unit = rt_unit
            self._set_rt_slider(rt_val)
            self.run_time_label_var.set(
                f"{rt_val} {rt_unit}" if rt_val * _RT_UNIT_SECONDS[rt_unit] == int(self.L.run_time) else f"{int(self.L.run_time)} s"
            )

            self._show_effective_solver()
            self._show_effective_optimiser()
            self._update_optimiser_controls_state()
        finally:
            self._syncing_controls = False

    def _refresh_rt_unit_buttons(self):
        is_sa = self._effective_optimiser() == OPTIMISER_SA
        for unit, btn in self.rt_unit_buttons.items():
            selected = unit == self._rt_unit
            if not is_sa or self._is_optimising:
                btn.configure(
                    state=tk.DISABLED,
                    bg="#222220",
                    fg="#585856",
                    disabledforeground="#585856",
                    relief=tk.SUNKEN if selected else tk.RAISED,
                    cursor="arrow",
                )
            else:
                btn.configure(
                    state=tk.NORMAL,
                    bg=colours.warped if selected else colours.bg_widget,
                    fg=BTN_DARK_FG if selected else colours.fg,
                    disabledforeground=DISABLED_FG,
                    relief=tk.SUNKEN if selected else tk.RAISED,
                    cursor="hand2",
                )

    def _refresh_nylium_labels_and_notice(self):
        self._show_effective_solver()
        if self.L.nylium_type == WARPED:
            self.warped_lbl.config(fg=colours.warped)
            self.crimson_lbl.config(fg=MUTED_FG)
            if not self._warped_notice_hidden:
                self.warped_notice_frame.grid(row=2, column=0, sticky="ew", pady=(0, self._pad(6)))
            else:
                self.warped_notice_frame.grid_remove()
        else:
            self.crimson_lbl.config(fg=colours.crimson)
            self.warped_lbl.config(fg=MUTED_FG)
            self.warped_notice_frame.grid_remove()

    def _effective_optimiser(self) -> str:
        """Optimiser actually used: Branch-and-Bound has no Warped maths yet."""
        mode = self._normalize_optimiser(self.L.optimiser_mode)
        if self._optimiser_unavailable(mode):
            return OPTIMISER_SA
        return mode

    def _marks_exclude_bnb(self) -> bool:
        """Blocks marked as unable to be cleared only bind a search that includes cleared dispensers, and
        Branch-and-Bound can't honour them."""
        return bool(self.L.no_clear_blocks) and self._search_cleared()

    def _bnb_picked_but_marks_exclude_it(self) -> bool:
        """Branch-and-Bound is the chosen optimiser, and marked blocks (not Warped) are why it isn't used."""
        return (self._normalize_optimiser(self.L.optimiser_mode) == OPTIMISER_BNB
                and self.L.nylium_type != WARPED and self._marks_exclude_bnb())

    def _model_option_reasons(self) -> list:
        """Why the y+1 wart occlusion and root popping options can't change anything right now ([] when they can)."""
        return y1_unavailable_reasons(self.L.nylium_type)

    def _model_option_on(self, key: str) -> bool:
        """Whether a y+1 option is both picked and doing something (the user's pick is kept either way)."""
        return bool(getattr(self.L, key, False)) and not self._model_option_reasons()

    def _show_effective_model_options(self):
        """Grey out the y+1 options where they'd change nothing, saying why in the menu, and keep the user's pick."""
        reasons = self._model_option_reasons()
        entries = getattr(self, "_y1_menu_entries", None) or {}
        for key, var in (("wart_occlusion", self.wart_occlusion_var), ("root_popping", self.root_popping_var)):
            var.set(self._model_option_on(key))
            if key not in entries:
                continue
            menu, index = entries[key]
            label = _i18n.tr(_Y1_MENU_LABELS[key])
            if reasons:
                label = _i18n.tr(Y1_MENU_UNAVAILABLE).format(label, "; ".join(_i18n.tr(r) for r in reasons))
            try:
                menu.entryconfigure(index, label=label,
                                    state=tk.DISABLED if reasons or self._is_optimising else tk.NORMAL)
            except Exception:
                pass

    def _optimiser_unavailable(self, mode: str) -> bool:
        return mode == OPTIMISER_BNB and (self.L.nylium_type == WARPED or self._marks_exclude_bnb())

    def _show_effective_optimiser(self):
        key = self._effective_optimiser()
        self.optimiser_key_var.set(key)
        self.optimiser_label_var.set(self._optimiser_label(key))
        menu = getattr(self, "optimiser_menu", None)
        if menu is not None:
            for index, mode in enumerate(_OPTIMISER_KEY_ORDER):
                unavailable = self._optimiser_unavailable(mode)
                try:
                    menu.entryconfigure(index, state=tk.DISABLED if unavailable else tk.NORMAL)
                except Exception:
                    pass

    def _style_optimiser_dropdown(self):
        self._grey_dropdown_rows(
            self.optimiser_combo,
            [self._optimiser_unavailable(mode) for mode in _OPTIMISER_KEY_ORDER],
        )

    def _unsupported_model_reason(self) -> str:
        """Why the current foliage model can't calculate the grid as it is, or ""."""
        return unsupported_model_reason(
            self.L.size.length, self.L.size.width, self.L.nylium_type, self._effective_solver(),
            self.L.disp_coords, self.L.blocked_blocks, wart_occlusion=self._model_option_on("wart_occlusion"),
        )

    def _cleared_reasons(self) -> list:
        """Every reason "Include cleared in search" is unavailable right now."""
        reasons = []
        if self.L.cycles < 2:
            reasons.append("Cycles must be 2 or more.")
        return reasons

    def _cleared_unavailable(self) -> bool:
        return bool(self._cleared_reasons())

    def _search_cleared(self) -> bool:
        return bool(self._include_cleared) and not self._cleared_unavailable()

    def _show_effective_cleared(self):
        """Grey out the checkbox where cleared can't be searched, keeping the user's choice."""
        self.include_cleared_var.set(self._search_cleared())
        tooltip = getattr(self, "cleared_tooltip", None)
        if tooltip is not None:
            reasons = self._cleared_reasons()
            lines = [_i18n.tr("Unavailable because:")] + ["\u2022 " + _i18n.tr(r) for r in reasons]
            tooltip.tooltip_text = "\n".join(
                (lines + [""] if reasons else []) + [_i18n.tr(CLEARED_SUMMARY)]
            )
        if not self._is_optimising:
            self.include_cleared_chk.configure(state=tk.DISABLED if self._cleared_unavailable() else tk.NORMAL)
        self._refresh_no_clear_control()

    def _refresh_no_clear_control(self):
        """The no-clear brush needs cleared dispensers to be possible (2+ cycles); it switches itself off otherwise."""
        btn = getattr(self, "no_clear_btn", None)
        if btn is None:
            return
        reasons = self._cleared_reasons()
        usable = not reasons and not self._is_optimising
        if not usable:
            self.no_clear_brush_var.set(False)
        on = bool(self.no_clear_brush_var.get())
        btn.configure(
            state=tk.NORMAL if usable else tk.DISABLED,
            bg=colours.warped if on else colours.bg_widget,
            fg=BTN_DARK_FG if on else colours.fg,
            activebackground=colours.warped if on else "#444443",
            relief=tk.SUNKEN if on else tk.RAISED,
            cursor="hand2" if usable else "arrow",
        )
        tooltip = getattr(self, "no_clear_tooltip", None)
        if tooltip is not None:
            lines = [_i18n.tr("Unavailable because:")] + ["\u2022 " + _i18n.tr(r) for r in reasons]
            tooltip.tooltip_text = "\n".join((lines + [""] if reasons else []) + [_i18n.tr(NO_CLEAR_TOOLTIP)])

    def _on_no_clear_brush_toggle(self):
        self.no_clear_brush_var.set(not self.no_clear_brush_var.get())
        self._refresh_no_clear_control()

    def _update_optimiser_controls_state(self):
        self._show_effective_optimiser()
        mode = self._effective_optimiser()
        is_sa = mode == OPTIMISER_SA
        if is_sa:
            if not self._is_optimising:
                self.run_time_slider.configure(state=tk.NORMAL)
            self._dim_run_time_controls(self._is_optimising)  # fixed for the whole run, paused or not
            suggested = self._suggested_run_time()
            if suggested is None:
                tag = ""
            elif suggested == int(self.L.run_time):
                tag = " (recommended)"
            else:
                value, unit = decompose_run_time(suggested)
                tag = f" (recommended: {value} {unit})"
            self.run_time_note_var.set(f"Simulated Annealing runs timed cooling for {self.run_time_label_var.get()}{tag}.")
        else:
            self.run_time_slider.configure(state=tk.DISABLED)
            self._dim_run_time_controls(True)
            if mode == OPTIMISER_BRUTE:
                self.run_time_note_var.set("Brute Force checks every layout and firing order.")
            else:
                self.run_time_note_var.set("Branch-and-Bound searches for the best layout (ignores Run Time).")
        self._show_effective_cleared()
        self._show_effective_model_options()
        self._refresh_rt_unit_buttons()

    def _dim_run_time_controls(self, dim: bool):
        """Grey the run time title, readout and slider while they can't be changed."""
        self.rt_title_lbl.config(fg="#585856" if dim else colours.fg)
        self.rt_readout_lbl.config(bg="#222220" if dim else colours.bg_widget, fg="#585856" if dim else colours.fg)
        self.run_time_slider.configure(bg="#2A2A28" if dim else "#555553", sliderrelief=tk.FLAT if dim else tk.RAISED)

    def _rt_problem(self) -> tuple:
        """The settings that decide how long an annealing run should be."""
        return (
            self._disp_span(),
            self.L.size.length,
            self.L.size.width,
            self.L.cycles,
            self.L.nylium_type,
            self._search_cleared(),
            self._effective_solver(),
            len(self.L.blocked_blocks),
        )

    def _suggested_run_time(self) -> Optional[int]:
        """The recommended annealing run time in seconds, or None with no dispensers placed."""
        most = self._disp_span()[1]
        if not most:
            return None
        return recommended_anneal_seconds(
            most, self.L.size.length * self.L.size.width - len(self.L.blocked_blocks),
            self.L.cycles, self.L.nylium_type == WARPED, self._search_cleared(),
            self._effective_solver(),
        )

    def _set_rt_slider(self, value: int):
        """Move the run time slider without it counting as the user choosing a time."""
        self._rt_slider_value = value
        # a disabled Tk scale ignores set(), so enable it for the moment
        state = str(self.run_time_slider.cget("state"))
        self.run_time_slider.configure(state=tk.NORMAL)
        self.run_time_slider.set(value)
        self.run_time_slider.configure(state=state)

    def _recommend_run_time(self):
        """Follow the recommended run time as the problem changes, until the user picks their own."""
        previous = getattr(self, "_rt_signature", None)
        if not isinstance(previous, tuple) or self._is_optimising:
            return  # still being built (a restored run time is kept), or mid-run
        problem = self._rt_problem()
        if problem == previous or self._effective_optimiser() != OPTIMISER_SA:
            return  # with another optimiser picked, the run time is left alone until annealing is
        self._rt_signature = problem
        seconds = self._suggested_run_time()
        if seconds is not None and not self._rt_manual:
            self.L.run_time = seconds
            value, self._rt_unit = decompose_run_time(seconds)
            self.run_time_label_var.set(f"{value} {self._rt_unit}")
            self._set_rt_slider(value)
        self._update_optimiser_controls_state()

    def _optimiser_label(self, key: str) -> str:
        """Dropdown name of an optimiser. Brute Force shows the cost of the current settings."""
        name = OPTIMISER_DISPLAY_NAMES[key]
        if key == OPTIMISER_BRUTE and self._include_cleared is True and self.L.cycles >= 2:
            name = OPTIMISER_BRUTE_CLEARED_NAME
        return _i18n.tr(name)

    def _optimiser_tooltip_text(self) -> str:
        """Key to the letters in the Brute Force label; the other optimisers have no tooltip."""
        if self._effective_optimiser() != OPTIMISER_BRUTE:
            if self._bnb_picked_but_marks_exclude_it():
                return _i18n.tr(NO_CLEAR_BNB_REASON)
            return ""
        cleared = self._include_cleared is True and self.L.cycles >= 2
        return _i18n.tr(OPTIMISER_BRUTE_CLEARED_TOOLTIP if cleared else OPTIMISER_BRUTE_TOOLTIP)

    def _refresh_optimiser_labels(self):
        labels = [self._optimiser_label(key) for key in _OPTIMISER_KEY_ORDER]
        self.optimiser_combo.configure(values=labels)
        self.optimiser_label_var.set(self._optimiser_label(self._effective_optimiser()))
        tooltip = getattr(self, "optimiser_tooltip", None)
        if tooltip is not None:
            tooltip.tooltip_text = self._optimiser_tooltip_text()
        menu = getattr(self, "optimiser_menu", None)
        if menu is not None:
            menu.entryconfigure(_OPTIMISER_KEY_ORDER.index(OPTIMISER_BRUTE),
                                label=self._optimiser_label(OPTIMISER_BRUTE))

    def update_compute_estimate(self):
        """Refresh the live solver & optimiser compute-time estimate."""
        self._recommend_run_time()
        self._refresh_optimiser_labels()
        self._update_optimiser_controls_state()
        self._update_range_controls()
        solver_info = estimate_solver_compute_info(
            length=self.L.size.length,
            width=self.L.size.width,
            num_disps=self.L.num_disps,
            cycles=self.L.cycles,
            nylium_type=self.L.nylium_type,
            solver_type=self._effective_solver(),
            disp_coords=self.L.disp_coords,
            blocked_blocks=self.L.blocked_blocks,
        )
        est_opt_fn = getattr(_estimates_mod, "estimate_optimiser_compute_info", None) or estimate_optimiser_compute_info
        opt_info = est_opt_fn(
            length=self.L.size.length,
            width=self.L.size.width,
            num_disps=self.L.num_disps,
            cycles=self.L.cycles,
            nylium_type=self.L.nylium_type,
            solver_type=self._effective_solver(),
            optimiser_mode=self._effective_optimiser(),
            run_time=int(self.L.run_time),
            blocked_blocks=self.L.blocked_blocks,
            include_cleared=self._search_cleared(),
            no_clear_blocks=self.L.no_clear_blocks,
            model_options=uses_3d_y1(self.L) or getattr(self.L, "post_growth_cycles", None) is not None,
            y1_options=uses_3d_y1(self.L),
            **self._v110_estimate_args(),
        )

        reason = self._unsupported_model_reason()
        if reason:
            mode = self._effective_optimiser()
            self.solver_est_headline_var.set(
                opt_info["headline"] if mode == OPTIMISER_SA else "Foliage model unavailable for this layout"
            )
            self.solver_est_detail_var.set(reason)
            self.est_headline_lbl.config(fg=colours.dark_orange)
            return solver_info

        if not solver_info.get("feasible", True):
            self.solver_est_headline_var.set(solver_info["headline"])
            self.solver_est_detail_var.set(solver_info.get("warning") or solver_info["detail"])
            self.est_headline_lbl.config(fg=colours.crimson)
            return solver_info

        if self._effective_optimiser() in _BNB_FAMILY and isinstance(opt_info, dict):
            headline = opt_info["headline"]
            detail = solver_info.get("warning") or opt_info["detail"]
            self.solver_est_headline_var.set(headline)
            self.solver_est_detail_var.set(detail)
            is_slow = (opt_info.get("estimated_seconds") or 0.0) >= 60.0
            if not opt_info.get("feasible", True) or solver_info.get("warning") or is_slow:
                self.est_headline_lbl.config(fg=colours.dark_orange)
            else:
                self.est_headline_lbl.config(fg=colours.aqua_green)
        else:
            # In SA mode, do NOT show any optimisation time estimate; show active Foliage Model & guidance
            if isinstance(opt_info, dict) and opt_info.get("estimated_seconds") is None:
                headline = opt_info["headline"]
                detail = solver_info.get("warning") or opt_info["detail"]
            else:
                headline = solver_info["headline"]
                detail = solver_info.get("warning") or solver_info["detail"]
            if self.L.nylium_type == WARPED and "bit longer versus crimson" not in detail.lower():
                detail = f"{detail} (it just takes a bit longer versus Crimson)"
            if self._bnb_picked_but_marks_exclude_it():
                detail = f"{_i18n.tr(NO_CLEAR_BNB_REASON)} {detail}"
            self.solver_est_headline_var.set(headline)
            self.solver_est_detail_var.set(detail)
            if solver_info.get("warning"):
                self.est_headline_lbl.config(fg=colours.dark_orange)
            else:
                self.est_headline_lbl.config(fg=colours.aqua_green)
        return solver_info

    def _clamp_int_var(self, var: tk.StringVar, min_val: int, max_val: int, fallback: int) -> int:
        try:
            val = int(float(var.get().strip()))
        except Exception:
            val = fallback
        val = max(min_val, min(max_val, val))
        if var.get() != str(val):
            var.set(str(val))
        return val

    def _on_dimension_edit(self):
        if self._syncing_controls or self._is_optimising:
            return
        new_l = self._clamp_int_var(self.length_var, 1, MAX_SIDE_LEN, self.L.size.length)
        new_w = self._clamp_int_var(self.width_var, 1, MAX_SIDE_LEN, self.L.size.width)
        if (new_l, new_w) != (self.L.size.length, self.L.size.width):
            self.L.size = Dimensions(new_l, new_w)
            self.rebuild_grid()
            self.recalculate_all()

    def _on_cycles_edit(self):
        if self._syncing_controls or self._is_optimising:
            return
        new_c = self._clamp_int_var(self.cycles_var, 1, SLIDER_MAX_CYCLES, self.L.cycles)
        if new_c != self.L.cycles:
            self.L.cycles = new_c
            self.recalculate_all()

    def _toggle_wart_occlusion(self):
        if self._syncing_controls or self._is_optimising:
            self.wart_occlusion_var.set(bool(getattr(self.L, "wart_occlusion", True)))
            return
        self.L.wart_occlusion = bool(self.wart_occlusion_var.get())
        self.recalculate_all()

    def _toggle_root_popping(self):
        if self._syncing_controls or self._is_optimising:
            self.root_popping_var.set(bool(getattr(self.L, "root_popping", True)))
            return
        self.L.root_popping = bool(self.root_popping_var.get())
        self.recalculate_all()

    def _set_overhead_layers(self, layers: int):
        if self._syncing_controls or self._is_optimising:
            self.overhead_layers_var.set(int(getattr(self.L, "overhead_occluded_layers", 0)))
            return
        self.L.overhead_occluded_layers = max(0, min(2, int(layers)))
        self.overhead_layers_var.set(self.L.overhead_occluded_layers)
        self.recalculate_all()

    def _on_post_growth_slider(self, val_str):
        val = int(round(float(val_str)))
        new_pg = None if val < 0 else val
        self.post_growth_var.set("Unlim" if new_pg is None else f"{new_pg} cyc")
        if self._syncing_controls or self._is_optimising:
            return
        if getattr(self.L, "post_growth_cycles", None) != new_pg:
            self.L.post_growth_cycles = new_pg
            self.recalculate_all()

    def _on_reset_ticks_slider(self, val_str):
        val = max(4, min(30, int(round(float(val_str)))))
        self.reset_ticks_var.set(f"{val} gt")
        if self._syncing_controls or self._is_optimising:
            return
        if int(getattr(self.L, "reset_ticks", 8)) != val:
            self.L.reset_ticks = val
            self.recalculate_all()

    def _on_wb_slider_change(self, val_str):
        net_val = self._quantize_bm_step(float(val_str))
        if self._programmatic_wb_val is not None and abs(net_val - self._programmatic_wb_val) < 0.015:
            self._programmatic_wb_val = None
            return
        self._programmatic_wb_val = None
        if self._is_optimising:
            self.wb_readout_var.set("Off" if self._disable_bm_check else f"{float(self.L.min_net_bm):.2f}")
            return
        self._disable_bm_check = False
        self.disable_bm_check_var.set(False)
        self._last_bm_cap = net_val
        self.wb_readout_var.set(f"{net_val:.2f}")
        self.L.min_net_bm = net_val
        self._redraw_bm_band_canvas()

    def _on_disable_bm_check_toggle(self):
        if self._is_optimising:
            self.disable_bm_check_var.set(bool(self._disable_bm_check))
            return
        disabled = bool(self.disable_bm_check_var.get())
        self._disable_bm_check = disabled
        if disabled:
            self.wb_readout_var.set("Off")
            self.L.min_net_bm = None
        else:
            net_val = self._quantize_bm_step(float(self.wb_per_fungus_slider.get()))
            self._last_bm_cap = net_val
            self.wb_readout_var.set(f"{net_val:.2f}")
            self.L.min_net_bm = net_val
        self._redraw_bm_band_canvas()

    def _reset_wb_slider(self, _event=None):
        if self._is_optimising:
            return
        self._disable_bm_check = False
        self.disable_bm_check_var.set(False)
        self._last_bm_cap = NET_BM_DEFAULT
        self._programmatic_wb_val = self._quantize_bm_step(NET_BM_DEFAULT)
        self.wb_per_fungus_slider.set(NET_BM_DEFAULT)
        self.wb_readout_var.set(f"{NET_BM_DEFAULT:.2f}")
        self.L.min_net_bm = NET_BM_DEFAULT
        self._redraw_bm_band_canvas()

    def _commit_wb_entry(self, _event=None):
        if self._syncing_controls or self._is_optimising:
            return
        raw = str(self.wb_readout_var.get()).strip()
        if not raw:
            self.wb_readout_var.set("Off" if self._disable_bm_check else f"{self._last_bm_cap:.2f}")
            return
        if raw.lower() in ("off", "none", "disabled", "uncapped", "unconstrained"):
            self._disable_bm_check = True
            self.disable_bm_check_var.set(True)
            self.wb_readout_var.set("Off")
            self.L.min_net_bm = None
            self._redraw_bm_band_canvas()
            return
        try:
            parsed = float(raw)
        except (TypeError, ValueError):
            self.wb_readout_var.set("Off" if self._disable_bm_check else f"{self._last_bm_cap:.2f}")
            return
        if not math.isfinite(parsed):
            self.wb_readout_var.set("Off" if self._disable_bm_check else f"{self._last_bm_cap:.2f}")
            return
        # typed values are kept to 2 places, rounding half up on the digits as typed (float round(2.675, 2) gives 2.67)
        try:
            net_val = float(Decimal(raw).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))
        except (InvalidOperation, ValueError):  # a finite number too big to round, such as 1e308
            self.wb_readout_var.set("Off" if self._disable_bm_check else f"{self._last_bm_cap:.2f}")
            return
        net_val = max(-100.0, min(100.0, net_val))  # typed values may pass the slider's ends, but not absurdly
        self._disable_bm_check = False
        self.disable_bm_check_var.set(False)
        self._last_bm_cap = net_val
        self._programmatic_wb_val = self._quantize_bm_step(net_val)
        self.wb_per_fungus_slider.set(self._programmatic_wb_val)
        self.wb_readout_var.set(f"{net_val:.2f}")
        self.L.min_net_bm = net_val
        self._redraw_bm_band_canvas()

    def _commit_bc_entry(self, _event=None):
        if self._syncing_controls or self._is_optimising:
            return
        raw = str(self.bc_effic_label_var.get()).strip().rstrip("%").strip()
        try:
            pct = float(raw)
            if not math.isfinite(pct):
                raise ValueError(raw)
            pct = max(0.0, min(100.0, pct))
        except (TypeError, ValueError):
            self.bc_effic_label_var.set(format_efficiency_label(self.L.blast_chamber_effic))
            return
        effic = max(0.0, min(1.0, pct / 100.0))
        prev_effic = float(self.L.blast_chamber_effic)
        self._bce_manual = True
        self._cancel_bc_recalc_job()
        self.L.blast_chamber_effic = effic
        self.bc_effic_label_var.set(format_efficiency_label(effic))
        bc_pct_int = int(round(pct))
        self._programmatic_bc_val = bc_pct_int
        self.bc_effic_slider.set(bc_pct_int)
        if abs(effic - prev_effic) > 1e-9:
            self.recalculate_all()

    def _on_bm_band_click(self, event=None):
        if self._is_optimising or event is None:
            return
        canvas = getattr(self, "bm_band_canvas", None)
        if canvas is None:
            return
        try:
            w = int(canvas.winfo_width())
            x_click = float(event.x)
        except Exception:
            return
        pad_x = 10
        x0_tr = float(pad_x)
        x1_tr = float(max(pad_x + 20, w - pad_x))
        frac = max(0.0, min(1.0, (x_click - x0_tr) / max(1.0, x1_tr - x0_tr)))
        target_net = self._quantize_bm_step(NET_BM_SLIDER_MIN + frac * (NET_BM_SLIDER_MAX - NET_BM_SLIDER_MIN))
        self.wb_per_fungus_slider.set(target_net)
        self._on_wb_slider_change(str(target_net))

    def _refresh_bm_efficiency_band(self, dist_data: Optional[PlayerlessCoreOutput] = None):
        current_net = None
        ref = dist_data if dist_data is not None else self._last_dist_data
        if ref is not None and getattr(ref, "total_des_fungi", 0.0) > 1e-12:
            current_net = calc_net_bm(self.L, ref)

        est_fn = getattr(_estimates_mod, "estimate_bm_efficiency_window", None) or estimate_bm_efficiency_window
        low, high = self._disp_span()
        infos = [
            est_fn(
                length=self.L.size.length,
                width=self.L.size.width,
                num_disps=count,
                cycles=self.L.cycles,
                nylium_type=self.L.nylium_type,
                blocked_blocks=self.L.blocked_blocks,
                include_cleared=self._search_cleared(),
                current_net_bm=current_net,
                blast_chamber_effic=self.L.blast_chamber_effic,
                use_linear=get_net_bm_use_linear(),
            )
            for count in sorted({low, high})
        ]
        # a range searches every count in it, so the band covers the widest span of all of them
        info = dict(infos[-1])
        feasible = [i for i in infos if i.get("feasible") and i.get("bm_min") is not None and i.get("bm_max") is not None]
        if feasible:
            info["bm_min"] = min(i["bm_min"] for i in feasible)
            info["bm_max"] = max(i["bm_max"] for i in feasible)
            info["feasible"] = True
        self._bm_band_info = info
        bm_min = info.get("bm_min")
        bm_max = info.get("bm_max")
        if not info.get("feasible") or bm_min is None or bm_max is None:
            self.bm_band_var.set("Place \u22651 dispenser to highlight active Net BM range")
        elif bm_max - bm_min < 0.08:
            self.bm_band_var.set(f"Active threshold: ~{bm_min:.2f} (max fungi \u25c0 \u25b6 efficient)")
        else:
            self.bm_band_var.set(f"Active range: {bm_min:.2f}\u2013{bm_max:.2f} (max fungi \u25c0 \u25b6 efficient)")
        self._redraw_bm_band_canvas()

    def _sync_bm_band_visibility(self):
        """Grey out the active-range line while the Net BM check is disabled (keeps its row so nothing jumps)."""
        lbl = getattr(self, "bm_band_lbl", None)
        if lbl is None:
            return
        try:
            lbl.configure(fg=DISABLED_FG if self._disable_bm_check else MUTED_FG)
        except Exception:
            pass

    def _redraw_bm_band_canvas(self, _event=None):
        self._sync_bm_band_visibility()
        canvas = getattr(self, "bm_band_canvas", None)
        if canvas is None:
            return
        try:
            w = int(canvas.winfo_width())
            h = int(canvas.winfo_height())
        except Exception:
            w, h = 280, 12
        if w <= 2:
            try:
                w = int(canvas.winfo_reqwidth())
            except Exception:
                w = 280
        if w <= 2:
            w = 280
        if h <= 2:
            h = max(10, int(round(11 * self.ui_scale)))

        try:
            canvas.delete("all")
        except Exception:
            return

        pad_x = 10
        x0_tr = pad_x
        x1_tr = max(pad_x + 20, w - pad_x)
        track_w = x1_tr - x0_tr
        y0, y1 = 2, max(6, h - 2)
        span = max(1e-6, NET_BM_SLIDER_MAX - NET_BM_SLIDER_MIN)

        def _val_to_x(v: float) -> float:
            frac = max(0.0, min(1.0, (float(v) - NET_BM_SLIDER_MIN) / span))
            return x0_tr + frac * track_w

        canvas.create_rectangle(x0_tr, y0, x1_tr, y1, fill="#232322", outline="#383836", width=1)

        info = getattr(self, "_bm_band_info", {}) or {}
        bm_min = info.get("bm_min")
        bm_max = info.get("bm_max")
        if info.get("feasible") and bm_min is not None and bm_max is not None:
            gx0 = _val_to_x(bm_min)
            gx1 = _val_to_x(bm_max)
            min_vis_w = max(8.0, float(self._pad(8)))
            if gx1 - gx0 < min_vis_w:
                mid = 0.5 * (gx0 + gx1)
                gx0 = max(float(x0_tr), mid - 0.5 * min_vis_w)
                gx1 = min(float(x1_tr), gx0 + min_vis_w)
                gx0 = max(float(x0_tr), gx1 - min_vis_w)

            # Red (max fungi / lower surplus) -> orange -> green (higher Net BM surplus / more efficient)
            stops = ((142, 72, 69), (168, 108, 56), (74, 132, 93))
            steps = 21
            seg_w = (gx1 - gx0) / steps
            for idx in range(steps):
                t = idx / max(1, steps - 1)
                if t <= 0.5:
                    u = t * 2.0
                    c0, c1 = stops[0], stops[1]
                else:
                    u = (t - 0.5) * 2.0
                    c0, c1 = stops[1], stops[2]
                r = int(round(c0[0] + (c1[0] - c0[0]) * u))
                g = int(round(c0[1] + (c1[1] - c0[1]) * u))
                b = int(round(c0[2] + (c1[2] - c0[2]) * u))
                sx0 = gx0 + idx * seg_w
                sx1 = gx1 if idx == steps - 1 else (sx0 + seg_w + 0.5)
                canvas.create_rectangle(sx0, y0, sx1, y1, fill=f"#{r:02X}{g:02X}{b:02X}", outline="")

            canvas.create_line(gx0, y0 - 1, gx0, y1 + 1, fill="#B06A66", width=1)
            canvas.create_line(gx1, y0 - 1, gx1, y1 + 1, fill="#6FA680", width=1)

        cur_bm = info.get("current_bm")
        if cur_bm is not None and NET_BM_SLIDER_MIN - 0.05 <= cur_bm <= NET_BM_SLIDER_MAX + 0.05:
            cx = _val_to_x(cur_bm)
            canvas.create_line(cx, 0, cx, y0 + 2, fill="#9EC1D6", width=2)

        if not getattr(self, "_disable_bm_check", False) and self.L.min_net_bm is not None:
            try:
                slider_net = float(self.L.min_net_bm)
            except Exception:
                slider_net = NET_BM_DEFAULT
            tx = _val_to_x(slider_net)
            canvas.create_line(tx, max(0, y0 - 1), tx, min(h, y1 + 1), fill="#E6E6E4", width=2)

    def _cancel_bc_recalc_job(self):
        if self._bc_recalc_job is not None:
            try:
                self.host_window.after_cancel(self._bc_recalc_job)
            except Exception:
                pass
            self._bc_recalc_job = None

    def _run_debounced_bc_recalc(self):
        self._bc_recalc_job = None
        if not self._cleaned_up and not self._is_optimising:
            self.recalculate_all()

    def _flush_bc_recalculate(self, _event=None):
        if self._bc_recalc_job is not None:
            self._cancel_bc_recalc_job()
            if not self._cleaned_up and not self._is_optimising:
                self.recalculate_all()

    def _on_bc_slider_change(self, val_str):
        if self._syncing_controls:
            return
        try:
            pct = max(0.0, min(100.0, float(val_str)))
        except Exception:
            return
        if self._programmatic_bc_val is not None and int(round(pct)) == self._programmatic_bc_val:
            self._programmatic_bc_val = None
            return
        self._programmatic_bc_val = None
        if self._is_optimising:
            self.bc_effic_label_var.set(format_efficiency_label(self.L.blast_chamber_effic))
            return
        clamped = max(0.0, min(1.0, pct / 100.0))
        self._bce_manual = True
        self.L.blast_chamber_effic = clamped
        self.bc_effic_label_var.set(format_efficiency_label(clamped))
        self._cancel_bc_recalc_job()
        try:
            self._bc_recalc_job = self.host_window.after(60, self._run_debounced_bc_recalc)
        except Exception:
            self.recalculate_all()

    def _reset_bc_slider(self, _event=None):
        if self._is_optimising:
            return
        self._cancel_bc_recalc_job()
        self._programmatic_bc_val = 100
        self.bc_effic_slider.set(100)
        self.set_bce(1.0, sync_slider=False)

    def _clear_combobox_highlight(self, combo):
        try:
            combo.selection_clear()
        except Exception:
            pass
        try:
            self.grid_canvas.focus_set()
        except Exception:
            pass

    def _schedule_idle_recalculate(self):
        """Defer heavy recalculation until dropdown/menu dismissal finishes."""
        if self.update_job is not None:
            try:
                self.host_window.after_cancel(self.update_job)
            except Exception:
                pass
            self.update_job = None
        if isinstance(self.host_window, tk.Misc):
            try:
                self.update_job = self.host_window.after_idle(self.recalculate_all)
                return
            except Exception:
                pass
        self.recalculate_all()

    def _on_include_cleared_toggle(self):
        if self._is_optimising:
            self.include_cleared_var.set(bool(self._include_cleared))
            return
        self._include_cleared = bool(self.include_cleared_var.get())
        self.update_compute_estimate()
        self._refresh_bm_efficiency_band()

    @staticmethod
    def _picked_key(combo, key_order, label_to_key, label, current):
        """Key for the combobox selection. Position first, as labels change with the UI language."""
        try:
            index = combo.current()
        except Exception:
            index = -1
        if isinstance(index, int) and 0 <= index < len(key_order):
            return key_order[index]
        return label_to_key.get(label, current)

    def _effective_solver(self) -> str:
        """Foliage model actually used: Warped only has the Light maths so far."""
        if self.L.nylium_type == WARPED:
            return SOLVER_LIGHT
        return self._normalize_solver(self.L.solver_type)

    def _apply_warped_choices(self):
        """Warped switches to what it supports, and that stays until the user picks something else."""
        if self.L.nylium_type == WARPED:
            self.L.solver_type = SOLVER_LIGHT
            if self.L.optimiser_mode == OPTIMISER_BNB:
                self.L.optimiser_mode = OPTIMISER_SA

    def _show_effective_solver(self):
        """Show the model in use and grey out the ones unavailable for the current nylium."""
        key = self._effective_solver()
        self.solver_key_var.set(key)
        self.solver_label_var.set(_i18n.tr(SOLVER_DISPLAY_NAMES[key]))
        menu = getattr(self, "solver_menu", None)
        if menu is not None:
            for index, solver in enumerate(_SOLVER_KEY_ORDER):
                unavailable = self.L.nylium_type == WARPED and solver != SOLVER_LIGHT
                try:
                    menu.entryconfigure(index, state=tk.DISABLED if unavailable else tk.NORMAL)
                except Exception:
                    pass

    def _style_solver_dropdown(self):
        self._grey_dropdown_rows(
            self.solver_combo,
            [self.L.nylium_type == WARPED and solver != SOLVER_LIGHT for solver in _SOLVER_KEY_ORDER],
        )

    def _grey_dropdown_rows(self, combo, unavailable_rows):
        """Grey the unavailable rows of the open dropdown (ttk has no per-item disabled state)."""
        try:
            popdown = combo.tk.eval(f"ttk::combobox::PopdownWindow {combo}")
            listbox = f"{popdown}.f.l"
            combo.tk.eval(f"ttk::combobox::ConfigureListbox {combo}")
            combo.tk.call(listbox, "configure", "-font", combo.cget("font"))  # follows the font size setting
            for index, unavailable in enumerate(unavailable_rows):
                colour = DISABLED_FG if unavailable else ""
                combo.tk.call(listbox, "itemconfigure", index, "-foreground", colour, "-selectforeground", colour)
        except Exception:
            pass

    def _on_solver_combo_change(self, _event=None):
        key = self._picked_key(self.solver_combo, _SOLVER_KEY_ORDER, _SOLVER_LABEL_TO_KEY,
                               self.solver_label_var.get(), self._effective_solver())
        self._clear_combobox_highlight(self.solver_combo)
        self.select_solver(key, defer_recalc=True)

    def _on_optimiser_combo_change(self, _event=None):
        key = self._picked_key(self.optimiser_combo, _OPTIMISER_KEY_ORDER, _OPTIMISER_LABEL_TO_KEY,
                               self.optimiser_label_var.get(), self._effective_optimiser())
        self._clear_combobox_highlight(self.optimiser_combo)
        self.select_optimiser_mode(key)

    def _on_rt_slider_change(self, val_str):
        if self._syncing_controls or self._is_optimising:
            return
        try:
            val = max(1, min(MAX_RT_SLIDER, int(round(float(val_str)))))
        except Exception:
            return
        if val == self._rt_slider_value:
            return  # the slider reporting a value set by the program, not a change by the user
        self._rt_slider_value = val
        self._rt_manual = True
        self.L.run_time = val * _RT_UNIT_SECONDS[self._rt_unit]
        self.run_time_label_var.set(f"{val} {self._rt_unit}")
        self._update_optimiser_controls_state()

    def _select_rt_unit(self, unit: str):
        if self._is_optimising or self._effective_optimiser() != OPTIMISER_SA or unit not in _RT_UNIT_SECONDS:
            return
        self._rt_unit = unit
        try:
            val = max(1, min(MAX_RT_SLIDER, int(round(float(self.run_time_slider.get())))))
        except Exception:
            val = 1
        if val * _RT_UNIT_SECONDS[unit] != self.L.run_time:
            self._rt_manual = True
        self.L.run_time = val * _RT_UNIT_SECONDS[unit]
        self.run_time_label_var.set(f"{val} {unit}")
        self._update_optimiser_controls_state()

    def select_solver(self, solver_key: str, *, defer_recalc: bool = False):
        """Select Crimson foliage model (light, kirkwood, exact) and refresh outputs/estimate."""
        # On Warped the model is fixed to Light
        if self._is_optimising or self.L.nylium_type == WARPED:
            self._show_effective_solver()
            return
        self.L.solver_type = self._normalize_solver(solver_key)
        self._show_effective_solver()
        if defer_recalc:
            self.update_compute_estimate()
            self._schedule_idle_recalculate()
        else:
            self.recalculate_all()

    def select_optimiser_mode(self, opt_key: str):
        """Select optimiser engine (bnb or sa) and toggle Run Time controls."""
        if self._is_optimising:
            self._show_effective_optimiser()
            return
        opt_key = self._normalize_optimiser(opt_key)
        if opt_key == OPTIMISER_BNB and self.L.nylium_type == WARPED:
            self._show_effective_optimiser()
            return
        if opt_key == OPTIMISER_BNB and self._marks_exclude_bnb():
            self._show_effective_optimiser()
            messagebox.showinfo("Branch-and-Bound Not Available", _i18n.tr(NO_CLEAR_BNB_REASON), parent=self.host_window)
            return
        self.L.optimiser_mode = opt_key
        self._update_optimiser_controls_state()
        self.update_compute_estimate()

    def _place_net_zero_bar(self, _event=None):
        """Put the faint break-even line on the Net Bone Meal slider, over where 0 sits between its ends."""
        bar = getattr(self, "net_zero_bar", None)
        slider = getattr(self, "wb_per_fungus_slider", None)
        if bar is None or slider is None:
            return
        try:
            width = int(slider.winfo_width())
            if width <= 2:
                width = int(slider.winfo_reqwidth())
            border, thumb = 1, 18  # the slider's border and thumb length, as built in _make_scale
            frac = (0.0 - NET_BM_SLIDER_MIN) / (NET_BM_SLIDER_MAX - NET_BM_SLIDER_MIN)
            x = int(round(border + thumb / 2 + frac * (width - 2 * border - thumb)))
            bar.place(x=x, y=border, relheight=1.0, height=-2 * border, width=1)
        except Exception:
            pass

    @staticmethod
    def _default_bce_for(length: int, width: int) -> float:
        """The blast chamber efficiency to start from: 75% for platforms 2 wide or less, else 65%."""
        return 0.75 if min(int(length), int(width)) <= 2 else 0.65

    def _apply_default_bce(self):
        """Follow the platform size with the default blast chamber efficiency, until the user has set one."""
        if self._bce_manual or self._is_optimising:
            return
        default = self._default_bce_for(self.L.size.length, self.L.size.width)
        if abs(float(self.L.blast_chamber_effic) - default) < 1e-9:
            return
        self.L.blast_chamber_effic = default
        self.bc_effic_label_var.set(format_efficiency_label(default))
        pct = int(round(default * 100.0))
        self._programmatic_bc_val = pct
        prev_sync = self._syncing_controls
        self._syncing_controls = True
        try:
            self.bc_effic_slider.set(pct)
        finally:
            self._syncing_controls = prev_sync

    def set_bce(self, effic: float, *, sync_slider: bool = True, defer_recalc: bool = False):
        """Update blast chamber efficiency and refresh outputs."""
        if self._is_optimising:
            self.bc_effic_label_var.set(format_efficiency_label(self.L.blast_chamber_effic))
            return
        self._bce_manual = True
        self._cancel_bc_recalc_job()
        clamped = max(0.0, min(1.0, float(effic)))
        self.L.blast_chamber_effic = clamped
        self.bc_effic_label_var.set(format_efficiency_label(clamped))
        if sync_slider:
            prev_sync = self._syncing_controls
            self._syncing_controls = True
            try:
                self.bc_effic_slider.set(int(round(clamped * 100.0)))
            finally:
                self._syncing_controls = prev_sync
        if not defer_recalc:
            self.recalculate_all()

    def set_rt(self, seconds: int):
        """Update Simulated Annealing run time (picking fitting unit s/min/hr) and caption."""
        if self._is_optimising:
            return
        sec = max(1, int(seconds))
        self._rt_manual = True
        self.L.run_time = sec
        rt_val, rt_unit = decompose_run_time(sec)
        self._rt_unit = rt_unit
        self._set_rt_slider(rt_val)
        if rt_val * _RT_UNIT_SECONDS[rt_unit] == sec:
            self.run_time_label_var.set(f"{rt_val} {rt_unit}")
        else:
            self.run_time_label_var.set(f"{sec} s")
        self._update_optimiser_controls_state()

    def _set_nylium_and_refresh(self, nylium_type: int):
        if self._is_optimising:
            return
        self.nylium_switch.assign(nylium_type)
        self.update_nylium_type(nylium_type)

    def update_nylium_type(self, nylium_type: Optional[int] = None, skip_calc: bool = False):
        """Sync nylium mode with switch and update empty tile art & Warped notice."""
        if self._is_optimising:
            return
        if nylium_type is None:
            self.L.nylium_type = self.nylium_switch.nylium_type
        else:
            self.L.nylium_type = CRIMSON if nylium_type == CRIMSON else WARPED
            self.nylium_switch.assign(self.L.nylium_type)
        self._apply_warped_choices()
        self._update_optimiser_controls_state()

        self._refresh_nylium_labels_and_notice()
        self._refresh_grid_tile_images()
        if not skip_calc:
            self.recalculate_all()
