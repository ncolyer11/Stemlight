import math
import tkinter as tk
from dataclasses import replace as _dc_replace
from src.core.data_classes import Dimensions
from src.core.constants import (
    CLEARED,
    UNCLEARED,
    WARPED,
)
from typing import (
    Dict,
    List,
    Optional,
    Tuple,
)
from PIL import (
    Image,
    ImageDraw,
)
from src.ui.common.helpers import ToolTip, bind_canvas_mousewheel, get_monitor_work_area, set_title_and_icon
from src.optimiser import symmetry as _symmetry_mod
from src import i18n as _i18n
from src.ui.common import colours
from src.optimiser.discovery import compute_fixed_firing_prefix
from tkinter import messagebox
from .constants import (
    CARD_BG,
    CARD_BORDER,
    DISABLED_FG,
    GALLERY_PAGE_SIZE,
    HEADER_BG,
    MUTED_FG,
)
from .utils import _create_pil_photo


class GalleryMixin:
    @staticmethod
    def _extract_gallery_placements(entry) -> List[Tuple[int, int, int]]:
        """Extract [(row, col, cleared), ...] from a viable-layout metric entry."""
        raw = entry
        if isinstance(entry, dict):
            raw = entry.get("coords", entry.get("placements", []))
        elif isinstance(entry, tuple) and len(entry) >= 3:
            raw = entry[2]
        out: List[Tuple[int, int, int]] = []
        for pos in raw or ():
            if hasattr(pos, "row") and hasattr(pos, "col"):
                out.append((int(pos.row), int(pos.col), int(getattr(pos, "cleared", UNCLEARED))))
            elif isinstance(pos, (list, tuple)) and len(pos) >= 2:
                clr = int(pos[2]) if len(pos) >= 3 else UNCLEARED
                out.append((int(pos[0]), int(pos[1]), clr))
        return out

    def _count_gallery_layouts(self, layouts) -> Tuple[int, int]:
        """(layouts, positions) the gallery shows for these layouts: the same grouping by position up to symmetry."""
        rows, cols = max(1, int(self.L.size.length)), max(1, int(self.L.size.width))
        positions = set()
        for entry in layouts or ():
            pts = self._extract_gallery_placements(entry)
            gkey, _ = _symmetry_mod._align_and_key_geom_d4(pts, rows, cols, self.L.blocked_blocks or ())
            positions.add(gkey)
        return len(layouts or ()), len(positions)

    @staticmethod
    def _display_labels_for_layout(
        placements: List[Tuple[int, int, int]], fixed_k: Optional[int] = None
    ) -> List[Optional[int]]:
        """Return display badge numbers per dispenser (None when order is irrelevant, k+1 for unordered tails)."""
        m = len(placements)
        if m == 0:
            return []
        if fixed_k is None:
            fixed_k = m
        k = max(0, min(m, int(fixed_k)))
        if k == 0:
            return [None] * m
        if k < m - 1:
            return [i + 1 if i < k else k + 1 for i in range(m)]
        return [i + 1 for i in range(m)]

    @staticmethod
    def _arrows_overlap(a, b, tile_px: int) -> bool:
        """Whether two arrows, each ((x1, y1), (x2, y2)), run over one another for part of their length."""
        (ax, ay), (bx, by) = a
        length = math.hypot(bx - ax, by - ay)
        ux, uy = (bx - ax) / length, (by - ay) / length
        # b's ends as (distance along a, distance off a's line)
        (t1, d1), (t2, d2) = (((x - ax) * ux + (y - ay) * uy, (y - ay) * ux - (x - ax) * uy) for x, y in b)
        lo, hi = max(0.0, min(t1, t2)), min(length, max(t1, t2))
        if hi - lo < 0.5 * tile_px:
            return False  # apart, end to end, or crossing
        off_line = (d1 + (d2 - d1) * (t - t1) / (t2 - t1) for t in (lo, hi))
        return all(abs(d) < 0.12 * tile_px for d in off_line)

    @classmethod
    def _arrow_bows(cls, lines, tile_px: int) -> List[int]:
        """How far to bow each arrow so none hides another: 0 is straight, then 1, -1, 2, -2, ...

        The longest of a set that overlap stays straight and the rest curve to alternate sides.
        """
        bows = [0] * len(lines)
        placed: List[int] = []
        for i in sorted(range(len(lines)), key=lambda i: -math.dist(*lines[i])):
            taken = {bows[j] for j in placed if cls._arrows_overlap(lines[j], lines[i], tile_px)}
            while bows[i] in taken:
                bows[i] = -bows[i] if bows[i] > 0 else 1 - bows[i]
            placed.append(i)
        return bows

    @classmethod
    def _compute_arrow_segments(
        cls,
        placements: List[Tuple[int, int, int]],
        tile_px: int,
        fixed_k: Optional[int] = None,
    ) -> List[tuple]:
        """Compute firing-order arrows in board pixels, as
        ``(sx, sy, tip_x, tip_y, base_x, base_y, ux, uy, px, py, is_unordered_tail, shaft_points)``.
        """
        m = len(placements)
        if m < 2:
            return []
        k = m if fixed_k is None else max(0, min(m, int(fixed_k)))
        if k == 0:
            return []

        edges: List[Tuple[int, int, bool]] = []
        if k < m - 1:
            for i in range(k - 1):
                edges.append((i, i + 1, False))
            for j in range(k, m):
                edges.append((k - 1, j, True))
        else:
            for i in range(m - 1):
                edges.append((i, i + 1, False))

        segs = []
        trim_start = float(tile_px) * 0.22
        trim_end = float(tile_px) * 0.26
        head_len = max(5.0, float(tile_px) * 0.21)
        centres = [((c + 0.5) * tile_px, (r + 0.5) * tile_px) for r, c, _ in placements]
        edges = [e for e in edges if math.dist(centres[e[0]], centres[e[1]]) >= 4.0]
        lines = [(centres[i], centres[j]) for i, j, _ in edges]
        for ((x1, y1), (x2, y2)), (_, _, is_unordered), bow in zip(lines, edges, cls._arrow_bows(lines, tile_px)):
            dist = math.hypot(x2 - x1, y2 - y1)
            # the control point of a curve: off to one side of the middle (on the line itself if straight).
            # "To one side" is judged the same way for both directions along a line
            side = 1.0 if (x2 - x1, y2 - y1) > (0, 0) else -1.0
            nx, ny = -(y2 - y1) / dist * side, (x2 - x1) / dist * side
            reach = bow * 0.7 * tile_px
            cx, cy = (x1 + x2) / 2 + nx * reach, (y1 + y2) / 2 + ny * reach
            in_ux, in_uy = (cx - x1) / math.hypot(cx - x1, cy - y1), (cy - y1) / math.hypot(cx - x1, cy - y1)
            ux, uy = (x2 - cx) / math.hypot(x2 - cx, y2 - cy), (y2 - cy) / math.hypot(x2 - cx, y2 - cy)
            px, py = -uy, ux
            s_off = min(trim_start, dist * 0.25)
            e_off = min(trim_end, dist * 0.28)
            sx, sy = x1 + in_ux * s_off, y1 + in_uy * s_off
            tip_x, tip_y = x2 - ux * e_off, y2 - uy * e_off
            if math.hypot(tip_x - sx, tip_y - sy) < 4.0:
                sx, sy, tip_x, tip_y = x1, y1, x2, y2
            base_x = tip_x - ux * head_len
            base_y = tip_y - uy * head_len
            if bow:
                shaft = [
                    ((1 - t) ** 2 * sx + 2 * t * (1 - t) * cx + t * t * base_x,
                     (1 - t) ** 2 * sy + 2 * t * (1 - t) * cy + t * t * base_y)
                    for t in (step / 16 for step in range(17))
                ]
            else:
                shaft = [(sx, sy), (base_x, base_y)]
            segs.append((sx, sy, tip_x, tip_y, base_x, base_y, ux, uy, px, py, is_unordered, shaft))
        return segs

    @staticmethod
    def _dist_box_to_segment(
        bx0: float, by0: float, bx1: float, by1: float, ax: float, ay: float, bx: float, by: float
    ) -> float:
        """Exact Euclidean distance between axis-aligned box [bx0..bx1]x[by0..by1] and segment [A, B]."""
        dx, dy = bx - ax, by - ay
        # Sample dense t plus Liang-Barsky intersection check so crossing the box returns 0.0
        t0, t1 = 0.0, 1.0
        for p, q in ((-dx, ax - bx0), (dx, bx1 - ax), (-dy, ay - by0), (dy, by1 - ay)):
            if abs(p) < 1e-12:
                if q < 0.0:
                    t0 = 2.0
                    break
            else:
                r = q / p
                if p < 0.0:
                    if r > t1:
                        t0 = 2.0
                        break
                    t0 = max(t0, r)
                else:
                    if r < t0:
                        t0 = 2.0
                        break
                    t1 = min(t1, r)
        if t0 <= t1:
            return 0.0

        def _pt_to_box(qx: float, qy: float) -> float:
            cx = max(bx0, min(bx1, qx))
            cy = max(by0, min(by1, qy))
            return math.hypot(qx - cx, qy - cy)

        def _pt_to_seg(qx: float, qy: float) -> float:
            l2 = dx * dx + dy * dy
            if l2 <= 1e-12:
                return math.hypot(qx - ax, qy - ay)
            t = max(0.0, min(1.0, ((qx - ax) * dx + (qy - ay) * dy) / l2))
            return math.hypot(qx - (ax + t * dx), qy - (ay + t * dy))

        best = min(_pt_to_box(ax, ay), _pt_to_box(bx, by))
        for cx in (bx0, bx1):
            for cy in (by0, by1):
                best = min(best, _pt_to_seg(cx, cy))
        return best

    @classmethod
    def _pick_badge_corner(
        cls,
        row: int,
        col: int,
        order_num: int,
        tile_px: int,
        arrow_segs: List[Tuple[float, float, float, float, float, float, float, float, float, float]],
        compact: bool = True,
    ) -> str:
        """Choose the tile corner ('br'|'tl'|'tr'|'bl') with maximum clearance from all arrows."""
        if not arrow_segs:
            return "br"
        shaft_w = max(1, int(round(tile_px * 0.055)))
        outline_half = (shaft_w + 2) * 0.5
        head_half_w = max(2.6, float(tile_px) * 0.11)
        min_safe = outline_half + 1.5

        tile_x = col * tile_px
        tile_y = row * tile_px
        scores: Dict[str, float] = {}
        for corner in ("br", "tl", "tr", "bl"):
            x0, y0, x1, y1, *_ = cls._measure_order_badge(order_num, tile_px, corner=corner, compact=compact)
            gx0, gy0, gx1, gy1 = tile_x + x0, tile_y + y0, tile_x + x1, tile_y + y1
            best_clear = float("inf")
            for _sx, _sy, tip_x, tip_y, base_x, base_y, *_rest, shaft in arrow_segs:
                path = [*shaft, (tip_x, tip_y)]
                d_shaft = min(
                    cls._dist_box_to_segment(gx0, gy0, gx1, gy1, *start, *end) for start, end in zip(path, path[1:])
                ) - outline_half
                d_head = cls._dist_box_to_segment(gx0, gy0, gx1, gy1, base_x, base_y, tip_x, tip_y) - (head_half_w + 1.2)
                best_clear = min(best_clear, d_shaft, d_head)
            scores[corner] = best_clear

        if scores["br"] >= min_safe:
            return "br"
        return max(("br", "tl", "tr", "bl"), key=lambda k: scores[k])

    @classmethod
    def _draw_firing_arrows(
        cls,
        board_img: Image.Image,
        placements: List[Tuple[int, int, int]],
        tile_px: int,
        fixed_k: Optional[int] = None,
    ) -> Image.Image:
        """Overlay sleek firing-order arrows onto a board sprite respecting invariant tail prefix ``fixed_k``."""
        segs = cls._compute_arrow_segments(placements, tile_px, fixed_k=fixed_k)
        if not segs:
            return board_img
        img = board_img.convert("RGBA")
        overlay = Image.new("RGBA", img.size, (0, 0, 0, 0))
        draw = ImageDraw.Draw(overlay)

        shaft_w = max(1, int(round(tile_px * 0.055)))
        outline_w = shaft_w + 2
        head_half_w = max(2.6, float(tile_px) * 0.11)

        for _sx, _sy, tip_x, tip_y, base_x, base_y, ux, uy, px, py, is_unordered, shaft in segs:
            arrow_fill = (86, 186, 98, 245) if is_unordered else (255, 214, 70, 245)
            draw.line(shaft, fill=(15, 15, 18, 220), width=outline_w, joint="curve")
            head_outer = [
                (tip_x + ux * 1.2, tip_y + uy * 1.2),
                (base_x - ux * 0.9 + px * (head_half_w + 1.1), base_y - uy * 0.9 + py * (head_half_w + 1.1)),
                (base_x - ux * 0.9 - px * (head_half_w + 1.1), base_y - uy * 0.9 - py * (head_half_w + 1.1)),
            ]
            draw.polygon(head_outer, fill=(15, 15, 18, 220))

            draw.line(shaft, fill=arrow_fill, width=shaft_w, joint="curve")
            head_inner = [
                (tip_x, tip_y),
                (base_x + px * head_half_w, base_y + py * head_half_w),
                (base_x - px * head_half_w, base_y - py * head_half_w),
            ]
            draw.polygon(head_inner, fill=arrow_fill)

        return Image.alpha_composite(img, overlay)

    def show_unique_layouts_gallery(
        self,
        unique_layouts,
        optimal_fungi: Optional[float] = None,
        *,
        size_override: Optional[Tuple[int, int]] = None,
        nylium_override: Optional[int] = None,
        blocked_override: Optional[list] = None,
        cycles_override: Optional[int] = None,
    ):
        """Open a paginated gallery modal displaying symmetry-unique optimal layouts via composite sprites."""
        layouts = list(unique_layouts or [])
        if not layouts and self.L.disp_coords:
            layouts = [
                (
                    optimal_fungi or 0.0,
                    0.0,
                    [[d.row, d.col, d.cleared] for d in self.L.disp_coords],
                )
            ]

        rows = max(1, int(size_override[0] if size_override is not None else self.L.size.length))
        cols = max(1, int(size_override[1] if size_override is not None else self.L.size.width))
        nylium_val = int(nylium_override if nylium_override is not None else self.L.nylium_type)
        blocked_src = blocked_override if blocked_override is not None else self.L.blocked_blocks
        pos_buckets: Dict[tuple, list] = {}
        for entry in layouts:
            pts = self._extract_gallery_placements(entry)
            gkey, _ = _symmetry_mod._align_and_key_geom_d4(pts, rows, cols, blocked_src or ())
            pos_buckets.setdefault(gkey, []).append(entry)

        grouped_layouts: list = []
        pos_totals: Dict[int, int] = {}
        pos_first_idx: Dict[int, int] = {}
        pos_coords_str: Dict[int, str] = {}
        layout_pos_nums: List[int] = []
        for pos_idx, group_entries in enumerate(pos_buckets.values(), start=1):
            pos_totals[pos_idx] = len(group_entries)
            pos_first_idx[pos_idx] = len(grouped_layouts)
            pts0 = sorted(self._extract_gallery_placements(group_entries[0]))
            pos_coords_str[pos_idx] = ", ".join(
                f"{{{r}, {c}}}" if clr == CLEARED else f"[{r}, {c}]" for r, c, clr in pts0
            )
            for entry in group_entries:
                grouped_layouts.append(entry)
                layout_pos_nums.append(pos_idx)
        layouts = grouped_layouts
        num_positions = len(pos_totals)

        old_win = getattr(self, "_optimal_gallery_win", None)
        if old_win is not None:  # don't strand an already-open gallery
            try:
                old_win.destroy()
            except Exception:
                pass
        win = tk.Toplevel(self.host_window)
        self._optimal_gallery_win = win
        try:
            top_parent = self.host_window.winfo_toplevel() if hasattr(self.host_window, "winfo_toplevel") else self.host_window
            win.transient(top_parent)
        except Exception:
            pass
        try:
            win.withdraw()
        except Exception:
            pass
        set_title_and_icon(win, "Unique Optimal Layouts", skip_prg_name=True)
        win.configure(bg=colours.bg)
        win._keep_images = []

        fungi_word = "Warped" if nylium_val == WARPED else "Crimson"
        nylium_key = "warped" if nylium_val == WARPED else "crimson"
        blocked_set = set(map(tuple, blocked_src))

        try:
            mon_l, mon_t, mon_r, mon_b = get_monitor_work_area(self.host_window)
            sw = int(mon_r - mon_l)
            sh = int(mon_b - mon_t)
        except Exception:
            mon_l, mon_t, mon_r, mon_b = 0, 0, 1920, 1080
            sw, sh = 1920, 1080
        if sw <= 1 or sh <= 1:
            mon_l, mon_t, mon_r, mon_b = 0, 0, 1920, 1080
            sw, sh = 1920, 1080

        count = len(layouts)
        pos_suffix = f" ({num_positions:,} Position{'s' if num_positions != 1 else ''})" if num_positions > 0 else ""
        opt_str = f"  \u2022  Optimal: {self._fmt_num(optimal_fungi)} {fungi_word} Fungi" if optimal_fungi is not None else ""
        hdr_frame = tk.Frame(win, bg=CARD_BG, highlightbackground=CARD_BORDER, highlightthickness=1, padx=self._pad(12), pady=self._pad(8))
        hdr_frame.pack(fill=tk.X, padx=self._pad(10), pady=(self._pad(10), self._pad(6)))
        hdr_title_lbl = tk.Label(
            hdr_frame,
            text=f"{count:,} Unique Optimal Layout{'s' if count != 1 else ''}{pos_suffix}{opt_str}",
            bg=CARD_BG,
            fg=colours.fg,
            font=self._scaled_font("Segoe UI Semibold", 11),
            wraplength=max(420, int(sw * 0.78)),
            justify=tk.LEFT,
            anchor="w",
        )
        hdr_title_lbl.pack(fill=tk.X)
        # Describe the results themselves (a dispenser-range search can return different counts),
        # not whatever the grid currently holds.
        disp_counts = sorted({len(self._extract_gallery_placements(e)) for e in layouts})
        if not disp_counts:
            disp_counts = [int(self.L.num_disps)]
        disp_str = str(disp_counts[0]) if len(disp_counts) == 1 else f"{disp_counts[0]}-{disp_counts[-1]}"
        disp_word = "dispenser" if disp_counts[-1] == 1 else "dispensers"
        cycles_val = int(cycles_override if cycles_override is not None else self.L.cycles)
        cyc_word = "cycle" if cycles_val == 1 else "cycles"
        hdr_sub_lbl = tk.Label(
            hdr_frame,
            text=(
                f"{rows}x{cols} {fungi_word} platform  \u2022  {disp_str} {disp_word}  \u2022  "
                f"{cycles_val} {cyc_word}  \u2022  Grouped by Position  \u2022  "
                "Unlabelled / shared numbers & green arrows = order does not matter"
            ),
            bg=CARD_BG,
            fg=MUTED_FG,
            font=self._scaled_font("Segoe UI", 9),
            wraplength=max(360, int(sw * 0.56)),
            justify=tk.LEFT,
            anchor="w",
        )
        hdr_sub_lbl.pack(fill=tk.X, pady=(self._pad(2), 0))
        win._hdr_sub_lbl = hdr_sub_lbl

        body = tk.Frame(win, bg=colours.bg)
        body.pack(fill=tk.BOTH, expand=True, padx=self._pad(10), pady=(0, self._pad(6)))
        body.grid_rowconfigure(0, weight=1)
        body.grid_columnconfigure(0, weight=0)
        body.grid_columnconfigure(1, weight=1)
        body.grid_columnconfigure(2, weight=0)

        sidebar_w = int(round(190 * self.ui_scale))
        sidebar_outer = tk.Frame(
            body,
            bg=CARD_BG,
            highlightbackground=CARD_BORDER,
            highlightthickness=1,
            width=sidebar_w,
        )
        sidebar_outer.grid(row=0, column=0, rowspan=2, sticky="ns", padx=(0, self._pad(8)))
        try:
            sidebar_outer.grid_propagate(False)
        except Exception:
            pass
        sidebar_outer.grid_rowconfigure(1, weight=1)
        sidebar_outer.grid_columnconfigure(0, weight=1)

        tk.Label(
            sidebar_outer,
            text=f"Positions ({num_positions:,})" if num_positions else "Positions",
            bg=HEADER_BG,
            fg=colours.fg,
            font=self._scaled_font("Segoe UI Semibold", 9),
            anchor="w",
            padx=self._pad(8),
            pady=self._pad(4),
        ).grid(row=0, column=0, columnspan=2, sticky="ew")

        sb_canvas = tk.Canvas(sidebar_outer, bg=CARD_BG, highlightthickness=0, bd=0, width=max(80, sidebar_w - 16))
        sb_vbar = tk.Scrollbar(sidebar_outer, orient="vertical", command=sb_canvas.yview)
        sb_canvas.configure(yscrollcommand=sb_vbar.set)
        sb_canvas.grid(row=1, column=0, sticky="nsew")
        sb_vbar.grid(row=1, column=1, sticky="ns")

        sb_inner = tk.Frame(sb_canvas, bg=CARD_BG)
        sb_win_id = sb_canvas.create_window((0, 0), window=sb_inner, anchor="nw")
        sb_inner.bind("<Configure>", lambda _e: sb_canvas.configure(scrollregion=sb_canvas.bbox("all")))
        sb_canvas.bind("<Configure>", lambda e: sb_canvas.itemconfigure(sb_win_id, width=e.width))
        unbind_sb_wheel = bind_canvas_mousewheel(sidebar_outer, sb_canvas)

        canvas = tk.Canvas(body, bg=colours.bg, highlightthickness=0)
        vbar = tk.Scrollbar(body, orient="vertical", command=canvas.yview)
        hbar = tk.Scrollbar(body, orient="horizontal", command=canvas.xview)
        canvas.configure(yscrollcommand=vbar.set, xscrollcommand=hbar.set)
        canvas.grid(row=0, column=1, sticky="nsew")
        vbar.grid(row=0, column=2, sticky="ns")
        hbar.grid(row=1, column=1, sticky="ew")

        inner = tk.Frame(canvas, bg=colours.bg)
        canvas.create_window((0, 0), window=inner, anchor="nw")
        inner.bind("<Configure>", lambda _e: canvas.configure(scrollregion=canvas.bbox("all")))
        unbind_wheel = bind_canvas_mousewheel(canvas, canvas)

        tile_px = max(26, min(38, int(round(270 * self.ui_scale)) // max(rows, cols)))
        grid_px_w = cols * tile_px
        card_outer_w = grid_px_w + 2 * self._pad(8) + 2 * self._pad(7) + 6

        def _compute_cols_for_width(avail_w: int) -> int:
            usable = max(1, int(avail_w) - self._pad(14))
            fit = max(1, usable // max(1, card_outer_w))
            return max(1, min(fit, max(1, count)))

        max_init_w = max(520, int(sw * 0.64) - sidebar_w)
        desired_init_cols = max(
            1,
            min(
                4,
                max(1, count),
                max(2 if count >= 2 else 1, (max_init_w - 40) // max(1, card_outer_w)),
            ),
        )
        cols_per_row = [desired_init_cols]

        page_size = GALLERY_PAGE_SIZE
        total_pages = max(1, math.ceil(count / page_size))
        current_page = [0]
        page_cards: List[tk.Frame] = []
        page_sections: List[tk.Frame] = []
        page_card_groups: List[List[tk.Frame]] = []
        collapsed_positions: set = set()
        page_sec_meta: Dict[int, dict] = {}
        sidebar_buttons: Dict[int, tk.Button] = {}
        active_sidebar_pos: List[Optional[int]] = [1 if num_positions > 0 else None]
        sprite_cache: Dict[Tuple[str, Optional[int], str], Optional[Image.Image]] = {}
        prefix_cache: Dict[Tuple[Tuple[int, int, int], ...], int] = {}
        page_var = tk.StringVar(value="")
        show_arrows_var = tk.BooleanVar(value=True)

        # the layouts may come from an earlier run, so judge their order on that run's setup
        prefix_core = _dc_replace(
            self.L, size=Dimensions(rows, cols), nylium_type=nylium_val,
            blocked_blocks=list(blocked_src or ()), cycles=int(cycles_override if cycles_override is not None else self.L.cycles))

        def _get_fixed_k_for_card(placements: List[Tuple[int, int, int]]) -> int:
            key = tuple(placements)
            if key not in prefix_cache:
                try:
                    prefix_cache[key] = compute_fixed_firing_prefix(prefix_core, placements)
                except Exception:
                    prefix_cache[key] = len(placements)
            return prefix_cache[key]

        def _cached_pil_sprite(
            kind: str, order_num: Optional[int] = None, corner: str = "br"
        ) -> Optional[Image.Image]:
            s_key = (kind, order_num, corner)
            if s_key not in sprite_cache:
                sprite_cache[s_key] = self._get_pil_tile(kind, tile_px, order_num, corner=corner)
            return sprite_cache[s_key]

        def _build_composite_photo(
            placements: List[Tuple[int, int, int]],
            labels: List[Optional[int]],
            fixed_k: int,
        ):
            base_sprite = _cached_pil_sprite(nylium_key)
            if base_sprite is None:
                return None
            try:
                segs = (
                    self._compute_arrow_segments(placements, tile_px, fixed_k=fixed_k)
                    if show_arrows_var.get()
                    else []
                )
                draw_arrows = len(segs) > 0
                disp_pos_map = {
                    (r, c): (labels[i], clr)
                    for i, (r, c, clr) in enumerate(placements)
                }
                board_img = Image.new("RGBA", (cols * tile_px, rows * tile_px), (20, 48, 36, 255))
                for r in range(rows):
                    y_px = r * tile_px
                    for c in range(cols):
                        if (r, c) in disp_pos_map:
                            lbl_num, clr = disp_pos_map[(r, c)]
                            kind = "cleared" if clr == CLEARED else "dispenser"
                            sprite = _cached_pil_sprite(kind, None if draw_arrows else lbl_num)
                        elif (r, c) in blocked_set:
                            sprite = _cached_pil_sprite("blocked")
                        else:
                            sprite = base_sprite
                        if sprite is None:
                            return None
                        board_img.paste(sprite, (c * tile_px, y_px))
                if draw_arrows:
                    board_img = self._draw_firing_arrows(board_img, placements, tile_px, fixed_k=fixed_k)
                    draw_board = ImageDraw.Draw(board_img)
                    for i, (dr, dc, _clr) in enumerate(placements):
                        lbl_num = labels[i]
                        if lbl_num is not None and 0 <= dr < rows and 0 <= dc < cols:
                            corner = self._pick_badge_corner(dr, dc, lbl_num, tile_px, segs, compact=True)
                            x0, y0, x1, y1, ox, oy, pad_x, pad_y, font_obj, text = self._measure_order_badge(
                                lbl_num, tile_px, corner=corner, draw_obj=draw_board, compact=True
                            )
                            tx, ty = dc * tile_px, dr * tile_px
                            draw_board.rectangle(
                                [(tx + x0, ty + y0), (tx + x1, ty + y1)],
                                fill=(16, 16, 18, 235),
                                outline=(95, 95, 100, 255),
                            )
                            draw_board.text(
                                (tx + x0 + pad_x - ox, ty + y0 + pad_y - oy),
                                text,
                                fill=(248, 248, 248, 255),
                                font=font_obj,
                            )
                return _create_pil_photo(board_img, master=win)
            except Exception:
                return None

        footer = tk.Frame(win, bg=colours.bg)
        footer.pack(fill=tk.X, padx=self._pad(10), pady=(0, self._pad(10)))

        nav_box = tk.Frame(footer, bg=colours.bg)
        nav_box.pack(side=tk.LEFT)
        nav_btn_kwargs = dict(
            bg=colours.bg_widget,
            fg=colours.fg,
            activebackground="#444443",
            activeforeground=colours.fg,
            disabledforeground=DISABLED_FG,
            relief=tk.RAISED,
            bd=2,
            highlightthickness=0,
            font=self._scaled_font("Segoe UI Semibold", 9),
            padx=self._pad(10),
            pady=self._pad(3),
            cursor="hand2",
        )
        prev_btn = tk.Button(nav_box, text="< Prev", command=lambda: _render_page(current_page[0] - 1), **nav_btn_kwargs)
        prev_btn.pack(side=tk.LEFT, padx=(0, self._pad(6)))
        page_lbl = tk.Label(
            nav_box,
            textvariable=page_var,
            bg=colours.bg,
            fg=MUTED_FG,
            font=self._scaled_font("Segoe UI Semibold", 9),
            padx=self._pad(6),
        )
        page_lbl.pack(side=tk.LEFT)
        next_btn = tk.Button(nav_box, text="Next >", command=lambda: _render_page(current_page[0] + 1), **nav_btn_kwargs)
        next_btn.pack(side=tk.LEFT, padx=(self._pad(6), 0))

        arrows_chk = tk.Checkbutton(
            footer,
            text="Show firing order arrows",
            variable=show_arrows_var,
            command=lambda: _render_page(current_page[0]),
            bg=colours.bg,
            fg=colours.fg,
            selectcolor=colours.bg_widget,
            activebackground=colours.bg,
            activeforeground=colours.fg,
            font=self._scaled_font("Segoe UI", 9),
            highlightthickness=0,
            bd=0,
            cursor="hand2",
        )
        arrows_chk.pack(side=tk.LEFT, padx=(self._pad(16), self._pad(8)))

        close_btn = tk.Button(
            footer,
            text="Close",
            command=win.destroy,
            bg=colours.bg_widget,
            fg=colours.fg,
            activebackground="#444443",
            activeforeground=colours.fg,
            relief=tk.RAISED,
            bd=2,
            highlightthickness=0,
            font=self._scaled_font("Segoe UI Semibold", 10),
            padx=self._pad(14),
            pady=self._pad(4),
            cursor="hand2",
        )
        close_btn.pack(side=tk.RIGHT)
        if self._alt_placements_text():
            save_alt_btn = tk.Button(
                footer,
                text="Save Alternate Placements...",
                command=self.save_alt_placements,
                bg=colours.aqua_green,
                fg="#111111",
                activebackground=colours.aqua_green,
                activeforeground="#111111",
                relief=tk.RAISED,
                bd=2,
                highlightthickness=0,
                font=self._scaled_font("Segoe UI Semibold", 10),
                padx=self._pad(14),
                pady=self._pad(4),
                cursor="hand2",
            )
            save_alt_btn.pack(side=tk.RIGHT, padx=(0, self._pad(8)))

        def _relayout_cards(target_cols: int):
            cols_per_row[0] = max(1, int(target_cols))
            n_cols = cols_per_row[0]
            for sec_cards in page_card_groups:
                for local_i, card in enumerate(sec_cards):
                    try:
                        card.grid_configure(
                            row=local_i // n_cols,
                            column=local_i % n_cols,
                            padx=self._pad(7),
                            pady=self._pad(7),
                            sticky="n",
                        )
                    except Exception:
                        pass
            try:
                inner.update_idletasks()
                canvas.configure(scrollregion=canvas.bbox("all"))
            except Exception:
                pass

        def _on_canvas_configure(event):
            w_ev = getattr(event, "width", 0)
            if not isinstance(w_ev, int) or w_ev <= 40:
                return
            try:
                hdr_title_lbl.configure(wraplength=max(320, int(w_ev) - self._pad(24)))
                hdr_sub_lbl.configure(wraplength=max(320, int(w_ev) - self._pad(24)))
            except Exception:
                pass
            new_cols = _compute_cols_for_width(w_ev)
            if new_cols != cols_per_row[0] and page_cards:
                _relayout_cards(new_cols)

        try:
            canvas.bind("<Configure>", _on_canvas_configure, add="+")
        except Exception:
            pass

        def _sync_sidebar_highlights():
            on_page_positions = set(page_sec_meta.keys())
            focused = active_sidebar_pos[0]
            for p_idx, sbtn in sidebar_buttons.items():
                if p_idx == focused:
                    bg_c = HEADER_BG
                    fg_c = colours.fg
                elif p_idx in on_page_positions:
                    bg_c = "#2B2C2C"
                    fg_c = colours.fg
                else:
                    bg_c = CARD_BG
                    fg_c = MUTED_FG
                try:
                    sbtn.configure(bg=bg_c, fg=fg_c)
                except Exception:
                    pass

        def _set_position_collapsed(p_num: int, collapse: bool):
            if collapse:
                collapsed_positions.add(p_num)
            else:
                collapsed_positions.discard(p_num)
            meta = page_sec_meta.get(p_num)
            if meta is not None:
                holder = meta["holder"]
                chev = meta["chevron"]
                try:
                    if collapse:
                        holder.pack_forget()
                        chev.configure(text="\u25b6")
                    else:
                        holder.pack(anchor="w")
                        chev.configure(text="\u25bc")
                    inner.update_idletasks()
                    canvas.configure(scrollregion=canvas.bbox("all"))
                except Exception:
                    pass

        def _toggle_position_collapse(p_num: int):
            _set_position_collapsed(p_num, p_num not in collapsed_positions)

        def _jump_to_position(p_num: int):
            collapsed_positions.discard(p_num)
            active_sidebar_pos[0] = p_num
            first_idx = pos_first_idx.get(p_num, 0)
            target_page = max(0, min(total_pages - 1, first_idx // page_size))
            if target_page != current_page[0]:
                _render_page(target_page)
            elif p_num in page_sec_meta and page_sec_meta[p_num]["holder"]:
                _set_position_collapsed(p_num, False)
            _sync_sidebar_highlights()
            meta = page_sec_meta.get(p_num)
            if meta is not None:
                try:
                    inner.update_idletasks()
                    y_off = int(meta["sec_frame"].winfo_y())
                    total_h = max(1, int(inner.winfo_reqheight()))
                    canvas.yview_moveto(min(1.0, max(0.0, y_off / total_h)))
                except Exception:
                    pass

        for p_idx in range(1, num_positions + 1):
            c_full = pos_coords_str.get(p_idx, "")
            c_short = c_full if len(c_full) <= 24 else f"{c_full[:21]}..."
            cnt_p = pos_totals.get(p_idx, 1)
            btn_text = f"Pos {p_idx} ({cnt_p})\n{c_short}" if c_short else f"Pos {p_idx} ({cnt_p})"
            sbtn = tk.Button(
                sb_inner,
                text=btn_text,
                command=lambda target_p=p_idx: _jump_to_position(target_p),
                bg=CARD_BG,
                fg=MUTED_FG,
                activebackground="#3E3E3D",
                activeforeground=colours.fg,
                relief=tk.FLAT,
                bd=0,
                highlightthickness=1,
                highlightbackground=CARD_BORDER,
                font=self._scaled_font("Segoe UI", 8),
                anchor="w",
                justify=tk.LEFT,
                padx=self._pad(6),
                pady=self._pad(4),
                cursor="hand2",
            )
            sbtn.pack(fill=tk.X, padx=self._pad(4), pady=(self._pad(3), 0))
            sidebar_buttons[p_idx] = sbtn

        def _render_page(target_page: int):
            p = max(0, min(total_pages - 1, int(target_page)))
            current_page[0] = p
            for old_sec in page_sections:
                try:
                    old_sec.destroy()
                except Exception:
                    pass
            page_sections.clear()
            page_cards.clear()
            page_card_groups.clear()
            page_sec_meta.clear()
            win._keep_images.clear()

            n_cols = max(1, cols_per_row[0])
            start_idx = p * page_size
            end_idx = min(count, start_idx + page_size)
            pos_accent = colours.warped if nylium_val == WARPED else colours.crimson

            # Partition the current page's slice into consecutive Position runs
            runs: List[Tuple[int, List[Tuple[int, object]]]] = []
            for offset, entry in enumerate(layouts[start_idx:end_idx]):
                global_idx = start_idx + offset
                p_num = layout_pos_nums[global_idx] if global_idx < len(layout_pos_nums) else 1
                if not runs or runs[-1][0] != p_num:
                    runs.append((p_num, []))
                runs[-1][1].append((global_idx, entry))

            for run_idx, (p_num, items) in enumerate(runs):
                sec_frame = tk.Frame(inner, bg=colours.bg)
                sec_frame.grid(row=run_idx, column=0, sticky="w", pady=(self._pad(4 if run_idx == 0 else 10), 0))
                page_sections.append(sec_frame)

                first_global = items[0][0]
                is_cont = first_global > 0 and layout_pos_nums[first_global - 1] == p_num
                total_for_pos = pos_totals.get(p_num, len(items))
                variant_word = "layout" if total_for_pos == 1 else "firing-order layouts"
                coords_label = pos_coords_str.get(p_num, "")
                coords_part = f"  \u2022  {coords_label}" if coords_label else ""
                cont_part = " (cont.)" if is_cont else ""
                pos_title = f"Position {p_num}{cont_part}{coords_part}  \u2022  {total_for_pos} {variant_word}"

                is_collapsed = p_num in collapsed_positions
                pos_banner = tk.Frame(
                    sec_frame,
                    bg=CARD_BG,
                    highlightbackground=pos_accent if p_num > 1 else CARD_BORDER,
                    highlightthickness=1,
                    cursor="hand2",
                )
                pos_banner.pack(fill=tk.X, padx=self._pad(7), pady=(0, self._pad(4)))
                strip = tk.Frame(pos_banner, bg=pos_accent, width=self._pad(4), cursor="hand2")
                strip.pack(side=tk.LEFT, fill=tk.Y)
                chev_lbl = tk.Label(
                    pos_banner,
                    text="\u25b6" if is_collapsed else "\u25bc",
                    bg=CARD_BG,
                    fg=MUTED_FG,
                    font=self._scaled_font("Segoe UI Semibold", 8),
                    padx=self._pad(6),
                    cursor="hand2",
                )
                chev_lbl.pack(side=tk.LEFT)
                banner_lbl = tk.Label(
                    pos_banner,
                    text=pos_title,
                    bg=CARD_BG,
                    fg=colours.fg,
                    font=self._scaled_font("Segoe UI Semibold", 9),
                    anchor="w",
                    padx=self._pad(2),
                    pady=self._pad(3),
                    cursor="hand2",
                )
                banner_lbl.pack(side=tk.LEFT, fill=tk.X, expand=True)
                for clickable in (pos_banner, strip, chev_lbl, banner_lbl):
                    clickable.bind("<Button-1>", lambda _e, pn=p_num: _toggle_position_collapse(pn), add="+")
                    ToolTip(clickable, "Click to collapse or expand layouts for this position.")

                cards_holder = tk.Frame(sec_frame, bg=colours.bg)
                if not is_collapsed:
                    cards_holder.pack(anchor="w")
                page_sec_meta[p_num] = {
                    "sec_frame": sec_frame,
                    "holder": cards_holder,
                    "chevron": chev_lbl,
                }
                sec_cards: List[tk.Frame] = []
                page_card_groups.append(sec_cards)

                for local_j, (global_idx, entry) in enumerate(items):
                    placements = self._extract_gallery_placements(entry)
                    fixed_k = _get_fixed_k_for_card(placements)
                    labels = self._display_labels_for_layout(placements, fixed_k)
                    disp_map = {(r, c): (labels[idx], clr) for idx, (r, c, clr) in enumerate(placements)}

                    card = tk.Frame(
                        cards_holder,
                        bg=CARD_BG,
                        highlightbackground=CARD_BORDER,
                        highlightthickness=1,
                        padx=self._pad(8),
                        pady=self._pad(8),
                    )
                    card.grid(
                        row=local_j // n_cols,
                        column=local_j % n_cols,
                        padx=self._pad(7),
                        pady=self._pad(7),
                        sticky="n",
                    )
                    page_cards.append(card)
                    sec_cards.append(card)
                    tk.Label(
                        card,
                        text=f"#{global_idx + 1} (Pos {p_num})" if num_positions > 1 else f"#{global_idx + 1}",
                        bg=CARD_BG,
                        fg=MUTED_FG,
                        font=self._scaled_font("Segoe UI Semibold", 9),
                        anchor="w",
                    ).pack(fill=tk.X, pady=(0, self._pad(4)))

                    composite_photo = _build_composite_photo(placements, labels, fixed_k)
                    if composite_photo is not None:
                        win._keep_images.append(composite_photo)
                        board_lbl = tk.Label(card, image=composite_photo, bd=1, relief=tk.SOLID, bg=colours.phtalo_green)
                        board_lbl._photo = composite_photo
                        board_lbl.pack()
                    else:
                        tile_grid = tk.Frame(card, bg=colours.phtalo_green, bd=1, relief=tk.SOLID)
                        tile_grid.pack()
                        for r in range(rows):
                            for c in range(cols):
                                if (r, c) in disp_map:
                                    order_num, clr = disp_map[(r, c)]
                                    kind = "cleared" if clr == CLEARED else "dispenser"
                                    photo = self._get_tile_photo(kind, tile_px, order_num)
                                elif (r, c) in blocked_set:
                                    photo = self._get_tile_photo("blocked", tile_px)
                                else:
                                    photo = self._get_tile_photo(nylium_key, tile_px)
                                if photo is not None:
                                    win._keep_images.append(photo)
                                cell = tk.Label(tile_grid, image=photo, bd=0, bg=colours.phtalo_green)
                                cell._photo = photo
                                cell.grid(row=r, column=c, padx=0, pady=0)

            if count > 0:
                page_var.set(f"Page {p + 1} / {total_pages} (#{start_idx + 1}\u2013#{end_idx} of {count:,})")
            else:
                page_var.set("Page 1 / 1 (0 layouts)")

            prev_btn.configure(state=tk.DISABLED if p <= 0 else tk.NORMAL, cursor="arrow" if p <= 0 else "hand2")
            next_btn.configure(
                state=tk.DISABLED if p >= total_pages - 1 else tk.NORMAL,
                cursor="arrow" if p >= total_pages - 1 else "hand2",
            )
            try:
                canvas.yview_moveto(0.0)
                canvas.configure(scrollregion=canvas.bbox("all"))
            except Exception:
                pass
            _sync_sidebar_highlights()

        _render_page(0)
        win._page_size = page_size
        win._total_pages = total_pages
        win._page_var = page_var
        win._prev_btn = prev_btn
        win._next_btn = next_btn
        win._page_cards = page_cards
        win._render_page = _render_page
        win._current_page = lambda: current_page[0]
        win._cols_per_row = lambda: cols_per_row[0]
        win._relayout_cards = _relayout_cards
        win._show_arrows_var = show_arrows_var
        win._arrows_chk = arrows_chk
        win._toggle_position_collapse = _toggle_position_collapse
        win._jump_to_position = _jump_to_position
        win._collapsed_positions = collapsed_positions
        win._sidebar_buttons = sidebar_buttons

        def _on_gallery_destroy(event=None):
            if event is None or getattr(event, "widget", None) is win:
                for fn in (unbind_wheel, unbind_sb_wheel):
                    if callable(fn):
                        try:
                            fn()
                        except Exception:
                            pass
                win._keep_images.clear()
                if self._optimal_gallery_win is win:
                    self._optimal_gallery_win = None

        try:
            win.bind("<Destroy>", _on_gallery_destroy, add="+")
            win.bind("<Escape>", lambda _e: win.destroy(), add="+")
        except Exception:
            pass

        try:
            win.update_idletasks()
            inner_rw = int(inner.winfo_reqwidth())
            inner_rh = int(inner.winfo_reqheight())
            hdr_rw = int(hdr_frame.winfo_reqwidth())
            hdr_rh = int(hdr_frame.winfo_reqheight())
            ftr_rh = int(footer.winfo_reqheight())
            req_w = max(sidebar_w + inner_rw + 64, hdr_rw + 44, sidebar_w + desired_init_cols * card_outer_w + 64)
            req_h = inner_rh + hdr_rh + ftr_rh + 54
            min_w = min(int(round(740 * self.ui_scale)), int(sw * 0.66))
            w = max(min_w, min(req_w, int(sw * 0.66)))
            max_h = min(int(sh * 0.80), int(round(820 * self.ui_scale)))
            min_h = min(max_h, int(round(560 * self.ui_scale)))
            h = max(min_h, min(req_h, max(min_h, max_h)))
            px = max(mon_l, mon_l + (sw - w) // 2)
            py = max(mon_t + 12, min(mon_t + (sh - h) // 2, max(mon_t + 12, mon_b - h - 68)))
            win.geometry(f"{w}x{h}+{px}+{py}")
            win.deiconify()
            win.lift()
            try:
                win.attributes("-topmost", True)
                win.after(
                    80,
                    lambda g_win=win: (
                        g_win.winfo_exists() and g_win.attributes("-topmost", False),
                        g_win.winfo_exists() and g_win.lift(),
                    ),
                )
            except Exception:
                pass
            try:
                win.focus_force()
            except Exception:
                pass
        except Exception:
            pass
        return win

    def _record_last_optimal_layouts(self, unique_layouts, optimal_fungi: Optional[float] = None) -> None:
        """Store a lightweight snapshot of the most recent optimal layouts and enable View menu."""
        if not unique_layouts:
            return
        serialized = []
        for entry in unique_layouts:
            pts = self._extract_gallery_placements(entry)
            if isinstance(entry, dict):
                f_val = float(entry.get("fungi", optimal_fungi or 0.0))
                bm_val = float(entry.get("bm", 0.0))
            elif isinstance(entry, (tuple, list)) and len(entry) >= 2:
                f_val = float(entry[0])
                bm_val = float(entry[1])
            else:
                f_val = float(optimal_fungi or 0.0)
                bm_val = 0.0
            serialized.append((f_val, bm_val, [[r, c, clr] for r, c, clr in pts]))
        self._last_optimal_snapshot = {
            "layouts": serialized,
            "optimal_fungi": float(optimal_fungi) if optimal_fungi is not None else None,
            "size": (int(self.L.size.length), int(self.L.size.width)),
            "nylium_type": int(self.L.nylium_type),
            "blocked_blocks": [(int(r), int(c)) for r, c in self.L.blocked_blocks],
            "cycles": int(self.L.cycles),
            # only written to disk if the user saves it (Save Alternate Placements...)
            "alt_placements_text": getattr(self, "_last_alt_placements_text", "") or "",
        }
        if self._view_menu is not None:
            try:
                self._view_menu.entryconfigure(_i18n.tr("Optimal Layouts..."), state=tk.NORMAL)
            except Exception:
                pass

    def reopen_last_optimal_layouts(self):
        """Reopen the most recent Optimal Layouts gallery window (or bring it to front)."""
        if self._optimal_gallery_win is not None:
            try:
                if self._optimal_gallery_win.winfo_exists():
                    self._optimal_gallery_win.deiconify()
                    self._optimal_gallery_win.lift()
                    return self._optimal_gallery_win
            except Exception:
                pass
            self._optimal_gallery_win = None

        snap = self._last_optimal_snapshot
        if not snap or not snap.get("layouts"):
            messagebox.showinfo(
                "Optimal Layouts",
                "No optimal layout results are available yet. Run Optimise first.",
                parent=self.host_window,
            )
            return None
        return self.show_unique_layouts_gallery(
            snap["layouts"],
            snap.get("optimal_fungi"),
            size_override=snap.get("size"),
            nylium_override=snap.get("nylium_type"),
            blocked_override=snap.get("blocked_blocks"),
            cycles_override=snap.get("cycles"),
        )
