import math
import os
import time
import numpy as np
from src.optimiser import gpu_scoring
from src.core.settings import get_foliage_collection_effic, get_net_bm_use_linear
from src.core.constants import (
    CLEARED,
    CRIMSON,
    MAX_EXACT_COMPONENT_M,
    MAX_EXACT_STATE_BITS,
    MAX_EXACT_STATES,
    DEFAULT_OPTIMISER,
    DEFAULT_SOLVER,
    NETHER_FOLIAGE_SEL_CACHE,
    OPTIMISER_BNB,
    OPTIMISER_BRUTE,
    OPTIMISER_SA,
    SOLVER_DISPLAY_NAMES,
    SOLVER_EXACT,
    SOLVER_KIRKWOOD,
    SOLVER_LIGHT,
    UNCLEARED,
    WARPED,
)
from src.core.data_classes import (
    Dimensions,
    Dispenser,
    PlayerlessCore,
)
from typing import (
    List,
    Optional,
    Tuple,
)
from src.model.foliage_grid import (
    _collect_active_cells,
    _extract_disp_specs,
    _partition_connected_components,
    cleared_growth_chance,
)
from src.model import native
from src.model.batch_orders import score_all_orders
from src.optimiser.bnb import (
    y1_batch_limit,
    _trace_orders,
    _KirkwoodGridEngine,
    _LightGridEngine,
    count_blocked_subsets,
    count_canonical_subsets,
    cleared_search_factor as _cleared_search_factor,
    count_marked_subsets,
    search_processes,
)
from src.optimiser import bnb as _bnb
from functools import lru_cache
from src.core.constants import NULL_TIME
from src.model.foliage import calc_net_bm, calculate_fungus_distribution


MAX_SHOWN_SECONDS = 50 * 3600
TOO_LONG_TEXT = "≥ 50 hours (too long!!)"


def _format_eval_duration(seconds: float) -> str:
    """Format an estimated evaluation duration cleanly for UI display."""
    if seconds <= 0.0:
        return "0.00 ms"
    if seconds < 1e-5:
        return "<0.01 ms"
    if seconds < 1e-3:
        return f"~{seconds * 1e3:.2f} ms"
    if seconds < 1.0:
        return f"~{seconds * 1e3:.1f} ms"
    if seconds < 60.0:
        return f"~{seconds:.2f} s"
    if seconds < 3600.0:
        return f"~{seconds / 60.0:.1f} min"
    if seconds < MAX_SHOWN_SECONDS:
        return f"~{seconds / 3600.0:.1f} hr"
    return TOO_LONG_TEXT


# One description per foliage model, shown the same way whichever optimiser is picked
LIGHT_DETAIL = "Light model is faster but slightly less accurate when dispensers overlap."
KIRKWOOD_DETAIL = "Kirkwood deals with multi-dispenser correlations accurately."
EXACT_DETAIL = "Exact Tracking works out all correlation sets (can be very slow)."
WARPED_DETAIL = "Light uses native Warped calculations (it just takes a bit longer versus Crimson)."
BRUTE_DETAIL = "Brute Force evaluates every layout and firing order."


def _model_detail(nylium_type: int, solver_type: str) -> str:
    if nylium_type == WARPED:
        return WARPED_DETAIL
    return {SOLVER_LIGHT: LIGHT_DETAIL, SOLVER_KIRKWOOD: KIRKWOOD_DETAIL}.get(solver_type, EXACT_DETAIL)
EXACT_TOO_MANY_JAMMING = (
    "Exact Tracking can't hold this many overlapping cleared dispensers on the edge; "
    "switch Foliage Model to Kirkwood."
)
EXACT_TOO_MANY = "Exact Tracking can't hold this many overlapping dispensers; switch Foliage Model to Kirkwood."


def unsupported_model_reason(length, width, nylium_type, solver_type, disp_coords, blocked_blocks,
                             wart_occlusion=False) -> str:
    """Why the foliage model can't calculate this layout, or "" if it can.

    Only Exact Tracking has limits: on the memory its overlapping dispensers need, and on how many overlapping cleared
    dispensers can jam (edge ones, or any cleared one when wart blocks can wall it up). Warped always uses its own Light maths.
    """
    if nylium_type == WARPED or solver_type != SOLVER_EXACT:
        return ""
    blocked = _on_grid(blocked_blocks, length, width)
    if disp_coords:
        specs = _extract_disp_specs(disp_coords)
        components, windows = _partition_connected_components(length, width, specs, blocked)
        for component in components:
            jamming = sum(1 for i in component
                          if specs[i][2] and (wart_occlusion
                                              or cleared_growth_chance(specs[i][0], specs[i][1], length, width) > 0))
            if jamming and len(component) + jamming > MAX_EXACT_STATE_BITS:
                return EXACT_TOO_MANY_JAMMING
            targets = {(specs[i][0], specs[i][1]) for i in component}
            others = len(set().union(*(windows[i] for i in component)) - targets)
            if (1 << len(targets) + jamming) * (1 + others) > MAX_EXACT_STATES:
                return EXACT_TOO_MANY
    return ""


def _on_grid(blocked_blocks, length: int, width: int) -> set:
    return {
        (int(r), int(c)) for r, c in (blocked_blocks or ()) if 0 <= int(r) < length and 0 <= int(c) < width
    }


def estimate_solver_compute_info(
    length: int,
    width: int,
    num_disps: int,
    cycles: int,
    nylium_type: int = CRIMSON,
    solver_type: str = DEFAULT_SOLVER,
    disp_coords=None,
    blocked_blocks=(),
) -> dict:
    """Estimate single-evaluation runtime, feasibility, and plain guidance for a solver."""
    if solver_type not in (SOLVER_LIGHT, SOLVER_KIRKWOOD, SOLVER_EXACT):
        raise ValueError(f"Unknown solver_type: {solver_type!r}")

    warped_note = ""
    if nylium_type == WARPED:
        warped_note = " Uses native Warped calculations."

    if num_disps <= 0:
        if solver_type == SOLVER_LIGHT:
            headline = "Light (Fast)"
            detail = (
                "Place dispensers on the grid to see timing. "
                "Light is the fastest baseline model (1x)."
            )
        elif solver_type == SOLVER_KIRKWOOD:
            headline = "Kirkwood (Recommended)"
            detail = (
                "Place dispensers on the grid to see timing. "
                "Kirkwood is ~5-30x slower than Light."
            )
        else:
            headline = SOLVER_DISPLAY_NAMES[SOLVER_EXACT]
            detail = (
                "Place dispensers on the grid to see timing. Exact Tracking runs full 2^N overlap math "
                "(exponential in cluster size; ~2-10x slower than Light for small clusters)."
            )
        return {
            "estimated_seconds": 0.0,
            "formatted_time": "0.00 ms",
            "headline": headline,
            "detail": detail + warped_note,
            "feasible": True,
            "warning": "",
            "max_component_m": 0,
            "num_components": 0,
            "active_cells": 0,
            "solver_type": solver_type,
            "nylium_type": nylium_type,
        }

    blocked_set = {
        (int(r), int(c)) for r, c in blocked_blocks if 0 <= int(r) < length and 0 <= int(c) < width
    }
    if disp_coords:
        specs = _extract_disp_specs(disp_coords)
        components, _ = _partition_connected_components(length, width, specs, blocked_set)
        comp_sizes = [len(c) for c in components]
        max_comp_m = max(comp_sizes)
        num_components = len(components)
        active_cells = len(_collect_active_cells(length, width, specs, blocked_set))
        m_eff = len(specs)
    else:
        m_eff = int(num_disps)
        total_unblocked = max(0, length * width - len(blocked_set))
        active_cells = min(total_unblocked, m_eff * 25)
        comp_sizes = [m_eff]
        max_comp_m = m_eff
        num_components = 1

    c_eff = max(1, int(cycles))
    feasible = True
    warning = ""

    if nylium_type == WARPED:
        est_sec = c_eff * m_eff * (4.0e-5 + 2.5e-7 * length * width)
        formatted = _format_eval_duration(est_sec)
        headline = f"Native Warped ({formatted})"
        detail = "Uses native Warped calculations."
    elif solver_type == SOLVER_LIGHT:
        # calculate_fungus_distribution, whole: ~0.55 ms of fixed work, a little per dispenser and cycle
        est_sec = 5.5e-4 + c_eff * m_eff * 1.8e-5
        formatted = _format_eval_duration(est_sec)
        headline = f"Light ({formatted})"
        detail = "Fastest baseline model (1x speed)."
    elif solver_type == SOLVER_KIRKWOOD:
        est_sec = 4.3e-4 + c_eff * m_eff * (
            9.0e-5 + 1.2e-7 * max(1, m_eff - 1) * max(1, active_cells)
        )
        formatted = _format_eval_duration(est_sec)
        headline = f"Kirkwood ({formatted})"
        detail = "Captures overlapping foliage correlations; ~5-30x slower than Light."
    else:  # SOLVER_EXACT
        work_units = sum(mc * (2.0 ** min(mc, 1000)) for mc in comp_sizes)
        if native.available():
            # the kernel (``native.exact_grid``): a call's own cost, a little per dispenser and cycle, then the 2^N states
            est_sec = NATIVE_EXACT_BASE_S + c_eff * (m_eff * NATIVE_EXACT_PER_DISPENSER_S + work_units * NATIVE_EXACT_PER_STATE_S)
        elif max_comp_m > MAX_EXACT_COMPONENT_M:
            # past what NumPy was timed at the cost is only extrapolated: kept as the conservative figure that warns early
            est_sec = 5.0e-5 + c_eff * (m_eff * 5.0e-5 + work_units * 3.8e-6)
        else:
            # NumPy: ~0.65 ms a cycle of calls however few dispensers, then ~2 us a state of a component, a cycle
            # (measured 5x5, 4 to 14 dispensers, 3 cycles: 2.2 ms with 4, 4.1 with 8, 9.4 with 10, 28 with 12, 137 with 14)
            states = sum(2.0 ** min(mc, 1000) for mc in comp_sizes)
            est_sec = 1.0e-4 + c_eff * (6.5e-4 + states * 2.1e-6)
        formatted = _format_eval_duration(est_sec)
        headline = f"Exact Tracking ({formatted})"
        detail = "Exact Tracking (2^N, exponential in overlap size; compare with Light/Kirkwood)."
        if est_sec >= 0.5:
            warning = f"Exact Tracking calculation is slow ({formatted}) for this overlap size."

    return {
        "estimated_seconds": float(est_sec),
        "formatted_time": formatted,
        "headline": headline,
        "detail": detail,
        "feasible": feasible,
        "warning": warning,
        "max_component_m": max_comp_m,
        "num_components": num_components,
        "active_cells": active_cells,
        "solver_type": solver_type,
        "nylium_type": nylium_type,
    }


# milliseconds to score every Kirkwood firing order of one set of positions on the machine
# these were measured on: {dispensers: (1 cycle, 2 cycles)}
KIRKWOOD_BATCH_MS = {2: (0.26, 0.81), 3: (0.68, 2.0), 4: (1.35, 4.1), 5: (2.45, 8.5), 6: (6.5, 29.0), 7: (30.0, 262.0),
                     # past 7 the orders aren't scored in one batch: Branch-and-Bound on a 5x5, one process,
                     # timed over its first sets (9 with 2 cycles is from 8's ratio, as no set finished in 5 minutes)
                     8: (1250.0, 60000.0), 9: (9000.0, 430000.0)}
# the same for Light, which only needs its own figures past 7 dispensers
LIGHT_SET_MS = {8: (80.0, 560.0), 9: (780.0, 5700.0)}


@lru_cache(maxsize=1)
def _machine_slowness() -> float:
    """How long this machine takes next to the one ``KIRKWOOD_BATCH_MS`` was measured on."""
    engine = _KirkwoodGridEngine(5, 5)
    times = []
    # the NumPy code, which is what the table was measured with: the kernel would read as a machine 10x faster
    kernel = native.available()
    if kernel:
        native.set_enabled(False)
    try:
        for _ in range(5):
            start = time.perf_counter()
            score_all_orders(engine, (0, 7, 12, 18, 24), 1)
            times.append(time.perf_counter() - start)
    finally:
        if kernel:
            native.set_enabled(True)
    return min(4.0, max(0.25, min(times) * 1000.0 / KIRKWOOD_BATCH_MS[5][0]))


# milliseconds to score every firing order of a set on a 5x5 with both y+1 options on (one cycle, two cycles), by
# dispensers: Light and Kirkwood. From the second cycle on each further one costs about the same again (the hats' step)
Y1_SET_MS = {
    SOLVER_LIGHT: {2: (0.11, 0.41), 3: (0.13, 0.47), 4: (0.17, 0.61), 5: (0.24, 1.06), 6: (0.75, 4.4), 7: (5.8, 31.7)},
    SOLVER_KIRKWOOD: {2: (0.19, 0.83), 3: (0.34, 1.15), 4: (0.53, 1.74), 5: (0.9, 4.3), 6: (2.6, 23.7), 7: (21.5, 373.0)},
}


# the same with the native kernel, one thread: milliseconds the kernel takes to score every order of a set on a 5x5, both
# y+1 options on (one cycle, two cycles) by dispensers, timed over random sets scored together (so without the call's own
# cost, which the search pays per set: ``NATIVE_SET_MS_OVERHEAD``). Brute Force, no row bound
Y1_NATIVE_SET_MS = {
    SOLVER_LIGHT: {2: (0.001, 0.002), 3: (0.002, 0.004), 4: (0.005, 0.018), 5: (0.023, 0.10), 6: (0.17, 0.61),
                   7: (1.26, 4.3), 8: (12.0, 36.0)},
    SOLVER_KIRKWOOD: {2: (0.001, 0.002), 3: (0.002, 0.008), 4: (0.013, 0.046), 5: (0.083, 0.29), 6: (0.735, 2.36),
                      7: (6.3, 21.7), 8: (67.0, 205.0)},
}
# what a set (or a set with one more cleared choice) costs the search on top of scoring it, with the kernel: the bounds' gate,
# the call and its arrays, the bookkeeping (milliseconds; measured on Brute Force 5x5 to 8x8, 3 dispensers)
NUMPY_SET_MS_OVERHEAD = 1.0  # the same without the kernel
NATIVE_SET_MS_OVERHEAD = 0.14
NATIVE_MASK_MS_OVERHEAD = 0.12
NATIVE_STARTUP_S = 0.03  # building the engine, the tables and the first call
NATIVE_PLATFORM_EXPONENT = 0.9  # scoring cost ~ cells ** this, from 4x4 to 10x10
# Kirkwood Branch-and-Bound with the kernel skips the last cycle of the orders that can't reach the best (measured -17 to
# -21% on 5x5 M5 to M6), Brute Force can't
NATIVE_KIRKWOOD_FLOOR_SHARE = 0.9
# Branch-and-Bound with no y+1 option, with the kernel, against the figure the older formulas below give (fitted to
# 5x5 to 9x4, 3 to 5 dispensers, 1 to 3 cycles): Light ~0.55x, Kirkwood ~0.19x
# Exact Tracking with the kernel, seconds (5x5, 4 to 12 dispensers; timed through ``calc_crimson_grid``, 3 cycles, wart
# occlusion + root popping): a layout costs ~35 us of fixed work, ~4 us per dispenser and cycle, 1.7e-8 s per state of a
# component (m 2^m) and cycle; the search around a layout adds what the share below says
NATIVE_EXACT_BASE_S = 3.5e-5
NATIVE_EXACT_PER_DISPENSER_S = 4.2e-6
NATIVE_EXACT_PER_STATE_S = 1.7e-8
NATIVE_EXACT_SEARCH_SHARE = 1.0
# ln(share of Brute Force's time) of Light Branch-and-Bound with the kernel's set bound: a + b crowding + c M + d ln cells
LIGHT_BOUND_FIT = (-4.875, 9.606, 0.037, 0.554)
LIGHT_BOUND_STATIC_SCALE = 0.45  # without the model options (no hats to bound, the batched scorer is cheaper too)
# Kirkwood Branch-and-Bound with the kernel's set bound (``native.kirkwood_set_bounds``): the share of its earlier time
# (no set bound) left, by crowding (dispensers / cells), 1 / the measured speedup, one process, 3 cycles, 4x4 to 9x9, 4 and 5
# dispensers; with the y+1 options and without them (the static bound is much tighter); 1 from 20% crowding
KIRKWOOD_BOUND_KEPT = ((0.0625, 0.22), (0.082, 0.56), (0.111, 0.66), (0.139, 0.96), (0.2, 1.0))
KIRKWOOD_BOUND_KEPT_STATIC = ((0.0625, 0.14), (0.082, 0.13), (0.111, 0.25), (0.139, 0.6), (0.16, 0.78), (0.2, 1.0))
NATIVE_PLAIN_BNB_SCALE = {SOLVER_LIGHT: 0.55, SOLVER_KIRKWOOD: 0.19, SOLVER_EXACT: 1.0}
NATIVE_PLAIN_BNB_SCALE_CLEARED = {SOLVER_LIGHT: 0.85, SOLVER_KIRKWOOD: 0.5, SOLVER_EXACT: 1.0}  # with cleared choices searched


def _y1_set_seconds(num_disps: int, cycles: int, cells: int, light: bool, hats: bool = True,
                    cleared_cost: float = 1.0, bound_floor: bool = False) -> float:
    """Seconds ``score_all_orders_y1`` takes on one set of positions. Without the hats (finite post-round growth
    only) it's about 0.45x (Light) or 0.85x (Kirkwood) of that with the NumPy code, 0.5x and 0.8x with the kernel.
    ``bound_floor`` is for Branch-and-Bound with the kernel, which skips the last cycle of orders that can't beat the best
    (Kirkwood only)."""
    kernel = native.available()
    table = (Y1_NATIVE_SET_MS if kernel else Y1_SET_MS)[SOLVER_LIGHT if light else SOLVER_KIRKWOOD]
    top = max(table)
    # past the table: one more dispenser is about 9 times the orders, a little more each (measured 7 to 8)
    one, two = (value * 9.0 ** max(0, num_disps - top) for value in table[min(num_disps, top)])
    per_set = one if cycles == 1 else two * (cycles / 2.0) ** 1.2
    if not hats and cycles >= 2:
        per_set *= ((0.5 if num_disps <= 5 else 1.0) if light else 0.8) if kernel else (0.45 if light else 0.85)
    if kernel:
        # the kernel's cost follows the windows' size (the blocks a firing reaches, which a small platform clips)
        per_set *= (cells / 25.0) ** NATIVE_PLATFORM_EXPONENT
        if bound_floor and not light and cycles >= 2:
            per_set *= NATIVE_KIRKWOOD_FLOOR_SHARE
        overhead = NATIVE_MASK_MS_OVERHEAD if cleared_cost > 1.0 else NATIVE_SET_MS_OVERHEAD
        return (per_set * cleared_cost + overhead) * _machine_slowness() / 1000.0
    # bigger platforms mean longer rows of blocks, which tells more with more dispensers (measured 4x4 to 8x8)
    per_set *= (cells / 25.0) ** min(1.0, max(0.05, 0.3 * (num_disps - 3) + 0.05))
    # + what the NumPy search costs around a set (the bounds, _try, bookkeeping: ~1 ms, measured on Brute Force 4x4 to 5x5)
    return (per_set * cleared_cost + NUMPY_SET_MS_OVERHEAD) * _machine_slowness() / 1000.0


@lru_cache(maxsize=256)
def _trace_kept_share(length: int, width: int, blocked_key: Tuple[Tuple[int, int], ...], num_disps: int) -> float:
    """About the share of a set's firing orders that Light Branch-and-Bound still scores once the orders that
    only swap neighbouring dispensers with disjoint windows are left out (``bnb._trace_orders``), from a few random
    sets of the platform. 1 where every window meets every other (5 blocks or less each way)."""
    if (length <= 5 and width <= 5) or num_disps < 3:
        return 1.0
    blocked = {r * width + c for r, c in blocked_key}
    engine = _LightGridEngine(length, width, blocked)
    if engine.n < num_disps:
        return 1.0
    rng = np.random.default_rng(1)
    kept = []
    for _ in range(6 if num_disps >= 7 else 12):
        cells = np.sort(rng.choice(engine.n, size=num_disps, replace=False))
        wins = engine.s_cell[cells] > 0.0
        depend = (wins.astype(np.float32) @ wins.T.astype(np.float32)) > 0.0
        if depend.all():
            kept.append(1.0)
            continue
        label = np.argsort(np.argsort(cells)).astype(np.intp)
        kept.append(len(_trace_orders(depend, label, tuple(range(num_disps)))) / math.factorial(num_disps))
    return float(np.mean(kept))


def _kirkwood_search_seconds(positions: int, num_disps: int, cycles: int, include_cleared: bool,
                             cleared_factor: float = 0.0, table: Optional[dict] = None,
                             free_cleared: Optional[int] = None) -> float:
    """``cleared_factor`` is ``_cleared_search_factor`` for Branch-and-Bound, 0 for Brute Force (every mask).
    ``table`` is ``KIRKWOOD_BATCH_MS`` unless given (``LIGHT_SET_MS`` for Light)."""
    one, two = (KIRKWOOD_BATCH_MS if table is None else table)[num_disps]
    # with one cycle, orders that fall behind are dropped part way
    per_position = one * 0.75 if cycles == 1 else two * (cycles / 2.0) ** 1.2
    if include_cleared and cycles >= 2:
        per_position *= cleared_factor or 0.7 * 2 ** (num_disps if free_cleared is None else free_cleared)
    return positions * per_position * _machine_slowness() / 1000.0


# milliseconds per set of positions on a 5x5 with one cycle, measured on an RTX 2070: {dispensers: ms}
GPU_SET_MS = {2: 0.008, 3: 0.008, 4: 0.01, 5: 0.012, 6: 0.042, 7: 0.34, 8: 3.8, 9: 37.0, 10: 430.0}
GPU_CYCLE_COST = {5: 2.5, 6: 3.7, 7: 3.8, 8: 4.1, 9: 4.3, 10: 4.3}  # each further cycle, next to the first (else 1.5)


def _gpu_search_seconds(positions: int, num_disps: int, cycles: int, cells: int, light: bool = False,
                       masks: float = 1.0) -> float:
    """``masks`` is how many cleared choices of each set of positions the GPU scores (it scores them all)."""
    per_position = (
        GPU_SET_MS[num_disps] * (cells / 25.0) ** 0.75
        * (1.0 + GPU_CYCLE_COST.get(num_disps, 1.5) * (cycles - 1))
    )
    if light:
        # no pair rows: measured 0.3 of Kirkwood's time with 5 and 6 dispensers, 0.45 with 7, 0.33, 0.25 and 0.19 with 8 to 10
        per_position *= {5: 0.3, 6: 0.3, 7: 0.45, 8: 0.33, 9: 0.25, 10: 0.19}.get(num_disps, 0.4)
    if masks > 1.0 and cycles >= 2:
        per_position *= 1.4  # the clearing steps between cycles, measured 1.2 to 2x
    return 0.2 + positions * (18e-6 + per_position * masks / 1000.0)  # 18e-6: listing the positions


def estimate_optimiser_compute_info(
    length: int,
    width: int,
    num_disps: int,
    cycles: int,
    nylium_type: int = CRIMSON,
    solver_type: str = DEFAULT_SOLVER,
    optimiser_mode: str = DEFAULT_OPTIMISER,
    run_time: int = 7,
    blocked_blocks=(),
    include_cleared: bool = False,
    pinned: int = 0,
    min_disps: Optional[int] = None,
    max_disps: Optional[int] = None,
    fixed_cleared: int = 0,
    no_clear_blocks=(),
    model_options: bool = False,
    y1_options: bool = False,
) -> dict:
    """Estimate optimiser runtime, feasibility, and subset count for BnB or SA.

    ``pinned`` locked dispensers stay where they are, so only the others are placed; ``fixed_cleared`` of them are
    Fully Locked, so their cleared state isn't searched either. With ``min_disps`` and
    ``max_disps`` every count in the range is searched, and the times add up. ``no_clear_blocks`` can't hold a cleared
    dispenser, which shrinks Brute Force's cleared masks (and its symmetry). ``model_options`` is on when the
    y+1 wart occlusion, root popping or finite post-round growth options are, so Brute Force scores every
    layout with the outputs' maths. ``y1_options`` is on when the y+1 options are, which Branch-and-Bound also scores
    a layout at a time for, after its bounds have ruled out what they can."""
    if min_disps is None and max_disps is None:
        return _estimate_fixed_count(length, width, num_disps, cycles, nylium_type, solver_type, optimiser_mode,
                                     run_time, blocked_blocks, include_cleared, pinned, fixed_cleared, no_clear_blocks,
                                     model_options, y1_options)
    low = max(1, pinned, int(min_disps if min_disps is not None else num_disps))
    high = max(low, int(max_disps if max_disps is not None else num_disps))
    infos = [
        _estimate_fixed_count(length, width, count, cycles, nylium_type, solver_type, optimiser_mode, run_time,
                              blocked_blocks, include_cleared, pinned, fixed_cleared, no_clear_blocks, model_options,
                              y1_options)
        for count in range(low, high + 1)
    ]
    info = dict(infos[-1])
    if optimiser_mode == OPTIMISER_SA:
        return info
    for other in infos:
        if not other["feasible"]:
            return other
    seconds = sum(other["estimated_seconds"] or 0.0 for other in infos)
    formatted = _format_eval_duration(seconds)
    display_fmt = formatted if formatted.startswith(("~", "<", "≥")) else f"~{formatted}"
    suffix = " (will take a while)" if seconds >= 60.0 and formatted != TOO_LONG_TEXT else ""
    info.update(
        estimated_seconds=float(seconds), formatted_time=formatted,
        headline=f"Estimated optimisation time for current layout: {display_fmt}{suffix}",
        subset_count=sum(other["subset_count"] or 0 for other in infos),
    )
    return info


def _estimate_fixed_count(
    length: int,
    width: int,
    num_disps: int,
    cycles: int,
    nylium_type: int,
    solver_type: str,
    optimiser_mode: str,
    run_time: int,
    blocked_blocks,
    include_cleared: bool,
    pinned: int = 0,
    fixed_cleared: int = 0,
    no_clear_blocks=(),
    model_options: bool = False,
    y1_options: bool = False,
) -> dict:
    """``estimate_optimiser_compute_info`` for one number of dispensers."""
    if optimiser_mode not in (OPTIMISER_BNB, OPTIMISER_BRUTE, OPTIMISER_SA):
        raise ValueError(f"Unknown optimiser_mode: {optimiser_mode!r}")
    if solver_type not in (SOLVER_LIGHT, SOLVER_KIRKWOOD, SOLVER_EXACT):
        raise ValueError(f"Unknown solver_type: {solver_type!r}")

    if optimiser_mode == OPTIMISER_SA:
        if nylium_type == WARPED:
            headline = "Foliage Model: Light (Native Warped)"
        elif solver_type == SOLVER_LIGHT:
            headline = "Foliage Model: Light (Fast)"
        elif solver_type == SOLVER_KIRKWOOD:
            headline = "Foliage Model: Kirkwood (accurate but slower)"
        else:
            headline = f"Foliage Model: {SOLVER_DISPLAY_NAMES[SOLVER_EXACT]}"
        detail = _model_detail(nylium_type, solver_type)
        return {
            "estimated_seconds": None,
            "formatted_time": "",
            "headline": headline,
            "detail": detail,
            "feasible": True,
            "subset_count": None,
        }

    # OPTIMISER_BNB / OPTIMISER_BRUTE
    is_brute = optimiser_mode == OPTIMISER_BRUTE
    blocked = _on_grid(blocked_blocks, length, width)

    if num_disps <= 0:
        detail = _model_detail(nylium_type, solver_type)
        if is_brute:
            detail += " " + BRUTE_DETAIL
        return {
            "estimated_seconds": 0.0,
            "formatted_time": "0.00 ms",
            "headline": "Place \u22651 dispenser to see estimated optimisation time.",
            "detail": detail,
            "feasible": True,
            "subset_count": 0,
        }

    n_cells = max(0, int(length)) * max(0, int(width)) - len(blocked)
    if length < 1 or width < 1 or num_disps > n_cells:
        return {
            "estimated_seconds": None,
            "formatted_time": "N/A",
            "headline": "Too many dispensers for platform",
            "detail": "More dispensers than available platform cells.",
            "feasible": False,
            "subset_count": 0,
        }

    if pinned:  # [Heuristic — non-paper] raw comb(...) approximation (exact pinned symmetry is [P2 Cor. 7.1 (cor:pinned)])
        subset_count = math.comb(max(0, n_cells - pinned), max(0, int(num_disps) - pinned))
    elif blocked:
        subset_count = count_blocked_subsets(length, width, num_disps, blocked)  # [P2 Thm. 7.1(2)]
    else:
        subset_count = count_canonical_subsets(length, width, num_disps)  # [P2 Thm. 7.1(2)]
    c_eff = max(1, int(cycles))
    free_cleared = max(0, int(num_disps) - int(fixed_cleared))  # dispensers whose cleared state is searched
    marks = _on_grid(no_clear_blocks, length, width) - blocked
    if is_brute and marks and not pinned and include_cleared and c_eff >= 2:
        # [P2 Cor. 7.2(1) (cor:clear_disabled)] blocks that can't be cleared leave fewer masks ([Heuristic — non-paper] average) and break symmetry
        subset_count, masks = count_marked_subsets(length, width, int(num_disps), blocked, marks)
        free_cleared = max(0.0, math.log2(masks))
    comb_count = math.comb(n_cells, num_disps)

    # [Heuristic — non-paper] Empirical BnB model calibrated across real runs (M=1..5, C=1..4, 3x3..7x7 platforms)
    gen_cost = comb_count * 1.1e-6 + (NATIVE_STARTUP_S if native.available() else 0.0)
    if solver_type == SOLVER_LIGHT:
        root_ub_cost = (0.000040 + 0.000010 * int(num_disps)) * (c_eff ** 0.45)
        overlap = min(1.0, (19.0 / max(16.0, float(n_cells))) ** 3.2)
        base_m = {1: 0.00003, 2: 0.00008, 3: 0.00022, 4: 0.00060, 5: 0.00120}.get(
            int(num_disps),
            0.00120 * (1.8 ** max(0, int(num_disps) - 5)),
        )
        cycle_branch = c_eff ** 0.40
    else:
        root_ub_cost = (0.000025 + 0.000010 * int(num_disps)) * (c_eff ** 1.40)
        overlap = min(1.0, (18.2 / max(16.0, float(n_cells))) ** 4.4)
        base_m = {1: 0.00015, 2: 0.0011, 3: 0.0085, 4: 0.025, 5: 0.020}.get(
            int(num_disps),
            0.020 * (1.65 ** max(0, int(num_disps) - 5)),
        )
        cycle_branch = c_eff ** 1.60
    search_cost = subset_count * (root_ub_cost + base_m * overlap * cycle_branch)
    searching_cleared = include_cleared and c_eff >= 2 and not is_brute
    if searching_cleared and solver_type == SOLVER_LIGHT:
        # fitted to real runs, which get dear fast as the dispensers crowd the platform
        crowding = int(num_disps) / max(1, n_cells)
        search_cost = max(search_cost, subset_count * 8.7e-6 * math.exp(27.8 * crowding))
    est_sec = gen_cost + search_cost
    if is_brute:
        # Exhaustive: canonical subsets x all firing orders (x 2^M cleared masks when searching them).
        # Per-evaluation cost calibrated on real runs (Kirkwood ~55us per firing, Light ~2.8us), with
        # ~3x overhead for tree walking, symmetry bookkeeping and candidate collection.
        m_int = int(num_disps)
        masks = (2 ** free_cleared) if (include_cleared and c_eff >= 2) else 1
        evals = subset_count * math.factorial(m_int) * masks
        per_firing = 2.8e-6 if solver_type == SOLVER_LIGHT else 55e-6
        eval_cost = per_firing * m_int * c_eff + (8e-6 if solver_type == SOLVER_LIGHT else 20e-6)
        est_sec = gen_cost + 3.0 * evals * eval_cost

    table = (KIRKWOOD_BATCH_MS if solver_type == SOLVER_KIRKWOOD
             else LIGHT_SET_MS if solver_type == SOLVER_LIGHT and not is_brute else {})
    if int(num_disps) in table and not (is_brute and nylium_type == WARPED):
        # Brute Force scores every order, so it gets no benefit from dropping the ones behind
        est_sec = gen_cost + _kirkwood_search_seconds(
            subset_count, int(num_disps), c_eff, include_cleared,
            0.0 if is_brute else _cleared_search_factor(int(num_disps), c_eff, n_cells, free_cleared), table,
            free_cleared,
        ) * (1.35 if is_brute else 1.0)

    if is_brute and nylium_type == WARPED:
        # every layout is scored with the full model, as for a single output calculation
        evals = subset_count * math.factorial(int(num_disps))
        if include_cleared and c_eff >= 2:
            evals *= 2 ** free_cleared
        single = estimate_solver_compute_info(
            length, width, num_disps, cycles, nylium_type=nylium_type, solver_type=solver_type,
            blocked_blocks=sorted(blocked),
        )
        eval_sec = single["estimated_seconds"] if single["feasible"] else (0.001 * c_eff)
        # the search scores with ``warped_calc_fung_dist`` alone, about half of what a whole output calculation takes
        est_sec = gen_cost + evals * eval_sec * 0.52
    elif solver_type == SOLVER_EXACT:
        # The Exact model runs on every layout and firing order, apart from the placements
        # Branch-and-Bound can rule out (roughly 40% at 1 cycle, few with more)
        exact_info = estimate_solver_compute_info(
            length, width, num_disps, cycles, nylium_type=CRIMSON, solver_type=SOLVER_EXACT,
            blocked_blocks=sorted(blocked),
        )
        exact_eval = exact_info["estimated_seconds"] if exact_info["feasible"] else (0.001 * c_eff)
        searched = 1.0 if is_brute else (0.6 if c_eff == 1 else 0.9)
        evals = subset_count * math.factorial(int(num_disps))
        if include_cleared and c_eff >= 2:  # Branch-and-Bound drops most of the cleared choices with its bounds
            evals *= 2 ** free_cleared if is_brute or native.available() else _cleared_search_factor(
                int(num_disps), c_eff, n_cells, free_cleared)
        if native.available():
            # with the kernel a layout is dominated by the search's own work around it, which the bounds don't save (and
            # with cleared choices searched Branch-and-Bound scores about as many layouts as Brute Force)
            est_sec = gen_cost + NATIVE_EXACT_SEARCH_SHARE * (1.0 if (model_options or y1_options) else 0.78) * (
                1.25 if include_cleared and c_eff >= 2 and not is_brute else 1.0) * evals * exact_eval
        else:
            est_sec = gen_cost + 0.85 * searched * evals * exact_eval  # 0.85: fitted to real runs

    # With the model options (the y+1 options, finite post-round growth) every order of a set is scored at once with
    # the outputs' maths (``score_all_orders_y1``, up to 7 dispensers), Brute Force and Branch-and-Bound alike
    model_on = (model_options or y1_options) and nylium_type != WARPED and solver_type != SOLVER_EXACT
    batched = model_on and 2 <= int(num_disps) <= y1_batch_limit()
    # past 7 dispensers (and with one) a layout is scored at a time. Measured with both y+1 options on (one
    # process, 5x5, 2 to 6 dispensers, 2 to 5 cycles): a layout costs a little per firing and much more per cycle (the
    # hats' step), Kirkwood ~62 us per firing + ~350 us per cycle (about 1.4x with cleared dispensers searched),
    # Light ~21 us + ~150 us. Exact keeps its own figure above
    per_layout = (is_brute or y1_options) and model_on and not batched
    searching_masks = include_cleared and c_eff >= 2
    # Brute Force without the options still scores each set's orders together with the kernel (the same cost as the batched
    # scorer with no hats); Branch-and-Bound there walks a prefix tree of bounds first, which the old figures above describe
    plain_native = (native.available() and not model_on and nylium_type != WARPED and solver_type != SOLVER_EXACT
                    and 2 <= int(num_disps) <= y1_batch_limit())
    # with the kernel Branch-and-Bound without the options scores a set's orders together too (bnb.BATCH_STATIC_NATIVE)
    static_batched = plain_native and _bnb.BATCH_STATIC_NATIVE and not is_brute
    if plain_native and not is_brute and not static_batched:
        est_sec = gen_cost + (est_sec - gen_cost) * (NATIVE_PLAIN_BNB_SCALE_CLEARED if searching_masks else NATIVE_PLAIN_BNB_SCALE)[solver_type]
        if solver_type == SOLVER_LIGHT and int(num_disps) >= 6:  # its bounds stop paying off
            est_sec = gen_cost + (est_sec - gen_cost) * 2.8
    if batched or (plain_native and (is_brute or static_batched)):
        light = solver_type == SOLVER_LIGHT
        # each set of positions with each cleared choice is scored whole; the clearing steps make that ~1.4x dearer
        masks = (2.0 ** free_cleared) if searching_masks else 1.0
        sets = subset_count * masks
        est_sec = gen_cost + sets * _y1_set_seconds(
            int(num_disps), c_eff, n_cells, light, bool(y1_options) and batched, 1.4 if searching_masks else 1.0,
            bound_floor=not is_brute)
        if is_brute and plain_native:
            batched = True
        if not is_brute:
            # Branch-and-Bound scores about as many sets as Brute Force once its bounds' own cost is counted
            # (measured on 4x4 to 7x7, 3 to 5 dispensers, 3 cycles: 0.6 to 1.2x, less when the platform is roomy);
            # with cleared dispensers it keeps 0.15x (roomy) to 0.75x (crowded) of Brute Force's work
            crowding = int(num_disps) / max(1, n_cells)
            fitted = light and not searching_masks and _bnb.BATCH_SET_BOUND and int(num_disps) <= 6
            if fitted:
                # Light's root bound of the next sets is computed in bulk (the kernel's ``light_set_bounds``: per-block
                # subset DP, conservation of the foliage, Abel sums) and rules out most sets on a roomy platform.
                # Fitted to runs of 1 s and more, 4x4 to 10x10, 4 to 6 dispensers, 2 to 4 cycles, one machine
                # (within about 35%): the share of Brute Force's time is lower on a big platform and with fewer dispensers
                kept = min(1.0, math.exp(LIGHT_BOUND_FIT[0] + LIGHT_BOUND_FIT[1] * crowding
                                         + LIGHT_BOUND_FIT[2] * int(num_disps) + LIGHT_BOUND_FIT[3] * math.log(max(1, n_cells))))
                if static_batched:
                    kept *= LIGHT_BOUND_STATIC_SCALE
            elif native.available():
                # with the kernel Branch-and-Bound scores about every set too (or every cleared choice of each), and
                # its bounds cost more than the sets they save on small platforms (measured 4x4 to 8x8, 3 to 6
                # dispensers, 2 and 3 cycles, against Brute Force: Light 1.2x with room to spare, up to 1.9x crowded;
                # Kirkwood 1.4x to 3x with cleared choices, 1.35x (up to 4 dispensers) or 1.15x without)
                if searching_masks:
                    # Branch-and-Bound skips its bounds when they can't pay (``_BoundGate``, the union-clear filter's
                    # too), so it now takes about Brute Force's time (measured 4x4 to 6x6, 3 and 4 dispensers, 3 cycles:
                    # 0.8x to 1.0x with the options, a little less without)
                    kept = (0.9 if light else 0.85) * min(1.0, (25.0 / max(1, n_cells)) ** 0.3)
                elif static_batched:
                    kept = 0.65 if not light else 1.0  # (the options-off Light kept share is scaled below)
                else:
                    kept = 1.0 if light else 0.9 if int(num_disps) < 5 else 0.77
                if not light and not searching_masks and _bnb.BATCH_SET_BOUND and native.NATIVE_KIRKWOOD_BOUND \
                        and int(num_disps) <= native.MAX_DISPENSERS:
                    table = KIRKWOOD_BOUND_KEPT_STATIC if static_batched else KIRKWOOD_BOUND_KEPT
                    kept *= float(np.interp(crowding, [c for c, _ in table], [k for _, k in table]))
            else:
                kept = min(1.0, 0.07 * math.exp(9.2 * crowding)) if searching_masks else 1.0 if crowding >= 0.115 else 0.6
            est_sec = gen_cost + (est_sec - gen_cost) * kept
            if light and _bnb.TRACE_POR and native.available() and not fitted:
                # Light Branch-and-Bound with the kernel leaves out the orders that only swap dispensers whose
                # windows don't meet: on a platform with room, a large share of them
                est_sec = gen_cost + (est_sec - gen_cost) * _trace_kept_share(
                    length, width, tuple(sorted(blocked)), int(num_disps))
    elif per_layout:
        evals = subset_count * math.factorial(int(num_disps)) * (2 ** free_cleared if searching_masks else 1)
        firing_us, cycle_us = (21.0, 150.0) if solver_type == SOLVER_LIGHT else (62.0, 350.0)
        cleared_cost = 1.4 if searching_masks and solver_type != SOLVER_LIGHT else 1.0
        layout_sec = (firing_us * int(num_disps) + cycle_us) * c_eff * cleared_cost / 1e6
        # Branch-and-Bound with the y+1 options still scores the layouts its bounds can't rule out, a layout at a
        # time, and its bounds are loose (about 20% over the best): Light with 8 dispensers or more scores about
        # 0.15 of Brute Force's layouts, Kirkwood nearly all of them (bounds included 1.1x as slow)
        searched = 1.0 if is_brute else 0.15 if solver_type == SOLVER_LIGHT else 1.1
        est_sec = gen_cost + evals * layout_sec * searched * _machine_slowness()

    gpu = gpu_scoring.gpu_status_if_ready()  # never waits, so the CPU estimate shows until it's known
    on_gpu = gpu is not None and gpu.available and gpu_scoring.gpu_wanted() and gpu_scoring.gpu_eligible(
        solver_type, nylium_type, is_brute, int(num_disps), c_eff, subset_count,
        (is_brute and model_options) or y1_options,
        (2.0 ** free_cleared if is_brute else _cleared_search_factor(int(num_disps), c_eff, n_cells, free_cleared))
        if searching_masks else 1.0,
    )
    layouts_each = 2 ** free_cleared if is_brute and include_cleared and c_eff >= 2 else 1
    processes = 1 if on_gpu else min(
        search_processes(solver_type, subset_count * layouts_each, int(num_disps),
                         not batched and ((is_brute and (nylium_type == WARPED or model_options)) or y1_options),
                         batched), max(1, subset_count))
    if on_gpu:
        est_sec = _gpu_search_seconds(subset_count, int(num_disps), c_eff, n_cells, solver_type == SOLVER_LIGHT,
                                      2.0 ** free_cleared if searching_masks else 1.0)
        if (is_brute and model_options) or y1_options:
            est_sec *= 1.2  # the hats' step between cycles: measured 1.2x on 6x6, 6 dispensers, 3 cycles
    elif processes > 1:
        est_sec = 1.0 + est_sec / (0.7 * processes)  # starting them, then not quite one core's worth each
    elif batched and native.available() and int(num_disps) >= 7:
        # one process, but the kernel splits a set's thousands of orders over threads (measured ~2.4x with 6 cores)
        # (measured: 2.9x to 3.2x on 6 cores for one set, and Branch-and-Bound gets about that; Brute Force with 7 or more
        # dispensers takes about the one-thread time, whatever the cores)
        speedup = 1.0 if is_brute else (0.3 if solver_type == SOLVER_LIGHT else 0.4) * min(os.cpu_count() or 1, 8)
        est_sec = gen_cost + (est_sec - gen_cost) / max(1.0, speedup)

    formatted = _format_eval_duration(est_sec)
    display_fmt = formatted if formatted.startswith(("~", "<", "≥")) else f"~{formatted}"
    is_slow = est_sec >= 60.0
    if is_slow and formatted != TOO_LONG_TEXT:
        headline = f"Estimated optimisation time for current layout: {display_fmt} (will take a while)"
    else:
        headline = f"Estimated optimisation time for current layout: {display_fmt}"

    detail = _model_detail(nylium_type, solver_type)
    if is_brute:
        detail += " " + BRUTE_DETAIL
    if include_cleared and c_eff < 2:
        detail += " Cleared dispensers only apply on 2+ cycles."

    return {
        "estimated_seconds": float(est_sec),
        "formatted_time": formatted,
        "headline": headline,
        "detail": detail,
        "feasible": True,
        "subset_count": subset_count,
    }


@lru_cache(maxsize=64)
def _estimate_bm_window_cached(
    length: int,
    width: int,
    num_disps: int,
    cycles: int,
    nylium_type: int,
    blocked_key: Tuple[Tuple[int, int], ...],
    include_cleared: bool,
    collection_effic: float,  # part of the cache key only; the evaluations read the same setting
    blast_chamber_effic: float,
    use_linear: bool,
) -> Tuple[Optional[float], Optional[float]]:
    """Fast heuristic probe estimating the active [net_min, net_max] Net Bone Meal band.

    ``net_min`` is the Net Bone Meal of the highest-fungi layout (below which lowering the threshold
    does not change the max-fungi optimum), and ``net_max`` is the highest achievable Net Bone Meal
    among sampled layouts (above which layouts become infeasible).
    """
    blocked_set = set(blocked_key)
    free = [(r, c) for r in range(length) for c in range(width) if (r, c) not in blocked_set]
    if num_disps <= 0 or num_disps > len(free):
        return None, None

    # Score each cell by its unblocked 5x5 selection weight (interior cells minimize waste)
    cov = {}
    half_r, half_c = 0.5 * (length - 1), 0.5 * (width - 1)
    for r, c in free:
        s = 0.0
        for dr in range(-2, 3):
            for dc in range(-2, 3):
                rr, cc = r + dr, c + dc
                if 0 <= rr < length and 0 <= cc < width and (rr, cc) not in blocked_set:
                    s += float(NETHER_FOLIAGE_SEL_CACHE[abs(dr), abs(dc)])
        cov[(r, c)] = s

    by_cov_desc = sorted(free, key=lambda rc: (-cov[rc], abs(rc[0] - half_r) + abs(rc[1] - half_c)))

    chosen_eff = [by_cov_desc[0]]
    while len(chosen_eff) < num_disps:
        rem = [rc for rc in free if rc not in chosen_eff]
        best_rc = max(
            rem,
            key=lambda rc: cov[rc]
            - 1.5 * sum(1.0 / (1.0 + (rc[0] - p[0]) ** 2 + (rc[1] - p[1]) ** 2) for p in chosen_eff),
        )
        chosen_eff.append(best_rc)

    chosen_dense = by_cov_desc[:num_disps]
    uncl_cands: List[List[Tuple[int, int]]] = [
        chosen_eff,
        chosen_dense,
    ]
    rng = np.random.default_rng(7)
    for _ in range(16):
        idxs = rng.choice(len(free), size=num_disps, replace=False)
        uncl_cands.append([free[int(i)] for i in idxs])

    fast_solver = SOLVER_LIGHT
    eval_core = PlayerlessCore(
        num_disps=num_disps,
        disp_coords=[],
        size=Dimensions(length, width),
        nylium_type=nylium_type,
        cycles=cycles,
        blocked_blocks=list(blocked_key),
        wb_per_fungus=120.0,
        blast_chamber_effic=float(blast_chamber_effic),
        run_time=7,
        additional_property=False,
        solver_type=fast_solver,
        optimiser_mode=OPTIMISER_BNB,
    )

    def _eval_pts(pts_list: List[Tuple[int, int]], clr: int) -> Optional[Tuple[float, float]]:
        eval_core.disp_coords = [Dispenser(r, c, NULL_TIME, clr) for r, c in pts_list]
        out = calculate_fungus_distribution(eval_core)
        f_val = float(out.total_des_fungi)
        if f_val <= 1e-9:
            return None
        return f_val, float(calc_net_bm(eval_core, out, use_linear=use_linear))

    sampled: List[Tuple[float, float, List[Tuple[int, int]], int]] = []
    for pts in uncl_cands:
        res = _eval_pts(pts, UNCLEARED)
        if res is not None:
            sampled.append((res[0], res[1], pts, UNCLEARED))

    if not sampled:
        return None, None

    # Fast 1-pass coordinate ascent from best UNCLEARED candidate so max_f reflects true uncleared peak
    best_uncl_item = max(sampled, key=lambda item: item[0])
    climb_pts = list(best_uncl_item[2])
    climb_f, climb_net = best_uncl_item[0], best_uncl_item[1]
    free_probe = [rc for rc in by_cov_desc[: min(len(by_cov_desc), 20)]]
    occ_set = set(climb_pts)
    for idx_d in range(num_disps):
        orig_rc = climb_pts[idx_d]
        best_swap = None
        for cand_rc in free_probe:
            if cand_rc in occ_set:
                continue
            climb_pts[idx_d] = cand_rc
            res = _eval_pts(climb_pts, UNCLEARED)
            if res is not None and res[0] > climb_f + 1e-7:
                if best_swap is None or res[0] > best_swap[0]:
                    best_swap = (res[0], res[1], cand_rc)
        if best_swap is not None:
            occ_set.remove(orig_rc)
            occ_set.add(best_swap[2])
            climb_pts[idx_d] = best_swap[2]
            climb_f, climb_net = best_swap[0], best_swap[1]
        else:
            climb_pts[idx_d] = orig_rc
    sampled.append((climb_f, climb_net, list(climb_pts), UNCLEARED))

    best_uncl_f = max(item[0] for item in sampled)
    max_uncl_net = max(item[1] for item in sampled)

    # Only include CLEARED layouts in the active band when they strictly improve peak fungi
    # or strictly increase Net Bone Meal (i.e. are not Pareto-dominated by UNCLEARED).
    if include_cleared and cycles >= 2:
        for pts in (chosen_eff, climb_pts):
            res = _eval_pts(pts, CLEARED)
            if res is not None:
                f_clr, net_clr = res
                if f_clr > best_uncl_f + 1e-6 or net_clr > max_uncl_net + 1e-6:
                    sampled.append((f_clr, net_clr, list(pts), CLEARED))

    # Refine Pareto endpoints with Kirkwood on Crimson so bounds align with BnB thresholds
    max_f_pt = max(sampled, key=lambda item: item[0])
    max_net_pt = max(sampled, key=lambda item: item[1])
    if nylium_type == CRIMSON and not blocked_set and CLEARED not in (max_f_pt[3], max_net_pt[3]):
        kirk_core = PlayerlessCore(
            num_disps=num_disps,
            disp_coords=[],
            size=Dimensions(length, width),
            nylium_type=CRIMSON,
            cycles=cycles,
            blocked_blocks=list(blocked_key),
            wb_per_fungus=120.0,
            blast_chamber_effic=float(blast_chamber_effic),
            run_time=7,
            additional_property=False,
            solver_type=SOLVER_KIRKWOOD,
            optimiser_mode=OPTIMISER_BNB,
        )
        refined: List[Tuple[float, float]] = []
        seen_end = set()
        for _, _, pts, clr in (max_f_pt, max_net_pt):
            key = (tuple(pts), clr)
            if key in seen_end:
                continue
            seen_end.add(key)
            kirk_core.disp_coords = [Dispenser(r, c, NULL_TIME, clr) for r, c in pts]
            out_k = calculate_fungus_distribution(kirk_core)
            fk = float(out_k.total_des_fungi)
            if fk > 1e-9:
                refined.append((fk, float(calc_net_bm(kirk_core, out_k, use_linear=use_linear))))
        if refined:
            net_at_max_f = max(refined, key=lambda r: r[0])[1]
            net_max = max(r[1] for r in refined)
            return float(min(net_at_max_f, net_max)), float(max(net_at_max_f, net_max))

    net_at_max_f = max(sampled, key=lambda item: item[0])[1]
    net_max = max(item[1] for item in sampled)
    return float(min(net_at_max_f, net_max)), float(max(net_at_max_f, net_max))


def estimate_bm_efficiency_window(
    length: int,
    width: int,
    num_disps: int,
    cycles: int,
    nylium_type: int = CRIMSON,
    blocked_blocks=(),
    include_cleared: bool = False,
    current_net_bm: Optional[float] = None,
    blast_chamber_effic: float = 1.0,
    use_linear: Optional[bool] = None,
    current_bm_per_fungus: Optional[float] = None,
) -> dict:
    """Return estimated [bm_min, bm_max] Net Bone Meal range where constraints affect optimal layouts."""
    l_int = max(1, int(length))
    w_int = max(1, int(width))
    m_int = max(0, int(num_disps))
    c_int = max(1, int(cycles))
    ny_int = WARPED if int(nylium_type) == WARPED else CRIMSON
    blocked_key = tuple(
        sorted(
            {
                (int(r), int(c))
                for r, c in (blocked_blocks or ())
                if 0 <= int(r) < l_int and 0 <= int(c) < w_int
            }
        )
    )
    linear_flag = get_net_bm_use_linear() if use_linear is None else bool(use_linear)
    bc_key = round(max(0.0, min(1.0, float(blast_chamber_effic))), 4)
    net_min, net_max = _estimate_bm_window_cached(
        l_int,
        w_int,
        m_int,
        c_int,
        ny_int,
        blocked_key,
        bool(include_cleared),
        get_foliage_collection_effic(),
        bc_key,
        linear_flag,
    )
    cur_val = current_net_bm if current_net_bm is not None else current_bm_per_fungus
    return {
        "feasible": net_min is not None and net_max is not None,
        "bm_min": net_min,
        "bm_max": net_max,
        "current_bm": float(cur_val) if cur_val is not None else None,
    }


# a step in one of several searches sharing the machine, next to a single calculation on its own
ANNEAL_STEP_FACTOR = {SOLVER_LIGHT: 1.5, SOLVER_KIRKWOOD: 2.0, SOLVER_EXACT: 2.0}


def _rule_of_thumb_eval_seconds(num_disps: int, free_cells: int, cycles: int, warped: bool, solver_type: str) -> float:
    """The per-layout figure ``recommended_anneal_seconds`` has always scaled by ``ANNEAL_STEP_FACTOR``: a rough cost of
    one move on a 6 core machine, between the kernel's step (45 to 130 us, about 100 to 250 us with a Net Bone Meal
    minimum) and the NumPy one (0.7 to 6 ms) for Light and Kirkwood. Kept apart from ``estimate_solver_compute_info`` so
    that the suggested run times don't follow its refits (a run time is a rule, not a prediction)."""
    c_eff = max(1, int(cycles))
    m_eff = int(num_disps)
    if warped:
        return c_eff * m_eff * (4.0e-5 + 2.5e-7 * 1 * free_cells)
    if solver_type == SOLVER_LIGHT:
        return 2.0e-5 + c_eff * m_eff * 1.1e-5
    if solver_type == SOLVER_KIRKWOOD:
        return 8.0e-5 + c_eff * m_eff * (9.0e-5 + 1.2e-7 * max(1, m_eff - 1) * max(1, min(free_cells, m_eff * 25)))
    return 5.0e-5 + c_eff * (m_eff * 5.0e-5 + m_eff * (2.0 ** min(m_eff, 1000)) * 3.8e-6)


def recommended_anneal_seconds(num_disps: int, free_cells: int, cycles: int, warped: bool,
                               include_cleared: bool, solver_type: str = DEFAULT_SOLVER) -> int:
    """Suggested Simulated Annealing run time, rounded up to a whole second, minute or hour.

    A rule of thumb: about 30 moves per dispenser per free cell (twice that when cleared states
    are searched too), times what one move costs with this foliage model (``_anneal_step_seconds``).
    """
    free_cells = max(1, int(free_cells))
    num_disps = max(1, min(int(num_disps), free_cells))
    # small boards need extra moves to settle, more so the more pairs of dispensers can interact
    moves = max(30 * num_disps * free_cells, 150 * num_disps * (num_disps - 1)) * (2 if include_cleared else 1)
    single = _rule_of_thumb_eval_seconds(num_disps, free_cells, cycles, warped, solver_type)
    factor = 1.3 if warped else ANNEAL_STEP_FACTOR.get(solver_type, 2.0)
    seconds = moves * (3e-5 + factor * min(single, 1e6))
    # always rounded up to the next whole unit (2 min 12 s becomes 3 min), so the suggestion is never too short
    if seconds <= 60:
        return max(1, math.ceil(seconds))
    if seconds <= 3600:
        return 60 * math.ceil(seconds / 60)
    return 3600 * min(60, math.ceil(seconds / 3600))
