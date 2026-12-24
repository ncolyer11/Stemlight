import math
import re
import numpy as np
import yaml
import os
from dataclasses import replace
from src.model.schematic_export import save_core_schematic
from src.core.constants import (
    CRIMSON,
    WARPED,
    DEFAULT_OPTIMISER,
    DEFAULT_SOLVER,
    OPTIMISER_DISPLAY_NAMES,
    SOLVER_DISPLAY_NAMES,
    UNCONSTRAINED_WB_PER_FUNGUS,
)
from src.core.data_classes import (
    Dimensions,
    PlayerlessCore,
)
from typing import Optional
from src.model.foliage import _cleared_piston_cells, calculate_fungus_distribution
from src.ui.common import colours
from src import i18n
from src.core.settings import get_alt_layout_tolerance_pct, get_default_schematics_dir, outputs_dir
from src.model.vrm import export_custom_heatmaps
from src.ui.common.helpers import show_custom_message
from src.optimiser.discovery import ALT_PLACEMENTS_FILE_NAME
from tkinter import (
    filedialog,
    messagebox,
)
from .constants import (
    MAX_SIDE_LEN,
    SLIDER_MAX_CYCLES,
    UNCONSTRAINED_WB_THRESHOLD,
)


class LayoutIOMixin:
    def _resolve_layouts_dir(self) -> str:
        return outputs_dir("layouts")

    @staticmethod
    def _import_error_text(err: Exception) -> str:
        """Plain-words reason for a failed layout import (no raw KeyError / TypeError text)."""
        if isinstance(err, KeyError):
            return i18n.tr("The file is missing the required field '{}'.".format(err.args[0] if err.args else "?"))
        if isinstance(err, yaml.YAMLError):
            mark = getattr(err, "problem_mark", None)
            if mark is not None:
                return i18n.tr("The text is not a valid layout (problem near line {}).").format(mark.line + 1)
            return i18n.tr("The text is not a valid layout.")
        if isinstance(err, (TypeError, AttributeError)):
            return i18n.tr("The file does not look like a Stemlight layout (a field is missing, unknown or of the wrong type).")
        return str(err)

    @staticmethod
    def _validate_imported_layout(loaded: PlayerlessCore) -> int:
        """Check and normalise ``loaded`` without touching the app state.

        Raises ValueError with a readable message for an unusable file; returns how many dispensers were
        skipped because they lie outside the grid. Duplicates on one cell (only possible in a hand-made file)
        are dropped silently, keeping the first.
        """
        try:
            nylium_ok = int(loaded.nylium_type) in (WARPED, CRIMSON) and not isinstance(loaded.nylium_type, bool)
        except (TypeError, ValueError):
            nylium_ok = False
        if not nylium_ok:
            raise ValueError(i18n.tr("Unknown nylium type '{}' (expected 0 = Warped or 1 = Crimson).".format(loaded.nylium_type)))
        for name in ("cycles", "wb_per_fungus", "blast_chamber_effic", "run_time"):
            try:
                value = float(getattr(loaded, name))
            except (TypeError, ValueError):
                raise ValueError(i18n.tr("The value of '{}' is not a number.".format(name))) from None
            if not math.isfinite(value):
                raise ValueError(i18n.tr("The value of '{}' is not a finite number.".format(name)))
        if loaded.min_net_bm is not None and not math.isfinite(float(loaded.min_net_bm)):
            raise ValueError(i18n.tr("The value of '{}' is not a finite number.".format("min_net_bm")))
        if float(loaded.blast_chamber_effic) < 0 or float(loaded.run_time) < 0:
            raise ValueError(i18n.tr("The blast chamber efficiency and run time can't be negative."))
        try:
            loaded.size = Dimensions(
                max(1, min(MAX_SIDE_LEN, int(loaded.size.length))),
                max(1, min(MAX_SIDE_LEN, int(loaded.size.width))),
            )
        except (TypeError, ValueError):
            raise ValueError(i18n.tr("The platform size is not valid.")) from None
        loaded.cycles = max(1, min(SLIDER_MAX_CYCLES, int(loaded.cycles)))
        loaded.run_time = int(loaded.run_time)
        loaded.blast_chamber_effic = min(1.0, float(loaded.blast_chamber_effic))
        loaded.nylium_type = int(loaded.nylium_type)
        if loaded.solver_type not in SOLVER_DISPLAY_NAMES:
            loaded.solver_type = DEFAULT_SOLVER
        if loaded.optimiser_mode not in OPTIMISER_DISPLAY_NAMES:
            loaded.optimiser_mode = DEFAULT_OPTIMISER
        loaded.blocked_blocks = [tuple(b) for b in loaded.blocked_blocks]
        blocked = {(int(b[0]), int(b[1])) for b in loaded.blocked_blocks}
        clash = sorted({(int(d.row), int(d.col)) for d in loaded.disp_coords} & blocked)
        if clash:
            raise ValueError(i18n.tr("A dispenser can't be placed on a blocked block, but this layout has one at ({}, {})."
                                     .format(*clash[0])))
        rows, cols = loaded.size.length, loaded.size.width
        kept, seen, outside = [], set(), 0
        for d in loaded.disp_coords:
            if not (0 <= d.row < rows and 0 <= d.col < cols):
                outside += 1
            elif (d.row, d.col) not in seen:
                seen.add((d.row, d.col))
                kept.append(d)
        loaded.disp_coords = kept
        loaded.num_disps = len(kept)
        for name in ("min_disps", "max_disps"):
            if getattr(loaded, name) is not None:
                setattr(loaded, name, max(0, int(getattr(loaded, name))))
        if float(loaded.wb_per_fungus) >= UNCONSTRAINED_WB_THRESHOLD or abs(float(loaded.wb_per_fungus) - 120.0) < 0.5:
            loaded.wb_per_fungus = UNCONSTRAINED_WB_PER_FUNGUS
        if loaded.min_net_bm is not None:
            loaded.min_net_bm = round(float(loaded.min_net_bm), 2)
        return outside

    def _apply_imported_layout(self, loaded: PlayerlessCore, source_label: str):
        outside = LayoutIOMixin._validate_imported_layout(loaded)  # raises before any state is replaced
        self._reset_progress()
        if loaded.include_cleared is not None:  # older files leave the checkbox as it is
            self._include_cleared = bool(loaded.include_cleared)
            loaded.include_cleared = None
        if not self._features_on():  # no-clear marks are a v1.1.0 feature: ignored in the file
            loaded.no_clear_blocks = []
        self.L = loaded
        self._bce_manual = True  # the file's blast chamber efficiency was a choice someone made
        # the file's run time is a choice someone made, so recommendations no longer replace it
        self._rt_manual = True
        self._rt_signature = None
        self.D.selected_block = ()
        self._sync_controls_from_layout()
        marks_in_file = len({(int(b[0]), int(b[1])) for b in loaded.no_clear_blocks})
        self.rebuild_grid()
        self.recalculate_all()
        self._rt_signature = self._rt_problem()
        marks_skipped = marks_in_file - len(self.L.no_clear_blocks)  # off the grid, blocked or under a cleared dispenser
        if outside and marks_skipped:
            self.progress_text_var.set(i18n.tr(
                "Imported layout ({} dispensers outside the grid and {} no-clear marks were skipped)".format(outside, marks_skipped)))
        elif outside:
            self.progress_text_var.set(i18n.tr("Imported layout ({} dispensers outside the grid were skipped)".format(outside)))
        elif marks_skipped:
            self.progress_text_var.set(i18n.tr("Imported layout ({} no-clear marks were skipped)".format(marks_skipped)))
        else:
            self.progress_text_var.set(f"Imported layout: {source_label}")

    def import_layout(self):
        """Import a layout YAML file, supporting older files missing newer fields."""
        if self._is_optimising:
            return
        init_dir = self._resolve_layouts_dir()
        file_path = filedialog.askopenfilename(
            title="Import Layout",
            initialdir=init_dir,
            filetypes=(("YAML files", "*.yaml"), ("All files", "*.*")),
            parent=self.host_window,
        )
        if not file_path:
            return
        try:
            loaded = PlayerlessCore.from_yaml(file_path)
            self._apply_imported_layout(loaded, os.path.basename(file_path))
        except Exception as err:
            messagebox.showerror("Import Error", f"Could not load layout:\n{self._import_error_text(err)}", parent=self.host_window)
            return

    def import_layout_from_clipboard(self):
        """Paste a YAML layout directly from the system clipboard."""
        if self._is_optimising:
            return
        try:
            clip_text = self.host_window.clipboard_get()
        except Exception:
            clip_text = ""
        if not clip_text or not str(clip_text).strip():
            messagebox.showerror("Import Error", "Clipboard is empty or does not contain text.", parent=self.host_window)
            return
        try:
            loaded = PlayerlessCore.from_yaml_str(clip_text)
            self._apply_imported_layout(loaded, "clipboard")
        except Exception as err:
            messagebox.showerror("Import Error", f"Could not parse clipboard YAML:\n{self._import_error_text(err)}", parent=self.host_window)

    def _layout_for_export(self) -> PlayerlessCore:
        return replace(self.L, include_cleared=bool(self._include_cleared))

    def _export_name(self) -> str:
        """e.g. playerless_core_5x5_6D_2C: size, dispensers, cycles."""
        L = self.L
        return f"playerless_core_{L.size.length}x{L.size.width}_{len(L.disp_coords)}D_{L.cycles}C"

    def export_layout(self):
        """Export the current layout to YAML."""
        self._on_dimension_edit()
        self._on_cycles_edit()
        init_dir = self._resolve_layouts_dir()
        file_path = filedialog.asksaveasfilename(
            title="Export Layout",
            initialdir=init_dir,
            initialfile=f"{self._export_name()}.yaml",
            defaultextension=".yaml",
            filetypes=(("YAML files", "*.yaml"), ("All files", "*.*")),
            parent=self.host_window,
        )
        if not file_path:
            return
        try:
            self._layout_for_export().to_yaml(file_path)
            self.progress_text_var.set(f"Exported layout to {os.path.basename(file_path)}")
        except Exception as err:
            messagebox.showerror("Export Error", f"Could not save layout:\n{err}", parent=self.host_window)

    def export_schematic(self):
        """Export the core as a .litematic to build in game."""
        self._on_dimension_edit()
        self._on_cycles_edit()
        if not self.L.disp_coords:
            messagebox.showinfo("Export Schematic", "Place at least one dispenser first.", parent=self.host_window)
            return
        file_path = filedialog.asksaveasfilename(
            title="Export Schematic",
            initialdir=get_default_schematics_dir(),
            initialfile=f"{self._export_name()}.litematic",
            defaultextension=".litematic",
            filetypes=(("Litematica schematics", "*.litematic"), ("All files", "*.*")),
            parent=self.host_window,
        )
        if not file_path:
            return
        try:
            save_core_schematic(self.L, file_path)
            self.progress_text_var.set(f"Exported schematic to {os.path.basename(file_path)}")
        except Exception as err:
            messagebox.showerror("Export Error", f"Could not save schematic:\n{err}", parent=self.host_window)

    def export_layout_to_clipboard(self):
        """Copy the serialized YAML layout straight to the system clipboard."""
        self._on_dimension_edit()
        self._on_cycles_edit()
        try:
            yaml_str = self._layout_for_export().to_yaml_str()
            self.host_window.clipboard_clear()
            self.host_window.clipboard_append(yaml_str)
            self.host_window.update_idletasks()
            self.progress_text_var.set("Copied layout YAML to clipboard")
        except Exception as err:
            messagebox.showerror("Export Error", f"Could not copy layout to clipboard:\n{err}", parent=self.host_window)

    def _heatmaps_unsupported(self) -> bool:
        reason = self._unsupported_model_reason()
        if reason:
            messagebox.showinfo("Foliage Model Unavailable", reason, parent=self.host_window)
        return bool(reason)

    def preview_heatmap(self):
        """Open an interactive matplotlib 3D/2D heatmap preview for the active platform."""
        if self._is_optimising:
            return
        self._on_dimension_edit()
        self._on_cycles_edit()
        if self._heatmaps_unsupported():
            return
        if self._heatmap_preview_win is not None:
            try:
                if self._heatmap_preview_win.winfo_exists():
                    self._heatmap_preview_win.destroy()
            except Exception:
                pass
            self._heatmap_preview_win = None
        if self._optimal_gallery_win is not None:
            try:
                if self._optimal_gallery_win.winfo_exists():
                    self._optimal_gallery_win.destroy()
            except Exception:
                pass
            self._optimal_gallery_win = None
        try:
            from src.ui.playerless.heatmap_preview import open_heatmap_preview

            win = open_heatmap_preview(
                self.host_window,
                self._display_layout(),
                ui_scale=self.ui_scale,
                on_export_excel=self.export_heatmaps,
            )
            self._heatmap_preview_win = win
            return win
        except Exception as err:
            messagebox.showwarning(
                "Heatmap Preview Error",
                f"Could not render heatmap preview:\n{err}",
                parent=self.host_window,
            )
            return None

    def export_heatmaps(self):
        """Export custom huge fungus heatmaps to a user-chosen Excel workbook."""
        if self._is_optimising:
            return
        self._on_dimension_edit()
        self._on_cycles_edit()
        if self._heatmaps_unsupported():
            return
        out_path = filedialog.asksaveasfilename(
            title="Export Heatmap",
            initialdir=outputs_dir(),
            initialfile="weighted_fungi_heatmap.xlsx",
            defaultextension=".xlsx",
            filetypes=(("Excel Workbook", "*.xlsx"), ("All files", "*.*")),
            parent=self.host_window,
        )
        if not out_path:
            return
        disp_des_fungi_grids = calculate_fungus_distribution(self._display_layout()).disp_des_fungi_grids
        platform_dims = Dimensions(self.L.size.length, self.L.size.width)
        result = export_custom_heatmaps(
            platform_dims, np.sum(disp_des_fungi_grids, axis=(0, 1)), output_path=out_path,
            cleared_cells=_cleared_piston_cells(self.L),
            overhead_occluded_layers=int(getattr(self.L, "overhead_occluded_layers", 0)),
        )
        if result == 0:
            messagebox.showinfo("Success", f"Heatmaps successfully exported to:\n{out_path}", parent=self.host_window)
        else:
            messagebox.showwarning("Export Error", f"An error occurred:\n{result}", parent=self.host_window)

    def _alt_placements_text(self) -> str:
        """The latest run's alternate placements report, kept in memory until the user saves it."""
        return (self._last_optimal_snapshot or {}).get("alt_placements_text") or ""

    def save_alt_placements(self):
        """Write the latest alternate placements report to a text file the user picks."""
        text = self._alt_placements_text()
        if not text:
            messagebox.showinfo(
                "Save Alternate Placements",
                "No alternate placements to save yet. Run Optimise first.",
                parent=self._popup_parent(),
            )
            return None
        out_path = filedialog.asksaveasfilename(
            title="Save Alternate Placements",
            initialdir=outputs_dir(),
            initialfile=ALT_PLACEMENTS_FILE_NAME,
            defaultextension=".txt",
            filetypes=(("Text file", "*.txt"), ("All files", "*.*")),
            parent=self._popup_parent(),
        )
        if not out_path:
            return None
        try:
            with open(out_path, "w", encoding="utf-8") as f:
                f.write(text)
        except OSError as err:
            messagebox.showwarning("Export Error", f"An error occurred:\n{err}", parent=self._popup_parent())
            return None
        messagebox.showinfo("Success", f"Alternate placements saved to:\n{out_path}", parent=self._popup_parent())
        return out_path

    def print_viable_coords(self, result, unique_layouts=None, optimal_fungi: Optional[float] = None,
                            annealed: bool = False):
        if isinstance(result, (int, float)) and not isinstance(result, BaseException):
            n_layouts = int(result)
            if n_layouts <= 0:
                message = (
                    "Optimisation complete. No additional matching placements within 0.01% of the best "
                    "were found; the best layout found has been applied on the grid."
                ) if annealed else (
                    "Optimisation complete. No other equally optimal placements were found; the best "
                    "layout found has been applied on the grid."
                )
            else:
                layouts_for_gallery = (
                    unique_layouts
                    if unique_layouts
                    else self._fallback_unique_d4_layouts(self.L.disp_coords, optimal_fungi or 0.0)
                )
                # the same counts the gallery shows: layouts, grouped into positions (up to mirroring and rotating)
                n_unique, n_positions = self._count_gallery_layouts(layouts_for_gallery)
                if n_unique <= 1:
                    message = "Optimisation complete: found 1 optimal layout."
                elif n_positions == 1:
                    message = (
                        f"Optimisation complete: found {n_unique:,} optimal layouts in 1 position within 0.01% of the best."
                    ) if annealed else (
                        f"Optimisation complete: found {n_unique:,} optimal layouts in 1 position."
                    )
                else:
                    message = (
                        f"Optimisation complete: found {n_unique:,} optimal layouts in {n_positions:,} positions "
                        "within 0.01% of the best."
                    ) if annealed else (
                        f"Optimisation complete: found {n_unique:,} optimal layouts in {n_positions:,} positions."
                    )
            if annealed:  # the messages are written for 0.01%, whatever the Alternate Layout Tolerance is set to
                tol = get_alt_layout_tolerance_pct()

                def _tol_text(m):  # "0.01%", "0.01 %" or the Spanish "0,01 %": same spelling, new number
                    return f"{tol:g}".replace(".", m.group(1)) + m.group(2)

                message = re.sub(r"0([.,])01(\s?%)", _tol_text, i18n.tr(message))
            layouts_for_gallery = (
                unique_layouts
                if unique_layouts
                else self._fallback_unique_d4_layouts(self.L.disp_coords, optimal_fungi or 0.0)
            )
            self._record_last_optimal_layouts(layouts_for_gallery, optimal_fungi)
            self._call_with_supported_kwargs(
                show_custom_message,
                title="Success",
                message=message,
                file_path=None,
                open_button_text="Save Alternate Placements..." if self._alt_placements_text() else None,
                open_command=self.save_alt_placements,
                open_button_colour=colours.aqua_green,
                close_button_colour=colours.crimson,
                bg_colour=colours.bg,
                fg_colour=colours.fg,
                fg_button_colour=None,
                parent=self._popup_parent(),
                extra_button_text="View Unique Layouts",
                extra_button_colour=colours.warped,
                extra_button_command=lambda: self.show_unique_layouts_gallery(layouts_for_gallery, optimal_fungi),
            )
