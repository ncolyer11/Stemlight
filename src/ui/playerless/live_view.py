"""A window showing what the running optimiser is looking at, next to the best it has found."""
import math
import re
import sys
import tkinter as tk

import numpy as np

from src.ui.common import colours
from src import i18n
from src.core.constants import (CLEARED, OPTIMISER_DISPLAY_NAMES, OPTIMISER_SA, SOLVER_DISPLAY_NAMES,
                                  SOLVER_KIRKWOOD, SOLVER_LIGHT, UNCLEARED, WARPED)
from src.core.data_classes import Dispenser
from src.ui.common.helpers import (
    ClickMenuBar,
    get_monitor_work_area,
    popup_bounds,
    set_title_and_icon,
    swap_window_menu,
)
from src.model.foliage_grid import (
    calc_crimson_grid, crimson_fungus_chances, crimson_fungus_chances_per_cycle, warped_foliage_chances,
)
from src.optimiser.live_feed import SearchTrace

from .constants import BTN_DARK_FG, CANCEL_PROMPT, CARD_BG, CARD_BORDER, DISABLED_FG, MUTED_FG

FRAME_MS = 160  # often enough to look alive without taking time from the search
MINIS_PER_FRAME = 3  # with every search shown, they take turns to be redrawn
FAST_FRAME_MS = 90  # when the search runs in other processes and only one board needs redrawing
CHART_EVERY = 4  # the chart is the dearest thing to draw and changes slowly
PAST_IN_VIEW = 9  # past bests visible at once; the rest are a scroll away
GOLD = "#FFD24A"
CLEARED_PLATE = "#4E8FD0"  # a cleared dispenser
WITHIN, OVER = "#4CD08A", "#FF6B4A"  # within the bone meal limit, or over it
TREND, ROLLING = "#F2F2F2", "#C58CFF"
ROLL_SECONDS = {"slow": 6.0, "medium": 3.0, "fast": 1.0}  # of search time spent following each search


def trend_curve(times, scores, annealing: bool, at):
    """A least squares trend through the dots, evaluated at ``at``.

    Annealing is fitted with an S-curve: flat while hot, climbing as it cools, then levelling off.
    The exact searches have no expected shape, so they just get a logarithmic curve.
    """
    span = max(float(times.max()), 1e-6)
    if not annealing:
        slope, base = np.polyfit(np.log(times + 0.02 * span), scores, 1)
        return base + slope * np.log(at + 0.02 * span)
    middles, widths = np.meshgrid(np.linspace(0.0, span, 25), span * np.geomspace(0.01, 0.5, 12))
    middles, widths = middles.reshape(-1, 1), widths.reshape(-1, 1)
    shapes = 1.0 / (1.0 + np.exp(-np.clip((times - middles) / widths, -50.0, 50.0)))
    centred = shapes - shapes.mean(axis=1, keepdims=True)
    power = np.maximum((centred ** 2).sum(axis=1), 1e-12)
    heights = centred @ (scores - scores.mean()) / power
    best = int(np.argmax(heights ** 2 * power))  # the shape that explains the most
    low = scores.mean() - heights[best] * shapes[best].mean()
    return low + heights[best] / (1.0 + np.exp(-np.clip((at - middles[best]) / widths[best], -50.0, 50.0)))


def rolling_average(times, scores):
    """(times, scores) averaged over a window of neighbouring dots."""
    order = np.argsort(times, kind="stable")
    window = max(5, len(scores) // 12)
    kernel = np.ones(min(window, len(scores)))
    weight = np.convolve(np.ones(len(scores)), kernel, mode="same")
    return times[order], np.convolve(scores[order], kernel, mode="same") / weight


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
        if compact:
            self.score.config(width=7)
        if not compact:
            self.cost = tk.Label(self.frame, bg=CARD_BG, fg=MUTED_FG, font=view.font("Segoe UI Semibold", 9))
            if view.bm_limit is not None:
                self.cost.pack()
            self.note = tk.Label(self.frame, bg=CARD_BG, fg=MUTED_FG, font=view.font("Segoe UI", 9),
                                 wraplength=view.pad(270), height=2)
            self.note.pack()

        self.blocks, self.plates, self.numbers, self.marks = [], [], [], []
        inset = max(1, self.size // 7)
        for cell in range(view.length * view.width):
            row, col = divmod(cell, view.width)
            x, y = col * self.size, row * self.size
            self.blocks.append(self.canvas.create_rectangle(x, y, x + self.size - 1, y + self.size - 1, width=0))
            self.plates.append(self.canvas.create_rectangle(
                x + inset, y + inset, x + self.size - inset - 1, y + self.size - inset - 1, width=0,
                fill="#8A8A8A", state=tk.HIDDEN))
            mark = max(3, self.size // 4)
            self.marks.append(self.canvas.create_rectangle(
                x + inset, y + inset, x + inset + mark, y + inset + mark, width=1, outline="#F2F2F2",
                state=tk.HIDDEN))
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
            lock = self.view.locks.get(cell, 0) if at is not None else 0
            self._set(self.marks[cell], state=tk.NORMAL if lock else tk.HIDDEN, fill=GOLD if lock == 2 else "")


class LiveViewWindow:
    def __init__(self, app, job):
        self.app, self.job, self.feed = app, job, job.live_feed
        info = job.view_info
        self.length, self.width = info["length"], info["width"]
        self.cycles, self.solver = info["cycles"], info["solver"]
        self.model = {key: info[key] for key in ("post_growth_cycles", "wart_occlusion", "root_popping") if key in info}
        self.blocked = {row * self.width + col for row, col in info["blocked"]
                        if 0 <= row < self.length and 0 <= col < self.width}
        self.locks = {row * self.width + col: pin for (row, col), pin in info.get("locks", {}).items()}
        self.warped = info["nylium"] == WARPED
        self.nylium_colour = "#3C1013"  # the same ramp up to yellow on both nyliums
        self.pad, self.font = app._pad, app._scaled_font
        self.bm_limit = info.get("bm_limit")  # most bone meal a fungus may cost, if limited

        if job.trace is None:
            job.trace = SearchTrace(self.bm_limit, self.length * self.width)
        self.trace = job.trace
        self.annealing = job.chosen_mode == OPTIMISER_SA
        self.follow = None  # the search being followed, or None to take turns
        self._boxes = {}  # search (None for taking turns) -> its box
        self._past_drawn = 0
        self._size = (0, 0)
        self._best_filled = None
        self._said = {}
        self._job_after = None
        self._frame = 0

        self.win = tk.Toplevel(app.host_window)
        set_title_and_icon(self.win, "Live Search", skip_prg_name=True)
        self.win.configure(bg=colours.bg)
        self.win.resizable(False, False)
        # note which of this and the app was last used, so a popup can leave that one just beneath it
        app._live_view_in_front = False
        self.win.bind("<FocusIn>", lambda _e: setattr(app, "_live_view_in_front", True), add="+")
        self._host_top = app.host_window.winfo_toplevel()
        self._host_focus_bind = self._host_top.bind(
            "<FocusIn>", lambda _e: setattr(app, "_live_view_in_front", False), add="+")
        self.win.protocol("WM_DELETE_WINDOW", self.close)

        self._build_menu()
        self.body = tk.Frame(self.win, bg=colours.bg, padx=self.pad(8), pady=self.pad(8))
        self.body.pack(fill=tk.BOTH, expand=True)
        self.box_row = tk.Frame(self.body, bg=colours.bg)
        self.box_row.pack(pady=(0, self.pad(6)))
        # holds the row's height before the boxes arrive, so nothing below moves when they do
        tk.Frame(self.box_row, bg=colours.bg, width=0, height=self.pad(30)).pack(side=tk.LEFT)
        self.status = tk.Label(self.body, bg=colours.bg, fg=colours.fg, font=self.font("Segoe UI Semibold", 11))
        self.status.pack(pady=(0, self.pad(6)))
        if self.bm_limit is not None:
            tk.Label(
                self.body, bg=colours.bg, fg=colours.fg, font=self.font("Segoe UI", 10), wraplength=self.pad(590),
                text=f"{i18n.tr('Only layouts with at least this much net bone meal can be the best:')} "
                     f"{self.bm_limit:.2f}",
            ).pack(pady=(0, self.pad(6)))
        boards = tk.Frame(self.body, bg=colours.bg)
        boards.pack(fill=tk.X)
        self.boards = boards
        left = tk.Frame(boards, bg=colours.bg)
        left.grid(row=0, column=0, sticky="nsew", padx=self.pad(5))
        self.now = _Board(left, self, "Trying now", colours.menu_gradient[0])
        self.now.frame.pack(fill=tk.BOTH, expand=True)
        self.all_frame = tk.Frame(left, bg=CARD_BG, highlightbackground=CARD_BORDER, highlightthickness=1,
                                  padx=self.pad(4), pady=self.pad(4))
        self.minis = []
        self.best = _Board(boards, self, "Best so far", GOLD)
        self.best.frame.grid(row=0, column=1, sticky="nsew", padx=self.pad(5))
        for column in (0, 1):  # two equal halves whatever is written in them
            boards.grid_columnconfigure(column, weight=1, uniform="board", minsize=self.pad(300))
        key = ["Brighter blocks are more likely to be filled."]
        if self.locks:
            key.append("A small gold square marks a Fully Locked dispenser, an outlined one a Position Locked dispenser.")
        self.key_caption = self._caption(" ".join(i18n.tr(sentence) for sentence in key))

        self.chart_heading = self._heading("Score over time")
        self.chart_w, self.chart_h = self.pad(590), self.pad(110)
        self.chart = self._strip(self.chart_w, self.chart_h)
        legend = tk.Frame(self.body, bg=colours.bg, width=self.chart_w, height=1)
        legend.pack()
        legend.pack_propagate(False)
        tried = colours.menu_gradient[1]
        if self.bm_limit is None:
            keys = [(tried, "\u25aa", "Dots: layouts being tried")]
        else:
            keys = [(tried, "\u25aa", "Tried, within the limit"), (OVER, "\u25aa", "Tried, below the limit")]
        keys.append((GOLD, "\u2501", "Best so far"))
        self.legend = legend
        self._legend_keys = []  # (the mark and its words, the tick box that shows it or None)

        def add_key(colour, mark, text, var=None):
            key = tk.Frame(legend, bg=colours.bg)
            tk.Label(key, text=mark, bg=colours.bg, fg=colour,
                     font=self.font("Segoe UI", 11)).pack(side=tk.LEFT, padx=(0, 2))
            tk.Label(key, text=text, bg=colours.bg, fg=MUTED_FG, font=self.font("Segoe UI", 9)).pack(side=tk.LEFT)
            self._legend_keys.append((key, var))

        for colour, mark, text in keys:
            add_key(colour, mark, text)
        for var, colour, text in ((self.trend_var, TREND, "S-curve fit" if self.annealing else "Log fit"),
                                  (self.rolling_var, ROLLING, "Rolling average")):
            add_key(colour, "\u2501", text, var)
        self._sync_legend()
        self.ball_box = tk.Frame(self.body, bg=colours.bg)
        tk.Label(self.ball_box, text="Ball on a hill (lower is better)", bg=colours.bg, fg=colours.fg,
                 font=self.font("Segoe UI Semibold", 10)).pack(anchor="w", padx=self.pad(5), pady=(self.pad(8), 2))
        self.ball_h = self.pad(96)
        self.ball = tk.Canvas(self.ball_box, width=self.chart_w, height=self.ball_h, bg=CARD_BG,
                              highlightbackground=CARD_BORDER, highlightthickness=1)
        self.ball.pack()
        self.past_heading = self._heading("Past bests")
        if self.ball_var.get():
            self.ball_box.pack(fill=tk.X, before=self.past_heading)
        self.past_strip = self._strip(self.chart_w, self.pad(84))
        self.past_bar = tk.Scrollbar(self.body, orient="horizontal", command=self.past_strip.xview)
        self.past_strip.configure(xscrollcommand=self.past_bar.set)
        self.past_bar.pack(fill=tk.X, padx=self.pad(5))

        buttons = tk.Frame(self.body, bg=colours.bg)
        buttons.pack(pady=(self.pad(8), 0))
        self.pause_button = self._button(buttons, "Pause", app.toggle_pause_optimisation, "#4DA6FF")
        self.cancel_button = self._button(buttons, "Cancel", app.request_cancel, colours.dark_orange)
        self.cancel_button.bind("<Shift-Button-1>", app.cancel_now, add="+")
        self.cancel_prompt = tk.Label(self.body, bg=colours.bg, fg="#FF9D5C", wraplength=self.pad(690),
                                      font=self.font("Segoe UI Semibold", 9))
        self.cancel_prompt.pack()

        self.start_score = self._score_of(info["start"])
        self._tick()
        self._full_size = (self.now.size, self.best.size)
        self._fit_screen()
        self._redraw()  # at the heights that fit
        self._place_beside(app.host_window, app.left_pane)
        self._hold_size()
        self._keep_on_screen()

    def _build_menu(self):
        pref = self.app._get_pref
        self.show_all_var = tk.BooleanVar(self.win, bool(pref("live_view_all_searches", False)))
        self.trend_var = tk.BooleanVar(self.win, bool(pref("live_view_trendline", False)))
        self.rolling_var = tk.BooleanVar(self.win, bool(pref("live_view_rolling_average", False)))
        self.ball_var = tk.BooleanVar(self.win, self.annealing and bool(pref("live_view_ball", False)))
        speed = pref("live_view_roll_speed", "medium")
        self.speed_var = tk.StringVar(self.win, speed if speed in ROLL_SECONDS else "medium")

        font = self.font("Segoe UI", 9)
        # the same dark bar the other windows have
        bar = ClickMenuBar(self.win, bg=CARD_BG, fg=colours.fg, active_bg=colours.bg_widget)
        file_menu = tk.Menu(self.win, tearoff=0, font=font)
        file_menu.add_command(label="Exit", command=self.close)  # closes this window; the search carries on
        bar.add_cascade(label="File", menu=file_menu)
        view_menu = tk.Menu(self.win, tearoff=0, font=font)
        for label, var, key in (("Show all searches at once", self.show_all_var, "live_view_all_searches"),
                                ("Score over time trendline", self.trend_var, "live_view_trendline"),
                                ("Rolling average", self.rolling_var, "live_view_rolling_average")):
            view_menu.add_checkbutton(label=label, variable=var,
                                      command=lambda v=var, k=key: self._set_view(k, bool(v.get())))
        speed_menu = tk.Menu(view_menu, tearoff=0, font=font)
        for value in ROLL_SECONDS:
            speed_menu.add_radiobutton(label=value.capitalize(), variable=self.speed_var, value=value,
                                       command=lambda: self._set_view("live_view_roll_speed", self.speed_var.get()))
        view_menu.add_cascade(label="Roll-through speed", menu=speed_menu)
        view_menu.add_checkbutton(label="Ball on a hill", variable=self.ball_var, command=self._toggle_ball,
                                  state=tk.NORMAL if self.annealing else tk.DISABLED)
        bar.add_cascade(label="View", menu=view_menu)
        self.menu_bar, self.view_menu = bar, view_menu
        swap_window_menu(self.win, bar)

    def _set_view(self, key: str, value):
        self.app._save_pref(key, value)
        self._sync_legend()
        self._redraw()

    def _toggle_ball(self):
        self.app._save_pref("live_view_ball", bool(self.ball_var.get()))
        if self.ball_var.get():
            self.ball_box.pack(fill=tk.X, before=self.past_heading)
        else:
            self.ball_box.pack_forget()
        self._size = (0, 0)  # let the window take its new height
        self._fit_screen()
        self._redraw()
        self.win.geometry("")
        self._hold_size()
        self._keep_on_screen()

    def _draw_ball(self, slot):
        """One search's walk as a hill it has drawn behind itself, hot on the left and cold on the right."""
        canvas, trail = self.ball, self.feed.trail(slot)
        canvas.delete("all")
        small = self.font("Segoe UI", 8)
        left, right, top, bottom = self.pad(10), self.chart_w - self.pad(10), self.pad(18), self.ball_h - self.pad(16)
        for at, anchor, text in ((left, "w", "Hot"), (right, "e", "Cold")):
            canvas.create_text(at, self.ball_h - self.pad(6), text=i18n.tr(text), anchor=anchor, fill=MUTED_FG,
                               font=small)
        if not trail:
            return
        scores = [score for _, score in trail]
        low, high = min(scores), max(scores)
        spread = max(high - low, 1e-9)
        points = []
        for fraction, score in trail:  # more fungi sits lower
            points += [left + (right - left) * fraction, top + (bottom - top) * (score - low) / spread]
        if len(points) >= 4:
            ground = self.ball_h
            canvas.create_polygon(points[0], ground - self.pad(14), *points, points[-2], ground - self.pad(14),
                                  fill="#22323C", outline="")
            canvas.create_line(*points, fill=colours.menu_gradient[0])
        canvas.create_line(left, bottom, right, bottom, fill=GOLD, dash=(3, 3))  # the best it has been
        x, y, r = points[-2], points[-1], self.pad(5)
        canvas.create_oval(x - r, y - 2 * r, x + r, y, fill=GOLD, outline="#FFF2B0")
        canvas.create_text(right, self.pad(8), text=f"{scores[-1]:.5f}", anchor="e", fill=colours.fg, font=small)

    def _redraw(self):
        """Show a change of view at once, including after the search has finished."""
        if self._job_after is not None:
            self.win.after_cancel(self._job_after)
            self._job_after = None
        self._frame = 0  # so the chart is redrawn too
        self._tick()

    def _sync_legend(self):
        """Centre the shown keys under the chart, onto more lines if they don't fit its width."""
        self.legend.update_idletasks()
        gap, lines, line, used = self.pad(10), [], [], 0
        for key, var in self._legend_keys:
            if var is not None and not var.get():
                key.place_forget()
                continue
            width = key.winfo_reqwidth()
            if line and used + width > self.chart_w:
                lines.append((line, used - gap))
                line, used = [], 0
            line.append((key, width))
            used += width + gap
        lines.append((line, used - gap))
        y = 0
        height = max([key.winfo_reqheight() for key, _ in self._legend_keys] or [1])
        for keys, total in lines:
            x = max(0, (self.chart_w - total) // 2)
            for key, width in keys:
                key.place(x=x, y=y)
                x += width + gap
            y += height
        self.legend.configure(height=y)

    def _pick(self, slot):
        """Follow one search, or take turns between them when ``slot`` is None."""
        self.follow = slot
        if self.show_all_var.get():
            self.show_all_var.set(False)
            self.app._save_pref("live_view_all_searches", False)
        self._redraw()

    def _sync_boxes(self, slots, shown, show_all: bool):
        """A box for each search and one for taking turns; filled in means picked, outlined means on show."""
        if len(slots) < 2:
            return
        if list(self._boxes) != [*slots, None]:
            for box in self._boxes.values():
                box.destroy()
            self._boxes = {}
            for number, slot in enumerate([*slots, None], start=1):
                box = tk.Label(self.box_row, text="Auto" if slot is None else str(number), cursor="hand2",
                               width=5 if slot is None else 3, pady=self.pad(2), highlightthickness=2,
                               font=self.font("Segoe UI Semibold", 9))
                box.pack(side=tk.LEFT, padx=self.pad(3))
                box.bind("<Button-1>", lambda _event, s=slot: self._pick(s))
                self._boxes[slot] = box
        for slot, box in self._boxes.items():
            picked = not show_all and slot == self.follow
            on_show = not show_all and slot == shown
            look = (picked, on_show)
            if self._said.get((box, "look")) != look:
                self._said[(box, "look")] = look
                outline = colours.menu_gradient[0] if picked or on_show else CARD_BORDER
                box.config(bg=colours.menu_gradient[0] if picked else CARD_BG,
                           fg=BTN_DARK_FG if picked else colours.fg,
                           highlightbackground=outline, highlightcolor=outline)

    def _hold_size(self):
        """Only ever let the window grow, so it doesn't jitter as the text in it changes."""
        self.win.update_idletasks()
        if not self.exists():  # a queued language change can close this window in there
            return
        size = (max(self._size[0], self.win.winfo_reqwidth()), max(self._size[1], self.win.winfo_reqheight()))
        if size != self._size:
            self._size = size
            self.win.geometry(f"{size[0]}x{size[1]}")

    def _button(self, parent, text: str, command, colour: str):
        def _clicked():
            command()
            if self.exists():  # cancelling closes the window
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
        if sys.platform == "win32":  # the monitor the app is on, which needn't be the main one
            host = self.app.host_window
            _, top, _, bottom = get_monitor_work_area(host, x=host.winfo_rootx() + host.winfo_width() // 2,
                                                      y=host.winfo_rooty() + host.winfo_height() // 2)
            return bottom - top - self.pad(40)  # the title bar
        # leave room for the title bar, menu bar and task bar
        return int(self.win.winfo_screenheight() * 0.91) - self.pad(20)

    def _excess_height(self) -> int:
        self.win.update_idletasks()
        return self.win.winfo_reqheight() - self._usable_height()

    def _fit_screen(self):
        """Make the window short enough for the screen: smaller boards first, then shorter graphs,
        then without the line explaining the colours."""
        for board, size in zip((self.now, self.best), self._full_size):
            board.resize(size)
        self.chart_h, self.ball_h = self.pad(110), self.pad(96)
        self.chart.configure(height=self.chart_h)
        self.ball.configure(height=self.ball_h)
        if not self.key_caption.winfo_manager():
            self.key_caption.pack(pady=(self.pad(4), 0), before=self.chart_heading)
        excess = self._excess_height()
        if excess <= 0:
            return
        for board in (self.now, self.best):
            board.resize(max(self.pad(120) // max(self.length, self.width), board.size - -(-excess // self.length)))
        for canvas, name, least in ((self.chart, "chart_h", 70), (self.ball, "ball_h", 60)):
            excess = self._excess_height()
            if excess <= 0:
                return
            setattr(self, name, max(self.pad(least), getattr(self, name) - excess))
            canvas.configure(height=getattr(self, name))
        if self._excess_height() > 0:
            self.key_caption.pack_forget()

    def _place_beside(self, host, left_pane):
        """Beside the app, else over the grid area, never over the Parameters panel."""
        self.win.update_idletasks()
        width, height = self.win.winfo_reqwidth(), self.win.winfo_reqheight()
        # but not off the side: of the screen, or of the app if that's on a screen further right
        left, top, right, bottom = popup_bounds(self.win, host.winfo_rootx() + host.winfo_width() // 2,
                                                host.winfo_rooty() + host.winfo_height() // 2)
        if sys.platform != "win32":  # where the bounds are of one screen, the app may be on one further right
            right = max(right, host.winfo_rootx() + host.winfo_width())
        host_left, host_right = host.winfo_rootx(), host.winfo_rootx() + host.winfo_width()
        if host_right + width <= right:
            x = host_right  # beside the app on the right
        elif host_left - width >= left:
            x = host_left - width  # or on the left
        else:  # over the grid area, ending where the Parameters panel starts so that panel and its buttons stay clear
            try:
                x = self.app.right_outer.winfo_rootx() - width
            except tk.TclError:
                x = left_pane.winfo_rootx() + left_pane.winfo_width() - width
            x = max(x, left)
        y = host.winfo_rooty() + (host.winfo_height() - height) // 2
        y = min(y, min(bottom, top + self._usable_height()) - height)
        self.win.geometry(f"+{max(left, x)}+{max(top, y)}")

    def _keep_on_screen(self):
        """Move the window up if its bottom has ended up below the screen or behind the task bar."""
        self.win.update_idletasks()
        place = re.match(r"\d+x\d+\+(-?\d+)\+(-?\d+)", self.win.geometry())
        if place is None:
            return
        x, y = int(place.group(1)), int(place.group(2))
        top_of_inside = self.win.winfo_rooty()
        _, top, _, bottom = get_monitor_work_area(self.win, x=self.win.winfo_rootx() + self._size[0] // 2,
                                                  y=top_of_inside + self.pad(40))
        excess = top_of_inside + self._size[1] + self.pad(10) - bottom
        if excess > 0:
            self.win.geometry(f"+{x}+{max(top, y - excess)}")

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
            self._said = {key: value for key, value in self._said.items()
                          if key == "buttons" or isinstance(key, tuple)}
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
        label = tk.Label(self.body, text=text, bg=colours.bg, fg=MUTED_FG, font=self.font("Segoe UI", 9),
                         wraplength=self.pad(590))
        label.pack(pady=(self.pad(4), 0))
        return label

    def _heading(self, text: str):
        label = tk.Label(self.body, text=text, bg=colours.bg, fg=colours.fg, font=self.font("Segoe UI Semibold", 10))
        label.pack(anchor="w", padx=self.pad(5), pady=(self.pad(8), 2))
        return label

    def _strip(self, width: int, height: int):
        canvas = tk.Canvas(self.body, width=width, height=height, bg=CARD_BG,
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
        bind_id, self._host_focus_bind = getattr(self, "_host_focus_bind", None), None
        if bind_id:  # don't leave this window's focus handler on the host
            try:
                self._host_top.unbind("<FocusIn>", bind_id)
            except Exception:
                pass
        if self.exists():
            self.win.destroy()

    # -- scoring -----------------------------------------------------------------------------
    def _evaluate(self, cells, cleared=(), solver=None):
        """(chance each block gets filled, fungi). Warped has no fungi figure here, only the shading."""
        if not cells:
            return None, None
        disps = [Dispenser(c // self.width, c % self.width, 0, CLEARED if c in cleared else UNCLEARED)
                 for c in cells]
        # Exact is too slow to recompute every frame, so its blocks are shaded using Kirkwood
        if solver is None:
            solver = SOLVER_LIGHT if self.solver == SOLVER_LIGHT else SOLVER_KIRKWOOD
        blocked = [(c // self.width, c % self.width) for c in self.blocked]
        if self.warped:
            grid = warped_foliage_chances(self.length, self.width, disps, self.cycles, blocked)
            # a cleared block's figure counts every cycle, so can go over a full block
            return np.minimum(np.asarray(grid, dtype=float).reshape(-1), 1.0), None
        post_growth = self.model.get("post_growth_cycles")
        out = calc_crimson_grid(
            self.length, self.width, disps, self.cycles, blocked, solver_type=solver,
            return_per_step=post_growth is not None,
            wart_occlusion=bool(self.model.get("wart_occlusion")), root_popping=bool(self.model.get("root_popping")),
        )
        if post_growth is not None:
            grid, _, per_disp = out
            chances = crimson_fungus_chances_per_cycle(self.length, self.width, disps, self.cycles, post_growth)
            fungi = float(np.sum(per_disp * chances[None, :, :, :]))
        else:
            grid = out[0]
            fungi = float(np.sum(grid * crimson_fungus_chances(self.length, self.width, disps)))
        # a cleared block's figure counts every cycle, so can go over a full block
        return np.minimum(np.asarray(grid, dtype=float).reshape(-1), 1.0), fungi

    def _score_of(self, start):
        cells = [row * self.width + col for row, col, _ in start]
        cleared = [row * self.width + col for row, col, is_cleared in start if is_cleared]
        try:  # once, so with the chosen model, as the scores it's compared with are
            return self._evaluate(cells, cleared, solver=self.solver)[1]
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
        if show_all != bool(self.all_frame.winfo_manager()):
            if show_all:
                self.now.frame.pack_forget()
                self.all_frame.pack(fill=tk.BOTH, expand=True)
            else:
                self.all_frame.pack_forget()
                self.now.frame.pack(fill=tk.BOTH, expand=True)

        state = ("Paused: {} optimiser ({})" if paused else
                 "Searching with {} optimiser ({})" if running else "Finished: {} optimiser ({})")
        shown = None
        slots = [current[0] for current in currents]
        if currents:
            if self.follow in slots:
                index = slots.index(self.follow)
            else:  # a few seconds of search time each
                index = int(seconds / ROLL_SECONDS[self.speed_var.get()]) % len(currents)
            shown = currents[index]
        # the names without their bracketed tags
        names = (OPTIMISER_DISPLAY_NAMES[self.job.chosen_mode], SOLVER_DISPLAY_NAMES[self.solver])
        self._say(self.status, i18n.tr(state.format(*(name.split(" (")[0] for name in names))))
        self._sync_boxes(slots, None if shown is None else shown[0], show_all)

        self.trace.record(self.feed, seconds, dots=False)  # so the graph has the best shown above it
        if self._past_drawn != len(self.trace.past):
            self._draw_past()
        if best is not None:
            self._draw_best(best)
        else:
            self.best.draw([], None)
            self._say(self.best.score, "–")
            self._say(self.best.note, "Waiting for the first layout..." if running else self._no_layout_note())

        if show_all:
            self._draw_all(currents)
        elif shown is None:
            self.now.draw([], None)
            self._say(self.now.score, "–")
            self._say(self.now.note, "Waiting for the first layout..." if running else "")
        else:
            self._draw_current(shown, best)
        if self.ball_var.get() and shown is not None:
            self._draw_ball(self.follow if self.follow in slots else shown[0])
        if self._frame % CHART_EVERY == 0 or not running:
            self._draw_chart(seconds)
        self._frame += 1
        if self._size != (0, 0):
            self._hold_size()

        if running and self.exists():
            self._job_after = self.win.after(FAST_FRAME_MS if several and not show_all else FRAME_MS, self._tick)

    def _no_layout_note(self) -> str:
        """Why a search that has ended has no best layout ("" if it found one, or stopped on an error)."""
        done = self.job.done_payload
        if done is None or done[2] or done[8] is not None:
            return ""
        return ("Cancelled before a feasible layout was found." if done[7]
                else "No layout found that meets the minimum Net Bone Meal.")

    def _over(self, cost: float) -> bool:
        return self.trace.over(cost)

    def _say_cost(self, board, cost: float):
        text = "" if math.isnan(cost) else f"{i18n.tr('Net bone meal:')} {cost:.2f}"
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
            self._say(self.now.note, "More fungi than the best, but below the net bone meal minimum" if more
                      else "Below the net bone meal minimum, so it doesn't count")
        elif best is None or score >= best[0] - 5e-6:
            self._say(self.now.note, "Matches the best")
        else:
            self._say(self.now.note, f"{best[0] - score:.5f} {i18n.tr('behind the best')}")

    def _draw_best(self, best):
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

    def _draw_chart(self, seconds):
        """Every dot since the search began (from 0 s on the left), the picked search's standing out."""
        chart, history = self.chart, self.trace.history
        chart.delete("all")
        everyone = self.trace.samples
        samples = [s for s in everyone if self.follow is None or s[2] == self.follow]  # what the lines follow
        if not history and not everyone:
            return
        left, right, top, bottom = self.pad(54), self.chart_w - self.pad(10), self.pad(12), self.chart_h - self.pad(16)
        scores = [s[3] for s in everyone] + [score for _, score in history]
        if self.start_score:
            scores.append(self.start_score)
        low, high = min(scores), max(scores)
        low, high = low - (high - low) * 0.05 - 1e-6, high + (high - low) * 0.08 + 1e-6
        span = max(seconds, history[-1][0] if history else 0.0, 1e-6)

        def x(t):
            return left + (right - left) * t / span

        def y(value):
            return bottom - (bottom - top) * (min(high, max(low, value)) - low) / (high - low)

        small = self.font("Segoe UI", 8)
        for value in (low, (low + high) / 2, high):
            chart.create_line(left, y(value), right, y(value), fill="#333333")
            chart.create_text(left - 4, y(value), text=f"{value:.3f}", anchor="e", fill=MUTED_FG, font=small)
        for at, anchor, text in ((left, "w", "0 s"), (right, "e", f"{span:.0f} s")):
            chart.create_text(at, self.chart_h - self.pad(6), text=text, anchor=anchor, fill=MUTED_FG, font=small)
        if self.start_score:
            chart.create_line(left, y(self.start_score), right, y(self.start_score), fill=MUTED_FG, dash=(3, 3))
            label = chart.create_text(left + 4, y(self.start_score) - 2, text=i18n.tr("your starting layout"),
                                      anchor="sw", fill=MUTED_FG, font=small)
            behind = chart.create_rectangle(chart.bbox(label), width=0, fill=CARD_BG)  # keeps the lines off the words
            chart.tag_lower(behind, label)
        inside, outside = colours.menu_gradient[1], OVER
        if self.follow is not None:  # the others go dim and underneath
            dim = (_blend(CARD_BG, inside, 0.45), _blend(CARD_BG, outside, 0.45))
            for _, t, slot, score, over in everyone:
                if slot != self.follow:
                    chart.create_rectangle(x(t), y(score), x(t) + 2, y(score) + 2, width=0, fill=dim[over])
        size = 2 if self.follow is None else 3
        for _, t, _, score, over in samples:
            chart.create_rectangle(x(t), y(score), x(t) + size, y(score) + size, width=0,
                                   fill=outside if over else inside)
        points = []
        for t, score in history:
            if points:
                points += [x(t), points[-1]]
            points += [x(t), y(score)]
        if points:
            points += [x(seconds), points[-1]]
            chart.create_line(*points, fill=GOLD, width=2)
        r = max(2, self.pad(3))
        for t, score in history:  # a small cross at each step, as a tiny one can't be seen in the line
            for dx in (-r, r):
                chart.create_line(x(t) - dx, y(score) - r, x(t) + dx, y(score) + r, fill="#FFF2B0", tags="step")
        if len(samples) < 8:
            return
        times = np.array([s[1] for s in samples])
        values = np.array([s[3] for s in samples])
        lines = []
        if self.rolling_var.get():
            lines.append((ROLLING, *rolling_average(times, values)))
        if self.trend_var.get() and times.max() > times.min():
            at = np.linspace(times.min(), times.max(), 80)
            lines.append((TREND, at, trend_curve(times, values, self.annealing, at)))
        for colour, at, curve in lines:
            chart.create_line(*[v for t, value in zip(at, curve) for v in (x(t), y(value))], fill=colour, width=2)

    def _draw_past(self):
        """Add the new bests to the strip, keeping to the latest unless it has been scrolled back."""
        strip, past = self.past_strip, self.trace.past
        slot = self.chart_w // PAST_IN_VIEW
        size = max(2, min(slot - self.pad(8), self.pad(58)) // max(self.length, self.width))
        at_end = strip.xview()[1] >= 0.999
        if self._past_drawn:  # the one that was newest is no longer gold
            strip.itemconfigure("latest", fill="#B8B8B8")
            strip.itemconfigure("latest_score", fill=MUTED_FG)
            strip.dtag("all", "latest")
            strip.dtag("all", "latest_score")
        for i in range(self._past_drawn, len(past)):
            score, cells = past[i]
            latest = i == len(past) - 1
            x0, y0 = i * slot + (slot - size * self.width) // 2, self.pad(6)
            for cell in range(self.length * self.width):
                row, col = divmod(cell, self.width)
                taken = cell in cells
                colour = (GOLD if latest else "#B8B8B8") if taken else self.nylium_colour
                strip.create_rectangle(x0 + col * size, y0 + row * size, x0 + (col + 1) * size - 1,
                                       y0 + (row + 1) * size - 1, width=0, fill=colour,
                                       tags=("latest",) if latest and taken else ())
            strip.create_text(i * slot + slot // 2, self.pad(74), text=f"{score:.4f}",
                              fill=GOLD if latest else MUTED_FG, font=self.font("Segoe UI", 8),
                              tags=("latest_score",) if latest else ())
        self._past_drawn = len(past)
        strip.configure(scrollregion=(0, 0, max(self.chart_w, len(past) * slot), self.pad(84)))
        if at_end:
            strip.xview_moveto(1.0)
