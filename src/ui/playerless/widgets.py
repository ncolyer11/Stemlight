import tkinter as tk
import warnings
from src.core.constants import (
    CRIMSON,
    WARPED,
)
from PIL import (
    Image,
    ImageDraw,
)
from typing import List
from src.ui.common import colours
from .constants import (
    CARD_BG,
    HGHT,
    MUTED_FG,
    RAD,
    SWITCH_BASE_H,
    SWITCH_BASE_R,
    SWITCH_BASE_W,
    WDTH,
    _LANCZOS,
)
from .utils import (
    _create_pil_photo,
    _create_tk_photo,
    _resolve_asset_path,
)


class SlideSwitch(tk.Canvas):
    """Rounded Crimson / Warped nylium slide switch preserving original look."""

    def __init__(self, parent, callback=None, ui_scale: float = 1.0, initial_state: int = CRIMSON, **kwargs):
        self._switch_w = max(WDTH, int(round(SWITCH_BASE_W * ui_scale)))
        self._switch_h = max(HGHT, int(round(SWITCH_BASE_H * ui_scale)))
        self._switch_r = max(RAD, int(round(SWITCH_BASE_R * ui_scale)))
        bg = kwargs.pop("bg", CARD_BG)
        super().__init__(
            parent,
            width=self._switch_w,
            height=self._switch_h,
            highlightthickness=0,
            bg=bg,
            cursor="hand2",
            **kwargs,
        )

        self.callback = callback
        self.enabled = True
        self.nylium_type = CRIMSON if initial_state == CRIMSON else WARPED
        self.state = self.nylium_type == CRIMSON
        self._outer_bg = bg
        self._keep_images: List[object] = []

        self._warped_bg = self.create_squircle(self._switch_w, self._switch_h, self._switch_r, colours.warped)
        self._crimson_bg = self.create_squircle(self._switch_w, self._switch_h, self._switch_r, colours.crimson)
        init_bg = self._crimson_bg if self.state else self._warped_bg
        self.new_image = init_bg
        if init_bg is not None:
            self.rect = self.create_image(0, 0, image=init_bg, anchor="nw")
        else:
            fill = colours.crimson if self.state else colours.warped
            self.rect = self.create_rectangle(0, 0, self._switch_w, self._switch_h, fill=fill, outline=self._outer_bg)

        self.switch_image = self._load_circle_knob()
        knob_x = (3 * self._switch_w // 4) if self.state else (self._switch_w // 4)
        if self.switch_image is not None:
            self.oval = self.create_image(knob_x, self._switch_h // 2, image=self.switch_image)
        else:
            r = max(10, int(round(self._switch_h * 0.36)))
            self.oval = self.create_oval(
                knob_x - r,
                self._switch_h // 2 - r,
                knob_x + r,
                self._switch_h // 2 + r,
                fill="#7F3F3F",
                outline="#3A1A1A",
            )
        self.bind("<Button-1>", self.toggle)

    def _load_circle_knob(self):
        circle_path = _resolve_asset_path("src/assets/images/sprites/netherrack_circle.png")
        diameter = max(20, int(round(self._switch_h * 0.86)))
        try:
            img = Image.open(circle_path).convert("RGBA")
            img = img.resize((diameter, diameter), _LANCZOS)
            knob = _create_pil_photo(img, master=self)
            self._keep_images.append(knob)
            return knob
        except Exception:
            try:
                raw = _create_tk_photo(circle_path, master=self)
                knob = raw.subsample(4, 4)
                self._keep_images.extend([raw, knob])
                return knob
            except Exception as exc:
                warnings.warn(f"Failed to load SlideSwitch knob texture '{circle_path}': {exc}", RuntimeWarning)
                return None

    def set_enabled(self, enabled: bool):
        self.enabled = bool(enabled)
        try:
            self.configure(cursor="hand2" if self.enabled else "arrow")
        except Exception:
            pass

    def toggle(self, event=None):
        """Flip between Crimson and Warped and notify callback."""
        if not self.enabled:
            return
        self.assign(WARPED if self.state else CRIMSON)
        if self.callback:
            self.callback()

    def assign(self, nylium_type: int):
        """Set switch visual and state synchronously without firing callback."""
        if nylium_type == WARPED:
            self.nylium_type = WARPED
            self.state = False
            self.new_image = self._warped_bg
            if self._warped_bg is not None:
                self.itemconfig(self.rect, image=self._warped_bg)
            else:
                self.itemconfig(self.rect, fill=colours.warped)
            self._move_knob(self._switch_w // 4)
        else:
            self.nylium_type = CRIMSON
            self.state = True
            self.new_image = self._crimson_bg
            if self._crimson_bg is not None:
                self.itemconfig(self.rect, image=self._crimson_bg)
            else:
                self.itemconfig(self.rect, fill=colours.crimson)
            self._move_knob(3 * self._switch_w // 4)

    def _move_knob(self, knob_x: int):
        """Centre the knob on knob_x; it is an image, or a plain circle if the texture failed to load."""
        knob_y = self._switch_h // 2
        if self.switch_image is not None:
            self.coords(self.oval, knob_x, knob_y)
        else:
            r = max(10, int(round(self._switch_h * 0.36)))
            self.coords(self.oval, knob_x - r, knob_y - r, knob_x + r, knob_y + r)

    def create_squircle(self, width, height, radius, fill):
        try:
            image = Image.new("RGBA", (width, height), (0, 0, 0, 0))
            draw = ImageDraw.Draw(image)
            draw.rounded_rectangle([(0, 0), (width - 1, height - 1)], radius=radius, fill=fill, outline=self._outer_bg)
            photo = _create_pil_photo(image, master=self)
            self._keep_images.append(photo)
            return photo
        except Exception:
            return None


def mouse_glyph(master, button: str, height: int):
    """A small mouse with its "left", "middle" or "right" button lit, drawn so that no icon font is needed."""
    k = 8  # drawn large, then shrunk for smooth edges
    h = height * k
    w = int(round(height * 0.7)) * k
    line, split = max(k, h // 16), int(h * 0.42)
    body = (0, 0, w - 1, h - 1)
    img = Image.new("RGB", (w, h), CARD_BG)
    draw = ImageDraw.Draw(img)
    draw.rounded_rectangle(body, radius=w // 2, fill=colours.bg_widget)
    if button != "middle":
        draw.rectangle((0, 0, w // 2, split) if button == "left" else (w // 2, 0, w, split), fill=colours.aqua_green)
    draw.line((0, split, w, split), fill=MUTED_FG, width=line)
    draw.line((w // 2, 0, w // 2, split), fill=MUTED_FG, width=line)
    if button == "middle":
        half = w // 6
        draw.rounded_rectangle((w // 2 - half - line // 2, h // 9, w // 2 + half + line // 2, split - h // 24),
                               radius=half, fill=colours.aqua_green, outline=CARD_BG, width=line // 2)
    # the outline last, with everything outside the body cut away
    mask = Image.new("L", (w, h), 0)
    ImageDraw.Draw(mask).rounded_rectangle(body, radius=w // 2, fill=255)
    img = Image.composite(img, Image.new("RGB", (w, h), CARD_BG), mask)
    ImageDraw.Draw(img).rounded_rectangle(body, radius=w // 2, outline=MUTED_FG, width=line)
    return _create_pil_photo(img.resize((w // k, h // k), _LANCZOS), master)
