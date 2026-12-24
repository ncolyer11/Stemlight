"""Branch-and-Bound (Exact) optimiser for Crimson nylium dispenser placement.

Ports the Paper 02 Pairs + Kirkwood interval-bound Branch-and-Bound algorithm
(D4/D2 canonical symmetry deduplication, 1-Box IBP, 2^R Subset-DP, and Pair-Split
bounds) to arbitrary rectangular (L, W) platforms, with blocked blocks (the engines work on the
active cells only, under the symmetries that keep the blocked blocks where they are) and cleared
dispensers (edge growth and stem jamming, bounded with the fixed-mask and ``union_clear`` box
operators of Paper 02 sections 8 and 10).

A ``clear`` argument to the bound functions is ``(cleared cells, union)``: ``union`` bounds every
choice of which dispensers are cleared at once. ``None`` is no clearing.

Paper citations (P1 = dispenser_correlation_error, P2 = firing_order_pruning):
[P2 Thm. B.1 (thm:opt)] global optimality of the pruned search, [P2 Thm. 8.2 (thm:global_opt_ext)] with blocked
blocks and cleared masks, [P2 Thm. 9.1 (thm:bm_filter)] bone meal filter and O(1) pruner, [P2 Cor. 9.1 (cor:m_range)]
dispenser-count range. Q = chance a block is empty, P_e = pair emptiness, [Q^L, Q^U] and [P^L, P^U] = interval box
[P2 Eq. 6-7 (eq:box_qlb, eq:box_qub)].
"""

import itertools
import math
from dataclasses import replace
import os
import time
from concurrent.futures import ProcessPoolExecutor
from typing import Any, Callable, Iterator, List, Optional, Tuple

import numpy as np

from src.optimiser import gpu_scoring
from src.optimiser.net_bound import WartBound, most_net_bm, wart_bound
from src.core import settings
from src.core.settings import get_foliage_collection_effic, get_net_bm_use_linear
from src.model import native
from src.model.batch_orders import MAX_BATCH_DISPENSERS, Unjammed, clear_pairs, score_all_orders
from src.model.batch_orders_y1 import MAX_Y1_DISPENSERS, score_all_orders_y1
from src.optimiser.live_feed import SLOTS, LiveFeed, process_context
from src.core.constants import (
    AVG_WARTS,
    CRMS_FUNG_CHANCE,
    CRMS_ROOTS_CHANCE,
    OPTIMAL_TOL_EXACT,
    FUNG_GROWTH_CHANCE,
    WARPED,
    SOLVER_KIRKWOOD,
    AVG_BM_TO_GROW_FUNG,
    CLEARED,
    FOLIAGE_PER_BM,
    NULL_TIME,
    PIN_FREE,
    PIN_FULL,
    SOLVER_EXACT,
    SOLVER_LIGHT,
    UNCLEARED,
    WARTS_PER_BM,
    WART_Y1_LOW_PROB,
    WART_Y1_RING2_AIR_PROB,
    WART_Y1_RING2_PROB,
)
from src.core.data_classes import Dispenser, PlayerlessCore
from src.model.foliage import calculate_fungus_distribution, linear_beta_eff, linear_net_bm
from src.model.foliage_grid import (
    calc_crimson_grid, cleared_growth_chance, crimson_fungus_chances, crimson_fungus_chances_per_cycle,
    warped_calc_fung_dist, y1_unavailable_reasons, post_growth_factors,
)
from src.model.heatmaps import calc_3d_wart_blocks

# [Heuristic — non-paper] cap on canonical subsets (not used by the search itself)
MAX_BNB_SUBSETS = 250000
# [P2 Thm. 9.1(2) (thm:bm_filter)] switch for the optional O(1) bone meal pruner; off = leaf-only filtering, Thm. 9.1(1)
BM_PRUNE = True  # prune boxes that can't meet the bone meal cap (Paper 02 Thm 9.1(2)); off leaves it to the leaves
# [P2 Thm. 8.1 (thm:union_clear)] filter over every cleared choice at once; u1box = Stage 1 only, full = Stages 1-3 (modes benchmarked in [P2 Table 5 (tab:bnb_cleared_blocked)])
UNION_FILTER = "u1box"  # the filter over every cleared choice at once: "u1box" (Stage 1 only), "full" (all stages) or "off"
WART_BOUND_FROM = 50_000  # firing orders a search needs before ``WartBound`` is worth its ~0.2 s
UNMET_PARALLEL_FROM = 1_000_000  # firing orders from which a search with no layout meeting the minimum yet uses every core
NET_BOUND_CHUNK = 1024  # position sets whose Net Bone Meal is bounded in one go
# [Heuristic — non-paper] work-sharing, ordering and parallel-start thresholds (speed only, never change the bounds)
PARALLEL_CHUNK = 16  # positions handed to a process at a time (1 for Brute Force, where each is slow)
MOST_ORDERED = 12_000_000  # positions; beyond this they aren't sorted, to save memory
PARALLEL_FROM_WORK = 2_000_000  # roughly positions x firing orders x how dear the model is
# [Heuristic — non-paper] fewest dispensers for which the y+1 options' prefix bounds (not just the one at the root) pay
# for themselves, measured on 4x4 (Light M5 K3: 36 s with them, 57 s without; M6 K2: 136 s against 361 s;
# Kirkwood M5 K3: 60k leaves instead of 66k but 246 s instead of ~200 s, so it takes them from 6).
# Only for searches that still score a leaf at a time, which with the model options is more than 7 dispensers:
# up to 7 every order of a set is scored at once (``score_all_orders_y1``, 4x4 Light M6 K2: 136 s -> 4 s)
Y1_NODE_BOUNDS_FROM = {SOLVER_LIGHT: 5}
Y1_NODE_BOUNDS_FROM_DEFAULT = 6


# [Heuristic — non-paper] relative cost per model, only used to decide when to go parallel
# (Exact with the kernel measured 2026-12-18 at ~90 us a layout in one process; going parallel started paying at ~3 s of single
# process time (4x5 M4 K2: 3.25 s -> 1.59 s, 3x6 M4 K3 1.7 s -> 1.7 s), which weight 100 and PARALLEL_FROM_WORK put at ~2 s)
PARALLEL_WEIGHT = {SOLVER_LIGHT: 1, SOLVER_EXACT: 100}  # any other model is Kirkwood
GPU_PROBE_PATIENCE = 2.0  # seconds a search waits for a GPU that is still being looked for before using the CPU
KIRKWOOD_WEIGHT = 6
# with the native kernel scoring all the orders of a set takes a few hundredths of a second at 8 dispensers on Light
# (a layout at a time, with prefix bounds, was ~20 s a set), so the batched search goes two dispensers further than the
# NumPy code, whose arrays stop fitting in the cache at 7. It needs no firing tree, only the table of orders (9! x 9)
NATIVE_Y1_DISPENSERS = 9


def y1_batch_limit() -> int:
    """The most dispensers whose orders the model-options search scores a set at a time."""
    return max(NATIVE_Y1_DISPENSERS, MAX_Y1_DISPENSERS) if native.available() else MAX_Y1_DISPENSERS


# the same with the model options on, all the orders of a set scored at once (measured about 15 us an order for Light,
# 65 us for Kirkwood at 5 dispensers and 3 cycles on a 5x5)
Y1_BATCH_WEIGHT = {SOLVER_LIGHT: 5, SOLVER_KIRKWOOD: 25}
# and with the native kernel (about 2.5 us an order for Light, 12 us for Kirkwood at 6 dispensers and 3 cycles, one thread)
Y1_NATIVE_WEIGHT = {SOLVER_LIGHT: 1, SOLVER_KIRKWOOD: 5}


def y1_batch_weight(solver_type: str) -> int:
    """Relative cost of an order scored in a batch, for the decision to go parallel."""
    table = Y1_NATIVE_WEIGHT if native.available() else Y1_BATCH_WEIGHT
    return table.get(solver_type, table[SOLVER_KIRKWOOD])
# [Warped v1.2.0 — unpapered] Warped is only scored (Brute Force), cost weight for the parallel decision
WARPED_WEIGHT = 100  # Warped is scored a layout at a time


def cleared_search_factor(num_disps: int, cycles: int, cells: int, free: Optional[int] = None) -> float:
    """How much dearer Branch-and-Bound gets when cleared states are searched too (2+ cycles).

    Every cleared choice of a set of positions is a search of its own, but a bound over all of them at
    once (and then over each) rules most out: nearly all when few dispensers are spread over many
    blocks, hardly any when they're crowded. More cycles tell the bounds more. Fitted to real runs
    (5x5 to 6x6, centre blocked and not, 2 to 5 dispensers, 2 to 4 cycles), never past all 2^N, where N is the
    number whose cleared state is free (Fully Locked dispensers keep theirs)."""
    crowding = num_disps / max(1, cells)
    return min(2.0 ** (num_disps if free is None else free), 1.5 + 0.18 * math.exp(17.0 * crowding) * 0.27 ** (cycles - 2))


def score_to_beat(best: float, keep_ties: bool) -> float:
    """The score a placement must still be able to reach to matter, bounds being pruned 1e-12 under it.

    That's ``best``, or with the layouts tying with it wanted too, the lowest score that counts as a tie."""
    # [P2 Thm. 8.2 (thm:global_opt_ext)] relative-margin cutoff (1 - delta) F_inc for collecting every near-optimal layout; callers prune 1e-12 under it
    return best * (1.0 - OPTIMAL_TOL_EXACT) if keep_ties else best


# Mazurkiewicz-trace reduction of the firing orders (Light only, with the kernel, Branch-and-Bound only): two
# dispensers whose 5x5 windows share no active block commute, in Light with every y+1 option, clearing and
# post-round growth (they read and write different blocks and the hats only see the foliage each block got), so of
# the orders that differ by swaps of neighbouring commuting dispensers only the lexicographically smallest is scored
TRACE_POR = True
BATCH_STATIC_NATIVE = True  # Branch-and-Bound without the model options scores a set's orders at once with the kernel
BATCH_SET_BOUND = True  # Light Branch-and-Bound with the model options: the root 1-box bound of the next sets at once
SET_BOUND_CHUNK = 128  # sets whose bounds are computed together
_permutation_tables: dict = {}
_trace_tables: dict = {}


def _all_permutations(m: int) -> np.ndarray:
    """Every firing order of m positions, in itertools.permutations order, as a (m!, m) table (cached)."""
    if m not in _permutation_tables:
        _permutation_tables.clear()  # the big ones aren't kept side by side
        _permutation_tables[m] = np.array(list(itertools.permutations(range(m))), dtype=np.intp)
    return _permutation_tables[m]


def _trace_orders(depend: np.ndarray, label: np.ndarray, first: Tuple[int, ...]) -> np.ndarray:
    """The firing orders (positions, first slot in ``first``) that are the lexicographically smallest of their
    class under swaps of neighbouring dispensers that don't depend on each other (``depend[i, j]`` False), smaller
    meaning a lower ``label``. An order is that smallest one iff for every dispenser x at slot h and every slot
    j < h holding a larger label than x's, one of the slots j..h-1 holds a dispenser x depends on; so x's slots to the
    left of its last dependency are all that matter, and one level of the prefix tree is a few array operations."""
    m = len(label)
    key = (m, depend.tobytes(), label.tobytes(), first)
    if key in _trace_tables:
        return _trace_tables[key].astype(np.intp)
    cur = np.asarray(first, dtype=np.intp)[:, None]
    for h in range(1, m):
        rows = len(cur)
        used = np.zeros((rows, m), dtype=bool)
        used[np.arange(rows)[:, None], cur] = True
        slots = np.arange(h)[None, :, None]
        last_dep = np.where(depend[cur], slots, -1).max(axis=1)  # (rows, m): last slot x depends on, -1 if none
        # the largest label among the slots after it
        after = np.where(slots > last_dep[:, None, :], label[cur][:, :, None], -1).max(axis=1)
        keep_row, keep_x = np.nonzero(~used & (after < label[None, :]))
        cur = np.concatenate([cur[keep_row], keep_x[:, None]], axis=1)
    if len(_trace_tables) >= 256:
        _trace_tables.clear()
    _trace_tables[key] = cur.astype(np.int8)
    return cur



def search_processes(solver_type: str, positions: int, num_disps: int, warped: bool = False,
                     y1_batched: bool = False) -> int:
    """How many processes Branch-and-Bound uses: more than one only for searches that take a while.

    ``warped`` is for a search that scores a layout at a time with the outputs' maths, ``y1_batched`` for one that
    scores all the orders of a set at once with the model options."""
    # [Heuristic — non-paper] go parallel only past a work estimate (positions x orders x model cost)
    if y1_batched:
        weight = y1_batch_weight(solver_type)
    else:
        weight = WARPED_WEIGHT if warped else PARALLEL_WEIGHT.get(solver_type, KIRKWOOD_WEIGHT)
    work = positions * min(math.factorial(num_disps), 40320 if y1_batched else 5040) * weight
    return min(os.cpu_count() or 1, SLOTS) if work >= PARALLEL_FROM_WORK else 1


def _build_symmetry_maps(length: int, width: int) -> List[List[int]]:
    """Build D4 (square) or D2 (rectangular) cell-index symmetry maps."""
    n = length * width
    # [P2 Thm. 7.1 (thm:sym_blocked)] G_sym: D4 (8 maps) for L = W, D2 (4 maps) for L != W; row-major idx(r, c) = r*W + c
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
    # [P2 Thm. 7.1 (thm:sym_blocked), part 2] |Fix(tau)|: the M-subsets that are unions of whole cycles of tau, [z^M] prod (1 + z^|cycle|)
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
    # [P2 Thm. 7.1 (thm:sym_blocked), part 2] Burnside count of T_can; a set is fixed iff its complement is, so counting size min(m, n - m) gives the same number
    target = min(m, n - m)
    if target == 0:
        return 1

    # Cycle counts (c1, c2, c4) for each symmetry element in D2 (or D4 when square).
    # [P2 Thm. 7.1 (thm:sym_blocked), part 2] cycle counts (c1, c2, c4) of each map of G_sym (identity, two flips, 180 rotation; diagonal flips and 90/270 rotations when square)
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
    # [P2 Thm. 7.1 (thm:sym_blocked), part 2] Burnside: |T_can| = (1/|G|) sum over tau of |Fix(tau)|
    return total_fixed // len(cycle_structs)


def _iter_canonical(n: int, m: int, smap: List[List[int]]) -> Iterator[Tuple[int, ...]]:
    """Lazily yield the M-element subsets of ``range(n)`` that are lexicographically first under ``smap``."""
    if n <= 0 or m <= 0 or m > n:
        return
    # [P2 Thm. 7.1 (thm:sym_blocked), part 2] T_can: keep T only if sort(tau(T)) >=_lex sort(T) for every tau in the group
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
    # [P2 Thm. 7.1 (thm:sym_blocked), part 2] canonical M-subsets under D4/D2, no blocked blocks
    yield from _iter_canonical(length * width, m, _build_symmetry_maps(length, width))


def _index_combinations(k: int, r: int) -> np.ndarray:
    """Every way of choosing ``r`` of ``range(k)``, one per row, in lexicographic order."""
    # [Heuristic — non-paper] numpy helper listing the r-subsets of range(k) (speed only)
    rows = np.zeros((1, 0), dtype=np.int16)
    for depth in range(r):
        last = rows[:, -1].astype(np.int64) if depth else np.full(1, -1)
        counts = np.maximum(k - (r - depth) - last, 0)
        ends = np.cumsum(counts)
        values = np.arange(ends[-1]) - np.repeat(ends - counts, counts) + np.repeat(last + 1, counts)
        rows = np.column_stack((np.repeat(rows, counts, axis=0), values.astype(np.int16)))
    return rows


def _canonical_filter(smap: np.ndarray) -> Callable[[np.ndarray], np.ndarray]:
    """A function giving, for sorted sets (rows of an int array), whether each is lexicographically first under ``smap``
    ((symmetries, cells), the identity first): the test ``_canonical_array`` applies, on its own."""
    n = smap.shape[1]
    # [P2 Thm. 7.1 (thm:sym_blocked), part 2] the same T_can as _iter_canonical, vectorised: kept iff no image is lexicographically smaller (a bigger bit number)
    # A set as a number, block 0 the highest bit: of two sets, the lexicographically first is bigger
    bit = n - 1 - np.arange(n)
    words = (n + 63) // 64  # one 64-bit word per 64 blocks, so grids over 128 blocks do not collide
    word_of = bit // 64
    one = np.uint64(1) << (bit % 64).astype(np.uint64)
    key = np.zeros((n, words), dtype=np.uint64)
    key[np.arange(n), word_of] = one

    def _bigger(a: np.ndarray, b: np.ndarray) -> np.ndarray:
        """Rows of ``a`` lexicographically bigger than ``b`` (highest word first)."""
        out = np.zeros(len(a), dtype=bool)
        tie = np.ones(len(a), dtype=bool)
        for w in range(words - 1, -1, -1):
            out |= tie & (a[:, w] > b[:, w])
            tie &= a[:, w] == b[:, w]
        return out

    def canonical(sets: np.ndarray) -> np.ndarray:
        own = np.bitwise_or.reduce(key[sets], axis=1)
        keep = np.ones(len(sets), dtype=bool)
        for sym in smap[1:]:
            keep &= ~_bigger(np.bitwise_or.reduce(key[sym[sets]], axis=1), own)
        return keep

    return canonical


def _canonical_array(smap: np.ndarray, m: int, stop: Optional[Callable[[], bool]] = None):
    """``_iter_canonical`` as one array in the same order, many times faster (None if stopped).

    ``smap`` is (symmetries, cells), the identity first."""
    n = smap.shape[1]
    lowest = smap.min(axis=0)  # the lowest block each can be mirrored or rotated onto
    canonical = _canonical_filter(smap)
    found, tails = [np.zeros((0, m), dtype=np.int32)], {}

    def keep_canonical(sets: np.ndarray) -> None:
        found.append(sets[canonical(sets)])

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
            for lo in range(0, len(picks), CANONICAL_CHUNK):  # in slices, so a cancel is heard between them
                if lo and stop is not None and stop():
                    return None
                part = picks[lo:lo + CANONICAL_CHUNK]
                sets = np.empty((len(part), m), dtype=np.int32)
                sets[:, 0], sets[:, 1], sets[:, 2:] = first, rest[j], later[part]
                keep_canonical(sets)
    return np.concatenate(found)


CANONICAL_CHUNK = 200_000  # position sets filtered per numpy call while listing the canonical ones

# Partial-layout (prefix) Branch-and-Bound: the first M - r dispensers of a set (in cell order) are bounded for every way of
# adding the other r, and a prefix that can't beat the incumbent never has its sets listed (docs/profiling/partial_layout_bnb_*)
PREFIX_MIN_SETS = 20_000  # canonical sets a search needs before prefix Branch-and-Bound is used (measured: wins from ~25k sets, ties at 7k; the note said 100k)
FORCE_PARTIAL_BNB: Optional[bool] = None  # True / False: use it / don't, whatever the size (tests and benchmarks)
PREFIX_CHUNK = 1024  # prefixes bounded in one call of the kernel
PREFIX_DEAL = 64  # prefixes dealt to a process at a time
PREFIX_CHILDREN = 150_000  # sets listed and checked for symmetry per numpy call
PREFIX_SLICE = 2048  # sets whose bounds are checked against the incumbent together before they are searched
PREFIX_STATS: dict = {}  # what the last prefix search did (prefixes, how many pruned, sets listed, seconds bounding): diagnostics


def _prefix_candidates(prefixes: np.ndarray, lowest: np.ndarray) -> np.ndarray:
    """(prefixes, cells) bool: the cells that can follow each prefix in a canonical set. After the prefix's last cell,
    and (orbit floor, Paper theory note Thm. 1(2)) none that a symmetry could move below its first cell."""
    cells = np.arange(len(lowest))
    return (cells[None, :] > prefixes[:, -1:]) & (lowest[None, :] >= prefixes[:, :1])


def _comb_count(n: np.ndarray, r: int) -> np.ndarray:
    out = np.ones(len(n), dtype=np.int64)
    for i in range(r):
        out = out * np.maximum(n.astype(np.int64) - i, 0) // (i + 1)
    return out


def canonical_prefixes(smap: np.ndarray, m: int, r: int,
                       stop: Optional[Callable[[], bool]] = None) -> Optional[Tuple[np.ndarray, np.ndarray]]:
    """The orderly prefixes of the canonical ``m``-sets: every sorted ``k = m - r`` prefix that is lexicographically first in
    its orbit under ``smap`` and has room left for ``r`` more cells (``avail(d_1, d_k) >= r``), with the number of
    ways to extend each (before the symmetry check on the whole set). None if stopped.

    A canonical set's first ``k`` cells always form such a prefix (lex-minimal prefix: an image of the prefix that sorts lower
    would make an image of the whole set sort lower; the last ``r`` cells all lie above ``d_k`` and have no image under
    ``d_1``), so the sets they extend, checked as whole sets, are exactly ``_canonical_array(smap, m)``."""
    # [Heuristic — non-paper] orderly prefix generation (partial_layout_bnb.tex Thm. 1); only which sets are listed, never which are searched
    k = m - r
    prefixes = _canonical_array(smap, k, stop)
    if prefixes is None:
        return None
    lowest = smap.min(axis=0)
    ways = np.empty(len(prefixes), dtype=np.int64)
    for lo in range(0, len(prefixes), 20000):
        ways[lo:lo + 20000] = _comb_count(_prefix_candidates(prefixes[lo:lo + 20000], lowest).sum(axis=1), r)
    keep = ways > 0
    return prefixes[keep], ways[keep]


def prefix_children(prefixes: np.ndarray, ways: np.ndarray, smap: np.ndarray, r: int,
                    stop: Optional[Callable[[], bool]] = None) -> Iterator[np.ndarray]:
    """The canonical ``m``-sets (rows) that extend ``prefixes`` by ``r`` cells, a few hundred thousand tried at a time."""
    # [Heuristic — non-paper] orderly generation: append r cells above the prefix, then the usual whole-set symmetry check
    lowest = smap.min(axis=0)
    canonical = _canonical_filter(smap)
    cells = np.arange(smap.shape[1])
    ends = np.cumsum(ways)
    start = 0
    while start < len(prefixes):
        base = ends[start - 1] if start else 0
        stop_at = max(int(np.searchsorted(ends, base + PREFIX_CHILDREN, side="right")), start + 1)
        group = prefixes[start:stop_at]
        start = stop_at
        if stop is not None and stop():
            return
        cand = _prefix_candidates(group, lowest)
        rows = np.arange(len(group))
        sets = group
        for _ in range(r):  # one more cell above the last, from the ones each prefix may take
            rows_i, cols = np.nonzero(cand[rows] & (cells[None, :] > sets[:, -1:]))
            sets = np.column_stack((sets[rows_i], cols.astype(np.int32)))
            rows = rows[rows_i]
        yield sets[canonical(sets)]


def partial_layout_sets(smap: np.ndarray, m: int, r: int) -> np.ndarray:
    """Every canonical ``m``-set reached by extending all orderly ``(m - r)``-prefixes, no bound: a check that the prefixes
    lose nothing (equal to ``_canonical_array(smap, m)`` as a set of rows)."""
    found = canonical_prefixes(smap, m, r)
    parts = list(prefix_children(found[0], found[1], smap, r))
    return np.concatenate(parts) if parts else np.zeros((0, m), dtype=np.int32)



class _BoundGate:
    """Decides whether a bound is worth computing before scoring a set: it pays while the chance that it rules the
    set out times what scoring the set costs is more than what the bound costs. Both are running averages, and
    a bound that stopped paying is tried again now and then (the incumbent keeps rising)."""
    # [Heuristic — non-paper] only which bounds are computed; every bound used is a sound one, so the answer is unchanged
    ALPHA = 0.1      # weight of the newest result
    WARMUP = 6       # always computed this many times first
    RETRY = 16       # when not worth it, one set in this many tries it anyway

    def __init__(self) -> None:
        self.rate = 1.0   # chance the bound rules a set out
        self.cost = 0.0   # seconds a call takes
        self.seen = 0
        self.skipped = 0
        self.backoff = 1  # the retry interval grows (up to BACKOFF_MAX times) while retries keep finding it not worth it
        self._retrying = False
        self._scoring_cost = 0.0

    BACKOFF_MAX = 64

    def record(self, seconds: float, hit: bool) -> None:
        weight = max(self.ALPHA, 1.0 / (self.seen + 1))
        self.cost += weight * (seconds - self.cost)
        self.rate += weight * (float(hit) - self.rate)
        self.seen += 1
        if self._retrying:
            self._retrying = False
            if self.rate * self._scoring_cost < self.cost:
                self.backoff = min(self.backoff * 2, self.BACKOFF_MAX)
            else:
                self.backoff = 1

    def worth(self, scoring: "_BoundGate") -> bool:
        """Whether to compute the bound for the next set; ``scoring`` holds the cost of scoring a set in ``cost``."""
        if self.seen < self.WARMUP or self.rate * scoring.cost >= self.cost:
            self.backoff = 1
            return True
        self.skipped += 1
        if self.skipped % (self.RETRY * self.backoff) == 0:
            self._retrying = True
            self._scoring_cost = scoring.cost
            return True
        return False


def _spread_order(engine: "_GridEngineBase", smap: np.ndarray, m: int, cycles: int, total: int,
                  stop: Optional[Callable[[], bool]] = None) -> Optional[np.ndarray]:
    """The canonical position sets (``total`` of them, in the engine's cell numbering), those whose
    dispensers can reach the most of the platform first.

    Good layouts are spread out, so the best score rises early and more can be pruned after it.
    None if stopped, or if there are too many to hold at once (they're then searched in grid order).
    """
    # [Heuristic — non-paper] most-reach-first order so the incumbent rises early; the optimum does not depend on the order
    if total > MOST_ORDERED:
        return None
    subsets = _canonical_array(smap, m, stop)
    if subsets is None or not len(subsets):
        return subsets
    parts = []
    for chunk in np.array_split(subsets, len(subsets) // 20000 + 1):
        if stop is not None and stop():
            return None
        parts.append((1.0 - np.prod(1.0 - engine.s_cell[chunk], axis=1) ** cycles).sum(axis=1))
    reach = np.concatenate(parts)
    return subsets[np.argsort(-reach.round(9), kind="stable")]  # ties stay in grid order


def _rows(subsets: np.ndarray) -> Iterator[Tuple[int, ...]]:
    # [Heuristic — non-paper] hand out rows in chunks of 4096 (memory)
    for start in range(0, len(subsets), 4096):
        yield from map(tuple, subsets[start:start + 4096].tolist())


def _blocked_indices(length: int, width: int, blocked_blocks) -> set[int]:
    # [P2 Thm. 7.1 (thm:sym_blocked)] blocked set B as row-major idx(r, c) = r*W + c; blocks off the grid are ignored
    return {
        int(r) * width + int(c)
        for r, c in blocked_blocks
        if 0 <= int(r) < length and 0 <= int(c) < width
    }


def _blocked_symmetry_maps(length: int, width: int, blocked: set[int]) -> List[List[int]]:
    """The rotations/mirrors that map the blocked blocks onto themselves (identity first)."""
    # [P2 Thm. 7.1 (thm:sym_blocked)] G_B = {tau in G_sym : tau(B) = B} (a bijection with tau(B) inside B maps B onto B)
    return [
        sym for sym in _build_symmetry_maps(length, width)
        if all(sym[idx] in blocked for idx in blocked)
    ]


def count_blocked_subsets(length: int, width: int, m: int, blocked_blocks) -> int:
    """Number of symmetry-unique M-element placements on the unblocked cells (Burnside)."""
    blocked = _blocked_indices(length, width, blocked_blocks)
    maps = _blocked_symmetry_maps(length, width, blocked)
    # [P2 Thm. 7.1 (thm:sym_blocked), part 2] Burnside over G_B: fixed M-sets = [z^M] prod over the cycles of tau on Active of (1 + z^|cycle|)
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
    # [P2 Prop. D.1 (prop:compact_engine)] state compacted onto Active, cells numbered in grid order (so idx order is kept)
    active = [idx for idx in range(length * width) if idx not in blocked]
    number = {idx: pos for pos, idx in enumerate(active)}
    return [[number[sym[idx]] for idx in active] for sym in _blocked_symmetry_maps(length, width, blocked)]


def dispenser_range(L: PlayerlessCore) -> Tuple[int, int]:
    """The dispenser counts to search, ``(M_min, M_max)``: just ``num_disps`` unless a range is set."""
    # [P2 Cor. 9.1 (cor:m_range)] M in [M_min, M_max]
    # [Heuristic — non-paper] a reversed range is swapped
    low = L.num_disps if getattr(L, "min_disps", None) is None else int(L.min_disps)
    high = L.num_disps if getattr(L, "max_disps", None) is None else int(L.max_disps)
    return (low, high) if low <= high else (high, low)


def locked_dispensers(L: PlayerlessCore) -> dict:
    """The locked dispensers on the platform: ``{grid index: (lock, cleared)}``."""
    length, width = L.size.length, L.size.width
    # [P2 Cor. 7.1 (cor:pinned)] T_pin: pinned targets on the grid with their lock and cleared state (Fully Locked = unclr/clr, Position Locked = pos)
    found = {}
    for d in L.disp_coords:
        idx = int(d.row) * width + int(d.col)
        if getattr(d, "pin", PIN_FREE) and 0 <= d.row < length and 0 <= d.col < width:
            found[idx] = (int(d.pin), bool(d.cleared == CLEARED))
    return found


def no_clear_indices(L: PlayerlessCore) -> set:
    """[P2 §7.3, Cor. 7.2 (cor:clear_disabled)] Grid indices of the clear-disabled blocks D_noclr (blocked ones don't count)."""
    length, width = L.size.length, L.size.width
    blocked = _blocked_indices(length, width, L.blocked_blocks)
    return _blocked_indices(length, width, getattr(L, "no_clear_blocks", ()) or ()) - blocked


def _lock_groups(locks: dict, search_cleared: bool) -> List[set]:
    """The sets of locked cells a symmetry has to map onto themselves (Paper 02 Cor. 7.1): fully locked
    uncleared, fully locked cleared, and position locked, which also keep their type apart when it isn't searched."""
    # [P2 Cor. 7.1 (cor:pinned)] classes T_pin^unclr, T_pin^clr, T_pin^pos; with cleared states not searched every type is fixed, so each class splits by type, as for a single fixed mask in [P2 Thm. 8.2 (thm:global_opt_ext)]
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
    # [P2 Thm. 7.1 (thm:sym_blocked), part 2] Burnside count under the given maps; with Cor. 7.1 (cor:pinned) they are G_B,pin on Active_free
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
    # [P2 Thm. 7.1 (thm:sym_blocked), part 2] T_can(B): canonical sets of unblocked cells under G_B, enumerated on the compacted Active cells [P2 Prop. D.1 (prop:compact_engine)]
    blocked = _blocked_indices(length, width, blocked_blocks)
    active = [idx for idx in range(length * width) if idx not in blocked]
    for sub in _iter_canonical(len(active), m, _compact_symmetry_maps(length, width, blocked)):
        yield tuple(active[pos] for pos in sub)


def generate_canonical_subsets(length: int, width: int, m: int) -> List[Tuple[int, ...]]:
    """Generate all D4/D2 canonical M-element dispenser subsets on an L x W grid."""
    # [P2 Thm. 7.1 (thm:sym_blocked), part 2] all canonical M-subsets (T_can)
    return list(iter_canonical_subsets(length, width, m))


def _subset_count(L: PlayerlessCore, m: int, search_cleared: bool = True) -> int:
    """How many placements of ``m`` dispensers Branch-and-Bound looks at: the symmetry-unique ones, the
    locked dispensers staying where they are."""
    length, width = L.size.length, L.size.width
    blocked = _blocked_indices(length, width, L.blocked_blocks)
    locks = locked_dispensers(L)
    # [P2 Cor. 7.2(1) (cor:clear_disabled)] blocks that can't be cleared (D_noclr) only matter, and only break symmetry, while cleared is searched
    marks = no_clear_indices(L) if search_cleared else set()
    # [P2 Cor. 7.1 (cor:pinned)] pinned cells stay put: Burnside count of the M_free = M - M_pin free targets on Active_free under G_B,pin
    if locks or marks:
        groups = _lock_groups(locks, search_cleared) + ([marks] if marks else [])
        maps = _locked_symmetry_maps(length, width, blocked, groups)
        free = [idx for idx in range(length * width) if idx not in blocked and idx not in locks]
        number = {idx: pos for pos, idx in enumerate(free)}
        compact = [[number[sym[idx]] for idx in free] for sym in maps]
        return _count_subsets_under(compact, len(free), m - len(locks))
    if blocked:
        return count_blocked_subsets(length, width, m, L.blocked_blocks)
    return count_canonical_subsets(length, width, m)


def count_marked_subsets(length: int, width: int, m: int, blocked_blocks, no_clear_blocks) -> Tuple[int, float]:
    """[P2 Cor. 7.2(1) (cor:clear_disabled)] Brute Force with clear-disabled blocks D_noclr: ``(placements, masks)``,
    the symmetry-unique placements of ``m`` dispensers under G_{B,noclr} and the average number of cleared masks ([Heuristic — non-paper] hypergeometric estimate)."""
    blocked = _blocked_indices(length, width, blocked_blocks)
    marks = _blocked_indices(length, width, no_clear_blocks) - blocked
    maps = _locked_symmetry_maps(length, width, blocked, [marks] if marks else [])
    free = [idx for idx in range(length * width) if idx not in blocked]
    number = {idx: pos for pos, idx in enumerate(free)}
    positions = _count_subsets_under([[number[sym[idx]] for idx in free] for sym in maps], len(free), m)
    # a placement of m on the free cells holds x marked ones with the hypergeometric chance, and has 2^(m - x) masks
    n, k = len(free), len(marks)
    total = math.comb(n, m)
    masks = sum(math.comb(k, x) * math.comb(n - k, m - x) * 2 ** (m - x) for x in range(min(k, m) + 1)) / max(1, total)
    return positions, masks


def uses_3d_y1(L: PlayerlessCore) -> bool:
    """Whether the y+1 wart occlusion or root popping options are on and can change the result (the searches then
    score layouts with the outputs' maths, and Branch-and-Bound bounds them with ``y1_decay_bound``).
    On Warped or with one cycle they change nothing (the menu says so)."""
    on = bool(getattr(L, "wart_occlusion", False) or getattr(L, "root_popping", False))
    return on and not y1_unavailable_reasons(L.nylium_type)


def check_bnb_feasibility(L: PlayerlessCore, brute_force: bool = False) -> Tuple[bool, str]:
    """Check whether Branch-and-Bound (Exact) (or Brute Force) can safely run on ``L``."""
    if L.num_disps < 1:
        return False, "Branch-and-Bound (Exact) requires at least 1 dispenser."
    # [P2 Thm. 8.2 (thm:global_opt_ext)] K >= 1
    if L.cycles < 1:
        return False, "Cycles must be at least 1."
    if L.size.length < 1 or L.size.width < 1:
        return False, "Platform dimensions must be positive."
    blocked = _blocked_indices(L.size.length, L.size.width, L.blocked_blocks)
    n_cells = L.size.length * L.size.width - len(blocked)
    # [P2 Thm. 7.1 (thm:sym_blocked)] N_cell >= M
    if L.num_disps > n_cells:
        return False, "More dispensers than available platform cells."
    locks = locked_dispensers(L)
    low, high = dispenser_range(L)
    # [P2 Cor. 9.1 (cor:m_range)] M_pin <= M_min <= M_max <= N_cell
    if len(locks) > low:
        return False, "More locked dispensers than the fewest dispensers searched."
    if high > n_cells:
        return False, "More dispensers than available platform cells."
    # The y+1 effects (wart occlusion, root popping) and finite post-round growth are searched: see ``y1_decay_bound``
    # [P1 §11.1 (subsec:wart_replacement); P2 Prop. 10.3 (prop:pblock_pop_box)] for the bound and how it follows the model.
    # Finite post-round growth only lowers each layout's score (gamma_c <= 1, P1 Eq. (eq:freal_timed)); P2 §10
    # (after prop:pblock_pop_box) says gamma_c drops into Prop. 10.1 (prop:l2a_box), of which prune_floor is the
    # scalar corollary, so the bounds are scaled by it and the leaves are scored with the outputs' maths.
    canon_count = _subset_count(L, L.num_disps)
    sub_word = "subset" if canon_count == 1 else "subsets"
    return True, f"Feasible ({canon_count:,} canonical {sub_word})."


class _Y1Box:
    """What a box adds for the y+1 options (wart occlusion, root popping), per block, all upper bounds.

    [P2 Prop. 10.3 (prop:pblock_pop_box)] ``wait`` = W_wait^U, the fungi still waiting to grow; ``popped`` = the sum
    of Delta Q^U, what root popping has put back; ``emptied`` = the sum over the cycles of 1 - Q^L at each cycle's
    end, which is what a cleared block grew its fungi from; ``start_ub`` = Q^U at the start of the cycle."""

    __slots__ = ("wait", "popped", "emptied", "start_ub", "grown", "roots", "wgrown", "cycle")

    def __init__(self, n: int):
        self.wait = np.zeros(n)
        self.popped = np.zeros(n)
        self.emptied = np.zeros(n)
        self.start_ub = np.ones(n)
        self.grown = np.zeros(n)
        self.roots = np.zeros(n)  # R^U, the crimson roots standing on each block
        self.wgrown = np.zeros(n)  # the foliage grown, each cycle's weighted by its gamma_c
        self.cycle = 0  # cycle boundaries so far

    def copy(self) -> "_Y1Box":
        out = _Y1Box.__new__(_Y1Box)
        out.wait, out.popped, out.emptied, out.start_ub, out.grown = (
            self.wait.copy(), self.popped.copy(), self.emptied.copy(), self.start_ub.copy(), self.grown.copy())
        out.roots, out.wgrown, out.cycle = self.roots.copy(), self.wgrown.copy(), self.cycle
        return out

    def join(self, other: "_Y1Box") -> None:
        # [P2 Prop. 10.3 (prop:pblock_pop_box)] accumulators merge by max, as in Join
        np.maximum(self.wait, other.wait, out=self.wait)
        np.maximum(self.popped, other.popped, out=self.popped)
        np.maximum(self.emptied, other.emptied, out=self.emptied)
        np.maximum(self.start_ub, other.start_ub, out=self.start_ub)
        np.maximum(self.grown, other.grown, out=self.grown)
        np.maximum(self.roots, other.roots, out=self.roots)
        np.maximum(self.wgrown, other.wgrown, out=self.wgrown)


# [P2 Eq. 6-7 (eq:box_qlb, eq:box_qub)] interval box B = ([Q^L, Q^U], [P^L, P^U]); [a^L, a^U] = unjammed survival intervals [P2 Prop. 10.2 (prop:jam_box)];
# bm_lb = B_raw^L [P2 Thm. 9.1(2) (thm:bm_filter)]; c_int = C_int^U(d), interior-only compost accumulator [P2 Prop. 10.1 (prop:l2a_box), Prop. 10.2 (prop:jam_box)]
class _BoxState:
    """Interval bounds [Q_lb, Q_ub] and [P_lb, P_ub] for Kirkwood-IBP.

    ``a_lb`` and ``a_ub`` bound, for each dispenser, the chance it isn't jammed (only cleared ones change)."""

    __slots__ = ("q_lb", "q_ub", "p_lb", "p_ub", "a_lb", "a_ub", "is_exact", "bm_lb", "c_int", "y1")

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
        # [P2 Prop. 10.2 (prop:jam_box)] survival intervals start at [1, 1] (a_d at cycle 0 is 1)
        self.a_lb = np.ones(len(p_lb)) if a_lb is None else a_lb
        self.a_ub = self.a_lb.copy() if a_ub is None else a_ub
        self.bm_lb = bm_lb  # lower bound on the bone meal fired so far (Paper 02 Thm 9.1(2))
        # [P2 Prop. 10.2 (prop:jam_box)] C_int^U(d) starts at 0
        self.c_int = np.zeros(len(p_lb)) if c_int is None else c_int  # upper bound on foliage cleared off interior cleared blocks
        # [P2 Prop. 10.3 (prop:pblock_pop_box)] the y+1 options' accumulators, see ``_Y1Box`` (None until a cycle ends)
        self.y1: Optional[_Y1Box] = None

    # [Heuristic — non-paper] is_exact marks a zero-width (point) box, so the cheaper point update can be used
    def copy(self) -> "_BoxState":
        if self.is_exact:
            ql = self.q_lb.copy()
            pl = self.p_lb.copy()
            al = self.a_lb.copy()
            out = _BoxState(ql, ql.copy(), pl, pl.copy(), True, al, al.copy(), self.bm_lb, self.c_int.copy())
        else:
            out = _BoxState(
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
        out.y1 = None if self.y1 is None else self.y1.copy()
        return out


# [P2 Prop. A.1 (prop:light_box)] Light interval box ([Q^L, Q^U], [a^L, a^U], B_raw^L, C_int^U) for Light-IBP
class _LightBoxState:
    """Interval bounds [Q_lb, Q_ub] for Light-IBP, and [a_lb, a_ub] for the dispensers not jammed."""

    __slots__ = ("q_lb", "q_ub", "a_lb", "a_ub", "is_exact", "bm_lb", "c_int", "y1")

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
        self.y1: Optional[_Y1Box] = None

    def copy(self) -> "_LightBoxState":
        if self.is_exact:
            ql, al = self.q_lb.copy(), self.a_lb.copy()
            out = _LightBoxState(ql, ql.copy(), True, al, al.copy(), bm_lb=self.bm_lb, c_int=self.c_int.copy())
        else:
            out = _LightBoxState(self.q_lb.copy(), self.q_ub.copy(), False, self.a_lb.copy(), self.a_ub.copy(),
                                 bm_lb=self.bm_lb, c_int=self.c_int.copy())
        out.y1 = None if self.y1 is None else self.y1.copy()
        return out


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
    # [P2 Eq. 5 (eq:kappa), Prop. D.1 (prop:compact_engine), part 2] kappa = clip(P_e(x) P_d(x) P_e(t_d) / (Q(x) Q(t_e) Q(t_d)), lo, hi); zero-floor (kappa_raw = 0, so kappa = lo) when a marginal is <= 1e-15
    denom = qx * (qte * qtd)
    pos_d = denom > 1e-15
    safe_denom = np.where(pos_d, denom, 1.0)
    raw = (qxe * qxd * qed) / safe_denom
    kap = np.where(pos_d, raw, 0.0)
    # [P2 Eq. 5 (eq:kappa)] Frechet floor lo = max(0, P_e(x)+P_d(x)-Q(x), P_e(x)+P_e(t_d)-Q(t_e), P_d(x)+P_e(t_d)-Q(t_d))
    lo = np.maximum(
        0.0,
        np.maximum(
            qxe + qxd - qx,
            np.maximum(qxe + qed - qte, qxd + qed - qtd),
        ),
    )
    # [P2 Eq. 5 (eq:kappa)] Frechet ceiling hi = min(P_e(x), P_d(x), P_e(t_d))
    hi = np.minimum(qxe, np.minimum(qxd, qed))
    # [P2 Eq. 4 (eq:kirk_Pe)] g = P_e(x) - alpha * kappa, alpha = 1 - m_d({x, t_e})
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

    g is non-decreasing in qxe (its slope is in [1 - alpha, 1], Paper 02 Prop. B.2), so the largest
    value is at qxe_u and the smallest at qxe_l, with the other arguments at their worst ends."""
    # [P2 Prop. B.2 (lem:pe_bounds)] max of g at (q_xd^L, q_ed^L, q_x^U, q_te^U, q_td^U) with q_xe^U; min at the opposite corner with q_xe^L (g is non-decreasing in q_xe)
    hi_b = _eval_g_vec(alpha, qxe_u, qxd_l, qed_l, qx_u, qte_u, qtd_u)
    lo_b = _eval_g_vec(alpha, qxe_l, qxd_u, qed_u, qx_l, qte_l, qtd_l)
    denom_l = qx_l * (qte_l * qtd_l)
    denom_u = qx_u * (qte_u * qtd_u)
    # [P2 Prop. D.1 (prop:compact_engine), part 2] two-branch straddle guard: a denominator box straddling 1e-15 takes the envelope of the kappa_raw = 0 branch and the ratio branch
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
    # [P2 Prop. B.1 (lem:inv), Lem. C.1 (lem:box_valid)] P >= 0 and non-increasing, so P'^U <= P^U and the box stays ordered
    lo_b = np.maximum(0.0, lo_b)
    hi_b = np.minimum(qxe_u, hi_b)
    return np.minimum(lo_b, hi_b), hi_b


# [P2 Sec. 4 (sec:bound)] shared Stage 0-3 cascade: 1-Box -> Subset-DP -> Pair-Split, each sound by [P2 Prop. B.3 (lem:subset_dp)]
class _GridEngineBase:
    """Shared geometry and multi-stage BnB upper-bound scaffolding.

    Cells are numbered over the active blocks only (the platform less its blocked blocks), in grid
    order: ``cells[i]`` is the grid index (row * width + col) of cell ``i``."""

    has_pair_state: bool = False
    # (beta_eff, eta_col / (133/13), min_net_bm) when the O(1) Net BM pruner is on
    bm_prune: Optional[Tuple[float, float, float]] = None
    # (wart occlusion, root popping) when the search has the y+1 options on: the boxes then follow the fungi grown
    # between cycles (``cycle_boundary``) and the bound counts the foliage they grew (``y1_fungi_ub``)
    y1_options: Optional[Tuple[bool, bool]] = None
    # gamma_c per cycle with finite post-round growth (the y+1 bounds weight each cycle's foliage by it), else None
    y1_gamma: Optional[np.ndarray] = None
    # Frechet floor P_d(y) >= Q(y) + Q(t_d) - 1 of the firing pairs, used to let Q^U fall within a cycle in ``y1_decay_blocks``
    y1_frechet: bool = True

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
        # [P1 Eq. 1 (eq:p)] 5x5 window, p = (3-|dr|)(3-|dc|)/81 inside it and 0 outside; blocked blocks are left out of the grid [P1 Eq. 14 (eq:p_blocked)]
        in_win = (dr <= 2) & (dc <= 2)
        p_cell = np.where(in_win, ((3 - dr) * (3 - dc)) / 81.0, 0.0)
        # Chebyshev distance between blocks: the ring a fungus's hat puts on another block (0 = itself)
        self.ring = np.maximum(dr, dc)

        self.p_cell = p_cell
        # s_d(x) = 1 - (1 - p_d(x))^9, nine draws per firing [Foundations Table 1, P2 Sec. 1]
        self.s_cell = np.where(in_win, 1.0 - (1.0 - p_cell) ** 9, 0.0)
        # [P1 Eq. 1 (eq:p)] p at the target = 9/81 = 1/9
        self.p_diag = 1.0 / 9.0  # 9/81
        # s_0 = 1 - (8/9)^9, the chance a firing hits its own target [P1 Prop. 7 (prop:single_clr)]
        self.s_diag = float(1.0 - (1.0 - self.p_diag) ** 9)

        self.win_cells = [np.flatnonzero(in_win[d]) for d in range(self.n)]
        self.s_win = [self.s_cell[d, self.win_cells[d]] for d in range(self.n)]
        self.win_centre_pos = [int(np.searchsorted(self.win_cells[d], d)) for d in range(self.n)]
        self.all_cells = np.arange(self.n, dtype=np.intp)
        # for each block, the chance a cleared dispenser there is jammed by what's on it after a cycle
        # [P2 Prop. 10.2 (prop:jam_box)] lambda_d = gamma(t_d)/9: chance a cleared dispenser's block is jammed by a stem (gamma = 0.4 on the border, 0 inside, [P1 Eq. 24 (eq:freal)])
        self.cleared_growth = np.array(
            [cleared_growth_chance(int(r), int(c), length, width) for r, c in zip(rows, cols)])

    def _totals(self, q, order, cleared_cells, unjammed, items, bm, return_compost, return_grid=False):
        """(fungi, bone meal[, foliage for composting][, des_fungi_grid]) from what's empty at the end."""
        # [P1 Eq. 13 (eq:final)] F = (1/9) sum over blocks of (1 - Q_N); standing foliage = 1 - Q_N
        occupancy = 1.0 - q
        total = float(np.sum(occupancy))
        fungi = total / 9.0
        des_grid = None
        if return_grid:
            fungi_vec = occupancy / 9.0
        for d, td in enumerate(order):
            if td in cleared_cells:  # counts everything it had, not what's left standing
                # [P1 Eq. 21 (eq:conservation)] G_tot of a cleared block = foliage cleared each cycle + final standing (a - Q_N)
                had = items[d] + max(0.0, unjammed[d] - float(q[td]))
                total += had - float(occupancy[td])
                # [P1 Eq. 24 (eq:freal), P2 Prop. 10.2(3) (prop:jam_box)] a cleared block grows lambda_d of what it had, replacing its standing (1 - Q_N)/9
                grown_here = had * self.cleared_growth[td]
                fungi += grown_here - float(occupancy[td]) / 9.0
                if return_grid:
                    fungi_vec[td] = grown_here
        fungi = float(fungi)
        if return_grid:
            des_grid = np.zeros((self.length, self.width), dtype=np.float64)
            des_grid.reshape(-1)[self.cells] = fungi_vec
        # [P1 Eq. 22 (eq:compost)] compost foliage C_comp = G_tot - F_real (theta = 1); bm = B_raw [P1 Eq. 13 (eq:final), P2 Eq. 13 (eq:bm_feas)]
        if return_compost and return_grid:
            return fungi, bm, float(total) - fungi, des_grid
        if return_compost:
            return fungi, bm, float(total) - fungi
        if return_grid:
            return fungi, bm, des_grid
        return fungi, bm

    @staticmethod
    def eval_box_fungi(st: Any) -> float:
        # [P2 Sec. 4 (sec:bound)] U(B) = (1/9) sum over Active of (1 - Q^L)
        return float(np.sum(1.0 - st.q_lb)) / 9.0

    def fungi_ub(self, q_lb: np.ndarray, a_lb: np.ndarray, s_order: List[int], m: int, clear: Any) -> float:
        """Fungi bound from the lower bounds on what's empty (Paper 02 Prop. 10.2(3)).

        A cleared dispenser's block grew ``(1 - lam)(1 - a) + lam (1 - q)`` fungi over the harvest,
        a is the chance it was never jammed and q the chance it's empty at the end. Both only fall
        as the bounds on them do, so the lower bounds give an upper bound. With ``union`` each
        dispenser may be either, so the larger of the two counts."""
        # [P2 Sec. 4 (sec:bound)] U(B) = (1/9) sum (1 - Q^L); cleared blocks follow [P2 Prop. 10.2(3) (prop:jam_box)] below
        total = float(np.sum(1.0 - q_lb)) / 9.0
        if clear is None:
            return total
        cleared, union = clear
        if not union and not cleared:
            return total
        for k in range(m):
            t = s_order[k]
            # [P2 Thm. 8.1 (thm:union_clear), Prop. 10.2 (prop:jam_box), part 2] inflated = the dispenser may or may not be cleared (T_var under union_clear)
            inflated = union is True or (bool(union) and t in union)
            if inflated or t in cleared:
                lam = float(self.cleared_growth[t])
                plain = (1.0 - float(q_lb[t])) / 9.0
                # [P2 Prop. 10.2(3) (prop:jam_box)] fungi of a cleared block (1 - lam_fin)(1 - a) + lam_fin (1 - Q^L), with lam_fin = lam (gamma_fin = gamma)
                grown = (1.0 - lam) * (1.0 - float(a_lb[k])) + lam * (1.0 - float(q_lb[t]))
                # [P2 Prop. 10.2(3) (prop:jam_box)] under union_clear take the max against the uncleared (1 - Q^L)/9; swap the plain term for the cleared one
                total += (max(plain, grown) if inflated else grown) - plain
        return total

    # [P2 Prop. 10.2 (prop:jam_box)] telescoped upper bound on C_comp (compost) from the box state
    def compost_ub(self, st: Any, s_order: List[int], m: int, clear: Any) -> float:
        """Upper bound on the foliage left for composting (Paper 02 Prop. 10.2(3)), the same way ``fungi_ub``
        bounds the fungi: 8/9 of what's on the blocks, but a cleared dispenser's block counts all it ever had
        (less what was grown), and ``union`` takes the larger of the two."""
        q_lb = st.q_lb
        # [P2 Eq. 13-14 (eq:bm_feas, eq:bm_pred)] C_comp = 8 F_stand = (8/9) sum (1 - Q^L) without clearing; cleared blocks follow [P2 Prop. 10.2 (prop:jam_box)] below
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
                # [P2 Prop. 10.2(3) (prop:jam_box)] C_comp of a jammable cleared block: phi/lam (1 - a) + phi_fin (a - Q^L), phi = 1 - lam (theta = 1, [P1 Eq. 22 (eq:compost)])
                if lam > 0.0:  # telescoped: everything it ever had, less what grew
                    a = float(st.a_lb[k])
                    grown = (1.0 - lam) * ((1.0 - a) / lam + (a - float(q_lb[t])))
                else:
                    # [P2 Prop. 10.1 (prop:l2a_box), Prop. 10.2 (prop:jam_box)] lam = 0: foliage cleared before each clear (c_int, phi = 1) + final standing (phi_fin = 1)
                    grown = float(st.c_int[k]) + (1.0 - float(q_lb[t]))
                total += (max(plain, grown) if inflated else grown) - plain
        return total

    def bm_infeasible(self, st: Any, s_order: List[int], m: int, clear: Any, fungi_ub: float) -> bool:
        """[P2 Thm. 9.1(2) (thm:bm_filter), Prop. 10.2(3) (prop:jam_box)] Whether no completion of this box can meet the per-harvest Net Bone Meal buffer.

        Since 3D overlapping wart blocks never exceed ``AVG_WARTS * eta_blast * F``,
        ``max(0, beta_eff) * F^U - (B_raw^L - eta_col/(133/13) * C_comp^U)`` is a sound upper
        bound on Net Bone Meal in both linear and exact 3D heatmap modes."""
        beta_eff, eta_per_foliage, min_net_bm = self.bm_prune
        bm_prod_lb = st.bm_lb - eta_per_foliage * self.compost_ub(st, s_order, m, clear)
        net_ub = max(0.0, beta_eff) * fungi_ub - bm_prod_lb
        return net_ub < min_net_bm - 1e-12

    def net_bm_ub(self, sets: np.ndarray, cycles: int, wart: bool, pop: bool, may_clear: bool,
                  income: Callable[[np.ndarray], np.ndarray], eta_per_foliage: float,
                  fungi_ub: Optional[np.ndarray] = None, least_gamma: float = 1.0) -> np.ndarray:
        """Upper bound on the Net Bone Meal of every firing order (and cleared choice, with ``may_clear``) of each set in
        ``sets`` (sets, m), for all three Crimson models, any post-round growth and both wart block estimates.

        With G the foliage a harvest puts down and F <= G/9 the fungi, G - F is composted, so
        net <= income(F) + eta G - B_raw, where ``income(F)`` is the most any number of fungi up to F gives on its own
        (``WartBound.most_income``). ``fungi_ub`` is a tighter bound on F if there is one, each foliage then being
        worth at least ``least_gamma`` / 9 of a fungus in it.

        G from above: a block can't be covered more often than if every dispenser fired every time, plus what hats pop
        off it; nor by more than sum_d s_d(x) u_d in a cycle, where u_d is the most dispenser d's block can be empty.
        B_raw from below: one firing leaves at least (1 - s_d(x)) of what was empty, whatever the model, so dispenser d
        fires with at least the product of that over the firings before it (less the wart blocks that may land on it).
        The order with the least of it is found over all subsets of the dispensers."""
        # [Heuristic — non-paper] set-level form of the bone meal filter [P2 Thm. 9.1(2) (thm:bm_filter)]
        count, m = sets.shape
        s = self.s_cell[sets]  # (sets, m, blocks)
        at = np.arange(count)[:, None]
        near = ((self.ring == 1) | (self.ring == 2)) * float(WART_Y1_LOW_PROB)
        walls = (self.ring == 2) * float(WART_Y1_RING2_PROB)
        missed = np.prod(1.0 - s, axis=1)  # no dispenser covers the block in a cycle where all of them fire
        own = s[at, np.arange(m)[None, :], sets]  # s_d(t_d)
        u = np.ones((count, m))
        reach = np.zeros_like(missed)  # what the firings of the cycles so far can put on each block
        placed = np.zeros_like(missed)
        popped = np.zeros_like(missed)
        clear_sky = [np.ones((count, m))]  # per cycle: the least chance no wart block has landed on each dispenser
        for c in range(1, cycles + 1):
            reach += np.minimum(1.0, np.einsum("ij,ijk->ik", u, s))
            placed = np.minimum(reach, 1.0 - missed ** c + popped)
            if may_clear:  # a cleared block is emptied every cycle
                placed[at, sets] = reach[at, sets]
            if c == cycles:
                break
            u = u * (1.0 - own)
            grown = placed * CRMS_FUNG_CHANCE  # the most fungi that can have grown on each block by now
            if pop:
                rise = np.minimum(1.0, (FUNG_GROWTH_CHANCE * grown) @ near.T) * CRMS_ROOTS_CHANCE * np.minimum(1.0, placed)
                popped += rise
                u = np.minimum(1.0, u + rise[at, sets])
            if may_clear:
                u = np.ones((count, m))
            clear_sky.append(np.maximum(0.0, 1.0 - (grown @ walls.T)[at, sets]) if wart else clear_sky[0])

        keeps = 1.0 - self.s_cell[sets[:, :, None], sets[:, None, :]]  # [f, d]: what f's firing leaves of d's block
        every = np.prod(keeps, axis=1)  # and what a whole cycle leaves
        fires = sum(sky * every ** c for c, sky in enumerate(clear_sky))
        if m <= 10:
            least = {0: np.zeros(count)}
            before = {0: np.ones((count, m))}
            for done in range(1, 1 << m):
                last = [d for d in range(m) if done >> d & 1]
                least[done] = np.min([least[done ^ (1 << d)] + fires[:, d] * before[done ^ (1 << d)][:, d] for d in last], axis=0)
                before[done] = before[done ^ (1 << last[0])] * keeps[:, last[0], :]
            bone_meal = least[(1 << m) - 1]
        else:
            bone_meal = (fires * every).sum(axis=1)
        foliage = placed.sum(axis=1)
        fungi = foliage * CRMS_FUNG_CHANCE
        if fungi_ub is not None:
            fungi = np.minimum(fungi, fungi_ub)
            foliage = np.minimum(foliage, fungi_ub / (CRMS_FUNG_CHANCE * least_gamma))
        return income(fungi) + eta_per_foliage * foliage - bone_meal

    def eval_box(self, st: Any, s_order: List[int], m: int, clear: Any = None) -> float:
        """Fungi upper bound of the box, or -inf when it can't meet the bone meal cap either."""
        # [P2 Thm. 9.1(2) (thm:bm_filter)] a box that can't meet the bone meal cap is dropped (-inf)
        fungi = self.y1_fungi_ub(st, s_order, m, clear) if self.y1_options is not None \
            else self.fungi_ub(st.q_lb, st.a_lb, s_order, m, clear)
        if self.bm_prune is not None and self.bm_infeasible(st, s_order, m, clear, fungi):
            return -math.inf
        return fungi

    @staticmethod
    def swap_rows(st: Any, i: int, j: int) -> None:
        """Swap the per-dispenser rows of ``st`` for firing positions ``i`` and ``j``."""
        # [P2 Sec. 4 (sec:bound)] dispensers are re-indexed in firing order, so the per-dispenser rows follow the swap
        if i != j:
            st.a_lb[[i, j]] = st.a_lb[[j, i]]
            st.a_ub[[i, j]] = st.a_ub[[j, i]]
            st.c_int[[i, j]] = st.c_int[[j, i]]

    def _y1_masks(self, s_order: List[int], m: int, clear: Any):
        """(cells, lam, may_clear, for_sure) of the dispensers: per dispenser, then per block whether it may be
        cleared and whether it is for sure (``union`` makes the others "may")."""
        cells = np.asarray(s_order[:m], dtype=np.intp)
        cleared, union = clear if clear is not None else (frozenset(), False)
        in_cleared = np.fromiter((c in cleared for c in s_order[:m]), dtype=bool, count=m)
        if union is True:
            inflate = np.ones(m, dtype=bool)
        elif union:
            inflate = np.fromiter((c in union for c in s_order[:m]), dtype=bool, count=m)
        else:
            inflate = np.zeros(m, dtype=bool)
        may_clear = np.zeros(self.n, dtype=bool)
        may_clear[cells[in_cleared | inflate]] = True
        for_sure = np.zeros(self.n, dtype=bool)
        for_sure[cells[in_cleared & ~inflate]] = True
        lam_cell = np.zeros(self.n)
        lam_cell[cells] = self.cleared_growth[cells]
        return cells, lam_cell, may_clear, for_sure

    def _y1_tables(self) -> None:
        """The hat tables of the y+1 options: what a fungus on block z does to block y."""
        if getattr(self, "_y1_key", None) == self.y1_options:
            return
        wart = self.y1_options[0]
        ring = self.ring
        # [P1 §11.1] a hat pops the roots of the 5x5 around it: 11/40 on ring 1 and on ring 2 too, 187/800 there when walls are placed
        self._pop_p = np.where(ring == 1, WART_Y1_LOW_PROB,
                               np.where(ring == 2, WART_Y1_RING2_AIR_PROB if wart else WART_Y1_LOW_PROB, 0.0))
        self._wall_p = np.where(ring == 2, WART_Y1_RING2_PROB, 0.0)
        self._y1_key = self.y1_options

    def cycle_boundary(self, st: Any, s_order: List[int], m: int, clear: Any) -> None:
        """Between two cycles: clear the dispensers, and with the y+1 options let the fungi grown meanwhile
        wall blocks up and pop roots (Paper 02 Prop. 10.3 (prop:pblock_pop_box), see ``y1_decay_blocks``)."""
        if self.y1_options is None:
            self.clear_box(st, s_order, m, clear)
            return
        wart, pop = self.y1_options
        self._y1_tables()
        n = self.n
        cells, lam_cell, may_clear, for_sure = self._y1_masks(s_order, m, clear)
        if st.y1 is None:
            st.y1 = _Y1Box(n)
        y1 = st.y1
        gamma = self.y1_gamma
        end = st.q_lb.copy()  # Q^L at the end of this cycle
        q_ub_pre = st.q_ub.copy()  # and Q^U
        a_lb_cell = np.ones(n)
        a_lb_cell[cells] = st.a_lb
        # the largest each dispenser's block can be empty when it fires, and the foliage each block can grow
        u = y1.start_ub[cells]
        grown = self._y1_grown(y1, cells, u, end)
        y1.grown += grown
        y1.wgrown += (1.0 if gamma is None else gamma[min(y1.cycle, len(gamma) - 1)]) * grown
        # a cleared block grows lam of what was on it: at most a^U - Q^L before the clear, at least a^L - Q^U
        occ_ub = np.maximum(0.0, np.where(may_clear, self._a_ub_at(st, cells) - end, 0.0))
        y1.emptied += occ_ub
        cleared_g = lam_cell * occ_ub
        sure = bool(for_sure.any())  # only a cleared block's growth is sure; the others' may be none
        g_lb = np.where(for_sure, lam_cell * np.maximum(0.0, a_lb_cell - q_ub_pre), 0.0) if sure else None
        roots_mid = np.where(for_sure, 0.0, y1.roots + CRMS_ROOTS_CHANCE * grown)  # R^U, none left on a cleared block
        if clear is not None:
            self.clear_box(st, s_order, m, clear)
        waiting = y1.wait + grown * CRMS_FUNG_CHANCE
        g = FUNG_GROWTH_CHANCE * waiting
        g = np.where(for_sure, cleared_g, np.where(may_clear, np.maximum(g, cleared_g), g))
        y1.wait = np.where(for_sure, 0.0, (1.0 - FUNG_GROWTH_CHANCE) * waiting)
        if pop:
            alpha = 1.0 - np.prod(1.0 - g[:, None] * self._pop_p, axis=0)
            alpha_lb = 1.0 - np.prod(1.0 - g_lb[:, None] * self._pop_p, axis=0) if sure else 0.0
            c_pop = np.where(for_sure, 0.0, CRMS_ROOTS_CHANCE * alpha)
            rise = alpha * np.minimum(roots_mid, CRMS_ROOTS_CHANCE * (1.0 - st.q_lb))
            y1.roots = (1.0 - alpha_lb) * roots_mid
        else:
            c_pop = np.zeros(n)
            rise = np.zeros(n)
            y1.roots = roots_mid
        y1.popped += rise
        sigma = np.prod(1.0 - g[:, None] * self._wall_p, axis=0) if wart else np.ones(n)
        sigma_ub = np.prod(1.0 - g_lb[:, None] * self._wall_p, axis=0) if wart and sure else np.ones(n)
        q_ub_mid = st.q_ub.copy()
        # Q'^U: the chance c a root pops, or the roots left; then the walls that can't be missed
        q_new = sigma_ub * np.minimum(1.0, np.minimum(c_pop + (1.0 - c_pop) * q_ub_mid, q_ub_mid + rise))
        self._y1_pairs(st, cells, c_pop, sigma, q_ub_mid, q_new, sigma_ub)
        st.q_lb = sigma * st.q_lb
        st.q_ub = q_new
        st.a_lb = st.a_lb * sigma[cells]
        st.a_ub = np.where(for_sure[cells], st.a_ub * sigma_ub[cells], st.a_ub)
        y1.start_ub = st.q_ub.copy()
        y1.cycle += 1
        st.is_exact = False

    @staticmethod
    def _a_ub_at(st: Any, cells: np.ndarray) -> np.ndarray:
        """Upper bound on the chance each dispenser's block isn't jammed, per block (1 elsewhere)."""
        out = np.ones(len(st.q_lb))
        out[cells] = np.minimum(1.0, st.a_ub)
        return out

    def _y1_grown(self, y1: "_Y1Box", cells: np.ndarray, u: np.ndarray, end: np.ndarray) -> np.ndarray:
        """Foliage a block can grow in one cycle: what its dispensers can reach, or what it lost (Q^U at the start
        less Q^L at the end), and never more than it can take in firings of blocks as empty as it is."""
        reach = (self.s_cell[cells] * np.minimum(u[:, None], y1.start_ub[None, :])).sum(axis=0)
        return np.minimum(reach, np.maximum(0.0, y1.start_ub - end))

    def _y1_pairs(self, st: Any, cells: np.ndarray, c_pop: np.ndarray, sigma: np.ndarray, q_ub_mid: np.ndarray,
                  q_new: np.ndarray, sigma_ub: np.ndarray) -> None:
        """Light has no pair state to update."""

    def y1_fungi_ub(self, st: Any, s_order: List[int], m: int, clear: Any) -> float:
        """Fungi bound of a box with the y+1 options: a block grew ``1 - Q_N + popped`` foliage, a cleared one
        ``lam`` of what it was emptied of each cycle (``y1_decay_blocks``)."""
        cells, lam_cell, may_clear, for_sure = self._y1_masks(s_order, m, clear)
        y1 = st.y1
        gamma = self.y1_gamma
        g0 = 1.0 if gamma is None else float(gamma[0])
        popped = 0.0 if y1 is None else y1.popped
        plain = g0 * (1.0 - st.q_lb + popped)
        if y1 is not None:
            # or the foliage of each cycle, the last one's from what the box says of its start and end
            g_last = 1.0 if gamma is None else float(gamma[min(y1.cycle, len(gamma) - 1)])
            plain = np.minimum(plain, y1.wgrown + g_last * self._y1_grown(y1, cells, y1.start_ub[cells], st.q_lb))
        plain = CRMS_FUNG_CHANCE * plain
        if not may_clear.any():
            return float(np.sum(plain))
        emptied = (0.0 if y1 is None else y1.emptied) + np.maximum(0.0, self._a_ub_at(st, cells) - st.q_lb)
        cleared_total = lam_cell * emptied
        return float(np.sum(np.where(for_sure, cleared_total,
                                     np.where(may_clear, np.maximum(plain, cleared_total), plain))))

    def clear_box(self, st: Any, s_order: List[int], m: int, clear: Any) -> None:
        """Between two cycles: enclose everything the clearing the dispensers can lead to.

        A fixed set of cleared dispensers is applied exactly (Paper 02 Prop. 8.1 and 10.2(1)); with
        ``union`` the box covers every set of them at once, Theorem 8.1 with no clamping of the lower
        bounds."""
        cleared, union = clear
        cells = np.asarray(s_order[:m], dtype=np.intp)
        # [P2 Prop. 10.2 (prop:jam_box)] lambda_d = gamma(t_d)/9 for each of the first m dispensers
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
        # [P2 Prop. 10.1 (prop:l2a_box), part 3] lambda_d = 0 (interior): pre-clear 1 - Q^L is added to C_int^U(d) before the reset
        interior = (fixed | inflate) & (lam == 0.0)
        if interior.any():  # what's cleared off an interior block, for the compost bound
            st.c_int[interior] += 1.0 - st.q_lb[cells[interior]]
        # [P2 Prop. 8.1 (prop:fixed_clear_box), Prop. 10.2 (prop:jam_box), part 1] the fixed set is cleared exactly first; then T_var is inflated ([P2 Thm. 8.1 (thm:union_clear)], part 3)
        # [P2 Thm. 9.1(2) (thm:bm_filter)] B_raw^L is left unchanged across a clear (nothing here touches bm_lb)
        if fixed.any():
            self._clear_fixed(st, cells, lam, fixed)
        if inflate.any():
            self._clear_union(st, cells, lam, inflate)

    # [P2 Thm. 8.1 (thm:union_clear), Eq. 12 (eq:union_clear)] union clear, partial over the free set T_var when dispensers are locked [P2 Cor. 7.1 (cor:pinned)]
    def _clear_union(self, st: Any, cells: np.ndarray, lam: np.ndarray, inflate: np.ndarray) -> None:
        ks = np.flatnonzero(inflate)
        at = cells[ks]
        # [P2 Prop. 10.2 (prop:jam_box), part 2] a'^L = (1 - lam) a^L + lam Q^L, a'^U = 1, Q'^U = 1 - lam (1 - Q^U), Q^L unchanged; lam = 0 gives Eq. 12 (eq:union_clear)
        st.a_lb[ks] = (1.0 - lam[ks]) * st.a_lb[ks] + lam[ks] * st.q_lb[at]
        st.a_ub[ks] = 1.0
        st.q_ub[at] = 1.0 - lam[ks] * (1.0 - st.q_ub[at])
        st.is_exact = False

    # [P2 Prop. 8.1 (prop:fixed_clear_box), Eq. 11 (eq:clear_point)] fixed-mask clear; jam interval [a^L, a^U] [P2 Prop. 10.2 (prop:jam_box), Eq. 15 (eq:jam_pair_clear)]
    def _clear_fixed(self, st: Any, cells: np.ndarray, lam: np.ndarray, fixed: np.ndarray) -> None:
        ks = np.flatnonzero(fixed)
        at = cells[ks]
        old_ql, old_qu = st.q_lb.copy(), st.q_ub.copy()
        old_al, old_au = st.a_lb.copy(), st.a_ub.copy()
        # [P2 Prop. 10.2 (prop:jam_box), part 1] a' = (1 - lam) a + lam Q on the lower and upper bounds separately (exact, no inflation); Q'(t_d) = a'_d
        st.a_lb[ks] = (1.0 - lam[ks]) * old_al[ks] + lam[ks] * old_ql[at]
        st.a_ub[ks] = (1.0 - lam[ks]) * old_au[ks] + lam[ks] * old_qu[at]
        st.q_lb[at] = st.a_lb[ks]
        st.q_ub[at] = st.a_ub[ks]
        self._clear_fixed_pairs(st, cells, lam, fixed, old_ql, old_qu, old_al, old_au)

    def _clear_fixed_pairs(self, st, cells, lam, fixed, old_ql, old_qu, old_al, old_au) -> None:
        """Light has no pair state to clear."""

    def decay_bound(self, cells: Tuple[int, ...], cycles: int, clear: Any = None) -> float:
        """Fungi upper bound for a placement, valid for every firing order, with the Exact model (and Light).

        Paper 02 Prop. 11.1(2), the target-decay bound. A block's chance of being empty falls by at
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
        # [P2 Prop. D.1(3) (prop:compact_engine) — crimson division bound] product over d' != d via everyone / (1 - s); 1 - s >= (8/9)^9 so never singular, relative error <= gamma_R << 1e-12
        others = everyone[None, :] / keep  # every dispenser's factor but the one's own
        own = np.zeros((m, self.n), dtype=bool)
        own[np.arange(m), cells] = True  # a dispenser's own block is dealt with by the decay factor
        on_target = np.zeros(self.n)
        on_target[cells] = 1.0
        s_hit = np.where(own, 0.0, s)
        q = np.ones(self.n)
        a = np.ones(m)
        for c in range(cycles):
            # [P2 Prop. 11.1 (prop:exact_bounds), part 2] u_d^(c) = 1 if cleared (or under union_clear), else (1 - s_0)^c: an upper bound on Q(t_d)
            u = np.where(fixed, 1.0, (1.0 - self.s_diag) ** c)
            # [P2 Prop. 11.1 (prop:exact_bounds), part 2] q_excl,d(x) = Q^L_c(x) prod over d' != d of (1 - s_d'(x)); c_bar_d = min(1, u_d / q_excl), 1 if q_excl = 0
            q_excl = q[None, :] * others
            # [Heuristic — non-paper] 1e-15 floor stands for q_excl > 0
            positive = q_excl > 1e-15
            ratio = np.where(positive, np.minimum(1.0, u[:, None] / np.where(positive, q_excl, 1.0)), 1.0)
            # [P2 Prop. 11.1 (prop:exact_bounds), part 2] factor (1 - s_0)^I_x on the target cells
            decay = (1.0 - self.s_diag) ** on_target
            # [P2 Prop. 11.1 (prop:exact_bounds), part 2] q_mul = (1-s_0)^I Q^L prod (1 - s_d c_bar_d), q_sub = (1-s_0)^I (Q^L - sum s_d u_d), Q^L_{c+1} = max(q_mul, q_sub)
            q_mul = decay * q * np.prod(1.0 - s_hit * ratio, axis=0)
            q_sub = decay * (q - (s_hit * u[:, None]).sum(axis=0))
            q = np.maximum(q_mul, q_sub)
            # [P2 Cor. 11.1 (cor:udec_jam)] with permanent stem jamming update a' = (1 - lam) a + lam Q^L on F_act, reset Q^L only on fixed-cleared C_fix, and leave union-inflated T_var un-reset
            if c < cycles - 1 and fixed.any():
                ks = np.flatnonzero(fixed)
                a_new = (1.0 - lam[ks]) * a[ks] + lam[ks] * q[cells[ks]]
                exact = ~inflate[ks]  # a block that may or may not be cleared isn't set to the new value
                q[cells[ks[exact]]] = a_new[exact]
                a[ks] = a_new
        # [P2 Prop. 11.1 (prop:exact_bounds), part 2] U_dec = (1/9) sum (1 - Q^L_K); cleared blocks are turned into fungi in fungi_ub
        return self.fungi_ub(q, a, order, m, (cleared, union))

    def y1_decay_bound(self, cells: Tuple[int, ...], cycles: int, clear: Any, wart: bool, pop: bool) -> float:
        """The fungi upper bound of ``y1_decay_blocks``, summed over the blocks."""
        return float(np.sum(self.y1_decay_blocks(cells, cycles, clear, wart, pop)))

    def y1_decay_blocks(self, cells: Tuple[int, ...], cycles: int, clear: Any, wart: bool, pop: bool) -> np.ndarray:
        """Fungi upper bound of each block for a placement with 3D y+1 wart occlusion and / or air-space root
        popping, valid for every firing order and for the Light, Kirkwood and Exact models alike.

        This is Paper 02 Prop. 10.3 (prop:pblock_pop_box), mean-field family (1), bounded on Stemlight's own
        hats (``_MidHarvestCanopies``), so that it dominates the displayed score (the paper bounds the real
        process; the two agree on: ring and wall chances 11/40 pops on ring 1, 187/800 pops and 33/800 walls on
        ring 2 (11/40 pops when walls are off), p_g = 0.4, 1/9 of foliage is a waiting crimson fungus, 87/99 is
        roots, fungi are never popped, roots of a cleared block are gone after its clear, growth happens once per
        cycle boundary after the clear (c = 0..K-2, so waiting fungi of the last cycle never grow), and a wall on a
        cleared block jams it. Where they differ:

        * the model grows ``0.4 W_wait`` per boundary (n_g = 1: ``gamma_unclr = 0.4``, not ``1 - (1 - p_g)^n_g``),
          and the paper's cap ``min(1 - Q_pre^L, W)`` is left out: W <= G/9 and 1 - Q >= (12/99) G because only
          87/99 of what grew can be popped, so it never binds;
        * the model's hats and roots are expectations (roots <= 87/99 (1 - Q) always), so a block is emptied with
          the chance ``c = pop * roots / (1 - Q)`` <= 87/99 alpha^U, the paper's ``Delta Q_MF`` rather than its
          distribution-free ``Delta Q_MC`` (valid too, never smaller);
        * the model's pairs are updated with the bilinear map of ``_kirkwood_canopy_step`` (P' = c_y c_t + ...),
          which is monotone in every argument, so the upper box is that map at the upper ends (the paper's
          ``P^U + Delta Q_y + Delta Q_t`` would need P >= Q_y + Q_t - 1, which Kirkwood's P doesn't keep);
        * foliage grown on a block is ``1 - Q_N + sum Delta Q_pop - walls``, bounded without the wall term (a
          little looser than the paper's G_tot^U accumulator, but it needs no per-firing sums).

        Per cycle boundary, after the clear:

        * a fungus grows on z with chance g(z) = ``0.4 W_wait(z)`` on a block that isn't cleared, ``lam (1 - Q_pre^L)``
          on a cleared one (``Omega_clr^U`` with ``a^U = 1``); ``W_wait' = 0.6 (W_wait + G_cyc / 9)``.
        * its hat walls ring-2 blocks up, ``Q' >= sigma^L Q`` with ``sigma^L = prod (1 - g^U psi)``, and pops roots,
          ``Delta Q <= 87/99 alpha^U (1 - Q_mid^L)``, ``alpha^U = 1 - prod (1 - g^U p_air)``.
        * ``G_cyc`` of a block is at most what its dispensers can reach (``sum_d s_d u_d``) or what it lost in the
          cycle (``Q^U`` at the start less ``Q^L`` at the end).

        Cleared blocks (or each, under ``union``) and the target-decay recursion are those of ``decay_bound``,
        with the bound on a target's emptiness following the roots popped back into it.

        Tightened with the paper's explicit roots bound (checked against the model's recursion, not taken on trust):

        * ``R^U``, the roots on a block, gains 87/99 of what each cycle can grow, is zero on a cleared block after its
          clear and decays by ``1 - alpha^L`` with ``alpha^L`` from the growth a cleared block is sure of
          (``lam (a^L - Q^U)``; an uncleared block may grow none), so the roots popped back are
          ``alpha^U min(R^U, 87/99 (1 - Q^L))`` (the model's ``pop * roots``, which is what ``pop_chance`` removes).
        * ``Q^U`` is scaled by ``sigma^U`` (walls the sure growth puts up), a target keeps ``(1 - s_0)`` of it each cycle
          (a cleared one is ``a^U`` after its clear: ``Q(t) = a``), and a block no dispenser sits on loses at least
          ``s_d(y) (Q(y) + Q(t_d) - 1)`` to each dispenser d (the Frechet floor of the pair P_d(y), which the model's
          pairs keep: checked on every model by the dominance tests, and it follows from the firing step since
          ``alpha <= s_x + s_te`` and ``kappa <= min(P_d(x), P_e(t_d))``).
        * ``a^U``, the chance a cleared block was never jammed, falls by ``(1 - lam)`` clears and ``sigma^U`` walls,
          and bounds how much a cleared block can hold: ``a^U - Q^L`` rather than ``1 - Q^L``.
        * the foliage is also capped by what each cycle can grow, summed over the cycles, the last one included.
        * with finite post-round growth (``y1_gamma``) each cycle's foliage is weighted by its gamma_c, which is why the
          caller no longer needs the scalar ``prune_floor``; a cleared block's fungi keep the static ``lam``."""
        m = len(cells)
        cells = np.asarray(cells, dtype=np.intp)
        order = cells.tolist()
        n = self.n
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
        s = self.s_cell[cells]
        keep = 1.0 - s
        others = np.prod(keep, axis=0)[None, :] / keep
        own = np.zeros((m, n), dtype=bool)
        own[np.arange(m), cells] = True
        on_target = np.zeros(n)
        on_target[cells] = 1.0
        s_hit = np.where(own, 0.0, s)
        decay = (1.0 - self.s_diag) ** on_target
        # per block: a dispenser that may be cleared, one that is for sure, one that isn't a target
        may_clear = np.zeros(n, dtype=bool)
        may_clear[cells[fixed]] = True
        for_sure = np.zeros(n, dtype=bool)
        for_sure[cells[fixed & ~inflate]] = True
        lam_cell = np.zeros(n)
        lam_cell[cells] = lam
        # hats: chance a fungus on z pops the roots of block y, and walls it up
        ring = self.ring
        pop_p = np.where(ring == 1, WART_Y1_LOW_PROB,
                         np.where(ring == 2, WART_Y1_RING2_AIR_PROB if wart else WART_Y1_LOW_PROB, 0.0))
        wall_p = np.where(ring == 2, WART_Y1_RING2_PROB, 0.0)

        ql = np.ones(n)  # lower bound on the chance each block is empty
        qu = np.ones(n)  # upper bound, for how much a dispenser can fire and how much foliage a cycle grows
        wait = np.zeros(n)  # upper bound on the fungi waiting to grow
        popped = np.zeros(n)  # upper bound on the foliage roots popped away over the harvest
        roots = np.zeros(n)  # R^U: upper bound on the crimson roots standing on each block
        a = np.ones(m)  # lower and upper bound on the chance each (cleared) dispenser has never been jammed
        a_ub = np.ones(m)
        emptied = np.zeros(n)  # sum over the cycles of what a cleared block could clear: a^U - Q^L when the cycle ends
        tot_grown = np.zeros(n)  # sum over the cycles of the foliage each block can grow (G_cyc^U), as is and weighted
        tot_weighted = np.zeros(n)
        gamma = self.y1_gamma
        sure_k = fixed & ~inflate
        targets = on_target > 0
        s_target_decay = 1.0 - self.s_diag
        for c in range(cycles):
            # target-decay step of Prop. 11.1(2) (prop:exact_bounds), with u_d the upper bound on Q(t_d) this cycle
            # (a cleared dispenser's block holds what it kept unjammed: Q(t_d) <= a_d^U)
            u = np.where(inflate, 1.0, np.where(sure_k, a_ub, qu[cells]))
            q_excl = ql[None, :] * others
            positive = q_excl > 1e-15
            ratio = np.where(positive, np.minimum(1.0, u[:, None] / np.where(positive, q_excl, 1.0)), 1.0)
            q_mul = decay * ql * np.prod(1.0 - s_hit * ratio, axis=0)
            q_sub = decay * (ql - (s_hit * u[:, None]).sum(axis=0))
            end = np.maximum(q_mul, q_sub)  # Q^L at the end of the cycle
            # what a cleared block can hold of clearable foliage at the end of the cycle: a^U - Q^L
            a_ub_cell = np.ones(n)
            a_ub_cell[cells[sure_k]] = a_ub[sure_k]
            occ_ub = np.maximum(0.0, a_ub_cell - end)
            emptied += occ_ub
            # foliage grown this cycle on each block: what its dispensers can reach, or what it lost
            grown = np.minimum((s * np.minimum(u[:, None], qu[None, :])).sum(axis=0), np.maximum(0.0, qu - end))
            tot_grown += grown
            tot_weighted += (1.0 if gamma is None else gamma[min(c, len(gamma) - 1)]) * grown
            if c == cycles - 1:
                ql = end
                break
            # Q^U at the end of the cycle: a target fires into itself, and the other dispensers take off a block
            # at least s_d(y) (Q(y) + Q(t_d) - 1) (Frechet) while it is that full, all of it for a block no dispenser sits on
            qu_pre = np.where(targets, s_target_decay * qu, qu)
            if self.y1_frechet:
                red = (s_hit * np.maximum(0.0, end[None, :] + end[cells][:, None] - 1.0)).sum(axis=0)
                qu_pre = np.where(targets, qu_pre, np.maximum(end, qu - red))
            # clear between cycles, as in decay_bound
            ql = end.copy()
            a_lb_cell = np.ones(n)
            a_lb_cell[cells[sure_k]] = a[sure_k]
            g_lb = np.where(for_sure, lam_cell * np.maximum(0.0, a_lb_cell - qu_pre), 0.0)
            qu_mid = qu_pre
            if fixed.any():
                ks = np.flatnonzero(fixed)
                a_new = (1.0 - lam[ks]) * a[ks] + lam[ks] * ql[cells[ks]]
                a_ub_new = (1.0 - lam[ks]) * a_ub[ks] + lam[ks] * np.minimum(a_ub[ks], qu_pre[cells[ks]])
                exact = ~inflate[ks]
                ql[cells[ks[exact]]] = a_new[exact]
                a[ks] = a_new
                a_ub[ks] = np.where(inflate[ks], 1.0, a_ub_new)
                qu_mid = qu_pre.copy()
                qu_mid[cells[ks]] = np.where(inflate[ks], 1.0, a_ub_new)
            # fungi grown this cycle
            waiting = wait + grown * CRMS_FUNG_CHANCE
            g = FUNG_GROWTH_CHANCE * waiting
            wait = (1.0 - FUNG_GROWTH_CHANCE) * waiting
            cleared_g = lam_cell * occ_ub
            g = np.where(for_sure, cleared_g, np.where(may_clear, np.maximum(g, cleared_g), g))
            wait = np.where(for_sure, 0.0, wait)
            roots_mid = np.where(for_sure, 0.0, roots + CRMS_ROOTS_CHANCE * grown)
            if pop:
                alpha = 1.0 - np.prod(1.0 - g[:, None] * pop_p, axis=0)
                alpha_lb = 1.0 - np.prod(1.0 - g_lb[:, None] * pop_p, axis=0)
                rise = alpha * np.minimum(roots_mid, CRMS_ROOTS_CHANCE * (1.0 - ql))
                roots = (1.0 - alpha_lb) * roots_mid
            else:
                rise = np.zeros(n)
                roots = roots_mid
            popped += rise
            sigma = np.prod(1.0 - g[:, None] * wall_p, axis=0) if wart else np.ones(n)
            sigma_ub = np.prod(1.0 - g_lb[:, None] * wall_p, axis=0) if wart and for_sure.any() else np.ones(n)
            ql = sigma * ql
            a = a * sigma[cells]
            a_ub = np.where(sure_k, a_ub * sigma_ub[cells], a_ub)
            # what a block can be at the next start: it kept its Q^U, roots may be popped, a wart may land on it
            qu = sigma_ub * np.minimum(1.0, qu_mid + rise)
        plain = CRMS_FUNG_CHANCE * np.minimum((1.0 if gamma is None else gamma[0]) * (1.0 - ql + popped), tot_weighted)
        cleared_total = lam_cell * emptied
        return np.where(for_sure, cleared_total, np.where(may_clear, np.maximum(plain, cleared_total), plain))

    def run_1box_ub(
        self,
        pref_st: Any,
        s_order: List[int],
        m: int,
        h: int,
        cycles: int,
        clear: Any = None,
    ) -> float:
        # [P2 Sec. 4 (sec:bound)] Stage 1 applies for R >= 2 remaining dispensers; otherwise Subset-DP (Stage 2)
        if m - h <= 1:
            return self.run_subset_dp(
                pref_st,
                s_order,
                m,
                h,
                cycles,
                clear=clear,
            )
        # [P2 Prop. B.3 (lem:subset_dp)] the Stage 1 box encloses every completion; U = (1/9) sum (1 - Q^L) of its end state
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
        # [P2 Sec. 4 (sec:bound), Prop. B.3 (lem:subset_dp)] Stage 2: a 2^R subset lattice per cycle; Join = componentwise hull
        r_len = m - h
        st = pref_st.copy()
        n_mask = 1 << r_len
        # [P2 Sec. 4 (sec:bound)] Stage 3: req_u/req_v forbid v before u in every cycle (the Pair-Split constraint)
        bu1 = (1 << (req_u1 - h)) if req_u1 >= h else -1
        bv1 = (1 << (req_v1 - h)) if req_v1 >= h else -1
        bu2 = (1 << (req_u2 - h)) if req_u2 >= h else -1
        bv2 = (1 << (req_v2 - h)) if req_v2 >= h else -1

        for c in range(cycles):
            # [P2 Sec. 4 (sec:bound)] exact Step_1..Step_h of the prefix at cycles >= 2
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
                        # [P2 Prop. B.3 (lem:subset_dp)] step each dispenser out of the subset, Join paths that arrive at the same subset
                        nxt = cur.copy()
                        self.exact_step_box(s_order, m, h + j, nxt)
                        nmask = mask | nj_bit
                        if dp[nmask] is None:
                            dp[nmask] = nxt
                        else:
                            self.join_box(dp[nmask], nxt)
                st = dp[n_mask - 1]
            # [P2 Thm. 8.2 (thm:global_opt_ext)] clear between cycles c = 0..K-2 only: Clear^box ([P2 Prop. 8.1 (prop:fixed_clear_box)]) or union_clear ([P2 Thm. 8.1 (thm:union_clear)])
            if (clear is not None or self.y1_options is not None) and c < cycles - 1:
                self.cycle_boundary(st, s_order, m, clear)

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
        # [P2 Sec. 4 (sec:bound)] cascade Stage 1 -> 2 -> 3, stopping as soon as a stage is below F_inc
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
            # [P2 Thm. 8.2 (thm:global_opt_ext)] prune under F_inc - 1e-12
            # [Heuristic — non-paper] Stages 2-3 only at the root with R <= 4; elsewhere the looser (still sound) Stage 1 bound is returned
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
        # [P2 Sec. 4 (sec:bound)] Stage 3 (Pair-Split) needs R >= 3
        # [Heuristic — non-paper] allow_split also caps it (R <= 4 during the tree search)
        if not allow_split or ub < best_so_far - 1e-12 or r_len <= 2:
            return ub

        # [P2 Sec. 4 (sec:bound), Prop. D.1 (prop:compact_engine), part 4] interfering pairs ranked by s_uv > 0 (s_cell is symmetric, so s_uv = s_vu = the symmetric score)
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

        # [P2 Sec. 4 (sec:bound)] Stage 3: U_(u<v) and U_(v<u) from Subset-DP with v-before-u, then u-before-v, forbidden; the bound is their max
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
        # [Heuristic — non-paper] early exit: the max of the two runs is already at least the incumbent, so the node can't be pruned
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

        # [P2 Sec. 4 (sec:bound)] at the root (h = 0, R >= 4) the top two pairs are split: up to 4 runs
        _, u1p, v1p = pe[1]
        b2 = 0.0
        # u0 before v0 is the run u1 above, already under the incumbent, so its parts are under it too: only v0 before u0 is split
        for s1 in (1,):
            a1, b1p = (v0, u0) if s1 else (u0, v0)
            for s2 in (0, 1):
                a2, b2p = (v1p, u1p) if s2 else (u1p, v1p)
                # [P2 Prop. B.3 (lem:subset_dp)] Pair-Split partitions the orderings; two contradictory constraints (a before b and b before a) are an empty part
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
        # [P2 Lem. C.1 (lem:box_valid), part 2] fresh_box = all ones (nothing has fired), a point box
        ql = np.ones(self.n, dtype=np.float64)
        return _LightBoxState(ql, ql.copy(), is_exact=True, m=m)

    def eval_order(
        self,
        order: Tuple[int, ...],
        m: int,
        cycles: int,
        cleared_cells: Tuple[int, ...] = (),
        return_compost: bool = False,
        return_grid: bool = False,
    ) -> tuple:
        """Exact Light model evaluation matching foliage_grid._crimson_foliage_grid."""
        # [P1 Eq. 2 (eq:stem)] Light: Q'(x) = Q(x) (1 - s_d(x) Q(t_d)), the product standing in for P(A_x and A_t); Q_0 = 1
        q = np.ones(self.n, dtype=np.float64)
        bm = 0.0
        one_m_sdiag = self.one_m_sdiag
        unjammed, items = [1.0] * m, [0.0] * m
        for c in range(cycles):
            for td in order:
                q_td = float(q[td])
                # [P1 Eq. 13 (eq:final), P2 Eq. 13 (eq:bm_feas)] B_raw += Q(t_d) before each firing
                bm += q_td
                win = self.win_cells[td]
                # [P1 Eq. 2 (eq:stem)] Light firing step on the window
                q[win] *= 1.0 - self.s_win[td] * q_td
                # [P2 Eq. 1 (eq:kirk_Q)] Q'(t_d) = (1 - s_0) Q(t_d)
                q[td] = q_td * one_m_sdiag
            # [P1 Eq. 19 (eq:clear_kw), P2 Prop. 10.2 (prop:jam_box)] between cycles c = 0..K-2 a cleared block gets Q' = a' = Q + (1 - lam)(a - Q); the foliage cleared goes to items [P1 Eq. 21 (eq:conservation)]
            if c < cycles - 1 and cleared_cells:
                for d, td in enumerate(order):
                    if td in cleared_cells:
                        occupied = max(0.0, unjammed[d] - float(q[td]))
                        unjammed[d] = float(q[td]) + (1.0 - self.cleared_growth[td]) * occupied
                        items[d] += occupied
                        q[td] = unjammed[d]
        return self._totals(q, order, cleared_cells, unjammed, items, bm, return_compost, return_grid)

    def eval_1cycle_leaf(
        self, cur_order: List[int], m: int, st: _LightBoxState, pref_bm: float, return_grid: bool = False
    ) -> tuple:
        td_last = cur_order[m - 1]
        q_td = float(st.q_lb[td_last])
        # [P1 Eq. 13 (eq:final)] B_raw += Q(t_d) for the last firing
        raw_bm = pref_bm + q_td
        win_last = self.win_cells[td_last]
        q_fin = st.q_lb.copy()
        # [P1 Eq. 2 (eq:stem)] the last firing of the single cycle, applied in closed form
        q_fin[win_last] *= 1.0 - self.s_win[td_last] * q_td
        q_fin[td_last] = q_td * self.one_m_sdiag
        # [P1 Eq. 13 (eq:final)] F = (1/9) sum (1 - Q_N)
        fungi = float(np.sum(1.0 - q_fin)) / 9.0
        if not return_grid:
            return fungi, raw_bm
        des_grid = np.zeros((self.length, self.width), dtype=np.float64)
        des_grid.reshape(-1)[self.cells] = (1.0 - q_fin) / 9.0
        return fungi, raw_bm, des_grid

    def exact_step_box(self, s_order: List[int], m: int, d: int, st: _LightBoxState) -> None:
        td = s_order[d]
        win = self.win_cells[td]
        sw = self.s_win[td]
        one_m_sdiag = self.one_m_sdiag
        # [P2 Thm. 9.1(2) (thm:bm_filter)] B_raw^L accumulates the old Q^L(t_d) before the step
        st.bm_lb += float(st.q_lb[td])  # the bone meal this firing uses is at least what was empty before it
        if st.is_exact:
            # [P1 Eq. 2 (eq:stem), P2 Eq. 1 (eq:kirk_Q)] point box: the exact Light step
            q_td = float(st.q_lb[td])
            st.q_lb[win] *= 1.0 - sw * q_td
            st.q_lb[td] = q_td * one_m_sdiag
            st.q_ub = st.q_lb.copy()
            return
        # [P2 Prop. A.1(1) (prop:light_box)] Light interval step: Q'^L(win) = Q^L(win)(1 - s Q^U(t_d)), Q'^U(win) = Q^U(win)(1 - s Q^L(t_d)), Q'^[L,U](t_d) = (1 - s_0) Q^[L,U](t_d)
        ql_td = float(st.q_lb[td])
        qu_td = float(st.q_ub[td])
        st.q_lb[win] *= 1.0 - sw * qu_td
        st.q_ub[win] *= 1.0 - sw * ql_td
        st.q_lb[td] = ql_td * one_m_sdiag
        st.q_ub[td] = qu_td * one_m_sdiag

    @staticmethod
    def join_box(dst: _LightBoxState, src: _LightBoxState) -> None:
        # [P2 Prop. B.3 (lem:subset_dp)] Join = componentwise hull: min of the lower bounds, max of the upper bounds
        np.minimum(dst.q_lb, src.q_lb, out=dst.q_lb)
        np.maximum(dst.q_ub, src.q_ub, out=dst.q_ub)
        # [P2 Thm. 9.1(2) (thm:bm_filter)] box join keeps the smaller B_raw^L
        dst.bm_lb = min(dst.bm_lb, src.bm_lb)
        # [P2 Prop. 10.1 (prop:l2a_box), part 2] accumulators merge by max; a^L/a^U are equal on both sides within a cycle (P2 Prop. 10.2 (prop:jam_box): unchanged within cycles)
        np.maximum(dst.c_int, src.c_int, out=dst.c_int)
        if src.y1 is not None:
            dst.y1.join(src.y1)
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
        # [P2 Prop. A.1(3) (prop:light_box)] Stage 1 Light 1-Box tail relaxation over the unfixed tail R
        tail = s_order[prefix_eff:m]
        # what only depends on the tail, the same every cycle: each tail dispenser fires onto a block at least as empty
        # as it was, less what the others in the tail can take off it
        prod_all = np.prod(1.0 - self.s_cell[tail], axis=0) if prefix_eff < m else None
        for c in range(cycles):
            # [P2 Sec. 4 (sec:bound)] Stage 1 applies exact Step_1..Step_h of the prefix at cycles >= 2
            if c > 0:
                for d in range(prefix_eff):
                    self.exact_step_box(s_order, m, d, st)
            last_cycle = (c == cycles - 1)
            if prefix_eff < m:
                st.is_exact = False
                b_qu = st.q_ub.copy()
                b_ql = st.q_lb.copy()
                for td in tail:
                    # [P2 Thm. 9.1(2) (thm:bm_filter), Prop. B.3 (lem:subset_dp)] 1-Box tail: per-cycle B_raw^L from Q^L(t_d) times the other tail dispensers' miss chances
                    # [P2 Prop. D.1(3) (prop:compact_engine) — crimson division bound] product over d' != d via prod_all / (1 - s_dd); 1 - s_dd = (8/9)^9 >= 0.34, relative error <= gamma_R << 1e-12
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
            # [P2 Prop. 8.1 (prop:fixed_clear_box)] Stage 1 is unchanged by clearing (monotone within a cycle); Clear^box between cycles
            if (clear is not None or self.y1_options is not None) and not last_cycle:
                self.cycle_boundary(st, s_order, m, clear)

    def _log_miss(self, g: np.ndarray, prob: np.ndarray) -> np.ndarray:
        """``log prod_z (1 - g[z] prob[z, x])`` for every set (rows of ``g``) and block x. ``prob`` takes one value per
        ring of Chebyshev distance, so each ring's sum is a matrix product with its 0/1 ring matrix."""
        if not hasattr(self, "_ring_mats"):
            self._ring_mats = {r: (self.ring == r).astype(np.float64) for r in (1, 2)}
        out = 0.0
        for ring, mat in self._ring_mats.items():
            if mat.any() and prob[self.ring == ring].any():
                out = out + np.log1p(-g * float(prob[self.ring == ring].flat[0])) @ mat
        return out

    def batch_set_bounds(self, sets: np.ndarray, cycles: int) -> np.ndarray:
        """``run_1box_ub(fresh_box(m), list(sub), m, 0, cycles, None)`` of every row of ``sets`` (sets, m) at once,
        for uncleared sets (``clear`` None): the same arithmetic as ``fast_1box_tail_tight`` + ``cycle_boundary`` +
        ``eval_box`` with the sets as a leading axis (only the order of the products differs, ~1e-16 relative), so
        it is the same sound bound, ~50x cheaper a set. Needs no Net BM pruner (``bm_prune`` None)."""
        cells = np.asarray(sets, dtype=np.intp)
        nsets, m = cells.shape
        n = self.n
        s_d = self.s_cell[cells]  # (sets, m, n): s_d(x) of each dispenser
        rows = np.arange(nsets)[:, None]
        # the centre of each window gets 1 - s_0 whatever Q is, so it is a fixed factor and the rest 1 - s_d(x) Q
        centre = np.zeros((nsets, m, n), dtype=bool)
        centre[np.arange(nsets)[:, None], np.arange(m)[None, :], cells] = True
        y1 = self.y1_options
        if y1 is not None:
            self._y1_tables()
        q_lb = np.ones((nsets, n))
        q_ub = np.ones((nsets, n))
        wait = np.zeros((nsets, n))
        popped = np.zeros((nsets, n))
        start_ub = np.ones((nsets, n))
        roots = np.zeros((nsets, n))
        wgrown = np.zeros((nsets, n))
        gamma = self.y1_gamma
        bounded = 0  # cycle boundaries so far
        one_m_sdiag = self.one_m_sdiag
        for c in range(cycles):
            last_cycle = c == cycles - 1
            b_qu = q_ub[rows, cells]  # (sets, m): Q^U of each dispenser's block at the start of the cycle
            b_ql = q_lb[rows, cells]
            fac_l = np.where(centre, one_m_sdiag, 1.0 - s_d * b_qu[:, :, None])
            q_lb = q_lb * np.prod(fac_l, axis=1)
            if not last_cycle:
                q_min = np.minimum(b_ql, q_lb[rows, cells] / one_m_sdiag)
                fac_u = np.where(centre, one_m_sdiag, 1.0 - s_d * q_min[:, :, None])
                q_ub = q_ub * np.prod(fac_u, axis=1)
            if y1 is None or last_cycle:
                continue
            # [P2 Prop. 10.3 (prop:pblock_pop_box)] the cycle boundary of an uncleared set (see ``cycle_boundary``)
            wart, pop = y1
            reach = (s_d * np.minimum(start_ub[rows, cells][:, :, None], start_ub[:, None, :])).sum(axis=1)
            grown = np.minimum(reach, np.maximum(0.0, start_ub - q_lb))
            wgrown = wgrown + (1.0 if gamma is None else gamma[min(bounded, len(gamma) - 1)]) * grown
            roots_mid = roots + CRMS_ROOTS_CHANCE * grown
            waiting = wait + grown * CRMS_FUNG_CHANCE
            g = FUNG_GROWTH_CHANCE * waiting
            wait = (1.0 - FUNG_GROWTH_CHANCE) * waiting
            if pop:
                alpha = 1.0 - np.exp(self._log_miss(g, self._pop_p))
                c_pop = CRMS_ROOTS_CHANCE * alpha
                rise = alpha * np.minimum(roots_mid, CRMS_ROOTS_CHANCE * (1.0 - q_lb))
                roots = roots_mid
            else:
                c_pop = np.zeros((nsets, n))
                rise = np.zeros((nsets, n))
                roots = roots_mid
            popped = popped + rise
            sigma = np.exp(self._log_miss(g, self._wall_p)) if wart else 1.0
            q_ub = np.minimum(1.0, np.minimum(c_pop + (1.0 - c_pop) * q_ub, q_ub + rise))
            q_lb = sigma * q_lb
            start_ub = q_ub
            bounded += 1
        if y1 is None:
            return (1.0 - q_lb).sum(axis=1) / 9.0
        g0 = 1.0 if gamma is None else float(gamma[0])
        plain = g0 * (1.0 - q_lb + popped)
        if bounded:
            g_last = 1.0 if gamma is None else float(gamma[min(bounded, len(gamma) - 1)])
            reach = (s_d * np.minimum(start_ub[rows, cells][:, :, None], start_ub[:, None, :])).sum(axis=1)
            plain = np.minimum(plain, wgrown + g_last * np.minimum(reach, np.maximum(0.0, start_ub - q_lb)))
        return (CRMS_FUNG_CHANCE * plain).sum(axis=1)



class _KirkwoodGridEngine(_GridEngineBase):
    """General L x W Pairs + Kirkwood evaluator and interval-bound engine."""

    has_pair_state = True

    def __init__(self, length: int, width: int, blocked=()):
        super().__init__(length, width, blocked)
        # [P1 Prop. 1 (prop:joint)] m_d({x, t_d}) = (1 - p_d(x) - p_d(t_d))^9: the nine draws share one budget
        self.m9_self = (1.0 - self.p_cell - self.p_diag) ** 9
        # Precomputed (td, te, x) tensors for fast vectorized Kirkwood and 1-Box steps
        # [P2 Eq. 4 (eq:kirk_Pe)] alpha = 1 - m_d({x, t_e}) = 1 - (1 - p_d(x) - p_d(t_e))^9, indexed (t_d, t_e, x)
        self.alpha_all = 1.0 - (1.0 - (self.p_cell[:, None, :] + self.p_cell[:, :, None])) ** 9
        # [P2 Eq. 3 (eq:kirk_Petd)] m_d({t_d, t_e}) = (1 - p_d(t_d) - p_d(t_e))^9
        self.m9_pair_scalar = (1.0 - self.p_diag - self.p_cell) ** 9
        # [P2 Sec. 4 Stage 1 (sec:bound)] m_d({x, t_e}) for every tail dispenser, for the P_end^L products
        self.m9_pair_vec = (1.0 - self.p_cell[:, None, :] - self.p_cell[:, :, None]) ** 9
        self._other_cache: dict[int, List[np.ndarray]] = {}

    def _other_indices(self, m: int) -> List[np.ndarray]:
        # [Heuristic — non-paper] cache of the other dispensers' rows
        cached = self._other_cache.get(m)
        if cached is None:
            cached = [np.array([e for e in range(m) if e != d], dtype=np.intp) for d in range(m)]
            self._other_cache[m] = cached
        return cached

    def fresh_box(self, m: int) -> _BoxState:
        # [P2 Lem. C.1 (lem:box_valid), part 2] fresh_box = all ones (Q = P = 1 before any firing), a point box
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
        return_grid: bool = False,
    ) -> tuple:
        """Exact Pairs + Kirkwood evaluation for a concrete firing order (fungi, raw_bm)."""
        # [P1 Eq. 8-12 (eq:c1, eq:kirk), P2 Eq. 1-4 (eq:kirk_Q, eq:kirk_Pe)] Pairs + Kirkwood: Q_0 = P_0 = 1, one step per firing
        q = np.ones(self.n, dtype=np.float64)
        p_mat = np.ones((m, self.n), dtype=np.float64)
        bm = 0.0

        m9_self = self.m9_self
        alpha_all = self.alpha_all
        m9_pair_scalar = self.m9_pair_scalar
        ord_arr = np.asarray(order, dtype=np.intp)
        other_list = self._other_indices(m)
        unjammed, items = np.ones(m), np.zeros(m)
        jams = None  # from the first clear on

        for c in range(cycles):
            for d in range(m):
                td = int(ord_arr[d])
                # [P1 Eq. 13 (eq:final), P2 Eq. 13 (eq:bm_feas)] B_raw += Q(t_d) before each firing
                bm += float(q[td])
                # [P2 Eq. 1-4 (eq:kirk_Q, eq:kirk_Pe), Eq. 5 (eq:kappa)] firing d: Q', P_d', P_e'(t_d), P_e'(x) from the values before the firing; kappa is the Kirkwood closure clipped to its Frechet range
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

                    # [P2 Eq. 5 (eq:kappa), Prop. D.1 (prop:compact_engine), part 2] kappa_raw = P_e(x) P_d(x) P_e(t_d) / (Q(x) Q(t_e) Q(t_d)); zero-floor (kappa = lo) when the denominator is <= 1e-15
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
                if jams is not None and c < cycles - 1:
                    jams.fire(slice(None), d, ord_arr, q0[None], q[None], p0[d][None], self.s_cell[td], unjammed[None])

            if c < cycles - 1 and cleared_cells:
                # [P1 §10.3 (subsec:stem_jam)] pair rows cleared with stem jamming; the box form is [P2 Eq. 15 (eq:jam_pair_clear)]
                if jams is None:
                    jams = Unjammed(q[None], m)
                jams.limit(q[None], p_mat[None], ord_arr, unjammed[None])
                for d in range(m):
                    td = int(ord_arr[d])
                    if td in cleared_cells:
                        items[d] += clear_pairs(q[None], p_mat[None], jams, d, ord_arr, unjammed[None],
                                                self.cleared_growth[td])[0]

        return self._totals(q, order, cleared_cells, unjammed, items, bm, return_compost, return_grid)

    def eval_1cycle_leaf(
        self, cur_order: List[int], m: int, st: _BoxState, pref_bm: float, return_grid: bool = False
    ) -> tuple:
        td_last = cur_order[m - 1]
        # [P2 Eq. 13 (eq:bm_feas)] B_raw += Q(t_d) for the last firing
        raw_bm = pref_bm + float(st.q_lb[td_last])
        win_last = self.win_cells[td_last]
        q_fin = st.q_lb.copy()
        # [P2 Eq. 1 (eq:kirk_Q)] Q'(x) = Q(x) - s_d(x) P_d(x) for the last firing of the single cycle
        q_fin[win_last] -= self.s_win[td_last] * st.p_lb[m - 1, win_last]
        # [P1 Eq. 13 (eq:final)] F = (1/9) sum (1 - Q_N)
        fungi = float(np.sum(1.0 - q_fin)) / 9.0
        if not return_grid:
            return fungi, raw_bm
        des_grid = np.zeros((self.length, self.width), dtype=np.float64)
        des_grid.reshape(-1)[self.cells] = (1.0 - q_fin) / 9.0
        return fungi, raw_bm, des_grid

    def exact_step_box(self, s_order: List[int], m: int, d: int, st: _BoxState) -> None:
        """Advance interval box state across one fixed dispenser firing."""
        td = s_order[d]
        win = self.win_cells[td]
        other_list = self._other_indices(m)
        # [P2 Thm. 9.1(2) (thm:bm_filter)] B_raw^L accumulates the old Q^L(t_d) before the step
        st.bm_lb += float(st.q_lb[td])  # the bone meal this firing uses is at least what was empty before it
        if st.is_exact:
            # [P2 Eq. 1-4 (eq:kirk_Q, eq:kirk_Pe), Eq. 5 (eq:kappa)] point box: the exact single-firing update, as in eval_order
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

                # [P2 Eq. 5 (eq:kappa), Prop. D.1 (prop:compact_engine), part 2] zero-floor guard as in eval_order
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

        # [P2 Sec. 4 Step_d (sec:bound), Prop. B.2 (lem:pe_bounds)] interval step: Q'^L, Q'^U by Eq. 6-7, self and target pairs by exact constants, neighbour pairs by g at the box corners
        old = st.copy()
        s_w = self.s_win[td]

        oq_l = old.q_lb[win]
        oq_u = old.q_ub[win]
        op_l = old.p_lb[d, win]
        op_u = old.p_ub[d, win]

        # [P2 Eq. 6-7 (eq:box_qlb, eq:box_qub)] c_bar = min(1, P_d^U / Q^L) (1 if Q^L = 0), c_underbar = min(1, P_d^L / Q^U) (0 if Q^U = 0)
        # [Heuristic — non-paper] the 1e-15 test stands for Q > 0
        pos_l = oq_l > 1e-15
        pos_u = oq_u > 1e-15
        c_ub = np.where(pos_l, np.minimum(1.0, op_u / np.where(pos_l, oq_l, 1.0)), 1.0)
        c_lb = np.where(pos_u, np.minimum(1.0, op_l / np.where(pos_u, oq_u, 1.0)), 0.0)

        # [P2 Eq. 6 (eq:box_qlb)] Q'^L = max((1 - s) Q^L, Q^L - s P_d^U, Q^L (1 - s c_bar))
        q_lb_w = np.maximum(
            (1.0 - s_w) * oq_l,
            np.maximum(oq_l - s_w * op_u, oq_l * (1.0 - s_w * c_ub)),
        )
        # [P2 Eq. 7 (eq:box_qub)] Q'^U = max(Q'^L, min(Q^U - s P_d^L, Q^U (1 - s c_underbar)))
        q_ub_w = np.maximum(
            q_lb_w,
            np.minimum(oq_u - s_w * op_l, oq_u * (1.0 - s_w * c_lb)),
        )
        st.q_lb[win] = q_lb_w
        st.q_ub[win] = q_ub_w

        # [P2 Sec. 4 Step_d (sec:bound), part 1] Q'^[L,U](t_d) = (1 - s_0) Q^[L,U](t_d)
        s_td = float(self.s_cell[td, td])
        st.q_lb[td] = (1.0 - s_td) * float(old.q_lb[td])
        st.q_ub[td] = (1.0 - s_td) * float(old.q_ub[td])

        # [P2 Eq. 2 (eq:kirk_Pd), Sec. 4 Step_d part 2] self-pairs scale by the exact m_d({x, t_d}); P_d(t_d) = Q(t_d)
        m9 = self.m9_self[td]
        st.p_lb[d] = m9 * old.p_lb[d]
        st.p_ub[d] = m9 * old.p_ub[d]
        st.p_lb[d, td] = st.q_lb[td]
        st.p_ub[d, td] = st.q_ub[td]

        if m > 1:
            oi = other_list[d]
            te_arr = np.asarray([s_order[e] for e in oi], dtype=np.intp)
            # [P2 Sec. 4 Step_d (sec:bound), part 3, Prop. B.2 (lem:pe_bounds)] neighbour pairs: g(alpha, ...) at the box corners (_pe_step_bounds_vec)
            # (m1, n) arrays broadcast against the (1, n) and (m1, 1) ones, so nothing is copied out to full size first
            lb2, ub2 = _pe_step_bounds_vec(
                self.alpha_all[td, te_arr],
                old.p_lb[oi],
                old.p_ub[oi],
                old.p_lb[d][None, :],
                old.p_ub[d][None, :],
                old.p_lb[oi, td][:, None],
                old.p_ub[oi, td][:, None],
                old.q_lb[None, :],
                old.q_ub[None, :],
                old.q_lb[te_arr][:, None],
                old.q_ub[te_arr][:, None],
                float(old.q_lb[td]),
                float(old.q_ub[td]),
            )
            # [P2 Lem. C.1 (lem:box_valid)] off-diagonal rows clamp P'^U <= min(Q'^U(x), Q'^U(t_e)); P'^L <= P'^U
            ub = np.minimum(
                ub2,
                np.minimum(st.q_ub[None, :], st.q_ub[te_arr][:, None]),
            )
            lb = np.minimum(lb2, ub)
            st.p_lb[oi] = lb
            st.p_ub[oi] = ub

            # [P2 Eq. 3 (eq:kirk_Petd)] P_e'(t_d) = m_d({t_d, t_e}) P_e(t_d), an exact constant scaling
            m_td_te = self.m9_pair_scalar[td, te_arr]
            p_td_lb = m_td_te * old.p_lb[oi, td]
            p_td_ub = np.minimum(
                m_td_te * old.p_ub[oi, td],
                np.minimum(float(st.q_ub[td]), st.q_ub[te_arr]),
            )
            st.p_lb[oi, td] = np.minimum(p_td_lb, p_td_ub)
            st.p_ub[oi, td] = p_td_ub
            # [P2 Sec. 3 (sec:reform)] diagonal P_e(t_e) = Q(t_e)
            st.p_lb[oi, te_arr] = st.q_lb[te_arr]
            st.p_ub[oi, te_arr] = st.q_ub[te_arr]

    @staticmethod
    def join_box(dst: _BoxState, src: _BoxState) -> None:
        np.minimum(dst.q_lb, src.q_lb, out=dst.q_lb)
        np.maximum(dst.q_ub, src.q_ub, out=dst.q_ub)
        # [P2 Prop. B.3 (lem:subset_dp)] Join = componentwise hull on Q and P: min of the lower bounds, max of the upper bounds
        np.minimum(dst.p_lb, src.p_lb, out=dst.p_lb)
        np.maximum(dst.p_ub, src.p_ub, out=dst.p_ub)
        # [P2 Thm. 9.1(2) (thm:bm_filter)] box join keeps the smaller B_raw^L
        dst.bm_lb = min(dst.bm_lb, src.bm_lb)
        # [P2 Prop. 10.1 (prop:l2a_box), part 2] accumulators merge by max; a^L/a^U are equal on both sides within a cycle (P2 Prop. 10.2 (prop:jam_box): unchanged within cycles)
        np.maximum(dst.c_int, src.c_int, out=dst.c_int)
        if src.y1 is not None:
            dst.y1.join(src.y1)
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
        # [P2 Sec. 4 Stage 1 (sec:bound), Prop. B.3 (lem:subset_dp)] one box over the unordered tail, O(M^2 K N_cell)
        tail = s_order[prefix_eff:m]
        s_arr = np.asarray(s_order, dtype=np.intp)
        tail_arr = s_arr[prefix_eff:m]
        pre = None
        if prefix_eff < m:
            # what only depends on the tail and the order, the same every cycle
            # [P2 Sec. 4 Stage 1 (sec:bound)] prod_all(x) = prod over the tail of (1 - s_d(x))
            prod_all = np.prod(1.0 - self.s_cell[tail_arr], axis=0)
            # [P2 Sec. 4 Stage 1 (sec:bound)] prod over the tail of m_d({x, t_e}), for P_end,e^L(x)
            m9_tail = np.prod(self.m9_pair_vec[np.ix_(tail_arr, s_arr)], axis=0)
            per_d = {}
            for d in range(prefix_eff, m):
                sd = s_order[d]
                s_d = self.s_cell[sd]
                nz = s_d > 0.0
                nz[sd] = False
                if nz.any():
                    s_nz = s_d[nz]
                    per_d[d] = (nz, s_nz, prod_all[nz] / (1.0 - s_nz))
            per_de = {}
            for e in range(m if cycles > 1 else 0):
                te = s_order[e]
                for d in range(prefix_eff, m):
                    if d == e:
                        continue
                    td = s_order[d]
                    p_s = self.p_cell[td] + float(self.p_cell[td, te])
                    nz = p_s > 0.0
                    nz[td] = False
                    if np.any(nz):
                        per_de[(e, d)] = (nz, 1.0 - (1.0 - p_s[nz]) ** 9, td, te)
                    else:
                        per_de[(e, d)] = (None, None, td, te)
            pre = (prod_all, m9_tail, per_d, per_de)
        for c in range(cycles):
            # [P2 Sec. 4 (sec:bound)] Stage 1 applies exact Step_1..Step_h of the prefix at cycles >= 2
            if c > 0:
                for d in range(prefix_eff):
                    self.exact_step_box(s_order, m, d, st)
            last_cycle = (c == cycles - 1)
            if prefix_eff < m:
                st.is_exact = False
                b = st.copy()
                prod_all, m9_tail, per_d, per_de = pre
                for td in tail:
                    # [P2 Thm. 9.1(2) (thm:bm_filter), Prop. B.3 (lem:subset_dp)] 1-Box tail: per-cycle B_raw^L from Q^L(t_d) times the other tail dispensers' miss chances
                    # [P2 Prop. D.1(3) (prop:compact_engine) — crimson division bound] product over d' != d via prod_all / (1 - s_dd); 1 - s_dd = (8/9)^9 >= 0.34, relative error <= gamma_R << 1e-12
                    st.bm_lb += float(b.q_lb[td]) * float(prod_all[td]) / (1.0 - float(self.s_cell[td, td]))
                q_mul = b.q_lb.copy()
                q_sub = b.q_lb.copy()
                qu = None if last_cycle else b.q_ub.copy()
                p_end_all_lb = None
                if not last_cycle:
                    # [P2 Sec. 4 Stage 1 (sec:bound)] P_end,e^L(x) = P_e^L(x) prod over the tail of m_d({x, t_e})
                    p_end_all_lb = b.p_lb * m9_tail

                # A dispenser's own block is emptied by its own firing whenever it comes in the tail. Taking
                # that into the upper bound first, and into the lower bound after the others have been taken
                # off it, is what makes both the same for every order of the tail
                # [P2 Prop. B.3 (lem:subset_dp)] (1 - s_0) is applied once to a tail dispenser's own block
                if not last_cycle:
                    for d in range(prefix_eff, m):
                        sd = s_order[d]
                        qu[sd] *= 1.0 - float(self.s_cell[sd, sd])

                for d in range(prefix_eff, m):
                    sd = s_order[d]
                    s_d = self.s_cell[sd]
                    q_mul[sd] *= 1.0 - float(self.s_cell[sd, sd])

                    # [P2 Sec. 4 Stage 1 (sec:bound), Prop. B.3 (lem:subset_dp)] Q'^L = max(q_mul, q_sub): quotient-bounded scaling and worst-case unordered subtraction against Q_excl^L; Q'^U subtracts s_d(x) P_end,d^L(x)
                    if d in per_d:
                        nz, s_nz, excl = per_d[d]
                        # [P2 Sec. 4 Stage 1 (sec:bound)] Q_excl,d^L(x) = Q^L(x) prod over d' != d of (1 - s_d'(x)); c_bar_d = min(1, P_d^U / Q_excl,d^L)
                        # [P2 Prop. D.1(3) (prop:compact_engine) — crimson division bound] Q_excl via prod_all / (1 - s); 1 - s >= (8/9)^9 so never singular, relative error <= gamma_R << 1e-12
                        q_excl = b.q_lb[nz] * excl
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
                            # [P2 Sec. 4 Stage 1 (sec:bound), Prop. D.1 (prop:compact_engine), part 1] P_e^U(x) contracts by max(1 - alpha, 1 - alpha rho_safe), rho_safe = min(rho_min, 1/alpha), rho_min = P_end,d^L(x) P_end,e^L(t_d) / (Q^U(x) Q^U(t_e) Q^U(t_d)); gated on the end-of-tail LOWER bounds being > 1e-15
                            nz, alpha, td, te = per_de[(e, d)]
                            if nz is not None:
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
                            # [P2 Eq. 3 (eq:kirk_Petd)] P_e'(t_d) scales by the exact m_d({t_d, t_e})
                            pu[td] *= (1.0 - self.p_diag - float(self.p_cell[td, te])) ** 9

                        if e >= prefix_eff:
                            # [P2 Eq. 2 (eq:kirk_Pd)] self-row P_e'(x) = m_e({x, t_e}) P_e(x) when e is in the tail
                            pu *= (1.0 - self.p_cell[te] - self.p_diag) ** 9

                        # [P2 Lem. C.1 (lem:box_valid)] box-valid clamp P^U <= min(Q^U(x), Q^U(t_e)); P^L <= P^U
                        pu_cap = np.minimum(pu, np.minimum(st.q_ub, float(st.q_ub[te])))
                        st.p_ub[e] = pu_cap
                        st.p_lb[e] = np.minimum(pl, pu_cap)
                        st.p_lb[e, te] = st.q_lb[te]
                        st.p_ub[e, te] = st.q_ub[te]
            # [P2 Prop. 8.1 (prop:fixed_clear_box)] Stage 1 is unchanged by clearing (monotone within a cycle); Clear^box between cycles
            if (clear is not None or self.y1_options is not None) and not last_cycle:
                self.cycle_boundary(st, s_order, m, clear)

    def _y1_pairs(self, st: _BoxState, cells: np.ndarray, c_pop: np.ndarray, sigma: np.ndarray,
                  q_ub_mid: np.ndarray, q_new: np.ndarray, sigma_ub: np.ndarray) -> None:
        """Pairs under the hats of the y+1 options. A block emptied with chance c: P' = c_y c_t + c_y (1 - c_t) Q_t +
        (1 - c_y) c_t Q_y + (1 - c_y)(1 - c_t) P, which only rises with each of its arguments, so the upper ends
        give ``P^U'`` (then walled up: sigma_y sigma_t at most sigma^U_y sigma^U_t), and P never falls under it so
        ``P^L`` only meets the walls: sigma_y sigma_t. ``q_new`` is the new ``Q^U``, which ``P^U`` stays under."""
        c_t = c_pop[cells][:, None]
        c_y = c_pop[None, :]
        q_t = q_ub_mid[cells][:, None]
        q_y = q_ub_mid[None, :]
        hi = c_y * c_t + c_y * (1.0 - c_t) * q_t + (1.0 - c_y) * c_t * q_y + (1.0 - c_y) * (1.0 - c_t) * st.p_ub
        if sigma_ub.min() < 1.0:
            hi = hi * (sigma_ub[None, :] * sigma_ub[cells][:, None])
        st.p_ub = np.minimum(hi, np.minimum(q_new[None, :], q_new[cells][:, None]))
        st.p_lb = st.p_lb * (sigma[None, :] * sigma[cells][:, None])
        rows = np.arange(len(cells))
        q_lb_new = sigma * st.q_lb
        st.p_lb[rows, cells] = q_lb_new[cells]
        st.p_ub[rows, cells] = q_new[cells]

    @staticmethod
    def swap_rows(st: _BoxState, i: int, j: int) -> None:
        if i != j:
            for rows in (st.p_lb, st.p_ub, st.a_lb, st.a_ub, st.c_int):
                rows[[i, j]] = rows[[j, i]]

    def _clear_union(self, st: _BoxState, cells: np.ndarray, lam: np.ndarray, inflate: np.ndarray) -> None:
        super()._clear_union(st, cells, lam, inflate)
        # a pair involving a dispenser that may or may not be cleared is only known to be under what's empty
        # [P2 Thm. 8.1 (thm:union_clear), Prop. 10.2 (prop:jam_box), part 2] P'^U = min(Q'^U(x), Q'^U(t_k)) when t_k or x is in T_var; P^L left as it is (no clamp)
        loose = np.zeros(st.p_ub.shape, dtype=bool)
        loose[inflate, :] = True
        loose[:, cells[inflate]] = True
        st.p_ub = np.where(loose, np.minimum(st.q_ub[None, :], st.q_ub[cells][:, None]), st.p_ub)

    def _clear_fixed_pairs(self, st, cells, lam, fixed, old_ql, old_qu, old_al, old_au) -> None:
        """Pair rows after a fixed clear: Paper 02 eq. (jam_pair_clear), on each bound with the old values.

        For dispenser e (row) and block x, the cleared dispenser at x (if any) is d, and each of the two is
        jammed with chance ``lam`` if cleared; one that isn't cleared counts as jammed for sure, which
        leaves ``P_e(x)`` as it was. A block being empty (or another dispenser not being jammed) goes along with this
        one not being jammed at least as often as it must and at most as often as if independent (``Unjammed.limit``),
        so the lower bound takes a + b - 1 where the paper has a b."""
        # [P2 Eq. 15 (eq:jam_pair_clear)] P_e'(x) = (1-lam_d)(1-lam_e) max(P, a_d a_e) + (1-lam_d) lam_e max(P, a_d Q(t_e)) + lam_d (1-lam_e) max(P, a_e Q(x)) + lam_d lam_e P
        m = len(cells)
        le = np.where(fixed, lam, 1.0)
        ld = np.ones(self.n)
        ks = np.flatnonzero(fixed)
        ld[cells[ks]] = lam[ks]
        rows = np.arange(m)

        def clear_pairs_of(p, q_old, a_old, q_new, a_at_x, both):
            a_e, q_te = a_old[:, None], q_old[cells][:, None]
            keep_d, keep_e = (1.0 - ld)[None, :], (1.0 - le)[:, None]
            new = (keep_d * keep_e * np.maximum(p, both(a_at_x[None, :], a_e))
                   + keep_d * le[:, None] * np.maximum(p, both(a_at_x[None, :], q_te))
                   + ld[None, :] * keep_e * np.maximum(p, both(a_e, q_old[None, :]))
                   + ld[None, :] * le[:, None] * p)
            # [P2 Eq. 15 (eq:jam_pair_clear)] diagonal P_e'(t_e) = Q'(t_e)
            new[rows, cells] = q_new[cells]
            return new

        a_at_l, a_at_u = np.ones(self.n), np.ones(self.n)
        a_at_l[cells[ks]] = old_al[ks]
        a_at_u[cells[ks]] = old_au[ks]
        p_lb = clear_pairs_of(st.p_lb, old_ql, old_al, st.q_lb, a_at_l, lambda a, b: a + b - 1.0)
        p_ub = clear_pairs_of(st.p_ub, old_qu, old_au, st.q_ub, a_at_u, np.multiply)
        st.is_exact = st.is_exact and bool(np.array_equal(p_lb, p_ub))
        st.p_lb, st.p_ub = p_lb, p_ub


_WB_LAST: list = [None, None, None]  # (grid, key) of the last calc_3d_wart_blocks and its value


def _wart_blocks_once(length: int, width: int, grid: np.ndarray, cleared_cells, overhead: int) -> float:
    """``calc_3d_wart_blocks`` for a leaf, reused when the same grid is asked again (cost, BM check, record)."""
    key = (length, width, tuple(cleared_cells), overhead)
    if _WB_LAST[0] is grid and _WB_LAST[1] == key:
        return _WB_LAST[2]
    value = calc_3d_wart_blocks(length, width, grid, cleared_cells=list(cleared_cells), overhead_occluded_layers=overhead)
    _WB_LAST[0], _WB_LAST[1], _WB_LAST[2] = grid, key, value
    return value


def _meets_bm(
    L: PlayerlessCore,
    fungi: float,
    raw_bm: float,
    compost: Optional[float] = None,
    *,
    des_fungi_grid: Optional[np.ndarray] = None,
    use_linear: Optional[bool] = None,
    cleared_cells=(),
    warts_ub: Optional[WartBound] = None,
) -> bool:
    """Check per-harvest Net Bone Meal constraint with compost collection efficiency.

    ``compost`` is the foliage left over for composting, 8 per fungus unless dispensers are cleared.
    When ``use_linear`` is False (default) and ``des_fungi_grid`` is provided, checks exact 3D wart blocks
    after first fast-rejecting with the sound linear upper bound.
    """
    if fungi <= 1e-12:
        return False
    if L.min_net_bm is None:
        return True
    # [P2 Eq. 13 (eq:bm_feas)] C_comp = 8 F_stand in Basic clearing
    compost = 8.0 * fungi if compost is None else compost
    # [P1 Eq. 23 (eq:bprod), P2 Eq. 13 (eq:bm_feas)] B_comp = eta_col C_comp / (133/13); B_prod = B_raw - B_comp
    bm_from_compost = (get_foliage_collection_effic() * compost) / FOLIAGE_PER_BM
    bm_prod = raw_bm - bm_from_compost
    min_net = float(L.min_net_bm)
    if linear_net_bm(fungi, bm_prod, L.blast_chamber_effic) < min_net:
        return False
    linear_mode = get_net_bm_use_linear() if use_linear is None else bool(use_linear)
    if linear_mode or des_fungi_grid is None:
        return True
    if warts_ub is not None and L.blast_chamber_effic > 0:
        needed = (min_net - 1e-9 + bm_prod + AVG_BM_TO_GROW_FUNG * fungi) * WARTS_PER_BM / float(L.blast_chamber_effic)
        if not warts_ub.allows(des_fungi_grid, needed):
            return False
    total_wb = _wart_blocks_once(
        L.size.length, L.size.width, des_fungi_grid, cleared_cells, int(getattr(L, "overhead_occluded_layers", 0)),
    ) * float(L.blast_chamber_effic)
    net_3d = total_wb / WARTS_PER_BM - (bm_prod + AVG_BM_TO_GROW_FUNG * fungi)
    return bool(net_3d >= min_net)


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
    # [Heuristic — non-paper] pause/cancel polling (50 ms)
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
    # [Heuristic — non-paper] warm start: spread-out seeds (farthest-point fill)
    # [P2 Cor. 9.1 (cor:m_range)] a warm start only asks that its seeds be BM-feasible, which _try checks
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
        # [P2 Thm. 7.1 (thm:sym_blocked), part 2] canonical form = the lexicographically smallest image under the maps
        canon = min(tuple(sorted(sym[idx] for idx in chosen)) for sym in smap)
        if canon not in seen_warm:
            seen_warm.add(canon)
            warm.append(canon)
    return warm


def _meets_bm_many(
    L: PlayerlessCore, fungi: np.ndarray, raw_bm: np.ndarray, compost: Optional[np.ndarray] = None,
    warts_ub: Optional[WartBound] = None,
) -> np.ndarray:
    """[P2 Thm. 9.1(1) (thm:bm_filter), Eq. 13-14 (eq:bm_feas, eq:bm_pred)] Vectorized linear upper-bound Net Bone Meal filter for arrays of results."""
    grew = fungi > 1e-12
    if L.min_net_bm is None:
        return grew
    compost = 8.0 * fungi if compost is None else compost
    bm_prod = raw_bm - (get_foliage_collection_effic() * compost) / FOLIAGE_PER_BM
    if warts_ub is not None:
        return grew & (most_net_bm(fungi, bm_prod, L.blast_chamber_effic, warts_ub) >= float(L.min_net_bm) - 1e-9)
    net_lin = linear_beta_eff(L.blast_chamber_effic) * fungi - bm_prod
    return grew & (net_lin >= float(L.min_net_bm))


_worker_setup: Optional[tuple] = None  # set in each worker process


def _init_search_worker(*setup: Any) -> None:
    global _worker_setup
    _worker_setup = setup


def _search_part(part: int):
    """One process's share of a search."""
    (L, include_cleared, brute_force, collect, parts, effic, use_linear, shared_best, counters,
     cancel_event, pause_event, live, shared_order) = _worker_setup
    # Each process takes the parent's foliage collection and Net BM model settings
    settings._foliage_collection_effic = effic
    settings._net_bm_use_linear = use_linear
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
    # [Heuristic — non-paper] positions shared out between processes that tell each other the best score found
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
             get_net_bm_use_linear(), shared_best, counters, stop, hold, live, shared_order)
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
    # [P2 Cor. 9.1 (cor:m_range)] M_pin <= M_min
    low = max(low, len(locked_dispensers(L)), 1)
    # [Heuristic — non-paper] the placed count is searched first
    counts = sorted(range(low, high + 1), key=lambda k: (abs(k - L.num_disps), k))  # the placed count first
    search_cleared = bool(include_cleared) and L.cycles >= 2

    def work(k: int) -> int:
        """Positions to search with ``k`` dispensers, or layouts for Brute Force."""
        here = replace(L, num_disps=k, min_disps=None, max_disps=None)
        # [Heuristic — non-paper] progress totals only: positions, or layouts for Brute Force (positions x k! x 2^k masks)
        positions = _subset_count(here, k, search_cleared)
        if not brute_force:
            return positions
        return positions * math.factorial(k) * (2 ** (k - len(locked_dispensers(L))) if search_cleared else 1)

    best_disps: List[Dispenser] = []
    best_value, done = 0.0, 0
    count_cands: List[Tuple[float, List[List[Dispenser]]]] = []  # (best value, near-best layouts) per dispenser count
    left = {k: work(k) for k in counts}
    shown_device = [""]

    def forward_device(label: str, first: List[bool]) -> None:
        """Counts that are too small for the GPU, after one that used it, aren't the GPU stopping."""
        was_first, first[0] = first[0], False
        if device_callback is not None and not (was_first and label == "CPU" and shown_device[0].startswith("GPU")):
            shown_device[0] = label
            device_callback(label)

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
        first_label = [True]
        # [P2 Cor. 9.1 (cor:m_range)] _start_best = the shared incumbent F_inc, carried across every dispenser count
        found, value, checked = optimise_bnb(
            here, report, cancel_event, pause_event, include_cleared,
            candidate_out=cands if candidate_out is not None else None, brute_force=brute_force, live=live,
            workers=workers, own_process=own_process, use_gpu=use_gpu,
            device_callback=lambda label, first=first_label: forward_device(label, first),
            # when alternates are wanted, a count within the tie tolerance of the best still gets searched
            _start_best=best_value * (1.0 - OPTIMAL_TOL_EXACT) if candidate_out is not None else best_value)
        done += checked
        # [P2 Cor. 9.1 (cor:m_range)] F_inc,final = max over M of the best BM-feasible layout
        if found and candidate_out is not None:
            count_cands.append((value, cands))
        if found and value > best_value:
            best_disps, best_value = found, value
    if candidate_out is not None:
        # near-ties count across dispenser counts too, not just within the winning count
        for value, cands in count_cands:
            if value >= best_value * (1.0 - OPTIMAL_TOL_EXACT):
                candidate_out.extend(cands)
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
    independent cross-check of the pruned search). With the y+1 wart occlusion or root popping
    options, or finite post-round growth, every layout is scored with the outputs' maths
    (``calculate_fungus_distribution``). Post-round growth keeps Branch-and-Bound pruning with the
    static model, whose scores bound it; the y+1 options prune with ``y1_decay_blocks`` (all models) and
    the boxes of ``cycle_boundary`` (Light and Kirkwood), proved in their docstrings.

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
    ``use_gpu`` None scores on an NVIDIA GPU in the research version when ``gpu_scoring.gpu_eligible``
    and there is one; True tries it whatever the size of search, False never does. It only ever
    covers Kirkwood (the y+1 options and post-round growth included) with no blocked blocks, cleared search or
    cleared pins, and falls back to the CPU if it fails.
    Everything below works in the engine's cell numbering (the active blocks, in grid order); grid
    indices are only used where positions leave or enter (the model, the live feed, the layouts).
    In the research version ``device_callback`` is told "GPU: <name>" or "CPU", whichever is in use.
    Returns ``(best_dispensers, best_fungi, checked)``: positions checked, or layouts with ``brute_force``.

    Paper basis: [P2 Thm. B.1 (thm:opt)] pruning a node whose bound is under the incumbent keeps the global optimum,
    [P2 Thm. 8.2 (thm:global_opt_ext)] with blocked blocks, cleared masks and the union_clear root filter,
    [P2 Thm. 9.1 (thm:bm_filter)] bone meal feasibility at the leaves (and the optional pruner),
    [P2 Cor. 9.1 (cor:m_range)] one shared incumbent across dispenser counts, [P2 Cor. 7.1 (cor:pinned)] locks.
    """
    # a set dispenser range is searched even with none placed
    if L.num_disps == 0 and getattr(L, "min_disps", None) is None and getattr(L, "max_disps", None) is None:
        if progress_callback is not None:
            progress_callback(0, 0, 0.0, 0)
        return [], 0.0, 0

    # with none placed and a range set, each count is checked on its own in _optimise_range
    feasible, reason = check_bnb_feasibility(L, brute_force) if L.num_disps else (True, "")
    if not feasible:
        raise ValueError(reason)

    # [P2 Thm. 9.1(2) (thm:bm_filter)] If linear beta_eff <= 0 and min_net_bm >= 0, no layout with F > 0 can ever achieve non-negative Net BM
    # because production BM net of composting is strictly positive (C_comp <= 9 B_raw => B_comp < B_raw).
    if L.min_net_bm is not None and linear_beta_eff(L.blast_chamber_effic) <= 0.0 and float(L.min_net_bm) >= 0.0:
        if progress_callback is not None:
            progress_callback(0, 0, 0.0, 0)
        return [], 0.0, 0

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
    # [P2 Eq. 11 (eq:clear_point), Thm. 8.2 (thm:global_opt_ext)] clears happen strictly between cycles c = 0..K-2, so cleared states only matter for K >= 2
    search_cleared = bool(include_cleared) and cycles >= 2
    # [P2 §7.3, Cor. 7.2 (cor:clear_disabled)] D_noclr: cells disabled for cleared dispenser placement
    marks = no_clear_indices(L) if search_cleared else set()
    locks = locked_dispensers(L)
    m_pin = len(locks)
    total_subsets = _subset_count(L, m, search_cleared)
    # [P2 Cor. 7.1 (cor:pinned), Thm. 7.1 (thm:sym_blocked)] G_B,pin when dispensers are locked, else G_B;
    # marked blocks (Brute Force only) are one more class the symmetries must map onto itself
    sym_groups = (_lock_groups(locks, search_cleared) if locks else []) + ([marks] if marks else [])
    grouped = bool(sym_groups)
    grid_maps = (_locked_symmetry_maps(length, width, blocked, sym_groups) if grouped
                 else _blocked_symmetry_maps(length, width, blocked))
    # [P2 Prop. D.1 (prop:compact_engine)] the maps renumbered onto the active cells
    smap = [[engine.raw_to_act[sym[idx]] for idx in engine.cells] for sym in grid_maps]  # in the engine's numbering
    grid_cell = engine.cells
    # Which cells are locked, which of them are cleared whatever is searched, and which can't change type
    # [P2 Cor. 7.1 (cor:pinned)] T_pin; type_fixed = T_pin^unclr and T_pin^clr (T_pin^pos too when cleared states aren't searched); fixed_clear = T_pin^clr
    pin_cells = sorted(engine.raw_to_act[idx] for idx in locks)
    type_fixed = frozenset(engine.raw_to_act[idx] for idx, (pin, _) in locks.items()
                           if pin == PIN_FULL or not search_cleared)
    fixed_clear = tuple(sorted(engine.raw_to_act[idx] for idx, (_, cl) in locks.items()
                               if cl and engine.raw_to_act[idx] in type_fixed))
    # [P2 Cor. 7.1 (cor:pinned)] Active_free = Active minus T_pin, with the maps compacted onto it
    free_cells = [c for c in range(engine.n) if c not in set(pin_cells)]
    free_maps = [[free_cells.index(sym[c]) for c in free_cells] for sym in smap] if grouped else []
    # [P2 Cor. 7.2(1) (cor:clear_disabled)] cells (engine numbering) where a cleared dispenser isn't allowed (T_var^unc)
    no_clear = frozenset(engine.raw_to_act[idx] for idx in marks)

    def grid_cells(cells) -> Tuple[int, ...]:
        """Engine cells as grid indices."""
        return tuple(grid_cell[c] for c in cells)

    # The engines' own bounds only hold for Light and Kirkwood maths
    # [Warped v1.2.0 — unpapered] Brute Force on Warped uses the Warped maths; no Warped bounds exist
    warped = brute_force and L.nylium_type == WARPED
    # [P2 Prop. 11.1 (prop:exact_bounds), part 2] Exact is scored with the Exact model and pruned only by decay_bound (U_dec)
    full_eval = exact_search or warped  # score with the same maths as the outputs
    full_solver = solver_type if solver_type in (SOLVER_LIGHT, SOLVER_EXACT) else SOLVER_KIRKWOOD
    # Model options the engines' kernels don't have: every layout is then scored with the outputs' maths
    # (calc_crimson_grid with them, as calculate_fungus_distribution does). The y+1 ones have their own bounds;
    # finite post-round growth only lowers a layout's score, so the engines' static scores and bounds stay upper bounds
    post_growth = getattr(L, "post_growth_cycles", None)
    wart_occ, root_pop = bool(getattr(L, "wart_occlusion", False)), bool(getattr(L, "root_popping", False))
    # the y+1 options only change anything from the second cycle on, and not on Warped
    y1_on = not warped and uses_3d_y1(L)
    model_opts = y1_on or (not warped and post_growth is not None)
    # the boxes follow the fungi grown between cycles (Exact has no boxes: it is bounded by ``y1_decay_blocks`` alone)
    engine.y1_options = (wart_occ, root_pop) if y1_on and not exact_search else None
    # with finite post-round growth the y+1 bounds weight each cycle's foliage by its gamma_c themselves
    engine.y1_gamma = post_growth_factors(cycles, post_growth) if y1_on and post_growth is not None else None
    # what the GPU scores with when it has the model options on (the same maths as ``_crimson_full``)
    gpu_model = gpu_scoring.GpuModel(
        wart_occ and y1_on, root_pop and y1_on,
        None if post_growth is None else tuple(CRMS_FUNG_CHANCE * post_growth_factors(cycles, post_growth)),
    ) if model_opts else None
    if warped and post_growth is not None:  # Warped Brute Force: gamma_c of each cycle
        gpu_model = gpu_scoring.GpuModel(False, False, tuple(post_growth_factors(cycles, post_growth)))
    collect_cands = candidate_out is not None
    # Kirkwood is dear enough per order that scoring a set's orders all at once beats pruning them one by one.
    # Light's bounds are cheap and tight, so only Brute Force (which prunes nothing) gains there
    # [Heuristic — non-paper] all firing orders of a set scored at once; with one cycle partial orders are dropped by the U_ind bound in batch_orders ([P2 Prop. 11.1 (prop:exact_bounds)], part 1)
    # With the model options (y+1 wart occlusion / root popping, finite post-round growth) every order of a set is
    # scored with the outputs' maths at once by ``score_all_orders_y1`` (Light and Kirkwood, up to ``y1_batch_limit()``)
    # Without the model options a Light or Kirkwood search scores a set the same way when the kernel is built: all its
    # orders at once, the static model being what ``score_sets_y1`` computes with both options off (the per-leaf search
    # below it is the NumPy fallback, 2-3x slower than Brute Force at 5 dispensers)
    static_native = (BATCH_STATIC_NATIVE and not model_opts and not warped and native.available()
                     and L.nylium_type != WARPED)
    y1_batched = (model_opts or static_native) and not full_eval and 2 <= m <= y1_batch_limit()
    score_in_batches = y1_batched or (
        not full_eval and 2 <= m <= MAX_BATCH_DISPENSERS and (engine.has_pair_state or brute_force)
        and not (brute_force and model_opts) and not y1_on)
    slot = _part[0] if _part else 0

    use_linear = get_net_bm_use_linear()
    exact_3d = L.min_net_bm is not None and not use_linear
    # a bound on the 3D wart blocks from the fungi alone, which takes a moment to work out: big searches only
    warts_ub = (wart_bound(length, width, cycles) if exact_3d and not warped
                and total_subsets * min(math.factorial(m), 5040) >= WART_BOUND_FROM else None)
    # the optional C99 kernel (src/model/native) scores single orders, with or without the model options, with the same
    # numbers as the engines / ``_crimson_full`` (Light and Kirkwood, not Warped or Exact); NumPy runs when it isn't built
    native_leaf = native.available() and not warped and L.nylium_type != WARPED and full_solver != SOLVER_EXACT
    # [P2 Thm. 9.1(2) (thm:bm_filter)] O(1) Net BM pruner (sound for both linear and exact 3D modes because 3D warts <= AVG_WARTS * eta_blast * F)
    # (not with the model options: post-round growth moves fungi into compost, which can raise linear Net BM; nor where a set's
    # orders are scored together without cleared dispensers: the batched set bounds need it off, and ``net_bm_ub`` does its job)
    if BM_PRUNE and not brute_force and not full_eval and not model_opts and L.min_net_bm is not None and (
            search_cleared or fixed_clear or not y1_batched):
        engine.bm_prune = (
            linear_beta_eff(L.blast_chamber_effic),
            get_foliage_collection_effic() / FOLIAGE_PER_BM,
            float(L.min_net_bm),
        )
    # [P2 Thm. 9.1 (thm:bm_filter), Cor. 9.1 (cor:m_range)] F_inc starts at 0 (or the shared value across M) and moves only at BM-feasible leaves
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
    prefix_eq: Optional[float] = None  # prefix mode once under way: the sets' worth of positions gone through (a pruned prefix counts as the sets it skipped)
    candidate_orders: List[Tuple[float, Tuple[int, ...], Tuple[int, ...]]] = []

    def _net_bm_of(
        fungi: float, bm: float, compost: Optional[float] = None, grid: Optional[np.ndarray] = None, cl=()
    ) -> float:
        """Per-harvest Net Bone Meal for a leaf (exact 3D when ``grid`` is supplied, else linear)."""
        if fungi <= 1e-12:
            return math.nan
        bm_prod = bm
        if not warped:  # Warped scores are already net of composting
            compost = 8.0 * fungi if compost is None else compost
            bm_prod = bm - (get_foliage_collection_effic() * compost) / FOLIAGE_PER_BM
        if grid is not None and not use_linear:
            total_wb = _wart_blocks_once(
                length, width, grid, [divmod(c, width) for c in grid_cells(cl)],
                int(getattr(L, "overhead_occluded_layers", 0)),
            ) * float(L.blast_chamber_effic)
            return total_wb / WARTS_PER_BM - (bm_prod + AVG_BM_TO_GROW_FUNG * fungi)
        return linear_net_bm(fungi, bm_prod, L.blast_chamber_effic)

    def _crimson_full(disps: List[Dispenser]) -> Tuple[np.ndarray, float, np.ndarray]:
        """(foliage grid, raw bone meal, fungi grid) with the outputs' maths, model options included."""
        # [P1 Eq. 24 (eq:freal)] F_real = G x gamma / 9; with finite post-round growth
        # [P1 Eq. (eq:freal_timed)] sum over cycles of G^(c) gamma_c / 9; y+1 effects [P1 §11.1 (subsec:wart_replacement)]
        if post_growth is None:
            fg, raw_bm = calc_crimson_grid(length, width, disps, cycles, L.blocked_blocks, solver_type=full_solver,
                                           wart_occlusion=wart_occ, root_popping=root_pop)
            return fg, raw_bm, fg * crimson_fungus_chances(length, width, disps)
        fg, raw_bm, per_step = calc_crimson_grid(
            length, width, disps, cycles, L.blocked_blocks, solver_type=full_solver, return_per_step=True,
            wart_occlusion=wart_occ, root_popping=root_pop)
        chances = crimson_fungus_chances_per_cycle(length, width, disps, cycles, post_growth)
        return fg, raw_bm, np.sum(per_step * chances[None, :, :, :], axis=(0, 1))

    def _grid_for(order: Tuple[int, ...], cl_t: Tuple[int, ...]) -> np.ndarray:
        if native_leaf:
            return native.eval_order_y1(engine, order, cycles, cl_t, wart_occ and y1_on, root_pop and y1_on, post_growth, return_grid=True)[3]
        if not (full_eval or model_opts):
            return engine.eval_order(order, m, cycles, cleared_cells=cl_t, return_compost=bool(cl_t), return_grid=True)[-1]
        disps = _to_dispensers(grid_cells(order), width, set(grid_cells(cl_t)))
        if warped:
            dist = calculate_fungus_distribution(
                replace(L, disp_coords=disps, num_disps=len(disps), solver_type=full_solver)
            )
            return np.sum(dist.disp_des_fungi_grids, axis=(0, 1))
        return _crimson_full(disps)[2]

    def _meets(
        fungi: float,
        bm: float,
        compost: Optional[float] = None,
        grid: Optional[np.ndarray] = None,
        cl=(),
    ) -> bool:
        if fungi <= 1e-12:
            return False
        if L.min_net_bm is None:
            return True
        if warped:
            net_val = _net_bm_of(fungi, bm, compost, grid, cl)
            return bool(net_val >= float(L.min_net_bm))
        return _meets_bm(L, fungi, bm, compost, des_fungi_grid=grid, use_linear=use_linear,
                         cleared_cells=[divmod(c, width) for c in grid_cells(cl)], warts_ub=warts_ub)

    def _cost(
        fungi: float, bm: float, compost: Optional[float] = None, grid: Optional[np.ndarray] = None, cl=()
    ) -> float:
        """Net Bone Meal reported to LiveView."""
        return _net_bm_of(fungi, bm, compost, grid, cl)

    def to_beat() -> float:
        # [P2 Thm. 8.2 (thm:global_opt_ext)] pruning cutoff: F_inc, or the relative margin when collecting ties
        return score_to_beat(best_fungi, collect_cands)

    # [P1 Eq. (eq:gamma_c), Eq. (eq:freal_timed)] with finite post-round growth an uncleared block's foliage from
    # cycle c grows with gamma_c = 1 - 0.6^(K - c + r_pre) <= gamma_max = gamma_0, and a cleared target keeps its
    # static weight lambda_t = gamma(t)/9 on at most K fills, so for every layout
    #   F_timed <= gamma_max F_static + (1 - gamma_max) K sum_t lambda_t.
    # The engines bound F_static (Paper 02's bounds), so a static bound under this floor rules a node out.
    # (P2 §10, the paragraph after Prop. 10.3 (prop:pblock_pop_box), tightens this per cycle inside
    # Prop. 10.1 (prop:l2a_box); this scalar form is a corollary.)
    gamma_max = 1.0 if post_growth is None else 1.0 - (1.0 - FUNG_GROWTH_CHANCE) ** (cycles + max(0, int(post_growth)))
    may_clear = search_cleared or bool(fixed_clear)

    def _decay_bound(sub: Tuple[int, ...], clear: Any) -> float:
        """The placement bound that holds for every firing order: U_dec, or with the y+1 options Prop. 10.3's."""
        if y1_on:
            return engine.y1_decay_bound(sub, cycles, clear, wart_occ, root_pop)
        return engine.decay_bound(sub, cycles, clear)

    def prune_floor(sub) -> float:
        """The static score a node's bound must reach to matter (``to_beat`` without post-round growth)."""
        if post_growth is None or engine.y1_gamma is not None:
            return to_beat()
        slack = (1.0 - gamma_max) * cycles * float(np.sum(engine.cleared_growth[list(sub)])) if may_clear else 0.0
        return (to_beat() - slack) / gamma_max

    def _record_cand(f_val: float, ord_t: Tuple[int, ...], cl_t: Tuple[int, ...], cost: float) -> None:
        nonlocal best_fungi, best_order, best_cleared, candidate_orders, own_best
        # [P2 Thm. 9.1 (thm:bm_filter), part 1] F_inc only moves at BM-feasible leaves (callers check _meets first)
        if f_val > best_fungi:
            best_fungi = own_best = f_val
            best_order = ord_t
            best_cleared = cl_t
            if live is not None:
                live.best(slot, grid_cells(ord_t), f_val, grid_cells(cl_t), cost)
        # [P2 Thm. 8.2 (thm:global_opt_ext)] near-optima kept within the relative margin (1 - delta) F_inc - 1e-12
        if collect_cands and f_val >= score_to_beat(best_fungi, True) - 1e-12:
            candidate_orders.append((f_val, ord_t, cl_t))
            # [Heuristic — non-paper] memory cap on kept candidates (4000, cut to 2000)
            if len(candidate_orders) > 4000:
                cutoff = score_to_beat(best_fungi, True) - 1e-12
                candidate_orders = [c for c in candidate_orders if c[0] >= cutoff]
                if len(candidate_orders) > 4000:
                    candidate_orders.sort(key=lambda c: c[0], reverse=True)
                    candidate_orders = candidate_orders[:2000]

    def _progress() -> Tuple[int, int]:
        """(checked, total) for the progress callback: positions for BnB, layouts for Brute Force."""
        if prefix_eq is not None:
            return min(total_subsets, round(prefix_eq)), total_subsets
        if not brute_force:
            return checked_subsets, total_subsets
        if checked_subsets:  # symmetry makes the exact total unknown until the end, so project it
            finished = checked_layouts - partial_layouts
            return checked_layouts, max(checked_layouts, round(finished * total_subsets / checked_subsets))
        return checked_layouts, max(checked_layouts,
                                    total_subsets * math.factorial(m) * (2 ** m if search_cleared else 1))

    def _pruned() -> int:
        """Sets skipped; in prefix mode a pruned prefix's share is an estimate, so it is kept within the total."""
        return min(pruned_count, total_subsets) if prefix_eq is not None else pruned_count

    def _shown_cost(entry: tuple) -> float:
        """The Net Bone Meal of a ``shown`` entry, worked out only when something displays it (3D wart blocks are dear)."""
        return entry[2]() if callable(entry[2]) else entry[2]

    def _beat() -> None:
        """Show where the search is part way through a position, which can take many seconds."""
        nonlocal last_beat, last_cb_time
        now = time.perf_counter()
        # [Heuristic — non-paper] progress/live-view throttle (0.1 s)
        if now - last_beat < 0.1:
            return
        last_beat = now
        if live is not None and shown is not None:
            live.current(slot, grid_cells(shown[1]), shown[0], _shown_cost(shown), grid_cells(shown[3]))
        if _part is not None:
            me, _, shared_best, counters = _part
            shared_best.value = max(shared_best.value, best_fungi)
            counters[4 * me + 2] = checked_layouts
        if progress_callback is not None:
            progress_callback(*_progress(), best_fungi, _pruned())
            last_cb_time = now

    def _evaluate(order: Tuple[int, ...], cl_t: Tuple[int, ...]) -> Tuple[float, float, Optional[float], Optional[np.ndarray]]:
        """Return (fungi, raw_bm, compost, des_fungi_grid_or_None) for one firing order."""
        nonlocal shown
        fungi, bm, compost, grid = _score(order, cl_t)
        if shown is None or fungi > shown[0]:
            shown = (fungi, order, lambda: _cost(fungi, bm, compost, grid, cl_t), cl_t)
        _beat()
        return fungi, bm, compost, grid

    def _score(order: Tuple[int, ...], cl_t: Tuple[int, ...]) -> Tuple[float, float, Optional[float], Optional[np.ndarray]]:
        if native_leaf:
            res = native.eval_order_y1(engine, order, cycles, cl_t, wart_occ and y1_on, root_pop and y1_on, post_growth, return_grid=exact_3d)
            return res[0], res[1], (res[2] if cl_t or model_opts else None), (res[3] if exact_3d else None)
        # [P1 Eq. 13 (eq:final), P2 Eq. 1-4 (eq:kirk_Q, eq:kirk_Pe)] Light/Kirkwood point model of the engine
        if not (full_eval or model_opts):
            if cl_t:
                if exact_3d:
                    return engine.eval_order(order, m, cycles, cleared_cells=cl_t, return_compost=True, return_grid=True)
                fungi, bm, compost = engine.eval_order(order, m, cycles, cleared_cells=cl_t, return_compost=True)
                return fungi, bm, compost, None
            if exact_3d:
                fungi, bm, grid = engine.eval_order(order, m, cycles, return_grid=True)
                return fungi, bm, None, grid
            fungi, bm = engine.eval_order(order, m, cycles)
            return fungi, bm, None, None
        # [P1 Eq. 7 (eq:master)] Exact scored through calc_crimson_grid with the chosen solver
        disps = _to_dispensers(grid_cells(order), width, set(grid_cells(cl_t)))
        # [Warped v1.2.0 — unpapered] Warped fungi and net bone meal
        if warped:  # returns bone meal already net of composting
            if exact_3d:
                dist = calculate_fungus_distribution(
                    replace(L, disp_coords=disps, num_disps=len(disps), solver_type=full_solver)
                )
                return float(dist.total_des_fungi), float(dist.bm_for_prod), None, np.sum(dist.disp_des_fungi_grids, axis=(0, 1))
            fungi, net_bm = warped_calc_fung_dist(
                length, width, disps, cycles, L.blocked_blocks, get_foliage_collection_effic(),
                post_growth_cycles=post_growth,
            )
            return float(fungi), float(net_bm), None, None
        # [P1 Eq. 24 (eq:freal), Eq. 22 (eq:compost)] fungi = foliage x grown chance; compost = G_tot - F_real
        fg, raw_bm, des_grid = _crimson_full(disps)
        fungi = float(np.sum(des_grid))
        return fungi, raw_bm, float(np.sum(fg)) - fungi, des_grid if exact_3d else None

    def _try(order: Tuple[int, ...], cl_t: Tuple[int, ...], only_better: bool = False) -> bool:
        """Score one firing order and keep it if it's allowed. Returns whether it was."""
        fungi, bm, compost, grid = _evaluate(order, cl_t)
        if only_better and fungi <= best_fungi:
            return False
        # a leaf under the incumbent (less the tie margin) would change nothing, so skip the exact 3D Net BM check
        if exact_3d and fungi < to_beat() - 1e-12:
            return False
        if not _meets(fungi, bm, compost, grid, cl_t):
            return False
        _record_cand(fungi, order, cl_t, _cost(fungi, bm, compost, grid, cl_t))
        return True

    # Quick warm-start: evaluate up to 8 spread-out placements and polish the best firing order.
    # [Heuristic — non-paper] seeds and 2-opt swaps; [P2 Cor. 9.1 (cor:m_range)] only BM-feasible seeds count (_try checks)
    if total_subsets > 1 and _part is None:
        warm_list = [
            tuple(engine.raw_to_act[idx] for idx in grid_sub)
            for grid_sub in _warm_start_subsets(length, width, m, grid_maps, blocked, locks)
        ]
        for sub in warm_list:
            if _wait_if_paused(pause_event, cancel_event):
                break
            warm_clears = (fixed_clear, tuple(sorted(fixed_clear + tuple(
                c for c in sub if c not in type_fixed and c not in no_clear)))) \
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
        # [P2 Thm. 7.1 (thm:sym_blocked), parts 3-4] Stab(T) and Stab(T, C): the maps that keep T (and the cleared set) in place
        sub_set = set(sub)
        all_stab = [sym for sym in smap[1:] if all(sym[idx] in sub_set for idx in sub)]
        mask_stab = (
            all_stab
            if not c_set
            else [sym for sym in all_stab if all(sym[idx] in c_set for idx in c_set)]
        )
        if not mask_stab:
            return list(range(m)), all_stab
        # [P2 Thm. 7.1 (thm:sym_blocked), part 4] F_1(T, C) = the cells t with idx(tau(t)) >= idx(t) for every tau in Stab(T, C): the only first firing slots needed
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
        # [P2 Cor. 7.1 (cor:pinned)] only T_var (position locked + free dispensers) have a searchable cleared state
        searched = [c for c in sub if c not in type_fixed and c not in no_clear]
        count = len(searched)
        seen_masks: List[Tuple[int, ...]] = [fixed_clear]
        # Try all-cleared right after uncleared for fast high-water bound when clearing helps
        order_masks = [0, (1 << count) - 1] + [mk for mk in range(1, (1 << count) - 1)]
        for mk in order_masks:
            if mk == 0:
                continue
            cl = tuple(sorted(fixed_clear + tuple(searched[i] for i in range(count) if (mk >> i) & 1)))
            # [P2 Thm. 7.1 (thm:sym_blocked), part 3] C_can(T): keep C only if sort(tau(C)) >=_lex sort(C) for every tau in Stab(T)
            if all_stab and any(tuple(sorted(sym[idx] for idx in cl)) < cl for sym in all_stab):
                continue
            seen_masks.append(cl)
        return seen_masks

    union_gates = (_BoundGate(), _BoundGate())  # the union-clear root filter, (cost of searching a set's cleared masks)
    static_gates = (_BoundGate(), _BoundGate())  # the root bound of the static batched search, (cost of scoring a set)
    y1_gates = (_BoundGate(), _BoundGate(), _BoundGate())  # placement bound, root cascade, (cost of scoring a set)
    # Light and Kirkwood, uncleared sets: the root bound of the next ``SET_BOUND_CHUNK`` sets in one go (Light's NumPy
    # ``batch_set_bounds`` is the same bound as ``run_1box_ub``, ~30x cheaper a set; the kernel's ``light_set_bounds`` and
    # ``kirkwood_set_bounds`` are tighter), kept here until the loop reaches the set
    batch_ub = (BATCH_SET_BOUND and y1_batched and not brute_force and isinstance(engine, (_LightGridEngine, _KirkwoodGridEngine))
                and engine.bm_prune is None)
    native_ub = (batch_ub and native.available() and m <= native.MAX_DISPENSERS
                 and (native.NATIVE_KIRKWOOD_BOUND if engine.has_pair_state else native.NATIVE_LIGHT_BOUND))
    if batch_ub and not native_ub and not isinstance(engine, _LightGridEngine):
        batch_ub = False  # Kirkwood has only the native set bound
    set_ub: dict = {}
    net_dead: set = set()  # sets that can't make the Net Bone Meal minimum (see ``_with_net_bound``)
    ub_gate = _BoundGate()
    # Partial-layout Branch-and-Bound: Light, uncleared, unpinned sets, bounded as prefixes by the kernel (see ``PREFIX_MIN_SETS``).
    # Post-round growth without the y+1 options moves the floor with the set, which a prefix doesn't have: flat then
    prefix_mode = (batch_ub and native_ub and isinstance(engine, _LightGridEngine) and FORCE_PARTIAL_BNB is not False
                   and not search_cleared and not fixed_clear and not grouped and m >= 2
                   and getattr(native, "NATIVE_LIGHT_PREFIX_BOUND", False) and hasattr(native, "light_prefix_bounds")
                   and (post_growth is None or engine.y1_gamma is not None)
                   and (FORCE_PARTIAL_BNB or total_subsets >= PREFIX_MIN_SETS or total_subsets > MOST_ORDERED))
    prefix_r = 2 if m >= 6 else 1  # cells left to add: the prefix has m - prefix_r
    prefix_stats = PREFIX_STATS
    prefix_stats.clear()

    first_tables: dict = {}  # (m, first slots) -> the orders starting with one of them

    def _orders_to_score(sub: Tuple[int, ...], first_choices: List[int]) -> np.ndarray:
        """The firing orders of ``sub`` (positions) a search scores: the first slot in F_1, and for Light Branch-and-Bound
        only the smallest of each class of orders that differ by swaps of dispensers with disjoint windows. (F_1 takes
        the smallest block of each class of symmetric placements, so the smallest order of a class of both kinds
        starts with one, and every class is kept.)"""
        first = tuple(int(k) for k in first_choices)
        # on a platform up to 5 blocks each way every window meets every other
        if TRACE_POR and solver_type == SOLVER_LIGHT and not brute_force and m >= 3 and (
                engine.length > 5 or engine.width > 5):
            wins = engine.s_cell[list(sub)] > 0.0
            depend = (wins.astype(np.float32) @ wins.T.astype(np.float32)) > 0.0
            if not depend.all():
                label = np.argsort(np.argsort(np.asarray(sub))).astype(np.intp)
                return _trace_orders(depend, label, first)
        every = _all_permutations(m)
        if len(first) == m:
            return every
        if m > 8:  # (9! rows a table, not kept)
            return every[np.isin(every[:, 0], first)]
        if (m, first) not in first_tables:
            first_tables[(m, first)] = every[np.isin(every[:, 0], first)]
        return first_tables[(m, first)]

    def _search_set_y1(
        sub: Tuple[int, ...], cl_t: Tuple[int, ...], first_choices: List[int], clear: Any
    ) -> bool:
        """Every firing order of ``sub`` with the model options, scored at once with the outputs' maths
        (``score_all_orders_y1``). The best ones are then run through ``_try``, which scores them one by one the way
        the outputs do (and builds the per-block grid for the exact 3D Net BM check), so what is kept is exactly
        what the per-leaf search would keep. Returns whether the set was pruned without scoring."""
        nonlocal shown
        ub_known = None if clear is not None else set_ub.get(sub)
        if ub_known is not None and ub_known < prune_floor(sub) - 1e-12:
            return True
        if not brute_force and ub_known is None:
            # the placement bound holds for every firing order and is cheap; the root cascade is dearer.
            # Each is only computed while it saves more scoring than it costs (``_BoundGate``)
            if y1_gates[0].worth(y1_gates[2]):
                began = time.perf_counter()
                pruned = _decay_bound(sub, clear) < prune_floor(sub) - 1e-12
                y1_gates[0].record(time.perf_counter() - began, pruned)
                if pruned:
                    return True
            if y1_gates[1].worth(y1_gates[2]):
                began = time.perf_counter()
                pruned = engine.run_1box_ub(engine.fresh_box(m), list(sub), m, 0, cycles, clear) < prune_floor(sub) - 1e-12
                y1_gates[1].record(time.perf_counter() - began, pruned)
                if pruned:
                    return True
        if _wait_if_paused(pause_event, cancel_event):
            return False
        began = time.perf_counter()
        # with the kernel, the orders to score are chosen here (no firing tree is built for any m)
        table = _orders_to_score(sub, first_choices) if native.available() else None
        orders, fungi, raw_bm, compost = score_all_orders_y1(
            engine, sub, cycles, cl_t, wart_occlusion=wart_occ and model_opts, root_popping=root_pop and model_opts,
            post_growth_cycles=post_growth, first_choices=first_choices, orders=table,
            # a row that can't reach the incumbent even with the most the last cycle could add is left out (Brute
            # Force keeps every row); its fungi is -inf
            floor=None if brute_force else to_beat())
        if not fungi.size:
            return False
        top = int(np.argmax(fungi))
        if not np.isfinite(fungi[top]):
            y1_gates[2].record(time.perf_counter() - began, True)
            return True
        if shown is None or fungi[top] > shown[0]:
            shown = (float(fungi[top]), tuple(orders[top].tolist()),
                     lambda: _cost(float(fungi[top]), float(raw_bm[top]), float(compost[top])), cl_t)
        # the scores are exact to ~1e-14, so anything within 1e-12 of the incumbent is run through the per-order maths
        bar = to_beat() - 1e-12
        ok = fungi >= bar
        if L.min_net_bm is not None:
            # an upper bound, loosened by 1e-9 so only _meets decides a borderline order (rows left out aren't finite)
            rows = np.flatnonzero(ok)
            bm_prod = raw_bm[rows] - (get_foliage_collection_effic() * compost[rows]) / FOLIAGE_PER_BM
            ok[rows] = most_net_bm(fungi[rows], bm_prod, L.blast_chamber_effic, warts_ub) >= float(L.min_net_bm) - 1e-9
        for idx_c in np.flatnonzero(ok)[np.argsort(-fungi[ok], kind="stable")].tolist():
            if fungi[idx_c] < to_beat() - 1e-12:
                break
            if _wait_if_paused(pause_event, cancel_event):
                return False
            _try(tuple(orders[idx_c].tolist()), cl_t)
        y1_gates[2].record(time.perf_counter() - began, True)  # what scoring a set costs
        return False

    def _search_fixed_mask(
        sub: Tuple[int, ...],
        cl_t: Tuple[int, ...],
        first_choices: List[int],
    ) -> bool:
        """Search all permutations of `sub` for a fixed cleared cell set `cl_t`."""
        nonlocal shown
        # [P2 Prop. 8.1 (prop:fixed_clear_box)] one fixed cleared set: Clear^box with no union
        clear = (frozenset(cl_t), False) if cl_t else None
        if y1_batched:
            return _search_set_y1(sub, cl_t, first_choices, clear)
        if score_in_batches:
            if not brute_force and static_gates[0].worth(static_gates[1]):
                # [P2 Sec. 4 Stage 1 (sec:bound), Thm. 8.2 (thm:global_opt_ext)] root 1-Box bound; prune under F_inc - 1e-12
                # (only while it saves more scoring than it costs: Kirkwood's costs ~0.5 ms a set and rules out few)
                began = time.perf_counter()
                pruned = engine.run_1box_ub(engine.fresh_box(m), list(sub), m, 0, cycles, clear) < prune_floor(sub) - 1e-12
                static_gates[0].record(time.perf_counter() - began, pruned)
                if pruned:
                    return True
            if _wait_if_paused(pause_event, cancel_event):
                return False
            scoring_began = time.perf_counter()
            # layouts tying with the best are kept as candidates
            floor = 0.0 if brute_force else prune_floor(sub)
            # [Heuristic — non-paper] every firing order of the set scored at once (see batch_orders); no bound below the root
            orders, fungi, raw_bm, compost = score_all_orders(
                engine, sub, cycles, cl_t, first_choices=first_choices, beat=floor, return_compost=True
            )
            static_gates[1].record(time.perf_counter() - scoring_began, True)  # what scoring a set costs
            if not fungi.size:
                return False
            if model_opts:
                # [P1 Eq. (eq:freal_timed)] gamma_c <= 1 and G^(c) is unchanged, so each order's static score bounds
                # its post-round one: rescore with that maths, best static first, until none can beat the best
                for idx_c in np.argsort(-fungi, kind="stable").tolist():
                    if fungi[idx_c] < prune_floor(sub) - 1e-12:
                        break
                    if _wait_if_paused(pause_event, cancel_event):
                        return False
                    _try(tuple(orders[idx_c].tolist()), cl_t)
                return False
            top = int(np.argmax(fungi))
            if shown is None or fungi[top] > shown[0]:
                shown = (float(fungi[top]), tuple(orders[top].tolist()),
                         _cost(float(fungi[top]), float(raw_bm[top]), float(compost[top])), cl_t)
            # Leaf Net Bone Meal filter (linear upper bound first, then exact 3D on incumbent-beating leaves)
            allowed = _meets_bm_many(L, fungi, raw_bm, compost, warts_ub)
            if allowed.any():
                if not exact_3d:
                    top = int(np.argmax(np.where(allowed, fungi, -np.inf)))
                    _record_cand(float(fungi[top]), tuple(orders[top].tolist()), cl_t,
                                 _cost(float(fungi[top]), float(raw_bm[top]), float(compost[top])))
                else:
                    cutoff = 0.0 if best_order is None else (to_beat() - 1e-12)
                    cands = np.flatnonzero(allowed & (fungi >= cutoff))
                    if cands.size:
                        cands = cands[np.argsort(-fungi[cands], kind="stable")]
                        for idx_c in cands.tolist():
                            f_val = float(fungi[idx_c])
                            if best_order is not None and f_val < to_beat() - 1e-12:
                                break
                            ord_t = tuple(orders[idx_c].tolist())
                            grid = _grid_for(ord_t, cl_t)
                            net_val = _net_bm_of(f_val, float(raw_bm[idx_c]), float(compost[idx_c]), grid, cl_t)
                            if net_val >= float(L.min_net_bm):
                                _record_cand(f_val, ord_t, cl_t, net_val)
                                if not collect_cands:
                                    break
            return False

        # [P2 Prop. 11.1 (prop:exact_bounds), part 2] Exact: decay_bound (U_dec) is the only prune; every first slot in F_1 is enumerated ([P2 Thm. 7.1 (thm:sym_blocked)], part 4)
        if full_eval or (brute_force and (cl_t or model_opts)):
            if not brute_force and _decay_bound(sub, clear) < prune_floor(sub) - 1e-12:
                return True
            for first in first_choices:
                others = sub[:first] + sub[first + 1:]
                for rest in itertools.permutations(others):
                    if _wait_if_paused(pause_event, cancel_event):
                        return False
                    _try((sub[first],) + rest, cl_t)
            return False

        # [P2 Lem. C.1 (lem:box_valid), part 2] start from the all-ones box
        fresh = engine.fresh_box(m)
        s_list = list(sub)
        if m == 1:
            _try(sub, cl_t)
            return False

        if not brute_force:
            threshold = prune_floor(sub)
            # the y+1 options: the placement bound first, which is cheap and holds for every order
            if y1_on and _decay_bound(sub, clear) < threshold - 1e-12:
                return True
            # [P2 Sec. 4 (sec:bound), Thm. 8.2 (thm:global_opt_ext)] root cascade (h = 0, with Pair-Split); prune when U < F_inc - 1e-12
            root_ub = engine.upper_bound_fast(
                fresh, s_list, m, 0, cycles, threshold, allow_split=True, clear=clear
            )
            if root_ub < threshold - 1e-12:
                return True

        cur_order = list(sub)
        # the boxes of the y+1 options cost more than they save below the root until there are many firing orders
        node_bounds = not brute_force and not (
            y1_on and m < Y1_NODE_BOUNDS_FROM.get(solver_type, Y1_NODE_BOUNDS_FROM_DEFAULT))

        def dfs(h: int, st: Any, pref_bm: float) -> None:
            if _wait_if_paused(pause_event, cancel_event):
                return

            # [P2 Sec. 4 (sec:bound)] with R = 1 left the order is complete: a leaf
            if h >= m - 1:
                leaf_order = tuple(cur_order)
                nonlocal shown
                # [P2 Eq. 1-4 (eq:kirk_Q, eq:kirk_Pe)] K = 1 with an exact prefix: the last firing is evaluated in closed form
                if cycles == 1 and st.is_exact and not model_opts and not cl_t:
                    if exact_3d:
                        f, raw_bm, grid = engine.eval_1cycle_leaf(cur_order, m, st, pref_bm, return_grid=True)
                    else:
                        f, raw_bm = engine.eval_1cycle_leaf(cur_order, m, st, pref_bm)
                        grid = None
                    if shown is None or f > shown[0]:
                        shown = (f, leaf_order, lambda: _cost(f, raw_bm, None, grid, cl_t), cl_t)
                    _beat()
                    if (best_order is None or f >= to_beat() - 1e-12) and _meets(f, raw_bm, None, grid, cl_t):
                        _record_cand(f, leaf_order, cl_t, _cost(f, raw_bm, None, grid, cl_t))
                else:
                    _try(leaf_order, cl_t)
                return

            # [P2 Thm. B.1 (thm:opt), Prop. B.3 (lem:subset_dp)] a prefix node is pruned when U(pi_1:h, R) < F_inc - 1e-12:
            # below the root that is the Stage 1 bound of the child, which its parent already checked (below) against the
            # same incumbent just before descending, so it isn't computed twice

            # [P2 Thm. 7.1 (thm:sym_blocked), part 4] the first slot is restricted to F_1(T, C)
            pos_candidates = first_choices if h == 0 else range(h, m)
            if h < m - 2:
                children = []
                for idx in pos_candidates:
                    cur_order[h], cur_order[idx] = cur_order[idx], cur_order[h]
                    nxt_st = st.copy()
                    engine.swap_rows(nxt_st, h, idx)
                    # [P2 Eq. 13 (eq:bm_feas)] B_raw += Q(t_d) (the prefix part of B_raw)
                    nxt_bm = pref_bm + float(nxt_st.q_lb[cur_order[h]])
                    engine.exact_step_box(cur_order, m, h, nxt_st)
                    thr = prune_floor(sub)
                    # [P2 Sec. 4 Stage 1 (sec:bound), Prop. B.3 (lem:subset_dp)] child bound with the prefix extended by one dispenser
                    c_ub = engine.run_1box_ub(nxt_st, cur_order, m, h + 1, cycles, clear) if node_bounds else math.inf
                    if brute_force or c_ub >= thr - 1e-12:
                        children.append((c_ub, cur_order[h], nxt_st, nxt_bm))
                    cur_order[h], cur_order[idx] = cur_order[idx], cur_order[h]

                # [Heuristic — non-paper] best bound first, so the incumbent rises early
                children.sort(key=lambda item: item[0], reverse=True)
                for c_ub, picked_cell, nxt_st, nxt_bm in children:
                    if _wait_if_paused(pause_event, cancel_event):
                        return
                    # [P2 Thm. 8.2 (thm:global_opt_ext)] children are sorted by bound, so every later one is under F_inc too
                    if not brute_force and c_ub < prune_floor(sub) - 1e-12:
                        break
                    swap_i = cur_order.index(picked_cell, h)
                    cur_order[h], cur_order[swap_i] = cur_order[swap_i], cur_order[h]
                    dfs(h + 1, nxt_st, nxt_bm)
                    cur_order[h], cur_order[swap_i] = cur_order[swap_i], cur_order[h]
            else:
                # [Heuristic — non-paper] the last two slots are expanded to leaves without a bound
                for idx in pos_candidates:
                    if _wait_if_paused(pause_event, cancel_event):
                        return
                    cur_order[h], cur_order[idx] = cur_order[idx], cur_order[h]
                    nxt_st = st.copy()
                    engine.swap_rows(nxt_st, h, idx)
                    # [P2 Eq. 13 (eq:bm_feas)] B_raw += Q(t_d) (the prefix part of B_raw)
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
        # [P2 Thm. 8.1 (thm:union_clear), part 3; Cor. 7.2(2) (cor:clear_disabled)] pinned/clear-disabled partial union_clear:
        # T_pin^clr cleared exactly, T_pin^unclr and T_var^unc (no_clear) not inflated, only T_var^clr inflated
        union = (frozenset(fixed_clear), frozenset(c for c in sub if c not in type_fixed and c not in no_clear)) \
            if (locks or marks) else (frozenset(), True)
        # [P2 Prop. 11.1 (prop:exact_bounds), part 2] Exact: under union_clear u_d = 1 for all, so U_dec reduces to U_ind(T, empty)
        if full_eval:
            bound = _decay_bound(sub, union)
        elif y1_on and _decay_bound(sub, union) < prune_floor(sub) - 1e-12:
            return True
        elif UNION_FILTER == "full":
            # [P2 Table 5 (tab:bnb_cleared_blocked)] ufull: Stages 1-3 on the union box
            bound = engine.upper_bound_fast(engine.fresh_box(m), list(sub), m, 0, cycles, prune_floor(sub),
                                            allow_split=True, clear=union)
        else:
            # [P2 Table 5 (tab:bnb_cleared_blocked)] u1box: Stage 1 only
            bound = engine.run_1box_ub(engine.fresh_box(m), list(sub), m, 0, cycles, union)
        # [P2 Thm. 8.2 (thm:global_opt_ext)] root filter: skip T when U_union(T) < F_inc (K >= 2)
        return bound < prune_floor(sub) - 1e-12

    def _search_subset(sub: Tuple[int, ...]) -> bool:
        """Run BnB over permutations (and cleared masks if enabled) of `sub`."""
        nonlocal checked_layouts, partial_layouts
        sub_set = set(sub)
        all_stab = [sym for sym in smap[1:] if all(sym[idx] in sub_set for idx in sub)]

        # [P2 Thm. 8.2 (thm:global_opt_ext)] (ii) optional union_clear root filter, K >= 2; m >= 2 because Stage 1 needs R >= 2 ([P2 Sec. 4 (sec:bound)])
        # (only while it saves more scoring than it costs: with few dispensers it rarely rules a set out)
        if search_cleared and not brute_force and m >= 2 and UNION_FILTER != "off" and union_gates[0].worth(union_gates[1]):
            began = time.perf_counter()
            pruned = _union_filter(sub)
            union_gates[0].record(time.perf_counter() - began, pruned)
            if pruned:
                return True  # no choice of cleared dispensers could do it
        searching_began = time.perf_counter()
        all_pruned = True
        for cl_t in _canonical_cleared_masks(sub, all_stab):
            if _wait_if_paused(pause_event, cancel_event):
                break
            # [P2 Thm. 8.2 (thm:global_opt_ext)] (iii) every canonical cleared mask C in C_can(T) (or the single fixed mask), (iv) first slot in F_1(T, C)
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
        union_gates[1].record(time.perf_counter() - searching_began, True)  # what searching a set's masks costs
        return all_pruned

    def _record_kept(sub: Tuple[int, ...], cl_t: Tuple[int, ...], positions: np.ndarray,
                     scores: Optional[np.ndarray] = None) -> None:
        """Score exactly the orders of ``sub`` (with ``cl_t`` cleared) that the GPU's float32 results couldn't rule out."""
        first_choices, _ = _stabilizer_first_choices(sub, set(cl_t))
        # [Heuristic — non-paper] GPU float32 screening, then exact float64 rescoring of what can't be ruled out
        # [P2 Thm. 7.1 (thm:sym_blocked), part 4] first slot in F_1: the rest are mirror images
        wanted = np.isin(positions[:, 0], first_choices)  # the rest are mirror images
        positions = positions[wanted]
        if model_opts or warped:
            # the GPU scored them with the outputs' maths, so best first: each is scored again with it, and the
            # rest can't beat the best once the GPU's score (less its float32 error) is under it
            best_first = np.argsort(-scores[wanted], kind="stable")
            for idx_c in best_first.tolist():
                if scores[wanted][idx_c] < to_beat() - gpu_scoring.EPS_F:
                    break
                if _wait_if_paused(pause_event, cancel_event):
                    return
                _try(tuple(sub[k] for k in positions[idx_c].tolist()), cl_t)
            return
        if len(positions) > gpu_scoring.MAX_KEPT:
            if m <= MAX_BATCH_DISPENSERS:
                _search_fixed_mask(sub, cl_t, first_choices)
                return
            positions = _narrow_on_gpu(sub, cl_t, positions)[0]
        if not exact_3d:
            found = None
            for row in positions.tolist():
                order = tuple(sub[k] for k in row)
                fungi, raw_bm, compost = engine.eval_order(order, m, cycles, cleared_cells=cl_t, return_compost=True)
                if _meets(fungi, raw_bm, compost, None, cl_t) and (found is None or fungi > found[0]):
                    found = (fungi, order, raw_bm, compost)
            if found is not None:
                _record_cand(found[0], found[1], cl_t, _cost(found[0], found[2], found[3], None, cl_t))
            return

        # In exact 3D mode: score candidates, sort descending by fungi, and check 3D until a winner is found
        scored = []
        for row in positions.tolist():
            order = tuple(sub[k] for k in row)
            fungi, raw_bm, compost, grid = engine.eval_order(
                order, m, cycles, cleared_cells=cl_t, return_compost=True, return_grid=True)
            if _meets_bm(L, fungi, raw_bm, compost, use_linear=True):
                scored.append((fungi, order, raw_bm, compost, grid))
        scored.sort(key=lambda item: item[0], reverse=True)
        for fungi, order, raw_bm, compost, grid in scored:
            if best_order is not None and fungi < to_beat() - 1e-12:
                break
            net_val = _net_bm_of(fungi, raw_bm, compost, grid, cl_t)
            if net_val >= float(L.min_net_bm):
                _record_cand(fungi, order, cl_t, net_val)
                if not collect_cands:
                    break

    def _narrow_on_gpu(sub: Tuple[int, ...], cl_t: Tuple[int, ...], positions: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
        """Too many orders to score one by one, and too many dispensers for the CPU to score them all at
        once: pick out the best allowed ones with the GPU at full precision. Returns them and their scores."""
        fungi, raw_bm, final_orders, compost = gpu_scoring.score_sets(
            np.array([sub], dtype=np.int32), m, (length, width), cycles, np.float64, gpu_model, True,
            np.array([[c in cl_t for c in sub]]), blocked, use_light
        )
        base = m ** np.arange(m)
        wanted = np.flatnonzero(np.isin(final_orders @ base, positions @ base))
        wanted = wanted[_meets_bm_many(L, fungi[0, wanted], raw_bm[0, wanted], compost[0, wanted])]
        order_idx = np.argsort(-fungi[0, wanted], kind="stable")
        if not exact_3d:
            order_idx = order_idx[:gpu_scoring.MAX_KEPT]
        return final_orders[wanted[order_idx]], fungi[0, wanted[order_idx]]

    def _every_position() -> Iterator[Tuple[int, ...]]:
        """Every position to search, in grid order: the locked cells and each placement of the others."""
        # [P2 Thm. 7.1 (thm:sym_blocked), part 2] T_can positions; with pins, canonical free subsets under G_B,pin plus the pinned cells ([P2 Cor. 7.1 (cor:pinned)])
        if not grouped:
            yield from _iter_canonical(engine.n, m, smap)
        elif m == m_pin:
            yield tuple(pin_cells)
        else:
            for free in _iter_canonical(len(free_cells), m - m_pin, free_maps):
                yield tuple(sorted([free_cells[k] for k in free] + pin_cells))

    def _locked_spread_order() -> Optional[np.ndarray]:
        """``_spread_order`` with the locked cells in every position."""
        # [Heuristic — non-paper] most-reach-first order with the pinned cells in every set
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

    def _with_set_bounds(positions: Iterator[Tuple[int, ...]]) -> Iterator[Tuple[int, ...]]:
        """``positions`` unchanged, with ``set_ub`` holding the root 1-box bound of the sets of the chunk about to be
        searched (only the ones this process takes, and only while the bound rules out enough sets to pay)."""
        pos = 0
        prev = None
        while True:
            chunk = [tuple(int(c) for c in sub) for sub in itertools.islice(positions, SET_BOUND_CHUNK)]
            if not chunk:
                return
            set_ub.clear()
            if prev is not None:  # how many sets the last chunk's bounds rule out at the incumbent now
                ub_gate.record(prev[0], float(np.mean(prev[1] < prune_floor(chunk[0]) - 1e-12)))
                prev = None
            mine = [i for i in range(len(chunk))
                    if _part is None or prefix_mode or ((pos + i) // PARALLEL_CHUNK) % _part[1] == _part[0]]
            if mine and ub_gate.worth(y1_gates[2]):
                began = time.perf_counter()
                rows = np.array([chunk[i] for i in mine], dtype=np.intp)
                if native_ub:
                    # the C99 set bound (Light: per-block subset DP; Kirkwood: the pair box of Stage 1; both with the
                    # conservation of the foliage on a block and Abel summation of the cycles), ~microseconds a set
                    bound = native.kirkwood_set_bounds if engine.has_pair_state else native.light_set_bounds
                    vals = bound(engine, rows, cycles, wart_occ and y1_on, root_pop and y1_on,
                                 post_growth, y1=engine.y1_options is not None, threads=1)
                else:
                    vals = engine.batch_set_bounds(rows, cycles)
                prev = ((time.perf_counter() - began) / len(mine), vals)
                for i, val in zip(mine, vals.tolist()):
                    set_ub[chunk[i]] = val
            pos += len(chunk)
            yield from chunk

    def _with_net_bound(positions: Iterator[Tuple[int, ...]]) -> Iterator[Tuple[int, ...]]:
        """``positions`` unchanged, with ``net_dead`` holding the ones of the chunk about to be searched that can't make the
        Net Bone Meal minimum in any firing order, so a minimum nothing can reach is found out without scoring them."""
        eta_per_foliage = get_foliage_collection_effic() / FOLIAGE_PER_BM
        least_gamma = 1.0 if post_growth is None else float(np.min(post_growth_factors(cycles, post_growth)))
        effic, cost = float(L.blast_chamber_effic), AVG_BM_TO_GROW_FUNG + eta_per_foliage

        def income(fungi: np.ndarray) -> np.ndarray:
            if warts_ub is not None:
                return warts_ub.most_income(fungi, effic, cost)
            return max(0.0, AVG_WARTS * effic / WARTS_PER_BM - cost) * fungi

        set_bound = None  # the kernel's bound on a set's fungi, where there is one
        if native.available() and not full_eval and m <= native.MAX_DISPENSERS:
            if engine.has_pair_state:
                set_bound = native.kirkwood_set_bounds if native.NATIVE_KIRKWOOD_BOUND else None
            else:
                set_bound = native.light_set_bounds if native.NATIVE_LIGHT_BOUND else None
        pos = 0
        while True:
            chunk = list(itertools.islice(positions, NET_BOUND_CHUNK))
            if not chunk:
                return
            net_dead.clear()
            mine = [sub for i, sub in enumerate(chunk)
                    if _part is None or prefix_mode or ((pos + i) // PARALLEL_CHUNK) % _part[1] == _part[0]]
            if mine:
                rows, may_clear = np.array(mine, dtype=np.intp), search_cleared or bool(fixed_clear)
                fungi_ub = None
                if set_bound is not None and not may_clear:
                    fungi_ub = set_bound(engine, rows, cycles, wart_occ and y1_on, root_pop and y1_on, post_growth,
                                         y1=engine.y1_options is not None, threads=1)
                most = engine.net_bm_ub(rows, cycles, wart_occ and y1_on, root_pop and y1_on, may_clear, income,
                                        eta_per_foliage, fungi_ub, least_gamma)
                if prefix_mode and fungi_ub is not None:  # this chunk can hold sets of slices whose bounds are gone already
                    set_ub.update(zip(mine, fungi_ub.tolist()))
                net_dead.update(sub for sub, net in zip(mine, most.tolist()) if net < float(L.min_net_bm) - 1e-9)
            pos += len(chunk)
            yield from chunk

    def _prefix_positions() -> Iterator[Tuple[int, ...]]:
        """Prefix Branch-and-Bound: the canonical sets of the prefixes that can still beat the incumbent. The prefixes
        (the first ``m - prefix_r`` cells of a set) are bounded for every way of adding the rest in batches; one whose bound
        is under ``to_beat()`` (the same cutoff as the set bounds, ``- 1e-12``, so ties are kept as ever) is dropped with its
        sets unlisted. A process takes every few blocks of prefixes (``PREFIX_DEAL``)."""
        nonlocal best_fungi, prefix_eq, pruned_count, last_cb_time
        stop = lambda: _wait_if_paused(pause_event, cancel_event)
        prefix_eq = 0.0
        smap_arr = np.array(smap, dtype=np.int32)
        found = canonical_prefixes(smap_arr, m, prefix_r, stop)
        if found is None:
            return
        prefixes, ways = found
        scale = total_subsets / max(1, int(ways.sum()))  # sets a way stands for, for the progress
        # most spread out first, as the flat search goes, so the incumbent rises early
        reach = (1.0 - np.prod(1.0 - engine.s_cell[prefixes], axis=1) ** cycles).sum(axis=1)
        order = np.argsort(-reach.round(9), kind="stable")
        prefixes, ways = prefixes[order], ways[order]
        if _part is not None:
            mine = (np.arange(len(prefixes)) // PREFIX_DEAL) % _part[1] == _part[0]
            prefixes, ways = prefixes[mine], ways[mine]
        blocked_cells = sorted(blocked)
        y1 = engine.y1_options is not None
        prefix_stats.update(prefixes=len(prefixes), pruned_prefixes=0, listed=0, bound_seconds=0.0, set_bound_seconds=0.0)
        for lo in range(0, len(prefixes), PREFIX_CHUNK):
            if stop():
                return
            if _part is not None:
                best_fungi = max(best_fungi, _part[2].value)
            chunk, chunk_ways = prefixes[lo:lo + PREFIX_CHUNK], ways[lo:lo + PREFIX_CHUNK]
            began = time.perf_counter()
            bounds = native.light_prefix_bounds(
                length, width, blocked_cells, cycles, wart_occ and y1_on, root_pop and y1_on, chunk, m,
                prefix_r, post_growth if y1 else None, nthreads=1 if _part is not None else None)
            if bounds is None:  # a library without the prefix bound: nothing is dropped
                bounds = np.full(len(chunk), np.inf)
            prefix_stats["bound_seconds"] += time.perf_counter() - began
            # [P2 Thm. 8.2 (thm:global_opt_ext)] the set bounds' cutoff, here for every completion of the prefix at once
            dead = bounds < to_beat() - 1e-12
            prefix_stats["pruned_prefixes"] += int(dead.sum())
            pruned_count += int(chunk_ways[dead].sum() * scale)
            alive, alive_ways = chunk[~dead], chunk_ways[~dead]
            for sets in prefix_children(alive, alive_ways, smap_arr, prefix_r, stop):
                if not len(sets):
                    continue
                prefix_stats["listed"] += len(sets)
                reach = (1.0 - np.prod(1.0 - engine.s_cell[sets], axis=1) ** cycles).sum(axis=1)
                sets = sets[np.argsort(-reach.round(9), kind="stable")]
                # the root bound of every set, in one call of the kernel: a set under the incumbent is never handed on
                began = time.perf_counter()
                vals = native.light_set_bounds(engine, sets, cycles, wart_occ and y1_on, root_pop and y1_on, post_growth,
                                               y1=y1, threads=1 if _part is not None else None)
                prefix_stats["set_bound_seconds"] += time.perf_counter() - began
                for at in range(0, len(sets), PREFIX_SLICE):  # the incumbent rises as these are searched, so cut again each slice
                    if _part is not None:
                        best_fungi = max(best_fungi, _part[2].value)
                    part_vals = vals[at:at + PREFIX_SLICE]
                    live = ~(part_vals < to_beat() - 1e-12)
                    pruned_count += int(len(part_vals) - live.sum())
                    set_ub.clear()
                    for sub, val in zip(map(tuple, sets[at:at + PREFIX_SLICE][live].tolist()), part_vals[live].tolist()):
                        set_ub[sub] = val
                        yield sub
            prefix_eq += float(chunk_ways.sum()) * scale
            now = time.perf_counter()
            if progress_callback is not None and now - last_cb_time >= 0.05:
                progress_callback(*_progress(), best_fungi, _pruned())
                last_cb_time = now
        prefix_eq = float(total_subsets) if _part is None else prefix_eq

    def _in_order() -> Iterator[Tuple[int, ...]]:
        """The positions for Branch-and-Bound to search, most spread out first (sorted once)."""
        # [Heuristic — non-paper] positions sorted once and shared with the processes
        nonlocal _ordered
        if _ordered is None and _part is None:
            if locks:
                _ordered = _locked_spread_order()
            else:
                _ordered = _spread_order(engine, np.array(smap, dtype=np.int32), m, cycles, total_subsets,
                                         stop=lambda: _wait_if_paused(pause_event, cancel_event))
        return _every_position() if _ordered is None else _rows(_ordered)

    def _search_on_gpu() -> bool:
        """Score every set of positions (with each of its cleared choices) on the GPU. False if it couldn't, leaving
        it to the CPU."""
        nonlocal checked_subsets, checked_layouts
        beta_eff = linear_beta_eff(L.blast_chamber_effic)
        min_net_bm = L.min_net_bm
        compost_to_bm = get_foliage_collection_effic() / FOLIAGE_PER_BM
        try:
            if brute_force:
                subsets = _every_position() if (grouped or blocked) else iter_canonical_subsets(length, width, m)
            else:
                subsets = _in_order()
            subsets = iter(subsets)
            # [Heuristic — non-paper] GPU chunk sizing by timing (pause/cancel latency, Windows driver reset)
            most = gpu_scoring.max_chunk_sets(m, engine.n)
            # 9 and 10 dispensers: a set is 0.5 s / 5 s of Kirkwood, so start with one set and let the timing grow it
            size = min(64, most) if m < 9 else 1
            # in passes there's a large fixed cost per chunk, so small chunks would waste most of it
            quick, slow = (0.6, 1.5) if m > gpu_scoring.PASS_DISPENSERS else (0.25, 0.6)
            while not _wait_if_paused(pause_event, cancel_event):
                # each set with each of its cleared choices (a set of its own for the GPU), a chunk's worth
                pulled, jobs = 0, []
                while len(jobs) < size:
                    sub = next(subsets, None)
                    if sub is None:
                        break
                    pulled += 1
                    if search_cleared:
                        sub_set = set(sub)
                        stab = [sym for sym in smap[1:] if all(sym[idx] in sub_set for idx in sub)]
                        jobs.extend((sub, cl_t) for cl_t in _canonical_cleared_masks(sub, stab))
                    else:
                        jobs.append((sub, fixed_clear))
                if not pulled:
                    break
                for start in range(0, len(jobs), most):
                    batch = jobs[start:start + most]
                    cells = np.array([sub for sub, _ in batch], dtype=np.int32)
                    clear = np.array([[c in cl_t for c in sub] for sub, cl_t in batch]) if may_clear else None
                    began = time.perf_counter()
                    fungi, raw_bm, final_orders, compost = gpu_scoring.score_sets(
                        cells, m, (length, width), cycles, model=gpu_model, with_compost=True, clear=clear,
                        blocked=blocked, light=use_light, warped=warped,
                        cancel=cancel_event.is_set if cancel_event is not None else None,
                    )
                    if warped:  # Warped's bone meal is net of composting already, whatever its foliage composts to
                        raw_bm, compost = raw_bm - compost_to_bm * compost, np.zeros_like(compost)
                    taken = time.perf_counter() - began
                    # chunks short enough to pause or cancel promptly (and for Windows not to reset the GPU)
                    if taken < quick:
                        size = min(size * 2, most)
                    elif taken > slow:
                        size = max(1, size // 2)

                    floor = 0.0 if brute_force else to_beat()
                    # [Heuristic — non-paper] float32 screen against the incumbent (relative margin when collecting ties, [P2 Thm. 8.2 (thm:global_opt_ext)])
                    keep = gpu_scoring.screen_orders(
                        fungi, raw_bm, floor, collect_cands, 0.0, beta_eff, min_net_bm, exact_3d=exact_3d,
                        compost_bm=compost_to_bm * compost,
                    )
                    for row in np.flatnonzero(keep.any(axis=1)):
                        if _wait_if_paused(pause_event, cancel_event):
                            return True
                        _record_kept(batch[row][0], batch[row][1], final_orders[keep[row]], fungi[row][keep[row]])
                    if brute_force:
                        for sub, cl_t in batch:
                            checked_layouts += len(_stabilizer_first_choices(sub, set(cl_t))[0]) * math.factorial(m - 1)
                    if live is not None:
                        top = int(np.argmax(fungi[-1]))
                        f, bm = float(fungi[-1, top]), float(raw_bm[-1, top])
                        last_sub, last_cl = batch[-1]
                        live.current(slot, grid_cells(tuple(last_sub[k] for k in final_orders[top])), f,
                                     _cost(f, bm, float(compost[-1, top]), None, last_cl), grid_cells(last_cl))
                checked_subsets += pulled
                if progress_callback is not None:
                    progress_callback(*_progress(), best_fungi, 0)
            return True
        except Exception:  # a cancel partway through scoring lands here too, and the CPU needn't take that over
            return cancel_event is not None and cancel_event.is_set()
        finally:
            gpu_scoring.release()

    def _report_device(label: str) -> None:
        if gpu_scoring.RESEARCH and _part is None and device_callback is not None:
            device_callback(label)

    gpu_wanted = use_gpu
    if gpu_wanted is None:
        gpu_wanted = gpu_scoring.gpu_wanted() and gpu_scoring.gpu_eligible(
            solver_type, L.nylium_type, brute_force, m, cycles, total_subsets,
            not y1_batched and (y1_on or (brute_force and model_opts)), cleared_factor=(
                (2.0 ** (m - m_pin) if brute_force else cleared_search_factor(m, cycles, engine.n, m - m_pin))
                if search_cleared else 1.0),
        )
    done_on_gpu = False
    # The GPU search stays in this thread, so this comes before anything that starts processes
    # [Heuristic — non-paper] the GPU path covers Light, Kirkwood and Brute Force on Warped (not Exact)
    if gpu_wanted and _part is None and not exact_search and 2 <= m <= gpu_scoring.GPU_MAX_DISPENSERS:
        status = gpu_scoring.gpu_status(
            cancel=cancel_event.is_set if cancel_event is not None else None, patience=GPU_PROBE_PATIENCE)
        if status.available:
            _report_device(f"GPU: {status.name}")
            done_on_gpu = _search_on_gpu()
            if not done_on_gpu:  # what it found was scored exactly, so keep that and count again
                checked_subsets = checked_layouts = 0
    if not done_on_gpu:
        _report_device("CPU")

    # [Heuristic — non-paper] process count from the work estimate
    auto_workers = workers is None and not _part
    if workers is None:
        layouts_each = 2 ** m if brute_force and search_cleared else 1
        # Brute Force with the model options scores a layout at a time, as on Warped
        workers = 1 if _part else search_processes(
            solver_type, total_subsets * layouts_each, m,
            not y1_batched and (warped or y1_on or (brute_force and model_opts)), y1_batched)
    # [Heuristic — non-paper] prefix search with 5 or fewer dispensers prunes most sets before any are searched (measured on 7x7 and 8x8
    # M = 5: one process, kernel threads on the bounds, 2.2x and 2.8x the flat search on all cores); from 6 the survivors are many and the processes win
    # A minimum none of the starting layouts meet may be met by nothing, and then only ``net_bm_ub`` rules sets out: far more work than the estimate
    unmet = L.min_net_bm is not None and best_order is None and not warped and not brute_force
    if unmet and auto_workers and total_subsets * math.factorial(min(m, 7)) >= UNMET_PARALLEL_FROM:
        workers = min(os.cpu_count() or 1, SLOTS)
    elif prefix_mode and m < 6 and _part is None:
        workers = 1
    workers = min(workers, max(1, total_subsets))

    results = None
    # a long search that would otherwise share this process with the window drawing it
    move_out = own_process and (total_subsets * min(math.factorial(m), 40320 if y1_batched else 5040)
                                * (y1_batch_weight(solver_type) if y1_batched
                                   else WARPED_WEIGHT if warped or y1_on or (brute_force and model_opts)
                                   else KIRKWOOD_WEIGHT)
                                ) >= PARALLEL_FROM_WORK
    cancelled = cancel_event is not None and cancel_event.is_set()  # (starting processes takes seconds on Windows)
    if not done_on_gpu and _part is None and (workers > 1 or move_out) and not cancelled:
        if not brute_force and not prefix_mode:
            _in_order()  # sort here, once, for all the processes
        try:
            if not (cancel_event is not None and cancel_event.is_set()):  # (it may have come in during the sort)
                results = _search_in_parallel(
                    L, include_cleared, brute_force, collect_cands, workers, best_fungi, total_subsets,
                    progress_callback, cancel_event, pause_event, live,
                    None if brute_force else _ordered,
                )
        except Exception as err:
            # couldn't start (or lost) the processes, so search here instead
            pass

    # [P2 Thm. 9.1 (thm:bm_filter)] best BM-feasible leaf over all processes
    # [Heuristic — non-paper] incumbent shared between processes without a lock (losing a race only prunes a little less)
    if results is not None:
        for order, score, cleared, checked, pruned, cands, layouts in results:
            checked_layouts += layouts
            checked_subsets += checked
            pruned_count += pruned
            candidate_orders.extend(cands)
            if order is not None and (best_order is None or score > own_best):
                best_order, best_cleared, own_best = order, cleared, score
        best_fungi = max(own_best, _start_best)
        if prefix_mode and not (cancel_event is not None and cancel_event.is_set()):
            checked_subsets = total_subsets  # each process counted its share rounded
    elif not done_on_gpu:
        if brute_force:  # prunes nothing, so any order will do
            # [P2 Sec. 8.1 (subsec:cleared_blocked_bench)] Brute Force = the symmetry-reduced exhaustive baseline, no bounds
            subsets = _every_position()
        else:
            subsets = _prefix_positions() if prefix_mode else _in_order()
            if L.min_net_bm is not None and not warped:
                subsets = _with_net_bound(subsets)
            if batch_ub and not prefix_mode:  # (prefix mode bounds the sets itself). Last, as it only keeps its own chunk's bounds
                subsets = _with_set_bounds(subsets)
        for index, sub in enumerate(subsets):
            if _part is not None:
                me, parts, shared_best, counters = _part
                # [Heuristic — non-paper] positions dealt out to the processes in chunks (prefix mode: the prefixes were)
                if not prefix_mode and (index // (1 if brute_force else PARALLEL_CHUNK)) % parts != me:
                    continue
                best_fungi = max(best_fungi, shared_best.value)
            if _wait_if_paused(pause_event, cancel_event):
                break
            shown = None
            partial_layouts = 0
            skipped = sub in net_dead or _search_subset(sub)
            if skipped:
                pruned_count += 1
            checked_subsets += 1
            partial_layouts = 0
            if live is not None:
                if shown is None:
                    live.current(slot, grid_cells(sub))
                else:
                    live.current(slot, grid_cells(shown[1]), shown[0], _shown_cost(shown), grid_cells(shown[3]))
            if _part is not None:
                # no lock: losing a race only means pruning a little less for a moment
                shared_best.value = max(shared_best.value, best_fungi)
                counters[4 * me] = _progress()[0] if prefix_eq is not None else checked_subsets
                counters[4 * me + 1] = _pruned()
                counters[4 * me + 2] = counters[4 * me + 3] = checked_layouts

            if progress_callback is not None:
                now = time.perf_counter()
                if now - last_cb_time >= 0.05 or checked_subsets == total_subsets:
                    progress_callback(*_progress(), best_fungi, _pruned())
                    last_cb_time = now

    if prefix_eq is not None and not (cancel_event is not None and cancel_event.is_set()):
        checked_subsets = _progress()[0]  # the sets the pruned prefixes skipped count as checked
    if _part is not None:
        return (best_order, own_best, best_cleared, checked_subsets, _pruned(), candidate_orders,
                checked_layouts)

    if candidate_out is not None and best_order is not None:
        # [P2 Thm. 8.2 (thm:global_opt_ext)] post-filter against (1 - delta) F_inc,final - 1e-12
        tol_floor = score_to_beat(best_fungi, True) - 1e-12
        seen_geom: set[Tuple[Tuple[int, int], ...]] = set()
        for f_k, ord_t, cl_t in sorted(candidate_orders, key=lambda x: x[0], reverse=True):
            if f_k < tol_floor:
                break
            cl_set = set(grid_cells(cl_t))
            ord_t = grid_cells(ord_t)
            # [Heuristic — non-paper] one candidate per geometry (positions + cleared states), at most 400
            geom_key = tuple(sorted((cell, 1 if cell in cl_set else 0) for cell in ord_t))
            if geom_key in seen_geom:
                continue
            seen_geom.add(geom_key)
            candidate_out.append(_to_dispensers(ord_t, width, cl_set, locks))
            if len(seen_geom) >= 400:
                break

    if progress_callback is not None:
        progress_callback(*_progress(), best_fungi, _pruned())

    checked = checked_layouts if brute_force else checked_subsets
    if best_order is None:
        return [], 0.0, checked
    return (_to_dispensers(grid_cells(best_order), width, set(grid_cells(best_cleared)), locks),
            float(best_fungi), checked)
