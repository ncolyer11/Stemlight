import src.assets.helpers as _helpers_mod
from src.assets import i18n as _i18n
from src.assets.helpers import all_program_instances
from tkinter import messagebox


class PreferencesMixin:
    def _get_pref(self, key: str, default=None):
        """Read a persistent preference via helpers.get_preference if available."""
        fn = getattr(_helpers_mod, "get_preference", None)
        if callable(fn):
            try:
                return fn(key, default)
            except Exception:
                pass
        return default

    def _save_pref(self, key: str, value) -> None:
        """Persist a preference via helpers.save_preference if available."""
        fn = getattr(_helpers_mod, "save_preference", None)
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

    def _on_select_language(self, code: str):
        _i18n.set_language(code, persist=True)
        self.language_var.set(_i18n.get_language())
        for inst in list(all_program_instances.values()):
            fn = getattr(inst, "_on_global_pref_change", None)
            if callable(fn):
                try:
                    fn("language", _i18n.get_language())
                except Exception:
                    pass
        try:
            messagebox.showinfo(
                "Language",
                "Language updated. Restart Stemlight to apply it to windows that are already open.",
            )
        except Exception:
            pass

    def _on_select_font_size(self, preset: str):
        key = str(preset).strip().lower()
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
            except Exception:
                pass

    def _on_global_pref_change(self, key: str, value):
        if self._cleaned_up:
            return
        if key == "hide_wb_in_outputs":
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

    def set_decimal_places(self, dp: int):
        """Update displayed decimal precision for Outputs and Block Stats immediately."""
        clamped = max(1, min(5, int(dp)))
        self._dp_value = clamped
        self.dp_var.set(clamped)
        if self._last_dist_data is not None:
            self.calculate(self._last_dist_data)
            if self.D.selected_block:
                self.display_block_info(dist_data=self._last_dist_data)
        else:
            self.recalculate_all()
