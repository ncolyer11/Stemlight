"""Layer by layer preview of an encoded layout schematic, for Playerful Core Tools."""

import tkinter as tk
from tkinter import font as tkfont

from src import i18n
from src.model import vrm
from src.ui.common import colours as col, helpers
from src.core.constants import NT_MAX_HT, NT_MAX_RAD, NT_MAX_WD


# the encoding concrete in its in-game colour, and what each one means
LEGEND = (
    ("minecraft:red_concrete", "#8E2121", "No VRM"),
    ("minecraft:blue_concrete", "#35399D", "VRM1"),
    ("minecraft:cyan_concrete", "#158991", "VRM2"),
    ("minecraft:light_blue_concrete", "#3AAFD9", "VRM3"),
)
BLOCK_COLOURS = {block: colour for block, colour, _ in LEGEND}
EMPTY_COLOUR = col.bg_widget


def load_layers(path: str) -> list[dict]:
    """The encoded blocks as {(x, z): block id} for each layer from the bottom, as the rates read them.

    Empty if there's no path or the schematic can't be used.
    """
    if not path:
        return []
    try:
        blocks = vrm._validate_and_load_encoding_grid(path)
    except Exception:  # the calculation reports what's wrong with it
        return []
    layers = [{} for _ in range(NT_MAX_HT)]
    for x, y, z, _row, _col, block in blocks:
        layers[y][x, z] = block
    return layers


class LayerPreview(tk.Frame):
    """A strip of neighbouring layers seen from above, with the selected one outlined."""

    def __init__(self, parent, *, ui_scale: float, font):
        super().__init__(parent, bg=col.off_black)
        self.layers: list[dict] = []
        self.index = 0
        self._path = None
        self._tiles: list[tuple[int, int, int]] = []  # left, right, layer index
        self._font = font
        self._max_cell = int(round(14 * ui_scale))  # small enough that several layers fit side by side
        self._text = tkfont.Font(self, font=font)
        self._line = self._text.metrics("linespace")

        header = tk.Frame(self, bg=col.off_black)
        header.pack(fill=tk.X)
        self.title = tk.Label(header, bg=col.off_black, fg=col.fg, font=font, anchor="w")
        self.title.pack(side=tk.LEFT, padx=(0, 8))
        helpers.ToolTip(
            self.title,
            "Each layer seen from above (X to the right, Z downwards), counted up from just above the nylium. "
            "The outlined centre is the trunk. Scroll, click or use the arrow keys to change layer.",
        )
        button_style = dict(
            bg=col.bg_widget, fg=col.fg, activebackground="#454544", activeforeground=col.fg,
            relief=tk.RAISED, bd=2, highlightthickness=0, width=2, pady=0, font=font, cursor="hand2",
            repeatdelay=300, repeatinterval=80,
        )
        tk.Button(header, text="-", command=lambda: self.step(-1), **button_style).pack(side=tk.LEFT)
        tk.Button(header, text="+", command=lambda: self.step(1), **button_style).pack(side=tk.RIGHT)
        self.slider = tk.Scale(
            header, from_=1, to=NT_MAX_HT, orient=tk.HORIZONTAL, showvalue=False, length=60,
            width=int(round(10 * ui_scale)), bg="#6A6A68", activebackground=col.warped,
            troughcolor=col.bg, highlightthickness=0, bd=1, cursor="hand2",
            command=lambda value: self.select(int(float(value)) - 1),
        )
        self.slider.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=4)

        self.canvas = tk.Canvas(
            self, width=1, height=NT_MAX_WD * 8 + 2 * self._line + 12, bg=col.off_black, takefocus=1,
            highlightthickness=1, highlightbackground=col.off_black, highlightcolor="#6A6A68",  # keyboard focus
        )
        self.canvas.pack(fill=tk.BOTH, expand=True)
        self.canvas.bind("<Configure>", lambda _e: self._draw())
        self.canvas.bind("<Button-1>", self._on_click)
        self.canvas.bind("<MouseWheel>", lambda e: self.step(1 if e.delta > 0 else -1))
        self.canvas.bind("<Button-4>", lambda _e: self.step(1))
        self.canvas.bind("<Button-5>", lambda _e: self.step(-1))
        for key, delta in (("<Left>", -1), ("<Down>", -1), ("<Right>", 1), ("<Up>", 1)):
            self.canvas.bind(key, lambda _e, d=delta: self.step(d))

    def show(self, path: str, layers: list[dict]) -> None:
        """Show a schematic, staying on the same layer if it's the one already shown."""
        self.layers = layers
        if path != self._path:
            self._path = path
            self.index = next((i for i, layer in enumerate(layers) if layer), 0)
        self.slider.set(self.index + 1)
        self._update()

    def select(self, index: int) -> None:
        index = max(0, min(index, len(self.layers) - 1))
        if index != self.index:
            self.index = index
            self.slider.set(index + 1)
            self._update()

    def step(self, delta: int) -> None:
        self.select(self.index + delta)

    def _update(self) -> None:
        self.title.configure(text=f"Layer {self.index + 1} of {len(self.layers)}")
        self._draw()

    def _on_click(self, event) -> None:
        self.canvas.focus_set()
        for left, right, index in self._tiles:
            if left <= event.x <= right:
                self.select(index)
                return

    def _draw(self) -> None:
        canvas = self.canvas
        canvas.delete("all")
        self._tiles = []
        width, height = canvas.winfo_width(), canvas.winfo_height()
        margin = 4  # room for the focus ring and the selection outline
        numbers_height, legend_height = self._line, self._line + 4
        # a short window drops the legend, then the layer numbers, to keep the blocks readable
        for numbers, legend in ((True, True), (True, False), (False, False)):
            extra = numbers * numbers_height + legend * legend_height
            cell = min(self._max_cell, (height - extra - 2 * margin) // NT_MAX_WD, (width - 2 * margin) // NT_MAX_WD)
            if cell >= 7:
                break
        if cell < 3 or not self.layers:
            return
        tile, gap = cell * NT_MAX_WD, max(10, cell)
        count = max(1, min(len(self.layers), (width - 2 * margin + gap) // (tile + gap)))
        first = max(0, min(self.index - count // 2, len(self.layers) - count))
        left = (width - count * (tile + gap) + gap) // 2
        for index in range(first, first + count):
            selected = index == self.index
            for x in range(NT_MAX_WD):
                for z in range(NT_MAX_WD):
                    x0, y0 = left + x * cell, margin + z * cell
                    canvas.create_rectangle(
                        x0, y0, x0 + cell - 1, y0 + cell - 1, width=0,
                        fill=BLOCK_COLOURS.get(self.layers[index].get((x, z)), EMPTY_COLOUR),
                    )
            trunk_x, trunk_y = left + NT_MAX_RAD * cell, margin + NT_MAX_RAD * cell
            canvas.create_rectangle(trunk_x, trunk_y, trunk_x + cell - 2, trunk_y + cell - 2, outline="#C8C8C8")
            if selected:
                canvas.create_rectangle(left - 3, margin - 3, left + tile + 1, margin + tile + 1,
                                        outline=col.warped, width=2)
            if numbers:
                canvas.create_text(left + tile // 2, margin + tile + 2, text=str(index + 1), anchor="n",
                                   font=self._font, fill=col.fg if selected else "#8C8C8C")
            self._tiles.append((left, left + tile, index))
            left += tile + gap
        if legend:
            self._draw_legend(margin + tile + numbers_height + 4, width)

    def _draw_legend(self, top: int, width: int) -> None:
        entries = [(colour, i18n.tr(meaning)) for _block, colour, meaning in LEGEND]
        entries.append((EMPTY_COLOUR, i18n.tr("Not harvested")))
        side, gap = self._line // 2 + 2, 10
        widths = [side + 4 + self._text.measure(text) for _colour, text in entries]
        x = max(2, (width - sum(widths) - gap * (len(entries) - 1)) // 2)
        middle = top + self._line // 2
        for (colour, text), entry_width in zip(entries, widths):
            self.canvas.create_rectangle(x, middle - side // 2, x + side, middle + side // 2, fill=colour, width=0)
            self.canvas.create_text(x + side + 4, middle, text=text, anchor="w", font=self._font, fill="#A0A0A0")
            x += entry_width + gap
