import inspect
import math
import queue
import threading
import time
import tkinter as tk
from src.optimiser.manager import (
    BackgroundOptimisationJob,
    format_eta,
    get_optimiser_manager,
)
from src.core import settings as _settings_mod
from src.core.constants import (
    UNCLEARED,
    CLEARED,
    CRIMSON,
    OPTIMAL_TOL_EXACT,
    OPTIMISER_BNB,
    OPTIMISER_BRUTE,
    OPTIMISER_SA,
    PIN_FREE,
    WARPED,
)
from src.core.data_classes import (
    Dimensions,
    Dispenser,
    PlayerlessCore,
)
from typing import (
    List,
    Tuple,
)
from src.optimiser import discovery as _discovery_mod
from src.optimiser import symmetry as _symmetry_mod
from src import i18n as _i18n
from src.ui.common import colours
from src.optimiser.bnb import (
    check_bnb_feasibility,
    cleared_search_factor,
    count_canonical_subsets,
    optimise_bnb,
    uses_3d_y1,
)
from src.optimiser import gpu_scoring
from src.model.foliage import calc_net_bm, calculate_fungus_distribution
from src.optimiser.estimates import unsupported_model_reason
from src.optimiser.discovery import collect_viable_coords, output_viable_coords
from src.optimiser.symmetry import filter_unique_d4_layouts
from tkinter import messagebox
from dataclasses import replace
from src.optimiser.annealing import start_optimisation
from .constants import (
    BTN_DARK_FG,
    DISABLED_FG,
)
from src.optimiser.live_feed import LiveFeed, SearchTrace
from .live_view import LiveViewWindow
from .constants import CANCEL_CONFIRM_SEC, LIVE_BUTTON_BG, TRACE_MS


class OptimisationMixin:
    def _configure_pause_button(self, mode: str):
        """Apply consistent raised styling to Pause/Resume across idle, active, and paused states."""
        if mode == "active":
            self.pause_button.configure(
                state=tk.NORMAL,
                text="Pause",
                bg="#4DA6FF",
                fg=BTN_DARK_FG,
                activebackground="#358CE6",
                activeforeground=BTN_DARK_FG,
                relief=tk.RAISED,
                bd=2,
                cursor="hand2",
            )
        elif mode == "paused":
            self.pause_button.configure(
                state=tk.NORMAL,
                text="Resume",
                bg=colours.aqua_green,
                fg=BTN_DARK_FG,
                activebackground="#009574",
                activeforeground=BTN_DARK_FG,
                relief=tk.RAISED,
                bd=2,
                cursor="hand2",
            )
        else:
            self.pause_button.configure(
                state=tk.DISABLED,
                text="Pause",
                bg="#222220",
                fg="#585856",
                disabledforeground="#585856",
                relief=tk.RAISED,
                bd=2,
                cursor="arrow",
            )

    def _set_running_ui_state(self, running: bool):
        self._is_optimising = running
        if not running:
            self._disarm_cancel()
        try:
            self.live_view_button.configure(
                state=tk.NORMAL if running else tk.DISABLED, cursor="hand2" if running else "arrow",
                bg=LIVE_BUTTON_BG if running else colours.bg_widget,
            )
        except Exception:
            pass
        ctrl_state = tk.DISABLED if running else tk.NORMAL
        combo_state = "disabled" if running else "readonly"
        for stepper in (self.row_spin, self.col_spin, self.cycles_spin):
            for child_attr in ("_entry", "_minus_btn", "_plus_btn"):
                w = getattr(stepper, child_attr, None)
                if w is not None:
                    try:
                        w.configure(state=ctrl_state)
                        if child_attr != "_entry":
                            w.configure(cursor="arrow" if running else "hand2")
                    except Exception:
                        pass
        for w in (
            self.wb_per_fungus_slider,
            self.wb_readout_entry,
            self.disable_bm_check_chk,
            self.bc_effic_slider,
            self.bc_readout_entry,
            self.post_growth_slider,
            self.reset_ticks_slider,
            self.reset_grid_btn,
            self.reset_all_btn,
            self.import_yaml_btn,
            self.optimise_button,
            self.preview_heatmap_button,
            self.heatmap_button,
            self.include_cleared_chk,
            self.no_clear_btn,
        ):
            try:
                w.configure(state=ctrl_state)
            except Exception:
                pass
        for name in ("range_min_spin", "range_max_spin"):  # the dispenser range is fixed while a search runs
            w = getattr(self, name, None)
            if w is not None:
                try:
                    w.configure(state=ctrl_state)
                except Exception:
                    pass
        for menu, item_labels in (
            (self._config_menu, ("Foliage Model", "Optimiser Mode")),
            (self._file_menu, ("Import Layout...", "Preview Heatmap...", "Export Heatmap...")),
        ):
            if menu is not None:
                for label in item_labels:
                    try:
                        menu.entryconfigure(_i18n.tr(label), state=ctrl_state)
                    except Exception:
                        pass
        for cbox in (self.solver_combo, self.optimiser_combo):
            try:
                cbox.configure(state=combo_state)
            except Exception:
                pass
        try:
            self.nylium_switch.set_enabled(not running)
        except Exception:
            pass
        if not running:
            self._is_paused = False
            self._update_optimiser_controls_state()
        else:
            self.run_time_slider.configure(state=tk.DISABLED)
            self._dim_run_time_controls(True)
            self._refresh_rt_unit_buttons()

        if running:
            self.preview_heatmap_button.configure(
                state=tk.DISABLED,
                bg="#222220",
                fg=DISABLED_FG,
                disabledforeground=DISABLED_FG,
                cursor="arrow",
            )
            self.heatmap_button.configure(
                state=tk.DISABLED,
                bg="#222220",
                fg=DISABLED_FG,
                disabledforeground=DISABLED_FG,
                cursor="arrow",
            )
            self._configure_pause_button("active")
            self.cancel_button.configure(
                state=tk.NORMAL,
                bg=colours.dark_orange,
                fg=BTN_DARK_FG,
                activeforeground=BTN_DARK_FG,
                relief=tk.RAISED,
                bd=2,
                cursor="hand2",
            )
        else:
            self.preview_heatmap_button.configure(
                state=tk.NORMAL,
                bg="#4DA6FF",
                fg=BTN_DARK_FG,
                disabledforeground=BTN_DARK_FG,
                cursor="hand2",
            )
            self.heatmap_button.configure(
                state=tk.NORMAL,
                bg=colours.aqua_green,
                fg=BTN_DARK_FG,
                disabledforeground=BTN_DARK_FG,
                cursor="hand2",
            )
            self._configure_pause_button("idle")
            self.cancel_button.configure(
                state=tk.DISABLED,
                bg=colours.bg_widget,
                fg=DISABLED_FG,
                relief=tk.RAISED,
                bd=2,
                cursor="arrow",
            )

    @staticmethod
    def _viable_coords_layout(L_opt: PlayerlessCore, chosen_mode: str) -> PlayerlessCore:
        """Return the optimised layout for viable-placement enumeration."""
        return L_opt

    @staticmethod
    def _call_with_supported_kwargs(fn, *args, **kwargs):
        """Invoke fn passing only kwargs accepted by its signature (handles test stubs cleanly)."""
        try:
            sig = inspect.signature(fn)
            has_var_kw = any(p.kind == inspect.Parameter.VAR_KEYWORD for p in sig.parameters.values())
            if has_var_kw:
                filtered = kwargs
            else:
                filtered = {k: v for k, v in kwargs.items() if k in sig.parameters}
        except Exception:
            filtered = kwargs
        return fn(*args, **filtered)

    @staticmethod
    def _fallback_unique_d4_layouts(best_coords, best_val: float) -> list:
        placements = [[int(d.row), int(d.col), int(d.cleared)] for d in best_coords]
        return [(float(best_val), 0.0, placements)]

    def _reattach_background_optimisation(self):
        """Reattach an active or recently finished embedded background optimisation."""
        if not self.embedded:
            return
        mgr = get_optimiser_manager()
        job = mgr.get_embedded_job()
        if job is None:
            return
        if job.status in ("running", "paused"):
            mgr.poll_job(finalize_done=True, job=job)

        if job.status in ("running", "paused"):
            self._active_job = job
            self._cancel_event = job.cancel_event
            self._pause_event = job.pause_event
            self._progress_queue = job.progress_queue
            self._worker_thread = job.worker_thread
            self._opt_start_time = job.start_time
            self._paused_total_sec = job.paused_total_sec
            self._pause_started_at = job.pause_started_at
            self._active_run_time = job.active_run_time
            self._active_opt_mode = job.chosen_mode
            self._active_brute_force = job.brute_force
            self._last_progress_item = job.last_progress_item
            self._is_paused = job.is_paused

            self._set_running_ui_state(True)
            if job.is_paused:
                self._configure_pause_button("paused")
            elif job.cancelling:
                self._configure_pause_button("idle")
                self.cancel_button.configure(state=tk.DISABLED, cursor="arrow")

            self.progress_pct_var.set(job.last_pct)
            self.progress_text_var.set(job.last_text)
            if getattr(job, "alt_active", False):
                self._show_alt_progress(job.alt_pct, job.alt_text)
            else:
                self._hide_alt_progress()
            self._poll_job = self.host_window.after(60, self._poll_optimise_queue)
        elif job.done_payload is not None and not job.result_delivered:
            payload = job.done_payload
            already_applied = bool(job.saved_state_applied)
            mgr.mark_delivered(job)
            if already_applied:
                self.progress_pct_var.set(job.last_pct)
                self.progress_text_var.set(job.last_text)
                _, _mode, best_coords, best_val, _cnt, alt_count, unique_layouts, was_cancelled, error = payload
                self._last_alt_placements_text = getattr(alt_count, "text", "")
                if best_coords and error is None:
                    self._record_last_optimal_layouts(
                        unique_layouts or self._fallback_unique_d4_layouts(best_coords, best_val),
                        best_val,
                    )
                if error is not None:
                    self.host_window.after(
                        20,
                        lambda err=error: messagebox.showwarning("Optimisation Error", str(err), parent=self._popup_parent()),
                    )
                elif not best_coords:
                    notice = job.last_text
                    self.host_window.after(
                        20,
                        lambda msg=notice: messagebox.showinfo("Optimisation Notice", msg, parent=self._popup_parent()),
                    )
                elif not was_cancelled and alt_count is not None:
                    self.host_window.after(
                        20,
                        lambda ac=alt_count, ul=unique_layouts, bv=best_val, sa=_mode == OPTIMISER_SA:
                            self.print_viable_coords(ac, unique_layouts=ul, optimal_fungi=bv, annealed=sa),
                    )
            else:
                self.host_window.after(10, lambda p=payload: self._finish_optimisation(p))

    @staticmethod
    def _gpu_would_take(L_opt: PlayerlessCore, brute_force: bool, include_cleared: bool) -> bool:
        """Whether this is the research version and a search its GPU would be asked to do (for any count in a range)."""
        if not gpu_scoring.gpu_wanted():
            return False
        length, width = L_opt.size.length, L_opt.size.width
        blocked = [(r, c) for r, c in L_opt.blocked_blocks if 0 <= r < length and 0 <= c < width]
        y1_on = uses_3d_y1(L_opt)
        low = L_opt.min_disps if L_opt.min_disps is not None else L_opt.num_disps
        high = L_opt.max_disps if L_opt.max_disps is not None else L_opt.num_disps
        searching_masks = include_cleared and L_opt.cycles >= 2
        pinned = sum(1 for d in L_opt.disp_coords if d.pin)
        for count in range(max(1, int(low), pinned), max(int(low), int(high), 1) + 1):
            if pinned or blocked:  # (the counts are approximate with pins or blocked blocks)
                positions = math.comb(max(0, length * width - len(blocked) - pinned), max(0, count - pinned))
            else:
                positions = count_canonical_subsets(length, width, count)
            if gpu_scoring.gpu_eligible(
                    L_opt.solver_type, L_opt.nylium_type, brute_force, count, L_opt.cycles, positions,
                    y1_on or (brute_force and (L_opt.post_growth_cycles is not None)),
                    (2.0 ** count if brute_force else cleared_search_factor(
                        count, L_opt.cycles, length * width - len(blocked))) if searching_masks else 1.0):
                return True
        return False

    def optimise(self):
        """Launch Branch-and-Bound or Simulated Annealing in a worker thread with progress bar."""
        if self._is_optimising:
            return
        mgr = get_optimiser_manager()
        can_start, running_job = mgr.can_start_new()
        if not can_start:
            active_desc = running_job.platform_label if running_job is not None else "Background job"
            messagebox.showinfo(
                "Optimisation Already Running",
                f"An optimisation is already running ({active_desc}).\n\n"
                "Only one optimisation runs at a time so CPU cores and progress tracking stay fast and uncluttered.\n"
                "Pause, cancel, or wait for the active optimisation to finish first.",
                parent=self.host_window,
            )
            return
        mgr.dismiss_if_finished()

        self._dismiss_order_popup()
        self._on_dimension_edit()
        self._on_cycles_edit()
        if self.L.num_disps == 0:
            messagebox.showinfo(
                "No Dispensers",
                "Place at least 1 dispenser on the grid to specify how many dispensers to optimise.",
                parent=self.host_window,
            )
            return

        # Sync latest scalar slider/input state before freezing
        if self._disable_bm_check or bool(self.disable_bm_check_var.get()):
            self.L.min_net_bm = None
        else:
            slider_net = self._slider_net_bm()
            if self.L.min_net_bm is None:
                self.L.min_net_bm = slider_net
            elif abs(slider_net - self._quantize_bm_step(self.L.min_net_bm)) >= 0.025:
                self.L.min_net_bm = slider_net

        # Brute Force reuses the Branch-and-Bound pipeline (same progress/results plumbing) with pruning off.
        mode = self._effective_optimiser()
        brute_force = mode == OPTIMISER_BRUTE
        chosen_mode = OPTIMISER_BNB if brute_force else mode
        eff_solver = self._effective_solver()
        # Brute Force and Annealing have Warped maths; Branch-and-Bound is Crimson only
        eval_nylium = CRIMSON if mode == OPTIMISER_BNB else self.L.nylium_type
        L_opt = PlayerlessCore(
            num_disps=self.L.num_disps,
            disp_coords=[d.copy() for d in self.L.disp_coords],
            size=Dimensions(self.L.size.length, self.L.size.width),
            nylium_type=eval_nylium,
            cycles=self.L.cycles,
            blocked_blocks=list(self.L.blocked_blocks),
            wb_per_fungus=self.L.wb_per_fungus,
            blast_chamber_effic=self.L.blast_chamber_effic,
            run_time=self.L.run_time,
            additional_property=False,
            solver_type=eff_solver,
            optimiser_mode=chosen_mode,
            min_net_bm=self.L.min_net_bm,
            no_clear_blocks=list(self.L.no_clear_blocks),
            post_growth_cycles=self.L.post_growth_cycles,
            reset_ticks=self.L.reset_ticks,
            wart_occlusion=self.L.wart_occlusion,
            root_popping=self.L.root_popping,
            overhead_occluded_layers=self.L.overhead_occluded_layers,
        )
        # Locks and the dispenser range only count with the v1.1.0 features on
        active_range = self._active_range()
        if active_range:
            L_opt.min_disps, L_opt.max_disps = active_range
        for dispenser in L_opt.disp_coords:
            if not self._features_on():
                dispenser.pin = PIN_FREE
        restricted = bool(active_range) or any(d.pin for d in L_opt.disp_coords)

        if chosen_mode == OPTIMISER_BNB:
            feasible, reason = check_bnb_feasibility(L_opt, brute_force)
            if not feasible:
                use_sa = messagebox.askyesno(
                    "Branch-and-Bound Not Applicable",
                    f"{_i18n.tr(reason)}\n\nRun Simulated Annealing for {self.run_time_label_var.get()} instead?",
                    parent=self.host_window,
                )
                if not use_sa:
                    return
                chosen_mode = OPTIMISER_SA
                eval_nylium = self.L.nylium_type
                L_opt = replace(L_opt, nylium_type=eval_nylium, optimiser_mode=OPTIMISER_SA)

        # Cleared states are only searched when the box is ticked, whatever is on the grid
        if not self._search_cleared():
            for dispenser in L_opt.disp_coords:
                if dispenser.pin == PIN_FREE:  # a locked dispenser keeps the type it was placed with
                    dispenser.cleared = UNCLEARED

        # Exact Tracking scores a layout too big for it 0, so a search among only those would find nothing
        emptiest = [replace(d, cleared=UNCLEARED) if d.pin == PIN_FREE else d for d in L_opt.disp_coords]
        layouts = [emptiest]
        if chosen_mode == OPTIMISER_BNB and self._search_cleared():  # these stop partway on one too big
            layouts.append([replace(d, cleared=CLEARED) if d.pin == PIN_FREE else d for d in L_opt.disp_coords])
        reason = next(filter(None, (unsupported_model_reason(
            L_opt.size.length, L_opt.size.width, eval_nylium, eff_solver, disps, L_opt.blocked_blocks,
            wart_occlusion=L_opt.wart_occlusion) for disps in layouts)), "")
        if reason:
            messagebox.showinfo("Foliage model unavailable for this layout", reason, parent=self.host_window)
            return

        self._cancel_event = threading.Event()
        self._pause_event = threading.Event()
        self._progress_queue = queue.Queue()
        self._is_paused = False
        self._opt_start_time = time.monotonic()
        self._paused_total_sec = 0.0
        self._pause_started_at = None
        self._active_run_time = max(1, int(L_opt.run_time))
        self._active_opt_mode = chosen_mode
        self._active_brute_force = brute_force and chosen_mode == OPTIMISER_BNB
        self._last_progress_item = None

        warped_prefix = "Using native Warped evaluation \u2022 " if self.L.nylium_type == WARPED else ""
        gpu_wanted = chosen_mode == OPTIMISER_BNB and self._gpu_would_take(
            L_opt, brute_force, self._search_cleared())
        if chosen_mode == OPTIMISER_BNB:
            status = gpu_scoring.gpu_status_if_ready() if gpu_wanted else None  # never waits
            on_gpu = " on the GPU" if status is not None and status.available else ""
            start_text = f"{warped_prefix}Starting " + (
                "Brute Force" if brute_force else "Branch-and-Bound (Exact)") + f"{on_gpu}..."
        else:
            start_text = f"{warped_prefix}Starting Simulated Annealing ({self.run_time_label_var.get()})..."
        self.progress_pct_var.set(0.0)
        self.progress_text_var.set(start_text)
        self._hide_alt_progress()

        nylium_word = "Warped" if self.L.nylium_type == WARPED else "Crimson"
        mode_word = ("Brute Force" if brute_force else "BnB") if chosen_mode == OPTIMISER_BNB else "Annealing"
        job = BackgroundOptimisationJob(
            job_id=mgr.next_job_id(),
            session_key="embedded" if self.embedded else f"window:{self.window_id}",
            embedded=bool(self.embedded),
            platform_label=f"{self.L.size.length}x{self.L.size.width} {nylium_word} \u2022 {mode_word}",
            chosen_mode=chosen_mode,
            brute_force=self._active_brute_force,
            eval_nylium=int(eval_nylium),
            nylium_type=int(self.L.nylium_type),
            include_cleared=self._search_cleared(),
            cancel_event=self._cancel_event,
            pause_event=self._pause_event,
            progress_queue=self._progress_queue,
            start_time=self._opt_start_time,
            active_run_time=self._active_run_time,
            last_text=start_text,
        )
        job.live_feed = LiveFeed(max(L_opt.num_disps, active_range[1] if active_range else 0), L_opt.size.width)
        job.view_info = {
            "length": L_opt.size.length, "width": L_opt.size.width, "nylium": int(L_opt.nylium_type),
            "cycles": int(L_opt.cycles), "solver": eff_solver, "blocked": list(L_opt.blocked_blocks),
            "start": [(d.row, d.col, d.cleared == CLEARED) for d in self.L.disp_coords],
            "locks": {(d.row, d.col): int(d.pin) for d in L_opt.disp_coords if d.pin},
            "bm_limit": L_opt.min_net_bm,
            "post_growth_cycles": L_opt.post_growth_cycles,
            "wart_occlusion": L_opt.wart_occlusion, "root_popping": L_opt.root_popping,
        }
        # a starting layout below the Net Bone Meal minimum isn't a fair thing to compare the result with
        limit = job.view_info["bm_limit"]
        if limit is not None and job.view_info["start"]:
            start_core = replace(L_opt, disp_coords=list(self.L.disp_coords), num_disps=len(self.L.disp_coords))
            try:
                start = calculate_fungus_distribution(start_core)
                fair = float(start.total_des_fungi) > 1e-12 and calc_net_bm(start_core, start) >= float(limit)
            except ValueError:  # Exact Tracking can't hold it
                fair = False
            if not fair:
                job.view_info["start"] = []
        job.trace = SearchTrace(limit, L_opt.size.length * L_opt.size.width)
        self._close_live_view()
        self._active_job = job
        mgr.register_job(job)

        self._set_running_ui_state(True)

        pq = self._progress_queue
        cancel_ev = self._cancel_event
        pause_ev = self._pause_event

        def _on_bnb_progress(checked: int, total: int, best_val: float, pruned: int):
            pq.put(("progress", "bnb", checked, total, best_val, pruned))

        def _on_device(label: str):
            # called in the worker thread, so asking for the status may wait there
            failed = label == "CPU" and job.device.startswith("GPU")  # the GPU stopped part way through
            job.device = label
            if failed:
                job.gpu_notice = "GPU unavailable (it stopped working), using the CPU"
            elif label == "CPU" and gpu_wanted:
                status = gpu_scoring.gpu_status_if_ready()
                if status is None:
                    job.gpu_notice = "GPU still starting up, using the CPU"
                elif not status.available:
                    job.gpu_notice = f"GPU unavailable ({status.reason}), using the CPU"

        def _on_sa_progress(checked: int, total: int, best_val: float):
            pq.put(("progress", "sa", checked, total, best_val, 0))

        def _on_alt_progress(pct: float, checked: int, total: int, found: int):
            pq.put(("alt_progress", int(checked), int(total), int(found), float(pct)))

        def _worker():
            try:
                search_cleared = bool(job.include_cleared)
                solver_candidates: List[Dispenser] = []
                if chosen_mode == OPTIMISER_BNB:
                    best_coords, best_val, count = self._call_with_supported_kwargs(
                        optimise_bnb,
                        L_opt,
                        progress_callback=_on_bnb_progress,
                        cancel_event=cancel_ev,
                        pause_event=pause_ev,
                        include_cleared=search_cleared,
                        candidate_out=solver_candidates,
                        brute_force=brute_force,
                        live=job.live_feed,
                        own_process=True,
                        device_callback=_on_device,
                    )
                else:
                    best_coords, best_val, count = self._call_with_supported_kwargs(
                        start_optimisation,
                        L_opt,
                        solver_type=L_opt.solver_type,
                        eval_nylium_type=eval_nylium,
                        progress_callback=_on_sa_progress,
                        cancel_event=cancel_ev,
                        pause_event=pause_ev,
                        include_cleared=search_cleared,
                        candidate_out=solver_candidates,
                        live=job.live_feed,
                    )
                alt_count = None
                unique_layouts = None
                # other layouts that score the same are found by moving things about, which would undo locks
                # and the dispenser range, so then only the winner is kept
                if best_coords and not cancel_ev.is_set() and not restricted:
                    if chosen_mode == OPTIMISER_SA:
                        pq.put(("alt_progress", 0, 0, 0, 0.0))
                    L_viable = self._viable_coords_layout(L_opt, chosen_mode)
                    tol = _settings_mod.get_alt_layout_tolerance() if chosen_mode == OPTIMISER_SA else OPTIMAL_TOL_EXACT
                    all_metrics = None
                    try:
                        discover_fn = getattr(_discovery_mod, "discover_optimal_layouts", None)
                        if callable(discover_fn):
                            all_metrics, unique_layouts = self._call_with_supported_kwargs(
                                discover_fn,
                                L_viable,
                                best_coords,
                                best_val,
                                seed_layouts=solver_candidates,
                                tol=tol,
                                cancel_event=cancel_ev,
                                progress_callback=_on_alt_progress if chosen_mode == OPTIMISER_SA else None,
                            )
                    except Exception:
                        all_metrics = None
                        unique_layouts = None
                    try:
                        alt_count = self._call_with_supported_kwargs(
                            output_viable_coords,
                            L_viable,
                            best_coords,
                            best_val,
                            metrics_override=all_metrics,
                            tol=tol,
                        )
                    except Exception:
                        alt_count = None
                    if not unique_layouts:
                        try:
                            collect_fn = getattr(_discovery_mod, "collect_viable_coords", None) or collect_viable_coords
                            filter_fn = getattr(_symmetry_mod, "filter_unique_d4_layouts", None) or filter_unique_d4_layouts
                            if callable(collect_fn) and callable(filter_fn):
                                collected = collect_fn(L_viable, best_coords, best_val, time_budget_sec=2.0, tol=tol)
                                metrics_list = (
                                    collected[0]
                                    if isinstance(collected, tuple) and len(collected) >= 1 and isinstance(collected[0], list)
                                    else collected
                                )
                                unique_layouts = self._call_with_supported_kwargs(
                                    filter_fn, metrics_list, L_viable.size, blocked=L_viable.blocked_blocks)
                        except Exception:
                            unique_layouts = None
                    if not unique_layouts:
                        unique_layouts = self._fallback_unique_d4_layouts(best_coords, best_val)
                pq.put(("done", chosen_mode, best_coords, best_val, count, alt_count, unique_layouts, cancel_ev.is_set(), None))
            except Exception as exc:
                pq.put(("done", chosen_mode, [], 0.0, 0, None, None, cancel_ev.is_set(), exc))

        self._worker_thread = threading.Thread(target=_worker, daemon=True)
        job.worker_thread = self._worker_thread
        self._worker_thread.start()
        self._record_trace(job, self.host_window._root())
        self._poll_job = self.host_window.after(60, self._poll_optimise_queue)
        if bool(self.auto_live_view_var.get()):
            self.show_live_view()

    def _record_trace(self, job, root):
        """Note where the search is every so often. Runs on the root window, so it outlives this view."""
        alive = getattr(job.worker_thread, "is_alive", lambda: False)()
        searching = alive and job.status in ("running", "paused")
        job.trace.record(job.live_feed, job.active_elapsed_seconds(), dots=searching and not job.is_paused)
        if searching:
            root.after(TRACE_MS, self._record_trace, job, root)

    def show_live_view(self, job=None):
        """Open (or bring forward) the window showing what the running search is looking at."""
        job = job or self._active_job
        if self._live_view is not None and self._live_view.exists():
            self._live_view.win.lift()
        elif job is not None and job.live_feed is not None:
            self._live_view = LiveViewWindow(self, job)

    def _popup_parent(self):
        """The window a popup about a finished search opens over: whichever was being used."""
        view = self._live_view
        parent = self.host_window
        try:
            top = parent.winfo_toplevel()
            if str(top.state()) == "iconic":  # a window minimised while the search ran comes back to show its result
                top.deiconify()
        except (AttributeError, tk.TclError):
            pass
        if view is not None and view.exists() and getattr(self, "_live_view_in_front", False):
            parent = view.win
        try:
            parent.lift()  # the popup then sits on top of it, with the other window underneath
        except (AttributeError, tk.TclError):
            pass
        return parent

    def _close_live_view(self):
        if self._live_view is not None:
            self._live_view.close()
            self._live_view = None

    def _show_alt_progress(self, pct: float, text: str) -> None:
        if not self._alt_progress_visible:
            try:
                self.alt_progress_frame.pack(fill=tk.X, pady=(self._pad(2), 0))
            except Exception:
                pass
            self._alt_progress_visible = True
        self.alt_progress_pct_var.set(min(100.0, max(0.0, float(pct))))
        self.alt_progress_text_var.set(str(text))

    def _hide_alt_progress(self) -> None:
        if self._alt_progress_visible:
            try:
                self.alt_progress_frame.pack_forget()
            except Exception:
                pass
            self._alt_progress_visible = False
        self.alt_progress_pct_var.set(0.0)
        self.alt_progress_text_var.set("")

    def _reset_progress(self) -> None:
        """Back to the ready state, once the last search's result no longer matches the grid."""
        if self._is_optimising:  # running or paused
            return
        self.progress_pct_var.set(0.0)
        self.progress_text_var.set("Ready.")
        self._hide_alt_progress()

    def _active_elapsed_seconds(self) -> float:
        now = time.monotonic()
        paused_extra = (now - self._pause_started_at) if self._pause_started_at is not None else 0.0
        return max(0.0, now - self._opt_start_time - self._paused_total_sec - paused_extra)

    def _format_progress_status(self, item: tuple) -> Tuple[float, str]:
        _, mode, checked, total, best_val, pruned = item
        pct = (100.0 * checked / total) if total > 0 else 0.0
        elapsed = self._active_elapsed_seconds()
        el_int = int(elapsed)
        elapsed_str = f"{el_int}s" if el_int < 60 else f"{el_int // 60}m {el_int % 60}s"

        if mode == "bnb":
            if checked > 0 and total > checked and elapsed >= 0.2:
                rem_sec = (total - checked) / (checked / elapsed)
                eta_str = format_eta(rem_sec)
            elif total > 0 and checked >= total:
                eta_str = "~0s left"
            else:
                eta_str = "estimating..."
        else:
            rem_sec = max(0.0, self._active_run_time - elapsed)
            eta_str = format_eta(rem_sec)

        paused_prefix = "Paused \u2022 " if self._is_paused else ""
        head = paused_prefix
        if mode == "bnb":  # named on a line of its own, as the start and finish lines name it
            head += ("Brute Force" if self._active_brute_force else "Branch-and-Bound (Exact)") + "\n"
        if mode == "bnb" and not self._active_brute_force:
            text = (
                f"{head}Checked {checked:,} / {total:,} positions ({pct:.1f}%)  \u2022  "
                f"{elapsed_str} elapsed, {eta_str}  \u2022  Pruned: {pruned:,}  \u2022  Best: {best_val:.5f}"
            )
        else:
            text = (
                f"{head}Checked {checked:,} / ~{total:,} layouts ({pct:.1f}%)  \u2022  "
                f"{elapsed_str} elapsed, {eta_str}  \u2022  Best: {best_val:.5f}"
            )
        return min(100.0, pct), text

    def toggle_pause_optimisation(self):
        """Pause or resume the active optimisation worker without losing elapsed/ETA accuracy."""
        if not self._is_optimising or self._pause_event is None:
            return
        if self._active_job is not None:
            job = get_optimiser_manager().toggle_pause(self._active_job)
            if job is None and self._active_job.status == "paused":
                messagebox.showinfo(
                    "Optimisation Already Running",
                    "Another optimisation is running, so this one can't resume yet.\n\n"
                    "Pause it, cancel it or wait for it to finish first.",
                    parent=self.host_window,
                )
            if job is not None:
                self._is_paused = job.is_paused
                self._paused_total_sec = job.paused_total_sec
                self._pause_started_at = job.pause_started_at
                self._configure_pause_button("paused" if job.is_paused else "active")
                self.progress_pct_var.set(job.last_pct)
                self.progress_text_var.set(job.last_text)
            return
        if self._pause_event.is_set():
            if self._pause_started_at is not None:
                self._paused_total_sec += max(0.0, time.monotonic() - self._pause_started_at)
                self._pause_started_at = None
            self._is_paused = False
            self._pause_event.clear()
            self._configure_pause_button("active")
            if self._last_progress_item is not None:
                pct, text = self._format_progress_status(self._last_progress_item)
                self.progress_pct_var.set(pct)
                self.progress_text_var.set(text)
            else:
                self.progress_text_var.set("Resuming optimisation...")
        else:
            self._pause_started_at = time.monotonic()
            self._is_paused = True
            self._pause_event.set()
            self._configure_pause_button("paused")
            if self._last_progress_item is not None:
                pct, text = self._format_progress_status(self._last_progress_item)
                self.progress_pct_var.set(pct)
                self.progress_text_var.set(text)
            else:
                self.progress_text_var.set("Paused \u2022 Optimisation paused...")

    def request_cancel(self):
        """The Cancel buttons: the first click asks, a second one soon after cancels."""
        if not self._is_optimising:
            return
        if self.cancel_armed():
            self._disarm_cancel()
            self.cancel_optimisation()
            return
        self._disarm_cancel()
        self._cancel_armed_until = time.monotonic() + CANCEL_CONFIRM_SEC
        self.cancel_prompt.pack(fill=tk.X, after=self.cancel_button.master)
        self._cancel_disarm_job = self.host_window.after(int(CANCEL_CONFIRM_SEC * 1000), self._disarm_cancel)

    def cancel_now(self, _event=None):
        """Shift+click on a Cancel button."""
        if self._is_optimising:
            self._disarm_cancel()
            self.cancel_optimisation()
        return "break"  # so the click doesn't also count as an ordinary one

    def cancel_armed(self) -> bool:
        return time.monotonic() < self._cancel_armed_until

    def _disarm_cancel(self):
        self._cancel_armed_until = 0.0
        if self._cancel_disarm_job is not None:
            try:
                self.host_window.after_cancel(self._cancel_disarm_job)
            except Exception:
                pass
            self._cancel_disarm_job = None
        try:
            self.cancel_prompt.pack_forget()
        except Exception:
            pass

    def cancel_optimisation(self):
        """Request early cancellation of a running optimisation."""
        self._close_live_view()  # cancelled, so there's nothing left to watch (finished runs keep it open)
        if self._active_job is not None:
            get_optimiser_manager().cancel_active(self._active_job)
            self._is_paused = False
            self._pause_started_at = None
            self.progress_text_var.set("Cancelling optimisation...")
            self._configure_pause_button("idle")
            self.cancel_button.configure(state=tk.DISABLED, cursor="arrow")
            return
        if self._cancel_event is not None:
            self._cancel_event.set()
            if self._pause_event is not None:
                self._pause_event.clear()
            self._is_paused = False
            self._pause_started_at = None
            self.progress_text_var.set("Cancelling optimisation...")
            self._configure_pause_button("idle")
            self.cancel_button.configure(state=tk.DISABLED, cursor="arrow")

    def _poll_optimise_queue(self):
        self._poll_job = None
        if self._cleaned_up or self._progress_queue is None:
            return

        if self._active_job is not None:
            job, latest_progress, done_payload = get_optimiser_manager().poll_job(finalize_done=True, job=self._active_job)
            if job is not None:
                self._last_progress_item = job.last_progress_item
                if job.alt_active:
                    self.progress_pct_var.set(100.0)
                    self.progress_text_var.set(job.last_text)
                    self._show_alt_progress(job.alt_pct, job.alt_text)
                elif latest_progress is not None or (job.last_progress_item is not None and not self._is_paused and done_payload is None):
                    self.progress_pct_var.set(job.last_pct)
                    self.progress_text_var.set(job.last_text)
            if done_payload is not None:
                self._finish_optimisation(done_payload)
                return
            if not self._cleaned_up:
                self._poll_job = self.host_window.after(60, self._poll_optimise_queue)
            return

        done_payload = None
        latest_progress = None
        latest_alt = None
        while True:
            try:
                item = self._progress_queue.get_nowait()
            except queue.Empty:
                break
            if item[0] == "progress":
                latest_progress = item
                self._last_progress_item = item
            elif item[0] == "alt_progress":
                latest_alt = item
            elif item[0] == "done":
                done_payload = item

        if latest_alt is not None:
            alt_pct, alt_text = BackgroundOptimisationJob.format_alt_progress_status(latest_alt)
            self.progress_pct_var.set(100.0)
            self.progress_text_var.set("Annealing complete — checking for other optimal layouts...")
            self._show_alt_progress(alt_pct, alt_text)
        elif latest_progress is not None:
            pct, text = self._format_progress_status(latest_progress)
            self.progress_pct_var.set(pct)
            self.progress_text_var.set(text)
        elif self._last_progress_item is not None and not self._is_paused and done_payload is None:
            pct, text = self._format_progress_status(self._last_progress_item)
            self.progress_pct_var.set(pct)
            self.progress_text_var.set(text)

        if done_payload is not None:
            self._finish_optimisation(done_payload)
            return

        if not self._cleaned_up:
            self._poll_job = self.host_window.after(60, self._poll_optimise_queue)

    def _finish_optimisation(self, done_payload):
        _, mode, best_coords, best_val, count, alt_count, unique_layouts, was_cancelled, error = done_payload
        self._last_alt_placements_text = getattr(alt_count, "text", "")
        if self._active_job is not None:
            get_optimiser_manager().mark_delivered(self._active_job)
            self._active_job = None
        self._set_running_ui_state(False)
        self._worker_thread = None

        if error is not None:
            self._hide_alt_progress()
            self.progress_pct_var.set(0.0)
            self.progress_text_var.set(f"Optimisation error: {error}")
            messagebox.showwarning("Optimisation Error", str(error), parent=self._popup_parent())
            return

        if not best_coords or len(best_coords) == 0:
            self._hide_alt_progress()
            self.progress_pct_var.set(0.0)
            msg = (
                "Cancelled before a feasible layout was found."
                if was_cancelled
                else "No layout found that meets the minimum Net Bone Meal."
            )
            self.progress_text_var.set(msg)
            messagebox.showinfo("Optimisation Notice", msg, parent=self._popup_parent())
            return

        self.progress_pct_var.set(100.0 if not was_cancelled else self.progress_pct_var.get())
        self.L.disp_coords = [
            Dispenser(d.row, d.col, time.time() + i * 1e-4, d.cleared, d.pin) for i, d in enumerate(best_coords)
        ]
        self.L.num_disps = len(self.L.disp_coords)
        self._refresh_grid_tile_images()
        self.recalculate_all()
        self._record_last_optimal_layouts(
            unique_layouts or self._fallback_unique_d4_layouts(best_coords, best_val),
            best_val,
        )

        unit_word = "positions" if mode == OPTIMISER_BNB and not self._active_brute_force else "layouts"
        if was_cancelled:
            self._hide_alt_progress()
            self.progress_text_var.set(
                f"Cancelled after {count:,} {unit_word} — applied best found ({best_val:.5f})"
            )
        else:
            mode_name = "BnB" if mode == OPTIMISER_BNB else "Annealing"
            if mode == OPTIMISER_BNB and self._active_brute_force:
                mode_name = "Brute Force"
            self.progress_text_var.set(
                f"{mode_name} complete: {count:,} {unit_word} checked, best {best_val:.5f}"
            )
            if mode == OPTIMISER_SA:
                n_u = len(unique_layouts) if unique_layouts is not None else (int(alt_count) if alt_count is not None else 1)
                ver_word = "layout" if n_u == 1 else "layouts"
                self._show_alt_progress(
                    100.0,
                    f"Search finished: {n_u:,} unique optimal {ver_word} found.",
                )
            else:
                self._hide_alt_progress()
            if alt_count is not None:
                self.print_viable_coords(alt_count, unique_layouts=unique_layouts, optimal_fungi=best_val,
                                         annealed=mode == OPTIMISER_SA)
