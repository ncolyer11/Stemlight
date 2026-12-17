import tkinter as tk
import warnings
from src.core import constants as _constants
from src.core.constants import (
    CLEARED,
    PIN_FREE,
    PIN_FULL,
    WARPED,
)
from src.core.data_classes import Dimensions
from PIL import (
    Image,
    ImageDraw,
)
from typing import (
    List,
    Optional,
    Tuple,
)
from src.ui.common import colours
from .constants import (
    CARD_BG,
    CARD_BORDER,
    HEADER_BG,
    DEFAULT_TILE_PX,
    MAX_SIDE_LEN,
    MIN_TILE_PX,
    NATIVE_TILE_PX,
    _NEAREST,
    _TILE_TEXTURE_PATHS,
)
from .utils import (
    _create_pil_photo,
    _create_tk_photo,
    _load_badge_font,
    _resolve_asset_path,
)


class TilesMixin:
    def _load_base_tile_images(self):
        for key, rel_path in _TILE_TEXTURE_PATHS.items():
            full_path = _resolve_asset_path(rel_path)

            native_photo = None
            try:
                raw_photo = _create_tk_photo(full_path, master=self.host_window)
                native_photo = raw_photo.subsample(3, 3)
                self._keep_images.extend([raw_photo, native_photo])
            except Exception:
                native_photo = None

            pil_img = None
            try:
                pil_img = Image.open(full_path).convert("RGBA")
            except Exception:
                pil_img = None
            self._base_pil_tiles[key] = pil_img

            if native_photo is None and pil_img is not None:
                try:
                    resized = pil_img.resize((NATIVE_TILE_PX, NATIVE_TILE_PX), _NEAREST)
                    native_photo = _create_pil_photo(resized, master=self.host_window)
                    self._keep_images.append(native_photo)
                except Exception:
                    native_photo = None

            self._fallback_photos[key] = native_photo
            if native_photo is None and pil_img is None:
                warnings.warn(f"Failed to load tile texture '{rel_path}' from '{full_path}'", RuntimeWarning)

    def _base_tile_size(self, rows: int, cols: int) -> int:
        largest = int(round(DEFAULT_TILE_PX * self.ui_scale))
        avail = int(round(420 * self.ui_scale))
        return max(MIN_TILE_PX, min(largest, avail // max(rows, cols, 1)))

    def _compute_tile_size(self, rows: int, cols: int) -> int:
        base_px = self._base_tile_size(rows, cols)
        zoom = max(0.5, min(2.0, float(getattr(self, "_grid_zoom", 1.0))))
        return max(16, int(round(base_px * zoom)))

    def _get_pil_tile(
        self, tile_kind: str, tile_px: int, order_num: Optional[int] = None, corner: str = "br"
    ) -> Optional[Image.Image]:
        """Return a Pillow RGBA sprite for tile_kind at tile_px (with optional order badge)."""
        base = self._base_pil_tiles.get(tile_kind)
        if base is None:
            return None
        tile_img = base.resize((tile_px, tile_px), _NEAREST)
        if order_num is not None:
            tile_img = self._composite_order_badge(tile_img, order_num, tile_px, corner=corner)
        return tile_img

    @staticmethod
    def _lock_of(disp) -> int:
        """How a dispenser is locked, as far as the grid shows it (not at all with v1.1.0 features off)."""
        return int(getattr(disp, "pin", PIN_FREE)) if _constants.FEATURES_V1_1 else PIN_FREE

    @staticmethod
    def _draw_lock_icon(tile_img: Image.Image, tile_px: int, lock: int) -> Image.Image:
        """A small padlock in the tile's top left: solid gold when fully locked, an outline with an open
        shackle when only the position is."""
        img = tile_img.copy()
        draw = ImageDraw.Draw(img)
        w = max(10, int(round(tile_px * 0.30)))
        h = max(10, int(round(w * 1.05)))
        x0, y0 = 2, 2
        body_top = y0 + int(round(h * 0.42))
        bw = max(1, w // 8)
        if lock == PIN_FULL:
            fill, edge, shackle = (255, 200, 40, 255), (60, 40, 0, 255), (235, 235, 235, 255)
        else:
            fill, edge, shackle = (20, 20, 24, 235), (235, 235, 235, 255), (235, 235, 235, 255)
        sx0, sx1 = x0 + w // 4, x0 + w - w // 4
        top = y0
        draw.arc([sx0, top, sx1, body_top + (body_top - top)], 180, 360, fill=shackle, width=max(2, bw + 1))
        draw.line([(sx0, top + (body_top - top)), (sx0, body_top)], fill=shackle, width=max(2, bw + 1))
        if lock == PIN_FULL:
            draw.line([(sx1, top + (body_top - top)), (sx1, body_top)], fill=shackle, width=max(2, bw + 1))
        else:  # the open end of the shackle
            draw.line([(sx1, top + (body_top - top)), (sx1, top + (body_top - top) // 2)], fill=shackle, width=max(2, bw + 1))
        draw.rectangle([(x0, body_top), (x0 + w, y0 + h)], fill=fill, outline=edge, width=max(1, bw))
        if lock == PIN_FULL:
            cx, cy = x0 + w // 2, body_top + (y0 + h - body_top) // 2
            draw.ellipse([(cx - 1, cy - 2), (cx + 1, cy)], fill=edge)
            draw.line([(cx, cy), (cx, cy + 2)], fill=edge, width=1)
        return img

    @staticmethod
    def _draw_no_clear_mark(tile_img: Image.Image, tile_px: int, desaturate: bool) -> Image.Image:
        """Mark a block that can't support a cleared dispenser: the nylium is washed out and a small amber "C" with a
        strike through it sits in the top right, clear of the lock (top left) and the order badge. (Amber, not the
        red ringed slash of a blocked block, so the two can't be mixed up.)"""
        img = tile_img.copy()
        if desaturate:
            grey = img.convert("LA").convert("RGBA")
            img = Image.blend(img, grey, 0.68)
            img = Image.blend(img, Image.new("RGBA", img.size, (30, 30, 34, 255)), 0.18)
            img.putalpha(tile_img.getchannel("A"))
        draw = ImageDraw.Draw(img)
        d = max(13, int(round(tile_px * 0.36)))
        x1, y0 = tile_px - 3, 3
        x0, y1 = x1 - d, y0 + d
        amber, ink = (255, 196, 56, 255), (24, 18, 6, 255)
        draw.rounded_rectangle([(x0, y0), (x1, y1)], radius=max(2, d // 5), fill=amber, outline=ink, width=1)
        pen = max(2, d // 7)
        pad = max(3, d // 4)
        draw.arc([(x0 + pad, y0 + pad), (x1 - pad, y1 - pad)], 40, 320, fill=ink, width=pen)
        draw.line([(x0 + 2, y1 - 2), (x1 - 2, y0 + 2)], fill=(200, 30, 20, 255), width=pen)
        return img

    def _get_tile_photo(self, tile_kind: str, tile_px: int, order_num: Optional[int] = None, lock: int = PIN_FREE,
                        no_clear: bool = False):
        key = (tile_kind, tile_px, order_num) if not lock else (tile_kind, tile_px, order_num, lock)
        if no_clear:
            key += ("no_clear",)
        if key in self._tile_photo_cache:
            return self._tile_photo_cache[key]

        # Match HEAD's exact 54x54 subsample(3, 3) native PhotoImage for unbadged <=8x8 tiles
        if tile_px == NATIVE_TILE_PX and order_num is None and not lock and not no_clear:
            native = self._fallback_photos.get(tile_kind)
            if native is not None:
                self._tile_photo_cache[key] = native
                return native

        base = self._base_pil_tiles.get(tile_kind)
        if base is not None:
            try:
                tile_img = base.resize((tile_px, tile_px), _NEAREST)
                if order_num is not None:
                    tile_img = self._composite_order_badge(tile_img, order_num, tile_px)
                if lock:
                    tile_img = self._draw_lock_icon(tile_img, tile_px, lock)
                if no_clear:
                    tile_img = self._draw_no_clear_mark(tile_img, tile_px, tile_kind in ("crimson", "warped"))
                photo = _create_pil_photo(tile_img, master=self.host_window)
                self._tile_photo_cache[key] = photo
                self._keep_images.append(photo)
                return photo
            except Exception:
                pass

        fallback = self._fallback_photos.get(tile_kind)
        if fallback is not None:
            self._tile_photo_cache[key] = fallback
            return fallback

        rel_path = _TILE_TEXTURE_PATHS.get(tile_kind)
        if rel_path:
            try:
                raw_photo = _create_tk_photo(_resolve_asset_path(rel_path), master=self.host_window)
                photo = raw_photo.subsample(3, 3)
                self._fallback_photos[tile_kind] = photo
                self._tile_photo_cache[key] = photo
                self._keep_images.extend([raw_photo, photo])
                return photo
            except Exception:
                pass
        return None

    @staticmethod
    def _measure_order_badge(
        order_num: int, tile_px: int, corner: str = "br", draw_obj=None, compact: bool = False
    ) -> Tuple[int, int, int, int, int, int, int, int, object, str]:
        """Compute local badge box & text placement inside a tile_px x tile_px tile for corner ('br'|'tl'|'tr'|'bl')."""
        text = str(order_num)
        if compact and tile_px < 34:
            min_font = 9 if tile_px < 28 else 11
            font_px = max(min_font, int(round(tile_px * 0.34)))
            pad_x = 2 if tile_px < 28 else 3
            pad_y = 1 if tile_px < 28 else 2
        else:
            font_px = max(13, int(round(tile_px * 0.28)))
            pad_x = max(3, int(round(tile_px * 0.06)))
            pad_y = max(2, int(round(tile_px * 0.05)))
        font_obj = _load_badge_font(font_px)
        try:
            if draw_obj is None:
                probe = Image.new("RGBA", (tile_px, tile_px), (0, 0, 0, 0))
                draw_obj = ImageDraw.Draw(probe)
            bbox = draw_obj.textbbox((0, 0), text, font=font_obj)
            tw = max(1, bbox[2] - bbox[0])
            th = max(1, bbox[3] - bbox[1])
            ox, oy = bbox[0], bbox[1]
        except Exception:
            tw, th = 7 * len(text), font_px
            ox, oy = 0, 0
        bw = tw + 2 * pad_x
        bh = th + 2 * pad_y
        if corner == "tl":
            x0, y0 = 1, 1
            x1, y1 = min(tile_px - 1, x0 + bw), min(tile_px - 1, y0 + bh)
        elif corner == "tr":
            x1, y0 = tile_px - 1, 1
            x0, y1 = max(0, x1 - bw), min(tile_px - 1, y0 + bh)
        elif corner == "bl":
            x0, y1 = 1, tile_px - 1
            x1, y0 = min(tile_px - 1, x0 + bw), max(0, y1 - bh)
        else:  # "br"
            x1, y1 = tile_px - 1, tile_px - 1
            x0, y0 = max(0, x1 - bw), max(0, y1 - bh)
        return x0, y0, x1, y1, ox, oy, pad_x, pad_y, font_obj, text

    def _composite_order_badge(
        self, tile_img: Image.Image, order_num: int, tile_px: int, corner: str = "br"
    ) -> Image.Image:
        img = tile_img.copy()
        draw = ImageDraw.Draw(img)
        x0, y0, x1, y1, ox, oy, pad_x, pad_y, font_obj, text = self._measure_order_badge(
            order_num, tile_px, corner=corner, draw_obj=draw
        )
        if corner == "br":
            self._badge_rects[(tile_px, int(order_num))] = (x0, y0, x1, y1)
        draw.rectangle([(x0, y0), (x1, y1)], fill=(16, 16, 18, 235), outline=(95, 95, 100, 255))
        draw.text((x0 + pad_x - ox, y0 + pad_y - oy), text, fill=(248, 248, 248, 255), font=font_obj)
        return img

    def _build_card(self, parent, title: str, accent: str = HEADER_BG):
        card = tk.Frame(parent, bg=CARD_BG, highlightbackground=CARD_BORDER, highlightthickness=1)
        header = tk.Frame(card, bg=accent)
        header.pack(fill=tk.X)
        title_lbl = tk.Label(
            header,
            text=title,
            bg=accent,
            fg=colours.fg,
            font=self._scaled_font("Segoe UI Semibold", 10),
            anchor="w",
            padx=self._pad(10),
            pady=self._pad(5),
        )
        title_lbl.pack(side=tk.LEFT, fill=tk.X, expand=True)
        arrow = tk.Label(header, bg=accent, fg=colours.fg, font=self._scaled_font("Segoe UI", 10), padx=self._pad(10))
        arrow.pack(side=tk.RIGHT)
        body = tk.Frame(card, bg=CARD_BG, padx=self._pad(10), pady=self._pad(8))
        self._make_collapsible(title, (header, title_lbl, arrow), arrow, body)
        return card, body

    def _make_collapsible(self, key: str, clickable, arrow, body):
        """Clicking a card's header folds it away or opens it again; which are folded is remembered."""
        def _show(collapsed: bool):
            arrow.config(text="\u25b8" if collapsed else "\u25be")
            if collapsed:
                body.pack_forget()
            else:
                body.pack(fill=tk.BOTH, expand=True)

        def _toggle(_event=None):
            folded = set(self._get_pref("collapsed_cards", None) or [])
            folded ^= {key}
            self._save_pref("collapsed_cards", sorted(folded))
            _show(key in folded)
            self.right_canvas.update_idletasks()
            if self.right_pane.winfo_reqheight() <= self.right_canvas.winfo_height():
                self.right_canvas.yview_moveto(0)  # nothing left to scroll to

        def _open():
            folded = set(self._get_pref("collapsed_cards", None) or [])
            if key in folded:
                folded.discard(key)
                self._save_pref("collapsed_cards", sorted(folded))
                _show(False)

        if not hasattr(self, "_card_openers"):
            self._card_openers = {}
        self._card_openers[key] = _open
        for widget in clickable:
            widget.configure(cursor="hand2")
            widget.bind("<Button-1>", _toggle)
        _show(key in (self._get_pref("collapsed_cards", None) or []))

    def _build_and_place_card(self, parent, title: str, row: int):
        card, body = self._build_card(parent, title)
        card.grid(row=row, column=0, sticky="ew", pady=(0, self._pad(6)))
        self._cards_by_title = getattr(self, "_cards_by_title", {})
        self._cards_by_title[title] = card
        return card, body

    def rebuild_grid(self):
        """Rebuild the clickable grid tiles to match self.L.size."""
        rows = max(1, min(MAX_SIDE_LEN, int(self.L.size.length)))
        cols = max(1, min(MAX_SIDE_LEN, int(self.L.size.width)))
        self.L.size = Dimensions(rows, cols)
        self.L.disp_coords.sort(key=lambda d: d.timestamp)
        in_bounds = [d for d in self.L.disp_coords if 0 <= d.row < rows and 0 <= d.col < cols]
        self.L.disp_coords = in_bounds
        self.L.num_disps = len(in_bounds)
        # a dispenser always stands on nylium, so a blocked block under one (only from a hand-edited file) is removed,
        # as placing a dispenser does
        taken = {(d.row, d.col) for d in in_bounds}
        self.L.blocked_blocks = [
            (int(b[0]), int(b[1])) for b in self.L.blocked_blocks
            if 0 <= int(b[0]) < rows and 0 <= int(b[1]) < cols and (int(b[0]), int(b[1])) not in taken
        ]
        self._prune_no_clear_blocks()

        for row_btns in self.grid_buttons:
            for btn in row_btns:
                try:
                    btn.destroy()
                except Exception:
                    pass
        self.grid_buttons = []
        self.grid_states = [[0] * cols for _ in range(rows)]

        disp_map = {(d.row, d.col): (idx + 1, d) for idx, d in enumerate(self.L.disp_coords)}
        blocked_set = set(self.L.blocked_blocks)
        no_clear_set = set(self.L.no_clear_blocks)
        nylium_key = "warped" if self.L.nylium_type == WARPED else "crimson"
        tile_px = self._compute_tile_size(rows, cols)
        self._tile_positions = {}

        for r in range(rows):
            row_widgets: List[tk.Button] = []
            for c in range(cols):
                if (r, c) in disp_map:
                    order_num, disp = disp_map[(r, c)]
                    self.grid_states[r][c] = 1
                    kind = "cleared" if disp.cleared == CLEARED else "dispenser"
                    photo = self._get_tile_photo(kind, tile_px, order_num, self._lock_of(disp), (r, c) in no_clear_set)
                elif (r, c) in blocked_set:
                    photo = self._get_tile_photo("blocked", tile_px)
                else:
                    photo = self._get_tile_photo(nylium_key, tile_px, no_clear=(r, c) in no_clear_set)

                btn = tk.Button(
                    self.grid_frame,
                    image=photo,
                    relief=tk.RAISED,
                    bd=1,
                    highlightthickness=0,
                    bg=colours.phtalo_green,
                    activebackground=colours.dark_blue_grey,
                    cursor="hand2",
                )
                btn._photo = photo
                btn.grid(row=r, column=c, padx=0, pady=0)
                self._tile_positions[btn] = (r, c)
                btn.bind("<ButtonPress-1>", lambda ev, rl=r, cl=c: self._on_tile_left_press(ev, rl, cl), add="+")
                btn.bind("<B1-Motion>", self._on_tile_left_drag, add="+")
                btn.bind("<ButtonRelease-1>", lambda ev, rl=r, cl=c, b=btn: self._on_tile_left_release(ev, rl, cl, b))
                btn.bind("<Button-2>", lambda _ev, rl=r, cl=c: self.set_cleared_or_blocked(rl, cl))
                btn.bind("<Button-3>", lambda _ev, rl=r, cl=c: self.display_block_info(rl, cl))
                row_widgets.append(btn)
            self.grid_buttons.append(row_widgets)
        self._center_grid_in_canvas()

    def _refresh_grid_tile_images(self):
        rows, cols = self.L.size.length, self.L.size.width
        if len(self.grid_buttons) != rows or (rows > 0 and len(self.grid_buttons[0]) != cols):
            return
        self.L.disp_coords.sort(key=lambda d: d.timestamp)
        disp_map = {(d.row, d.col): (idx + 1, d) for idx, d in enumerate(self.L.disp_coords)}
        blocked_set = set(map(tuple, self.L.blocked_blocks))
        no_clear_set = set(map(tuple, self.L.no_clear_blocks))
        nylium_key = "warped" if self.L.nylium_type == WARPED else "crimson"
        tile_px = self._compute_tile_size(rows, cols)

        for r in range(rows):
            for c in range(cols):
                btn = self.grid_buttons[r][c]
                if (r, c) in disp_map:
                    order_num, disp = disp_map[(r, c)]
                    self.grid_states[r][c] = 1
                    kind = "cleared" if disp.cleared == CLEARED else "dispenser"
                    photo = self._get_tile_photo(kind, tile_px, order_num, self._lock_of(disp), (r, c) in no_clear_set)
                elif (r, c) in blocked_set:
                    self.grid_states[r][c] = 0
                    photo = self._get_tile_photo("blocked", tile_px)
                else:
                    self.grid_states[r][c] = 0
                    photo = self._get_tile_photo(nylium_key, tile_px, no_clear=(r, c) in no_clear_set)
                btn.config(image=photo)
                btn._photo = photo
