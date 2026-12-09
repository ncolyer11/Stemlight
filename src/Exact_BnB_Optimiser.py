"""Exact Branch-and-Bound optimiser for Crimson nylium dispenser placement.

Ports the Paper 02 Pairs + Kirkwood interval-bound Branch-and-Bound algorithm
(D4/D2 canonical symmetry deduplication, 1-Box IBP, 2^R Subset-DP, and Pair-Split
bounds) to arbitrary rectangular (L, W) platforms, with blocked blocks (the engines work on the
active cells only, under the symmetries that keep the blocked blocks where they are) and cleared
dispensers (edge growth and stem jamming, bounded with the fixed-mask and ``union_clear`` box
operators of Paper 02 sections 8 and 10).

A ``clear`` argument to the bound functions is ``(cleared cells, union)``: ``union`` bounds every
choice of which dispensers are cleared at once. ``None`` is no clearing.
"""

import itertools
import math
from dataclasses import replace
import os
import time
from concurrent.futures import ProcessPoolExecutor
from typing import Any, Callable, Iterator, List, Optional, Tuple

import numpy as np

from src import Gpu_Scoring
from src.assets import helpers
from src.assets.helpers import get_foliage_collection_effic
from src.Batch_Orders import MAX_BATCH_DISPENSERS, clear_pairs, score_all_orders
from src.Live_Feed import SLOTS, LiveFeed, process_context
from src.assets.constants import (
    OPTIMAL_TOL_EXACT,
    WARPED,
    SOLVER_KIRKWOOD,
    AVG_BM_TO_GROW_FUNG,
    CLEARED,
    FOLIAGE_PER_BM,
    PIN_FREE,
    PIN_FULL,
    PIN_POSITION,
    MAX_EXACT_COMPONENT_M,
    SOLVER_EXACT,
    SOLVER_LIGHT,
    UNCLEARED,
    WARTS_PER_BM,
)
from src.assets.data_classes import Dispenser, PlayerlessCore
from src.Fast_Dispenser_Distribution import (
    calc_crimson_grid, cleared_growth_chance, crimson_fungus_chances, warped_calc_fung_dist,
)
from src.Stochastic_Optimisation import meets_bm_requirement

MAX_BNB_SUBSETS = 250000
BM_PRUNE = True  # prune boxes that can't meet the bone meal cap (Paper 02 Thm 9.1(2)); off leaves it to the leaves
UNION_FILTER = "u1box"  # the filter over every cleared choice at once: "u1box" (Stage 1 only), "full" (all stages) or "off"
PARALLEL_CHUNK = 16  # positions handed to a process at a time (1 for Brute Force, where each is slow)
MOST_ORDERED = 12_000_000  # positions; beyond this they aren't sorted, to save memory
PARALLEL_FROM_WORK = 2_000_000  # roughly positions x firing orders x how dear the model is
NULL_TIME = 0


PARALLEL_WEIGHT = {SOLVER_LIGHT: 1, SOLVER_EXACT: 100}  # any other model is Kirkwood
KIRKWOOD_WEIGHT = 6
WARPED_WEIGHT = 100  # Warped is scored a layout at a time


def score_to_beat(best: float, keep_ties: bool) -> float:
    """The score a placement must still be able to reach to matter, bounds being pruned 1e-12 under it.

    That's ``best``, or with the layouts tying with it wanted too, the lowest score that counts as a tie."""
    return best * (1.0 - OPTIMAL_TOL_EXACT) if keep_ties else best


def search_processes(solver_type: str, positions: int, num_disps: int, warped: bool = False) -> int:
    """How many processes Branch-and-Bound uses: more than one only for searches that take a while."""
    weight = WARPED_WEIGHT if warped else PARALLEL_WEIGHT.get(solver_type, KIRKWOOD_WEIGHT)
    work = positions * min(math.factorial(num_disps), 5040) * weight
    return min(os.cpu_count() or 1, SLOTS) if work >= PARALLEL_FROM_WORK else 1


def _build_symmetry_maps(length: int, width: int) -> List[List[int]]:
    """Build D4 (square) or D2 (rectangular) cell-index symmetry maps."""
    n = length * width
    nsym = 8 if length == width else 4
    smap = [[0] * n for _ in range(nsym)]
    for r in range(length):
        for c in range(width):
            idx = r * width + c
            smap[0][idx] = idx
            smap[1][idx] = (length - 1 - r) * width + c
            smap[2][idx] = r * width + (width - 1 - c)
            smap[3][idx] = (length - 1 - r) * width + (width - 1 - c)
            if length == width:
                smap[4][idx] = c * width + r
                smap[5][idx] = (width - 1 - c) * width + r
                smap[6][idx] = c * width + (length - 1 - r)
                smap[7][idx] = (width - 1 - c) * width + (length - 1 - r)
    return smap


def _fixed_m_subsets(c1: int, c2: int, c4: int, target: int) -> int:
    """Count subsets of size ``target`` invariant under a permutation with (c1, c2, c4) cycles."""
    total = 0
    for k4 in range(min(c4, target // 4) + 1):
        w4 = math.comb(c4, k4)
        rem4 = target - 4 * k4
        for k2 in range(min(c2, rem4 // 2) + 1):
            rem2 = rem4 - 2 * k2
            if rem2 <= c1:
                total += w4 * math.comb(c2, k2) * math.comb(c1, rem2)
    return total


def count_canonical_subsets(length: int, width: int, m: int) -> int:
    """Exact count of D4 (square) or D2 (rectangular) canonical M-element subsets via Burnside's lemma."""
    if length <= 0 or width <= 0 or m <= 0:
        return 0
    n = length * width
    if m > n:
        return 0
    target = min(m, n - m)
    if target == 0:
        return 1

    # Cycle counts (c1, c2, c4) for each symmetry element in D2 (or D4 when square).
    cycle_structs: List[Tuple[int, int, int]] = [
        (n, 0, 0),  # identity
        (c1_v := (width if length % 2 else 0), (n - c1_v) // 2, 0),  # vertical flip
        (c1_h := (length if width % 2 else 0), (n - c1_h) // 2, 0),  # horizontal flip
        (c1_r := (1 if (length % 2 and width % 2) else 0), (n - c1_r) // 2, 0),  # 180 rotation
    ]
    if length == width:
        diag_pairs = length * (length - 1) // 2
        c1_90 = length % 2
        c4_90 = (n - c1_90) // 4
        cycle_structs.extend([
            (length, diag_pairs, 0),  # main-diagonal flip
            (c1_90, 0, c4_90),        # 90 rotation
            (c1_90, 0, c4_90),        # 270 rotation
            (length, diag_pairs, 0),  # anti-diagonal flip
        ])

    total_fixed = sum(_fixed_m_subsets(c1, c2, c4, target) for c1, c2, c4 in cycle_structs)
    return total_fixed // len(cycle_structs)


def _iter_canonical(n: int, m: int, smap: List[List[int]]) -> Iterator[Tuple[int, ...]]:
    """Lazily yield the M-element subsets of ``range(n)`` that are lexicographically first under ``smap``."""
    if n <= 0 or m <= 0 or m > n:
        return
    non_id_maps = smap[1:]
    comb = [0] * m

    def gen(start: int, depth: int) -> Iterator[Tuple[int, ...]]:
        if depth == m:
            comb_t = tuple(comb)
            for sym in non_id_maps:
                mapped = tuple(sorted(sym[idx] for idx in comb))
                if mapped < comb_t:
                    return
            yield comb_t
            return
        limit = n - (m - depth)
        for i in range(start, limit + 1):
            comb[depth] = i
            yield from gen(i + 1, depth + 1)

    yield from gen(0, 0)


def iter_canonical_subsets(length: int, width: int, m: int) -> Iterator[Tuple[int, ...]]:
    """Lazily yield all D4/D2 canonical M-element dispenser subsets on an L x W grid."""
    if length <= 0 or width <= 0:
        return
    yield from _iter_canonical(length * width, m, _build_symmetry_maps(length, width))


def _index_combinations(k: int, r: int) -> np.ndarray:
    """Every way of choosing ``r`` of ``range(k)``, one per row, in lexicographic order."""
    rows = np.zeros((1, 0), dtype=np.int16)
    for depth in range(r):
        last = rows[:, -1].astype(np.int64) if depth else np.full(1, -1)
        counts = np.maximum(k - (r - depth) - last, 0)
        ends = np.cumsum(counts)
        values = np.arange(ends[-1]) - np.repeat(ends - counts, counts) + np.repeat(last + 1, counts)
        rows = np.column_stack((np.repeat(rows, counts, axis=0), values.astype(np.int16)))
    return rows


def _canonical_array(smap: np.ndarray, m: int, stop: Optional[Callable[[], bool]] = None):
    """``_iter_canonical`` as one array in the same order, many times faster (None if stopped).

    ``smap`` is (symmetries, cells), the identity first."""
    n = smap.shape[1]
    lowest = smap.min(axis=0)  # the lowest block each can be mirrored or rotated onto
    # A set as a number, block 0 the highest bit: of two sets, the lexicographically first is bigger
    bit = n - 1 - np.arange(n)
    high = np.where(bit >= 64, np.uint64(1) << (bit % 64).astype(np.uint64), np.uint64(0))
    low = np.where(bit < 64, np.uint64(1) << (bit % 64).astype(np.uint64), np.uint64(0))
    found, tails = [np.zeros((0, m), dtype=np.int32)], {}

    def keep_canonical(sets: np.ndarray) -> None:
        own_high = np.bitwise_or.reduce(high[sets], axis=1)
        own_low = np.bitwise_or.reduce(low[sets], axis=1)
        keep = np.ones(len(sets), dtype=bool)
        for sym in smap[1:]:
            mapped = sym[sets]
            other_high = np.bitwise_or.reduce(high[mapped], axis=1)
            other_low = np.bitwise_or.reduce(low[mapped], axis=1)
            keep &= ~((other_high > own_high) | ((other_high == own_high) & (other_low > own_low)))
        found.append(sets[keep])

    # a canonical set starts with a block that is its own lowest image, and no block in it can go lower
    for first in np.flatnonzero(lowest == np.arange(n)).tolist():
        if m == 1:
            keep_canonical(np.array([[first]], dtype=np.int32))
            continue
        rest = np.flatnonzero(lowest >= first)
        rest = rest[rest > first].astype(np.int32)
        for j in range(len(rest) - (m - 1) + 1):
            if stop is not None and stop():
                return None
            later = rest[j + 1:]
            if len(later) not in tails:
                tails[len(later)] = _index_combinations(len(later), m - 2)
            picks = tails[len(later)]
            sets = np.empty((len(picks), m), dtype=np.int32)
            sets[:, 0], sets[:, 1], sets[:, 2:] = first, rest[j], later[picks]
            keep_canonical(sets)
    return np.concatenate(found)


def _spread_order(engine: "_GridEngineBase", smap: np.ndarray, m: int, cycles: int, total: int,
                  stop: Optional[Callable[[], bool]] = None) -> Optional[np.ndarray]:
    """The canonical position sets (``total`` of them, in the engine's cell numbering), those whose
    dispensers can reach the most of the platform first.

    Good layouts are spread out, so the best score rises early and more can be pruned after it.
    None if stopped, or if there are too many to hold at once (they're then searched in grid order).
    """
    if total > MOST_ORDERED:
        return None
    subsets = _canonical_array(smap, m, stop)
    if subsets is None or not len(subsets):
        return subsets
    reach = np.concatenate([
        (1.0 - np.prod(1.0 - engine.s_cell[chunk], axis=1) ** cycles).sum(axis=1)
        for chunk in np.array_split(subsets, len(subsets) // 20000 + 1)
    ])
    return subsets[np.argsort(-reach.round(9), kind="stable")]  # ties stay in grid order


def _rows(subsets: np.ndarray) -> Iterator[Tuple[int, ...]]:
    for start in range(0, len(subsets), 4096):
        yield from map(tuple, subsets[start:start + 4096].tolist())


def _blocked_indices(length: int, width: int, blocked_blocks) -> set[int]:
    return {
        int(r) * width + int(c)
        for r, c in blocked_blocks
        if 0 <= int(r) < length and 0 <= int(c) < width
    }


def _blocked_symmetry_maps(length: int, width: int, blocked: set[int]) -> List[List[int]]:
    """The rotations/mirrors that map the blocked blocks onto themselves (identity first)."""
    return [
        sym for sym in _build_symmetry_maps(length, width)
        if all(sym[idx] in blocked for idx in blocked)
    ]


def count_blocked_subsets(length: int, width: int, m: int, blocked_blocks) -> int:
    """Number of symmetry-unique M-element placements on the unblocked cells (Burnside)."""
    blocked = _blocked_indices(length, width, blocked_blocks)
    maps = _blocked_symmetry_maps(length, width, blocked)
    total = 0
    for sym in maps:
        # a placement is unchanged by `sym` when it is made of whole cycles of `sym`
        ways = [1] + [0] * m
        seen = set(blocked)
        for start in range(length * width):
            size, idx = 0, start
            while idx not in seen:
                seen.add(idx)
                size += 1
                idx = sym[idx]
            if size:
                for k in range(m, size - 1, -1):
                    ways[k] += ways[k - size]
        total += ways[m]
    return total // len(maps)


def _compact_symmetry_maps(length: int, width: int, blocked: set[int]) -> List[List[int]]:
    """``_blocked_symmetry_maps`` on the active cells only, numbered in grid order (identity first)."""
    active = [idx for idx in range(length * width) if idx not in blocked]
    number = {idx: pos for pos, idx in enumerate(active)}
    return [[number[sym[idx]] for idx in active] for sym in _blocked_symmetry_maps(length, width, blocked)]


def dispenser_range(L: PlayerlessCore) -> Tuple[int, int]:
    """The dispenser counts to search, ``(M_min, M_max)``: just ``num_disps`` unless a range is set."""
    low = L.num_disps if getattr(L, "min_disps", None) is None else int(L.min_disps)
    high = L.num_disps if getattr(L, "max_disps", None) is None else int(L.max_disps)
    return (low, high) if low <= high else (high, low)


def locked_dispensers(L: PlayerlessCore) -> dict:
    """The locked dispensers on the platform: ``{grid index: (lock, cleared)}``."""
    length, width = L.size.length, L.size.width
    found = {}
    for d in L.disp_coords:
        idx = int(d.row) * width + int(d.col)
        if getattr(d, "pin", PIN_FREE) and 0 <= d.row < length and 0 <= d.col < width:
            found[idx] = (int(d.pin), bool(d.cleared == CLEARED))
    return found


def _lock_groups(locks: dict, search_cleared: bool) -> List[set]:
    """The sets of locked cells a symmetry has to map onto themselves (Paper 02 Cor. 7.1): fully locked
    uncleared, fully locked cleared, and position locked, which also keep their type apart when it isn't searched."""
    groups = {}
    for idx, (pin, cleared) in locks.items():
        key = (pin, cleared if pin == PIN_FULL or not search_cleared else None)
        groups.setdefault(key, set()).add(idx)
    return list(groups.values())


# [P2 Cor. 7.1 (cor:pinned)] G_{B,pin}: symmetries of the platform that map each lock class (unlocked, position locked, fully locked) onto itself
# [P2 Thm. 7.1 (thm:sym_blocked)] extends the blocked-cell group G_B
def _locked_symmetry_maps(length: int, width: int, blocked: set[int], groups: List[set]) -> List[List[int]]:
    """``_blocked_symmetry_maps`` that also map every group of locked cells onto itself (identity first)."""
    return [
        sym for sym in _blocked_symmetry_maps(length, width, blocked)
        if all(all(sym[idx] in group for idx in group) for group in groups)
    ]


def _count_subsets_under(maps: List[List[int]], n: int, m: int) -> int:
    """Number of symmetry-unique M-element subsets of ``range(n)`` under ``maps`` (Burnside, identity first)."""
    if m < 0 or m > n:
        return 0
    total = 0
    for sym in maps:
        ways = [1] + [0] * m
        seen = set()
        for start in range(n):
            size, idx = 0, start
            while idx not in seen:
                seen.add(idx)
                size += 1
                idx = sym[idx]
            if size:
                for k in range(m, size - 1, -1):
                    ways[k] += ways[k - size]
        total += ways[m]
    return total // len(maps)


def iter_blocked_subsets(length: int, width: int, m: int, blocked_blocks) -> Iterator[Tuple[int, ...]]:
    """Lazily yield the symmetry-unique M-element placements on the unblocked cells."""
    blocked = _blocked_indices(length, width, blocked_blocks)
    active = [idx for idx in range(length * width) if idx not in blocked]
    for sub in _iter_canonical(len(active), m, _compact_symmetry_maps(length, width, blocked)):
        yield tuple(active[pos] for pos in sub)


def generate_canonical_subsets(length: int, width: int, m: int) -> List[Tuple[int, ...]]:
    """Generate all D4/D2 canonical M-element dispenser subsets on an L x W grid."""
    return list(iter_canonical_subsets(length, width, m))


def _subset_count(L: PlayerlessCore, m: int, search_cleared: bool = True) -> int:
    """How many placements of ``m`` dispensers Branch-and-Bound looks at: the symmetry-unique ones, the
    locked dispensers staying where they are."""
    length, width = L.size.length, L.size.width
    blocked = _blocked_indices(length, width, L.blocked_blocks)
    locks = locked_dispensers(L)
    if locks:
        maps = _locked_symmetry_maps(length, width, blocked, _lock_groups(locks, search_cleared))
        free = [idx for idx in range(length * width) if idx not in blocked and idx not in locks]
        number = {idx: pos for pos, idx in enumerate(free)}
        compact = [[number[sym[idx]] for idx in free] for sym in maps]
        return _count_subsets_under(compact, len(free), m - len(locks))
    if blocked:
        return count_blocked_subsets(length, width, m, L.blocked_blocks)
    return count_canonical_subsets(length, width, m)


def check_bnb_feasibility(L: PlayerlessCore, brute_force: bool = False) -> Tuple[bool, str]:
    """Check whether Exact Branch-and-Bound (or Brute Force) can safely run on ``L``."""
    if L.num_disps < 1:
        return False, "Exact Branch-and-Bound requires at least 1 dispenser."
    if L.cycles < 1:
        return False, "Cycles must be at least 1."
    if L.size.length < 1 or L.size.width < 1:
        return False, "Platform dimensions must be positive."
    blocked = _blocked_indices(L.size.length, L.size.width, L.blocked_blocks)
    n_cells = L.size.length * L.size.width - len(blocked)
    if L.num_disps > n_cells:
        return False, "More dispensers than available platform cells."
    locks = locked_dispensers(L)
    low, high = dispenser_range(L)
    if len(locks) > low:
        return False, "More locked dispensers than the fewest dispensers searched."
    if high > n_cells:
        return False, "More dispensers than available platform cells."
    canon_count = _subset_count(L, L.num_disps)
    sub_word = "subset" if canon_count == 1 else "subsets"
    return True, f"Feasible ({canon_count:,} canonical {sub_word})."


class _BoxState:
    """Interval bounds [Q_lb, Q_ub] and [P_lb, P_ub] for Kirkwood-IBP.

    ``a_lb`` and ``a_ub`` bound, for each dispenser, the chance it isn't jammed (only cleared ones change)."""

    __slots__ = ("q_lb", "q_ub", "p_lb", "p_ub", "a_lb", "a_ub", "is_exact", "bm_lb", "c_int")

    def __init__(
        self,
        q_lb: np.ndarray,
        q_ub: np.ndarray,
        p_lb: np.ndarray,
        p_ub: np.ndarray,
        is_exact: bool = False,
        a_lb: Optional[np.ndarray] = None,
        a_ub: Optional[np.ndarray] = None,
        bm_lb: float = 0.0,
        c_int: Optional[np.ndarray] = None,
    ):
        self.q_lb = q_lb
        self.q_ub = q_ub
        self.p_lb = p_lb
        self.p_ub = p_ub
        self.is_exact = is_exact
        self.a_lb = np.ones(len(p_lb)) if a_lb is None else a_lb
        self.a_ub = self.a_lb.copy() if a_ub is None else a_ub
        self.bm_lb = bm_lb  # lower bound on the bone meal fired so far (Paper 02 Thm 9.1(2))
        self.c_int = np.zeros(len(p_lb)) if c_int is None else c_int  # upper bound on foliage cleared off interior cleared blocks

    def copy(self) -> "_BoxState":
        if self.is_exact:
            ql = self.q_lb.copy()
            pl = self.p_lb.copy()
            al = self.a_lb.copy()
            return _BoxState(ql, ql.copy(), pl, pl.copy(), True, al, al.copy(), self.bm_lb, self.c_int.copy())
        return _BoxState(
            self.q_lb.copy(),
            self.q_ub.copy(),
            self.p_lb.copy(),
            self.p_ub.copy(),
            False,
            self.a_lb.copy(),
            self.a_ub.copy(),
            self.bm_lb,
            self.c_int.copy(),
        )


class _LightBoxState:
    """Interval bounds [Q_lb, Q_ub] for Light-IBP, and [a_lb, a_ub] for the dispensers not jammed."""

    __slots__ = ("q_lb", "q_ub", "a_lb", "a_ub", "is_exact", "bm_lb", "c_int")

    def __init__(self, q_lb: np.ndarray, q_ub: np.ndarray, is_exact: bool = False,
                 a_lb: Optional[np.ndarray] = None, a_ub: Optional[np.ndarray] = None, m: int = 0,
                 bm_lb: float = 0.0, c_int: Optional[np.ndarray] = None):
        self.q_lb = q_lb
        self.q_ub = q_ub
        self.is_exact = is_exact
        self.a_lb = np.ones(m) if a_lb is None else a_lb
        self.a_ub = self.a_lb.copy() if a_ub is None else a_ub
        self.bm_lb = bm_lb
        self.c_int = np.zeros(len(self.a_lb)) if c_int is None else c_int

    def copy(self) -> "_LightBoxState":
        if self.is_exact:
            ql, al = self.q_lb.copy(), self.a_lb.copy()
            return _LightBoxState(ql, ql.copy(), True, al, al.copy(), bm_lb=self.bm_lb, c_int=self.c_int.copy())
        return _LightBoxState(self.q_lb.copy(), self.q_ub.copy(), False, self.a_lb.copy(), self.a_ub.copy(),
                              bm_lb=self.bm_lb, c_int=self.c_int.copy())


def _eval_g_vec(
    alpha: np.ndarray,
    qxe: np.ndarray,
    qxd: np.ndarray,
    qed: np.ndarray,
    qx: np.ndarray,
    qte: float,
    qtd: float,
) -> np.ndarray:
    """Evaluate Frechet-clipped Kirkwood step function g(qxe, ...)."""
    denom = qx * (qte * qtd)
    pos_d = denom > 1e-15
    safe_denom = np.where(pos_d, denom, 1.0)
    raw = (qxe * qxd * qed) / safe_denom
    kap = np.where(pos_d, raw, 0.0)
    lo = np.maximum(
        0.0,
        np.maximum(
            qxe + qxd - qx,
            np.maximum(qxe + qed - qte, qxd + qed - qtd),
        ),
    )
    hi = np.minimum(qxe, np.minimum(qxd, qed))
    return qxe - alpha * np.maximum(lo, np.minimum(hi, kap))


def _pe_step_bounds_vec(
    alpha: np.ndarray,
    qxe_l: np.ndarray,
    qxe_u: np.ndarray,
    qxd_l: np.ndarray,
    qxd_u: np.ndarray,
    qed_l: Any,
    qed_u: Any,
    qx_l: np.ndarray,
    qx_u: np.ndarray,
    qte_l: Any,
    qte_u: Any,
    qtd_l: Any,
    qtd_u: Any,
) -> Tuple[np.ndarray, np.ndarray]:
    """Sound interval bounds for P[e][x] step across vector x.

    g is non-decreasing in qxe (its slope is in [1 - alpha, 1], Paper 02 Prop. A.2), so the largest
    value is at qxe_u and the smallest at qxe_l, with the other arguments at their worst ends."""
    hi_b = _eval_g_vec(alpha, qxe_u, qxd_l, qed_l, qx_u, qte_u, qtd_u)
    lo_b = _eval_g_vec(alpha, qxe_l, qxd_u, qed_u, qx_l, qte_l, qtd_l)
    denom_l = qx_l * (qte_l * qtd_l)
    denom_u = qx_u * (qte_u * qtd_u)
    straddle = (denom_l <= 1e-15) & (denom_u > 1e-15)
    if straddle.any():
        lo_zero = np.maximum(
            0.0,
            np.maximum(
                qxe_u + qxd_l - qx_u,
                np.maximum(qxe_u + qed_l - qte_u, qxd_l + qed_l - qtd_u),
            ),
        )
        hi_zero = qxe_u - alpha * lo_zero
        lo_hi = qxe_l - alpha * np.minimum(qxe_l, np.minimum(qxd_u, qed_u))
        hi_b = np.where(straddle, np.maximum(hi_b, hi_zero), hi_b)
        lo_b = np.where(straddle, np.minimum(lo_b, lo_hi), lo_b)
    lo_b = np.maximum(0.0, lo_b)
    hi_b = np.minimum(qxe_u, hi_b)
    return np.minimum(lo_b, hi_b), hi_b


class _GridEngineBase:
    """Shared geometry and multi-stage BnB upper-bound scaffolding.

    Cells are numbered over the active blocks only (the platform less its blocked blocks), in grid
    order: ``cells[i]`` is the grid index (row * width + col) of cell ``i``."""

    has_pair_state: bool = False
    bm_prune: Optional[Tuple[float, float]] = None  # (beta_BM, collection efficiency / foliage per bone meal), or off

    def __init__(self, length: int, width: int, blocked=()):
        self.length = length
        self.width = width
        blocked = set(blocked)
        self.cells = [idx for idx in range(length * width) if idx not in blocked]
        self.raw_to_act = {raw: pos for pos, raw in enumerate(self.cells)}
        self.n = len(self.cells)

        raw = np.array(self.cells, dtype=np.intp)
        rows = raw // width
        cols = raw % width
        dr = np.abs(rows[:, None] - rows[None, :])
        dc = np.abs(cols[:, None] - cols[None, :])
        in_win = (dr <= 2) & (dc <= 2)
        p_cell = np.where(in_win, ((3 - dr) * (3 - dc)) / 81.0, 0.0)

        self.p_cell = p_cell
        self.s_cell = np.where(in_win, 1.0 - (1.0 - p_cell) ** 9, 0.0)
        self.p_diag = 1.0 / 9.0  # 9/81
        self.s_diag = float(1.0 - (1.0 - self.p_diag) ** 9)

        self.win_cells = [np.flatnonzero(in_win[d]) for d in range(self.n)]
        self.s_win = [self.s_cell[d, self.win_cells[d]] for d in range(self.n)]
        self.win_centre_pos = [int(np.searchsorted(self.win_cells[d], d)) for d in range(self.n)]
        self.all_cells = np.arange(self.n, dtype=np.intp)
        # for each block, the chance a cleared dispenser there is jammed by what's on it after a cycle
        self.cleared_growth = np.array(
            [cleared_growth_chance(int(r), int(c), length, width) for r, c in zip(rows, cols)])

    def _totals(self, q, order, cleared_cells, unjammed, items, bm, return_compost):
        """(fungi, bone meal[, foliage for composting]) from what's empty at the end."""
        occupancy = 1.0 - q
        total = float(np.sum(occupancy))
        fungi = total / 9.0
        for d, td in enumerate(order):
            if td in cleared_cells:  # counts everything it had, not what's left standing
                had = items[d] + max(0.0, unjammed[d] - float(q[td]))
                total += had - float(occupancy[td])
                fungi += had * self.cleared_growth[td] - float(occupancy[td]) / 9.0
        fungi = float(fungi)
        return (fungi, bm, float(total) - fungi) if return_compost else (fungi, bm)

    @staticmethod
    def eval_box_fungi(st: Any) -> float:
        return float(np.sum(1.0 - st.q_lb)) / 9.0

    def fungi_ub(self, q_lb: np.ndarray, a_lb: np.ndarray, s_order: List[int], m: int, clear: Any) -> float:
        """Fungi bound from the lower bounds on what's empty (Paper 02 Prop. 10.2(3)).

        A cleared dispenser's block grew ``(1 - lam)(1 - a) + lam (1 - q)`` fungi over the harvest,
        a is the chance it was never jammed and q the chance it's empty at the end. Both only fall
        as the bounds on them do, so the lower bounds give an upper bound. With ``union`` each
        dispenser may be either, so the larger of the two counts."""
        total = float(np.sum(1.0 - q_lb)) / 9.0
        if clear is None:
            return total
        cleared, union = clear
        if not union and not cleared:
            return total
        for k in range(m):
            t = s_order[k]
            inflated = union is True or (bool(union) and t in union)
            if inflated or t in cleared:
                lam = float(self.cleared_growth[t])
                plain = (1.0 - float(q_lb[t])) / 9.0
                grown = (1.0 - lam) * (1.0 - float(a_lb[k])) + lam * (1.0 - float(q_lb[t]))
                total += (max(plain, grown) if inflated else grown) - plain
        return total

        # [P2 Prop. 10.2 (prop:jam_box)] telescoped upper bound on C_comp (compost) from the box state
    def compost_ub(self, st: Any, s_order: List[int], m: int, clear: Any) -> float:
        """Upper bound on the foliage left for composting (Paper 02 Prop. 10.2(3)), the same way ``fungi_ub``
        bounds the fungi: 8/9 of what's on the blocks, but a cleared dispenser's block counts all it ever had
        (less what was grown), and ``union`` takes the larger of the two."""
        q_lb = st.q_lb
        total = 8.0 * float(np.sum(1.0 - q_lb)) / 9.0
        if clear is None:
            return total
        cleared, union = clear
        if not union and not cleared:
            return total
        for k in range(m):
            t = s_order[k]
            inflated = union is True or (bool(union) and t in union)
            if inflated or t in cleared:
                lam = float(self.cleared_growth[t])
                plain = 8.0 * (1.0 - float(q_lb[t])) / 9.0
                if lam > 0.0:  # telescoped: everything it ever had, less what grew
                    a = float(st.a_lb[k])
                    grown = (1.0 - lam) * ((1.0 - a) / lam + (a - float(q_lb[t])))
                else:
                    grown = float(st.c_int[k]) + (1.0 - float(q_lb[t]))
                total += (max(plain, grown) if inflated else grown) - plain
        return total

        # [P2 Thm. 9.1(2) (thm:bm_filter), Eq. 10-11 (eq:bm_feas, eq:bm_pred)] O(1) pruner: B_raw^L - eta_col/(133/13) * C_comp^U >= beta_BM * F^U
    def bm_infeasible(self, st: Any, s_order: List[int], m: int, clear: Any, fungi_ub: float) -> bool:
        """Whether no completion of this box can meet the bone meal cap (Paper 02 Thm 9.1(2)).

        Net bone meal per fungus is ``(raw - eta * C_comp / (133/13)) / F`` and must be under ``beta_BM``,
        and ``raw >= bm_lb``, ``C_comp <= compost_ub``, ``F <= fungi_ub``."""
        beta, eta_per_foliage = self.bm_prune
        if beta <= 0.0:
            return False
        return st.bm_lb - eta_per_foliage * self.compost_ub(st, s_order, m, clear) >= beta * fungi_ub + 1e-12

    def eval_box(self, st: Any, s_order: List[int], m: int, clear: Any = None) -> float:
        """Fungi upper bound of the box, or -inf when it can't meet the bone meal cap either."""
        fungi = self.fungi_ub(st.q_lb, st.a_lb, s_order, m, clear)
        if self.bm_prune is not None and self.bm_infeasible(st, s_order, m, clear, fungi):
            return -math.inf
        return fungi

    @staticmethod
    def swap_rows(st: Any, i: int, j: int) -> None:
        """Swap the per-dispenser rows of ``st`` for firing positions ``i`` and ``j``."""
        if i != j:
            st.a_lb[[i, j]] = st.a_lb[[j, i]]
            st.a_ub[[i, j]] = st.a_ub[[j, i]]
            st.c_int[[i, j]] = st.c_int[[j, i]]

    def clear_box(self, st: Any, s_order: List[int], m: int, clear: Any) -> None:
        """Between two cycles: enclose everything the clearing the dispensers can lead to.

        A fixed set of cleared dispensers is applied exactly (Paper 02 Prop. 8.1 and 10.2(1)); with
        ``union`` the box covers every set of them at once, Theorem 8.1 with no clamping of the lower
        bounds."""
        cleared, union = clear
        cells = np.asarray(s_order[:m], dtype=np.intp)
        lam = self.cleared_growth[cells]
        # ``union`` is True (every dispenser may be cleared) or the cells that may be: the rest are fixed by
        # ``cleared`` or not cleared at all (the partial ``union_clear`` of Prop. 10.2(2), for pinned dispensers)
        if union is True:
            inflate = np.ones(m, dtype=bool)
        elif union:
            inflate = np.fromiter((c in union for c in s_order[:m]), dtype=bool, count=m)
        else:
            inflate = np.zeros(m, dtype=bool)
        fixed = np.fromiter((c in cleared for c in s_order[:m]), dtype=bool, count=m) & ~inflate
        interior = (fixed | inflate) & (lam == 0.0)
        if interior.any():  # what's cleared off an interior block, for the compost bound
            st.c_int[interior] += 1.0 - st.q_lb[cells[interior]]
        if fixed.any():
            self._clear_fixed(st, cells, lam, fixed)
        if inflate.any():
            self._clear_union(st, cells, lam, inflate)

        # [P2 Thm. 8.1 (thm:union_clear, eq:union_clear)] union clear, partial over the free set T_var when dispensers are locked [P2 Cor. 7.1 (cor:pinned)]
    def _clear_union(self, st: Any, cells: np.ndarray, lam: np.ndarray, inflate: np.ndarray) -> None:
        ks = np.flatnonzero(inflate)
        at = cells[ks]
        st.a_lb[ks] = (1.0 - lam[ks]) * st.a_lb[ks] + lam[ks] * st.q_lb[at]
        st.a_ub[ks] = 1.0
        st.q_ub[at] = 1.0 - lam[ks] * (1.0 - st.q_ub[at])
        st.is_exact = False

        # [P2 Prop. 8.1 (prop:fixed_clear_box), Eq. 8 (eq:clear_point)] fixed-mask clear; jam interval [a^L, a^U] [P2 Prop. 10.2 (prop:jam_box), Eq. 12 (eq:jam_pair_clear)]
    def _clear_fixed(self, st: Any, cells: np.ndarray, lam: np.ndarray, fixed: np.ndarray) -> None:
        ks = np.flatnonzero(fixed)
        at = cells[ks]
        old_ql, old_qu = st.q_lb.copy(), st.q_ub.copy()
        old_al, old_au = st.a_lb.copy(), st.a_ub.copy()
        st.a_lb[ks] = (1.0 - lam[ks]) * old_al[ks] + lam[ks] * old_ql[at]
        st.a_ub[ks] = (1.0 - lam[ks]) * old_au[ks] + lam[ks] * old_qu[at]
        st.q_lb[at] = st.a_lb[ks]
        st.q_ub[at] = st.a_ub[ks]
        self._clear_fixed_pairs(st, cells, lam, fixed, old_ql, old_qu, old_al, old_au)

    def _clear_fixed_pairs(self, st, cells, lam, fixed, old_ql, old_qu, old_al, old_au) -> None:
        """Light has no pair state to clear."""

    def decay_bound(self, cells: Tuple[int, ...], cycles: int, clear: Any = None) -> float:
        """Fungi upper bound for a placement, valid for every firing order, with the Exact model (and Light).

        Paper 02 Prop. 8.2(2), the target-decay bound. A block's chance of being empty falls by at
        least a factor ``1 - s`` for each dispenser that reaches it, and a dispenser that isn't cleared
        is itself empty with chance at most ``(1 - s0) ** cycle`` at the start of a cycle, which limits
        how often it fires into the others. A cleared dispenser is taken to be always empty and may
        jam, as in ``clear_box``. No looser than assuming every dispenser always fires.
        """
        m = len(cells)
        cells = np.asarray(cells, dtype=np.intp)
        order = cells.tolist()
        cleared, union = clear if clear is not None else (frozenset(), False)
        fixed = np.fromiter((c in cleared for c in order), dtype=bool, count=m)
        if union is True:
            inflate = np.ones(m, dtype=bool)
        elif union:
            inflate = np.fromiter((c in union for c in order), dtype=bool, count=m)
        else:
            inflate = np.zeros(m, dtype=bool)
        fixed = fixed | inflate
        lam = self.cleared_growth[cells]
        s = self.s_cell[cells]  # (dispenser, block)
        keep = 1.0 - s
        everyone = np.prod(keep, axis=0)
        others = everyone[None, :] / keep  # every dispenser's factor but the one's own
        own = np.zeros((m, self.n), dtype=bool)
        own[np.arange(m), cells] = True  # a dispenser's own block is dealt with by the decay factor
        on_target = np.zeros(self.n)
        on_target[cells] = 1.0
        s_hit = np.where(own, 0.0, s)
        q = np.ones(self.n)
        a = np.ones(m)
        for c in range(cycles):
            u = np.where(fixed, 1.0, (1.0 - self.s_diag) ** c)
            q_excl = q[None, :] * others
            positive = q_excl > 1e-15
            ratio = np.where(positive, np.minimum(1.0, u[:, None] / np.where(positive, q_excl, 1.0)), 1.0)
            decay = (1.0 - self.s_diag) ** on_target
            q_mul = decay * q * np.prod(1.0 - s_hit * ratio, axis=0)
            q_sub = decay * (q - (s_hit * u[:, None]).sum(axis=0))
            q = np.maximum(q_mul, q_sub)
            if c < cycles - 1 and fixed.any():
                ks = np.flatnonzero(fixed)
                a_new = (1.0 - lam[ks]) * a[ks] + lam[ks] * q[cells[ks]]
                exact = ~inflate[ks]  # a block that may or may not be cleared isn't set to the new value
                q[cells[ks[exact]]] = a_new[exact]
                a[ks] = a_new
        return self.fungi_ub(q, a, order, m, (cleared, union))

    def run_1box_ub(
        self,
        pref_st: Any,
        s_order: List[int],
        m: int,
        h: int,
        cycles: int,
        clear: Any = None,
    ) -> float:
        if m - h <= 1:
            return self.run_subset_dp(
                pref_st,
                s_order,
                m,
                h,
                cycles,
                clear=clear,
            )
        s1 = pref_st.copy()
        self.fast_1box_tail_tight(
            s1, s_order, m, h, cycles, clear
        )
        return self.eval_box(s1, s_order, m, clear)

    def run_subset_dp(
        self,
        pref_st: Any,
        s_order: List[int],
        m: int,
        h: int,
        cycles: int,
        req_u1: int = -1,
        req_v1: int = -1,
        req_u2: int = -1,
        req_v2: int = -1,
        clear: Any = None,
    ) -> float:
        """2^R Subset-DP upper bound over remaining R = M - h dispensers."""
        r_len = m - h
        st = pref_st.copy()
        n_mask = 1 << r_len
        bu1 = (1 << (req_u1 - h)) if req_u1 >= h else -1
        bv1 = (1 << (req_v1 - h)) if req_v1 >= h else -1
        bu2 = (1 << (req_u2 - h)) if req_u2 >= h else -1
        bv2 = (1 << (req_v2 - h)) if req_v2 >= h else -1

        for c in range(cycles):
            if c > 0:
                for d in range(h):
                    self.exact_step_box(s_order, m, d, st)
            if r_len > 0:
                dp: List[Optional[Any]] = [None] * n_mask
                dp[0] = st
                for mask in range(n_mask - 1):
                    cur = dp[mask]
                    if cur is None:
                        continue
                    for j in range(r_len):
                        nj_bit = 1 << j
                        if mask & nj_bit:
                            continue
                        if bu1 > 0 and bv1 > 0 and nj_bit == bv1 and not (mask & bu1):
                            continue
                        if bu2 > 0 and bv2 > 0 and nj_bit == bv2 and not (mask & bu2):
                            continue
                        nxt = cur.copy()
                        self.exact_step_box(s_order, m, h + j, nxt)
                        nmask = mask | nj_bit
                        if dp[nmask] is None:
                            dp[nmask] = nxt
                        else:
                            self.join_box(dp[nmask], nxt)
                st = dp[n_mask - 1]
            if clear is not None and c < cycles - 1:
                self.clear_box(st, s_order, m, clear)

        return self.eval_box(st, s_order, m, clear)

    def upper_bound_fast(
        self,
        pref_st: Any,
        s_order: List[int],
        m: int,
        h: int,
        cycles: int,
        best_so_far: float,
        allow_split: bool,
        clear: Any = None,
    ) -> float:
        """Multi-stage upper bound: 1-Box -> 2^R Subset-DP -> 1-Pair Split -> 2-Pair Split."""
        r_len = m - h
        if r_len >= 2:
            f1 = self.run_1box_ub(
                pref_st,
                s_order,
                m,
                h,
                cycles,
                clear,
            )
            if f1 < best_so_far - 1e-12 or r_len > 4 or h > 0:
                return f1

        ub = self.run_subset_dp(
            pref_st,
            s_order,
            m,
            h,
            cycles,
            clear=clear,
        )
        if not allow_split or ub < best_so_far - 1e-12 or r_len <= 2:
            return ub

        pe = []
        for u in range(h, m):
            su = s_order[u]
            for v in range(u + 1, m):
                s_val = float(self.s_cell[su, s_order[v]])
                if s_val > 0.0:
                    pe.append((s_val, u, v))
        if not pe:
            return ub
        pe.sort(key=lambda item: item[0], reverse=True)

        _, u0, v0 = pe[0]
        u1 = self.run_subset_dp(
            pref_st,
            s_order,
            m,
            h,
            cycles,
            u0,
            v0,
            clear=clear,
        )
        if u1 >= best_so_far - 1e-12:
            return ub
        u2 = self.run_subset_dp(
            pref_st,
            s_order,
            m,
            h,
            cycles,
            v0,
            u0,
            clear=clear,
        )
        b1 = max(u1, u2)
        if b1 < best_so_far - 1e-12 or len(pe) < 2 or r_len < 4 or h > 0:
            return b1

        _, u1p, v1p = pe[1]
        b2 = 0.0
        for s1 in (0, 1):
            a1, b1p = (v0, u0) if s1 else (u0, v0)
            for s2 in (0, 1):
                a2, b2p = (v1p, u1p) if s2 else (u1p, v1p)
                if a1 == b2p and b1p == a2:
                    continue
                v2 = self.run_subset_dp(
                    pref_st,
                    s_order,
                    m,
                    h,
                    cycles,
                    a1,
                    b1p,
                    a2,
                    b2p,
                    clear=clear,
                )
                if v2 >= best_so_far - 1e-12:
                    return b1
                b2 = max(b2, v2)
        return b2


class _LightGridEngine(_GridEngineBase):
    """General L x W Light (uncorrelated) evaluator and sound interval-bound engine."""

    has_pair_state = False

    def __init__(self, length: int, width: int, blocked=()):
        super().__init__(length, width, blocked)
        self.one_m_sdiag = 1.0 - self.s_diag

    def fresh_box(self, m: int) -> _LightBoxState:
        ql = np.ones(self.n, dtype=np.float64)
        return _LightBoxState(ql, ql.copy(), is_exact=True, m=m)

    def eval_order(
        self,
        order: Tuple[int, ...],
        m: int,
        cycles: int,
        cleared_cells: Tuple[int, ...] = (),
        return_compost: bool = False,
    ) -> tuple:
        """Exact Light model evaluation matching Fast_Dispenser_Distribution._crimson_foliage_grid."""
        q = np.ones(self.n, dtype=np.float64)
        bm = 0.0
        one_m_sdiag = self.one_m_sdiag
        unjammed, items = [1.0] * m, [0.0] * m
        for c in range(cycles):
            for td in order:
                q_td = float(q[td])
                bm += q_td
                win = self.win_cells[td]
                q[win] *= 1.0 - self.s_win[td] * q_td
                q[td] = q_td * one_m_sdiag
            if c < cycles - 1 and cleared_cells:
                for d, td in enumerate(order):
                    if td in cleared_cells:
                        occupied = max(0.0, unjammed[d] - float(q[td]))
                        unjammed[d] = float(q[td]) + (1.0 - self.cleared_growth[td]) * occupied
                        items[d] += occupied
                        q[td] = unjammed[d]
        return self._totals(q, order, cleared_cells, unjammed, items, bm, return_compost)

    def eval_1cycle_leaf(
        self, cur_order: List[int], m: int, st: _LightBoxState, pref_bm: float
    ) -> Tuple[float, float]:
        td_last = cur_order[m - 1]
        q_td = float(st.q_lb[td_last])
        raw_bm = pref_bm + q_td
        win_last = self.win_cells[td_last]
        q_fin = st.q_lb.copy()
        q_fin[win_last] *= 1.0 - self.s_win[td_last] * q_td
        q_fin[td_last] = q_td * self.one_m_sdiag
        return float(np.sum(1.0 - q_fin)) / 9.0, raw_bm

    def exact_step_box(self, s_order: List[int], m: int, d: int, st: _LightBoxState) -> None:
        td = s_order[d]
        win = self.win_cells[td]
        sw = self.s_win[td]
        one_m_sdiag = self.one_m_sdiag
        # [P2 Thm. 9.1(2) (thm:bm_filter)] B_raw^L accumulates the old Q^L(t_d) before the step
        st.bm_lb += float(st.q_lb[td])  # the bone meal this firing uses is at least what was empty before it
        if st.is_exact:
            q_td = float(st.q_lb[td])
            st.q_lb[win] *= 1.0 - sw * q_td
            st.q_lb[td] = q_td * one_m_sdiag
            st.q_ub = st.q_lb.copy()
            return
        ql_td = float(st.q_lb[td])
        qu_td = float(st.q_ub[td])
        st.q_lb[win] *= 1.0 - sw * qu_td
        st.q_ub[win] *= 1.0 - sw * ql_td
        st.q_lb[td] = ql_td * one_m_sdiag
        st.q_ub[td] = qu_td * one_m_sdiag

    @staticmethod
    def join_box(dst: _LightBoxState, src: _LightBoxState) -> None:
        np.minimum(dst.q_lb, src.q_lb, out=dst.q_lb)
        np.maximum(dst.q_ub, src.q_ub, out=dst.q_ub)
        # [P2 Thm. 9.1(2) (thm:bm_filter)] box join keeps the smaller B_raw^L
        dst.bm_lb = min(dst.bm_lb, src.bm_lb)
        np.maximum(dst.c_int, src.c_int, out=dst.c_int)
        dst.is_exact = False

    def fast_1box_tail_tight(
        self,
        st: _LightBoxState,
        s_order: List[int],
        m: int,
        prefix_eff: int,
        cycles: int,
        clear: Any = None,
    ) -> None:
        """Order-independent sound 1-Box relaxation for Light across unordered tail."""
        one_m_sdiag = self.one_m_sdiag
        tail = s_order[prefix_eff:m]
        for c in range(cycles):
            if c > 0:
                for d in range(prefix_eff):
                    self.exact_step_box(s_order, m, d, st)
            last_cycle = (c == cycles - 1)
            if prefix_eff < m:
                st.is_exact = False
                b_qu = st.q_ub.copy()
                b_ql = st.q_lb.copy()
                # each tail dispenser fires onto a block at least as empty as it was, less what the others
                # in the tail can take off it
                s_tail = self.s_cell[tail]
                prod_all = np.prod(1.0 - s_tail, axis=0)
                for td in tail:
                    # [P2 Thm. 9.1(2) (thm:bm_filter), Prop. A.3 (lem:subset_dp)] 1-Box tail: per-cycle B_raw^L from Q^L(t_d) times the other tail dispensers' miss chances
                    st.bm_lb += float(b_ql[td]) * float(prod_all[td]) / (1.0 - float(self.s_cell[td, td]))

                for td in tail:
                    win = self.win_cells[td]
                    fac_l = 1.0 - self.s_win[td] * float(b_qu[td])
                    fac_l[self.win_centre_pos[td]] = one_m_sdiag
                    st.q_lb[win] *= fac_l

                if not last_cycle:
                    for td in tail:
                        win = self.win_cells[td]
                        q_min_td = min(float(b_ql[td]), float(st.q_lb[td]) / one_m_sdiag)
                        fac_u = 1.0 - self.s_win[td] * q_min_td
                        fac_u[self.win_centre_pos[td]] = one_m_sdiag
                        st.q_ub[win] *= fac_u
            if clear is not None and not last_cycle:
                self.clear_box(st, s_order, m, clear)



class _KirkwoodGridEngine(_GridEngineBase):
    """General L x W Pairs + Kirkwood evaluator and interval-bound engine."""

    has_pair_state = True

    def __init__(self, length: int, width: int, blocked=()):
        super().__init__(length, width, blocked)
        self.m9_self = (1.0 - self.p_cell - self.p_diag) ** 9
        # Precomputed (td, te, x) tensors for fast vectorized Kirkwood and 1-Box steps
        self.alpha_all = 1.0 - (1.0 - (self.p_cell[:, None, :] + self.p_cell[:, :, None])) ** 9
        self.m9_pair_scalar = (1.0 - self.p_diag - self.p_cell) ** 9
        self.m9_pair_vec = (1.0 - self.p_cell[:, None, :] - self.p_cell[:, :, None]) ** 9
        self._other_cache: dict[int, List[np.ndarray]] = {}

    def _other_indices(self, m: int) -> List[np.ndarray]:
        cached = self._other_cache.get(m)
        if cached is None:
            cached = [np.array([e for e in range(m) if e != d], dtype=np.intp) for d in range(m)]
            self._other_cache[m] = cached
        return cached

    def fresh_box(self, m: int) -> _BoxState:
        ql = np.ones(self.n, dtype=np.float64)
        pl = np.ones((m, self.n), dtype=np.float64)
        return _BoxState(ql, ql.copy(), pl, pl.copy(), is_exact=True)

    def eval_order(
        self,
        order: Tuple[int, ...],
        m: int,
        cycles: int,
        cleared_cells: Tuple[int, ...] = (),
        return_compost: bool = False,
    ) -> tuple:
        """Exact Pairs + Kirkwood evaluation for a concrete firing order (fungi, raw_bm)."""
        q = np.ones(self.n, dtype=np.float64)
        p_mat = np.ones((m, self.n), dtype=np.float64)
        bm = 0.0

        m9_self = self.m9_self
        alpha_all = self.alpha_all
        m9_pair_scalar = self.m9_pair_scalar
        ord_arr = np.asarray(order, dtype=np.intp)
        other_list = self._other_indices(m)
        unjammed, items = np.ones(m), np.zeros(m)

        for c in range(cycles):
            for d in range(m):
                td = int(ord_arr[d])
                bm += float(q[td])
                q0 = q.copy()
                p0 = p_mat.copy()

                win = self.win_cells[td]
                q[win] = q0[win] - self.s_win[td] * p0[d, win]

                p_mat[d] = m9_self[td] * p0[d]
                p_mat[d, td] = q[td]

                if m > 1:
                    oi = other_list[d]
                    te_arr = ord_arr[oi]
                    qxe = p0[oi]
                    qxd = p0[d][None, :]
                    qed = p0[oi, td][:, None]
                    qte = q0[te_arr][:, None]
                    qtd = float(q0[td])
                    qx = q0[None, :]

                    denom = qx * (qte * qtd)
                    pos = denom > 1e-15
                    raw = np.where(pos, (qxe * qxd * qed) / np.where(pos, denom, 1.0), 0.0)
                    lo = np.maximum(
                        0.0,
                        np.maximum(qxe + qxd - qx, np.maximum(qxe + qed - qte, qxd + qed - qtd)),
                    )
                    hi = np.minimum(qxe, np.minimum(qxd, qed))
                    kap = np.clip(raw, lo, hi)
                    p_mat[oi] = qxe - alpha_all[td, te_arr] * kap
                    p_mat[oi, td] = m9_pair_scalar[td, te_arr] * p0[oi, td]
                    p_mat[oi, te_arr] = q[te_arr]

            if c < cycles - 1 and cleared_cells:
                for d in range(m):
                    td = int(ord_arr[d])
                    if td in cleared_cells:
                        oi = other_list[d]
                        occupied, new_a = clear_pairs(q[None], p_mat[None], d, td, oi, ord_arr[oi],
                                                      unjammed[d:d + 1].copy(), self.cleared_growth[td])
                        unjammed[d] = new_a[0]
                        items[d] += occupied[0]

        return self._totals(q, order, cleared_cells, unjammed, items, bm, return_compost)

    eval_kirkwood = eval_order

    def eval_1cycle_leaf(
        self, cur_order: List[int], m: int, st: _BoxState, pref_bm: float
    ) -> Tuple[float, float]:
        td_last = cur_order[m - 1]
        raw_bm = pref_bm + float(st.q_lb[td_last])
        win_last = self.win_cells[td_last]
        q_fin = st.q_lb.copy()
        q_fin[win_last] -= self.s_win[td_last] * st.p_lb[m - 1, win_last]
        return float(np.sum(1.0 - q_fin)) / 9.0, raw_bm

    def exact_step_box(self, s_order: List[int], m: int, d: int, st: _BoxState) -> None:
        """Advance interval box state across one fixed dispenser firing."""
        td = s_order[d]
        win = self.win_cells[td]
        other_list = self._other_indices(m)
        # [P2 Thm. 9.1(2) (thm:bm_filter)] B_raw^L accumulates the old Q^L(t_d) before the step
        st.bm_lb += float(st.q_lb[td])  # the bone meal this firing uses is at least what was empty before it
        if st.is_exact:
            q0 = st.q_lb.copy()
            p0 = st.p_lb.copy()
            st.q_lb[win] = q0[win] - self.s_win[td] * p0[d, win]
            st.p_lb[d] = self.m9_self[td] * p0[d]
            st.p_lb[d, td] = st.q_lb[td]

            if m > 1:
                oi = other_list[d]
                te_arr = np.asarray([s_order[e] for e in oi], dtype=np.intp)
                qxe = p0[oi]
                qxd = p0[d][None, :]
                qed = p0[oi, td][:, None]
                qte = q0[te_arr][:, None]
                qtd = float(q0[td])
                qx = q0[None, :]

                denom = qx * (qte * qtd)
                pos = denom > 1e-15
                raw = np.where(pos, (qxe * qxd * qed) / np.where(pos, denom, 1.0), 0.0)
                lo = np.maximum(
                    0.0,
                    np.maximum(qxe + qxd - qx, np.maximum(qxe + qed - qte, qxd + qed - qtd)),
                )
                hi = np.minimum(qxe, np.minimum(qxd, qed))
                kap = np.clip(raw, lo, hi)
                st.p_lb[oi] = qxe - self.alpha_all[td, te_arr] * kap
                st.p_lb[oi, td] = self.m9_pair_scalar[td, te_arr] * p0[oi, td]
                st.p_lb[oi, te_arr] = st.q_lb[te_arr]

            st.q_ub = st.q_lb.copy()
            st.p_ub = st.p_lb.copy()
            return

        old = st.copy()
        s_w = self.s_win[td]

        oq_l = old.q_lb[win]
        oq_u = old.q_ub[win]
        op_l = old.p_lb[d, win]
        op_u = old.p_ub[d, win]

        pos_l = oq_l > 1e-15
        pos_u = oq_u > 1e-15
        c_ub = np.where(pos_l, np.minimum(1.0, op_u / np.where(pos_l, oq_l, 1.0)), 1.0)
        c_lb = np.where(pos_u, np.minimum(1.0, op_l / np.where(pos_u, oq_u, 1.0)), 0.0)

        q_lb_w = np.maximum(
            (1.0 - s_w) * oq_l,
            np.maximum(oq_l - s_w * op_u, oq_l * (1.0 - s_w * c_ub)),
        )
        q_ub_w = np.maximum(
            q_lb_w,
            np.minimum(oq_u - s_w * op_l, oq_u * (1.0 - s_w * c_lb)),
        )
        st.q_lb[win] = q_lb_w
        st.q_ub[win] = q_ub_w

        s_td = float(self.s_cell[td, td])
        st.q_lb[td] = (1.0 - s_td) * float(old.q_lb[td])
        st.q_ub[td] = (1.0 - s_td) * float(old.q_ub[td])

        m9 = self.m9_self[td]
        st.p_lb[d] = m9 * old.p_lb[d]
        st.p_ub[d] = m9 * old.p_ub[d]
        st.p_lb[d, td] = st.q_lb[td]
        st.p_ub[d, td] = st.q_ub[td]

        if m > 1:
            oi = other_list[d]
            te_arr = np.asarray([s_order[e] for e in oi], dtype=np.intp)
            n_cells = self.n
            m1 = m - 1
            alpha_b = self.alpha_all[td, te_arr].ravel()
            qxe_l_b = old.p_lb[oi].ravel()
            qxe_u_b = old.p_ub[oi].ravel()
            qxd_l_b = np.broadcast_to(old.p_lb[d][None, :], (m1, n_cells)).ravel()
            qxd_u_b = np.broadcast_to(old.p_ub[d][None, :], (m1, n_cells)).ravel()
            qed_l_b = np.broadcast_to(old.p_lb[oi, td][:, None], (m1, n_cells)).ravel()
            qed_u_b = np.broadcast_to(old.p_ub[oi, td][:, None], (m1, n_cells)).ravel()
            qx_l_b = np.broadcast_to(old.q_lb[None, :], (m1, n_cells)).ravel()
            qx_u_b = np.broadcast_to(old.q_ub[None, :], (m1, n_cells)).ravel()
            qte_l_b = np.broadcast_to(old.q_lb[te_arr][:, None], (m1, n_cells)).ravel()
            qte_u_b = np.broadcast_to(old.q_ub[te_arr][:, None], (m1, n_cells)).ravel()

            lb_flat, ub_flat = _pe_step_bounds_vec(
                alpha_b,
                qxe_l_b,
                qxe_u_b,
                qxd_l_b,
                qxd_u_b,
                qed_l_b,
                qed_u_b,
                qx_l_b,
                qx_u_b,
                qte_l_b,
                qte_u_b,
                float(old.q_lb[td]),
                float(old.q_ub[td]),
            )
            ub = np.minimum(
                ub_flat.reshape(m1, n_cells),
                np.minimum(st.q_ub[None, :], st.q_ub[te_arr][:, None]),
            )
            lb = np.minimum(lb_flat.reshape(m1, n_cells), ub)
            st.p_lb[oi] = lb
            st.p_ub[oi] = ub

            m_td_te = self.m9_pair_scalar[td, te_arr]
            p_td_lb = m_td_te * old.p_lb[oi, td]
            p_td_ub = np.minimum(
                m_td_te * old.p_ub[oi, td],
                np.minimum(float(st.q_ub[td]), st.q_ub[te_arr]),
            )
            st.p_lb[oi, td] = np.minimum(p_td_lb, p_td_ub)
            st.p_ub[oi, td] = p_td_ub
            st.p_lb[oi, te_arr] = st.q_lb[te_arr]
            st.p_ub[oi, te_arr] = st.q_ub[te_arr]

    @staticmethod
    def join_box(dst: _BoxState, src: _BoxState) -> None:
        np.minimum(dst.q_lb, src.q_lb, out=dst.q_lb)
        np.maximum(dst.q_ub, src.q_ub, out=dst.q_ub)
        np.minimum(dst.p_lb, src.p_lb, out=dst.p_lb)
        np.maximum(dst.p_ub, src.p_ub, out=dst.p_ub)
        # [P2 Thm. 9.1(2) (thm:bm_filter)] box join keeps the smaller B_raw^L
        dst.bm_lb = min(dst.bm_lb, src.bm_lb)
        np.maximum(dst.c_int, src.c_int, out=dst.c_int)
        dst.is_exact = False

    def fast_1box_tail_tight(
        self,
        st: _BoxState,
        s_order: List[int],
        m: int,
        prefix_eff: int,
        cycles: int,
        clear: Any = None,
    ) -> None:
        """Order-independent 1-Box interval relaxation across the tail dispensers."""
        tail = s_order[prefix_eff:m]
        for c in range(cycles):
            if c > 0:
                for d in range(prefix_eff):
                    self.exact_step_box(s_order, m, d, st)
            last_cycle = (c == cycles - 1)
            if prefix_eff < m:
                st.is_exact = False
                b = st.copy()
                s_tail = self.s_cell[tail]
                prod_all = np.prod(1.0 - s_tail, axis=0)
                for td in tail:
                    # [P2 Thm. 9.1(2) (thm:bm_filter), Prop. A.3 (lem:subset_dp)] 1-Box tail: per-cycle B_raw^L from Q^L(t_d) times the other tail dispensers' miss chances
                    st.bm_lb += float(b.q_lb[td]) * float(prod_all[td]) / (1.0 - float(self.s_cell[td, td]))
                q_mul = b.q_lb.copy()
                q_sub = b.q_lb.copy()
                qu = None if last_cycle else b.q_ub.copy()
                p_end_all_lb = None
                if not last_cycle:
                    s_arr = np.asarray(s_order, dtype=np.intp)
                    tail_arr = s_arr[prefix_eff:m]
                    p_end_all_lb = b.p_lb.copy() * np.prod(
                        self.m9_pair_vec[np.ix_(tail_arr, s_arr)], axis=0
                    )

                # A dispenser's own block is emptied by its own firing whenever it comes in the tail. Taking
                # that into the upper bound first, and into the lower bound after the others have been taken
                # off it, is what makes both the same for every order of the tail
                if not last_cycle:
                    for d in range(prefix_eff, m):
                        sd = s_order[d]
                        qu[sd] *= 1.0 - float(self.s_cell[sd, sd])

                for d in range(prefix_eff, m):
                    sd = s_order[d]
                    s_d = self.s_cell[sd]
                    q_mul[sd] *= 1.0 - float(self.s_cell[sd, sd])

                    nz = s_d > 0.0
                    nz[sd] = False
                    if nz.any():
                        s_nz = s_d[nz]
                        q_excl = b.q_lb[nz] * (prod_all[nz] / (1.0 - s_nz))
                        pos = q_excl > 1e-15
                        c_ub = np.where(
                            pos,
                            np.minimum(1.0, b.p_ub[d, nz] / np.where(pos, q_excl, 1.0)),
                            1.0,
                        )
                        q_mul[nz] *= 1.0 - s_nz * c_ub
                        q_sub[nz] -= s_nz * b.p_ub[d, nz]
                        if not last_cycle:
                            qu[nz] -= s_nz * p_end_all_lb[d, nz]

                for d in range(prefix_eff, m):
                    sd = s_order[d]
                    q_sub[sd] *= 1.0 - float(self.s_cell[sd, sd])

                st.q_lb = np.maximum(q_mul, q_sub)
                if not last_cycle:
                    st.q_ub = np.maximum(st.q_lb, qu)

                    for e in range(m):
                        te = s_order[e]
                        pl = p_end_all_lb[e]
                        pu = b.p_ub[e].copy()
                        q_te_ub = float(b.q_ub[te])

                        for d in range(prefix_eff, m):
                            if d == e:
                                continue
                            td = s_order[d]
                            p_s = self.p_cell[td] + float(self.p_cell[td, te])
                            nz = p_s > 0.0
                            nz[td] = False
                            if np.any(nz):
                                alpha = 1.0 - (1.0 - p_s[nz]) ** 9
                                denom = b.q_ub[nz] * (q_te_ub * float(b.q_ub[td]))
                                # What the contraction relies on is that the exact model stays on its
                                # ratio branch all through the tail: that's what the cycle's end-of-tail
                                # lower bounds say, as everything only falls. The upper bounds don't
                                pos = (st.q_lb[nz] * (float(st.q_lb[te]) * float(st.q_lb[td])) > 1e-15) & (denom > 1e-15)
                                r_val = np.where(
                                    pos,
                                    (p_end_all_lb[d, nz] * float(p_end_all_lb[e, td]))
                                    / np.where(pos, denom, 1.0),
                                    0.0,
                                )
                                r_safe = np.minimum(r_val, 1.0 / np.maximum(alpha, 1e-15))
                                cond = pos & (
                                    r_safe * b.p_ub[e, nz]
                                    <= np.minimum(p_end_all_lb[d, nz], float(p_end_all_lb[e, td]))
                                )
                                pu[nz] = np.where(
                                    cond,
                                    pu[nz] * np.maximum(1.0 - alpha, 1.0 - alpha * r_safe),
                                    pu[nz],
                                )
                            pu[td] *= (1.0 - self.p_diag - float(self.p_cell[td, te])) ** 9

                        if e >= prefix_eff:
                            pu *= (1.0 - self.p_cell[te] - self.p_diag) ** 9

                        pu_cap = np.minimum(pu, np.minimum(st.q_ub, float(st.q_ub[te])))
                        st.p_ub[e] = pu_cap
                        st.p_lb[e] = np.minimum(pl, pu_cap)
                        st.p_lb[e, te] = st.q_lb[te]
                        st.p_ub[e, te] = st.q_ub[te]
            if clear is not None and not last_cycle:
                self.clear_box(st, s_order, m, clear)

    kirkwood_ub_fast = _GridEngineBase.upper_bound_fast

    @staticmethod
    def swap_rows(st: _BoxState, i: int, j: int) -> None:
        if i != j:
            for rows in (st.p_lb, st.p_ub, st.a_lb, st.a_ub, st.c_int):
                rows[[i, j]] = rows[[j, i]]

    def _clear_union(self, st: _BoxState, cells: np.ndarray, lam: np.ndarray, inflate: np.ndarray) -> None:
        super()._clear_union(st, cells, lam, inflate)
        # a pair involving a dispenser that may or may not be cleared is only known to be under what's empty
        loose = np.zeros(st.p_ub.shape, dtype=bool)
        loose[inflate, :] = True
        loose[:, cells[inflate]] = True
        st.p_ub = np.where(loose, np.minimum(st.q_ub[None, :], st.q_ub[cells][:, None]), st.p_ub)

    def _clear_fixed_pairs(self, st, cells, lam, fixed, old_ql, old_qu, old_al, old_au) -> None:
        """Pair rows after a fixed clear: Paper 02 eq. (jam_pair_clear), on each bound with the old values.

        For dispenser e (row) and block x, the cleared dispenser at x (if any) is d, and each of the two is
        jammed with chance ``lam`` if cleared; one that isn't cleared counts as jammed for sure, which
        leaves ``P_e(x)`` as it was."""
        m = len(cells)
        le = np.where(fixed, lam, 1.0)
        ld = np.ones(self.n)
        ks = np.flatnonzero(fixed)
        ld[cells[ks]] = lam[ks]
        rows = np.arange(m)

        def clear_pairs_of(p, q_old, a_old, q_new, a_at_x):
            a_e, q_te = a_old[:, None], q_old[cells][:, None]
            keep_d, keep_e = (1.0 - ld)[None, :], (1.0 - le)[:, None]
            new = (keep_d * keep_e * np.maximum(p, a_at_x[None, :] * a_e)
                   + keep_d * le[:, None] * np.maximum(p, a_at_x[None, :] * q_te)
                   + ld[None, :] * keep_e * np.maximum(p, a_e * q_old[None, :])
                   + ld[None, :] * le[:, None] * p)
            new[rows, cells] = q_new[cells]
            return new

        a_at_l, a_at_u = np.ones(self.n), np.ones(self.n)
        a_at_l[cells[ks]] = old_al[ks]
        a_at_u[cells[ks]] = old_au[ks]
        p_lb = clear_pairs_of(st.p_lb, old_ql, old_al, st.q_lb, a_at_l)
        p_ub = clear_pairs_of(st.p_ub, old_qu, old_au, st.q_ub, a_at_u)
        st.p_lb, st.p_ub = p_lb, p_ub


def _meets_bm(L: PlayerlessCore, fungi: float, raw_bm: float, compost: Optional[float] = None) -> bool:
    """Check per-fungus bone meal sustainability with compost collection efficiency.

    ``compost`` is the foliage left over for composting, 8 per fungus unless dispensers are cleared."""
    if fungi <= 1e-12:
        return False
    if float(L.wb_per_fungus) >= 10_000.0:
        return True
    compost = 8.0 * fungi if compost is None else compost
    bm_from_compost = (get_foliage_collection_effic() * compost) / FOLIAGE_PER_BM
    bm_net = raw_bm - bm_from_compost
    return bool((bm_net / fungi) < L.wb_per_fungus / WARTS_PER_BM - AVG_BM_TO_GROW_FUNG)


def _to_dispensers(
    order: Tuple[int, ...], width: int, cleared_set: Any = (), locks: Optional[dict] = None
) -> List[Dispenser]:
    return [
        Dispenser(
            idx // width,
            idx % width,
            NULL_TIME,
            CLEARED if idx in cleared_set else UNCLEARED,
            locks[idx][0] if locks and idx in locks else PIN_FREE,
        )
        for idx in order
    ]


def _wait_if_paused(pause_event: Any, cancel_event: Any) -> bool:
    """Sleep in 50 ms increments while ``pause_event`` is set; return True if cancelled."""
    if cancel_event is not None and cancel_event.is_set():
        return True
    while pause_event is not None and pause_event.is_set():
        if cancel_event is not None and cancel_event.is_set():
            return True
        time.sleep(0.05)
    return bool(cancel_event is not None and cancel_event.is_set())


def _warm_start_subsets(
    length: int, width: int, m: int, smap: List[List[int]], blocked: Any = (), pinned: Any = ()
) -> List[Tuple[int, ...]]:
    """Build up to 8 spread-out canonical placements (grid indices) for fast initial BnB pruning.

    ``smap`` is the symmetries that keep the ``blocked`` grid indices where they are; nothing is placed on them."""
    n = length * width
    blocked = set(blocked)
    pinned = sorted(pinned)
    free = [idx for idx in range(n) if idx not in blocked and idx not in pinned]
    m_free = m - len(pinned)
    if (m <= 1 and not pinned) or m_free <= 0 or len(free) <= m_free:
        return []
    rows = [idx // width for idx in range(n)]
    cols = [idx % width for idx in range(n)]
    cov = [
        (min(r + 2, length - 1) - max(r - 2, 0) + 1)
        * (min(c + 2, width - 1) - max(c - 2, 0) + 1)
        for r, c in zip(rows, cols)
    ]

    seed_coords = [
        (length // 2, width // 2),
        (min(2, length - 1), min(2, width - 1)),
        (min(1, length - 1), min(1, width - 1)),
        (0, 0),
        (0, width // 2),
        (length // 2, 0),
        (0, width - 1),
        (length - 1, 0),
    ]
    seen_seeds = set()
    seeds: List[int] = []
    for sr, sc in seed_coords:
        idx = sr * width + sc
        if idx not in seen_seeds and idx not in blocked and idx not in pinned:
            seen_seeds.add(idx)
            seeds.append(idx)
    if not seeds:
        seeds.append(free[0])

    warm: List[Tuple[int, ...]] = []
    seen_warm = set()
    for s0 in seeds:
        chosen = pinned + [s0]
        chosen_set = set(chosen)
        while len(chosen) < m:
            best_idx = -1
            best_score = (-1, -1)
            for idx in free:
                if idx in chosen_set:
                    continue
                r, c = rows[idx], cols[idx]
                min_d = min(abs(r - rows[ch]) + abs(c - cols[ch]) for ch in chosen)
                score = (min_d, cov[idx])
                if score > best_score:
                    best_score = score
                    best_idx = idx
            chosen.append(best_idx)
            chosen_set.add(best_idx)
        canon = min(tuple(sorted(sym[idx] for idx in chosen)) for sym in smap)
        if canon not in seen_warm:
            seen_warm.add(canon)
            warm.append(canon)
    return warm


def _meets_bm_many(
    L: PlayerlessCore, fungi: np.ndarray, raw_bm: np.ndarray, compost: Optional[np.ndarray] = None
) -> np.ndarray:
    """``_meets_bm`` for arrays of results."""
    grew = fungi > 1e-12
    if float(L.wb_per_fungus) >= 10_000.0:
        return grew
    compost = 8.0 * fungi if compost is None else compost
    net = raw_bm - (get_foliage_collection_effic() * compost) / FOLIAGE_PER_BM
    budget = L.wb_per_fungus / WARTS_PER_BM - AVG_BM_TO_GROW_FUNG
    return grew & (net / np.where(grew, fungi, 1.0) < budget)


_worker_setup: Optional[tuple] = None  # set in each worker process


def _init_search_worker(*setup: Any) -> None:
    global _worker_setup
    _worker_setup = setup


def _search_part(part: int):
    """One process's share of a search."""
    (L, include_cleared, brute_force, collect, parts, effic, shared_best, counters,
     cancel_event, pause_event, live, shared_order) = _worker_setup
    helpers._foliage_collection_effic = effic
    ordered = None
    if shared_order is not None:
        ordered = np.frombuffer(shared_order, dtype=np.int32).reshape(-1, L.num_disps)
    return optimise_bnb(
        L, cancel_event=cancel_event, pause_event=pause_event, include_cleared=include_cleared,
        candidate_out=[] if collect else None, brute_force=brute_force, live=live, workers=1,
        _part=(part, parts, shared_best, counters), _ordered=ordered,
    )


def _search_in_parallel(
    L, include_cleared, brute_force, collect, parts, best_so_far, total, progress_callback, cancel_event,
    pause_event, live, ordered=None,
) -> list:
    """Share the positions out between processes, which tell each other the best score found."""
    context = process_context()
    shared_best = context.RawValue("d", best_so_far)
    counters = context.RawArray("q", 4 * parts)  # per process: positions, pruned, layouts, of those in finished positions
    stop, hold = context.Event(), context.Event()

    def _forward_controls():
        if cancel_event is not None and cancel_event.is_set():
            stop.set()
        if pause_event is not None and pause_event.is_set():
            hold.set()
        else:
            hold.clear()

    def _report():
        if progress_callback is None:
            return
        checked, estimate = min(total, sum(counters[0::4])), total
        if brute_force:  # counts layouts, whose total symmetry makes unknown until the end
            layouts, finished = sum(counters[2::4]), sum(counters[3::4])
            if checked:
                estimate = max(layouts, round(finished * total / checked))
            else:
                cleared = include_cleared and L.cycles >= 2
                estimate = max(layouts, total * math.factorial(L.num_disps) * (2 ** L.num_disps if cleared else 1))
            checked = layouts
        progress_callback(checked, estimate, shared_best.value, sum(counters[1::4]))

    shared_order = None
    if ordered is not None and len(ordered):
        shared_order = context.RawArray("i", ordered.size)
        np.frombuffer(shared_order, dtype=np.int32)[:] = ordered.reshape(-1)

    _forward_controls()
    setup = (L, include_cleared, brute_force, collect, parts, get_foliage_collection_effic(),
             shared_best, counters, stop, hold, live, shared_order)
    with ProcessPoolExecutor(max_workers=parts, mp_context=context,
                             initializer=_init_search_worker, initargs=setup) as pool:
        try:
            futures = [pool.submit(_search_part, part) for part in range(parts)]
            while not all(future.done() for future in futures):
                _forward_controls()
                _report()
                time.sleep(0.05)
            results = [future.result() for future in futures]
            _report()
            return results
        finally:
            stop.set()


# [P2 Cor. 9.1 (cor:m_range)] M in [M_min, M_max]: one shared incumbent across all counts, bone meal filter at the leaves only [P2 Thm. 9.1 (thm:bm_filter)]
def _optimise_range(L, progress_callback, cancel_event, pause_event, include_cleared, candidate_out, brute_force,
                    live, workers, own_process, use_gpu, device_callback):
    """Search every dispenser count from ``L.min_disps`` to ``L.max_disps`` and return the overall best.

    The counts share one best bone meal feasible score (Paper 02 Cor. 9.1): it only ever comes from a leaf that
    meets the cap, and every count's search prunes against it, so a good layout at one count lets the others
    skip whatever can't beat it. Brute Force prunes nothing, so there each count is just searched whole."""
    low, high = dispenser_range(L)
    low = max(low, len(locked_dispensers(L)), 1)
    counts = sorted(range(low, high + 1), key=lambda k: (abs(k - L.num_disps), k))  # the placed count first
    search_cleared = bool(include_cleared) and L.cycles >= 2

    def work(k: int) -> int:
        """Positions to search with ``k`` dispensers, or layouts for Brute Force."""
        here = replace(L, num_disps=k, min_disps=None, max_disps=None)
        positions = _subset_count(here, k, search_cleared)
        if not brute_force:
            return positions
        return positions * math.factorial(k) * (2 ** (k - len(locked_dispensers(L))) if search_cleared else 1)

    best_disps: List[Dispenser] = []
    best_value, done = 0.0, 0
    best_cands: List[List[Dispenser]] = []
    left = {k: work(k) for k in counts}
    for k in counts:
        if _wait_if_paused(pause_event, cancel_event):
            break
        here = replace(L, num_disps=k, min_disps=None, max_disps=None)
        if not check_bnb_feasibility(here, brute_force)[0]:
            continue
        del left[k]
        later = sum(left.values())
        base = done

        def report(checked, total, best, pruned, base=base, later=later):
            if progress_callback is not None:
                progress_callback(base + checked, base + max(checked, total) + later, max(best, best_value), pruned)

        cands: List[List[Dispenser]] = []
        found, value, checked = optimise_bnb(
            here, report, cancel_event, pause_event, include_cleared,
            candidate_out=cands if candidate_out is not None else None, brute_force=brute_force, live=live,
            workers=workers, own_process=own_process, use_gpu=use_gpu, device_callback=device_callback,
            _start_best=best_value)
        done += checked
        if found and value > best_value:
            best_disps, best_value, best_cands = found, value, cands
    if candidate_out is not None:
        candidate_out.extend(best_cands)
    if progress_callback is not None:
        progress_callback(done, done, best_value, 0)
    return best_disps, best_value, done


def optimise_bnb(
    L: PlayerlessCore,
    progress_callback: Optional[Callable[[int, int, float, int], None]] = None,
    cancel_event: Any = None,
    pause_event: Any = None,
    include_cleared: bool = False,
    candidate_out: Optional[List[List[Dispenser]]] = None,
    brute_force: bool = False,
    live: Optional[LiveFeed] = None,
    workers: Optional[int] = None,
    own_process: bool = False,
    _part: Optional[tuple] = None,
    _ordered: Optional[np.ndarray] = None,
    use_gpu: Optional[bool] = None,
    device_callback: Optional[Callable[[str], None]] = None,
    _start_best: float = 0.0,
) -> Tuple[List[Dispenser], float, int]:
    """Find the optimal Crimson dispenser layout via Branch-and-Bound.

    Locked dispensers (``Dispenser.pin``) keep their cells, and with ``PIN_FULL`` their cleared state too;
    only their firing order is searched (and the cleared state of position locked ones, when cleared states
    are). The symmetries used keep every group of locked cells in place (Paper 02 Cor. 7.1).
    With ``L.min_disps``/``L.max_disps`` every dispenser count in the range is searched, all sharing one
    best bone meal feasible layout found so far (Paper 02 Cor. 9.1), and only the overall best comes back.

    With the Exact model every layout and firing order is scored with Exact, and a placement (and cleared
    choice) is only skipped when ``decay_bound`` shows it can't beat the best found.

    With ``brute_force=True`` every upper-bound prune is disabled, so every canonical subset,
    firing order (and cleared mask when ``include_cleared``) is evaluated exhaustively.
    Same objective, symmetry reduction and BM filter as Branch-and-Bound (useful as an
    independent cross-check of the pruned search).

    Brute Force on Warped scores with the Warped maths. Branch-and-Bound has no Warped bounds
    and evaluates Crimson mechanics (the app does not offer it for Warped).
    When ``include_cleared`` is True and ``L.cycles >= 2``, searches cleared vs
    uncleared states per dispenser cleanly alongside positions and firing orders.
    When ``candidate_out`` is provided, populates it with distinct near-optimal
    candidate dispenser layouts visited during search that tie with the best.
    Large Branch-and-Bound searches are split over ``workers`` processes (by default one per core).
    ``own_process`` also moves a long single-process search out of this one, so that a window
    drawing in this process doesn't take time from it.
    ``live`` is kept up to date with what's being looked at. ``_part`` is used by those processes.
    ``use_gpu`` None scores on an NVIDIA GPU in the research version when ``Gpu_Scoring.gpu_eligible``
    and there is one; True tries it whatever the size of search, False never does. It only ever
    covers Kirkwood with no blocked blocks or cleared search, and falls back to the CPU if it fails.
    Everything below works in the engine's cell numbering (the active blocks, in grid order); grid
    indices are only used where positions leave or enter (the model, the live feed, the layouts).
    In the research version ``device_callback`` is told "GPU: <name>" or "CPU", whichever is in use.
    Returns ``(best_dispensers, best_fungi, checked)``: positions checked, or layouts with ``brute_force``.
    """
    if L.num_disps == 0:
        if progress_callback is not None:
            progress_callback(0, 0, 0.0, 0)
        return [], 0.0, 0

    feasible, reason = check_bnb_feasibility(L, brute_force)
    if not feasible:
        raise ValueError(reason)

    if _part is None and (L.min_disps is not None or L.max_disps is not None):
        return _optimise_range(
            L, progress_callback, cancel_event, pause_event, include_cleared, candidate_out, brute_force, live,
            workers, own_process, use_gpu, device_callback)

    length, width, m, cycles = L.size.length, L.size.width, L.num_disps, L.cycles
    blocked = _blocked_indices(length, width, L.blocked_blocks)
    solver_type = getattr(L, "solver_type", None)
    use_light = solver_type == SOLVER_LIGHT
    exact_search = solver_type == SOLVER_EXACT
    engine: _GridEngineBase = (_LightGridEngine if use_light else _KirkwoodGridEngine)(length, width, blocked)
    search_cleared = bool(include_cleared) and cycles >= 2
    locks = locked_dispensers(L)
    m_pin = len(locks)
    total_subsets = _subset_count(L, m, search_cleared)
    grid_maps = (_locked_symmetry_maps(length, width, blocked, _lock_groups(locks, search_cleared)) if locks
                 else _blocked_symmetry_maps(length, width, blocked))
    smap = [[engine.raw_to_act[sym[idx]] for idx in engine.cells] for sym in grid_maps]  # in the engine's numbering
    grid_cell = engine.cells
    # Which cells are locked, which of them are cleared whatever is searched, and which can't change type
    pin_cells = sorted(engine.raw_to_act[idx] for idx in locks)
    type_fixed = frozenset(engine.raw_to_act[idx] for idx, (pin, _) in locks.items()
                           if pin == PIN_FULL or not search_cleared)
    fixed_clear = tuple(sorted(engine.raw_to_act[idx] for idx, (_, cl) in locks.items()
                               if cl and engine.raw_to_act[idx] in type_fixed))
    free_cells = [c for c in range(engine.n) if c not in set(pin_cells)]
    free_maps = [[free_cells.index(sym[c]) for c in free_cells] for sym in smap] if locks else []

    def grid_cells(cells) -> Tuple[int, ...]:
        """Engine cells as grid indices."""
        return tuple(grid_cell[c] for c in cells)

    # The engines' own bounds only hold for Light and Kirkwood maths
    warped = brute_force and L.nylium_type == WARPED
    full_eval = exact_search or warped  # score with the same maths as the outputs
    full_solver = solver_type if solver_type in (SOLVER_LIGHT, SOLVER_EXACT) else SOLVER_KIRKWOOD
    collect_cands = candidate_out is not None
    # Kirkwood is dear enough per order that scoring a set's orders all at once beats pruning them one by one.
    # Light's bounds are cheap and tight, so only Brute Force (which prunes nothing) gains there
    score_in_batches = not full_eval and 2 <= m <= MAX_BATCH_DISPENSERS and (engine.has_pair_state or brute_force)
    slot = _part[0] if _part else 0

    if BM_PRUNE and not brute_force and not full_eval and float(L.wb_per_fungus) < 10_000.0:
        # Paper 02 Thm 9.1(2): beta_BM = wb / (137/17) - 2.5, and composting is worth eta / (133/13) bone meal a foliage
        # [P2 Eq. 10 (eq:bm_feas), P1 Eq. 25 (eq:wald)] beta_BM = wb_per_fungus/(137/17) - 2.5 ; eta_col/(133/13) converts foliage to bone meal [P1 Eq. 23 (eq:bprod)]
        engine.bm_prune = (L.wb_per_fungus / WARTS_PER_BM - AVG_BM_TO_GROW_FUNG,
                           get_foliage_collection_effic() / FOLIAGE_PER_BM)
    best_fungi = _start_best
    best_order: Optional[Tuple[int, ...]] = None
    best_cleared: Tuple[int, ...] = ()
    own_best = 0.0  # best_fungi can come from another process; this is what best_order scores
    shown: Optional[tuple] = None  # (fungi, order, cost, cleared) of the best order tried here
    pruned_count = 0
    checked_subsets = 0
    checked_layouts = 0  # Brute Force only: a layout is a set of positions, firing order and cleared states
    partial_layouts = 0  # of those, the ones in the position still being searched
    last_beat = last_cb_time = 0.0
    candidate_orders: List[Tuple[float, Tuple[int, ...], Tuple[int, ...]]] = []

    def _meets(fungi: float, bm: float, compost: Optional[float] = None) -> bool:
        return meets_bm_requirement(L, bm, fungi) if warped else _meets_bm(L, fungi, bm, compost)

    def _cost(fungi: float, bm: float, compost: Optional[float] = None) -> float:
        """Bone meal per fungus, as the efficiency limit counts it."""
        if fungi <= 1e-12:
            return math.nan
        if not warped:  # Warped scores are already net of composting
            compost = 8.0 * fungi if compost is None else compost
            bm -= (get_foliage_collection_effic() * compost) / FOLIAGE_PER_BM
        return bm / fungi + AVG_BM_TO_GROW_FUNG

    def to_beat() -> float:
        return score_to_beat(best_fungi, collect_cands)

    def _record_cand(f_val: float, ord_t: Tuple[int, ...], cl_t: Tuple[int, ...], cost: float) -> None:
        nonlocal best_fungi, best_order, best_cleared, candidate_orders, own_best
        if f_val > best_fungi:
            best_fungi = own_best = f_val
            best_order = ord_t
            best_cleared = cl_t
            if live is not None:
                live.best(slot, grid_cells(ord_t), f_val, grid_cells(cl_t), cost)
        if collect_cands and f_val >= score_to_beat(best_fungi, True) - 1e-12:
            candidate_orders.append((f_val, ord_t, cl_t))
            if len(candidate_orders) > 4000:
                cutoff = score_to_beat(best_fungi, True) - 1e-12
                candidate_orders = [c for c in candidate_orders if c[0] >= cutoff]
                if len(candidate_orders) > 4000:
                    candidate_orders.sort(key=lambda c: c[0], reverse=True)
                    candidate_orders = candidate_orders[:2000]

    def _progress() -> Tuple[int, int]:
        """(checked, total) for the progress callback: positions for BnB, layouts for Brute Force."""
        if not brute_force:
            return checked_subsets, total_subsets
        if checked_subsets:  # symmetry makes the exact total unknown until the end, so project it
            finished = checked_layouts - partial_layouts
            return checked_layouts, max(checked_layouts, round(finished * total_subsets / checked_subsets))
        return checked_layouts, max(checked_layouts,
                                    total_subsets * math.factorial(m) * (2 ** m if search_cleared else 1))

    def _beat() -> None:
        """Show where the search is part way through a position, which can take many seconds."""
        nonlocal last_beat, last_cb_time
        now = time.perf_counter()
        if now - last_beat < 0.1:
            return
        last_beat = now
        if live is not None and shown is not None:
            live.current(slot, grid_cells(shown[1]), shown[0], shown[2], grid_cells(shown[3]))
        if _part is not None:
            me, _, shared_best, counters = _part
            shared_best.value = max(shared_best.value, best_fungi)
            counters[4 * me + 2] = checked_layouts
        if progress_callback is not None:
            progress_callback(*_progress(), best_fungi, pruned_count)
            last_cb_time = now

    def _evaluate(order: Tuple[int, ...], cl_t: Tuple[int, ...]) -> Tuple[float, float, Optional[float]]:
        """Return (fungi, raw_bm, compost) for one firing order."""
        nonlocal shown
        fungi, bm, compost = _score(order, cl_t)
        if shown is None or fungi > shown[0]:
            shown = (fungi, order, _cost(fungi, bm, compost), cl_t)
        _beat()
        return fungi, bm, compost

    def _score(order: Tuple[int, ...], cl_t: Tuple[int, ...]) -> Tuple[float, float, Optional[float]]:
        if not full_eval:
            if cl_t:
                return engine.eval_order(order, m, cycles, cleared_cells=cl_t, return_compost=True)
            return (*engine.eval_order(order, m, cycles), None)
        disps = _to_dispensers(grid_cells(order), width, set(grid_cells(cl_t)))
        if warped:  # returns bone meal already net of composting
            fungi, net_bm = warped_calc_fung_dist(
                length, width, disps, cycles, L.blocked_blocks, get_foliage_collection_effic()
            )
            return float(fungi), float(net_bm), None
        fg, raw_bm = calc_crimson_grid(length, width, disps, cycles, L.blocked_blocks, solver_type=full_solver)
        fungi = float(np.sum(fg * crimson_fungus_chances(length, width, disps)))
        return fungi, raw_bm, float(np.sum(fg)) - fungi

    def _try(order: Tuple[int, ...], cl_t: Tuple[int, ...], only_better: bool = False) -> bool:
        """Score one firing order and keep it if it's allowed. Returns whether it was."""
        fungi, bm, compost = _evaluate(order, cl_t)
        if not _meets(fungi, bm, compost) or (only_better and fungi <= best_fungi):
            return False
        _record_cand(fungi, order, cl_t, _cost(fungi, bm, compost))
        return True

    # Quick warm-start: evaluate up to 8 spread-out placements and polish the best firing order.
    if total_subsets > 1 and _part is None:
        warm_list = [
            tuple(engine.raw_to_act[idx] for idx in grid_sub)
            for grid_sub in _warm_start_subsets(length, width, m, grid_maps, blocked, locks)
        ]
        for sub in warm_list:
            if _wait_if_paused(pause_event, cancel_event):
                break
            warm_clears = (fixed_clear, tuple(sorted(fixed_clear + tuple(c for c in sub if c not in type_fixed)))) \
                if search_cleared else (fixed_clear,)
            for cl_t in warm_clears:
                _try(sub, cl_t)
        if best_order is not None and m >= 3 and not _wait_if_paused(pause_event, cancel_event):
            cur = list(best_order)
            cl_cur = best_cleared
            for i in range(m):
                for j in range(i + 1, m):
                    cur[i], cur[j] = cur[j], cur[i]
                    if not _try(tuple(cur), cl_cur, only_better=True):
                        cur[i], cur[j] = cur[j], cur[i]

    last_cb_time = time.perf_counter()
    if progress_callback is not None:
        progress_callback(*_progress(), best_fungi, 0)

    def _stabilizer_first_choices(
        sub: Tuple[int, ...], c_set: set[int]
    ) -> Tuple[List[int], List[List[int]]]:
        """Return (first_choices, sub_stab_maps) preserving sub AND cleared mask."""
        sub_set = set(sub)
        all_stab = [sym for sym in smap[1:] if all(sym[idx] in sub_set for idx in sub)]
        mask_stab = (
            all_stab
            if not c_set
            else [sym for sym in all_stab if all(sym[idx] in c_set for idx in c_set)]
        )
        if not mask_stab:
            return list(range(m)), all_stab
        choices = [
            idx_pos
            for idx_pos, cell in enumerate(sub)
            if all(sym[cell] >= cell for sym in mask_stab)
        ]
        return choices, all_stab

        # [P2 Thm. 8.2 (thm:global_opt_ext), Cor. 7.1 (cor:pinned)] cleared masks enumerated over T_clr_free = T_pin^pos + T_free only; T_pin^clr fixed cleared, T_pin^unclr fixed uncleared
    def _canonical_cleared_masks(
        sub: Tuple[int, ...], all_stab: List[List[int]]
    ) -> List[Tuple[int, ...]]:
        """Enumerate D4/D2-canonical cleared tuples for `sub` (uncleared first, then all-cleared).

        Locked cells with a fixed type are cleared or not whatever the mask; only the rest are searched."""
        if not search_cleared:
            return [fixed_clear]
        searched = [c for c in sub if c not in type_fixed]
        count = len(searched)
        seen_masks: List[Tuple[int, ...]] = [fixed_clear]
        # Try all-cleared right after uncleared for fast high-water bound when clearing helps
        order_masks = [0, (1 << count) - 1] + [mk for mk in range(1, (1 << count) - 1)]
        for mk in order_masks:
            if mk == 0:
                continue
            cl = tuple(sorted(fixed_clear + tuple(searched[i] for i in range(count) if (mk >> i) & 1)))
            if all_stab and any(tuple(sorted(sym[idx] for idx in cl)) < cl for sym in all_stab):
                continue
            seen_masks.append(cl)
        return seen_masks

    def _search_fixed_mask(
        sub: Tuple[int, ...],
        cl_t: Tuple[int, ...],
        first_choices: List[int],
    ) -> bool:
        """Search all permutations of `sub` for a fixed cleared cell set `cl_t`."""
        nonlocal shown
        clear = (frozenset(cl_t), False) if cl_t else None
        if score_in_batches:
            if not brute_force:
                bound = engine.run_1box_ub(engine.fresh_box(m), list(sub), m, 0, cycles, clear)
                if bound < to_beat() - 1e-12:
                    return True
            if _wait_if_paused(pause_event, cancel_event):
                return False
            # layouts tying with the best are kept as candidates
            floor = 0.0 if brute_force else to_beat()
            orders, fungi, raw_bm, compost = score_all_orders(
                engine, sub, cycles, cl_t, first_choices=first_choices, beat=floor, return_compost=True
            )
            if not fungi.size:
                return False
            top = int(np.argmax(fungi))
            if shown is None or fungi[top] > shown[0]:
                shown = (float(fungi[top]), tuple(orders[top].tolist()),
                         _cost(float(fungi[top]), float(raw_bm[top]), float(compost[top])), cl_t)
            allowed = _meets_bm_many(L, fungi, raw_bm, compost)
            if allowed.any():
                top = int(np.argmax(np.where(allowed, fungi, -np.inf)))
                _record_cand(float(fungi[top]), tuple(orders[top].tolist()), cl_t,
                             _cost(float(fungi[top]), float(raw_bm[top]), float(compost[top])))
            return False

        if full_eval or (cl_t and brute_force):
            if not brute_force and engine.decay_bound(sub, cycles, clear) < to_beat() - 1e-12:
                return True
            for first in first_choices:
                others = sub[:first] + sub[first + 1:]
                for rest in itertools.permutations(others):
                    if _wait_if_paused(pause_event, cancel_event):
                        return False
                    _try((sub[first],) + rest, cl_t)
            return False

        fresh = engine.fresh_box(m)
        s_list = list(sub)
        if m == 1:
            _try(sub, cl_t)
            return False

        if not brute_force:
            threshold = to_beat()
            root_ub = engine.upper_bound_fast(
                fresh, s_list, m, 0, cycles, threshold, allow_split=True, clear=clear
            )
            if root_ub < threshold - 1e-12:
                return True

        cur_order = list(sub)

        def dfs(h: int, st: Any, pref_bm: float) -> None:
            if _wait_if_paused(pause_event, cancel_event):
                return

            if h >= m - 1:
                leaf_order = tuple(cur_order)
                nonlocal shown
                if cycles == 1 and st.is_exact:
                    f, raw_bm = engine.eval_1cycle_leaf(cur_order, m, st, pref_bm)
                    if shown is None or f > shown[0]:
                        shown = (f, leaf_order, _cost(f, raw_bm), cl_t)
                    _beat()
                    if _meets(f, raw_bm):
                        _record_cand(f, leaf_order, cl_t, _cost(f, raw_bm))
                else:
                    _try(leaf_order, cl_t)
                return

            if not brute_force and h > 0 and m - h > 2:
                thr = to_beat()
                ub = engine.upper_bound_fast(
                    st,
                    cur_order,
                    m,
                    h,
                    cycles,
                    thr,
                    allow_split=(m - h <= 4),
                    clear=clear,
                )
                if ub < thr - 1e-12:
                    return

            pos_candidates = first_choices if h == 0 else range(h, m)
            if h < m - 2:
                children = []
                for idx in pos_candidates:
                    cur_order[h], cur_order[idx] = cur_order[idx], cur_order[h]
                    nxt_st = st.copy()
                    engine.swap_rows(nxt_st, h, idx)
                    nxt_bm = pref_bm + float(nxt_st.q_lb[cur_order[h]])
                    engine.exact_step_box(cur_order, m, h, nxt_st)
                    thr = to_beat()
                    c_ub = engine.run_1box_ub(nxt_st, cur_order, m, h + 1, cycles, clear)
                    if brute_force or c_ub >= thr - 1e-12:
                        children.append((c_ub, cur_order[h], nxt_st, nxt_bm))
                    cur_order[h], cur_order[idx] = cur_order[idx], cur_order[h]

                children.sort(key=lambda item: item[0], reverse=True)
                for c_ub, picked_cell, nxt_st, nxt_bm in children:
                    if _wait_if_paused(pause_event, cancel_event):
                        return
                    if not brute_force and c_ub < to_beat() - 1e-12:
                        break
                    swap_i = cur_order.index(picked_cell, h)
                    cur_order[h], cur_order[swap_i] = cur_order[swap_i], cur_order[h]
                    dfs(h + 1, nxt_st, nxt_bm)
                    cur_order[h], cur_order[swap_i] = cur_order[swap_i], cur_order[h]
            else:
                for idx in pos_candidates:
                    if _wait_if_paused(pause_event, cancel_event):
                        return
                    cur_order[h], cur_order[idx] = cur_order[idx], cur_order[h]
                    nxt_st = st.copy()
                    engine.swap_rows(nxt_st, h, idx)
                    nxt_bm = pref_bm + float(nxt_st.q_lb[cur_order[h]])
                    engine.exact_step_box(cur_order, m, h, nxt_st)
                    dfs(h + 1, nxt_st, nxt_bm)
                    cur_order[h], cur_order[idx] = cur_order[idx], cur_order[h]

        dfs(0, fresh, 0.0)
        return False

        # [P2 Thm. 8.1 (thm:union_clear)] union-clear upper bound used as the pre-filter for cleared searches
    def _union_filter(sub: Tuple[int, ...]) -> bool:
        """Whether one bound over every choice of cleared dispensers at once rules out ``sub``."""
        # the dispensers whose type is searched may be cleared, the others are as they are (Prop. 10.2(2))
        union = (frozenset(fixed_clear), frozenset(c for c in sub if c not in type_fixed)) if locks \
            else (frozenset(), True)
        if full_eval:
            bound = engine.decay_bound(sub, cycles, union)
        elif UNION_FILTER == "full":
            bound = engine.upper_bound_fast(engine.fresh_box(m), list(sub), m, 0, cycles, to_beat(),
                                            allow_split=True, clear=union)
        else:
            bound = engine.run_1box_ub(engine.fresh_box(m), list(sub), m, 0, cycles, union)
        return bound < to_beat() - 1e-12

    def _search_subset(sub: Tuple[int, ...]) -> bool:
        """Run BnB over permutations (and cleared masks if enabled) of `sub`."""
        nonlocal checked_layouts, partial_layouts
        sub_set = set(sub)
        all_stab = [sym for sym in smap[1:] if all(sym[idx] in sub_set for idx in sub)]

        if search_cleared and not brute_force and m >= 2 and UNION_FILTER != "off" and _union_filter(sub):
            return True  # no choice of cleared dispensers could do it
        all_pruned = True
        for cl_t in _canonical_cleared_masks(sub, all_stab):
            if _wait_if_paused(pause_event, cancel_event):
                break
            c_set = set(cl_t)
            first_choices, _ = _stabilizer_first_choices(sub, c_set)
            # with many dispensers, one first dispenser at a time so there's something to report sooner
            split = brute_force and m >= 7
            for firsts in ([[first] for first in first_choices] if split else [first_choices]):
                if not _search_fixed_mask(sub, cl_t, firsts):
                    all_pruned = False
                if cancel_event is not None and cancel_event.is_set():
                    break
                if brute_force:
                    done = len(firsts) * math.factorial(m - 1)
                    checked_layouts += done
                    partial_layouts += done
                _beat()
        return all_pruned

    def _record_kept(sub: Tuple[int, ...], positions: np.ndarray) -> None:
        """Score exactly the orders of ``sub`` that the GPU's float32 results couldn't rule out."""
        first_choices, _ = _stabilizer_first_choices(sub, set())
        positions = positions[np.isin(positions[:, 0], first_choices)]  # the rest are mirror images
        if len(positions) > Gpu_Scoring.MAX_KEPT:
            if m <= MAX_BATCH_DISPENSERS:
                _search_fixed_mask(sub, (), first_choices)
                return
            positions = _narrow_on_gpu(sub, positions)
        found = None
        for row in positions.tolist():
            order = tuple(sub[k] for k in row)
            fungi, raw_bm = engine.eval_order(order, m, cycles)
            if _meets(fungi, raw_bm) and (found is None or fungi > found[0]):
                found = (fungi, order, raw_bm)
        if found is not None:
            _record_cand(found[0], found[1], (), _cost(found[0], found[2]))

    def _narrow_on_gpu(sub: Tuple[int, ...], positions: np.ndarray) -> np.ndarray:
        """Too many orders to score one by one, and too many dispensers for the CPU to score them all at
        once: pick out the best allowed ones with the GPU at full precision."""
        fungi, raw_bm, final_orders = Gpu_Scoring.score_sets(
            np.array([sub], dtype=np.int32), m, (length, width), cycles, np.float64
        )
        base = m ** np.arange(m)
        wanted = np.flatnonzero(np.isin(final_orders @ base, positions @ base))
        wanted = wanted[_meets_bm_many(L, fungi[0, wanted], raw_bm[0, wanted])]
        best = np.argsort(-fungi[0, wanted], kind="stable")[:Gpu_Scoring.MAX_KEPT]
        return final_orders[np.sort(wanted[best])]

    def _every_position() -> Iterator[Tuple[int, ...]]:
        """Every position to search, in grid order: the locked cells and each placement of the others."""
        if not locks:
            yield from _iter_canonical(engine.n, m, smap)
        elif m == m_pin:
            yield tuple(pin_cells)
        else:
            for free in _iter_canonical(len(free_cells), m - m_pin, free_maps):
                yield tuple(sorted([free_cells[k] for k in free] + pin_cells))

    def _locked_spread_order() -> Optional[np.ndarray]:
        """``_spread_order`` with the locked cells in every position."""
        if total_subsets > MOST_ORDERED:
            return None
        if m == m_pin:
            return np.array([pin_cells], dtype=np.int32)
        free = _canonical_array(np.array(free_maps, dtype=np.int32), m - m_pin,
                                lambda: _wait_if_paused(pause_event, cancel_event))
        if free is None or not len(free):
            return free
        subsets = np.sort(np.hstack([np.array(free_cells, dtype=np.int32)[free],
                                     np.tile(np.array(pin_cells, dtype=np.int32), (len(free), 1))]), axis=1)
        reach = np.concatenate([
            (1.0 - np.prod(1.0 - engine.s_cell[chunk], axis=1) ** cycles).sum(axis=1)
            for chunk in np.array_split(subsets, len(subsets) // 20000 + 1)
        ])
        return subsets[np.argsort(-reach.round(9), kind="stable")]

    def _in_order() -> Iterator[Tuple[int, ...]]:
        """The positions for Branch-and-Bound to search, most spread out first (sorted once)."""
        nonlocal _ordered
        if _ordered is None and _part is None:
            if locks:
                _ordered = _locked_spread_order()
            else:
                _ordered = _spread_order(engine, np.array(smap, dtype=np.int32), m, cycles, total_subsets,
                                         stop=lambda: _wait_if_paused(pause_event, cancel_event))
        return _every_position() if _ordered is None else _rows(_ordered)

    def _search_on_gpu() -> bool:
        """Score every set of positions on the GPU. False if it couldn't, leaving it to the CPU."""
        nonlocal checked_subsets, checked_layouts
        compost = get_foliage_collection_effic() * 8.0 / FOLIAGE_PER_BM
        budget = (
            math.inf if float(L.wb_per_fungus) >= 10_000.0
            else L.wb_per_fungus / WARTS_PER_BM - AVG_BM_TO_GROW_FUNG
        )
        try:
            if brute_force:
                subsets = iter_canonical_subsets(length, width, m)
            else:
                subsets = _in_order()
            most = Gpu_Scoring.max_chunk_sets(m, engine.n)
            size = min(64, most)
            # in passes there's a large fixed cost per chunk, so small chunks would waste most of it
            quick, slow = (0.6, 1.5) if m > Gpu_Scoring.PASS_DISPENSERS else (0.08, 0.2)
            while not _wait_if_paused(pause_event, cancel_event):
                chunk = list(itertools.islice(subsets, size))
                if not chunk:
                    break
                start = time.perf_counter()
                fungi, raw_bm, final_orders = Gpu_Scoring.score_sets(
                    np.array(chunk, dtype=np.int32), m, (length, width), cycles
                )
                taken = time.perf_counter() - start
                # chunks short enough to pause or cancel promptly (and for Windows not to reset the GPU)
                if taken < quick:
                    size = min(size * 2, most)
                elif taken > slow:
                    size = max(1, size // 2)

                floor = 0.0 if brute_force else to_beat()
                keep = Gpu_Scoring.screen_orders(fungi, raw_bm, floor, collect_cands, compost, budget)
                for row in np.flatnonzero(keep.any(axis=1)):
                    if _wait_if_paused(pause_event, cancel_event):
                        return True
                    _record_kept(chunk[row], final_orders[keep[row]])

                checked_subsets += len(chunk)
                if brute_force:
                    firsts = sum(len(_stabilizer_first_choices(sub, set())[0]) for sub in chunk)
                    checked_layouts += firsts * math.factorial(m - 1)
                if live is not None:
                    top = int(np.argmax(fungi[-1]))
                    f, bm = float(fungi[-1, top]), float(raw_bm[-1, top])
                    live.current(slot, tuple(chunk[-1][k] for k in final_orders[top]), f, _cost(f, bm))
                if progress_callback is not None:
                    progress_callback(*_progress(), best_fungi, 0)
            return True
        except Exception as err:
            print(f"GPU search unavailable ({type(err).__name__}), using the CPU")
            return False
        finally:
            Gpu_Scoring.release()

    def _report_device(label: str) -> None:
        if Gpu_Scoring.RESEARCH and _part is None and device_callback is not None:
            device_callback(label)

    gpu_wanted = use_gpu
    if gpu_wanted is None:
        gpu_wanted = Gpu_Scoring.gpu_wanted() and Gpu_Scoring.gpu_eligible(
            solver_type, L.nylium_type, brute_force, m, cycles, bool(blocked), include_cleared, total_subsets
        )
    done_on_gpu = False
    # The GPU search stays in this thread, so this comes before anything that starts processes
    if (gpu_wanted and _part is None and not full_eval and 2 <= m <= Gpu_Scoring.GPU_MAX_DISPENSERS
            and engine.has_pair_state
            and not search_cleared and not blocked and not warped and not locks):
        status = Gpu_Scoring.gpu_status()
        if status.available:
            _report_device(f"GPU: {status.name}")
            done_on_gpu = _search_on_gpu()
            if not done_on_gpu:  # what it found was scored exactly, so keep that and count again
                checked_subsets = checked_layouts = 0
    if not done_on_gpu:
        _report_device("CPU")

    if workers is None:
        layouts_each = 2 ** m if brute_force and search_cleared else 1
        workers = 1 if _part else search_processes(solver_type, total_subsets * layouts_each, m, warped)
    workers = min(workers, max(1, total_subsets))

    results = None
    # a long search that would otherwise share this process with the window drawing it
    move_out = own_process and (total_subsets * min(math.factorial(m), 5040)
                                * (WARPED_WEIGHT if warped else KIRKWOOD_WEIGHT)) >= PARALLEL_FROM_WORK
    if not done_on_gpu and _part is None and (workers > 1 or move_out):
        if not brute_force:
            _in_order()  # sort here, once, for all the processes
        try:
            results = _search_in_parallel(
                L, include_cleared, brute_force, collect_cands, workers, best_fungi, total_subsets,
                progress_callback, cancel_event, pause_event, live,
                None if brute_force else _ordered,
            )
        except Exception as err:
            # couldn't start (or lost) the processes, so search here instead
            print(f"Parallel search unavailable ({type(err).__name__}), searching in one process")

    if results is not None:
        for order, score, cleared, checked, pruned, cands, layouts in results:
            checked_layouts += layouts
            checked_subsets += checked
            pruned_count += pruned
            candidate_orders.extend(cands)
            if order is not None and (best_order is None or score > own_best):
                best_order, best_cleared, own_best = order, cleared, score
        best_fungi = max(own_best, _start_best)
    elif not done_on_gpu:
        if brute_force:  # prunes nothing, so any order will do
            subsets = _every_position()
        else:
            subsets = _in_order()
        for index, sub in enumerate(subsets):
            if _part is not None:
                me, parts, shared_best, counters = _part
                if (index // (1 if brute_force else PARALLEL_CHUNK)) % parts != me:
                    continue
                best_fungi = max(best_fungi, shared_best.value)
            if _wait_if_paused(pause_event, cancel_event):
                break
            shown = None
            partial_layouts = 0
            skipped = _search_subset(sub)
            if skipped:
                pruned_count += 1
            checked_subsets += 1
            partial_layouts = 0
            if live is not None:
                if shown is None:
                    live.current(slot, grid_cells(sub))
                else:
                    live.current(slot, grid_cells(shown[1]), shown[0], shown[2], grid_cells(shown[3]))
            if _part is not None:
                # no lock: losing a race only means pruning a little less for a moment
                shared_best.value = max(shared_best.value, best_fungi)
                counters[4 * me] = checked_subsets
                counters[4 * me + 1] = pruned_count
                counters[4 * me + 2] = counters[4 * me + 3] = checked_layouts

            if progress_callback is not None:
                now = time.perf_counter()
                if now - last_cb_time >= 0.05 or checked_subsets == total_subsets:
                    progress_callback(*_progress(), best_fungi, pruned_count)
                    last_cb_time = now

    if _part is not None:
        return (best_order, own_best, best_cleared, checked_subsets, pruned_count, candidate_orders,
                checked_layouts)

    if candidate_out is not None and best_order is not None:
        tol_floor = score_to_beat(best_fungi, True) - 1e-12
        seen_geom: set[Tuple[Tuple[int, int], ...]] = set()
        for f_k, ord_t, cl_t in sorted(candidate_orders, key=lambda x: x[0], reverse=True):
            if f_k < tol_floor:
                break
            cl_set = set(grid_cells(cl_t))
            ord_t = grid_cells(ord_t)
            geom_key = tuple(sorted((cell, 1 if cell in cl_set else 0) for cell in ord_t))
            if geom_key in seen_geom:
                continue
            seen_geom.add(geom_key)
            candidate_out.append(_to_dispensers(ord_t, width, cl_set, locks))
            if len(seen_geom) >= 400:
                break

    if progress_callback is not None:
        progress_callback(*_progress(), best_fungi, pruned_count)

    checked = checked_layouts if brute_force else checked_subsets
    if best_order is None:
        return [], 0.0, checked
    return (_to_dispensers(grid_cells(best_order), width, set(grid_cells(best_cleared)), locks),
            float(best_fungi), checked)
