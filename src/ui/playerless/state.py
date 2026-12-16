import math
import time
from src.core.constants import (
    CRIMSON,
    DEFAULT_OPTIMISER,
    DEFAULT_SOLVER,
    OPTIMISER_DISPLAY_NAMES,
    SOLVER_DISPLAY_NAMES,
    UNCLEARED,
    WARPED,
    WARTS_PER_BM,
)
from src.core.data_classes import (
    Dimensions,
    Dispenser,
)
from typing import Optional
from .constants import (
    BM_SLIDER_MAX,
    BM_SLIDER_MIN,
    BM_SLIDER_STEP,
    MAX_SIDE_LEN,
    NET_BM_DEFAULT,
    SLIDER_MAX_CYCLES,
    UNCONSTRAINED_WB_THRESHOLD,
    WB_THRESHOLD_MAX,
    WB_THRESHOLD_MIN,
)


from src import i18n as _i18n


class StateMixin:
    def _apply_saved_state(self, saved_state: Optional[dict]):
        """Restore layout parameters and UI preferences from a saved state dict."""
        if not isinstance(saved_state, dict):
            return
        raw_size = saved_state.get("size")
        if isinstance(raw_size, Dimensions):
            rows, cols = raw_size.length, raw_size.width
        elif isinstance(raw_size, (tuple, list)) and len(raw_size) >= 2:
            rows, cols = raw_size[0], raw_size[1]
        elif isinstance(raw_size, dict):
            rows = raw_size.get("length", self.L.size.length)
            cols = raw_size.get("width", self.L.size.width)
        else:
            rows, cols = self.L.size.length, self.L.size.width
        rows = max(1, min(MAX_SIDE_LEN, int(rows)))
        cols = max(1, min(MAX_SIDE_LEN, int(cols)))
        self.L.size = Dimensions(rows, cols)

        if "cycles" in saved_state and saved_state["cycles"] is not None:
            self.L.cycles = max(1, min(SLIDER_MAX_CYCLES, int(saved_state["cycles"])))
        if "nylium_type" in saved_state and saved_state["nylium_type"] is not None:
            self.L.nylium_type = WARPED if int(saved_state["nylium_type"]) == WARPED else CRIMSON
        if "wb_per_fungus" in saved_state and saved_state["wb_per_fungus"] is not None:
            self.L.wb_per_fungus = max(20.0, round(float(saved_state["wb_per_fungus"]), 1))
        if "min_net_bm" in saved_state:
            raw_min_net = saved_state["min_net_bm"]
            self.L.min_net_bm = None if raw_min_net is None else round(float(raw_min_net), 2)
        elif "wb_per_fungus" in saved_state and saved_state["wb_per_fungus"] is not None:
            self.L.min_net_bm = None if float(self.L.wb_per_fungus) >= UNCONSTRAINED_WB_THRESHOLD else NET_BM_DEFAULT
        if "disable_bm_check" in saved_state and saved_state["disable_bm_check"] is not None:
            self._disable_bm_check = bool(saved_state["disable_bm_check"])
            if self._disable_bm_check:
                self.L.min_net_bm = None
        else:
            self._disable_bm_check = self.L.min_net_bm is None
        if not self._disable_bm_check and self.L.min_net_bm is not None:
            self._last_bm_cap = float(self.L.min_net_bm)
        if "blast_chamber_effic" in saved_state and saved_state["blast_chamber_effic"] is not None:
            self.L.blast_chamber_effic = max(0.0, min(1.0, float(saved_state["blast_chamber_effic"])))
            # older states have no flag: anything but the old 100% default was set by hand
            self._bce_manual = bool(saved_state.get("bc_effic_manual", abs(self.L.blast_chamber_effic - 1.0) > 1e-9))
        if "run_time" in saved_state and saved_state["run_time"] is not None:
            self.L.run_time = max(1, int(saved_state["run_time"]))
        self._rt_manual = bool(saved_state.get("run_time_manual", False))
        if "solver_type" in saved_state:
            self.L.solver_type = self._normalize_solver(saved_state["solver_type"])
        if "optimiser_mode" in saved_state:
            self.L.optimiser_mode = self._normalize_optimiser(saved_state["optimiser_mode"])

        if "blocked_blocks" in saved_state and saved_state["blocked_blocks"] is not None:
            self.L.blocked_blocks = [
                (int(b[0]), int(b[1]))
                for b in saved_state["blocked_blocks"]
                if isinstance(b, (tuple, list)) and len(b) >= 2 and 0 <= int(b[0]) < rows and 0 <= int(b[1]) < cols
            ]

        if "no_clear_blocks" in saved_state and saved_state["no_clear_blocks"] is not None:
            self.L.no_clear_blocks = [
                (int(b[0]), int(b[1]))
                for b in saved_state["no_clear_blocks"]
                if isinstance(b, (tuple, list)) and len(b) >= 2 and 0 <= int(b[0]) < rows and 0 <= int(b[1]) < cols
            ]
        if "post_growth_cycles" in saved_state:
            raw_pg = saved_state["post_growth_cycles"]
            self.L.post_growth_cycles = None if raw_pg is None else max(0, int(raw_pg))
        if "reset_ticks" in saved_state and saved_state["reset_ticks"] is not None:
            self.L.reset_ticks = max(4, min(60, int(saved_state["reset_ticks"])))
        for bkey in ("wart_occlusion", "root_popping"):
            if bkey in saved_state and saved_state[bkey] is not None:
                setattr(self.L, bkey, bool(saved_state[bkey]))
        if "overhead_occluded_layers" in saved_state and saved_state["overhead_occluded_layers"] is not None:
            self.L.overhead_occluded_layers = max(0, min(2, int(saved_state["overhead_occluded_layers"])))

        if "disp_coords" in saved_state and saved_state["disp_coords"] is not None:
            restored_disps = []
            base_ts = time.time()
            for idx, item in enumerate(saved_state["disp_coords"]):
                if isinstance(item, Dispenser):
                    d = item.copy()
                elif isinstance(item, dict):
                    d = Dispenser(
                        int(item["row"]),
                        int(item["col"]),
                        float(item.get("timestamp", base_ts + idx * 1e-4)),
                        int(item.get("cleared", UNCLEARED)),
                        int(item.get("pin", 0)),
                    )
                elif isinstance(item, (tuple, list)) and len(item) >= 4:
                    d = Dispenser(int(item[0]), int(item[1]), float(item[2]), int(item[3]),
                                  int(item[4]) if len(item) >= 5 else 0)
                elif isinstance(item, (tuple, list)) and len(item) >= 2:
                    clr = int(item[2]) if len(item) >= 3 else UNCLEARED
                    d = Dispenser(int(item[0]), int(item[1]), base_ts + idx * 1e-4, clr)
                else:
                    continue
                if 0 <= d.row < rows and 0 <= d.col < cols:
                    restored_disps.append(d)
            restored_disps.sort(key=lambda d: d.timestamp)
            self.L.disp_coords = restored_disps
            self.L.num_disps = len(restored_disps)

        self.L.min_disps = None if saved_state.get("min_disps") is None else int(saved_state["min_disps"])
        self.L.max_disps = None if saved_state.get("max_disps") is None else int(saved_state["max_disps"])

        if "dp" in saved_state and saved_state["dp"] is not None and self._get_pref("decimal_places", None) is None:
            self._dp_value = max(1, min(5, int(saved_state["dp"])))
        if "_warped_notice_hidden" in saved_state or "warped_notice_hidden" in saved_state:
            hidden_val = saved_state.get("_warped_notice_hidden", saved_state.get("warped_notice_hidden"))
            self._warped_notice_hidden = bool(hidden_val)
        if "_grid_zoom" in saved_state or "grid_zoom" in saved_state:
            zoom_val = saved_state.get("_grid_zoom", saved_state.get("grid_zoom"))
            if zoom_val is not None:
                self._grid_zoom = round(max(0.5, min(2.0, float(zoom_val))), 2)
        if "include_cleared" in saved_state and saved_state["include_cleared"] is not None:
            self._include_cleared = bool(saved_state["include_cleared"])
        if (
            self._get_pref("hide_wb_in_outputs", None) is None
            and "show_wb_in_outputs" in saved_state
            and saved_state["show_wb_in_outputs"] is not None
        ):
            self._show_wb_in_outputs = bool(saved_state["show_wb_in_outputs"])
        if isinstance(saved_state.get("last_optimal_snapshot"), dict):
            snap = saved_state["last_optimal_snapshot"]
            if snap.get("layouts"):
                self._last_optimal_snapshot = snap

    def _open_windows(self) -> list:
        """Which of the tool's extra windows are open, so coming back to the tool can reopen them."""
        def is_open(win):
            try:
                return win is not None and bool(win.winfo_exists())
            except Exception:
                return False

        open_now = []
        if is_open(self._optimal_gallery_win):
            open_now.append("gallery")
        view = self._live_view
        if view is not None and view.exists() and self._active_job is not None:  # a finished search has nothing to rebuild it from
            open_now.append("live_view")
        return open_now

    def get_state(self) -> dict:
        """Return a serialisable snapshot of layout parameters and UI preferences."""
        try:
            dp = max(1, min(5, int(self.dp_var.get())))
        except Exception:
            dp = self._dp_value
        return {
            "size": (int(self.L.size.length), int(self.L.size.width)),
            "cycles": int(self.L.cycles),
            "nylium_type": int(self.L.nylium_type),
            "disp_coords": [
                (int(d.row), int(d.col), float(d.timestamp), int(d.cleared)) + ((int(d.pin),) if d.pin else ())
                for d in self.L.disp_coords
            ],
            "min_disps": self.L.min_disps,
            "max_disps": self.L.max_disps,
            "blocked_blocks": [(int(b[0]), int(b[1])) for b in self.L.blocked_blocks],
            "no_clear_blocks": [(int(b[0]), int(b[1])) for b in self.L.no_clear_blocks],
            "wb_per_fungus": float(self.L.wb_per_fungus),
            "min_net_bm": None if self.L.min_net_bm is None else float(self.L.min_net_bm),
            "post_growth_cycles": self.L.post_growth_cycles,
            "reset_ticks": int(self.L.reset_ticks),
            "wart_occlusion": bool(self.L.wart_occlusion),
            "root_popping": bool(self.L.root_popping),
            "overhead_occluded_layers": int(self.L.overhead_occluded_layers),
            "disable_bm_check": bool(self._disable_bm_check),
            "blast_chamber_effic": float(self.L.blast_chamber_effic),
            "bc_effic_manual": bool(self._bce_manual),
            "run_time": int(self.L.run_time),
            "run_time_manual": self._rt_manual,
            "solver_type": self._normalize_solver(self.L.solver_type),
            "optimiser_mode": self._normalize_optimiser(self.L.optimiser_mode),
            "dp": dp,
            "_warped_notice_hidden": bool(self._warped_notice_hidden),
            "show_wb_in_outputs": bool(self._show_wb_in_outputs),
            "_grid_zoom": float(self._grid_zoom),
            "include_cleared": bool(self._include_cleared),
            "last_optimal_snapshot": self._last_optimal_snapshot,
            "open_windows": self._open_windows(),
            "status_message": _i18n.english_of(self.progress_text_var),
        }

    @staticmethod
    def _quantize_bm_step(bm_val: float) -> float:
        # half-up to the nearest step (plain round() goes to even, so 1.025 would land on 1.00 instead of 1.05)
        snapped = round(math.floor(float(bm_val) / BM_SLIDER_STEP + 0.5 + 1e-9) * BM_SLIDER_STEP, 2)
        return max(BM_SLIDER_MIN, min(BM_SLIDER_MAX, snapped))

    @staticmethod
    def _wb_to_bm(wb_val: float) -> float:
        wb = float(wb_val)
        if wb <= WB_THRESHOLD_MIN + 1e-6:
            return BM_SLIDER_MIN
        if wb >= WB_THRESHOLD_MAX - 1e-6:
            return BM_SLIDER_MAX
        return max(BM_SLIDER_MIN, min(BM_SLIDER_MAX, round(wb / WARTS_PER_BM, 2)))

    @staticmethod
    def _bm_to_wb(bm_val: float) -> float:
        val = round(float(bm_val), 2)
        if val <= BM_SLIDER_MIN:
            return WB_THRESHOLD_MIN
        if val >= BM_SLIDER_MAX:
            return WB_THRESHOLD_MAX
        return max(WB_THRESHOLD_MIN, min(WB_THRESHOLD_MAX, round(val * WARTS_PER_BM, 2)))

    def _on_container_destroy(self, event=None):
        if event is None or getattr(event, "widget", None) is self.container:
            self.cleanup()

    @staticmethod
    def _normalize_solver(value: Optional[str]) -> str:
        return value if value in SOLVER_DISPLAY_NAMES else DEFAULT_SOLVER

    @staticmethod
    def _normalize_optimiser(value: Optional[str]) -> str:
        return value if value in OPTIMISER_DISPLAY_NAMES else DEFAULT_OPTIMISER

    def _pad(self, base: int) -> int:
        return max(2, int(round(base * self.ui_scale)))
