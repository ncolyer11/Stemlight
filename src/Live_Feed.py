"""What the optimisers are looking at right now, for the live view.

A small block of shared memory that searches (including worker processes) overwrite as they go.
Writing is a few array assignments and nothing waits on it, so it costs next to nothing.
"""
import math
import multiprocessing
from typing import List, Optional, Sequence, Tuple

SLOTS = 32  # one per search running side by side


def process_context():
    """How worker processes are started. Never plain fork: the app starts them from a threaded Tk process."""
    methods = multiprocessing.get_all_start_methods()
    return multiprocessing.get_context("forkserver" if "forkserver" in methods else "spawn")


class LiveFeed:
    """Layouts are cell indices (row * width + col) listed in firing order."""

    def __init__(self, num_disps: int, width: int):
        self.num_disps = int(num_disps)
        self.width = int(width)
        # per slot: current (score, count, cells), then best (score, count, cells, cleared flags)
        self._stride = 4 + 3 * self.num_disps
        self._data = process_context().RawArray("d", SLOTS * self._stride)

    def current(self, slot: int, order: Sequence[int], score: float = math.nan) -> None:
        """``score`` is NaN for a set of positions that was skipped without being scored."""
        base = (slot % SLOTS) * self._stride
        self._data[base + 2: base + 2 + len(order)] = [float(cell) for cell in order]
        self._data[base: base + 2] = [float(score), float(len(order))]

    def best(self, slot: int, order: Sequence[int], score: float, cleared: Sequence[int] = ()) -> None:
        base = (slot % SLOTS) * self._stride + 2 + self.num_disps
        flags = [1.0 if cell in cleared else 0.0 for cell in order]
        self._data[base + 2: base + 2 + len(order)] = [float(cell) for cell in order]
        self._data[base + 2 + self.num_disps: base + 2 + self.num_disps + len(order)] = flags
        self._data[base: base + 2] = [float(score), float(len(order))]

    def read(self) -> Tuple[List[tuple], Optional[tuple]]:
        """([(slot, cells, score), ...], (score, cells, cleared cells) or None)."""
        currents, best = [], None
        m = self.num_disps
        for slot in range(SLOTS):
            base = slot * self._stride
            row = self._data[base: base + self._stride]
            count = int(row[1])
            if 0 < count <= m:
                currents.append((slot, [int(v) for v in row[2: 2 + count]], row[0]))
            at = 2 + m
            count = int(row[at + 1])
            if 0 < count <= m and (best is None or row[at] > best[0]):
                cells = [int(v) for v in row[at + 2: at + 2 + count]]
                flags = row[at + 2 + m: at + 2 + m + count]
                best = (row[at], cells, [cell for cell, flag in zip(cells, flags) if flag])
        return currents, best
