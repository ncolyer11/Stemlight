"""A window showing what the running optimiser is looking at, next to the best it has found."""
import math
import tkinter as tk

import numpy as np

from src.assets import colours, i18n
from src.assets.constants import CLEARED, SOLVER_KIRKWOOD, SOLVER_LIGHT, UNCLEARED, WARPED
from src.assets.data_classes import Dispenser
from src.assets.helpers import set_title_and_icon
from src.Fast_Dispenser_Distribution import calc_crimson_grid

from .constants import BTN_DARK_FG, CANCEL_PROMPT, CARD_BG, CARD_BORDER, DISABLED_FG, MUTED_FG

FRAME_MS = 160  # often enough to look alive without taking time from the search
MINIS_PER_FRAME = 3  # with every search shown, they take turns to be redrawn
FAST_FRAME_MS = 90  # when the search runs in other processes and only one board needs redrawing
CHART_EVERY = 4  # the chart is the dearest thing to draw and changes slowly
GOLD = "#FFD24A"
CLEARED_PLATE = "#4E8FD0"  # a cleared dispenser
WITHIN, OVER = "#4CD08A", "#FF6B4A"  # within the bone meal limit, or over it
MAX_SAMPLES = 300
MAX_PAST = 9


def _blend(low: str, high: str, amount: float) -> str:
    amount = min(1.0, max(0.0, amount))
    a, b = (tuple(int(c[i: i + 2], 16) for i in (1, 3, 5)) for c in (low, high))
    return "#" + "".join(f"{round(x + (y - x) * amount):02x}" for x, y in zip(a, b))


class _Board:
    """One platform: blocks shaded by how likely they are to fill, dispensers numbered in firing order.

    ``compact`` is the small form, with just a name and a score, used to show every search at once.
    The caller places ``frame``.
    """

    def __init__(self, parent, view, title: str, accent: str, compact: bool = False):
        self.view = view
        self.frame = tk.Frame(parent, bg=CARD_BG, padx=view.pad(2 if compact else 10), pady=view.pad(2 if compact else 8))
        if not compact:
            self.frame.configure(highlightbackground=CARD_BORDER, highlightthickness=1)
        tk.Label(self.frame, text=title, bg=CARD_BG, fg=accent,
                 font=view.font("Segoe UI", 8) if compact else view.font("Segoe UI Semibold", 11)).pack()
        self.size = max(4 if compact else 10, view.pad(84 if compact else 250) // max(view.length, view.width))
        self.canvas = tk.Canvas(self.frame, width=view.width * self.size, height=view.length * self.size,
                                bg=CARD_BG, highlightthickness=0)
        self.canvas.pack(pady=0 if compact else view.pad(6))
        self.score = tk.Label(self.frame, bg=CARD_BG, fg=colours.fg,
                              font=view.font("Segoe UI Semibold", 8 if compact else 15))
        self.score.pack()
        if not compact:
            self.cost = tk.Label(self.frame, bg=CARD_BG, fg=MUTED_FG, font=view.font("Segoe UI Semibold", 9))
            if view.bm_limit is not None:
                self.cost.pack()
            self.note = tk.Label(self.frame, bg=CARD_BG, fg=MUTED_FG, font=view.font("Segoe UI", 9),
                                 wraplength=view.pad(270))
            self.note.pack()

        self.blocks, self.plates, self.numbers = [], [], []
        inset = max(1, self.size // 7)
        for cell in range(view.length * view.width):
            row, col = divmod(cell, view.width)
            x, y = col * self.size, row * self.size
            self.blocks.append(self.canvas.create_rectangle(x, y, x + self.size - 1, y + self.size - 1, width=0))
            self.plates.append(self.canvas.create_rectangle(
                x + inset, y + inset, x + self.size - inset - 1, y + self.size - inset - 1, width=0,
                fill="#8A8A8A", state=tk.HIDDEN))
            self.numbers.append(self.canvas.create_text(
                x + self.size // 2, y + self.size // 2, fill="#FFFFFF",
                font=("Segoe UI", -max(7, self.size * 2 // (3 if compact else 5)), "bold")))
        self._drawn = {}  # item -> options, as asking Tk to change nothing still costs time

    def resize(self, size: int):
        factor = size / self.size
        self.size = size
        self.canvas.configure(width=self.view.width * size, height=self.view.length * size)
        self.canvas.scale("all", 0, 0, factor, factor)
        for number in self.numbers:
            self.canvas.itemconfigure(number, font=("Segoe UI", -max(8, size * 2 // 5), "bold"))

    def _set(self, item, **options):
        if self._drawn.get(item) != options:
            self._drawn[item] = options
            self.canvas.itemconfigure(item, **options)

    def draw(self, order, filled, numbered: bool = True, cleared=()):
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
                      fill=CLEARED_PLATE if cell in cleared else "#7C7C7C")
            self._set(self.numbers[cell], text="" if at is None or not numbered else str(at + 1))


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
        self.bm_limit = info.get("bm_limit")  # most bone meal a fungus may cost, if limited

        self.samples = []  # (seconds, score, over the limit) of layouts seen
        self.history = []  # (seconds, best score)
        self.past = []  # (score, cells) of each best so far, oldest first
        self._best_filled = None
        self._said = {}
        self._job_after = None
        self._frame = 0
        self._sample_every = 1  # frames between chart dots; grows so the dots always cover the whole run

        self.win = tk.Toplevel(app.host_window)
        set_title_and_icon(self.win, "Live Search", skip_prg_name=True)
        self.win.configure(bg=colours.bg, padx=self.pad(8), pady=self.pad(8))
        self.win.resizable(False, False)
        self.win.protocol("WM_DELETE_WINDOW", self.close)

        self.status = tk.Label(self.win, bg=colours.bg, fg=colours.fg, font=self.font("Segoe UI Semibold", 11))
        self.status.pack(pady=(0, self.pad(6)))
        if self.bm_limit is not None:
            tk.Label(
                self.win, bg=colours.bg, fg=colours.fg, font=self.font("Segoe UI", 10), wraplength=self.pad(590),
                text=f"{i18n.tr('Only layouts costing less bone meal per fungus than this can be the best:')} "
                     f"{self.bm_limit:.2f}",
            ).pack(pady=(0, self.pad(6)))
        self.show_all_var = tk.BooleanVar(value=bool(app._get_pref("live_view_all_searches", False)))
        self.show_all_chk = tk.Checkbutton(
            self.win, text="Show all searches at once", variable=self.show_all_var, command=self._toggle_all,
            bg=colours.bg, fg=colours.fg, selectcolor=CARD_BG, activebackground=colours.bg,
            activeforeground=colours.fg, highlightthickness=0, font=self.font("Segoe UI", 9),
        )  # only packed once there is more than one search
        boards = tk.Frame(self.win, bg=colours.bg)
        boards.pack(fill=tk.X)
        self.boards = boards
        left = tk.Frame(boards, bg=colours.bg)
        left.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=self.pad(5))
        self.now = _Board(left, self, "Trying now", colours.menu_gradient[0])
        self.now.frame.pack(fill=tk.BOTH, expand=True)
        self.all_frame = tk.Frame(left, bg=CARD_BG, highlightbackground=CARD_BORDER, highlightthickness=1,
                                  padx=self.pad(4), pady=self.pad(4))
        self.minis = []
        self.best = _Board(boards, self, "Best so far", GOLD)
        self.best.frame.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=self.pad(5))
        key = ["Brighter blocks are more likely to be filled."] if not self.warped else []
        key.append("A blue dispenser is a cleared one: its block is emptied between cycles.")
        self._caption(" ".join(i18n.tr(sentence) for sentence in key))

        self._heading("Score over time")
        self.chart_w, self.chart_h = self.pad(590), self.pad(110)
        self.chart = self._strip(self.chart_w, self.chart_h)
        legend = tk.Frame(self.win, bg=colours.bg)
        legend.pack()
        tried = colours.menu_gradient[1]
        if self.bm_limit is None:
            keys = [(tried, "\u25aa", "Dots: layouts being tried")]
        else:
            keys = [(tried, "\u25aa", "Tried, within the limit"), (OVER, "\u25aa", "Tried, over the limit")]
        keys.append((GOLD, "\u2501", "Best so far"))
        for colour, mark, text in keys:
            tk.Label(legend, text=mark, bg=colours.bg, fg=colour,
                     font=self.font("Segoe UI", 11)).pack(side=tk.LEFT, padx=(self.pad(10), 2))
            tk.Label(legend, text=text, bg=colours.bg, fg=MUTED_FG,
                     font=self.font("Segoe UI", 9)).pack(side=tk.LEFT)
        self._heading("Past bests")
        self.past_strip = self._strip(self.chart_w, self.pad(84))

        buttons = tk.Frame(self.win, bg=colours.bg)
        buttons.pack(pady=(self.pad(8), 0))
        self.pause_button = self._button(buttons, "Pause", app.toggle_pause_optimisation, "#4DA6FF")
        self.cancel_button = self._button(buttons, "Cancel", app.request_cancel, colours.dark_orange)
        self.cancel_button.bind("<Shift-Button-1>", app.cancel_now, add="+")
        self.cancel_prompt = tk.Label(self.win, bg=colours.bg, fg="#FF9D5C", wraplength=self.pad(690),
                                      font=self.font("Segoe UI Semibold", 9))
        self.cancel_prompt.pack()

        self.start_score = self._score_of(info["start"])
        self._tick()
        self._fit_screen()
        self._centre_on(app.host_window)

    def _button(self, parent, text: str, command, colour: str):
        def _clicked():
            command()
            self._sync_buttons()

        button = tk.Button(parent, text=text, command=_clicked, bg=colour, fg=BTN_DARK_FG,
                           activebackground=colour, activeforeground=BTN_DARK_FG, disabledforeground=DISABLED_FG,
                           relief=tk.RAISED, bd=2, highlightthickness=0, font=self.font("Segoe UI Semibold", 10),
                           padx=self.pad(16), pady=self.pad(4), cursor="hand2")
        button.pack(side=tk.LEFT, padx=self.pad(5))
        button.colour = colour
        return button

    def _sync_buttons(self):
        """Match the buttons to the search, which may be paused or cancelled from the main window."""
        running = self.job.status in ("running", "paused") and not self.job.cancelling
        self._say(self.cancel_prompt, CANCEL_PROMPT if running and self.app.cancel_armed() else "")
        state = (running, self.job.is_paused)
        if self._said.get("buttons") == state:
            return
        self._said["buttons"] = state
        for button in (self.pause_button, self.cancel_button):
            button.config(state=tk.NORMAL if running else tk.DISABLED,
                          bg=button.colour if running else colours.bg_widget,
                          cursor="hand2" if running else "arrow")
        self.pause_button.config(text="Resume" if running and self.job.is_paused else "Pause")

    def _usable_height(self) -> int:
        return int(self.win.winfo_screenheight() * 0.91)  # leave room for the title bar and task bar

    def _fit_screen(self):
        """Shrink the two boards if the window would otherwise be too tall for the screen."""
        self.win.update_idletasks()
        excess = self.win.winfo_reqheight() - self._usable_height()
        if excess <= 0:
            return
        for board in (self.now, self.best):
            board.resize(max(self.pad(120) // max(self.length, self.width), board.size - -(-excess // self.length)))

    def _centre_on(self, host):
        self.win.update_idletasks()
        x = host.winfo_rootx() + (host.winfo_width() - self.win.winfo_reqwidth()) // 2
        y = host.winfo_rooty() + (host.winfo_height() - self.win.winfo_reqheight()) // 2
        y = min(y, self._usable_height() - self.win.winfo_reqheight())
        self.win.geometry(f"+{max(0, x)}+{max(0, y)}")

    def _toggle_all(self):
        self.app._save_pref("live_view_all_searches", bool(self.show_all_var.get()))
        if self.job.status not in ("running", "paused"):
            self._tick()  # nothing else will redraw once finished

    def _draw_all(self, currents):
        """Every search side by side."""
        if len(self.minis) != len(currents):
            for mini in self.minis:
                mini.frame.destroy()
            columns = 3 if len(currents) <= 9 else 4
            self.minis = []
            for i in range(len(currents)):
                mini = _Board(self.all_frame, self, f"{i + 1}", colours.menu_gradient[0], compact=True)
                mini.frame.grid(row=i // columns, column=i % columns, padx=1, pady=1)
                self.all_frame.grid_columnconfigure(i % columns, weight=1)
                self.minis.append(mini)
            self._said = {key: value for key, value in self._said.items() if key == "buttons"}
        first = self._frame * MINIS_PER_FRAME
        due = {(first + i) % len(currents) for i in range(min(MINIS_PER_FRAME, len(currents)))}
        for i, (mini, (_, cells, score, cost, cleared)) in enumerate(zip(self.minis, currents)):
            if i not in due:
                continue
            skipped = math.isnan(score)
            filled = None if skipped else self._evaluate(cells, cleared)[0]
            mini.draw(cells, filled, numbered=not skipped, cleared=cleared)
            self._say(mini.score, "\u2013" if skipped else f"{score:.4f}")
            colour = MUTED_FG if skipped else OVER if self._over(cost) else colours.fg
            if self._said.get((mini, "colour")) != colour:
                self._said[(mini, "colour")] = colour
                mini.score.config(fg=colour)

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
        self._sync_buttons()
        currents, best = self.feed.read()
        seconds = self.job.active_elapsed_seconds()
        cells_ok = range(self.length * self.width)
        currents = [c for c in currents if all(cell in cells_ok for cell in c[1])]
        if best is not None and not all(cell in cells_ok for cell in best[1]):
            best = None  # caught halfway through being written

        several = len(currents) > 1
        show_all = several and bool(self.show_all_var.get())
        if several and not self.show_all_chk.winfo_manager():
            self.show_all_chk.pack(before=self.boards)
        if show_all != bool(self.all_frame.winfo_manager()):
            if show_all:
                self.now.frame.pack_forget()
                self.all_frame.pack(fill=tk.BOTH, expand=True)
            else:
                self.all_frame.pack_forget()
                self.now.frame.pack(fill=tk.BOTH, expand=True)

        state = "Paused" if paused else "Searching" if running else "Finished"
        parts = [i18n.tr(state)]
        shown = None
        if currents:
            index = int(seconds / 3) % len(currents)  # each search for a few seconds of search time
            shown = currents[index]
            if several and not show_all:
                parts.append(f"{i18n.tr('Following search')} {index + 1} / {len(currents)}")
        self._say(self.status, "  •  ".join(parts))

        if best is not None:
            self._draw_best(best, seconds)
        else:
            self.best.draw([], None)
            self._say(self.best.score, "–")
            self._say(self.best.note, "Waiting for the first layout...")

        if show_all:
            self._draw_all(currents)
        elif shown is None:
            self.now.draw([], None)
            self._say(self.now.score, "–")
            self._say(self.now.note, "Waiting for the first layout...")
        else:
            self._draw_current(shown, best)
        if running and not paused and self._frame % self._sample_every == 0:
            self.samples += [(seconds, score, self._over(cost))
                             for _, _, score, cost, _ in currents if not math.isnan(score)]
            if len(self.samples) > MAX_SAMPLES:  # thin the old dots out and add new ones less often
                self.samples = self.samples[::2]
                self._sample_every *= 2
        if self._frame % CHART_EVERY == 0 or not running:
            self._draw_chart(seconds, best)
        self._frame += 1

        if running:
            self._job_after = self.win.after(FAST_FRAME_MS if several and not show_all else FRAME_MS, self._tick)

    def _over(self, cost: float) -> bool:
        return self.bm_limit is not None and not cost < self.bm_limit

    def _say_cost(self, board, cost: float):
        text = "" if math.isnan(cost) else f"{i18n.tr('Bone meal per fungus:')} {cost:.2f}"
        self._say(board.cost, text)
        colour = MUTED_FG if math.isnan(cost) else OVER if self._over(cost) else WITHIN
        if self._said.get((board, "colour")) != colour:
            self._said[(board, "colour")] = colour
            board.cost.config(fg=colour)

    def _draw_current(self, shown, best):
        _, cells, score, cost, cleared = shown
        skipped = math.isnan(score)
        filled, _ = (None, None) if skipped else self._evaluate(cells, cleared)
        self.now.draw(cells, filled, numbered=not skipped, cleared=cleared)
        self._say_cost(self.now, math.nan if skipped else cost)
        if skipped:
            self._say(self.now.score, "–")
            self._say(self.now.note, "Skipped: these positions can't beat the best")
            return
        self._say(self.now.score, f"{score:.5f}")
        if self._over(cost):
            more = best is not None and score > best[0] + 5e-6
            self._say(self.now.note, "More fungi than the best, but over the bone meal limit" if more
                      else "Over the bone meal limit, so it doesn't count")
        elif best is None or score >= best[0] - 5e-6:
            self._say(self.now.note, "Matches the best")
        else:
            self._say(self.now.note, f"{best[0] - score:.5f} {i18n.tr('behind the best')}")

    def _draw_best(self, best, seconds):
        score, cells, cleared, cost = best
        self._say_cost(self.best, cost)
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
        scores = sorted(score for _, score, _ in self.samples) or [self.history[0][1]]
        high = max(self.history[-1][1], scores[-1])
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
        for t, score, over in self.samples:
            chart.create_rectangle(x(t), y(score), x(t) + 2, y(score) + 2, width=0,
                                   fill=OVER if over else colours.menu_gradient[1])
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
