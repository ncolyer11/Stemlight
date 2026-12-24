import math
import sys
import time
import tkinter as tk
from src.core import constants as _constants
from src.core.constants import (
    CLEARED,
    UNCLEARED,
)
from src.core.data_classes import Dispenser
from src.ui.common.helpers import popup_bounds
from src.ui.common import colours
from .constants import (
    BTN_DARK_FG,
    CARD_BG,
    CARD_BORDER,
    NET_BM_DEFAULT,
)
from .utils import build_default_core

# the event state bit of Alt: Mod1 on Linux, its own bit on Windows (where Mod1 is Num Lock)
_ALT_MASK = 0x20000 if sys.platform == "win32" else 0x0008


class GridInteractionMixin:
    @staticmethod
    def _pointer_inside_widget(widget, event) -> bool:
        try:
            w = widget.winfo_width()
            h = widget.winfo_height()
            if not (isinstance(w, int) and isinstance(h, int)) or w <= 1 or h <= 1:
                return True
            return 0 <= event.x <= w and 0 <= event.y <= h
        except Exception:
            return True

    def _dismiss_order_popup(self):
        if self._order_popup_unbind is not None:
            try:
                self._order_popup_unbind()
            except Exception:
                pass
            self._order_popup_unbind = None
        if self._order_popup_win is not None:
            try:
                self._order_popup_win.destroy()
            except Exception:
                pass
            self._order_popup_win = None
        self._order_popup_buttons.clear()
        if self._order_popup_menu is not None:
            try:
                self._order_popup_menu.unpost()
            except Exception:
                pass
            try:
                self._order_popup_menu.destroy()
            except Exception:
                pass
            self._order_popup_menu = None

    def _on_order_cell_click(self, row: int, col: int, target_order: int):
        """Execute order swap first, then dismiss the borderless order picker."""
        self.swap_dispenser_order(row, col, target_order)
        self._dismiss_order_popup()

    def _open_dispenser_order_menu(self, event, row: int, col: int):
        """Open a compact borderless 1..M grid popover to swap the firing order of (row, col)."""
        self._dismiss_order_popup()
        self.L.disp_coords.sort(key=lambda d: d.timestamp)
        m = len(self.L.disp_coords)
        if m < 2:
            return
        cur_idx = next((i for i, d in enumerate(self.L.disp_coords) if (d.row, d.col) == (row, col)), None)
        if cur_idx is None:
            return

        popup = tk.Toplevel(self.host_window)
        try:
            popup.withdraw()
        except Exception:
            pass
        try:
            popup.overrideredirect(True)
        except Exception:
            pass
        popup.configure(bg=CARD_BORDER)
        try:
            popup.attributes("-topmost", True)
        except Exception:
            pass

        inner = tk.Frame(popup, bg=CARD_BG, padx=self._pad(3), pady=self._pad(3))
        inner.pack(fill=tk.BOTH, expand=True)

        num_cols = 1 if m <= 6 else min(6, max(2, math.ceil(math.sqrt(m))))
        num_rows = math.ceil(m / num_cols)
        for c_i in range(num_cols):
            inner.grid_columnconfigure(c_i, weight=1, uniform="order_cell")
        for r_i in range(num_rows):
            inner.grid_rowconfigure(r_i, weight=1, uniform="order_cell")

        self._order_popup_buttons = {}
        cell_font = self._scaled_font("Segoe UI Semibold", 9)
        for k in range(1, m + 1):
            r_i, c_i = divmod(k - 1, num_cols)
            is_cur = k == cur_idx + 1
            btn = tk.Button(
                inner,
                text=str(k),
                width=3,
                height=1,
                padx=0,
                pady=0,
                command=lambda target=k: self._on_order_cell_click(row, col, target),
                bg=colours.warped if is_cur else colours.bg_widget,
                fg=BTN_DARK_FG if is_cur else colours.fg,
                activebackground=colours.warped if is_cur else "#444443",
                activeforeground=BTN_DARK_FG if is_cur else colours.fg,
                relief=tk.SUNKEN if is_cur else tk.RAISED,
                bd=2,
                highlightthickness=0,
                font=cell_font,
                cursor="hand2",
            )
            btn.grid(row=r_i, column=c_i, padx=1, pady=1, sticky="nsew")
            self._order_popup_buttons[k] = btn

        self._order_popup_win = popup

        try:
            bind_target = self.host_window.winfo_toplevel()
        except Exception:
            bind_target = self.host_window
        popup_prefix = str(popup)

        def _on_outside_press(ev):
            if self._order_popup_win is not popup:
                return
            w = getattr(ev, "widget", None)
            if w is popup or (popup_prefix and str(w).startswith(popup_prefix + ".")):
                return
            try:
                px = popup.winfo_rootx()
                py = popup.winfo_rooty()
                pw = popup.winfo_width()
                ph = popup.winfo_height()
                xr = getattr(ev, "x_root", None)
                yr = getattr(ev, "y_root", None)
                if all(isinstance(v, (int, float)) for v in (px, py, pw, ph, xr, yr)) and pw > 1 and ph > 1:
                    if px <= xr <= px + pw and py <= yr <= py + ph:
                        return
            except Exception:
                pass
            self._dismiss_order_popup()

        bindings = []
        for seq, handler in (
            ("<ButtonPress-1>", _on_outside_press),
            ("<ButtonPress-3>", _on_outside_press),
            ("<Escape>", lambda _e: self._dismiss_order_popup()),
        ):
            try:
                fid = bind_target.bind(seq, handler, add="+")
                bindings.append((bind_target, seq, fid))
            except Exception:
                pass
        try:
            fid = popup.bind("<Escape>", lambda _e: self._dismiss_order_popup(), add="+")
            bindings.append((popup, "<Escape>", fid))
        except Exception:
            pass

        def _unbind():
            for tgt, seq, fid in bindings:
                try:
                    tgt.unbind(seq, fid)
                except Exception:
                    pass

        self._order_popup_unbind = _unbind

        x_root = getattr(event, "x_root", 0)
        y_root = getattr(event, "y_root", 0)
        try:
            popup.update_idletasks()
            pw = popup.winfo_reqwidth()
            ph = popup.winfo_reqheight()
            left, top, right, bottom = popup_bounds(popup, x_root, y_root)
            cur_r, cur_c = divmod(cur_idx, num_cols)
            if isinstance(pw, (int, float)) and isinstance(ph, (int, float)) and pw > 0 and ph > 0:
                cell_w = pw / max(1, num_cols)
                cell_h = ph / max(1, num_rows)
                pos_x = int(round(x_root - (cur_c + 0.5) * cell_w))
                pos_y = int(round(y_root - (cur_r + 0.5) * cell_h))
                if right > left and bottom > top:
                    pos_x = max(left + 4, min(right - int(pw) - 4, pos_x))
                    pos_y = max(top + 4, min(bottom - int(ph) - 4, pos_y))
                popup.geometry(f"+{pos_x}+{pos_y}")
            popup.deiconify()
            popup.lift()
        except Exception:
            pass

    def swap_dispenser_order(self, row: int, col: int, target_order: int):
        """Swap firing timestamps between dispenser at (row, col) and the dispenser at 1-based target_order."""
        try:
            if self._is_optimising:
                return
            self.L.disp_coords.sort(key=lambda d: d.timestamp)
            cur_idx = next((i for i, d in enumerate(self.L.disp_coords) if (d.row, d.col) == (row, col)), None)
            tgt_idx = int(target_order) - 1
            if cur_idx is None or tgt_idx < 0 or tgt_idx >= len(self.L.disp_coords) or cur_idx == tgt_idx:
                return

            cur_disp = self.L.disp_coords[cur_idx]
            tgt_disp = self.L.disp_coords[tgt_idx]
            if abs(cur_disp.timestamp - tgt_disp.timestamp) > 1e-12:
                self.L.disp_coords[cur_idx] = Dispenser(cur_disp.row, cur_disp.col, tgt_disp.timestamp, cur_disp.cleared, cur_disp.pin)
                self.L.disp_coords[tgt_idx] = Dispenser(tgt_disp.row, tgt_disp.col, cur_disp.timestamp, tgt_disp.cleared, tgt_disp.pin)
                self.L.disp_coords.sort(key=lambda d: d.timestamp)
            else:
                # Equal timestamps fallback: reorder in list and assign strictly increasing timestamps
                self.L.disp_coords[cur_idx], self.L.disp_coords[tgt_idx] = tgt_disp, cur_disp
                base_ts = time.time()
                self.L.disp_coords = [
                    Dispenser(d.row, d.col, base_ts + i * 1e-4, d.cleared, d.pin)
                    for i, d in enumerate(self.L.disp_coords)
                ]

            self._refresh_grid_tile_images()
            self.recalculate_all()
        finally:
            self._dismiss_order_popup()

    # -- blocks that can't support a cleared dispenser ("no-clear" marks) ---------------------------------

    def _no_clear_brush_on(self) -> bool:
        return self._features_on() and bool(self.no_clear_brush_var.get()) and not self._is_optimising

    def _prune_no_clear_blocks(self):
        """Marks only stand on nylium: off the grid, on a blocked block or under a cleared dispenser they go."""
        if not self._features_on():
            self.L.no_clear_blocks = []
            return
        rows, cols = self.L.size.length, self.L.size.width
        blocked = set(map(tuple, self.L.blocked_blocks))
        cleared = {(d.row, d.col) for d in self.L.disp_coords if d.cleared == CLEARED}
        kept = []
        for b in self.L.no_clear_blocks:
            cell = (int(b[0]), int(b[1]))
            if 0 <= cell[0] < rows and 0 <= cell[1] < cols and cell not in blocked and cell not in cleared \
                    and cell not in kept:
                kept.append(cell)
        self.L.no_clear_blocks = kept

    def set_no_clear_block(self, row: int, col: int, marked: bool, quiet: bool = False) -> bool:
        """Mark (or unmark) a block as unable to support a cleared dispenser. Returns whether it changed.

        A blocked block can't be marked, nor can one holding a cleared dispenser (unmark by clearing the
        dispenser first); an uncleared dispenser can stand on a marked block."""
        if not self._features_on() or self._is_optimising or not (0 <= row < self.L.size.length and 0 <= col < self.L.size.width):
            return False
        cell = (row, col)
        if marked == (cell in self.L.no_clear_blocks):
            return False
        if marked:
            if cell in set(map(tuple, self.L.blocked_blocks)):
                if not quiet:
                    self.progress_text_var.set("A blocked block can't be marked.")
                return False
            if any((d.row, d.col) == cell and d.cleared == CLEARED for d in self.L.disp_coords):
                if not quiet:
                    self.progress_text_var.set("A block holding a cleared dispenser can't be marked as unable to be cleared.")
                return False
            self.L.no_clear_blocks.append(cell)
        else:
            self.L.no_clear_blocks = [b for b in self.L.no_clear_blocks if tuple(b) != cell]
        self._refresh_grid_tile_images()
        self._refresh_no_clear_control()
        self.update_compute_estimate()
        return True

    def _on_tile_left_press(self, event, row: int, col: int):
        """With the no-clear brush on, a press marks the tile (or unmarks it if it was marked); dragging goes on."""
        self._brush_stroke = None
        if self._no_clear_brush_on():
            self._brush_stroke = (row, col) not in self.L.no_clear_blocks
            self.set_no_clear_block(row, col, self._brush_stroke)
            return "break"
        return None

    def _on_tile_left_drag(self, event):
        if self._brush_stroke is None or not self._no_clear_brush_on():
            return None
        widget = event.widget.winfo_containing(event.x_root, event.y_root)
        cell = self._tile_positions.get(widget)
        if cell is not None:
            self.set_no_clear_block(cell[0], cell[1], self._brush_stroke, quiet=True)
        return "break"

    def _on_tile_left_release(self, event, row: int, col: int, btn: tk.Button):
        self._dismiss_order_popup()
        if self._brush_stroke is not None:  # the end of a brush stroke is not a click on the tile
            self._brush_stroke = None
            return "break"
        if self._is_optimising or not self._pointer_inside_widget(btn, event):
            return "break"
        if self._features_on() and getattr(event, "state", 0) & _ALT_MASK:  # Alt+click toggles the mark
            self.set_no_clear_block(row, col, (row, col) not in self.L.no_clear_blocks)
            return "break"
        if _constants.FEATURES_V1_1 and getattr(event, "state", 0) & 0x0001 and self.grid_states[row][col] == 1:
            return self.cycle_dispenser_lock(row, col)
        if getattr(event, "state", 0) & 0x0004:
            return self.set_cleared_or_blocked(row, col)
        if self.grid_states[row][col] == 1 and self.L.num_disps >= 2:
            tile_px = self._compute_tile_size(self.L.size.length, self.L.size.width)
            ordered_coords = sorted(self.L.disp_coords, key=lambda d: d.timestamp)
            order_num = next(
                (idx + 1 for idx, d in enumerate(ordered_coords) if (d.row, d.col) == (row, col)),
                None,
            )
            rect = self._badge_rects.get((tile_px, order_num)) if order_num is not None else None
            if rect is not None:
                x0, y0, _x1, _y1 = rect
            else:
                x0 = max(0, tile_px - 18)
                y0 = max(0, tile_px - 18)
            try:
                bw = btn.winfo_width()
                bh = btn.winfo_height()
            except Exception:
                bw, bh = tile_px, tile_px
            off_x = max(0.0, (bw - tile_px) / 2.0) if isinstance(bw, (int, float)) and bw > tile_px else 0.0
            off_y = max(0.0, (bh - tile_px) / 2.0) if isinstance(bh, (int, float)) and bh > tile_px else 0.0
            img_x = getattr(event, "x", 0) - off_x
            img_y = getattr(event, "y", 0) - off_y
            if img_x >= x0 and img_y >= y0:
                self._open_dispenser_order_menu(event, row, col)
                return "break"
        self.add_dispenser(row, col)
        return "break"

    def add_dispenser(self, row: int, col: int, cleared: bool = False):
        """Toggle a dispenser at (row, col), updating order numbers without label overlay bugs."""
        if self._is_optimising:
            return
        if cleared and (row, col) in self.L.no_clear_blocks:
            self.progress_text_var.set("A block marked as unable to be cleared can't hold a cleared dispenser.")
            return
        if (row, col) in self.L.blocked_blocks:
            self.L.blocked_blocks.remove((row, col))

        if self.grid_states[row][col] == 1:
            self.grid_states[row][col] = 0
            self.L.disp_coords = [d for d in self.L.disp_coords if (d.row, d.col) != (row, col)]
        else:
            self.grid_states[row][col] = 1
            status = CLEARED if cleared else UNCLEARED
            self.L.disp_coords.append(Dispenser(row, col, time.time(), status))

        self.L.num_disps = len(self.L.disp_coords)
        self._refresh_grid_tile_images()
        self._update_range_controls()
        self.schedule_recalculate()

    def cycle_dispenser_lock(self, row: int, col: int):
        """Shift+click: free -> position locked -> fully locked -> free (v1.1.0)."""
        if self._is_optimising:
            return "break"
        for disp in self.L.disp_coords:
            if (disp.row, disp.col) == (row, col):
                disp.pin = (int(disp.pin) + 1) % 3
                break
        self._refresh_grid_tile_images()
        self._update_range_controls()
        self.schedule_recalculate()
        return "break"

    def set_cleared_or_blocked(self, row: int, col: int):
        """Middle-click / Ctrl+click toggles cleared status (dispenser) or blocked block (nylium)."""
        if self._is_optimising:
            return "break"
        if self.grid_states[row][col] == 0:
            if (row, col) in self.L.blocked_blocks:
                self.L.blocked_blocks.remove((row, col))
            else:
                self.L.blocked_blocks.append((row, col))
                # blocked wins over a mark
                self.L.no_clear_blocks = [b for b in self.L.no_clear_blocks if tuple(b) != (row, col)]
        else:
            for idx, disp in enumerate(self.L.disp_coords):
                if (disp.row, disp.col) == (row, col):
                    new_status = UNCLEARED if disp.cleared == CLEARED else CLEARED
                    if new_status == CLEARED and (row, col) in self.L.no_clear_blocks:
                        self.progress_text_var.set("A block marked as unable to be cleared can't hold a cleared dispenser.")
                        return "break"
                    self.L.disp_coords[idx] = Dispenser(row, col, disp.timestamp, new_status, disp.pin)
                    break
        self._refresh_grid_tile_images()
        self.schedule_recalculate()
        return "break"

    def reset_grid(self, remove_blocked: bool = True):
        """Clear placed dispensers (and optionally blocked blocks)."""
        if self._is_optimising:
            return
        if remove_blocked:
            self.L.blocked_blocks = []
            self.L.no_clear_blocks = []
        self.L.disp_coords = []
        self.L.num_disps = 0
        self.D.selected_block = ()
        self._refresh_grid_tile_images()
        self._refresh_no_clear_control()
        self.recalculate_all()
        self._reset_progress()

    def _on_shift_reset(self, _event=None):
        self.reset_all()
        return "break"

    def reset_all(self, _event=None):
        """Reset grid and all parameters to Crimson defaults."""
        if self._is_optimising:
            return "break"
        self.L = build_default_core()
        self._bce_manual = False
        self._rt_manual = False
        self._include_cleared = False
        self._last_bm_cap = NET_BM_DEFAULT
        self.D.selected_block = ()
        self._sync_controls_from_layout()
        self.rebuild_grid()
        self.recalculate_all()
        self._reset_progress()
        return "break"
