"""A window showing what the running optimiser is looking at, next to the best it has found."""
import math
import time
import tkinter as tk

import numpy as np

from src.assets import colours, i18n
from src.assets.constants import CLEARED, SOLVER_KIRKWOOD, SOLVER_LIGHT, UNCLEARED, WARPED
from src.assets.data_classes import Dispenser
from src.Fast_Dispenser_Distribution import calc_crimson_grid

from .constants import CARD_BG, CARD_BORDER, MUTED_FG

FRAME_MS = 160  # often enough to look alive without taking time from the search
CHART_EVERY = 4  # the chart is the dearest thing to draw and changes slowly
GOLD, TEAL = "#FFD24A", "#35E0C4"
MAX_SAMPLES = 250
MAX_PAST = 9


def _blend(low: str, high: str, amount: float) -> str:
    amount = min(1.0, max(0.0, amount))
    a, b = (tuple(int(c[i: i + 2], 16) for i in (1, 3, 5)) for c in (low, high))
    return "#" + "".join(f"{round(x + (y - x) * amount):02x}" for x, y in zip(a, b))


class _Board:
    """One platform: blocks shaded by how likely they are to fill, dispensers numbered in firing order."""

    def __init__(self, parent, view, title: str, accent: str):
        self.view = view
        frame = tk.Frame(parent, bg=CARD_BG, highlightbackground=CARD_BORDER, highlightthickness=1,
                         padx=view.pad(10), pady=view.pad(8))
        frame.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=view.pad(5))
        tk.Label(frame, text=title, bg=CARD_BG, fg=accent, font=view.font("Segoe UI Semibold", 11)).pack()
        self.size = max(10, view.pad(250) // max(view.length, view.width))
        self.canvas = tk.Canvas(frame, width=view.width * self.size, height=view.length * self.size,
                                bg=CARD_BG, highlightthickness=0)
        self.canvas.pack(pady=view.pad(6))
        self.score = tk.Label(frame, bg=CARD_BG, fg=colours.fg, font=view.font("Segoe UI Semibold", 15))
        self.score.pack()
        self.note = tk.Label(frame, bg=CARD_BG, fg=MUTED_FG, font=view.font("Segoe UI", 9),
                             wraplength=view.pad(270))
        self.note.pack()

        self.blocks, self.plates, self.numbers, self.outlines = [], [], [], []
        inset, edge = max(1, self.size // 7), max(2, self.size // 18)
        for cell in range(view.length * view.width):
            row, col = divmod(cell, view.width)
            x, y = col * self.size, row * self.size
            self.blocks.append(self.canvas.create_rectangle(x, y, x + self.size - 1, y + self.size - 1, width=0))
            self.plates.append(self.canvas.create_rectangle(
                x + inset, y + inset, x + self.size - inset - 1, y + self.size - inset - 1, width=0,
                fill="#8A8A8A", state=tk.HIDDEN))
            self.numbers.append(self.canvas.create_text(
                x + self.size // 2, y + self.size // 2, fill="#FFFFFF",
                font=("Segoe UI", -max(8, self.size * 2 // 5), "bold")))
            self.outlines.append(self.canvas.create_rectangle(
                x + edge, y + edge, x + self.size - edge - 1, y + self.size - edge - 1,
                outline=TEAL, width=edge, state=tk.HIDDEN))
        self._drawn = {}  # item -> options, as asking Tk to change nothing still costs time

    def _set(self, item, **options):
        if self._drawn.get(item) != options:
            self._drawn[item] = options
            self.canvas.itemconfigure(item, **options)

    def draw(self, order, filled, numbered: bool = True, cleared=(), outline=()):
        position = {cell: i for i, cell in enumerate(order)}
        for cell, block in enumerate(self.blocks):
            if cell in self.view.blocked:
                shade = "#0B0B0B"
            else:
                chance = 0.0 if filled is None else float(filled[cell])
                shade = _blend(self.view.nylium_colour, GOLD, chance ** 0.8)
            self._set(block, fill=shade)
            at = position.get(cell)
            self._set(self.plates[cell], state=tk.HIDDEN if at is None else tk.NORMAL,
                      fill="#5B7C99" if cell in cleared else "#7C7C7C")
            self._set(self.numbers[cell], text="" if at is None or not numbered else str(at + 1))
            self._set(self.outlines[cell], state=tk.NORMAL if cell in outline else tk.HIDDEN)


class LiveViewWindow:
    def __init__(self, app, job):
        self.app, self.job, self.feed = app, job, job.live_feed
        info = job.view_info
        self.length, self.width = info["length"], info["width"]
        self.cycles, self.solver = info["cycles"], info["solver"]
        self.blocked = {row * self.width + col for row, col in info["blocked"]
                        if 0 <= row < self.length and 0 <= col < self.width}
        self.warped = info["nylium"] == WARPED
        self.nylium_colour = "#0E3B39" if self.warped else "#3C1013"
        self.pad, self.font = app._pad, app._scaled_font

        self.samples = []  # (seconds, score) of layouts seen
        self.history = []  # (seconds, best score)
        self.past = []  # (score, cells) of each best so far, oldest first
        self._best_filled = None
        self._said = {}
        self._job_after = None
        self._frame = 0
        self._frame = 0

        self.win = tk.Toplevel(app.host_window)
        self.win.title(i18n.tr("Live Search"))
        self.win.configure(bg=colours.bg, padx=self.pad(8), pady=self.pad(8))
        self.win.resizable(False, False)
        self.win.protocol("WM_DELETE_WINDOW", self.close)

        self.status = tk.Label(self.win, bg=colours.bg, fg=colours.fg, font=self.font("Segoe UI Semibold", 11))
        self.status.pack(pady=(0, self.pad(6)))
        boards = tk.Frame(self.win, bg=colours.bg)
        boards.pack(fill=tk.X)
        self.now = _Board(boards, self, "Trying now", colours.menu_gradient[0])
        self.best = _Board(boards, self, "Best so far", GOLD)
        if not self.warped:
            self._caption("Brighter blocks are more likely to be filled. "
                          "Teal outlines show where the best layout has its dispensers.")
        else:
            self._caption("Teal outlines show where the best layout has its dispensers.")

        self._heading("Score over time")
        self.chart_w, self.chart_h = self.pad(590), self.pad(130)
        self.chart = self._strip(self.chart_w, self.chart_h)
        self._heading("Past bests")
        self.past_strip = self._strip(self.chart_w, self.pad(84))

        self.start_score = self._score_of(info["start"])
        self._tick()

    def _caption(self, text: str):
        tk.Label(self.win, text=text, bg=colours.bg, fg=MUTED_FG, font=self.font("Segoe UI", 9),
                 wraplength=self.pad(590)).pack(pady=(self.pad(4), 0))

    def _heading(self, text: str):
        tk.Label(self.win, text=text, bg=colours.bg, fg=colours.fg,
                 font=self.font("Segoe UI Semibold", 10)).pack(anchor="w", padx=self.pad(5), pady=(self.pad(8), 2))

    def _strip(self, width: int, height: int):
        canvas = tk.Canvas(self.win, width=width, height=height, bg=CARD_BG,
                           highlightbackground=CARD_BORDER, highlightthickness=1)
        canvas.pack()
        return canvas

    def exists(self) -> bool:
        try:
            return bool(self.win.winfo_exists())
        except tk.TclError:
            return False

    def close(self):
        if self._job_after is not None:
            try:
                self.win.after_cancel(self._job_after)
            except tk.TclError:
                pass
            self._job_after = None
        if self.exists():
            self.win.destroy()

    # -- scoring -----------------------------------------------------------------------------
    def _evaluate(self, cells, cleared=()):
        """(chance each block gets filled, fungi), or (None, None) where there's no quick way (Warped)."""
        if self.warped or not cells:
            return None, None
        disps = [Dispenser(c // self.width, c % self.width, 0, CLEARED if c in cleared else UNCLEARED)
                 for c in cells]
        # Exact is too slow to recompute every frame, so its blocks are shaded using Kirkwood
        solver = SOLVER_LIGHT if self.solver == SOLVER_LIGHT or self.blocked else SOLVER_KIRKWOOD
        blocked = [(c // self.width, c % self.width) for c in self.blocked]
        grid, _ = calc_crimson_grid(self.length, self.width, disps, self.cycles, blocked, solver_type=solver)
        grid = np.asarray(grid, dtype=float).reshape(-1)
        return grid, float(grid.sum()) / 9.0

    def _score_of(self, start):
        cells = [row * self.width + col for row, col, _ in start]
        cleared = [row * self.width + col for row, col, is_cleared in start if is_cleared]
        try:
            return self._evaluate(cells, cleared)[1]
        except Exception:
            return None

    def _say(self, label, text: str):
        if self._said.get(label) != text:
            self._said[label] = text
            label.config(text=text)

    # -- drawing -----------------------------------------------------------------------------
    def _tick(self):
        if not self.exists():
            return
        running = self.job.status in ("running", "paused")
        paused = self.job.status == "paused" or self.job.is_paused
        currents, best = self.feed.read()
        seconds = self.job.active_elapsed_seconds()
        cells_ok = range(self.length * self.width)
        currents = [c for c in currents if all(cell in cells_ok for cell in c[1])]
        if best is not None and not all(cell in cells_ok for cell in best[1]):
            best = None  # caught halfway through being written

        state = "Paused" if paused else "Searching" if running else "Finished"
        parts = [i18n.tr(state)]
        shown = None
        if currents:
            index = int(time.monotonic() / 3) % len(currents)  # follow each search for a few seconds
            shown = currents[index]
            if len(currents) > 1:
                parts.append(f"{i18n.tr('Following search')} {index + 1} / {len(currents)}")
        self._say(self.status, "  •  ".join(parts))

        best_cells = set(best[1]) if best else set()
        if best is not None:
            self._draw_best(best, seconds)
        else:
            self.best.draw([], None)
            self._say(self.best.score, "–")
            self._say(self.best.note, "Waiting for the first layout...")

        if shown is None:
            self.now.draw([], None)
            self._say(self.now.score, "–")
            self._say(self.now.note, "Waiting for the first layout...")
        else:
            self._draw_current(shown, best, best_cells)
        if running and not paused:
            self.samples += [(seconds, score) for _, _, score in currents if not math.isnan(score)]
            del self.samples[:-MAX_SAMPLES]
        if self._frame % CHART_EVERY == 0 or not running:
            self._draw_chart(seconds, best)
        self._frame += 1

        if running:
            self._job_after = self.win.after(FRAME_MS, self._tick)

    def _draw_current(self, shown, best, best_cells):
        _, cells, score = shown
        skipped = math.isnan(score)
        filled, _ = (None, None) if skipped else self._evaluate(cells)
        self.now.draw(cells, filled, numbered=not skipped, outline=best_cells)
        if skipped:
            self._say(self.now.score, "–")
            self._say(self.now.note, "Skipped: these positions can't beat the best")
            return
        self._say(self.now.score, f"{score:.5f}")
        if best is None or score >= best[0] - 5e-6:
            self._say(self.now.note, "Matches the best")
        else:
            self._say(self.now.note, f"{best[0] - score:.5f} {i18n.tr('behind the best')}")

    def _draw_best(self, best, seconds):
        score, cells, cleared = best
        if self._best_filled != (cells, cleared):
            self._best_filled = (cells, cleared)
            self.best.draw(cells, self._evaluate(cells, cleared)[0], cleared=cleared)
        self._say(self.best.score, f"{score:.5f}")
        note = ""
        if self.start_score:
            gain = 100.0 * (score / self.start_score - 1.0)
            note = f"{gain:+.2f}% {i18n.tr('compared with your starting layout')}"
        self._say(self.best.note, note)
        if not self.history or score > self.history[-1][1] + 1e-9:
            self.history.append((seconds, score))
            self.past = (self.past + [(score, cells)])[-MAX_PAST:]
            self._draw_past()

    def _draw_chart(self, seconds, best):
        chart = self.chart
        chart.delete("all")
        if not self.history:
            return
        left, right, top, bottom = self.pad(54), self.chart_w - self.pad(10), self.pad(12), self.chart_h - self.pad(16)
        scores = sorted(score for _, score in self.samples) or [self.history[0][1]]
        high = self.history[-1][1]
        low = min(scores[len(scores) // 10], self.history[0][1], self.start_score or high)
        low, high = low - (high - low) * 0.08 - 1e-6, high + (high - low) * 0.08 + 1e-6
        span = max(seconds, self.history[-1][0], 1e-6)

        def x(t):
            return left + (right - left) * t / span

        def y(value):
            return bottom - (bottom - top) * (min(high, max(low, value)) - low) / (high - low)

        small = self.font("Segoe UI", 8)
        for value in (low, (low + high) / 2, high):
            chart.create_line(left, y(value), right, y(value), fill="#333333")
            chart.create_text(left - 4, y(value), text=f"{value:.3f}", anchor="e", fill=MUTED_FG, font=small)
        chart.create_text(right, self.chart_h - self.pad(6), text=f"{span:.0f} s", anchor="e", fill=MUTED_FG,
                          font=small)
        if self.start_score:
            chart.create_line(left, y(self.start_score), right, y(self.start_score), fill=MUTED_FG, dash=(3, 3))
            chart.create_text(left + 4, y(self.start_score) - 2, text=i18n.tr("your starting layout"), anchor="sw",
                              fill=MUTED_FG, font=small)
        for t, score in self.samples:
            chart.create_rectangle(x(t), y(score), x(t) + 2, y(score) + 2, width=0, fill=colours.menu_gradient[1])
        points = []
        for t, score in self.history:
            if points:
                points += [x(t), points[-1]]
            points += [x(t), y(score)]
        points += [x(seconds), points[-1]]
        chart.create_line(*points, fill=GOLD, width=2)

    def _draw_past(self):
        strip = self.past_strip
        strip.delete("all")
        slot = self.chart_w // MAX_PAST
        size = max(2, min(slot - self.pad(8), self.pad(58)) // max(self.length, self.width))
        for i, (score, cells) in enumerate(self.past):
            x0, y0 = i * slot + (slot - size * self.width) // 2, self.pad(6)
            latest = i == len(self.past) - 1
            for cell in range(self.length * self.width):
                row, col = divmod(cell, self.width)
                colour = (GOLD if latest else "#B8B8B8") if cell in cells else self.nylium_colour
                strip.create_rectangle(x0 + col * size, y0 + row * size, x0 + (col + 1) * size - 1,
                                       y0 + (row + 1) * size - 1, width=0, fill=colour)
            strip.create_text(i * slot + slot // 2, self.pad(74), text=f"{score:.4f}",
                              fill=GOLD if latest else MUTED_FG, font=self.font("Segoe UI", 8))
