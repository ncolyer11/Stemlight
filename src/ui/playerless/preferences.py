import src.ui.common.helpers as _helpers_mod
from src.core import settings as _settings_mod
from src.ui.common import colours
from src import i18n as _i18n
from src.ui.common.helpers import all_program_instances
from src.core.constants import FOLIAGE_COLLECTION_EFFIC
from src.optimiser.manager import get_optimiser_manager
import tkinter as tk
from tkinter import messagebox


class PreferencesMixin:
    def _get_pref(self, key: str, default=None):
        """Read a persistent preference via helpers.get_preference if available."""
        fn = getattr(_settings_mod, "get_preference", None)
        if callable(fn):
            try:
                return fn(key, default)
            except Exception:
                pass
        return default

    def _save_pref(self, key: str, value) -> None:
        """Persist a preference via helpers.save_preference if available."""
        fn = getattr(_settings_mod, "save_preference", None)
        if callable(fn):
            try:
                fn(key, value)
            except Exception:
                pass

    def _font_scale(self) -> float:
        fn = getattr(_helpers_mod, "get_font_scale_factor", None)
        if callable(fn):
            try:
                val = float(fn())
                if val > 0:
                    return val
            except Exception:
                pass
        return 1.0

    def _scaled_font(self, family: str, size: int, *styles):
        fn = getattr(_helpers_mod, "scaled_font", None)
        if callable(fn):
            try:
                res = fn(family, size, *styles)
                if isinstance(res, tuple):
                    return res
            except TypeError:
                try:
                    res = fn((family, size, *styles) if styles else (family, size))
                    if isinstance(res, tuple):
                        return res
                except Exception:
                    pass
            except Exception:
                pass
        scaled_size = max(7, int(round(size * self._font_scale())))
        return (family, scaled_size, *styles) if styles else (family, scaled_size)

    @staticmethod
    def _current_font_preset_title() -> str:
        fn = getattr(_helpers_mod, "get_font_size_preset", None)
        if callable(fn):
            try:
                val = str(fn()).strip().capitalize()
                if val in ("Small", "Medium", "Large"):
                    return val
            except Exception:
                pass
        return "Medium"

    def keep_windows(self):
        """Call before rebuilding the tool; the returned function(new_view) restores what was open.

        A running optimisation in a separate window is handed over to the rebuilt tool, and the
        heatmap preview and Optimal Layouts windows are reopened.
        """
        def is_open(win):
            return win is not None and bool(win.winfo_exists())

        had_preview, had_gallery = is_open(self._heatmap_preview_win), is_open(self._optimal_gallery_win)
        job = self._active_job
        hand_over = not self.embedded and job is not None and job.status in ("running", "paused")
        if hand_over:  # only an embedded tool's job survives cleanup()
            self.embedded = job.embedded = True

        def restore(view):
            app = view["app"]
            if hand_over:
                app.embedded = True
                app._reattach_background_optimisation()
                app.embedded = job.embedded = False
            if had_preview:
                app.preview_heatmap()
            if had_gallery:
                app.reopen_last_optimal_layouts()

        return restore

    def _on_select_language(self, code: str):
        if _i18n.normalise_language(code) == _i18n.get_language():
            return
        _i18n.set_language(code, persist=True)
        self.language_var.set(_i18n.get_language())
        for inst in list(all_program_instances.values()):
            fn = getattr(inst, "_on_global_pref_change", None)
            if callable(fn):
                try:
                    fn("language", _i18n.get_language())
                except Exception:
                    pass
        if _helpers_mod.request_ui_reload(self.host_window):
            return
        try:
            _helpers_mod.prompt_language_restart(self.host_window)
        except Exception:
            pass

    def _on_select_font_size(self, preset: str):
        key = str(preset).strip().lower()
        if key == _helpers_mod.get_font_size_preset():
            return
        title = key.capitalize()
        set_fn = getattr(_helpers_mod, "set_font_size_preset", None)
        if callable(set_fn):
            try:
                set_fn(key, persist=True)
            except TypeError:
                set_fn(key)
                self._save_pref("font_size", key)
            except Exception:
                pass
        else:
            self._save_pref("font_size", key)
        for inst in list(all_program_instances.values()):
            fn = getattr(inst, "_on_global_pref_change", None)
            if callable(fn):
                try:
                    fn("font_size", key)
                except Exception:
                    pass
        if _helpers_mod.request_ui_reload(self.host_window):
            return
        if self not in all_program_instances.values():
            try:
                self.font_size_var.set(title)
            except Exception:
                pass
            self._refresh_live_fonts()

    def _refresh_live_fonts(self) -> None:
        """Rescale visible UI fonts in place when the global font size preset changes."""
        new_scale = self._font_scale()
        prev_scale = getattr(self, "_font_scale_applied", new_scale) or 1.0
        self._font_scale_applied = new_scale
        self._configure_ttk_styles()
        if hasattr(self, "solver_combo"):
            self.host_window.after_idle(self._fit_right_pane_width)  # once the new fonts are in

        root_widget = getattr(self, "container", None)
        if root_widget is not None:
            stack = [root_widget]
            seen = set()
            while stack:
                w = stack.pop()
                wid = id(w)
                if wid in seen:
                    continue
                seen.add(wid)
                try:
                    children = w.winfo_children()
                    if isinstance(children, (list, tuple)):
                        stack.extend(children)
                except Exception:
                    pass
                try:
                    spec = getattr(w, "_stemlight_base_font", None)
                    if spec is None:
                        cur_font = w.cget("font")
                        if not cur_font:
                            continue
                        if isinstance(cur_font, (tuple, list)) and len(cur_font) >= 2:
                            fam = str(cur_font[0])
                            sz = abs(int(cur_font[1]))
                            extra = tuple(cur_font[2:])
                        else:
                            from tkinter import font as tkfont
                            actual = tkfont.Font(font=cur_font).actual()
                            fam = str(actual.get("family", "Segoe UI"))
                            sz = abs(int(actual.get("size", 10)))
                            extra = ()
                        base_pt = max(6.0, float(sz) / float(prev_scale))
                        spec = (fam, base_pt, extra)
                        setattr(w, "_stemlight_base_font", spec)
                    fam, base_pt, extra = spec
                    new_pt = max(7, int(round(base_pt * new_scale)))
                    w.configure(font=(fam, new_pt, *extra) if extra else (fam, new_pt))
                except Exception:
                    pass

    def _hide_warped_notice(self):
        self._warped_notice_hidden = True
        self.warped_notice_frame.grid_remove()

    def _dont_show_warped_notice_again(self):
        self._hide_warped_notice()
        self._save_pref("hide_warped_notice", True)
        self.show_warped_notice_var.set(False)

    def _toggle_show_warped_notice_pref(self):
        show = bool(self.show_warped_notice_var.get())
        self._save_pref("hide_warped_notice", not show)
        self._warped_notice_hidden = not show
        self._refresh_nylium_labels_and_notice()

    def _apply_hide_wb_in_outputs(self, hide: bool, *, refresh_ui: bool = True):
        hide = bool(hide)
        changed = (not bool(self._show_wb_in_outputs)) != hide
        self._show_wb_in_outputs = not hide
        try:
            if bool(self.hide_wb_in_outputs_var.get()) != hide:
                self.hide_wb_in_outputs_var.set(hide)
        except Exception:
            pass
        if refresh_ui and changed and not self._cleaned_up:
            try:
                self.calculate(self._last_dist_data)
                if self.D.selected_block:
                    self.display_block_info(dist_data=self._last_dist_data)
            except Exception:
                pass

    def _bm_tooltip_text(self) -> str:
        percent = _settings_mod.get_foliage_collection_effic() * 100
        return _i18n.tr(
            "Bone meal spent by the nylium dispensers that creates the fungi.\n"
            f"Factors in {percent:.1f}% of bone meal retrieved from composting excess foliage."
        )

    def _apply_foliage_collection(self):
        """Refresh everything that depends on the foliage collection percentage."""
        tooltip = getattr(self, "_bm_tooltip", None)
        if tooltip is not None:
            tooltip.tooltip_text = self._bm_tooltip_text()
        self._last_dist_data = None
        self.recalculate_all()

    def _apply_use_linear_net_bm(self, use_linear: bool, *, refresh_ui: bool = True):
        try:
            self.use_linear_net_bm_var.set(bool(use_linear))
        except Exception:
            pass
        if refresh_ui and not self._cleaned_up:
            try:
                self._refresh_bm_efficiency_band(self._last_dist_data)
            except Exception:
                pass

    def _toggle_use_linear_net_bm_pref(self):
        use_linear = bool(self.use_linear_net_bm_var.get())
        _settings_mod.set_net_bm_use_linear(use_linear)
        self._apply_use_linear_net_bm(use_linear, refresh_ui=True)

    def _prompt_foliage_collection(self):
        """Config dialog: how much of the excess foliage actually gets collected (0-100%)."""
        if self._is_optimising or get_optimiser_manager().is_running():
            messagebox.showinfo(
                "Foliage Collected",
                "Wait for the current optimisation to finish, or cancel it, before changing this.",
                parent=self.host_window,
            )
            return
        default = FOLIAGE_COLLECTION_EFFIC * 100
        dialog = tk.Toplevel(self.host_window)
        dialog.withdraw()
        _helpers_mod.set_title_and_icon(dialog, "Foliage Collected", skip_prg_name=True)
        dialog.configure(bg="#1c1c1c")
        dialog.resizable(False, False)
        tk.Label(
            dialog, text="Percentage of excess foliage collected and composted (0-100):",
            wraplength=360, justify=tk.LEFT, bg="#1c1c1c", fg="#F0F0F0", font=self._scaled_font("Segoe UI", 10),
        ).pack(padx=18, pady=(16, 8))
        value_var = tk.StringVar(master=dialog, value=f"{_settings_mod.get_foliage_collection_effic() * 100:g}")
        row = tk.Frame(dialog, bg="#1c1c1c")
        row.pack()
        entry = tk.Spinbox(
            row, from_=0, to=100, increment=0.5, width=8, justify=tk.CENTER,
            font=self._scaled_font("Segoe UI", 11),
        )
        entry.configure(textvariable=value_var)
        value_var.set(f"{_settings_mod.get_foliage_collection_effic() * 100:g}")
        entry.pack(side=tk.LEFT)
        tk.Label(row, text="%", bg="#1c1c1c", fg="#F0F0F0", font=self._scaled_font("Segoe UI", 11)).pack(side=tk.LEFT, padx=4)
        error_label = tk.Label(dialog, text="", bg="#1c1c1c", fg="#FF8080", font=self._scaled_font("Segoe UI", 9))
        error_label.pack(pady=(4, 0))

        def _accept(_event=None):
            try:
                percent = float(value_var.get().strip().rstrip("%").replace(",", "."))
            except ValueError:
                percent = None
            if percent is None or not 0 <= percent <= 100:
                error_label.configure(text="Enter a number from 0 to 100.")
                return
            dialog.destroy()
            _settings_mod.set_foliage_collection_effic(percent)  # other open windows refresh via the pref listener
            self._apply_foliage_collection()

        buttons = tk.Frame(dialog, bg="#1c1c1c")
        buttons.pack(padx=14, pady=(8, 14))
        for text, command, colour in (
            ("OK", _accept, colours.aqua_green),
            ("Cancel", dialog.destroy, colours.dark_orange),
            (f"Reset to {default:g}%", lambda: value_var.set(f"{default:g}"), "#4DA6FF"),
        ):
            tk.Button(
                buttons, text=text, command=command, bg=colour, fg="#111111",
                activebackground=colour, activeforeground="#111111",
                font=self._scaled_font("Segoe UI Semibold", 10), padx=10, pady=3, cursor="hand2",
            ).pack(side=tk.LEFT, padx=5)
        dialog.bind("<Return>", _accept, add="+")
        dialog.bind("<Escape>", lambda _e: dialog.destroy(), add="+")
        dialog.transient(self.host_window.winfo_toplevel())
        _helpers_mod.place_window_safely(dialog, parent=self.host_window, offset_x=120, offset_y=120)
        dialog.deiconify()
        try:
            dialog.grab_set()
        except tk.TclError:
            pass
        entry.focus_set()

    def _on_global_pref_change(self, key: str, value):
        if self._cleaned_up:
            return
        if key == _settings_mod.FOLIAGE_COLLECTION_PREF:
            self._apply_foliage_collection()
            return
        if key == _settings_mod.NET_BM_USE_LINEAR_PREF:
            self._apply_use_linear_net_bm(bool(value), refresh_ui=True)
            return
        if key == _settings_mod.ALT_LAYOUT_TOLERANCE_PREF:
            self.alt_tol_var.set(f"{_settings_mod.get_alt_layout_tolerance_pct():g}")
            return
        if key == "decimal_places":
            self.set_decimal_places(value)
            return
        if key == "results_full_realism":
            if bool(self.full_realism_results_var.get()) != bool(value):
                self.full_realism_results_var.set(bool(value))
                self._apply_full_realism_results()
        elif key == "hide_wb_in_outputs":
            self._apply_hide_wb_in_outputs(bool(value), refresh_ui=True)
        elif key == "language":
            try:
                self.language_var.set(_i18n.normalise_language(value))
            except Exception:
                pass
        elif key == "font_size":
            preset = str(value).strip().capitalize()
            if preset in ("Small", "Medium", "Large"):
                set_fn = getattr(_helpers_mod, "set_font_size_preset", None)
                if callable(set_fn):
                    try:
                        set_fn(preset.lower(), persist=False)
                    except TypeError:
                        set_fn(preset.lower())
                    except Exception:
                        pass
                try:
                    self.font_size_var.set(preset)
                except Exception:
                    pass
                self._refresh_live_fonts()

    def _sync_config_menu_from_disk(self):
        sync_gpu = getattr(self, "_sync_gpu_setting", None)
        if sync_gpu is not None:
            sync_gpu()
        self._sync_hide_wb_pref_from_disk(refresh_ui=False)
        disk_font = self._get_pref("font_size", None)
        if disk_font is not None:
            preset = str(disk_font).strip().capitalize()
            if preset in ("Small", "Medium", "Large"):
                set_fn = getattr(_helpers_mod, "set_font_size_preset", None)
                if callable(set_fn):
                    try:
                        set_fn(preset.lower(), persist=False)
                    except TypeError:
                        set_fn(preset.lower())
                    except Exception:
                        pass
                try:
                    if self.font_size_var.get() != preset:
                        self.font_size_var.set(preset)
                        self._refresh_live_fonts()
                except Exception:
                    pass

    def _sync_hide_wb_pref_from_disk(self, *, refresh_ui: bool = True):
        pref_val = self._get_pref("hide_wb_in_outputs", None)
        if pref_val is not None:
            self._apply_hide_wb_in_outputs(bool(pref_val), refresh_ui=refresh_ui)

    def _toggle_hide_wb_in_outputs_pref(self):
        hide = bool(self.hide_wb_in_outputs_var.get())
        self._save_pref("hide_wb_in_outputs", hide)
        for inst in list(all_program_instances.values()):
            apply_fn = getattr(inst, "_apply_hide_wb_in_outputs", None)
            if callable(apply_fn):
                try:
                    apply_fn(hide, refresh_ui=True)
                except Exception:
                    pass
        if self not in all_program_instances.values():
            self._apply_hide_wb_in_outputs(hide, refresh_ui=True)

    def _saved_dp(self, default: int) -> int:
        """The shared decimal places preference (used by every tool), or *default*."""
        try:
            return max(1, min(5, int(self._get_pref("decimal_places", default))))
        except (TypeError, ValueError):
            return default

    def set_decimal_places(self, dp: int):
        """Update displayed decimal precision for Outputs and Block Stats immediately."""
        clamped = max(1, min(5, int(dp)))
        if clamped != self._saved_dp(-1):
            self._save_pref("decimal_places", clamped)  # also reaches the other open windows
        if clamped == self._dp_value and clamped == self.dp_var.get():
            return
        self._dp_value = clamped
        self.dp_var.set(clamped)
        if self._last_dist_data is not None:
            self.calculate(self._last_dist_data)
            if self.D.selected_block:
                self.display_block_info(dist_data=self._last_dist_data)
        else:
            self.recalculate_all()
