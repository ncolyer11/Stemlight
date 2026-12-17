"""What the optimisers are looking at right now, for the live view.

A small block of shared memory that searches (including worker processes) overwrite as they go.
Writing is a few array assignments and nothing waits on it, so it costs next to nothing.
"""
import math
import multiprocessing
from typing import List, Optional, Sequence, Tuple

SLOTS = 32  # one per search running side by side
TRAIL = 400  # points kept along each search's walk, spread over its run


def process_context():
    """How worker processes are started. Never plain fork: the app starts them from a threaded Tk process."""
    methods = multiprocessing.get_all_start_methods()
    return multiprocessing.get_context("forkserver" if "forkserver" in methods else "spawn")


class LiveFeed:
    """Layouts are cell indices (row * width + col) listed in firing order."""

    def __init__(self, num_disps: int, width: int):
        self.num_disps = int(num_disps)
        self.width = int(width)
        # per slot: current then best, each (score, count, bone meal, cells, cleared flags)
        self._half = 3 + 2 * self.num_disps
        self._stride = 2 * self._half
        self._data = process_context().RawArray("d", SLOTS * self._stride)
        self._trail = process_context().RawArray("d", SLOTS * TRAIL)
        self._trail[:] = [math.nan] * (SLOTS * TRAIL)

    def walk(self, slot: int, progress: float, score: float) -> None:
        """Note an annealing search's score ``progress`` (0 to 1) of the way through its run."""
        self._trail[(slot % SLOTS) * TRAIL + min(TRAIL - 1, max(0, int(progress * TRAIL)))] = score

    def trail(self, slot: int) -> List[Tuple[float, float]]:
        """(fraction of the run, score) along one search's walk so far."""
        base = (slot % SLOTS) * TRAIL
        return [((i + 0.5) / TRAIL, score) for i, score in enumerate(self._trail[base: base + TRAIL])
                if not math.isnan(score)]

    def current(self, slot: int, order: Sequence[int], score: float = math.nan,
                bone_meal: float = math.nan, cleared: Sequence[int] = ()) -> None:
        """``score`` is NaN for a set of positions that was skipped without being scored.

        ``bone_meal`` is what each fungus costs, which is what the efficiency limit applies to.
        """
        self._write((slot % SLOTS) * self._stride, order, score, bone_meal, cleared)

    def best(self, slot: int, order: Sequence[int], score: float, cleared: Sequence[int] = (),
             bone_meal: float = math.nan) -> None:
        self._write((slot % SLOTS) * self._stride + self._half, order, score, bone_meal, cleared)

    def _write(self, base: int, order, score: float, bone_meal: float, cleared) -> None:
        cells, flags = base + 3, base + 3 + self.num_disps
        self._data[cells: cells + len(order)] = [float(cell) for cell in order]
        self._data[flags: flags + len(order)] = [1.0 if cell in cleared else 0.0 for cell in order]
        self._data[base: base + 3] = [float(score), float(len(order)), float(bone_meal)]

    def _read(self, base: int) -> Optional[tuple]:
        """(cells, score, bone meal, cleared cells), or None if nothing has been written."""
        row = self._data[base: base + self._half]
        count = int(row[1])
        if not 0 < count <= self.num_disps:
            return None
        cells = [int(v) for v in row[3: 3 + count]]
        flags = row[3 + self.num_disps: 3 + self.num_disps + count]
        return cells, row[0], row[2], [cell for cell, flag in zip(cells, flags) if flag]

    def read(self) -> Tuple[List[tuple], Optional[tuple]]:
        """([(slot, cells, score, bone meal, cleared), ...], (score, cells, cleared, bone meal) or None)."""
        currents, best = [], None
        for slot in range(SLOTS):
            current = self._read(slot * self._stride)
            if current is not None:
                currents.append((slot, *current))
            found = self._read(slot * self._stride + self._half)
            if found is not None and (best is None or found[1] > best[0]):
                cells, score, bone_meal, cleared = found
                best = (score, cells, cleared, bone_meal)
        return currents, best


MAX_SAMPLES = 1200


class SearchTrace:
    """The scores a search has been through from its start, for the live view's graph.

    Kept with the job and not the window, so opening the live view late still shows the whole run.
    """

    def __init__(self, bone_meal_limit: Optional[float], cells: int):
        self.bone_meal_limit = bone_meal_limit
        self.cells = cells
        self.samples = []  # (reading number, seconds, slot, score, over the limit)
        self.history = []  # (seconds, best score)
        self.past = []  # (score, cells) of each best so far, oldest first
        self._readings = 0
        self._every = 1  # readings between dots; grows so the dots always cover the whole run

    def over(self, cost: float) -> bool:
        return self.bone_meal_limit is not None and not cost >= self.bone_meal_limit

    def record(self, feed: LiveFeed, seconds: float, dots: bool = True) -> None:
        currents, best = feed.read()
        if best is not None and all(0 <= cell < self.cells for cell in best[1]):
            if not self.history or best[0] > self.history[-1][1] + 1e-9:
                self.history.append((seconds, best[0]))
                self.past.append((best[0], best[1]))
        if not dots:
            return
        if self._readings % self._every == 0:
            self.samples += [(self._readings, seconds, slot, score, self.over(cost))
                             for slot, _, score, cost, _ in currents if not math.isnan(score)]
            while len(self.samples) > MAX_SAMPLES:  # thin whole readings, so no search is dropped
                self._every *= 2
                self.samples = [sample for sample in self.samples if sample[0] % self._every == 0]
        self._readings += 1
