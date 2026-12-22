"""Optional native (C99) kernel for the per-order y+1 evaluation, loaded with ctypes.

``stemlight_kernel.c`` does, for one firing order of one layout, what ``batch_orders_y1`` does for all of them in
NumPy: Light and Pairs + Kirkwood, wart occlusion, root popping, finite post-round growth, cleared dispensers and
blocked blocks. The NumPy code stays the reference: every caller checks ``available()`` first and falls back when the
library is not built, can't be loaded or ``STEMLIGHT_NO_NATIVE=1`` is set. Nothing is ever compiled at run time, a
prebuilt library is only loaded (``python -m src.model.native.build`` makes it, the release builds bundle it).

Public API (cells are engine cell numbers, ``engine.raw_to_act``):
    available()                                   whether the kernel can be used right now
    eval_order_y1(engine, order, cycles, ...)     one order -> (fungi, raw_bm, compost[, fungi grid (L, W)])
    score_sets_y1(engine, cells, cycles, ...)     like batch_orders_y1.score_sets_y1, threaded, no GIL
    score_orders_y1(engine, cells, orders, ...)   chosen orders of one set -> (fungi, raw_bm, compost)
    light_set_bounds(engine, cells, cycles, ...)  upper bound on the best order of each uncleared Light set
    light_prefix_bounds(length, width, blocked, ...) upper bound on every completion of a prefix of an uncleared Light set
    kirkwood_set_bounds(engine, cells, cycles, ...) the same for Pairs + Kirkwood sets
    wart_blocks_3d(length, width, grid, ...)      heatmaps.calc_3d_wart_blocks (the exact 3D Net BM check)
    exact_grid(length, width, specs, cycles, ...) foliage_grid._crimson_exact_grid (Exact Tracking); None = use NumPy
"""
import ctypes
import os
import struct
import sys
from typing import Optional, Sequence, Tuple

import numpy as np

from src.core.constants import (
    CRMS_FUNG_CHANCE, CRMS_ROOTS_CHANCE, FUNG_GROWTH_CHANCE,
    WART_Y1_LOW_PROB, WART_Y1_RING2_AIR_PROB, WART_Y1_RING2_PROB,
)

ABI = 8
MAX_THREADS = 64
_MAX_M, _MAX_N = 255, 4096
MAX_DISPENSERS = _MAX_M
_NAMES = {"win32": "stemlight_kernel.dll", "darwin": "stemlight_kernel.dylib"}
LIBRARY_NAME = _NAMES.get(sys.platform, "stemlight_kernel.so")

_lib = None
_load_tried = False
_load_error: Optional[str] = None
_disabled = False  # set_enabled(False): tests and callers that want the NumPy path
_threads_override: Optional[int] = None


class _Plat(ctypes.Structure):
    _fields_ = [
        ("n", ctypes.c_int), ("length", ctypes.c_int), ("width", ctypes.c_int), ("kirkwood", ctypes.c_int),
        ("s_cell", ctypes.c_void_p), ("m9_self", ctypes.c_void_p), ("m9_pair", ctypes.c_void_p),
        ("alpha", ctypes.c_void_p), ("cleared_growth", ctypes.c_void_p), ("one_m_sdiag", ctypes.c_double),
        ("win_off", ctypes.c_void_p), ("win_idx", ctypes.c_void_p),
        ("nb_off", ctypes.c_void_p), ("nb_z", ctypes.c_void_p), ("nb_ring", ctypes.c_void_p),
    ]


class _Opts(ctypes.Structure):
    _fields_ = [
        ("cycles", ctypes.c_int), ("wart", ctypes.c_int), ("pop", ctypes.c_int), ("has_chances", ctypes.c_int),
        ("chances", ctypes.c_void_p),
        ("crms", ctypes.c_double), ("roots_chance", ctypes.c_double), ("growth", ctypes.c_double),
        ("p_low", ctypes.c_double), ("p_ring2", ctypes.c_double), ("p_ring2_air", ctypes.c_double),
    ]


def _candidates():
    here = os.path.dirname(os.path.abspath(__file__))
    dev = os.environ.get("STEMLIGHT_NATIVE_LIB", "").strip()  # a library built elsewhere (sanitizer builds, tests)
    dirs = [here]
    bundle = getattr(sys, "_MEIPASS", None)  # PyInstaller
    if bundle:
        dirs += [os.path.join(bundle, "src", "model", "native"), bundle]
    return ([dev] if dev else []) + [os.path.join(d, LIBRARY_NAME) for d in dirs]


def _load():
    global _lib, _load_tried, _load_error
    if _load_tried:
        return _lib
    _load_tried = True
    for path in _candidates():
        if not os.path.isfile(path):
            continue
        try:
            lib = ctypes.CDLL(path)
            lib.sl_abi.restype = ctypes.c_int
            if lib.sl_abi() != ABI:
                _load_error = f"{path}: kernel version {lib.sl_abi()} != {ABI}"
                continue
            vp, ip = ctypes.c_void_p, ctypes.c_int
            lib.sl_eval_order.restype = ip
            lib.sl_eval_order.argtypes = [vp, vp, ip, vp, vp, vp, vp]
            lib.sl_score_sets.restype = ip
            lib.sl_score_sets.argtypes = [vp, vp, ip, ip, ip, vp, vp, vp, vp, vp, vp, ip, ctypes.c_double]
            lib.sl_light_set_bounds.restype = ip
            lib.sl_light_set_bounds.argtypes = [vp, vp, ip, ip, vp, vp, ip, ip]
            lib.sl_light_prefix_bounds.restype = ip
            lib.sl_light_prefix_bounds.argtypes = [vp, vp, ip, ip, ip, vp, vp, ip, ip]
            lib.sl_light_prefix_debug.restype = ip
            lib.sl_light_prefix_debug.argtypes = [vp, vp, ip, ip, vp, vp, ip]
            lib.sl_kirkwood_set_bounds.restype = ip
            lib.sl_kirkwood_set_bounds.argtypes = [vp, vp, ip, ip, vp, vp, ip, ip]
            lib.sl_wart_blocks.restype = ip
            lib.sl_wart_blocks.argtypes = [ip, ip, vp, ip, ip, vp, vp, vp, ip, vp, vp, ip, ip, vp, vp, vp, vp]
            lib.sl_exact.restype = ip
            lib.sl_exact.argtypes = [ip, ip, ip, vp, vp, vp, vp, ip, ip, ip, vp, ip, ip, vp, vp, vp]
            _lib = lib
            _load_error = None
            return _lib
        except (OSError, AttributeError) as exc:  # missing, wrong architecture, missing runtime...
            _load_error = f"{path}: {exc}"
    return _lib


def available() -> bool:
    """True when the native kernel is built, loadable and not switched off (``STEMLIGHT_NO_NATIVE=1``)."""
    if _disabled or os.environ.get("STEMLIGHT_NO_NATIVE", "").strip() not in ("", "0"):
        return False
    return _load() is not None


def load_error() -> Optional[str]:
    """Why the library could not be loaded (None when it loaded or there is none)."""
    _load()
    return _load_error


def set_enabled(on: bool) -> None:
    """Switch the kernel off (or back on) for this process, e.g. to compare with the NumPy code."""
    global _disabled
    _disabled = not on


def set_threads(count: Optional[int]) -> None:
    """Threads the batched scorers use (None: automatic). ``STEMLIGHT_NATIVE_THREADS`` does the same."""
    global _threads_override
    _threads_override = None if count is None else max(1, int(count))


def _auto_threads(tasks: int) -> int:
    count = _threads_override
    if count is None:
        env = os.environ.get("STEMLIGHT_NATIVE_THREADS", "").strip()
        if env.isdigit() and int(env) > 0:
            count = int(env)
    if count is None:
        count = _default_threads()
    return max(1, min(count, MAX_THREADS, tasks // 400 or 1))


_default_thread_count: Optional[int] = None


def _default_threads() -> int:
    """One thread inside a search worker (they already run one process per core), else the core count; worked out once."""
    global _default_thread_count
    if _default_thread_count is None:
        try:
            import multiprocessing
            in_worker = multiprocessing.parent_process() is not None
        except Exception:
            in_worker = False
        _default_thread_count = 1 if in_worker else min(os.cpu_count() or 1, 8)
    return _default_thread_count


class _Platform:
    """The engine's tables laid out for C, kept alive for as long as the engine."""

    def __init__(self, engine):
        n = int(engine.n)
        if n > _MAX_N:
            raise ValueError("platform too large for the native kernel")
        self.n = n
        self.kirkwood = bool(engine.has_pair_state)
        f8 = lambda a: np.ascontiguousarray(a, dtype=np.float64)  # noqa: E731
        self.keep = []
        keep = lambda a: (self.keep.append(a), a.ctypes.data)[1]  # noqa: E731
        s_cell = f8(engine.s_cell)
        windows = [np.flatnonzero(s_cell[d]).astype(np.int32) for d in range(n)]
        win_off = np.concatenate([[0], np.cumsum([len(w) for w in windows])]).astype(np.int32)
        win_idx = np.concatenate(windows).astype(np.int32) if n else np.zeros(0, np.int32)
        # the blocks whose grown fungus puts a hat over block y, in the order batch_orders_y1._Hats multiplies them
        length, width = int(engine.length), int(engine.width)
        raw_to_act = engine.raw_to_act
        nb_off, nb_z, nb_ring = [0], [], []
        for y, raw in enumerate(engine.cells):
            ry, cy = divmod(int(raw), width)
            for dr in range(-2, 3):
                for dc in range(-2, 3):
                    if dr == dc == 0:
                        continue
                    zr, zc = ry - dr, cy - dc
                    if 0 <= zr < length and 0 <= zc < width and zr * width + zc in raw_to_act:
                        nb_z.append(raw_to_act[zr * width + zc])
                        nb_ring.append(max(abs(dr), abs(dc)))
            nb_off.append(len(nb_z))
        arrays = {
            "win_off": win_off, "win_idx": win_idx, "nb_off": np.array(nb_off, np.int32),
            "nb_z": np.array(nb_z or [0], np.int32), "nb_ring": np.array(nb_ring or [0], np.int32),
            "cleared_growth": f8(engine.cleared_growth),
        }
        self.struct = _Plat(n, length, width, int(self.kirkwood), keep(s_cell), None, None, None, None,
                            float(getattr(engine, "one_m_sdiag", 1.0 - engine.s_diag)), None, None, None, None, None)
        if self.kirkwood:
            self.struct.m9_self = keep(f8(engine.m9_self))
            self.struct.m9_pair = keep(f8(engine.m9_pair_scalar))
            self.struct.alpha = keep(f8(engine.alpha_all))
        for name, arr in arrays.items():
            setattr(self.struct, name, keep(arr))
        self.address = ctypes.addressof(self.struct)
        self.cells_by_raw = np.asarray(engine.cells, dtype=np.intp)
        self.shape = (length, width)
        self._chances: dict = {}

    def options(self, cycles, wart, pop, post_growth):
        """(options struct, its pointer) for these settings, made once per platform."""
        key = (int(cycles), bool(wart), bool(pop), None if post_growth is None else max(0, int(post_growth)))
        got = self._chances.get(key)
        if got is None:
            chances = None
            if key[3] is not None:
                chances = np.array([CRMS_FUNG_CHANCE * (1.0 - (1.0 - FUNG_GROWTH_CHANCE) ** ((cycles - c) + key[3]))
                                    for c in range(cycles)], dtype=np.float64)
            opts = _Opts(key[0], int(key[1]), int(key[2]), int(chances is not None),
                         None if chances is None else chances.ctypes.data,
                         CRMS_FUNG_CHANCE, CRMS_ROOTS_CHANCE, FUNG_GROWTH_CHANCE,
                         WART_Y1_LOW_PROB, WART_Y1_RING2_PROB, WART_Y1_RING2_AIR_PROB)
            opts.keep = chances  # C reads this array: it has to live as long as the struct, also once the guard below clears
            got = self._chances[key] = (opts, ctypes.addressof(opts))
            if len(self._chances) > 256:  # cycles are small numbers; this is only a guard
                self._chances.clear()
        return got


def _platform(engine) -> _Platform:
    plat = getattr(engine, "_native_platform", None)
    if plat is None:
        plat = _Platform(engine)
        try:
            engine._native_platform = plat
        except AttributeError:
            pass
    return plat


def _check(rc: int) -> None:
    if rc:
        raise ValueError(f"native kernel refused its input (code {rc})")


def eval_order_y1(
    engine, order: Sequence[int], cycles: int, cleared_cells: Sequence[int] = (),
    wart_occlusion: bool = False, root_popping: bool = False, post_growth_cycles: Optional[int] = None,
    return_grid: bool = False,
) -> tuple:
    """One firing order (cells in the order they fire): (fungi, raw_bm, compost), plus the fungi expected on each
    block as an (L, W) array with ``return_grid`` (what ``bnb._crimson_full(...)[2]`` is, for the exact 3D Net BM).
    ``cleared_cells`` are cells of ``order``. Same numbers as ``score_all_orders_y1`` gives for that order."""
    lib = _load()
    if lib is None:
        raise RuntimeError("native kernel not available")
    m = len(order)
    if not 1 <= m <= _MAX_M or cycles < 1:
        raise ValueError("native kernel: need 1..255 dispensers and at least one cycle")
    plat = _platform(engine)
    _opts, opts_ptr = plat.options(cycles, wart_occlusion, root_popping, post_growth_cycles)
    order = [int(c) for c in order]
    if len(set(order)) != m:
        raise ValueError("native kernel: dispensers must be on different blocks")
    cleared = {int(c) for c in cleared_cells}
    res = np.empty(3)
    grid = np.empty(plat.n) if return_grid else None
    _check(lib.sl_eval_order(
        plat.address, opts_ptr, m, struct.pack(f"{m}i", *order), bytes([c in cleared for c in order]),
        res.ctypes.data, grid.ctypes.data if return_grid else None))
    if not return_grid:
        return float(res[0]), float(res[1]), float(res[2])
    full = np.zeros(plat.shape[0] * plat.shape[1])
    full[plat.cells_by_raw] = grid
    return float(res[0]), float(res[1]), float(res[2]), full.reshape(plat.shape)


def score_sets_y1(
    engine, cells: np.ndarray, cycles: int, clear: Optional[np.ndarray] = None,
    wart_occlusion: bool = False, root_popping: bool = False, post_growth_cycles: Optional[int] = None,
    first_choices: Optional[Sequence[int]] = None, orders: Optional[np.ndarray] = None, threads: Optional[int] = None,
    floor: Optional[float] = None,
) -> tuple:
    """Every firing order of many sets, like ``batch_orders_y1.score_sets_y1``: (fungi, raw_bm, compost, final),
    the first three (sets, orders) and ``final`` the (orders, m) positions fired in that order. ``orders`` (a table of
    positions, orders x m) replaces ``all_orders`` / ``first_choices``.

    With ``floor`` (None or -inf: off) an order whose exact state when its last cycle starts can't reach it even with
    the most that cycle could add (the same bound as ``batch_orders_y1._last_cycle_bound``, 1e-9 slack under the floor)
    skips that cycle in C: its fungi is -inf and its other results are 0, as in the NumPy path. Every other order
    gets exactly the numbers it gets without a floor. Only Pairs + Kirkwood orders of 2+ cycles are ever left out: in
    Light the bound costs as much as the cycle it would skip (measured 5-10% slower), so the kernel scores them all."""
    lib = _load()
    if lib is None:
        raise RuntimeError("native kernel not available")
    cells = np.ascontiguousarray(cells, dtype=np.int32)
    if cells.ndim != 2:
        raise ValueError("cells must be (sets, m)")
    sets, m = cells.shape
    if not 1 <= m <= _MAX_M or cycles < 1:
        raise ValueError("native kernel: need 1..255 dispensers and at least one cycle")
    if orders is None:
        from src.model.batch_orders_y1 import _firing_tree
        first = None if first_choices is None else tuple(int(k) for k in first_choices)
        orders = _firing_tree(m, first)[2]
    final = np.ascontiguousarray(orders, dtype=np.int32).reshape(-1, m)
    nord = len(final)
    plat = _platform(engine)
    if sets and (cells.min() < 0 or cells.max() >= plat.n):
        raise ValueError("native kernel: cell out of range")
    if sets and np.any(np.sort(cells, axis=1)[:, 1:] == np.sort(cells, axis=1)[:, :-1]):
        raise ValueError("native kernel: dispensers must be on different blocks")
    clr = np.zeros((sets, m), dtype=np.uint8) if clear is None else np.ascontiguousarray(
        np.asarray(clear, dtype=bool).reshape(sets, m), dtype=np.uint8)
    out = np.zeros((3, sets, nord))
    if sets and nord:
        _opts, opts_ptr = plat.options(cycles, wart_occlusion, root_popping, post_growth_cycles)
        count = _auto_threads(sets * nord) if threads is None else max(1, min(int(threads), MAX_THREADS))
        _check(lib.sl_score_sets(
            plat.address, opts_ptr, m, sets, nord, cells.ctypes.data, clr.ctypes.data,
            final.ctypes.data, out[0].ctypes.data, out[1].ctypes.data, out[2].ctypes.data, count,
            -float("inf") if floor is None or floor != floor else float(floor)))
    return out[0], out[1], out[2], final.astype(np.intp)


def score_orders_y1(
    engine, cells: Sequence[int], orders: np.ndarray, cycles: int, cleared_cells: Sequence[int] = (),
    wart_occlusion: bool = False, root_popping: bool = False, post_growth_cycles: Optional[int] = None,
    threads: Optional[int] = None, floor: Optional[float] = None,
) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """The listed orders (``orders`` is (k, m) positions into ``cells``) of one set: (fungi, raw_bm, compost), (k,).
    ``floor`` as in ``score_sets_y1``."""
    cells = np.asarray(cells, dtype=np.intp)
    cleared = {int(c) for c in cleared_cells}
    clear = np.array([[int(c) in cleared for c in cells]])
    fungi, bm, compost, _ = score_sets_y1(
        engine, cells[None], cycles, clear, wart_occlusion, root_popping, post_growth_cycles,
        orders=np.asarray(orders), threads=threads, floor=floor)
    return fungi[0], bm[0], compost[0]


LIGHT_BOUND_MAX_CYCLES = 4096
NATIVE_KIRKWOOD_BOUND = True  # the same for Pairs + Kirkwood (``kirkwood_set_bounds``; False: the per-set NumPy Stage 1)
NATIVE_LIGHT_PREFIX_BOUND = True  # Branch-and-Bound may bound prefixes with ``light_prefix_bounds`` (needs the library to have it)
NATIVE_LIGHT_BOUND = True  # Branch-and-Bound uses ``light_set_bounds`` (False: the NumPy ``batch_set_bounds``)
_LB_Y1, _LB_DP_LATER = 1, 2
# the subset DP in every cycle, not just the first (measured: 2-3x the cost for ~2% more sets pruned: not worth it)
LIGHT_BOUND_DP_LATER = False


def light_set_bounds(
    engine, cells: np.ndarray, cycles: int, wart_occlusion: bool = False, root_popping: bool = False,
    post_growth_cycles: Optional[int] = None, y1: bool = True, threads: Optional[int] = None,
    dp_later: Optional[bool] = None, _unsound: int = 0,
) -> np.ndarray:
    """A sound upper bound, for every row of ``cells`` ((sets, m) engine cell numbers, uncleared Light sets), on the
    best score over all firing orders of that set (``batch_orders_y1.score_sets_y1`` maximum): the root 1-box bound of
    ``bnb._LightGridEngine.run_1box_ub`` tightened by the per-block subset DP of a cycle, the conservation identity of
    the foliage on a block (what bounds the fungi that grow, the hats and the walls from below), the roots popped and
    Abel summation of the cycles' foliage (see the comment above ``sl_light_set_bounds`` in the C file).
    ``y1`` False: the model has no y+1 options (the static bound ``(1 - Q^L) / 9``). ``_unsound`` (4, 8, 16) switches
    on the deliberately wrong variants the tests use to check the dominance check can fail."""
    lib = _load()
    if lib is None:
        raise RuntimeError("native kernel not available")
    if getattr(engine, "has_pair_state", False):
        raise ValueError("native light_set_bounds: Light engines only")
    return _set_bounds(lib.sl_light_set_bounds, engine, cells, cycles, wart_occlusion, root_popping, post_growth_cycles,
                       y1, threads, dp_later, _unsound)


_prefix_engines: dict = {}
_PB_MAX_R = 8


def light_prefix_bounds(
    length: int, width: int, blocked_cells: Sequence[int], cycles: int, wart_occlusion: bool, root_popping: bool,
    prefixes: np.ndarray, m: int, r: Optional[int] = None, post_growth_cycles: Optional[int] = None,
    nthreads: Optional[int] = None, _unsound: int = 0,
) -> Optional[np.ndarray]:
    """For each row ``P`` of ``prefixes`` ((npref, k) int32 engine cell numbers, ascending, no repeats; engine cell =
    the active block's position in grid order, ``_LightGridEngine.cells``) a float64 upper bound on the Light score of
    the best firing order of ``P u R``, over EVERY ``R`` of ``r`` (default ``m - k``) active cells numbered above
    ``max(P)`` and not in ``P`` (uncleared dispensers only). Sound for those completions only: a set with a cell below
    ``max(P)`` that is not in ``P`` is not covered. ``+inf`` (never prune) where it does not apply: fewer than ``r``
    cells above ``max(P)``, ``r`` outside 1..8, finite post-round growth that rises between cycles. The y+1 model is
    taken as on when wart occlusion, root popping or post-round growth is on, else the bound is the static one (as
    ``light_set_bounds(y1=False)``); post-round growth is only used with the y+1 options. None when the library has
    no ``sl_light_prefix_bounds``. See the comment above
    ``sl_light_prefix_bounds`` in the C file for the proof and ``docs/profiling/partial_layout_bound_kernel.md``."""
    lib = _load()
    if lib is None or not hasattr(lib, "sl_light_prefix_bounds"):
        return None
    pref = np.ascontiguousarray(prefixes, dtype=np.int32)
    if pref.ndim != 2 or pref.shape[1] < 1:
        raise ValueError("prefixes must be (npref, k)")
    npref, k = pref.shape
    r = int(m) - k if r is None else int(r)
    if int(m) > _MAX_M or not 1 <= cycles <= LIGHT_BOUND_MAX_CYCLES:
        raise ValueError("native kernel: need up to 255 dispensers and 1..4096 cycles")
    if npref and np.any(np.sort(pref, axis=1)[:, 1:] == np.sort(pref, axis=1)[:, :-1]):
        raise ValueError("native kernel: dispensers must be on different blocks")
    key = (int(length), int(width), tuple(sorted(int(b) for b in blocked_cells)))
    engine = _prefix_engines.get(key)
    if engine is None:
        from src.optimiser.bnb import _LightGridEngine  # (bnb imports this module: not at import time)
        engine = _LightGridEngine(*key[:2], key[2])
        if len(_prefix_engines) > 16:
            _prefix_engines.clear()
        _prefix_engines[key] = engine
    plat = _platform(engine)
    y1 = bool(wart_occlusion or root_popping or post_growth_cycles is not None)
    out = np.full(npref, np.inf)
    if not npref:
        return out
    if not 1 <= r <= _PB_MAX_R:
        return out
    _opts, opts_ptr = plat.options(cycles, bool(wart_occlusion), bool(root_popping), post_growth_cycles if y1 else None)
    count = _auto_threads(npref * 8) if nthreads is None else max(1, min(int(nthreads), MAX_THREADS))
    _check(lib.sl_light_prefix_bounds(
        plat.address, opts_ptr, k, r, npref, pref.ctypes.data, out.ctypes.data, count, (_LB_Y1 if y1 else 0) | int(_unsound)))
    return out


def _light_prefix_debug(engine, prefix, r, cycles, wart_occlusion=False, root_popping=False, post_growth_cycles=None,
                        _unsound=0) -> np.ndarray:
    """Test only: (cycles, 3, n) Q^U and Q^L at the start of each cycle and phi^U of every block, of the prefix bound's
    envelope chain for one prefix (engine cell numbers)."""
    lib = _load()
    plat = _platform(engine)
    cells = np.ascontiguousarray(prefix, dtype=np.int32)
    y1 = bool(wart_occlusion or root_popping or post_growth_cycles is not None)
    _opts, opts_ptr = plat.options(cycles, bool(wart_occlusion), bool(root_popping), post_growth_cycles if y1 else None)
    out = np.zeros((cycles, 3, plat.n))
    _check(lib.sl_light_prefix_debug(plat.address, opts_ptr, len(cells), int(r), cells.ctypes.data, out.ctypes.data,
                                     (_LB_Y1 if y1 else 0) | int(_unsound)))
    return out


def kirkwood_set_bounds(
    engine, cells: np.ndarray, cycles: int, wart_occlusion: bool = False, root_popping: bool = False,
    post_growth_cycles: Optional[int] = None, y1: bool = True, threads: Optional[int] = None, _unsound: int = 0,
) -> np.ndarray:
    """``light_set_bounds`` for uncleared Pairs + Kirkwood sets: Stage 1 of ``bnb._KirkwoodGridEngine
    .fast_1box_tail_tight`` over the whole set (the pair box) with the conservation of the foliage on a block,
    the roots popped and Abel summation of the cycles' foliage on top (see ``sl_kirkwood_set_bounds``)."""
    lib = _load()
    if lib is None:
        raise RuntimeError("native kernel not available")
    if not getattr(engine, "has_pair_state", False):
        raise ValueError("native kirkwood_set_bounds: Kirkwood engines only")
    return _set_bounds(lib.sl_kirkwood_set_bounds, engine, cells, cycles, wart_occlusion, root_popping,
                       post_growth_cycles, y1, threads, False, _unsound)


def _set_bounds(fn, engine, cells, cycles, wart_occlusion, root_popping, post_growth_cycles, y1, threads, dp_later,
                _unsound) -> np.ndarray:
    cells = np.ascontiguousarray(cells, dtype=np.int32)
    if cells.ndim != 2:
        raise ValueError("cells must be (sets, m)")
    sets, m = cells.shape
    if not 1 <= m <= _MAX_M or not 1 <= cycles <= LIGHT_BOUND_MAX_CYCLES:
        raise ValueError("native kernel: need 1..255 dispensers and 1..4096 cycles")
    plat = _platform(engine)
    out = np.zeros(sets)
    if sets:
        if np.any(np.sort(cells, axis=1)[:, 1:] == np.sort(cells, axis=1)[:, :-1]):
            raise ValueError("native kernel: dispensers must be on different blocks")
        _opts, opts_ptr = plat.options(cycles, wart_occlusion and y1, root_popping and y1, post_growth_cycles if y1 else None)
        later = LIGHT_BOUND_DP_LATER if dp_later is None else dp_later
        count = _auto_threads(sets * 8) if threads is None else max(1, min(int(threads), MAX_THREADS))
        _check(fn(
            plat.address, opts_ptr, m, sets, cells.ctypes.data, out.ctypes.data, count,
            (_LB_Y1 if y1 else 0) | (_LB_DP_LATER if later else 0) | int(_unsound)))
    return out


_wart_tables = None
_WART_CHUNK = 4  # nodes per chunk in sl_wart_blocks (SL_WCHUNK)
_wart_nodes = {}   # (max chance, fungus count) -> chunked node arrays
_wart_static = {}  # (length, width, cleared cells, overhead layers) -> static_free


def _chunked_nodes(hm, max_chance: float, n_fungi: int):
    """The quadrature nodes of ``hm._layer_nodes`` cut into chunks of ``_WART_CHUNK`` nodes of one layer, weight 0 padding."""
    key = (max_chance, n_fungi)
    got = _wart_nodes.get(key)
    if got is None:
        layer_of, t, w = hm._layer_nodes(max_chance, n_fungi)
        starts = np.flatnonzero(np.r_[True, layer_of[1:] != layer_of[:-1], True])
        layers, ts, ws = [], [], []
        for a, b in zip(starts[:-1], starts[1:]):
            for i in range(a, b, _WART_CHUNK):
                j = min(b, i + _WART_CHUNK)
                tt, ww = np.zeros(_WART_CHUNK), np.zeros(_WART_CHUNK)
                tt[: j - i], ww[: j - i] = t[i:j], w[i:j]
                layers.append(layer_of[i]), ts.append(tt), ws.append(ww)
        got = (np.array(layers, dtype=np.int32), np.concatenate(ts), np.concatenate(ws))
        if len(_wart_nodes) > 4096:
            _wart_nodes.clear()
        _wart_nodes[key] = got
    return got


def wart_blocks_3d(length: int, width: int, des_fungi_grid, cleared_cells=(), overhead_occluded_layers: int = 0) -> float:
    """``heatmaps.calc_3d_wart_blocks`` in C (same quadrature nodes and kernel tables, products instead of
    exp(sum(log))): total expected wart blocks of the 3D heatmap for a fungi grid."""
    global _wart_tables
    lib = _load()
    if lib is None:
        raise RuntimeError("native kernel not available")
    from src.core.constants import NT_MAX_RAD
    from src.model import heatmaps as hm
    if _wart_tables is None:
        offsets = hm._OFFSETS
        n_layers = hm._COLUMN_ALL.shape[1]
        _wart_tables = (
            np.array([dx for dx, _, _ in offsets], dtype=np.intp), np.array([dz for _, dz, _ in offsets], dtype=np.intp),
            np.array([q for _, _, q in offsets], dtype=np.int32),
            np.ascontiguousarray(hm._COLUMN_ALL, dtype=np.float64),
            np.ascontiguousarray(hm._COLUMN_TYPES[:, 2, :], dtype=np.float64), n_layers)
    dx, dz, off_col, col_all, col_wart, n_layers = _wart_tables
    p_length, p_width = int(length), int(width)
    if p_length <= 0 or p_width <= 0 or des_fungi_grid is None:
        return 0.0
    src = des_fungi_grid
    if not (type(src) is np.ndarray and src.dtype == np.float64 and src.flags.c_contiguous
            and src.shape == (p_length, p_width)):
        src = np.ascontiguousarray(np.asarray(des_fungi_grid, dtype=np.float64)[:p_length, :p_width])
        if src.shape != (p_length, p_width):
            return 0.0
    top = float(src.max())
    if not top - top == 0.0:
        raise ValueError("native kernel: fungi grid must be finite")
    if top == 0.0 and not src.any():
        return 0.0
    row = NT_MAX_RAD * 2 + p_width
    layer_of, t, w = _chunked_nodes(hm, hm._quantised_chance(top), min(int(np.count_nonzero(src)), 49))
    cleared = tuple(sorted({(int(r), int(c)) for r, c in cleared_cells if 0 <= int(r) < p_length and 0 <= int(c) < p_width}))
    skey = (p_length, p_width, cleared, max(0, min(2, int(overhead_occluded_layers))))
    static_free = _wart_static.get(skey)
    if static_free is None:
        occ = np.zeros((NT_MAX_RAD * 2 + p_length, row, n_layers))
        hm._apply_3d_obstructions(occ, p_length, p_width, cleared, skey[3])
        static_free = np.ascontiguousarray(1.0 - occ[:, :, :3])
        if len(_wart_static) > 512:
            _wart_static.clear()
        _wart_static[skey] = static_free
    off_start = _wart_off_start.get(row)
    if off_start is None:
        off_start = _wart_off_start[row] = np.ascontiguousarray(dx * row + dz, dtype=np.int32)
    out = np.zeros(1)
    _check(lib.sl_wart_blocks(
        p_length, p_width, src.ctypes.data, row, len(layer_of), layer_of.ctypes.data, t.ctypes.data, w.ctypes.data,
        len(off_start), off_start.ctypes.data, off_col.ctypes.data, n_layers, col_all.shape[0],
        col_all.ctypes.data, col_wart.ctypes.data, static_free.ctypes.data, out.ctypes.data))
    return float(out[0])


_wart_off_start = {}


def exact_grid(
    length: int, width: int, disp_specs, cycles: int, blocked_set, return_per_step: bool = False,
    wart_occlusion: bool = False, root_popping: bool = False,
):
    """``foliage_grid._crimson_exact_grid`` in C (Exact Tracking: the 2^k component tables, jam bits, mid-harvest hats).

    ``disp_specs`` is [(row, col, cleared)]. Returns (foliage grid (L, W), raw bone meal, per-step grids or None,
    bone meal per dispenser), or None when the kernel can't take it (too many overlapping dispensers / memory, more
    than 255 dispensers): the caller then runs the NumPy code, which also raises the proper error."""
    from src.core.constants import MAX_EXACT_STATE_BITS
    from src.model.foliage_grid import cleared_growth_chance
    lib = _load()
    if lib is None:
        raise RuntimeError("native kernel not available")
    m = len(disp_specs)
    if not 1 <= m <= _MAX_M or cycles < 1:
        return None
    rc = np.array([(r, c) for r, c, _ in disp_specs], dtype=np.int32)
    cleared = np.array([bool(cl) for _, _, cl in disp_specs], dtype=np.uint8)
    lam = np.array([cleared_growth_chance(r, c, length, width) if cl else 0.0 for r, c, cl in disp_specs])
    blocked = np.zeros((length, width), dtype=np.uint8)
    for r, c in blocked_set:
        blocked[r, c] = 1
    consts = np.array([CRMS_ROOTS_CHANCE, CRMS_FUNG_CHANCE, FUNG_GROWTH_CHANCE, WART_Y1_LOW_PROB,
                       WART_Y1_RING2_PROB, WART_Y1_RING2_AIR_PROB])
    foliage = np.zeros((length, width))
    bm = np.zeros(m + 1)
    steps = np.zeros((m, cycles, length, width)) if return_per_step else None
    code = lib.sl_exact(
        length, width, m, rc.ctypes.data, cleared.ctypes.data, lam.ctypes.data, blocked.ctypes.data, cycles,
        int(bool(wart_occlusion)), int(bool(root_popping)), consts.ctypes.data, MAX_EXACT_STATE_BITS,
        int(bool(return_per_step)), foliage.ctypes.data, bm.ctypes.data,
        steps.ctypes.data if steps is not None else None)
    if code in (-2, -3):
        return None
    _check(code)
    return foliage, float(bm[0]), steps, [float(x) for x in bm[1:]]
