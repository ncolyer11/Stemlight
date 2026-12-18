"""Optional NVIDIA GPU scoring of Light and Kirkwood firing orders, for the research version.

Same maths as ``src/model/batch_orders.py`` (blocked blocks and cleared dispensers included), with an extra axis
so one call scores every firing order of many position sets (each with its own cleared choice). It also does what
``calc_crimson_grid`` does with the y+1 options (wart occlusion, root popping, the hats of fungi grown between cycles) and finite post-round growth,
for every firing order at once (``GpuModel``). 8 to 10 dispensers are done in passes, one for
each way the order can start (a group of passes at a time, as extra sets). CuPy is only imported once the GPU is asked
for in research mode, so nothing else needs it.
"""
import itertools
import math
import os
import sys
import threading
from typing import Iterable, NamedTuple, Optional, Tuple

import numpy as np

from src.core.constants import (
    CRMS_FUNG_CHANCE, CRMS_ROOTS_CHANCE, FUNG_GROWTH_CHANCE, OPTIMAL_TOL_EXACT, SOLVER_EXACT, SOLVER_LIGHT, TWISTING_COMPOST_WEIGHT, TWISTING_SEL_CHANCE,
    WARP_FUNG_CHANCE, WARPED,
    WART_Y1_LOW_PROB, WART_Y1_RING2_AIR_PROB, WART_Y1_RING2_PROB,
)

RESEARCH = os.environ.get("STEMLIGHT_RESEARCH") == "1"
GPU_DISABLED = os.environ.get("STEMLIGHT_GPU") == "0"

# [Heuristic — non-paper] float32 error margins, measured; orders kept are scored again in float64
EPS_F = 1e-5  # float32 fungi can be out by about 4e-7 with one cycle, 2e-6 with more
EPS_BM = 1e-4  # and the bone meal test below by about 2e-6
MAX_KEPT = 64  # orders of one set to score again one by one, before scoring the whole set is cheaper
GPU_MAX_DISPENSERS = 10  # each more dispenser is ~10x the orders to score (m!): per set on an RTX 2070 (3 cycles) Kirkwood 9 is ~0.5 s and 10 ~5 s, Light 0.15 s and 0.8 s
LIGHT_GPU_WEIGHT = 3  # how dear the CPU finds a Light layout next to Kirkwood's 6, for deciding the GPU is worth it (5x5, 5 dispensers, 3 cycles: Light BnB 7 s on the CPU, 0.5 s here)
PASS_DISPENSERS = 7  # more than this and their orders don't fit in GPU memory at once
GROUP_BYTES = 1.2e9  # most GPU memory (estimated) one group of passes of 8+ dispensers may use
MAX_CHUNK_ORDERS = 8_000_000  # most scores to bring back at once (so they don't fill the computer's memory, and a chunk stays a few seconds: 2 sets of 10 dispensers)


class GpuStatus(NamedTuple):
    available: bool
    name: str
    reason: str


class GpuModel(NamedTuple):
    """The model options a search scores with, beyond plain Kirkwood (as ``calc_crimson_grid`` has them)."""
    wart_occlusion: bool = False
    root_popping: bool = False
    # chance each cycle's foliage becomes a fungus (``CRMS_FUNG_CHANCE * gamma_c``), None for 1/9 every cycle
    fungus_chances: Optional[Tuple[float, ...]] = None


class GpuUnavailable(Exception):
    """The GPU can't do this work, so it has to be done on the CPU."""


# ---------------------------------------------------------------------------
# Whether there is a GPU to use
# ---------------------------------------------------------------------------

_lock = threading.Lock()
_status: Optional[GpuStatus] = None


def _switched_off() -> Optional[GpuStatus]:
    if not RESEARCH:
        return GpuStatus(False, "", "not the research version")
    if GPU_DISABLED:
        return GpuStatus(False, "", "turned off by STEMLIGHT_GPU=0")
    return None


def gpu_preferred() -> bool:
    """The "Use NVIDIA GPU" setting, which only matters in the research version."""
    from src.core.settings import get_preference  # only needed here

    return bool(get_preference("use_gpu", True))


def gpu_wanted() -> bool:
    return RESEARCH and gpu_preferred()


_done = threading.Event()
_thread: Optional[threading.Thread] = None


def _run_probe():
    global _status
    status = _probe()
    with _lock:
        _status = status
    _done.set()


def start_probe():
    """Begin looking for a GPU in a background thread, if that hasn't started. Returns at once."""
    global _thread
    if _switched_off() is not None:
        return
    with _lock:
        if _status is None and _thread is None:
            _thread = threading.Thread(target=_run_probe, name="gpu-probe", daemon=True)
            _thread.start()


def gpu_status(cancel=None, patience: Optional[float] = None) -> GpuStatus:
    """Look for a usable GPU, once. Slow the first time (importing CuPy, compiling). Never raises.

    The look happens in a background thread, so waiting for it can be cut short: ``cancel`` is a function
    that says to stop waiting, and ``patience`` the most seconds to wait. Either way the answer is then
    "not available (still starting up)", and the probe carries on for next time."""
    off = _switched_off()
    if off is not None:
        return off
    start_probe()
    waited = 0.0
    while not _done.wait(0.05):
        waited += 0.05
        if (cancel is not None and cancel()) or (patience is not None and waited >= patience):
            return GpuStatus(False, "", "still starting up")
    return _status


def gpu_status_if_ready() -> Optional[GpuStatus]:
    """What ``gpu_status`` found, or None while it hasn't. Never waits or imports anything."""
    return _switched_off() or _status


def gpu_utilisation() -> Optional[int]:
    """How busy the GPU is right now, in percent, from ``nvidia-smi`` (it comes with the driver). None if unknown.

    Runs a program, so don't call it from the UI thread."""
    import subprocess

    try:
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)  # no console flashing up on Windows
        out = subprocess.run(
            ["nvidia-smi", "--query-gpu=utilization.gpu", "--format=csv,noheader,nounits", "-i", "0"],
            capture_output=True, text=True, timeout=3, creationflags=flags, stdin=subprocess.DEVNULL,
        )
        return max(0, min(100, int(out.stdout.strip().splitlines()[0]))) if out.returncode == 0 else None
    except Exception:
        return None


def _probe() -> GpuStatus:
    # In a built app without the GPU build's runtime hook, CuPy's search for CUDA libraries
    # would start the app again
    if getattr(sys, "frozen", False) and not os.environ.get("STEMLIGHT_CUDA_HOOK"):
        return GpuStatus(False, "", "not a GPU build")
    try:
        import cupy as cp

        if cp.cuda.runtime.getDeviceCount() < 1:
            return GpuStatus(False, "", "no NVIDIA GPU")
        name = cp.cuda.runtime.getDeviceProperties(0)["name"]
        name = name.decode() if isinstance(name, bytes) else str(name)
        # compiles and runs the kernels on a tiny case, so a broken installation shows up here
        score_sets(np.array([[0, 1]], dtype=np.int32), 2, (2, 2), 2)
        score_sets(np.array([[0, 1]], dtype=np.int32), 2, (2, 2), 2, model=GpuModel(True, True, (0.1, 0.1)))
        release()
        return GpuStatus(True, name, "")
    except Exception as err:
        return GpuStatus(False, "", _short_reason(err))


def _short_reason(err: Exception) -> str:
    if isinstance(err, ModuleNotFoundError):
        return "CuPy not installed"
    text = f"{type(err).__name__} {err}".lower()
    if "insufficientdriver" in text or "insufficient driver" in text:
        return "driver too old"
    if "nodevice" in text or "no cuda-capable device" in text:
        return "no NVIDIA GPU"
    if "libcuda.so" in text or "nvcuda.dll" in text:
        return "no NVIDIA driver"
    return type(err).__name__


# ---------------------------------------------------------------------------
# Which searches it takes on
# ---------------------------------------------------------------------------

def gpu_eligible(
    solver_type: str,
    nylium_type: int,
    brute_force: bool,
    num_disps: int,
    cycles: int,
    positions: int,
    model_options: bool = False,
    cleared_factor: float = 1.0,
) -> bool:
    """Whether a search is one the GPU can do and big enough to gain from it. Doesn't look for a GPU.

    It does Light and Kirkwood, blocked blocks, cleared dispensers (searched or pinned) and the model options;
    only Exact and more than ``GPU_MAX_DISPENSERS`` dispensers stay on the CPU.
    ``model_options``: the y+1 options or finite post-round growth are on. The CPU scores every layout one at a
    time then, so a smaller search is already worth the GPU. ``cleared_factor`` is how many more layouts the CPU
    has to look at with cleared dispensers searched (``bnb.cleared_search_factor``, or 2^N for Brute Force)."""
    from src.optimiser.bnb import KIRKWOOD_WEIGHT, PARALLEL_FROM_WORK, WARPED_WEIGHT  # it imports this module

    if solver_type == SOLVER_EXACT:
        return False
    scored_one_at_a_time = model_options or (brute_force and nylium_type == WARPED)
    weight = WARPED_WEIGHT if scored_one_at_a_time else (LIGHT_GPU_WEIGHT if solver_type == SOLVER_LIGHT else KIRKWOOD_WEIGHT)
    return (
        2 <= num_disps <= GPU_MAX_DISPENSERS
        and positions * min(math.factorial(num_disps), 5040) * weight * max(1.0, cleared_factor) >= PARALLEL_FROM_WORK
    )


# ---------------------------------------------------------------------------
# Scoring
# ---------------------------------------------------------------------------

_kernel = None
_engines: dict = {}  # (platform, blocked blocks, Light, dtype) -> tables on the GPU
_trees: dict = {}  # dispensers -> (levels on the GPU, later steps on the GPU, final orders of one pass)
_orders: dict = {}  # dispensers -> every final order, over all the passes

# One pair row's update: block x, and the dispenser at ``te``'s block, both empty after ``td`` fires
# [P1 Eq. 10-12 (eq:c3, eq:c4, eq:kirk), P2 Eq. 3-5 (eq:kirk_Petd, eq:kirk_Pe, eq:kappa)], as in batch_orders._step;
# [P2 Prop. D.1(2) (prop:compact_engine)] 0/0 guard drops kappa to its Frechet floor
_PAIR_ARGS = (
    "T qxe, T qxd, T qed, T qte, T qtd, T qx, T q1te, int64 td, int64 te, int64 x, int64 n, "
    "raw T alpha, raw T m9ps"
)
_PAIR_CODE = """
    if (x == te) { out = q1te; }
    else if (x == td) { out = m9ps[td * n + te] * qed; }
    else {
        T denom = qx * (qte * qtd);
        T kirkwood = denom > (T)1e-15 ? (qxe * qxd * qed) / denom : (T)0;
        T low = max((T)0, max(qxe + qxd - qx, max(qxe + qed - qte, qxd + qed - qtd)));
        T high = min(qxe, min(qxd, qed));
        out = qxe - alpha[(td * n + te) * n + x] * min(max(kirkwood, low), high);
    }
"""


# What the hats of the fungi grown between cycles do to each block (``_MidHarvestCanopies.grow``): over the 24
# blocks around a block y (the active ones only, ``nbr``; ``nbr_ring`` their distance), a fungus grown at z leaves
# y without a popped root with chance 1 - g(z) p (p1 on ring 1, p2 on ring 2), and without a wart block on it with
# 1 - g(z) ps (ring 2 only)
_HAT_ARGS = "raw T g, int32 n, raw int32 nbr, raw int32 nbr_ring, T p1, T p2, T ps"
_HAT_CODE = """
    int cell = i % n;
    int base = i - cell;
    T keep = (T)1;
    T free_of_wart = (T)1;
    for (int j = 0; j < 24; j++) {
        int z = nbr[cell * 24 + j];
        if (z < 0) continue;
        T gz = g[base + z];
        int ring = nbr_ring[cell * 24 + j];
        keep *= (T)1 - gz * (ring == 1 ? p1 : p2);
        if (ring == 2) free_of_wart *= (T)1 - gz * ps;
    }
    miss = keep;
    sigma = free_of_wart;
"""
# P_e'(x) = E[e'_x e'_te] when each block is emptied independently with chance c ([P1 §11.1])
_POP_ARGS = "T p, T cx, T ct, T qt, T qx"
_POP_CODE = "out = cx * ct + cx * ((T)1 - ct) * qt + ((T)1 - cx) * ct * qx + ((T)1 - cx) * ((T)1 - ct) * p"
_kernels: dict = {}


def _hat_kernel(cp):
    if "hat" not in _kernels:
        _kernels["hat"] = cp.ElementwiseKernel(_HAT_ARGS, "T miss, T sigma", _HAT_CODE, "stemlight_hats")
    return _kernels["hat"]


def _pop_kernel(cp):
    if "pop" not in _kernels:
        _kernels["pop"] = cp.ElementwiseKernel(_POP_ARGS, "T out", _POP_CODE, "stemlight_pop_pairs")
    return _kernels["pop"]


def _pair_kernel(cp):
    global _kernel
    if _kernel is None:
        _kernel = cp.ElementwiseKernel(_PAIR_ARGS, "T out", _PAIR_CODE, "stemlight_kirkwood_pair")
    return _kernel


class _Geometry(NamedTuple):
    """One platform's tables on the GPU, in the engines' numbering: the active blocks (the platform less its blocked
    blocks) in grid order."""
    n: int
    s_cell: object
    m9_self: object
    alpha_all: object
    m9_pair: object
    one_m_sdiag: float
    lam: object  # chance a cleared dispenser's block gets jammed by a stem, per block
    nbr: object  # the blocks within 2 of each block, 24 slots (-1 for none)
    nbr_ring: object  # and how far (1 or 2)
    near3: object  # (blocks, blocks): 1 where the second is within 3 of the first (a twisting vine's reach)


def _geometry(cp, size: Tuple[int, int], blocked: tuple, light: bool, dtype) -> _Geometry:
    """The tables of ``_KirkwoodGridEngine`` (or ``_LightGridEngine``, which has no pair tables) on the GPU."""
    key = (size, blocked, light, np.dtype(dtype).name)
    if key not in _engines:
        from src.optimiser.bnb import _KirkwoodGridEngine, _LightGridEngine

        engine = (_LightGridEngine if light else _KirkwoodGridEngine)(size[0], size[1], blocked)
        close = (engine.ring >= 1) & (engine.ring <= 2)
        nbr = np.full((engine.n, 24), -1, dtype=np.int32)
        ring = np.zeros((engine.n, 24), dtype=np.int32)
        for cell in range(engine.n):
            near = np.flatnonzero(close[cell])
            nbr[cell, :len(near)] = near
            ring[cell, :len(near)] = engine.ring[cell, near]
        empty = np.zeros(1)
        _engines[key] = _Geometry(
            engine.n, cp.asarray(engine.s_cell, dtype=dtype),
            *(cp.asarray(a, dtype=dtype) for a in (
                (empty, empty, empty) if light else (engine.m9_self, engine.alpha_all, engine.m9_pair_scalar))),
            float(engine.one_m_sdiag) if light else 1.0 - engine.s_diag,
            cp.asarray(engine.cleared_growth, dtype=dtype), cp.asarray(nbr.ravel()), cp.asarray(ring.ravel()),
            cp.asarray(engine.ring <= 3, dtype=dtype),
        )
    return _engines[key]


def _firing_tree(cp, m: int) -> tuple:
    """Which rows come from which, so orders that start the same way share that work.

    ``levels[h]`` is (parent row, position firing, positions still to fire after it, all other positions)
    for firing h of the first cycle, and ``later[h]`` the last three for every order in later cycles.
    Above ``PASS_DISPENSERS`` the tree only holds the orders that start 0, 1, ... for the extra firings;
    reordering the positions then covers every other start (see ``_passes``).
    """
    if m not in _trees:
        def _table(rows, width):
            return cp.asarray(np.array(rows, dtype=np.int64).reshape(len(rows), width))

        def _others(k):
            return [e for e in range(m) if e != k]

        levels, prefixes = [], [()]
        for h in range(m):
            parent, fires, remain, nxt = [], [], [], []
            for row, prefix in enumerate(prefixes):
                for k in (h,) if h < m - PASS_DISPENSERS else range(m):
                    if k not in prefix:
                        parent.append(row)
                        fires.append(k)
                        remain.append([e for e in range(m) if e != k and e not in prefix])
                        nxt.append(prefix + (k,))
            levels.append((
                cp.asarray(parent), cp.asarray(fires), _table(remain, m - h - 1),
                _table([_others(k) for k in fires], m - 1),
            ))
            prefixes = nxt
        final = np.array(prefixes, dtype=np.intp)  # in itertools.permutations order
        later = [
            (
                cp.asarray(final[:, h]), _table([row[h + 1:] for row in prefixes], m - h - 1),
                _table([_others(row[h]) for row in prefixes], m - 1),
            )
            for h in range(m)
        ]
        _trees[m] = (levels, later, final)
    return _trees[m]


def _passes(m: int) -> list:
    """The orders to put each set's positions in, one per pass: every start, then the rest as they were."""
    return [
        list(start) + [k for k in range(m) if k not in start]
        for start in itertools.permutations(range(m), max(0, m - PASS_DISPENSERS))
    ]


def _all_orders(cp, m: int) -> np.ndarray:
    """Every firing order, in itertools.permutations order."""
    if m not in _orders:
        final = _firing_tree(cp, m)[2]
        _orders[m] = np.concatenate([np.array(arrangement, dtype=np.int8)[final] for arrangement in _passes(m)])
    return _orders[m]


def _fire(cp, geo, cells, q0, p, parent, fires, others, keep_own):
    """Fire position ``fires[r]`` in row r of every set. Returns (new q, new p, bone meal used).

    ``others`` are the pair rows still wanted, and ``keep_own`` the firing dispenser's own one. With
    ``parent`` None the rows carry straight on and ``p`` is updated in place. Light (``p`` None) has no pair rows.
    """
    n = q0.shape[2]
    td = cells[:, fires]
    qtd = cp.take_along_axis(q0, td[:, :, None], axis=2)  # [P1 Eq. 13 (eq:final)] B_raw += Q(t_d)
    if p is None:
        # [P1 Eq. 2 (eq:stem)] Light: Q'(x) = Q(x) (1 - s_d(x) Q(t_d)); [P2 Eq. 1 (eq:kirk_Q)] Q'(t_d) = (1 - s_0) Q(t_d)
        q1 = q0 * (1.0 - geo.s_cell[td] * qtd)
        return cp.where(cp.arange(n) == td[:, :, None], qtd * geo.one_m_sdiag, q1), None, qtd[:, :, 0]
    s_cell, m9_self, alpha, m9_pair = geo.s_cell, geo.m9_self, geo.alpha_all, geo.m9_pair
    rows = cp.arange(len(fires))
    own = p[:, rows if parent is None else parent, fires]
    q1 = q0 - s_cell[td] * own  # [P1 Eq. 8 (eq:c1), P2 Eq. 1 (eq:kirk_Q)]
    count = others.shape[1]
    if not count and not keep_own:
        return q1, None, qtd[:, :, 0]

    p1 = p if parent is None else p[:, parent]
    if keep_own:
        q1td = cp.take_along_axis(q1, td[:, :, None], axis=2)
        p1[:, rows, fires] = cp.where(cp.arange(n) == td[:, :, None], q1td, m9_self[td] * own)  # [P1 Eq. 9 (eq:c2)]
    if count:
        te = cells[:, others]
        qxe = p1[:, rows[:, None], others]
        qed = cp.take_along_axis(qxe, td[:, :, None, None].repeat(count, 2), axis=3)
        qte = cp.take_along_axis(q0, te, axis=2)[..., None]
        q1te = cp.take_along_axis(q1, te, axis=2)[..., None]
        p1[:, rows[:, None], others] = _pair_kernel(cp)(
            qxe, own[:, :, None, :], qed, qte, qtd[:, :, :, None], q0[:, :, None, :], q1te,
            td[:, :, None, None], te[..., None], cp.arange(n, dtype=cp.int64), n, alpha, m9_pair,
        )
    return q1, p1, qtd[:, :, 0]


def _at(cp, values, cells):
    """``values[set, row, cells[set, k]]`` for every dispenser k: (sets, rows, m)."""
    sets, rows = values.shape[:2]
    index = cp.ascontiguousarray(cp.broadcast_to(cells[:, None, :], (sets, rows, cells.shape[1])))
    return cp.take_along_axis(values, index, axis=2)


def _clear_slot(cp, geo, cells, q, p, state, fires, others, clearing):
    """Clear the dispenser at position ``fires[r]`` of row r, after a cycle, where ``clearing`` (sets, rows) says it
    is a cleared one. Same as ``batch_orders.clear_pairs``, all rows at once; ``p`` and ``state`` change in place.
    Returns the new q. ``state`` is (a, items, grown): the chance it isn't jammed and the foliage it has had, per
    position, and the fungi grown on the cleared blocks."""
    a, items, grown = state
    sets, rows_n, n = q.shape
    rows = cp.arange(rows_n)
    td = cells[:, fires]
    lam = geo.lam[td]
    a_k = a[:, rows, fires]
    at_td = cp.arange(n) == td[:, :, None]
    qtd = cp.take_along_axis(q, td[:, :, None], axis=2)[:, :, 0]
    # [P1 §10.3, Eq. 26 (eq:jam_marginal)] occupancy a_d - Q(t_d); a'_d = Q'(t_d) = (1 - lambda_d) a_d + lambda_d Q(t_d)
    occupied = cp.maximum(0.0, a_k - qtd)
    new_a = qtd + (1.0 - lam) * occupied
    if p is not None:
        own = p[:, rows, fires]
        # [P1 §10.3, Eq. 27 (eq:jam_pair)] block x empty and the dispenser not jammed, only known exactly before any jamming
        unjammed = cp.minimum(cp.maximum(a_k[:, :, None] * q, own), q)
        row = cp.maximum(0.0, cp.minimum(own + (1.0 - lam)[:, :, None] * (unjammed - own),
                                         cp.minimum(q, new_a[:, :, None])))
        row = cp.where(at_td, new_a[:, :, None], row)
        p[:, rows, fires] = cp.where(clearing[:, :, None], row, own)
        te = cells[:, others]
        sets_i, rows_i = cp.arange(sets)[:, None, None], rows[None, :, None]
        at = (sets_i, rows_i, others[None], td[:, :, None])
        p[at] = cp.where(clearing[:, :, None], cp.take_along_axis(row, te, axis=2), p[at])
    q = cp.where(at_td & clearing[:, :, None], new_a[:, :, None], q)
    a[:, rows, fires] = cp.where(clearing, new_a, a_k)
    gone = cp.where(clearing, occupied, 0.0)
    items[:, rows, fires] += gone
    if grown is not None:  # [P1 §11.1] a fungus grows on the cleared block with chance lambda of what was on it
        at = (cp.arange(sets)[:, None], rows[None, :], td)
        grown[at] += lam * gone
    return q


def _between_cycles(cp, model, geo, cells, q, p, roots, waiting, state, cleared):
    """What the fungi grown during the harvest do between two cycles, in every row at once. Returns (q, roots, waiting)
    and changes ``p`` and ``state`` in place. [P1 §11.1 (subsec:wart_replacement)], as ``_kirkwood_canopy_step`` does.

    ``cleared`` is (sets, 1, blocks): 1 on a cleared dispenser's block, whose roots go with the clearing and which
    grows no waiting fungus (it grew ``state``'s ``grown``)."""
    sets, rows, n = q.shape
    grown = FUNG_GROWTH_CHANCE * waiting
    waiting = waiting - grown
    if state is not None and state[2] is not None:
        grown = grown + state[2]
        state[2][...] = 0.0
    if cleared is not None:
        roots = roots * (1.0 - cleared)
    pop_ring2 = WART_Y1_RING2_AIR_PROB if model.wart_occlusion else WART_Y1_LOW_PROB
    miss, sigma = cp.empty_like(grown), cp.empty_like(grown)
    _hat_kernel(cp)(
        grown, n, geo.nbr, geo.nbr_ring, WART_Y1_LOW_PROB if model.root_popping else 0.0,
        pop_ring2 if model.root_popping else 0.0, WART_Y1_RING2_PROB if model.wart_occlusion else 0.0, miss, sigma,
    )
    if model.root_popping:
        pop = 1.0 - miss
        occupied = cp.maximum(1.0 - q, 1e-30)
        chance = cp.clip(pop * roots / occupied, 0.0, 1.0)  # a hat empties an occupied block with this chance
        roots = roots * (1.0 - pop)
        if p is not None:
            chance_t, q_t = _at(cp, chance, cells), _at(cp, q, cells)
            _pop_kernel(cp)(p, chance[:, :, None, :], chance_t[..., None], q_t[..., None], q[:, :, None, :], p)
        q = chance + (1.0 - chance) * q
    if model.wart_occlusion:
        sigma_t = _at(cp, sigma, cells)
        q = q * sigma
        if p is not None:
            p *= sigma[:, :, None, :]
            p *= sigma_t[..., None]
        if state is not None:  # a wart block on an emptied cleared block can't be cleared: jammed for good
            state[0] *= sigma_t
    if p is not None:
        k = cp.arange(cells.shape[1])
        p[cp.arange(sets)[:, None, None], cp.arange(rows)[None, :, None], k[None, None, :], cells[:, None, :]] = _at(cp, q, cells)
    return q, roots, waiting


def _score_on_device(cp, cells, size, cycles, dtype, model=None, clear=None, blocked=(), light=False):
    sets, m = cells.shape
    geo = _geometry(cp, size, blocked, light, dtype)
    n = geo.n
    levels, later, _ = _firing_tree(cp, m)
    cells = cp.asarray(cells, dtype=cp.int64)
    q = cp.ones((sets, 1, n), dtype=dtype)
    p = None if light else cp.ones((sets, 1, m, n), dtype=dtype)  # p[:, :, k, x]: block x and dispenser k's block both empty
    bm = cp.zeros((sets, 1), dtype=dtype)
    hats = model is not None and (model.wart_occlusion or model.root_popping) and cycles >= 2
    clearing_any = clear is not None and cycles >= 2 and bool(np.any(clear))
    chances = None if model is None else model.fungus_chances
    # [P1 Eq. (eq:freal_timed)] fungi = sum over cycles of (foliage the cycle put on) x its chance; composted = all foliage - fungi
    track = hats or chances is not None or clearing_any
    fungi = grown_total = roots = waiting = state = cleared_cells = None
    if clearing_any:
        is_clear = cp.asarray(clear)  # (sets, m)
        lam_pos = geo.lam[cells]
        # cleared blocks grow their fungi by their own rule (lambda), whatever the model says
        cleared_cells = cp.zeros((sets, 1, n), dtype=dtype)
        cleared_cells[cp.arange(sets)[:, None], 0, cells] = is_clear.astype(dtype)

    def _cycle_ends(cycle):
        """The foliage this cycle put on (before any hats act): the fungi and the foliage total so far."""
        nonlocal fungi, grown_total, roots, waiting, q, qs, p, state
        put_on = qs - q
        total = put_on.sum(axis=2)
        chance = CRMS_FUNG_CHANCE if chances is None else chances[cycle]
        if clearing_any:  # a cleared block's foliage grows into fungi with its own chance
            on_cleared = _at(cp, put_on, cells) * is_clear[:, None, :]
            fungi_c = chance * (total - on_cleared.sum(axis=2)) + (on_cleared * lam_pos[:, None, :]).sum(axis=2)
        else:
            fungi_c = chance * total
        fungi = fungi_c if fungi is None else fungi + fungi_c
        grown_total = total if grown_total is None else grown_total + total
        if cycle < cycles - 1:
            if hats:
                roots = CRMS_ROOTS_CHANCE * put_on if roots is None else roots + CRMS_ROOTS_CHANCE * put_on
                keep = CRMS_FUNG_CHANCE * put_on if cleared_cells is None else CRMS_FUNG_CHANCE * put_on * (1.0 - cleared_cells)
                waiting = keep if waiting is None else waiting + keep
            if clearing_any:  # [P1 §9, Prop. 6 (prop:clear_kw)] clear between cycles only, one at a time in firing order
                if state is None:
                    rows_n = q.shape[1]
                    state = [cp.ones((sets, rows_n, m), dtype=dtype), cp.zeros((sets, rows_n, m), dtype=dtype),
                             cp.zeros((sets, rows_n, n), dtype=dtype) if hats else None]
                for fires, _remain, others in later:
                    q = _clear_slot(cp, geo, cells, q, p, state, fires, others, is_clear[:, fires])
            if hats:
                q, roots, waiting = _between_cycles(cp, model, geo, cells, q, p, roots, waiting, state, cleared_cells)
        qs = q

    # in the last cycle only the dispensers yet to fire still need their pair rows
    for parent, fires, remain, others in levels:
        last = cycles == 1
        q, p, used = _fire(cp, geo, cells, q[:, parent], p, parent, fires, remain if last else others, not last)
        bm = bm[:, parent] + used
    qs = cp.ones_like(q)
    if track:
        _cycle_ends(0)
    for cycle in range(1, cycles):
        last = cycle == cycles - 1
        for fires, remain, others in later:
            q, p1, used = _fire(cp, geo, cells, q, p, None, fires, remain if last else others, not last)
            p = p if p1 is None else p1
            bm = bm + used
        if track:
            _cycle_ends(cycle)
    if not track:  # [P1 Eq. 13 (eq:final)]
        grown_total = (1.0 - q).sum(axis=2)
        fungi = grown_total * CRMS_FUNG_CHANCE
    return cp.asnumpy(fungi), cp.asnumpy(bm), cp.asnumpy(grown_total - fungi)


def _score_warped_on_device(cp, cells, size, cycles, dtype, gammas, clear, blocked):
    """Warped's foliage, sprouts and twisting vines for every firing order (``_warped_foliage_grids``): the Light
    model's firing plus what grows after it. Returns (fungi, bone meal used, foliage left to compost)."""
    sets, m = cells.shape
    geo = _geometry(cp, size, blocked, True, dtype)
    n = geo.n
    levels, later, _ = _firing_tree(cp, m)
    cells = cp.asarray(cells, dtype=cp.int64)
    clearing_any = clear is not None and cycles >= 2 and bool(np.any(clear))
    if clearing_any:
        is_clear = cp.asarray(clear)
    zeros = lambda *shape: cp.zeros(shape, dtype=dtype)  # noqa: E731
    # per row: foliage chance, bone meal, the foliage placed, the twisting vines, the fungi, and for a cleared
    # block what of those landed on it (a clear takes the first two off; its fungi aren't cleared)
    state = {"f": zeros(sets, 1, n), "bm": zeros(sets, 1), "placed": zeros(sets, 1), "vines": zeros(sets, 1),
             "fungi": zeros(sets, 1)}
    if clearing_any:
        state.update(placed_at=zeros(sets, 1, m), vines_at=zeros(sets, 1, m))
        # a cleared block's fungi weigh the jam chance (0.4 * 13% on the edge, 0 inside), every cycle, and stay
        w_pos = geo.lam[cells] * (WARP_FUNG_CHANCE / CRMS_FUNG_CHANCE)

    def fire(parent, fires, gamma):
        if parent is not None:
            for key in state:
                state[key] = state[key][:, parent]
        f = state["f"]
        td = cells[:, fires]
        at_td = cp.arange(n) == td[:, :, None]
        free = 1.0 - cp.take_along_axis(f, td[:, :, None], axis=2)  # the dispenser's block is clear
        state["bm"] = state["bm"] + free[:, :, 0]  # [P1 Eq. 13 (eq:final)] B_raw += Q(t_d)
        # a draw on the dispenser's own block counts once, not times the chance it is clear
        chance = cp.where(at_td, geo.s_cell[td], geo.s_cell[td] * free)
        new = (1.0 - f) * chance
        f = f + new
        sprouts = (1.0 - f) * chance  # [Warped v1.2.0 — unpapered] each placed foliage also sprouts
        f = f + sprouts
        # twisting vines spread over the 7x7 around the dispenser
        free_after = 1.0 - cp.take_along_axis(f, td[:, :, None], axis=2)
        vines = (1.0 - f) * cp.where(at_td, TWISTING_SEL_CHANCE, TWISTING_SEL_CHANCE * free_after) * geo.near3[td]
        state["f"] = f + vines
        state["placed"] = state["placed"] + new.sum(axis=2)
        state["vines"] = state["vines"] + vines.sum(axis=2)
        state["fungi"] = state["fungi"] + new.sum(axis=2) * (WARP_FUNG_CHANCE * gamma)
        if clearing_any:
            state["placed_at"] = state["placed_at"] + _at(cp, new, cells)
            state["vines_at"] = state["vines_at"] + _at(cp, vines, cells)
            on_cleared = _at(cp, new, cells) * is_clear[:, None, :]
            state["fungi"] = state["fungi"] - (on_cleared * (WARP_FUNG_CHANCE - w_pos[:, None, :]) * gamma).sum(axis=2)

    def clear_cells():
        """Between cycles a cleared dispenser's block loses what is on it."""
        flags = is_clear[:, None, :]
        for total, at in (("placed", "placed_at"), ("vines", "vines_at")):
            state[total] = state[total] - (state[at] * flags).sum(axis=2)
            state[at] = state[at] * ~flags
        mask = cp.zeros((sets, 1, n), dtype=bool)
        mask[cp.arange(sets)[:, None], 0, cells] = is_clear
        state["f"] = cp.where(mask, 0.0, state["f"])

    gamma = lambda c: 1.0 if gammas is None else gammas[c]  # noqa: E731
    for parent, fires, _remain, _others in levels:
        fire(parent, fires, gamma(0))
    for cycle in range(cycles):
        if cycle:
            for fires, _remain, _others in later:
                fire(None, fires, gamma(cycle))
        if clearing_any and cycle < cycles - 1:
            clear_cells()
    composted = state["placed"] + state["vines"] * TWISTING_COMPOST_WEIGHT - state["fungi"]  # sprouts and 2/3 of the vines don't drop, the rest compost at 50%
    return cp.asnumpy(state["fungi"]), cp.asnumpy(state["bm"]), cp.asnumpy(composted)


def score_sets(
    cells: np.ndarray, m: int, n_width_len: Tuple[int, int], cycles: int, dtype=np.float32,
    model: Optional[GpuModel] = None, with_compost: bool = False, clear: Optional[np.ndarray] = None,
    blocked: Iterable[int] = (), light: bool = False, warped: bool = False, cancel=None,
) -> tuple:
    """Score every firing order of many sets of positions on the GPU.

    ``cells`` is (sets, m) cell indices: of the active blocks (the platform's less ``blocked``, in grid order, as
    the engines number them) of a (length, width) platform. Returns (fungi, raw_bm, final_orders): the first two are
    (sets, m!), and in column j the dispensers fire in the order ``cells[s][final_orders[j]]``. ``model`` adds
    the y+1 options and finite post-round growth, ``with_compost`` adds a fourth array: the foliage left to compost,
    (sets, m!), which isn't 8 fungi then. ``clear`` is (sets, m) True where the dispenser at that position is a
    cleared one, ``light`` scores with the Light model. ``warped`` scores Warped Brute Force's way instead, with the
    ``model``'s ``fungus_chances`` as the gamma_c of each cycle (None for all 1): it returns the fungi, the bone meal
    used and the foliage left to compost, as ``warped_calc_fung_dist`` has them. ``cancel`` (a function) is polled
    between the groups of passes of 8+ dispensers; when it says True this raises ``GpuUnavailable``.
    """
    try:
        import cupy as cp
    except Exception as err:
        raise GpuUnavailable(_short_reason(err)) from err

    cells = np.asarray(cells, dtype=np.int32).reshape(-1, m)
    blocked = tuple(sorted(int(b) for b in blocked))
    if clear is not None:
        clear = np.asarray(clear, dtype=bool).reshape(-1, m)
    out_of_memory = False
    try:
        arrangements = np.array(_passes(m), dtype=np.intp)  # (passes, m)
        group = _passes_at_once(cp, m, len(cells), geometry_size(n_width_len, blocked), dtype)
        parts = []
        for first in range(0, len(arrangements), group):
            arr = arrangements[first:first + group]
            count = len(arr)
            # the passes of a group go through the GPU as extra sets, so a launch has enough work in it
            stacked = np.concatenate([cells[:, a] for a in arr])
            stacked_clear = None if clear is None else np.concatenate([clear[:, a] for a in arr])
            if warped:
                part = _score_warped_on_device(cp, stacked, tuple(n_width_len), cycles, dtype,
                                               None if model is None else model.fungus_chances, stacked_clear, blocked)
            else:
                part = _score_on_device(cp, stacked, tuple(n_width_len), cycles, dtype, model, stacked_clear, blocked, light)
            # (count * sets, rows) -> (sets, count * rows), pass by pass
            parts.append(tuple(
                x.reshape(count, len(cells), -1).transpose(1, 0, 2).reshape(len(cells), -1) for x in part))
            if cancel is not None and cancel():
                raise GpuUnavailable("cancelled")
        fungi, raw_bm, compost = (np.concatenate([part[i] for part in parts], axis=1) for i in (0, 1, 2))
    except cp.cuda.memory.OutOfMemoryError:
        out_of_memory = True  # dealt with out here, once the arrays held by the traceback are gone
    if out_of_memory:
        release()
        if len(cells) <= 1:
            raise GpuUnavailable("out of GPU memory")
        half = len(cells) // 2
        parts = [score_sets(cells[a:b], m, n_width_len, cycles, dtype, model, True,
                            None if clear is None else clear[a:b], blocked, light, warped, cancel)
                 for a, b in ((0, half), (half, len(cells)))]
        fungi, raw_bm, compost = (np.concatenate([part[i] for part in parts]) for i in (0, 1, 3))
    if with_compost:
        return fungi, raw_bm, _all_orders(cp, m), compost
    return fungi, raw_bm, _all_orders(cp, m)


def geometry_size(size, blocked) -> int:
    """Blocks of the platform that are in play."""
    return int(size[0]) * int(size[1]) - len(blocked)


def _passes_at_once(cp, m: int, sets: int, n: int, dtype) -> int:
    """How many passes (see ``_passes``) to score in one go: as many as fit in the memory budget, so each launch has
    plenty of work in it (a pass alone is launch-bound), and a group still takes well under a second or two."""
    count = len(_passes(m))
    if count == 1:
        return 1
    free = cp.cuda.runtime.memGetInfo()[0] + cp.get_default_memory_pool().free_bytes()
    per_pass = sets * math.factorial(PASS_DISPENSERS) * (m + 4) * n * np.dtype(dtype).itemsize * 4
    return int(max(1, min(count, min(free * 0.35, GROUP_BYTES) // max(per_pass, 1))))


def max_chunk_sets(m: int, cells_on_platform: int, dtype=np.float32) -> int:
    """How many sets fit comfortably in the GPU memory that's free."""
    import cupy as cp

    free = cp.cuda.runtime.memGetInfo()[0] + cp.get_default_memory_pool().free_bytes()
    per_pass = math.factorial(min(m, PASS_DISPENSERS))
    per_set = per_pass * m * cells_on_platform * np.dtype(dtype).itemsize * 6
    return max(1, min(int(free * 0.4 / per_set), MAX_CHUNK_ORDERS // math.factorial(m)))


def release() -> None:
    """Give back the GPU memory CuPy is holding on to. Never raises."""
    try:
        cupy = sys.modules.get("cupy")
        if cupy is not None:
            cupy.get_default_memory_pool().free_all_blocks()
    except Exception:
        pass


def screen_orders(
    fungi: np.ndarray,
    raw_bm: np.ndarray,
    floor: float,
    collect: bool,
    compost: float,
    beta_eff: float,
    min_net_bm: Optional[float],
    exact_3d: bool = False,
    compost_bm: Optional[np.ndarray] = None,
) -> np.ndarray:
    """Which float32 results (sets, orders) have to be scored again exactly.

    ``compost`` is the bone meal composted per fungus, ``beta_eff`` is the linear net bone meal
    surplus per fungus before production bone meal, and ``min_net_bm`` is the required minimum
    per-harvest Net Bone Meal (None for no limit). In exact 3D mode (``exact_3d=True``), linear
    Net BM is a sound upper bound so ``strict`` cannot raise ``floor`` before 3D verification.
    ``compost_bm`` (sets, orders) is the bone meal the foliage left to compost makes, when that isn't
    ``compost`` per fungus (the model options): ``compost`` is then not used.
    """
    fungi = fungi.astype(np.float64)
    if min_net_bm is None:
        loose = strict = fungi > 1e-12
    else:
        # [P2 Eq. 13-14 (eq:bm_feas, eq:bm_pred)] Linear upper bound on Net BM: (beta_eff + compost) * F - B_raw >= min_net_bm
        net = (beta_eff + compost) * fungi - raw_bm if compost_bm is None else beta_eff * fungi - raw_bm + compost_bm
        loose = (fungi > 1e-12 - EPS_F) & (net >= min_net_bm - EPS_BM)
        if exact_3d:
            # 3D canopy overlap can lower Net BM below linear, so never tighten floor from GPU linear check
            strict = np.zeros_like(loose)
        else:
            strict = (fungi > EPS_F) & (net >= min_net_bm + EPS_BM)
    surest = np.where(strict, fungi, -np.inf).max(axis=1)
    top = float(surest.max(initial=-np.inf))
    if top > -np.inf:
        # [P2 Thm. 8.2 (thm:global_opt_ext)] relative tolerance cutoff (1 - delta) F_inc
        floor = max(floor, (top - EPS_F) * (1.0 - OPTIMAL_TOL_EXACT if collect else 1.0))
    return loose & (fungi >= np.maximum(surest, floor)[:, None] - EPS_F)
