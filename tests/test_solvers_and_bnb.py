"""Comprehensive tests for Crimson solvers, compute estimator, Exact BnB, and SA integration."""

import itertools
from dataclasses import replace
import threading
import time

import numpy as np
import pytest

from src.core.constants import (
    AVG_WARTS,
    CLEARED,
    CRIMSON,
    FOLIAGE_COLLECTION_EFFIC,
    FOLIAGE_PER_BM,
    AVG_BM_TO_GROW_FUNG,
    WARTS_PER_BM,
    OPTIMAL_TOL_EXACT,
    OPTIMISER_BNB,
    OPTIMISER_BRUTE,
    OPTIMISER_SA,
    SOLVER_EXACT,
    SOLVER_KIRKWOOD,
    SOLVER_LIGHT,
    UNCLEARED,
    WARPED,
)
from src.core.data_classes import Dimensions, Dispenser, PlayerlessCore
from src.model.batch_orders import score_all_orders
from src.optimiser.bnb import (
    MAX_BNB_SUBSETS,
    _KirkwoodGridEngine,
    _LightGridEngine,
    _eval_g_vec,
    _meets_bm,
    _pe_step_bounds_vec,
    check_bnb_feasibility,
    count_blocked_subsets,
    count_canonical_subsets,
    generate_canonical_subsets,
    iter_canonical_subsets,
    optimise_bnb,
)
from src.model.foliage_grid import (
    warped_calc_fung_dist,
    calc_crimson_grid,
    calc_crimson_grid_with_bm,
    crimson_fungus_chances,
    fast_calc_fung_dist,
)
from src.model.foliage import (
    calc_huge_fungus_distribution,
    calculate_distribution,
    calculate_fungus_distribution,
)
from src.model.heatmaps import compute_custom_heatmap_grids
from src.optimiser.discovery import collect_viable_coords, output_viable_coords
from src.optimiser.estimates import (
    estimate_optimiser_compute_info, estimate_solver_compute_info, unsupported_model_reason,
)
from src.optimiser.symmetry import filter_unique_d4_layouts
from tests import reference_impl
from src.optimiser.annealing import meets_bm_requirement, start_optimisation


# ---------------------------------------------------------------------------
# Reference helpers for independent verification
# ---------------------------------------------------------------------------

def _draw_prob(target, cell):
    dr, dc = abs(target[0] - cell[0]), abs(target[1] - cell[1])
    return ((3 - dr) * (3 - dc)) / 81.0 if dr <= 2 and dc <= 2 else 0.0


def _ref_crimson_light(length, width, targets, cycles, blocked=()):
    blocked_set = set(blocked)
    cells = [(r, c) for r in range(length) for c in range(width) if (r, c) not in blocked_set]
    q = {x: 1.0 for x in cells}
    bm = 0.0
    for _ in range(cycles):
        for td in targets:
            qt = q[td]
            bm += qt
            q_next = {}
            for x in cells:
                s = 1.0 - (1.0 - _draw_prob(td, x)) ** 9
                q_next[x] = q[x] * (1.0 - s) if x == td else q[x] - s * qt * q[x]
            q = q_next
    return sum(1.0 - q[x] for x in cells) / 9.0, bm


def _ref_crimson_kirkwood(length, width, targets, cycles, blocked=()):
    blocked_set = set(blocked)
    cells = [(r, c) for r in range(length) for c in range(width) if (r, c) not in blocked_set]
    m = len(targets)
    q = {x: 1.0 for x in cells}
    p = [{x: 1.0 for x in cells} for _ in range(m)]
    bm = 0.0
    for _ in range(cycles):
        for d, td in enumerate(targets):
            bm += q[td]
            q0, p0 = q, [pe.copy() for pe in p]
            p_td = _draw_prob(td, td)
            q = {x: q0[x] - (1.0 - (1.0 - _draw_prob(td, x)) ** 9) * p0[d][x] for x in cells}
            p[d] = {
                x: q[td] if x == td else ((1.0 - _draw_prob(td, x) - p_td) ** 9) * p0[d][x]
                for x in cells
            }
            for e, te in enumerate(targets):
                if e == d:
                    continue
                pte = _draw_prob(td, te)
                for x in cells:
                    if x == te:
                        p[e][x] = q[te]
                    elif x == td:
                        p[e][x] = ((1.0 - p_td - pte) ** 9) * p0[e][td]
                    else:
                        qx, qte, qtd = q0[x], q0[te], q0[td]
                        qxe, qxd, qed = p0[e][x], p0[d][x], p0[e][td]
                        raw = (qxe * qxd * qed) / (qx * qte * qtd) if qx * qte * qtd > 1e-15 else 0.0
                        lo = max(0.0, qxe + qxd - qx, qxe + qed - qte, qxd + qed - qtd)
                        kap = max(lo, min(min(qxe, qxd, qed), raw))
                        alpha = 1.0 - (1.0 - _draw_prob(td, x) - pte) ** 9
                        p[e][x] = p0[e][x] - alpha * kap
    return sum(1.0 - q[x] for x in cells) / 9.0, bm


def _ref_crimson_exact(length, width, targets, cycles, blocked=()):
    blocked_set = set(blocked)
    cells = [(r, c) for r in range(length) for c in range(width) if (r, c) not in blocked_set]
    m = len(targets)
    t_idx = {t: i for i, t in enumerate(targets)}
    q = {x: [1.0] * (1 << m) for x in cells}
    bm = 0.0
    for _ in range(cycles):
        for d, td in enumerate(targets):
            db = 1 << d
            bm += q[td][db]
            pt = [_draw_prob(td, te) for te in targets]
            q0 = {x: row[:] for x, row in q.items()}
            for x in cells:
                px = _draw_prob(td, x)
                ix = t_idx.get(x, -1)
                for mask in range(1 << m):
                    p_s = sum(pt[e] for e in range(m) if (mask >> e) & 1)
                    if ix == -1 or not ((mask >> ix) & 1):
                        p_s += px
                    q[x][mask] = q0[x][mask] - (1.0 - (1.0 - p_s) ** 9) * q0[x][mask | db]
    return sum(1.0 - q[x][0] for x in cells) / 9.0, bm


def _exact_grid_markov_chain(length, width, disps, cycles, blocked=()):
    """Brute-force 2^N_cells occupancy Markov chain (supports cleared + blocked + duplicates).

    A cleared block that grows a stem stays occupied, so needs no extra state: the stem is marked
    with a bit above the cells' so it isn't broken again. A cleared block's figure is all it ever had."""
    blocked_set = set(blocked)
    cells = [(r, c) for r in range(length) for c in range(width) if (r, c) not in blocked_set]
    n_c = len(cells)
    c_to_i = {rc: i for i, rc in enumerate(cells)}
    dist = np.zeros(1 << (2 * n_c), dtype=np.float64)
    dist[0] = 1.0  # all empty initially
    bm = 0.0

    cleared = {}  # cell index -> chance of a stem each cycle
    for d in disps:
        if d.cleared == CLEARED and (d.row, d.col) in c_to_i:
            on_edge = d.row in (0, length - 1) or d.col in (0, width - 1)
            cleared[c_to_i[(d.row, d.col)]] = 0.4 / 9 if on_edge else 0.0
    had = {i: 0.0 for i in cleared}
    states = np.arange(1 << (2 * n_c))

    for cyc in range(cycles):
        for d in disps:
            td = (d.row, d.col)
            if td in c_to_i:
                t_bit = 1 << c_to_i[td]
                bm += float(np.sum(dist[states & t_bit == 0]))
            else:
                t_bit = 0
                bm += 1.0

            # Single-draw distribution over cells (or self-absorbed empty draws if outside/blocked)
            probs = [_draw_prob(td, rc) for rc in cells]
            p_miss = 1.0 - sum(probs)

            # 1-draw transition matrix applied 9 times to states where td is empty
            active_states = [int(s) for s in np.flatnonzero((dist > 0.0) & (states & t_bit == 0))]
            if not active_states:
                continue

            next_dist = dist.copy()
            for s0 in active_states:
                w0 = dist[s0]
                next_dist[s0] -= w0
                sub = {s0: w0}
                for _draw in range(9):
                    nxt_sub = {}
                    for st, wt in sub.items():
                        stay = p_miss
                        for i, p_i in enumerate(probs):
                            if p_i == 0.0:
                                continue
                            if (st >> i) & 1:
                                stay += p_i
                            else:
                                st2 = st | (1 << i)
                                nxt_sub[st2] = nxt_sub.get(st2, 0.0) + wt * p_i
                        if stay > 0.0:
                            nxt_sub[st] = nxt_sub.get(st, 0.0) + wt * stay
                    sub = nxt_sub
                for st, wt in sub.items():
                    next_dist[st] += wt
            dist = next_dist

        if cyc < cycles - 1:
            for i, lam in cleared.items():
                after = np.zeros_like(dist)
                for s in np.flatnonzero(dist > 0.0).tolist():
                    if (s >> i) & 1 and not (s >> (n_c + i)) & 1:
                        had[i] += dist[s]
                        after[s | (1 << (n_c + i))] += lam * dist[s]
                        after[s & ~(1 << i)] += (1.0 - lam) * dist[s]
                    else:
                        after[s] += dist[s]
                dist = after

    foliage = np.zeros((length, width), dtype=np.float64)
    for s in np.flatnonzero(dist).tolist():
        for i, (r, c) in enumerate(cells):
            if (s >> i) & 1 and not (s >> (n_c + i)) & 1:
                foliage[r, c] += dist[s]
    for i, (r, c) in enumerate(cells):
        if i in cleared:
            foliage[r, c] += had[i]
        else:
            foliage[r, c] += dist[(states >> (n_c + i)) & 1 == 1].sum()
    return foliage, bm


def _make_core(
    num_disps,
    length,
    width,
    disp_coords=None,
    nylium=CRIMSON,
    cycles=1,
    blocked=None,
    min_net_bm=None,
    solver_type=SOLVER_KIRKWOOD,
    wart_occlusion=False,
    root_popping=False,
):
    return PlayerlessCore(
        num_disps=num_disps,
        disp_coords=disp_coords if disp_coords is not None else [],
        size=Dimensions(length, width),
        nylium_type=nylium,
        cycles=cycles,
        blocked_blocks=blocked or [],
        wb_per_fungus=1_000_000.0,
        blast_chamber_effic=1.0,
        run_time=1,
        additional_property=False,
        solver_type=solver_type,
        min_net_bm=min_net_bm,
        wart_occlusion=wart_occlusion,
        root_popping=root_popping,
    )


# Per-model oracle for one unified API: (solver, reference function) pairs
_SOLVER_REFS = [
    (SOLVER_LIGHT, _ref_crimson_light),
    (SOLVER_KIRKWOOD, _ref_crimson_kirkwood),
    (SOLVER_EXACT, _ref_crimson_exact),
]


# ---------------------------------------------------------------------------
# 1. Solver models vs independent oracles
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("solver_type, ref_fn", _SOLVER_REFS, ids=["light", "kirkwood", "exact"])
def test_solver_matches_independent_reference_and_paper_examples(solver_type, ref_fn):
    """Paper 01 examples A and B (plus a blocked/cleared-free check of the backend dispatch)."""
    for length, width, coords, cycles in [
        (5, 5, [(2, 2), (1, 3)], 3),
        (6, 5, [(1, 1), (2, 3), (4, 2)], 4),
    ]:
        disps = [Dispenser(r, c, i, UNCLEARED) for i, (r, c) in enumerate(coords)]
        ref_fungi, ref_bm = ref_fn(length, width, coords, cycles)
        fg, bm, dfg = calc_crimson_grid(
            length, width, disps, cycles, [], solver_type=solver_type, return_per_step=True
        )
        assert np.sum(fg) / 9.0 == pytest.approx(ref_fungi, rel=1e-12, abs=1e-12)
        assert bm == pytest.approx(ref_bm, rel=1e-12, abs=1e-12)
        assert np.allclose(np.sum(dfg, axis=(0, 1)), fg, rtol=1e-12, atol=1e-12)

        # Backend dispatch applies the compost refund on the excess foliage only
        core = _make_core(len(disps), length, width, disp_coords=disps, cycles=cycles,
                          solver_type=solver_type)
        out = calculate_fungus_distribution(core)
        assert out.total_des_fungi == pytest.approx(ref_fungi, rel=1e-12, abs=1e-12)
        expected_bm = ref_bm - (FOLIAGE_COLLECTION_EFFIC * ref_fungi * 8.0) / FOLIAGE_PER_BM
        assert out.bm_for_prod == pytest.approx(expected_bm, rel=1e-12, abs=1e-12)


@pytest.mark.parametrize(
    "disps, blocked, cycles, length, width, solvers",
    [
        # two dispensers on the same cell
        ([(1, 1, UNCLEARED), (1, 1, UNCLEARED)], [], 2, 3, 3, (SOLVER_EXACT, SOLVER_KIRKWOOD)),
        # cleared (inside and on the edge) + blocked blocks, several cycles
        ([(1, 1, CLEARED), (1, 2, CLEARED), (2, 2, UNCLEARED)], [(0, 0), (2, 1)], 3, 3, 3, (SOLVER_EXACT,)),
    ],
    ids=["duplicate_coords", "cleared_and_blocked"],
)
def test_solver_matches_full_markov_chain(disps, blocked, cycles, length, width, solvers):
    ds = [Dispenser(r, c, i, cl) for i, (r, c, cl) in enumerate(disps)]
    fg_mc, bm_mc = _exact_grid_markov_chain(length, width, ds, cycles, blocked)
    for solver in solvers:
        fg, bm = calc_crimson_grid(length, width, ds, cycles, blocked, solver_type=solver)
        assert np.allclose(fg, fg_mc, rtol=1e-12, atol=1e-12), solver
        assert bm == pytest.approx(bm_mc, rel=1e-12, abs=1e-12), solver


def test_exact_disconnected_components_are_additive():
    cluster_a = [Dispenser(1, 1, 0, UNCLEARED), Dispenser(2, 2, 1, UNCLEARED)]
    cluster_b = [Dispenser(9, 2, 2, UNCLEARED), Dispenser(10, 3, 3, UNCLEARED)]
    fg_comb, bm_comb = calc_crimson_grid(12, 5, cluster_a + cluster_b, 3, [], solver_type=SOLVER_EXACT)
    fg_a, bm_a = calc_crimson_grid(12, 5, cluster_a, 3, [], solver_type=SOLVER_EXACT)
    fg_b, bm_b = calc_crimson_grid(12, 5, cluster_b, 3, [], solver_type=SOLVER_EXACT)
    assert np.allclose(fg_comb, fg_a + fg_b, rtol=1e-12, atol=1e-12)
    assert bm_comb == pytest.approx(bm_a + bm_b, rel=1e-12, abs=1e-12)


@pytest.mark.parametrize("solver_type", [SOLVER_LIGHT, SOLVER_KIRKWOOD, SOLVER_EXACT])
def test_solver_structural_invariants(solver_type):
    """Per-step grids sum to the total, blocked cells stay empty, cleared dispensers count
    every cycle, per-dispenser BM sums to the total, and CLEARED == UNCLEARED on a single cycle."""
    # no dispensers: nothing grows, nothing costs bone meal
    fg0, bm0, dfg0 = calc_crimson_grid(5, 5, [], 3, [], solver_type=solver_type, return_per_step=True)
    assert np.all(fg0 == 0.0) and bm0 == 0.0 and dfg0.shape == (0, 3, 5, 5)

    disps = [Dispenser(2, 2, 0, CLEARED), Dispenser(2, 3, 1, UNCLEARED), Dispenser(1, 2, 2, CLEARED)]
    blocked = [(0, 0), (2, 1), (4, 4)]
    fg, bm, dfg = calc_crimson_grid(5, 5, disps, 3, blocked, solver_type=solver_type, return_per_step=True)
    assert np.allclose(np.sum(dfg, axis=(0, 1)), fg, rtol=1e-12, atol=1e-12)
    for r, c in blocked:
        assert fg[r, c] == 0.0 and np.all(dfg[:, :, r, c] == 0.0)
    for r, c in [(2, 2), (1, 2)]:  # cleared dispenser cells count every cycle's foliage
        assert np.any(dfg[:, 0, r, c] > 0.0) and np.any(dfg[:, 1:, r, c] > 0.0)

    ov = [Dispenser(2, 2, 0, UNCLEARED), Dispenser(2, 3, 1, CLEARED)]
    fg2, raw_bm, _, disp_bm = calc_crimson_grid_with_bm(5, 5, ov, 3, [], solver_type=solver_type,
                                                        return_per_step=True)
    assert sum(disp_bm) == pytest.approx(raw_bm, rel=1e-12, abs=1e-12)
    assert disp_bm[1] > disp_bm[0]  # the cleared dispenser keeps firing into an empty cell
    core = _make_core(2, 5, 5, disp_coords=ov, cycles=3, solver_type=solver_type)
    assert calculate_fungus_distribution(core).disp_bm_used == pytest.approx(disp_bm, rel=1e-12)

    uncl = [Dispenser(2, 2, 0, UNCLEARED), Dispenser(2, 3, 1, UNCLEARED)]
    clrd = [Dispenser(2, 2, 0, CLEARED), Dispenser(2, 3, 1, CLEARED)]
    fg_u, bm_u = calc_crimson_grid(5, 5, uncl, 1, [], solver_type=solver_type)
    fg_c, bm_c = calc_crimson_grid(5, 5, clrd, 1, [], solver_type=solver_type)
    assert np.allclose(fg_c, fg_u, rtol=1e-12, atol=1e-12) and bm_c == pytest.approx(bm_u)


@pytest.mark.parametrize("nylium", [CRIMSON, WARPED])
def test_backend_light_matches_legacy_reference(nylium):
    # nothing cleared: the reference predates both nyliums' cleared rules
    disps = [Dispenser(1, 1, 0, UNCLEARED), Dispenser(2, 3, 1, UNCLEARED), Dispenser(3, 2, 2, UNCLEARED)]
    blocked = [(0, 0), (4, 4)]
    core = _make_core(3, 5, 5, nylium=nylium, cycles=3, disp_coords=disps, blocked=blocked,
                      solver_type=SOLVER_LIGHT)
    out = calculate_fungus_distribution(core)
    raw = calculate_distribution(core)
    ref_fungi, ref_bm = reference_impl.fast_calc_fung_dist(5, 5, nylium, disps, 3, blocked)
    assert out.total_des_fungi == pytest.approx(ref_fungi, rel=1e-12, abs=1e-12)
    if nylium == WARPED:
        # Warped: legacy bm already nets the compost; the backend recomputes it with 82.5% efficiency
        raw_compost_ref = raw.bm_for_prod - ref_bm
        expected = raw.bm_for_prod - FOLIAGE_COLLECTION_EFFIC * raw_compost_ref
    else:
        compost = (FOLIAGE_COLLECTION_EFFIC * out.total_foliage) / FOLIAGE_PER_BM
        expected = ref_bm + (8.0 * out.total_des_fungi) / FOLIAGE_PER_BM - compost
    assert out.bm_for_prod == pytest.approx(expected, rel=1e-12, abs=1e-12)
    wb, bm_prod = calc_huge_fungus_distribution(core, out)
    assert bm_prod == pytest.approx(out.bm_for_prod, rel=1e-12) and wb > 0.0


def test_backend_warped_disp_bm_and_zero_dispenser_guard():
    disps = [Dispenser(2, 2, 0, UNCLEARED), Dispenser(2, 3, 1, CLEARED), Dispenser(4, 4, 2, UNCLEARED)]
    # num_disps < len(disp_coords) and an out-of-bounds blocked block must not break accounting
    core = _make_core(2, 5, 5, disp_coords=disps, nylium=WARPED, cycles=3, blocked=[(0, 0), (99, 99)])
    dist = calculate_distribution(core)
    assert len(dist.disp_bm_used) == 2
    assert sum(dist.disp_bm_used) == pytest.approx(dist.bm_for_prod, rel=1e-12, abs=1e-12)
    assert calc_huge_fungus_distribution(_make_core(0, 5, 5, disp_coords=disps, nylium=WARPED)) == (0.0, 0.0)


# ---------------------------------------------------------------------------
# 2. Compute-time estimators (behavioural properties only; no prose, no calibration constants)
# ---------------------------------------------------------------------------

def test_estimate_solver_compute_info_properties():
    for s in (SOLVER_LIGHT, SOLVER_KIRKWOOD, SOLVER_EXACT):
        zero = estimate_solver_compute_info(8, 8, 0, 3, nylium_type=CRIMSON, solver_type=s)
        assert zero["feasible"] is True and zero["estimated_seconds"] == 0.0

    disps = [Dispenser(1, 1, 0, UNCLEARED), Dispenser(2, 2, 1, UNCLEARED)]
    info = {s: estimate_solver_compute_info(5, 5, 2, 3, nylium_type=CRIMSON, solver_type=s, disp_coords=disps)
            for s in (SOLVER_LIGHT, SOLVER_KIRKWOOD, SOLVER_EXACT)}
    assert all(i["feasible"] for i in info.values())
    assert info[SOLVER_KIRKWOOD]["estimated_seconds"] > info[SOLVER_LIGHT]["estimated_seconds"] > 0.0
    assert info[SOLVER_KIRKWOOD]["max_component_m"] == 2

    # A big overlapping Exact component stays feasible but warns that it is slow
    big = [Dispenser(r, c, r * 5 + c, UNCLEARED) for r in range(4) for c in range(5)]
    slow = estimate_solver_compute_info(6, 6, len(big), 2, nylium_type=CRIMSON, solver_type=SOLVER_EXACT,
                                        disp_coords=big)
    assert slow["feasible"] is True and slow["estimated_seconds"] >= 0.5 and slow["warning"]
    # and one that would need gigabytes is refused rather than run out of memory
    huge = [Dispenser(r, c, r * 6 + c, UNCLEARED) for r in range(5) for c in range(6)]
    assert unsupported_model_reason(6, 6, CRIMSON, SOLVER_EXACT, huge, []) and not unsupported_model_reason(
        6, 6, CRIMSON, SOLVER_EXACT, big, [])


def test_estimate_optimiser_compute_info_properties():
    def est(l, w, m, c, solver=SOLVER_KIRKWOOD, mode=OPTIMISER_BNB, **kw):
        return estimate_optimiser_compute_info(l, w, m, c, solver_type=solver, optimiser_mode=mode, **kw)

    zero = est(5, 5, 0, 1)
    assert zero["feasible"] is True and zero["subset_count"] == 0

    # BnB search size is the canonical subset count; Kirkwood costs more than Light; M grows cost
    kw, ex, lt = (est(4, 3, 3, 2, s) for s in (SOLVER_KIRKWOOD, SOLVER_EXACT, SOLVER_LIGHT))
    assert kw["subset_count"] == ex["subset_count"] == count_canonical_subsets(4, 3, 3)
    assert kw["estimated_seconds"] > lt["estimated_seconds"] > 0.0 and ex["estimated_seconds"] > 0.0
    assert est(7, 7, 4, 1)["estimated_seconds"] > est(7, 7, 3, 1)["estimated_seconds"]
    assert est(5, 5, 5, 1)["subset_count"] == count_canonical_subsets(5, 5, 5)

    # never refuses on size alone, but flags too many dispensers as infeasible
    huge = est(11, 11, 5, 1)
    assert huge["feasible"] is True and huge["subset_count"] > MAX_BNB_SUBSETS and huge["estimated_seconds"] >= 60.0
    assert est(2, 2, 5, 1)["feasible"] is False

    # blocked blocks are searched like any others: fewer positions, and a count that follows the symmetry left
    blocked = est(5, 5, 4, 2, blocked_blocks=[(2, 2)], include_cleared=True)
    assert blocked["feasible"] is True and blocked["subset_count"] == count_blocked_subsets(5, 5, 4, [(2, 2)])
    assert 0 < blocked["estimated_seconds"] < est(5, 5, 4, 2, include_cleared=True)["estimated_seconds"] * 1.2

    # include_cleared only matters from the second cycle on
    assert est(5, 5, 3, 2, include_cleared=True)["estimated_seconds"] > est(5, 5, 3, 2)["estimated_seconds"]
    assert est(5, 5, 3, 1, include_cleared=True)["estimated_seconds"] == pytest.approx(
        est(5, 5, 3, 1)["estimated_seconds"], rel=1e-12)

    # SA has no time estimate
    for solver, nylium in [(SOLVER_LIGHT, CRIMSON), (SOLVER_EXACT, CRIMSON), (SOLVER_KIRKWOOD, WARPED)]:
        sa = est(6, 6, 5, 2, solver, OPTIMISER_SA, nylium_type=nylium, run_time=9)
        assert sa["feasible"] is True and sa["estimated_seconds"] is None and sa["subset_count"] is None

    # Brute Force grows with M
    assert 0 < est(5, 5, 3, 3, mode=OPTIMISER_BRUTE)["estimated_seconds"] < est(5, 5, 5, 3, mode=OPTIMISER_BRUTE)[
        "estimated_seconds"]
    assert est(5, 5, 0, 3, mode=OPTIMISER_BRUTE)["estimated_seconds"] == 0.0


# ---------------------------------------------------------------------------
# 3. Branch-and-Bound (Exact) optimiser
# ---------------------------------------------------------------------------

def _net_bm_ok(length, width, fungi, raw_bm, grid, min_net_bm, use_linear=False):
    """Independent Net Bone Meal oracle (uncleared layouts, 100% blast chamber, 82.5% compost refund).

    Net BM = wart blocks / (137/17) - (B_prod + 2.5 F), with wart blocks from the full overlapping 3D heatmap
    (or 63.0252 per fungus when ``use_linear``) and B_prod = B_raw - eta 8 F / (133/13)."""
    if fungi <= 1e-12:
        return False
    if min_net_bm is None:
        return True
    b_prod = raw_bm - FOLIAGE_COLLECTION_EFFIC * 8.0 * fungi / FOLIAGE_PER_BM
    if use_linear:
        warts = AVG_WARTS * fungi
    else:
        warts = float(np.sum(compute_custom_heatmap_grids(length, width, grid)[2]))
    return warts / WARTS_PER_BM - (b_prod + AVG_BM_TO_GROW_FUNG * fungi) >= min_net_bm


def _brute_force_canonical_kirkwood(length, width, m, cycles, min_net_bm=None, use_linear=False):
    subs = generate_canonical_subsets(length, width, m)
    engine = _KirkwoodGridEngine(length, width)
    best_f = 0.0
    for sub in subs:
        for perm in itertools.permutations(sub):
            f, raw_bm, grid = engine.eval_order(perm, m, cycles, return_grid=True)
            if f > best_f and _net_bm_ok(length, width, f, raw_bm, grid, min_net_bm, use_linear):
                best_f = f
    return best_f


@pytest.mark.parametrize(
    "length, width, m, cycles, min_net",
    [
        (4, 3, 3, 1, None), (3, 3, 4, 1, None), (3, 3, 3, 4, 1.0),
        # Near-tie cases: the optimum beats the incumbent by only a few hundredths, so these catch
        # DFS pruning that is even slightly too aggressive (found by mutation testing: +0.05 / +0.3).
        (3, 3, 5, 1, 1.3), (3, 3, 4, 2, 1.1),
    ],
    ids=["4x3_m3_c1", "3x3_m4_c1", "3x3_m3_c4_tight_bm_budget",
         "3x3_m5_c1_tight_bm_nearTie", "3x3_m4_c2_tight_bm_nearTie"],
)
def test_bnb_matches_brute_force(length, width, m, cycles, min_net):
    # a Net Bone Meal minimum above the unconstrained best layout's net makes the constraint bind
    core = _make_core(m, length, width, cycles=cycles, min_net_bm=min_net, solver_type=SOLVER_KIRKWOOD)
    expected_f = _brute_force_canonical_kirkwood(length, width, m, cycles, min_net)
    assert expected_f > 0.0
    log = []
    sol, best_f, checked = optimise_bnb(core, progress_callback=lambda c, t, b, p: log.append((c, t, b, p)))

    assert len(sol) == m
    assert best_f == pytest.approx(expected_f, rel=1e-12, abs=1e-12)
    fg, _ = calc_crimson_grid(length, width, sol, cycles, [], solver_type=SOLVER_KIRKWOOD)
    assert np.sum(fg) / 9.0 == pytest.approx(best_f, rel=1e-12, abs=1e-12)
    assert checked == len(generate_canonical_subsets(length, width, m))
    assert log[-1][0] == checked
    prev_c, prev_b = -1, -1.0
    for c, t, b, _p in log:  # progress is monotone and bounded
        assert prev_c <= c <= t and b >= prev_b - 1e-12
        prev_c, prev_b = c, b


def test_bnb_light_engine_parity_and_bound_soundness():
    """Light engine == calc_crimson_grid for every order; root / first-step upper bounds never
    undershoot a real order; BnB optimum == brute force."""
    length, width, m, cycles = 4, 3, 3, 2
    eng = _LightGridEngine(length, width)
    core = _make_core(m, length, width, cycles=cycles, solver_type=SOLVER_LIGHT)
    best_disps, best_f, checked = optimise_bnb(core)

    bf_best = 0.0
    for sub in itertools.combinations(range(length * width), m):
        ub0 = eng.upper_bound_fast(eng.fresh_box(m), list(sub), m, 0, cycles, 0.0, allow_split=True)
        ub1_by_first = {}
        for idx in range(m):
            perm_start = list(sub)
            perm_start[0], perm_start[idx] = perm_start[idx], perm_start[0]
            st1 = eng.fresh_box(m)
            eng.exact_step_box(perm_start, m, 0, st1)
            ub1_by_first[perm_start[0]] = eng.run_1box_ub(st1, perm_start, m, 1, cycles)
        for perm in itertools.permutations(sub):
            f_eng, bm_eng = eng.eval_order(perm, m, cycles)
            disps = [Dispenser(p // width, p % width, 0, UNCLEARED) for p in perm]
            fg, bm_ref = calc_crimson_grid(length, width, disps, cycles, [], solver_type=SOLVER_LIGHT)
            f_ref = float(np.sum(fg)) / 9.0
            assert f_eng == pytest.approx(f_ref, rel=1e-12, abs=1e-12)
            assert bm_eng == pytest.approx(bm_ref, rel=1e-12, abs=1e-12)
            assert f_eng <= ub0 + 1e-12 and f_eng <= ub1_by_first[perm[0]] + 1e-12
            if f_ref > bf_best:
                bf_best = f_ref
    assert checked == len(generate_canonical_subsets(length, width, m))
    assert best_f == pytest.approx(bf_best, rel=1e-12, abs=1e-12)


@pytest.mark.parametrize("engine_cls", [_LightGridEngine, _KirkwoodGridEngine], ids=["light", "kirkwood"])
def test_bnb_upper_bounds_dominate_every_completion(engine_cls):
    """After fixing the first shot, the bound must be >= the yield of every remaining firing order
    (this is what makes pruning safe; result-only tests cannot see over-pruning of non-optimal branches)."""
    length, width, m, cycles = 3, 3, 4, 2
    eng = engine_cls(length, width)
    for sub in generate_canonical_subsets(length, width, m):
        for first in sub:
            order = [first] + [c for c in sub if c != first]
            st = eng.fresh_box(m)
            eng.exact_step_box(order, m, 0, st)
            ub = eng.upper_bound_fast(st, order, m, 1, cycles, 0.0, allow_split=True)
            best = max(
                eng.eval_order((first,) + rest, m, cycles)[0] for rest in itertools.permutations(order[1:])
            )
            assert ub >= best - 1e-12, (sub, first)


def _crimson_result(length, width, disps, cycles, solver, blocked=(), **options):
    """(fungi, raw bone meal, foliage left to compost), counting what each cleared block grows."""
    grid, raw_bm = calc_crimson_grid(length, width, disps, cycles, list(blocked), solver_type=solver, **options)
    fungi = float(np.sum(grid * crimson_fungus_chances(length, width, disps)))
    return fungi, raw_bm, float(np.sum(grid)) - fungi


# Worked out in-game and in nether-silviculture: 5x4, 3 cycles, (3, 3) cleared on the edge, 82.5% collected.
# The Exact figures were also checked against a Markov chain over every state of the platform
@pytest.mark.parametrize("solver, edge_growth, fungi, raw, net", [
    (SOLVER_EXACT, 0.4, 1.727645, 6.764934, 5.556645),
    (SOLVER_KIRKWOOD, 0.4, 1.727405, 6.764934, 5.556800),
    (SOLVER_EXACT, 0.0, 1.649602, 6.852332, 5.627167),  # as if it were pure production
])
def test_cleared_dispenser_known_values(monkeypatch, solver, edge_growth, fungi, raw, net):
    import src.model.foliage_grid as fast

    monkeypatch.setattr(fast, "CLEARED_EDGE_GROWTH_CHANCE", edge_growth)
    cells = [(3, 3), (0, 3), (4, 0), (1, 1)]
    disps = [Dispenser(r, c, i, int((r, c) == (3, 3))) for i, (r, c) in enumerate(cells)]
    got_fungi, got_raw, compost = _crimson_result(5, 4, disps, 3, solver)
    got_net = got_raw - 0.825 * compost / FOLIAGE_PER_BM
    assert (got_fungi, got_raw, got_net) == pytest.approx((fungi, raw, net), abs=1e-6)


@pytest.mark.parametrize(
    "solver, length, width, m, cycles",
    [(SOLVER_LIGHT, 3, 3, 3, 2), (SOLVER_KIRKWOOD, 3, 4, 2, 3), (SOLVER_EXACT, 3, 3, 2, 3)],
    ids=["light", "kirkwood", "exact"],
)
def test_bnb_include_cleared_matches_brute_force(solver, length, width, m, cycles):
    """Brute force over every subset x firing order x cleared mask."""
    core = _make_core(m, length, width, cycles=cycles, solver_type=solver)
    sol_cl, best_cl, checked = optimise_bnb(core, include_cleared=True)
    assert checked == len(generate_canonical_subsets(length, width, m))

    best = 0.0
    for order in itertools.permutations(range(length * width), m):
        for flags in itertools.product((0, 1), repeat=m):
            disps = [Dispenser(p // width, p % width, i, cl) for i, (p, cl) in enumerate(zip(order, flags))]
            best = max(best, _crimson_result(length, width, disps, cycles, solver)[0])
    assert best_cl == pytest.approx(best, rel=1e-12, abs=1e-12)
    assert _crimson_result(length, width, sol_cl, cycles, solver)[0] == pytest.approx(best_cl, abs=1e-12)


@pytest.mark.parametrize(
    "solver, force_depth_first",
    [(SOLVER_KIRKWOOD, False), (SOLVER_KIRKWOOD, True), (SOLVER_LIGHT, True), (SOLVER_EXACT, False)],
    ids=["kirkwood", "kirkwood_depth_first", "light", "exact"],
)
def test_bnb_with_blocked_and_cleared_matches_brute_force(solver, force_depth_first, monkeypatch):
    """Blocked blocks (compacted engines, a smaller symmetry group) and cleared choices together, with the
    bone meal limit off and tight enough to bind."""
    import src.optimiser.bnb as bnb_mod

    if force_depth_first:
        monkeypatch.setattr(bnb_mod, "MAX_BATCH_DISPENSERS", 1)
    blocked = [(0, 1), (2, 2)]
    for min_net in (None, 0.0):
        core = _make_core(3, 4, 3, cycles=3, blocked=blocked, solver_type=solver, min_net_bm=min_net)
        sol, value, checked = optimise_bnb(core, include_cleared=True)
        _, expected, _ = optimise_bnb(core, include_cleared=True, brute_force=True)
        assert value == pytest.approx(expected, abs=1e-12)
        assert checked == count_blocked_subsets(4, 3, 3, blocked)
        assert not {(d.row, d.col) for d in sol} & set(blocked)
        assert _crimson_result(4, 3, sol, 3, solver, blocked)[0] == pytest.approx(value, abs=1e-12)


@pytest.mark.parametrize("engine_cls", [_LightGridEngine, _KirkwoodGridEngine], ids=["light", "kirkwood"])
def test_cleared_bounds_dominate_every_completion(engine_cls):
    """With blocked blocks and cleared dispensers (edge ones jam), Stages 1-3 bound every completion of a
    prefix, for a fixed set cleared and for every set at once (``union``), over many cycles."""
    eng = engine_cls(4, 3, {1, 8})
    m, cycles = 3, 4
    rng = np.random.default_rng(11)
    for sub in itertools.combinations(range(eng.n), m):
        cleared = frozenset(c for c in sub if rng.random() < 0.6)
        for clear, masks in (
            ((cleared, False), [tuple(cleared)]),
            ((frozenset(), True), [tuple(c for i, c in enumerate(sub) if k >> i & 1) for k in range(1 << m)]),
        ):
            for prefix in ((), (sub[1],)):
                order = list(prefix) + [c for c in sub if c not in prefix]
                st = eng.fresh_box(m)
                for d in range(len(prefix)):
                    eng.exact_step_box(order, m, d, st)
                best = max(eng.eval_order(tuple(prefix) + rest, m, cycles, cleared_cells=cl)[0]
                           for rest in itertools.permutations(order[len(prefix):]) for cl in masks)
                bounds = (eng.run_1box_ub(st, order, m, len(prefix), cycles, clear),
                          eng.upper_bound_fast(st, order, m, len(prefix), cycles, 0.0, True, clear))
                assert min(bounds) >= best - 1e-12, (sub, clear, prefix)


@pytest.mark.parametrize("solver", [SOLVER_LIGHT, SOLVER_KIRKWOOD, SOLVER_EXACT])
def test_y1_option_bounds_dominate_every_completion(solver):
    """Wart occlusion and root popping (fungi grown between cycles on every block) can raise the fungi above the
    static score, so the bounds follow them: every firing order of a placement, with no, a fixed or every set of
    dispensers cleared and with finite post-round growth, scores under the placement bound (all three models) and
    under the box bounds of a prefix (Light and Kirkwood)."""
    length, width, m, cycles = 4, 3, 3, 4
    eng = (_LightGridEngine if solver == SOLVER_LIGHT else _KirkwoodGridEngine)(length, width, {4})
    rng = np.random.default_rng(5)
    grid_of = {pos: (idx // width, idx % width) for pos, idx in enumerate(eng.cells)}
    placements = list(itertools.combinations(range(eng.n), m))
    for pick in rng.choice(len(placements), size=9, replace=False):
        sub = placements[int(pick)]
        wart, pop = [(True, False), (False, True), (True, True)][int(rng.integers(3))]
        growth = (None, 0, 2)[int(rng.integers(3))]
        gamma = 1.0 if growth is None else 1.0 - 0.6 ** (cycles + growth)
        cleared = frozenset(c for c in sub if rng.random() < 0.5)
        for clear, masks in (
            (None, [()]),
            ((cleared, False), [tuple(cleared)]),
            ((frozenset(), True), [tuple(c for i, c in enumerate(sub) if k >> i & 1) for k in range(1 << m)]),
        ):
            slack = (1.0 - gamma) * cycles * float(np.sum(eng.cleared_growth[list(sub)])) if clear else 0.0
            first = sub[1]
            best_any = best_first = 0.0
            for cl in masks:
                for perm in itertools.permutations(sub):
                    disps = [Dispenser(*grid_of[c], 0, CLEARED if c in cl else UNCLEARED) for c in perm]
                    fungi = fast_calc_fung_dist(length, width, CRIMSON, disps, cycles, [(1, 1)], solver_type=solver,
                                                post_growth_cycles=growth, wart_occlusion=wart, root_popping=pop)[0]
                    best_any = max(best_any, fungi)
                    if growth is None:  # and block by block, which is where the popped foliage is counted
                        grid = calc_crimson_grid(length, width, disps, cycles, [(1, 1)], solver_type=solver,
                                                 wart_occlusion=wart, root_popping=pop)[0]
                        shown = (grid * crimson_fungus_chances(length, width, disps)).reshape(-1)[eng.cells]
                        assert np.all(eng.y1_decay_blocks(sub, cycles, clear, wart, pop) >= shown - 1e-12), (sub, clear)
                    if perm[0] == first:
                        best_first = max(best_first, fungi)
            assert gamma * eng.y1_decay_bound(sub, cycles, clear, wart, pop) + slack >= best_any - 1e-12, (sub, clear)
            if solver != SOLVER_EXACT:
                eng.y1_options = (wart, pop)
                order = [first] + [c for c in sub if c != first]
                st = eng.fresh_box(m)
                eng.exact_step_box(order, m, 0, st)
                bounds = (eng.run_1box_ub(st, order, m, 1, cycles, clear),
                          eng.upper_bound_fast(st, order, m, 1, cycles, 0.0, True, clear))
                eng.y1_options = None
                assert gamma * min(bounds) + slack >= best_first - 1e-12, (sub, clear)


@pytest.mark.parametrize("solver", [SOLVER_LIGHT, SOLVER_KIRKWOOD])
def test_blocks_marked_unable_to_be_cleared_never_get_a_cleared_dispenser(solver):
    """Unconstrained, the best 3x3 layout clears both dispensers at (0, 1) and (2, 1). With (0, 1) and (1, 2) marked,
    Brute Force must equal an independent enumeration that skips every mask clearing a marked block."""
    length = width = 3
    marks = [(0, 1), (1, 2)]
    core = _make_core(2, length, width, cycles=3, solver_type=solver)
    free_sol, free_best, _ = optimise_bnb(core, include_cleared=True, brute_force=True)
    assert any(d.cleared == CLEARED and (d.row, d.col) in marks for d in free_sol)  # the marks matter here

    best = 0.0
    for order in itertools.permutations(range(length * width), 2):
        for flags in itertools.product((0, 1), repeat=2):
            if any(f and (p // width, p % width) in marks for p, f in zip(order, flags)):
                continue
            disps = [Dispenser(p // width, p % width, i, f) for i, (p, f) in enumerate(zip(order, flags))]
            best = max(best, _crimson_result(length, width, disps, 3, solver)[0])
    marked = replace(core, no_clear_blocks=marks)
    sol, value, _ = optimise_bnb(marked, include_cleared=True, brute_force=True)
    assert best < free_best - 1e-9 and value == pytest.approx(best, abs=1e-12)
    assert not any(d.cleared == CLEARED and (d.row, d.col) in marks for d in sol)
    assert _crimson_result(length, width, sol, 3, solver)[0] == pytest.approx(value, abs=1e-12)

    # Branch-and-Bound honours clear-disabled marks (P2 Cor. 7.2) and matches Brute Force
    bnb_sol, bnb_val, _ = optimise_bnb(marked, include_cleared=True)
    assert bnb_val == pytest.approx(best, abs=1e-12)
    assert not any(d.cleared == CLEARED and (d.row, d.col) in marks for d in bnb_sol)
    assert optimise_bnb(marked, include_cleared=False)[1] == pytest.approx(optimise_bnb(core)[1], abs=1e-12)

    # Simulated Annealing never emits one on a marked block
    for seed in range(4):
        sa_sol, sa_value, _ = start_optimisation(marked, seed=seed, max_iterations=300, restarts=1,
                                                 solver_type=solver, include_cleared=True)
        assert sa_sol and not any(d.cleared == CLEARED and (d.row, d.col) in marks for d in sa_sol)
        assert sa_value <= best + 1e-9


def test_bnb_single_cycle_ignores_include_cleared():
    core = _make_core(3, 3, 3, cycles=1, solver_type=SOLVER_KIRKWOOD)
    sol, f_cl, _ = optimise_bnb(core, include_cleared=True)
    _, f_un, _ = optimise_bnb(core, include_cleared=False)
    assert f_cl == pytest.approx(f_un, rel=1e-12) and all(d.cleared == UNCLEARED for d in sol)


def test_bnb_feasibility_and_infeasible_budget():
    assert check_bnb_feasibility(_make_core(0, 4, 4))[0] is False
    assert check_bnb_feasibility(_make_core(2, 4, 4, blocked=[(0, 0)]))[0] is True
    assert check_bnb_feasibility(_make_core(16, 4, 4, blocked=[(0, 0)]))[0] is False  # fewer free blocks than dispensers
    assert check_bnb_feasibility(_make_core(21, 4, 5))[0] is False  # more dispensers than cells
    assert check_bnb_feasibility(_make_core(1, 4, 4, disp_coords=[Dispenser(0, 0, 0, CLEARED)]))[0] is True
    assert check_bnb_feasibility(_make_core(5, 11, 11))[0] is True  # never refused on subset count

    # With no wart blocks recovered (blast chamber 0%) growth's 2.5 bone meal a fungus is never repaid, so a
    # minimum of 0 or more can't be met at all and nothing is searched
    sol, best_f, checked = optimise_bnb(replace(_make_core(2, 4, 3, min_net_bm=0.0), blast_chamber_effic=0.0))
    assert sol == [] and best_f == 0.0 and checked == 0
    # An unreachably high minimum is searched, but no layout gets there
    sol, best_f, checked = optimise_bnb(_make_core(2, 4, 3, min_net_bm=100.0))
    assert sol == [] and best_f == 0.0 and checked > 0


def test_canonical_subset_counting_matches_enumeration():
    for length, width in [(1, 1), (1, 4), (2, 3), (3, 3), (4, 3), (4, 4)]:
        for m in range(0, min(length * width, 6) + 2):
            expected = generate_canonical_subsets(length, width, m)
            assert count_canonical_subsets(length, width, m) == len(expected)
            assert list(iter_canonical_subsets(length, width, m)) == expected
    # closed-form count must not enumerate ~198M combinations
    assert count_canonical_subsets(11, 11, 5) > 24_000_000


def test_orderly_prefixes_lose_no_canonical_set():
    """Extending every canonical (m - r)-prefix (lex-first in its orbit, room left above it) by r cells and checking the
    whole set gives exactly the canonical m-sets, with and without blocked blocks, for r = 1 and 2."""
    from src.optimiser.bnb import _blocked_symmetry_maps, _canonical_array, _compact_symmetry_maps, partial_layout_sets
    for length, width, blocked, m in [(5, 5, set(), 5), (5, 5, set(), 6), (6, 6, set(), 4), (9, 4, set(), 5), (5, 5, {0, 12, 13}, 4)]:
        smap = np.array(_compact_symmetry_maps(length, width, blocked), dtype=np.int32)
        flat = _canonical_array(smap, m)
        for r in (1, 2):
            got = partial_layout_sets(smap, m, r)
            assert len(got) == len(flat)
            assert np.array_equal(got[np.lexsort(got.T[::-1])], flat[np.lexsort(flat.T[::-1])]), (length, width, m, r)


def test_prefix_branch_and_bound_equals_the_flat_search(monkeypatch):
    """Partial-layout Branch-and-Bound (forced on) finds the same best value and the same near-best layouts as the flat set
    bounds, whatever the options, with the kernel's prefix bound."""
    from src.model import native
    from src.optimiser import bnb
    if not (native.available() and getattr(native, "NATIVE_LIGHT_PREFIX_BOUND", False)):
        pytest.skip("native prefix bound not built")
    for length, width, blocked, m, cycles, wart, pop in [(5, 5, [], 4, 3, True, True), (5, 5, [(0, 0), (2, 3)], 4, 2, True, False),
                                                           (6, 6, [], 5, 3, False, False), (9, 4, [], 4, 2, False, True)]:
        core = _make_core(m, length, width, cycles=cycles, blocked=blocked, solver_type=SOLVER_LIGHT,
                          wart_occlusion=wart, root_popping=pop)
        results = []
        for force in (False, True):
            monkeypatch.setattr(bnb, "FORCE_PARTIAL_BNB", force)
            alts = []
            _, value, _ = optimise_bnb(core, candidate_out=alts, workers=1)
            results.append((value, sorted(tuple(sorted((d.row, d.col) for d in alt)) for alt in alts)))
            if force:
                assert bnb.PREFIX_STATS["prefixes"] > 0
        assert results[0][0] == pytest.approx(results[1][0], abs=1e-12) and results[0][1] == results[1][1]


def test_canonical_array_handles_platforms_over_128_blocks_and_a_range_with_none_placed():
    """12x12 has 144 blocks: the bit numbers of the first 16 once collided with the last 16 (506 of 1347 kept),
    and a dispenser range is searched even when none is placed."""
    from src.optimiser.bnb import _canonical_array, _compact_symmetry_maps
    sets = _canonical_array(np.array(_compact_symmetry_maps(12, 12, set()), dtype=np.int32), 2)
    assert len(sets) == count_canonical_subsets(12, 12, 2) == 1347
    core = _make_core(0, 3, 3, cycles=2)
    core.min_disps, core.max_disps = 1, 2
    found, value, _ = optimise_bnb(core)
    assert len(found) == 2 and value == pytest.approx(optimise_bnb(replace(core, num_disps=2, min_disps=None, max_disps=None))[1])


def test_bnb_bounds_sound_for_tiny_denominators_and_exact_bm_filter(monkeypatch):
    alpha = np.array([0.6])
    qx, qxe, qxd = np.array([1e-6]), np.array([5e-7]), np.array([5e-7])
    qte = qtd = 1e-6
    qed = 5e-7
    g_exact = _eval_g_vec(alpha, qxe, qxd, np.array([qed]), qx, qte, qtd)
    assert g_exact[0] == pytest.approx(5e-7, rel=1e-12, abs=1e-18)
    lo_b, hi_b = _pe_step_bounds_vec(alpha, qxe, qxe, qxd, qxd, qed, qed, qx, qx, qte, qte, qtd, qtd)
    assert lo_b[0] <= g_exact[0] + 1e-18 and hi_b[0] >= g_exact[0] - 1e-18

    # Box straddling denom = 1e-15 must still bound every point inside it
    qx_l, qx_u = np.array([0.9e-5]), np.array([1.1e-5])
    qxe_s = qxd_s = np.array([0.5e-5])
    qte_s = qtd_s = 1e-5
    qed_s = 0.5e-5
    lo_s, hi_s = _pe_step_bounds_vec(alpha, qxe_s, qxe_s, qxd_s, qxd_s, qed_s, qed_s, qx_l, qx_u,
                                     qte_s, qte_s, qtd_s, qtd_s)
    for qx_pt in (0.9e-5, 0.95e-5, 1.05e-5, 1.1e-5):
        g_pt = _eval_g_vec(alpha, qxe_s, qxd_s, np.array([qed_s]), np.array([qx_pt]), qte_s, qtd_s)
        assert lo_s[0] <= g_pt[0] + 1e-15 and hi_s[0] >= g_pt[0] - 1e-15

    # Stage 1 on a box whose upper bounds clear 1e-15 but whose lower bounds, a cycle later, can't
    eng = _KirkwoodGridEngine(3, 3)
    order = [0, 1]
    box = eng.fresh_box(2)
    box.is_exact = False
    box.q_lb[:], box.q_ub[:] = 9e-6, 1e-4
    for d, cell in enumerate(order):
        box.p_lb[d, :] = box.p_ub[d, :] = 1e-6
        box.p_lb[d, cell], box.p_ub[d, cell] = box.q_lb[cell], box.q_ub[cell]
    after = box.copy()
    eng.fast_1box_tail_tight(after, order, 2, 0, 2)
    for swap in (False, True):
        point = box.copy()
        point.is_exact = True
        point.q_ub, point.p_ub = point.q_lb.copy(), point.p_lb.copy()
        fired = order[::-1] if swap else order
        if swap:
            point.p_lb = point.p_lb[::-1].copy()
        for d in range(2):
            eng.exact_step_box(fired, 2, d, point)
        assert np.all((point.p_lb[::-1] if swap else point.p_lb) <= after.p_ub + 1e-18)

    # and what Stage 1 says shouldn't depend on the order the tail is written in
    seen = []
    for tail in itertools.permutations([0, 2, 4, 8]):
        box = _KirkwoodGridEngine(3, 3).fresh_box(4)
        eng.fast_1box_tail_tight(box, list(tail), 4, 0, 3)
        seen.append(eng.eval_box_fungi(box))
    assert max(seen) - min(seen) < 1e-12

    # With the Exact model, no layout may be returned when every one fails Exact's bone meal check
    import src.optimiser.bnb as bnb_mod

    orig_calc = bnb_mod.calc_crimson_grid
    calls = []

    def _infeasible(*args, **kwargs):
        fg, bm = orig_calc(*args, **kwargs)
        calls.append(bm)
        return fg, bm + 1e6

    monkeypatch.setattr(bnb_mod, "calc_crimson_grid", _infeasible)
    sol, f, checked = optimise_bnb(_make_core(2, 3, 3, cycles=2, min_net_bm=0.0, solver_type=SOLVER_EXACT))
    assert calls and sol == [] and f == 0.0 and checked > 0


def test_pause_and_resume_bnb_and_sa():
    # BnB: pausing really stops progress, and resuming still reaches the brute-force optimum
    # long enough to be paused midway (the kernel searches 4x3 in a few hundredths of a second, so a bigger one)
    core_bnb = _make_core(4, 5, 5, cycles=8, solver_type=SOLVER_KIRKWOOD)
    expected_f = optimise_bnb(core_bnb, brute_force=True, workers=1)[1]
    pause_ev = threading.Event()
    paused_at, seen_while_paused, box = [], [], {}

    def _cb(chk, tot, best_f, pruned):
        if chk >= 10 and not paused_at:
            paused_at.append(chk)
            pause_ev.set()
        elif pause_ev.is_set():
            seen_while_paused.append(chk)

    th = threading.Thread(target=lambda: box.update(res=optimise_bnb(core_bnb, progress_callback=_cb,
                                                                       pause_event=pause_ev)), daemon=True)
    th.start()
    deadline = time.perf_counter() + 5.0
    while not paused_at and time.perf_counter() < deadline:
        time.sleep(0.01)
    assert paused_at, "BnB did not reach pause checkpoint"
    time.sleep(0.15)
    assert th.is_alive() and not seen_while_paused
    pause_ev.clear()
    th.join(timeout=10.0)
    assert not th.is_alive()
    _, best_f, checked = box["res"]
    assert best_f == pytest.approx(expected_f, rel=1e-12, abs=1e-12)
    assert checked == len(generate_canonical_subsets(5, 5, 4))

    # SA (timed): paused time must not be charged against the time budget
    core_sa = _make_core(3, 5, 5, cycles=1, solver_type=SOLVER_LIGHT)
    core_sa.run_time = 0.4
    sa_pause, flag, sa_box = threading.Event(), [], {}

    def _sa_cb(chk, est, best_e):
        if chk >= 20 and not flag:
            flag.append(chk)
            sa_pause.set()

    def _run():
        t0 = time.perf_counter()
        sa_box["res"] = start_optimisation(core_sa, seed=3, restarts=1, solver_type=SOLVER_LIGHT,
                                           progress_callback=_sa_cb, pause_event=sa_pause)
        sa_box["wall"] = time.perf_counter() - t0

    th_sa = threading.Thread(target=_run, daemon=True)
    th_sa.start()
    deadline = time.perf_counter() + 5.0
    while not flag and time.perf_counter() < deadline:
        time.sleep(0.01)
    assert flag, "SA did not reach pause checkpoint"
    time.sleep(0.4)
    assert th_sa.is_alive()
    sa_pause.clear()
    th_sa.join(timeout=10.0)
    assert not th_sa.is_alive()
    sol, energy, iters = sa_box["res"]
    assert len(sol) == 3 and energy > 0.0 and iters > 0
    assert sa_box["wall"] >= core_sa.run_time + 0.4 - 0.1

    # SA (iteration-bounded) completes every iteration after a pause
    sa_pause2 = threading.Event()
    sa_pause2.set()
    threading.Timer(0.1, sa_pause2.clear).start()
    _, _, iters_det = start_optimisation(core_sa, seed=5, max_iterations=120, restarts=2,
                                         solver_type=SOLVER_LIGHT, pause_event=sa_pause2)
    assert iters_det == 240


# ---------------------------------------------------------------------------
# 4. Simulated annealing integration
# ---------------------------------------------------------------------------

def test_sa_kirkwood_energy_is_real_and_warped_uses_crimson_override():
    core = _make_core(2, 4, 4, cycles=2, solver_type=SOLVER_KIRKWOOD)
    events = []
    sol, energy, iters = start_optimisation(
        core, seed=4, max_iterations=200, restarts=1, solver_type=SOLVER_KIRKWOOD,
        progress_callback=lambda chk, est, best_e: events.append((chk, est, best_e)),
    )
    assert iters == 200 and len(sol) == 2
    f_kw, _ = fast_calc_fung_dist(4, 4, CRIMSON, sol, 2, [], solver_type=SOLVER_KIRKWOOD)
    assert energy == pytest.approx(f_kw, rel=1e-12, abs=1e-12)
    assert events[-1][0] == 200 and all(0 <= chk <= est for chk, est, _ in events)

    core_w = _make_core(2, 4, 4, nylium=WARPED, cycles=1, solver_type=SOLVER_KIRKWOOD)
    sol_w, energy_w, iters_w = start_optimisation(
        core_w, seed=2, max_iterations=150, restarts=2, solver_type=SOLVER_KIRKWOOD, eval_nylium_type=CRIMSON
    )
    assert iters_w == 300
    f_crimson, _ = fast_calc_fung_dist(4, 4, CRIMSON, sol_w, 1, [], solver_type=SOLVER_KIRKWOOD)
    assert energy_w == pytest.approx(f_crimson, rel=1e-12, abs=1e-12)

    cancel_ev = threading.Event()
    cancel_ev.set()
    assert start_optimisation(core_w, max_iterations=200, restarts=1, cancel_event=cancel_ev) == ([], 0, 0)


def test_bone_meal_sustainability_checks():
    core = _make_core(4, 4, 4, cycles=3, min_net_bm=0.0, solver_type=SOLVER_KIRKWOOD)
    sol, energy, _ = start_optimisation(core, seed=1, max_iterations=60, restarts=1, solver_type=SOLVER_KIRKWOOD)
    f, bm = fast_calc_fung_dist(4, 4, CRIMSON, sol, 3, [], solver_type=SOLVER_KIRKWOOD)
    assert len(sol) == 4 and energy > 0.0 and meets_bm_requirement(core, bm, f) is True

    # 144 widely spaced dispensers repay their bone meal; zero fungi must fail safely (no ZeroDivision)
    disps = [Dispenser(r * 2, c * 2, r * 12 + c, UNCLEARED) for r in range(12) for c in range(12)]
    big = _make_core(144, 24, 24, disp_coords=disps, cycles=2, min_net_bm=0.0, solver_type=SOLVER_LIGHT)
    f_big, bm_big = fast_calc_fung_dist(24, 24, CRIMSON, disps, 2, [], solver_type=SOLVER_LIGHT)
    raw_bm = calc_crimson_grid(24, 24, disps, 2, [], solver_type=SOLVER_LIGHT)[1]
    assert f_big > 30.0 and meets_bm_requirement(big, bm_big, f_big) and _meets_bm(big, f_big, raw_bm, use_linear=True)
    assert not meets_bm_requirement(big, 0.0, 0.0) and not _meets_bm(big, 0.0, 0.0)

    # a minimum no layout can reach is never met
    tight = _make_core(4, 4, 4, cycles=3, min_net_bm=1000.0)
    assert not meets_bm_requirement(tight, bm, f) and not _meets_bm(tight, f, raw_bm, use_linear=True)
    # and with no minimum ("Off") only F > 0 counts
    assert _meets_bm(_make_core(2, 5, 5), 0.5, 1e6) and not _meets_bm(_make_core(2, 5, 5), 0.0, 1.0)

    # both linear checks agree with the independent oracle over random inputs (compost = 8 F, 100% blast chamber)
    rnd = np.random.default_rng(0)
    for min_net in (-2.0, 0.0, 1.0, 3.0):
        core = _make_core(2, 5, 5, min_net_bm=min_net)
        for fungi, bm in zip(rnd.uniform(0.1, 3.0, 200), rnd.uniform(0.5, 30.0, 200)):
            expected = _net_bm_ok(5, 5, fungi, bm, None, min_net, use_linear=True)
            assert _meets_bm(core, fungi, bm, use_linear=True) == expected
            # the SA check takes B_prod already net of composting
            b_prod = bm - FOLIAGE_COLLECTION_EFFIC * 8.0 * fungi / FOLIAGE_PER_BM
            assert meets_bm_requirement(core, b_prod, fungi) == expected


def test_sa_include_cleared_uses_cleared_dispensers():
    core = _make_core(2, 3, 3, cycles=3, solver_type=SOLVER_KIRKWOOD)
    sol, e, _ = start_optimisation(core, seed=7, max_iterations=400, restarts=1,
                                   solver_type=SOLVER_KIRKWOOD, include_cleared=True)
    assert len(sol) == 2 and e > 0.0 and any(d.cleared == CLEARED for d in sol)


def test_sa_solution_yaml_roundtrip_has_plain_ints(tmp_path):
    core = _make_core(4, 5, 5, cycles=2, solver_type=SOLVER_LIGHT)
    sol, energy, _ = start_optimisation(core, seed=11, max_iterations=100, restarts=1)
    assert len(sol) == 4 and energy > 0.0
    assert all(type(d.row) is int and type(d.col) is int for d in sol)
    core.disp_coords = sol
    path = tmp_path / "roundtrip.yaml"
    core.to_yaml(str(path))
    loaded = PlayerlessCore.from_yaml(str(path))
    assert [(d.row, d.col, d.cleared) for d in loaded.disp_coords] == [(d.row, d.col, d.cleared) for d in sol]

    # a file with a dispenser on a blocked block is refused on import
    from src.ui.playerless.layout_io import LayoutIOMixin
    loaded.blocked_blocks = [(sol[0].row, sol[0].col)]
    with pytest.raises(ValueError, match="blocked block"):
        LayoutIOMixin._apply_imported_layout(None, loaded, "test")


# ---------------------------------------------------------------------------
# 5. Alternate-placement helpers (symmetry dedupe, discovery)
# ---------------------------------------------------------------------------

def test_filter_unique_d4_layouts():
    U, C = UNCLEARED, CLEARED

    def keep(metrics, dims):
        return filter_unique_d4_layouts(metrics, Dimensions(*dims))

    # Square board: a rotated copy of the same firing order is a duplicate, a different order is not
    rot = keep([
        (1.0, 2.0, [[0, 1, U], [1, 2, U]]),
        (0.99, 2.0, [[1, 2, U], [0, 1, U]]),
        (1.0, 2.0, [[1, 4, U], [2, 3, U]]),      # 90-degree rotation of the first
        (0.98, 2.0, [[2, 3, U], [1, 4, U]]),     # 90-degree rotation of the second
    ], (5, 5))
    assert [e[2] for e in rot] == [[[0, 1, U], [1, 2, U]], [[1, 2, U], [0, 1, U]]]

    # Rotated first entry is re-aligned to the canonical board so both orders orient identically
    rot2 = keep([(1.0, 2.0, [[1, 4, U], [2, 3, U]]), (0.99, 2.0, [[1, 2, U], [0, 1, U]])], (5, 5))
    assert [e[2] for e in rot2] == [[[0, 1, U], [1, 2, U]], [[1, 2, U], [0, 1, U]]]

    # Symmetric corners: clockwise rotations collapse, the diagonal-first order stays distinct
    corners = keep([
        (1.0, 2.0, [[0, 0, U], [0, 4, U], [4, 4, U], [4, 0, U]]),
        (1.0, 2.0, [[0, 4, U], [4, 4, U], [4, 0, U], [0, 0, U]]),
        (0.99, 2.0, [[4, 4, U], [0, 0, U], [0, 4, U], [4, 0, U]]),
    ], (5, 5))
    assert len(corners) == 2

    # Cleared status is part of the identity
    assert len(keep([(1.0, 2.0, [[0, 1, C], [1, 0, U]]), (1.0, 2.0, [[1, 0, U], [0, 1, C]])], (5, 5))) == 2

    # Non-square board has only D2 symmetry: transposed coordinates are NOT a duplicate
    rect = keep([
        (1.0, 2.0, [[0, 1, U], [2, 3, U]]),
        (1.0, 2.0, [[3, 4, U], [1, 2, U]]),      # 180-degree rotation: duplicate
        (1.0, 2.0, [[0, 4, U], [2, 2, U]]),      # horizontal flip: duplicate
        (1.0, 2.0, [[1, 0, U], [3, 2, U]]),      # transpose: unique
    ], (4, 6))
    assert len(rect) == 2

    # An asymmetric layout yields 8 symmetric copies per unique entry on a square board
    core = _make_core(2, 5, 5, cycles=1, solver_type=SOLVER_KIRKWOOD)
    asym = [Dispenser(0, 1, 0, U), Dispenser(2, 0, 1, U)]
    core.disp_coords = asym
    total = calculate_fungus_distribution(core).total_des_fungi
    metrics, _, _ = collect_viable_coords(core, asym, total)
    assert len(metrics) == 8 * len(keep(metrics, (5, 5)))

    # All 24 firing orders of one layout stay distinct, repeated copies collapse
    base = [[0, 1, U], [1, 5, U], [4, 8, U], [7, 2, U]]
    many = [(1.0, 2.0, list(p)) for _ in range(20) for p in itertools.permutations(base)]
    assert len(keep(many, (9, 9))) == 24
    # a symmetry that would move a blocked block makes a different layout, so it is neither dropped nor turned
    mirrored = [(1.0, 0.0, [[3, 1, 0]]), (1.0, 0.0, [[0, 1, 0]])]
    kept = filter_unique_d4_layouts(mirrored, Dimensions(4, 6), blocked=[(1, 3)])
    assert [entry[2] for entry in kept] == [entry[2] for entry in mirrored]
    assert len(filter_unique_d4_layouts(mirrored, Dimensions(4, 6))) == 1



def test_transformations_keep_blocked_blocks_where_they_were():
    from src.optimiser.symmetry import generate_transformations

    spots = [Dispenser(0, 0, 0, UNCLEARED), Dispenser(1, 2, 1, CLEARED)]
    size = Dimensions(4, 5)
    every = generate_transformations(spots, size)
    assert len({tuple(map(tuple, t)) for t in every}) == len(every) == 4 * 2  # 4 symmetries, 2 orders
    for blocked in ([(0, 4)], [(1, 1), (2, 3)]):
        placements = generate_transformations(spots, size, blocked)
        assert all((r, c) not in blocked for t in placements for r, c, _ in t)
        assert len(placements) <= len(every) and placements[0] == [[0, 0, 0], [1, 2, 1]]
    assert len(generate_transformations(spots, size, [(1, 1), (2, 3)])) == 2 * 2  # only the half turn keeps both


@pytest.mark.parametrize("nylium", [CRIMSON, WARPED])
def test_net_bone_meal_counts_the_compost_credit(nylium):
    disps = [Dispenser(1, 1, 0, UNCLEARED), Dispenser(1, 3, 1, UNCLEARED)]
    core = _make_core(2, 4, 5, disp_coords=disps, nylium=nylium, cycles=3)
    out = calculate_fungus_distribution(core)
    assert out.bm_for_prod < calculate_distribution(core).bm_for_prod
    assert out.bm_total == pytest.approx(out.bm_for_prod + out.bm_for_grow)
    assert out.bm_for_grow == pytest.approx(AVG_BM_TO_GROW_FUNG * out.total_des_fungi)


def test_viable_coords_discovery_and_firing_prefix(tmp_path, monkeypatch):
    from src.optimiser.symmetry import _align_and_key_geom_d4
    from src.optimiser.discovery import discover_optimal_layouts

    monkeypatch.chdir(tmp_path)
    best = [Dispenser(1, 1, 0, UNCLEARED), Dispenser(1, 3, 0, UNCLEARED),
            Dispenser(3, 1, 0, UNCLEARED), Dispenser(3, 3, 0, UNCLEARED)]
    core = _make_core(4, 5, 5, disp_coords=best, cycles=4, solver_type=SOLVER_LIGHT)
    opt = calculate_fungus_distribution(core).total_des_fungi
    metrics, opt_val, worst = collect_viable_coords(core, best, opt)
    assert len(metrics) >= 1 and opt_val == pytest.approx(opt) and worst <= opt_val
    assert all(abs(f - opt) / opt <= OPTIMAL_TOL_EXACT for f, _, _ in metrics)  # only placements tying with the best
    report = output_viable_coords(core, best, opt)
    assert report == len(metrics) and report.text.startswith(f"Number of alternate placements: {len(metrics)}\n")
    assert report.text.count("Coords: ") == len(metrics)
    assert not list(tmp_path.rglob("*.txt"))  # nothing is written until the user saves it

    # Discovery on a roomy board: every returned layout ties with the optimum, and each
    # spatial geometry is reported once (not once per firing order)
    core_3 = _make_core(3, 11, 11, cycles=1, solver_type=SOLVER_KIRKWOOD)
    seed = [Dispenser(2, 2, 0, UNCLEARED), Dispenser(2, 8, 0, UNCLEARED), Dispenser(8, 2, 0, UNCLEARED)]
    core_3.disp_coords = seed
    opt_3 = calculate_fungus_distribution(core_3).total_des_fungi
    all_m, uniq = discover_optimal_layouts(core_3, seed, opt_3, time_budget_sec=0.4)
    assert len(uniq) >= 5
    assert all(abs(f - opt_3) / opt_3 <= OPTIMAL_TOL_EXACT for f, _, _ in all_m)
    geoms = [_align_and_key_geom_d4([(p[0], p[1], p[2]) for p in e[2]], 11, 11)[0] for e in uniq]
    assert len(geoms) == len(set(geoms))

    # Far-apart dispensers have no fixed firing prefix, overlapping ones do
    from src.optimiser.discovery import compute_fixed_firing_prefix

    core_11 = _make_core(3, 11, 11, cycles=1, solver_type=SOLVER_KIRKWOOD)
    assert compute_fixed_firing_prefix(core_11, [(2, 2, UNCLEARED), (2, 8, UNCLEARED), (8, 2, UNCLEARED)]) == 0
    core_5 = _make_core(4, 5, 5, cycles=1, solver_type=SOLVER_KIRKWOOD)
    assert compute_fixed_firing_prefix(
        core_5, [(1, 1, UNCLEARED), (1, 2, UNCLEARED), (2, 2, UNCLEARED), (4, 4, UNCLEARED)]) > 0


@pytest.mark.parametrize(
    "length, width, m, cycles, include_cleared",
    [(3, 3, 4, 2, False), (3, 3, 2, 3, True)],
    ids=["3x3_m4_c2", "3x3_m2_c3_cleared"],
)
def test_brute_force_matches_branch_and_bound(length, width, m, cycles, include_cleared):
    """Brute force (all pruning off) must reach the same optimum as pruned BnB."""
    core = _make_core(m, length, width, cycles=cycles, solver_type=SOLVER_KIRKWOOD)
    _, f_bnb, _ = optimise_bnb(core, include_cleared=include_cleared)
    sol, f_brute, checked = optimise_bnb(core, include_cleared=include_cleared, brute_force=True)
    assert len(sol) == m
    assert f_brute == pytest.approx(f_bnb, rel=1e-12, abs=1e-12)
    assert checked >= len(generate_canonical_subsets(length, width, m))  # layouts, so every firing order


@pytest.mark.parametrize("nylium", [CRIMSON, WARPED])
def test_foliage_collection_setting_reaches_outputs_and_annealing(nylium, monkeypatch):
    from src.core import settings
    from src.optimiser.annealing import _call_optimise_func

    disps = [Dispenser(1, 1, 0, UNCLEARED), Dispenser(2, 2, 1, UNCLEARED)]
    L = PlayerlessCore(2, disps, Dimensions(4, 4), nylium, 2, [], 120.0, 1.0, 1, False)

    def evaluate(fraction):
        monkeypatch.setattr(settings, "_foliage_collection_effic", fraction)
        out = calculate_fungus_distribution(L)
        fungi, sa_bm = _call_optimise_func(fast_calc_fung_dist, L, L.disp_coords, "light")
        return out, sa_bm

    none_out, none_sa = evaluate(0.0)
    full_out, full_sa = evaluate(1.0)
    half_out, half_sa = evaluate(0.5)
    assert none_out.bm_for_prod > half_out.bm_for_prod > full_out.bm_for_prod
    assert half_out.bm_for_prod == pytest.approx((none_out.bm_for_prod + full_out.bm_for_prod) / 2)
    assert half_sa == pytest.approx((none_sa + full_sa) / 2) and none_sa > full_sa


def test_foliage_collection_percent_is_clamped():
    from src.core import settings

    for raw, expected in [(0, 0.0), (100, 1.0), (140, 1.0), (-5, 0.0), ("junk", 0.825), (float("nan"), 0.825)]:
        assert settings._clamp_fraction_from_percent(raw) == pytest.approx(expected), raw


def test_brute_force_with_exact_model_scores_every_layout_with_exact(monkeypatch):
    """No Kirkwood pre-search: the result equals the best of all layouts under the Exact model."""
    import src.optimiser.bnb as bnb

    def _no_kirkwood(*a, **k):
        raise AssertionError("Kirkwood evaluation used by Brute Force with the Exact model")

    monkeypatch.setattr(bnb._KirkwoodGridEngine, "eval_order", _no_kirkwood)
    monkeypatch.setattr(bnb._KirkwoodGridEngine, "eval_1cycle_leaf", _no_kirkwood)
    L = _make_core(3, 3, 3, cycles=2, solver_type=SOLVER_EXACT)
    _, fungi, _ = bnb.optimise_bnb(L, brute_force=True)

    best = 0.0
    for cells in itertools.permutations(range(9), 3):
        disps = [Dispenser(c // 3, c % 3, i, UNCLEARED) for i, c in enumerate(cells)]
        grid, _bm = calc_crimson_grid(3, 3, disps, 2, [], solver_type=SOLVER_EXACT)
        best = max(best, float(np.sum(grid)) / 9.0)
    assert fungi == pytest.approx(best, abs=1e-9)


@pytest.mark.parametrize("solver, blocked", [
    (SOLVER_LIGHT, [(0, 0), (1, 2)]), (SOLVER_KIRKWOOD, [(1, 1)]), (SOLVER_EXACT, [(0, 0), (1, 2)]),
])
def test_brute_force_with_blocked_blocks_matches_an_exhaustive_search(solver, blocked):
    """No symmetry or pruning here: every free placement, firing order and cleared choice."""
    from src.optimiser.bnb import count_blocked_subsets, iter_blocked_subsets

    length, width, m, cycles = 3, 3, 2, 2
    free = [(r, c) for r in range(length) for c in range(width) if (r, c) not in blocked]
    best = 0.0
    for order in itertools.permutations(free, m):
        for flags in itertools.product((0, 1), repeat=m):
            disps = [Dispenser(r, c, i, cl) for i, ((r, c), cl) in enumerate(zip(order, flags))]
            best = max(best, _crimson_result(length, width, disps, cycles, solver, blocked,
                                             wart_occlusion=True, root_popping=True)[0])

    # default core: wart occlusion and root popping on, and the search must agree with the same options on the reference
    core = PlayerlessCore(m, [], Dimensions(length, width), CRIMSON, cycles, list(blocked),
                          120000.0, 1.0, 1, False, solver_type=solver)
    assert core.wart_occlusion and core.root_popping
    coords, value, checked = optimise_bnb(core, brute_force=True, include_cleared=True)
    assert value == pytest.approx(best, abs=1e-9)
    assert not {(d.row, d.col) for d in coords} & set(blocked)
    positions = count_blocked_subsets(length, width, m, blocked)
    assert positions == len(list(iter_blocked_subsets(length, width, m, blocked)))
    assert checked >= positions * (1 if m == 1 else 2)  # counts layouts, not just positions

    pruned, pruned_value, _ = optimise_bnb(core, include_cleared=True)  # and so does Branch-and-Bound
    assert pruned_value == pytest.approx(best, abs=1e-9)
    assert not {(d.row, d.col) for d in pruned} & set(blocked)


def test_model_options_searches_match_a_plain_enumeration_of_the_displayed_result():
    """Brute Force and Branch-and-Bound with the y+1, post-round growth and overhead options, on every Crimson
    model, equal the best displayed result (calculate_fungus_distribution, calc_net_bm) over every layout."""
    from src.model.foliage import calc_net_bm

    length, width, m, cycles = 3, 3, 2, 3
    cells = [(r, c) for r in range(length) for c in range(width)]
    cases = [({"wart_occlusion": True}, SOLVER_LIGHT), ({"root_popping": True}, SOLVER_KIRKWOOD),
             ({"post_growth_cycles": 1}, SOLVER_KIRKWOOD),
             ({"overhead_occluded_layers": 1, "min_net_bm": 0.1}, SOLVER_KIRKWOOD),
             ({"wart_occlusion": True, "root_popping": True, "post_growth_cycles": 1, "overhead_occluded_layers": 1},
              SOLVER_EXACT),
             ({"root_popping": True, "post_growth_cycles": 0}, SOLVER_LIGHT)]
    static = PlayerlessCore(m, [], Dimensions(length, width), CRIMSON, cycles, [], 120000.0, 1.0, 1, False)
    for opts, solver in cases:
        core = replace(static, solver_type=solver, **opts)
        best = {False: 0.0, True: 0.0}
        for order in itertools.permutations(cells, m):
            for flags in itertools.product((0, 1), repeat=m):
                disps = [Dispenser(r, c, i, cl) for i, ((r, c), cl) in enumerate(zip(order, flags))]
                shown = replace(core, disp_coords=disps)
                fungi = calculate_fungus_distribution(shown).total_des_fungi
                if core.min_net_bm is None or calc_net_bm(shown) >= core.min_net_bm:
                    for cleared in (True, False) if not any(flags) else (True,):
                        best[cleared] = max(best[cleared], fungi)
        assert check_bnb_feasibility(core)[0]
        for cleared in (False, True):
            assert optimise_bnb(core, brute_force=True, include_cleared=cleared)[1] == pytest.approx(best[cleared], abs=1e-9)
            assert optimise_bnb(core, include_cleared=cleared)[1] == pytest.approx(best[cleared], abs=1e-9)


def test_y1_options_act_on_every_crimson_model_with_or_without_cleared_dispensers():
    """Fungi grown between cycles (overhead growth on any block, side growth on edge cleared ones) pop roots and
    drop wart blocks at y+1 in Light, Kirkwood and Exact alike; the two correlated models agree closely
    (Monte Carlo of the game mechanics: about +17% fungi from root popping on the uncleared layout)."""
    picks = [(0, 2), (2, 2), (2, 4), (4, 1)]
    for cleared in ((), (0, 2)):
        disps = [Dispenser(r, c, i, CLEARED if i in cleared else UNCLEARED) for i, (r, c) in enumerate(picks)]
        base = PlayerlessCore(4, disps, Dimensions(5, 6), CRIMSON, 4, [], 0.0, 1.0, 1, False,
                              wart_occlusion=False, root_popping=False)
        for opts in ({"root_popping": True}, {"wart_occlusion": True}, {"root_popping": True, "wart_occlusion": True}):
            fungi = {}
            for solver in (SOLVER_LIGHT, SOLVER_KIRKWOOD, SOLVER_EXACT):
                off = calculate_fungus_distribution(replace(base, solver_type=solver)).total_des_fungi
                fungi[solver] = calculate_fungus_distribution(replace(base, solver_type=solver, **opts)).total_des_fungi
                change = fungi[solver] / off - 1.0
                assert change > 0.05 if opts.get("root_popping") else -0.05 < change < -0.001
                one_cycle = replace(base, solver_type=solver, cycles=1)
                assert calculate_fungus_distribution(replace(one_cycle, **opts)).total_des_fungi == pytest.approx(
                    calculate_fungus_distribution(one_cycle).total_des_fungi, abs=1e-12)
            assert fungi[SOLVER_EXACT] == pytest.approx(fungi[SOLVER_KIRKWOOD], rel=5e-3)


@pytest.mark.parametrize("length,width,m,cycles", [(4, 4, 3, 1), (3, 5, 2, 3)])
def test_bnb_with_exact_searches_with_exact_only(monkeypatch, length, width, m, cycles):
    import src.optimiser.bnb as bnb

    def _no_kirkwood(*_a, **_k):
        raise AssertionError("Kirkwood maths used while searching with the Exact model")

    for name in ("eval_order", "eval_1cycle_leaf", "exact_step_box", "fast_1box_tail_tight"):
        monkeypatch.setattr(bnb._KirkwoodGridEngine, name, _no_kirkwood)
    core = _make_core(m, length, width, cycles=cycles, solver_type=SOLVER_EXACT)
    assert optimise_bnb(core)[1] == pytest.approx(optimise_bnb(core, brute_force=True)[1], abs=1e-12)


def test_exact_upper_bound_never_undercuts_the_exact_model():
    """The target-decay bound, with blocked blocks and with cleared dispensers (edge ones jam), for one
    cleared choice and for every choice at once."""
    rng = np.random.default_rng(7)
    for _ in range(120):
        length, width = (int(v) for v in rng.integers(2, 6, 2))
        blocked = {int(v) for v in rng.choice(length * width, int(rng.integers(0, 3)), replace=False)}
        engine = _KirkwoodGridEngine(length, width, blocked)
        m, cycles = int(rng.integers(1, min(4, engine.n) + 1)), int(rng.integers(1, 5))
        cells = tuple(int(v) for v in rng.choice(engine.n, m, replace=False))
        grid_blocked = [(b // width, b % width) for b in blocked]
        best = {}
        for flags in itertools.product((0, 1), repeat=m if cycles > 1 else 0):
            flags = flags or (0,) * m
            disps = [Dispenser(engine.cells[c] // width, engine.cells[c] % width, i, f)
                     for i, (c, f) in enumerate(zip(cells, flags))]
            grid, _ = calc_crimson_grid(length, width, disps, cycles, grid_blocked, solver_type=SOLVER_EXACT)
            best[flags] = float(np.sum(grid * crimson_fungus_chances(length, width, disps)))
        for flags, value in best.items():
            cleared = frozenset(c for c, f in zip(cells, flags) if f)
            assert engine.decay_bound(cells, cycles, (cleared, False)) >= value - 1e-12
        assert engine.decay_bound(cells, cycles, (frozenset(), True)) >= max(best.values()) - 1e-12


@pytest.mark.parametrize("length,width,blocked", [(3, 4, []), (3, 3, [(0, 1)])])
def test_brute_force_on_warped_scores_with_warped_maths(length, width, blocked):
    """Compared with every placement, order and cleared choice, with no symmetry shortcuts."""
    m, cycles = 2, 2
    free = [(r, c) for r in range(length) for c in range(width) if (r, c) not in blocked]
    best = 0.0
    for order in itertools.permutations(free, m):
        for flags in itertools.product((0, 1), repeat=m):
            disps = [Dispenser(r, c, i, cl) for i, ((r, c), cl) in enumerate(zip(order, flags))]
            best = max(best, warped_calc_fung_dist(length, width, disps, cycles, blocked)[0])

    core = PlayerlessCore(m, [], Dimensions(length, width), WARPED, cycles, list(blocked),
                          120000.0, 1.0, 1, False, solver_type=SOLVER_LIGHT)
    coords, value, _ = optimise_bnb(core, brute_force=True, include_cleared=True)
    assert value == pytest.approx(best, abs=1e-9)
    assert warped_calc_fung_dist(length, width, coords, cycles, blocked)[0] == pytest.approx(value, abs=1e-12)


@pytest.mark.parametrize("options", [{}, {"wart_occlusion": True, "root_popping": True}], ids=["plain", "y1"])
def test_kirkwood_stays_close_to_exact_with_cleared_dispensers_over_many_cycles(options):
    """A jammed dispenser stops firing, so the blocks near it stay emptier. Treating the two as unrelated put Kirkwood
    1% too high at 5 cycles and up to 8% at 20."""
    for length, width, cells in ((5, 5, ((0, 2, 1), (4, 1, 1), (2, 2, 0))), (4, 4, ((0, 1, 1), (1, 2, 1), (3, 0, 1)))):
        disps = [Dispenser(r, c, i, cl) for i, (r, c, cl) in enumerate(cells)]
        for cycles, limit in ((3, 1e-3), (5, 1e-3), (20, 3e-3)):
            kirkwood, exact = (_crimson_result(length, width, disps, cycles, solver, **options)[0]
                               for solver in (SOLVER_KIRKWOOD, SOLVER_EXACT))
            assert kirkwood == pytest.approx(exact, rel=limit), (length, cycles)


def test_batch_scoring_matches_scoring_one_order_at_a_time():
    engine = _KirkwoodGridEngine(4, 5)
    cells = (1, 6, 8, 17)  # 1 and 17 on the edge, 6 and 8 inside
    for cycles, cleared in ((1, ()), (3, (6, 17))):
        orders, fungi, raw_bm, compost = score_all_orders(engine, cells, cycles, cleared, return_compost=True)
        assert len({tuple(order) for order in orders.tolist()}) == len(orders) == 24
        for order, *got in zip(orders.tolist(), fungi, raw_bm, compost):
            want = engine.eval_order(tuple(order), 4, cycles, cleared_cells=cleared, return_compost=True)
            assert got == pytest.approx(want, rel=1e-12)
            disps = [Dispenser(c // 5, c % 5, i, int(c in cleared)) for i, c in enumerate(order)]
            assert want == pytest.approx(_crimson_result(4, 5, disps, cycles, SOLVER_KIRKWOOD), rel=1e-12)


def test_locks_ranges_and_bone_meal_pruner_match_brute_force(monkeypatch):
    """Branch-and-Bound prunes on bone meal (Paper 02 Thm 9.1(2)), keeps locked dispensers where they are and
    searches a dispenser range, always finding exactly what exhaustive search does. Annealing never moves a
    locked dispenser and stays in the range."""
    import numpy as np
    from src.optimiser.annealing import generate_neighbour

    # bone meal pruner and locks, at caps that bind, with and without a position locked and a fully locked dispenser
    locked = [Dispenser(0, 0, 0, CLEARED, 2), Dispenser(3, 2, 1, UNCLEARED, 1)]
    for min_net, coords in ((0.5, []), (1.0, []), (1.5, []), (0.0, locked), (-1.0, locked)):
        core = _make_core(3, 4, 3, disp_coords=[d.copy() for d in coords], cycles=4, blocked=[(1, 1)],
                          min_net_bm=min_net)
        sol, value, _ = optimise_bnb(core, include_cleared=True, workers=1, use_gpu=False)
        _, expected, _ = optimise_bnb(core, include_cleared=True, brute_force=True, workers=1)
        assert value == pytest.approx(expected, abs=1e-12), (min_net, bool(coords))
        assert bool(sol) == (expected > 0)
        for pin in coords if sol else []:
            kept = [d for d in sol if (d.row, d.col) == (pin.row, pin.col)]
            assert kept and kept[0].pin == pin.pin
            if pin.pin == 2:
                assert kept[0].cleared == pin.cleared

    # one cycle without the kernel: a locked cleared dispenser's block grows by its own chance in the closed form leaf too
    monkeypatch.setenv("STEMLIGHT_NO_NATIVE", "1")
    core = _make_core(3, 4, 5, disp_coords=[Dispenser(1, 2, 0, CLEARED, 2)], solver_type="light")
    _, value, _ = optimise_bnb(core, workers=1, use_gpu=False)
    _, expected, _ = optimise_bnb(core, brute_force=True, workers=1)
    assert value == pytest.approx(expected, abs=1e-12)
    monkeypatch.delenv("STEMLIGHT_NO_NATIVE")

    # a range of 1 to 3 dispensers gives the best fixed count: more dispensers repay more bone meal here, so at 2.2
    # a single one can't meet the minimum at all, and the range is won by 3 either way
    for min_net, best_count in ((0.5, 3), (2.2, 3)):
        core = _make_core(3, 3, 4, cycles=2, blocked=[(2, 1)], min_net_bm=min_net)
        singles = [
            optimise_bnb(replace(core, num_disps=m), include_cleared=True, workers=1, use_gpu=False)[1]
            for m in (1, 2, 3)
        ]
        ranged = replace(core, min_disps=1, max_disps=3)
        sol, value, _ = optimise_bnb(ranged, include_cleared=True, workers=1, use_gpu=False)
        _, expected, _ = optimise_bnb(ranged, include_cleared=True, brute_force=True, workers=1)
        assert value == pytest.approx(max(singles), abs=1e-12)
        assert value == pytest.approx(expected, abs=1e-12)
        assert len(sol) == best_count
        assert (singles[0] == 0.0) == (min_net > 2.0)

    # annealing moves keep locked dispensers and the count range
    locked = [Dispenser(0, 0, 0, CLEARED, 2), Dispenser(2, 2, 1, UNCLEARED, 1)]
    layout = locked + [Dispenser(1, 3, 2, UNCLEARED), Dispenser(3, 1, 3, UNCLEARED)]
    rng = np.random.default_rng(3)
    for _ in range(600):
        layout = generate_neighbour(layout, Dimensions(4, 4), True, [(1, 1)], rng, (3, 6))
        assert 3 <= len(layout) <= 6 and len({(d.row, d.col) for d in layout}) == len(layout)
        by_cell = {(d.row, d.col): d for d in layout}
        assert by_cell[(0, 0)].pin == 2 and by_cell[(0, 0)].cleared == CLEARED
        assert by_cell[(2, 2)].pin == 1 and (1, 1) not in by_cell


@pytest.mark.parametrize("solver", [SOLVER_LIGHT, SOLVER_KIRKWOOD, SOLVER_EXACT])
def test_y1_bounds_weight_each_cycle_by_gamma_and_hold_with_pinned_clears(solver):
    """With finite post-round growth the y+1 bounds weight each cycle's foliage by gamma_c themselves (no scalar floor
    on top), and they hold when some dispensers are cleared for sure, some may be (pinned partial union) and the
    rest never are, over five cycles."""
    from src.model.foliage_grid import post_growth_factors

    length, width, m, cycles = 3, 4, 3, 5
    eng = (_LightGridEngine if solver == SOLVER_LIGHT else _KirkwoodGridEngine)(length, width, ())
    grid_of = {pos: (idx // width, idx % width) for pos, idx in enumerate(eng.cells)}
    rng = np.random.default_rng(8)
    placements = list(itertools.combinations(range(eng.n), m))
    for pick in rng.choice(len(placements), size=6, replace=False):
        sub = placements[int(pick)]
        wart, pop, growth = [(True, True, 0), (True, False, 1), (False, True, 3)][int(rng.integers(3))]
        fixed, free = frozenset(sub[:1]), sorted(sub[1:2])
        masks = [tuple(fixed) + tuple(c for c in free if k >> i & 1) for k in range(2) for i in range(1)]
        eng.y1_gamma = post_growth_factors(cycles, growth)
        best = max(
            fast_calc_fung_dist(length, width, CRIMSON,
                                [Dispenser(*grid_of[c], 0, CLEARED if c in cl else UNCLEARED) for c in perm],
                                cycles, [], solver_type=solver, post_growth_cycles=growth,
                                wart_occlusion=wart, root_popping=pop)[0]
            for cl in masks for perm in itertools.permutations(sub))
        clear = (fixed, frozenset(free))
        assert eng.y1_decay_bound(sub, cycles, clear, wart, pop) >= best - 1e-12, (sub, growth)
        if solver != SOLVER_EXACT:
            eng.y1_options = (wart, pop)
            assert eng.run_1box_ub(eng.fresh_box(m), list(sub), m, 0, cycles, clear) >= best - 1e-12, (sub, growth)
            eng.y1_options = None
        eng.y1_gamma = None


@pytest.mark.parametrize("solver", [SOLVER_LIGHT, SOLVER_KIRKWOOD])
def test_scoring_every_order_at_once_with_the_model_options_keeps_what_leaf_by_leaf_search_kept(monkeypatch, solver):
    """With the model options on, a set's firing orders are scored together (``score_all_orders_y1``) and only the
    best are rescored per order. Value and alternates must equal the leaf-by-leaf search (forced by capping the batch
    at one dispenser), in Branch-and-Bound and Brute Force, with cleared dispensers, a pin, a blocked block, finite
    post-round growth and an exact 3D Net BM minimum (which skips leaves under the incumbent)."""
    import src.optimiser.bnb as bnb

    base = replace(_make_core(3, 3, 4, disp_coords=[], cycles=3, blocked=[(1, 1)], solver_type=solver),
                   wart_occlusion=True, root_popping=True)
    best = optimise_bnb(base, brute_force=True)
    from src.model.foliage import calc_net_bm
    cases = [(base, False), (base, True), (replace(base, post_growth_cycles=1), True),
             (replace(base, min_net_bm=0.9 * calc_net_bm(replace(base, disp_coords=best[0]))), False),
             (replace(base, disp_coords=[Dispenser(0, 0, 0, UNCLEARED, 1)]), True)]
    for core, cleared in cases:
        for brute in (False, True):
            found = {}
            for cap in (7, 1):  # all orders at once, then one order at a time
                monkeypatch.setattr(bnb, "MAX_Y1_DISPENSERS", cap)
                monkeypatch.setattr(bnb, "NATIVE_Y1_DISPENSERS", cap)
                cands = []
                disps, value, _ = optimise_bnb(core, brute_force=brute, include_cleared=cleared, candidate_out=cands,
                                               workers=1, use_gpu=False)
                found[cap] = (value, sorted(tuple(sorted((d.row, d.col, d.cleared) for d in c)) for c in cands))
            assert found[7][0] == pytest.approx(found[1][0], abs=1e-12)
            assert found[7][1] == found[1][1]


@pytest.mark.parametrize("solver", [SOLVER_LIGHT, SOLVER_KIRKWOOD])
def test_last_cycle_row_bound_never_drops_a_row_that_reaches_the_floor(solver):
    """With a floor, ``score_sets_y1`` leaves out rows whose exact state at the start of the last cycle can't reach it
    (-inf); every other row has its normal scores, and no row at or over the floor is ever left out, with the
    options, cleared dispensers, post-round growth and a blocked block (NumPy code, the kernel doesn't skip rows)."""
    from src.model.batch_orders_y1 import score_sets_y1

    rng = np.random.default_rng(3)
    cls = _LightGridEngine if solver == SOLVER_LIGHT else _KirkwoodGridEngine
    dropped = 0
    for case in range(24):
        eng = cls(4, 4, {int(rng.integers(16))} if case % 3 == 0 else set())
        m, cycles = int(rng.integers(3, 5)), int(rng.integers(2, 5))
        wart, pop = [(True, True), (True, False), (False, True)][case % 3]
        growth = [None, 0, 2][case % 3]
        cells = rng.choice(eng.n, size=m, replace=False)[None]
        clear = (rng.random((1, m)) < 0.5) if case % 2 else None
        args = (eng, cells, cycles, clear, wart, pop, growth)
        every = score_sets_y1(*args, use_native=False)
        for floor in (np.quantile(every[0], 0.5), every[0].max(), every[0].max() + 1e-6):
            out = score_sets_y1(*args, floor=float(floor), use_native=False)
            gone = np.isneginf(out[0][0])
            dropped += int(gone.sum())
            assert not (gone & (every[0][0] >= floor - 1e-9)).any()
            assert np.allclose(out[0][0][~gone], every[0][0][~gone], atol=1e-13)
            assert np.allclose(out[1][0][~gone], every[1][0][~gone], atol=1e-13)
    assert dropped > 100  # the bound does prune


def test_trace_orders_keep_one_firing_order_per_class_of_commuting_swaps():
    """``_trace_orders`` is the smallest member of every class of firing orders that differ by swaps of neighbouring
    dispensers with disjoint windows (an order with no neighbouring inversion can still not be the smallest), the
    first slot limited to ``first``; and in Light, with every option, such swaps leave every score unchanged."""
    from src.model.batch_orders_y1 import all_orders, score_sets_y1
    from src.optimiser.bnb import _trace_orders

    rng = np.random.default_rng(7)

    def smallest(order, free, label):
        seen, todo = {order}, [order]
        while todo:
            o = todo.pop()
            for i in range(len(o) - 1):
                if free[o[i], o[i + 1]]:
                    p = o[:i] + (o[i + 1], o[i]) + o[i + 2:]
                    if p not in seen:
                        seen.add(p)
                        todo.append(p)
        return min(seen, key=lambda o: tuple(label[x] for x in o))

    eng = _LightGridEngine(6, 9)  # wide enough for windows that don't meet
    for case in range(10):
        m = int(rng.integers(3, 6))
        cells = np.sort(rng.choice(eng.n, size=m, replace=False))
        wins = eng.s_cell[cells] > 0
        depend = (wins.astype(np.float32) @ wins.T.astype(np.float32)) > 0
        label = np.argsort(np.argsort(cells))
        first = tuple(sorted(rng.choice(m, size=int(rng.integers(1, m + 1)), replace=False).tolist()))
        every = all_orders(m)
        rep = {tuple(o): smallest(tuple(o), ~depend, label) for o in every.tolist()}
        assert set(map(tuple, _trace_orders(depend, label, first).tolist())) == {
            r for r in rep.values() if r[0] in first}
        clear = rng.random((1, m)) < 0.5
        fungi, bm, compost, _ = score_sets_y1(eng, cells[None], 3, clear, True, True, 1, orders=every)
        where = {tuple(o): i for i, o in enumerate(every.tolist())}
        for o, r in rep.items():
            for out in (fungi, bm, compost):
                assert out[0, where[o]] == pytest.approx(out[0, where[r]], abs=1e-12)


def test_branch_and_bound_scoring_each_class_of_orders_once_equals_scoring_every_order(monkeypatch):
    """Light Branch-and-Bound drops the firing orders that commute with a smaller one (``TRACE_POR``), and goes one
    dispenser further than the NumPy code with the kernel; Brute Force keeps every order. All must agree (value and
    alternates), on a platform tall enough for disjoint windows, with a blocked block, cleared dispensers searched,
    post-round growth and the options."""
    import src.optimiser.bnb as bnb

    base = replace(_make_core(3, 7, 3, disp_coords=[], cycles=3, blocked=[(1, 3)], solver_type=SOLVER_LIGHT),
                   wart_occlusion=True, root_popping=True)
    for core, cleared in ((base, False), (replace(base, post_growth_cycles=1), True)):
        found = {}
        for name, brute, por in (("trace", False, True), ("all", False, False), ("brute", True, True)):
            monkeypatch.setattr(bnb, "TRACE_POR", por)
            cands = []
            _, value, _ = optimise_bnb(core, brute_force=brute, include_cleared=cleared, candidate_out=cands,
                                       workers=1, use_gpu=False)
            found[name] = (value, sorted(tuple(sorted((d.row, d.col, d.cleared) for d in c)) for c in cands))
        assert found["trace"][0] == pytest.approx(found["brute"][0], abs=1e-12)
        assert found["all"][0] == pytest.approx(found["brute"][0], abs=1e-12)
        assert found["trace"][1] == found["brute"][1] == found["all"][1]


def test_batched_light_set_bound_is_the_per_set_bound_and_dominates_every_order():
    """``batch_set_bounds`` (the root 1-box bound of many Light sets at once) is the same arithmetic as the per-set
    ``run_1box_ub``, so it equals it and never goes under the best order's exact score."""
    import random

    import src.optimiser.bnb as bnb
    from src.model.batch_orders_y1 import score_all_orders_y1
    from src.model.foliage_grid import post_growth_factors

    rng = random.Random(7)
    for length, width, blocked, m, cycles, opts, post in (
            (5, 5, (), 4, 3, (True, True), None), (4, 6, (3, 9), 3, 4, (True, False), 1),
            (6, 3, (), 5, 2, (False, True), 0), (4, 4, (), 4, 3, None, None)):
        engine = bnb._LightGridEngine(length, width, set(blocked))
        engine.y1_options = opts
        engine.y1_gamma = post_growth_factors(cycles, post) if opts is not None and post is not None else None
        sets = np.array([sorted(rng.sample(range(engine.n), m)) for _ in range(12)], dtype=np.intp)
        got = engine.batch_set_bounds(sets, cycles)
        for sub, bound in zip(sets.tolist(), got.tolist()):
            per_set = engine.run_1box_ub(engine.fresh_box(m), sub, m, 0, cycles, None)
            assert bound == pytest.approx(per_set, rel=1e-12)
            best = float(score_all_orders_y1(engine, tuple(sub), cycles, (), *(opts or (False, False)), post)[1].max())
            assert bound >= best - 1e-12


def test_light_branch_and_bound_with_batched_set_bounds_keeps_the_same_layouts(monkeypatch):
    """The batched root bound only rules out sets earlier: value and every alternate layout match the search without
    it (and Brute Force), on a platform wide enough for it to prune."""
    import src.optimiser.bnb as bnb

    core = replace(_make_core(5, 5, 3, disp_coords=[], cycles=2, solver_type=SOLVER_LIGHT),
                   wart_occlusion=True, root_popping=True, post_growth_cycles=1)
    found = {}
    for name, batched, brute in (("batched", True, False), ("plain", False, False), ("brute", False, True)):
        monkeypatch.setattr(bnb, "BATCH_SET_BOUND", batched)
        monkeypatch.setattr(bnb, "SET_BOUND_CHUNK", 64)
        cands = []
        _, value, _ = optimise_bnb(core, brute_force=brute, candidate_out=cands, workers=1, use_gpu=False)
        found[name] = (value, sorted(tuple(sorted((d.row, d.col, d.cleared) for d in c)) for c in cands))
    assert found["batched"][0] == pytest.approx(found["brute"][0], abs=1e-12)
    assert found["plain"][0] == pytest.approx(found["brute"][0], abs=1e-12)
    assert found["batched"][1] == found["plain"][1] == found["brute"][1]


@pytest.mark.parametrize("solver", [SOLVER_LIGHT, SOLVER_KIRKWOOD])
def test_branch_and_bound_without_the_model_options_equals_brute_force_with_the_kernel(solver):
    """Without the model options the kernel scores a set's orders together in Branch-and-Bound too (and the Light set
    bound prunes with it); value and alternates must equal Brute Force's, uncleared and with cleared choices searched,
    with a blocked block."""
    base = _make_core(4, 4, 4, disp_coords=[], cycles=3, blocked=[(1, 2)], solver_type=solver)
    for core, cleared in ((base, False), (base, True), (replace(base, num_disps=3, cycles=2), True)):
        found = {}
        for brute in (False, True):
            cands = []
            _, value, _ = optimise_bnb(core, brute_force=brute, include_cleared=cleared, candidate_out=cands,
                                       workers=1, use_gpu=False)
            found[brute] = (value, sorted(tuple(sorted((d.row, d.col, d.cleared) for d in c)) for c in cands))
        assert found[False][0] == pytest.approx(found[True][0], abs=1e-12)
        assert found[False][1] == found[True][1]


@pytest.mark.parametrize("options", [(True, True), (False, False)], ids=["wart_root", "no_options"])
def test_kirkwood_branch_and_bound_with_the_native_set_bound_equals_brute_force(monkeypatch, options):
    """Pairs + Kirkwood Branch-and-Bound drops sets with the native set bound (forced on for every set here); its value
    and alternates equal Brute Force's, which prunes nothing."""
    import src.optimiser.bnb as bnb
    from src.model import native

    if not native.available():
        pytest.skip("native kernel not built")
    monkeypatch.setattr(bnb._BoundGate, "worth", lambda self, scoring: True)
    core = replace(_make_core(4, 4, 4, disp_coords=[], cycles=3, solver_type=SOLVER_KIRKWOOD),
                   wart_occlusion=options[0], root_popping=options[1])
    found = {}
    for brute in (False, True):
        cands = []
        _, value, _ = optimise_bnb(core, brute_force=brute, candidate_out=cands, workers=1, use_gpu=False)
        found[brute] = (value, sorted(tuple(sorted((d.row, d.col, d.cleared) for d in c)) for c in cands))
    assert found[False][0] == pytest.approx(found[True][0], abs=1e-12)
    assert found[False][1] == found[True][1]
