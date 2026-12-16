"""Optional NVIDIA GPU scoring of Kirkwood firing orders, for the research version.

Same maths as ``src/model/batch_orders.py`` (no cleared cells or blocked blocks), with an extra axis so one
call scores every firing order of many position sets. 8 and 9 dispensers are done in passes, one for
each way the order can start. CuPy is only imported once the GPU is asked
for in research mode, so nothing else needs it.
"""
import itertools
import math
import os
import sys
import threading
from typing import NamedTuple, Optional, Tuple

import numpy as np

from src.core.constants import OPTIMAL_TOL_EXACT, SOLVER_EXACT, SOLVER_LIGHT, WARPED

RESEARCH = os.environ.get("STEMLIGHT_RESEARCH") == "1"
GPU_DISABLED = os.environ.get("STEMLIGHT_GPU") == "0"

# [Heuristic — non-paper] float32 error margins, measured; orders kept are scored again in float64
EPS_F = 1e-5  # float32 fungi can be out by about 4e-7 with one cycle, 2e-6 with more
EPS_BM = 1e-4  # and the bone meal test below by about 2e-6
MAX_KEPT = 64  # orders of one set to score again one by one, before scoring the whole set is cheaper
GPU_MAX_DISPENSERS = 9
PASS_DISPENSERS = 7  # more than this and their orders don't fit in GPU memory at once
MAX_CHUNK_ORDERS = 25_000_000  # most scores to bring back at once, so they don't fill the computer's memory


class GpuStatus(NamedTuple):
    available: bool
    name: str
    reason: str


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


def gpu_status() -> GpuStatus:
    """Look for a usable GPU, once. Slow the first time (importing CuPy, compiling). Never raises."""
    global _status
    off = _switched_off()
    if off is not None:
        return off
    with _lock:
        if _status is None:
            _status = _probe()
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
    has_blocked: bool,
    include_cleared: bool,
    positions: int,
) -> bool:
    """Whether a search is one the GPU can do and big enough to gain from it. Doesn't look for a GPU."""
    from src.optimiser.bnb import KIRKWOOD_WEIGHT, PARALLEL_FROM_WORK  # it imports this module

    return (
        solver_type not in (SOLVER_LIGHT, SOLVER_EXACT)  # any other model is Kirkwood
        and not (brute_force and nylium_type == WARPED)
        and 2 <= num_disps <= GPU_MAX_DISPENSERS
        and not has_blocked
        and not (include_cleared and cycles >= 2)
        and positions * min(math.factorial(num_disps), 5040) * KIRKWOOD_WEIGHT >= PARALLEL_FROM_WORK
    )


# ---------------------------------------------------------------------------
# Scoring
# ---------------------------------------------------------------------------

_kernel = None
_engines: dict = {}  # (length, width, dtype) -> arrays on the GPU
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


def _pair_kernel(cp):
    global _kernel
    if _kernel is None:
        _kernel = cp.ElementwiseKernel(_PAIR_ARGS, "T out", _PAIR_CODE, "stemlight_kirkwood_pair")
    return _kernel


def _engine_arrays(cp, size: Tuple[int, int], dtype) -> tuple:
    key = (size, np.dtype(dtype).name)
    if key not in _engines:
        from src.optimiser.bnb import _KirkwoodGridEngine

        engine = _KirkwoodGridEngine(*size)
        _engines[key] = tuple(
            cp.asarray(a, dtype=dtype)
            for a in (engine.s_cell, engine.m9_self, engine.alpha_all, engine.m9_pair_scalar)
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
        _orders[m] = np.concatenate([np.array(arrangement, dtype=np.intp)[final] for arrangement in _passes(m)])
    return _orders[m]


def _fire(cp, engine, cells, q0, p, parent, fires, others, keep_own):
    """Fire position ``fires[r]`` in row r of every set. Returns (new q, new p, bone meal used).

    ``others`` are the pair rows still wanted, and ``keep_own`` the firing dispenser's own one. With
    ``parent`` None the rows carry straight on and ``p`` is updated in place.
    """
    s_cell, m9_self, alpha, m9_pair = engine
    rows = cp.arange(len(fires))
    n = q0.shape[2]
    td = cells[:, fires]
    own = p[:, rows if parent is None else parent, fires]
    qtd = cp.take_along_axis(q0, td[:, :, None], axis=2)  # [P1 Eq. 13 (eq:final)] B_raw += Q(t_d)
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


def _score_on_device(cp, cells, size, cycles, dtype):
    sets, m = cells.shape
    n = size[0] * size[1]
    engine = _engine_arrays(cp, size, dtype)
    levels, later, _ = _firing_tree(cp, m)
    cells = cp.asarray(cells, dtype=cp.int64)
    q = cp.ones((sets, 1, n), dtype=dtype)
    p = cp.ones((sets, 1, m, n), dtype=dtype)  # p[:, :, k, x]: block x and dispenser k's block both empty
    bm = cp.zeros((sets, 1), dtype=dtype)
    # in the last cycle only the dispensers yet to fire still need their pair rows
    for parent, fires, remain, others in levels:
        last = cycles == 1
        q, p, used = _fire(cp, engine, cells, q[:, parent], p, parent, fires,
                           remain if last else others, not last)
        bm = bm[:, parent] + used
    for cycle in range(1, cycles):
        last = cycle == cycles - 1
        for fires, remain, others in later:
            q, p1, used = _fire(cp, engine, cells, q, p, None, fires, remain if last else others, not last)
            p = p if p1 is None else p1
            bm = bm + used
    return cp.asnumpy((1.0 - q).sum(axis=2) / 9.0), cp.asnumpy(bm)  # [P1 Eq. 13 (eq:final)]


def score_sets(
    cells: np.ndarray, m: int, n_width_len: Tuple[int, int], cycles: int, dtype=np.float32
) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Score every firing order of many sets of positions on the GPU.

    ``cells`` is (sets, m) cell indices on a (length, width) platform. Returns (fungi, raw_bm,
    final_orders): the first two are (sets, m!), and in column j the dispensers fire in the order
    ``cells[s][final_orders[j]]``.
    """
    try:
        import cupy as cp
    except Exception as err:
        raise GpuUnavailable(_short_reason(err)) from err

    cells = np.asarray(cells, dtype=np.int32).reshape(-1, m)
    out_of_memory = False
    try:
        parts = [_score_on_device(cp, cells[:, a], tuple(n_width_len), cycles, dtype) for a in _passes(m)]
        fungi, raw_bm = (np.concatenate([part[i] for part in parts], axis=1) for i in (0, 1))
    except cp.cuda.memory.OutOfMemoryError:
        out_of_memory = True  # dealt with out here, once the arrays held by the traceback are gone
    if out_of_memory:
        release()
        if len(cells) <= 1:
            raise GpuUnavailable("out of GPU memory")
        half = len(cells) // 2
        parts = [score_sets(c, m, n_width_len, cycles, dtype) for c in (cells[:half], cells[half:])]
        fungi, raw_bm = (np.concatenate([part[i] for part in parts]) for i in (0, 1))
    return fungi, raw_bm, _all_orders(cp, m)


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
) -> np.ndarray:
    """Which float32 results (sets, orders) have to be scored again exactly.

    ``compost`` is the bone meal composted per fungus, ``beta_eff`` is the linear net bone meal
    surplus per fungus before production bone meal, and ``min_net_bm`` is the required minimum
    per-harvest Net Bone Meal (None for no limit). In exact 3D mode (``exact_3d=True``), linear
    Net BM is a sound upper bound so ``strict`` cannot raise ``floor`` before 3D verification.
    """
    fungi = fungi.astype(np.float64)
    if min_net_bm is None:
        loose = strict = fungi > 1e-12
    else:
        # [P2 Eq. 13-14 (eq:bm_feas, eq:bm_pred)] Linear upper bound on Net BM: (beta_eff + compost) * F - B_raw >= min_net_bm
        net = (beta_eff + compost) * fungi - raw_bm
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
