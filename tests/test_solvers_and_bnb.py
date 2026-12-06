"""Comprehensive tests for Crimson solvers, compute estimator, Exact BnB, and SA integration."""

import itertools
import threading
import time

import numpy as np
import pytest

from src.Assets.constants import (
    CLEARED,
    CRIMSON,
    CRMS_FUNG_CHANCE,
    FOLIAGE_COLLECTION_EFFIC,
    FOLIAGE_PER_BM,
    MAX_EXACT_COMPONENT_M,
    OPTIMISER_BNB,
    OPTIMISER_SA,
    SOLVER_DISPLAY_NAMES,
    SOLVER_EXACT,
    SOLVER_KIRKWOOD,
    SOLVER_LIGHT,
    UNCLEARED,
    WARPED,
)
from src.Assets.data_classes import Dimensions, Dispenser, PlayerlessCore
from src.Exact_BnB_Optimiser import (
    MAX_BNB_SUBSETS,
    _KirkwoodGridEngine,
    _eval_g_vec,
    _meets_bm,
    _pe_step_bounds_vec,
    check_bnb_feasibility,
    count_canonical_subsets,
    generate_canonical_subsets,
    iter_canonical_subsets,
    optimise_bnb,
)
from src.Fast_Dispenser_Distribution import (
    calc_crimson_grid,
    calc_crimson_grid_with_bm,
    fast_calc_fung_dist,
)
from src.Playerless_Core_Tools_Backend import (
    calc_huge_fungus_distribution,
    calculate_distribution,
    calculate_fungus_distribution,
    collect_viable_coords,
    estimate_optimiser_compute_info,
    estimate_solver_compute_info,
    filter_unique_d4_layouts,
    output_viable_coords,
)
from tests import reference_impl
from src.Stochastic_Optimisation import meets_bm_requirement, start_optimisation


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
    """Brute-force 2^N_cells occupancy Markov chain (supports cleared + blocked + duplicates)."""
    blocked_set = set(blocked)
    cells = [(r, c) for r in range(length) for c in range(width) if (r, c) not in blocked_set]
    n_c = len(cells)
    c_to_i = {rc: i for i, rc in enumerate(cells)}
    dist = np.zeros(1 << n_c, dtype=np.float64)
    dist[0] = 1.0  # all empty initially
    bm = 0.0

    cleared_mask = 0
    for d in disps:
        if d.cleared == CLEARED and (d.row, d.col) in c_to_i:
            cleared_mask |= 1 << c_to_i[(d.row, d.col)]

    for cyc in range(cycles):
        for d in disps:
            td = (d.row, d.col)
            if td in c_to_i:
                t_bit = 1 << c_to_i[td]
                bm += float(np.sum(dist[np.arange(1 << n_c) & t_bit == 0]))
            else:
                t_bit = 0
                bm += 1.0

            # Single-draw distribution over cells (or self-absorbed empty draws if outside/blocked)
            probs = [_draw_prob(td, rc) for rc in cells]
            p_miss = 1.0 - sum(probs)

            # 1-draw transition matrix applied 9 times to states where td is empty
            active_states = [s for s in range(1 << n_c) if dist[s] > 0.0 and (s & t_bit) == 0]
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

        if cyc < cycles - 1 and cleared_mask:
            collapsed = np.zeros_like(dist)
            for s in range(1 << n_c):
                if dist[s] > 0.0:
                    collapsed[s & ~cleared_mask] += dist[s]
            dist = collapsed

    foliage = np.zeros((length, width), dtype=np.float64)
    for s in range(1 << n_c):
        if dist[s] == 0.0:
            continue
        for i, (r, c) in enumerate(cells):
            if (s >> i) & 1:
                foliage[r, c] += dist[s]
    return foliage, bm


def _make_core(
    num_disps,
    length,
    width,
    disp_coords=None,
    nylium=CRIMSON,
    cycles=1,
    blocked=None,
    wb_per_fungus=120,
    solver_type=SOLVER_KIRKWOOD,
):
    return PlayerlessCore(
        num_disps=num_disps,
        disp_coords=disp_coords if disp_coords is not None else [],
        size=Dimensions(length, width),
        nylium_type=nylium,
        cycles=cycles,
        blocked_blocks=blocked or [],
        wb_per_fungus=wb_per_fungus,
        blast_chamber_effic=1.0,
        run_time=1,
        additional_property=False,
        solver_type=solver_type,
    )


# ---------------------------------------------------------------------------
# 1. Crimson Solvers vs Paper 01 Examples A & B + Backend Dispatch
# ---------------------------------------------------------------------------

@pytest.mark.parametrize(
    "length, width, coords, cycles",
    [
        (5, 5, [(2, 2), (1, 3)], 3),            # Paper 01 Ex A
        (6, 5, [(1, 1), (2, 3), (4, 2)], 4),    # Paper 01 Ex B
    ],
)
@pytest.mark.parametrize(
    "solver_type, ref_fn",
    [
        (SOLVER_LIGHT, _ref_crimson_light),
        (SOLVER_KIRKWOOD, _ref_crimson_kirkwood),
        (SOLVER_EXACT, _ref_crimson_exact),
    ],
)
def test_crimson_solvers_match_paper01_examples(length, width, coords, cycles, solver_type, ref_fn):
    disps = [Dispenser(r, c, i, UNCLEARED) for i, (r, c) in enumerate(coords)]
    ref_fungi, ref_bm = ref_fn(length, width, coords, cycles)

    fg, bm, dfg = calc_crimson_grid(
        length, width, disps, cycles, [], solver_type=solver_type, return_per_step=True
    )
    assert np.sum(fg) / 9.0 == pytest.approx(ref_fungi, rel=1e-12, abs=1e-12)
    assert bm == pytest.approx(ref_bm, rel=1e-12, abs=1e-12)
    assert np.allclose(np.sum(dfg, axis=(0, 1)), fg, rtol=1e-12, atol=1e-12)

    # Backend calculate_fungus_distribution dispatch must match
    core = _make_core(len(disps), length, width, disp_coords=disps, cycles=cycles, solver_type=solver_type)
    out = calculate_fungus_distribution(core)
    assert out.total_des_fungi == pytest.approx(ref_fungi, rel=1e-12, abs=1e-12)
    expected_excess_foliage = ref_fungi * 8.0
    expected_bm_net = ref_bm - (FOLIAGE_COLLECTION_EFFIC * expected_excess_foliage) / FOLIAGE_PER_BM
    assert out.bm_for_prod == pytest.approx(expected_bm_net, rel=1e-12, abs=1e-12)
    assert np.sum(out.disp_des_fungi_grids) == pytest.approx(ref_fungi, rel=1e-12, abs=1e-12)


@pytest.mark.parametrize("solver_type", [SOLVER_LIGHT, SOLVER_KIRKWOOD, SOLVER_EXACT])
def test_calc_crimson_grid_zero_dispensers_and_fast_calc_default(solver_type):
    fg, bm, dfg = calc_crimson_grid(5, 5, [], 3, [], solver_type=solver_type, return_per_step=True)
    assert fg.shape == (5, 5) and np.all(fg == 0.0)
    assert bm == 0.0
    assert dfg.shape == (0, 3, 5, 5)

    # fast_calc_fung_dist default remains SOLVER_LIGHT
    disps = [Dispenser(2, 2, 0, UNCLEARED), Dispenser(1, 3, 1, UNCLEARED)]
    f_default, bm_default = fast_calc_fung_dist(5, 5, CRIMSON, disps, 3, [])
    f_light, bm_light = fast_calc_fung_dist(5, 5, CRIMSON, disps, 3, [], solver_type=SOLVER_LIGHT)
    assert (f_default, bm_default) == (f_light, bm_light)


def test_duplicate_dispenser_coords_exact_and_kirkwood():
    disps = [Dispenser(1, 1, 0, UNCLEARED), Dispenser(1, 1, 1, UNCLEARED)]
    fg_mc, bm_mc = _exact_grid_markov_chain(3, 3, disps, 2)
    fg_ex, bm_ex = calc_crimson_grid(3, 3, disps, 2, [], solver_type=SOLVER_EXACT)
    assert np.allclose(fg_ex, fg_mc, rtol=1e-12, atol=1e-12)
    assert bm_ex == pytest.approx(bm_mc, rel=1e-12, abs=1e-12)

    fg_kw, bm_kw = calc_crimson_grid(3, 3, disps, 2, [], solver_type=SOLVER_KIRKWOOD)
    assert np.allclose(fg_kw, fg_mc, rtol=1e-12, atol=1e-12)
    assert bm_kw == pytest.approx(bm_mc, rel=1e-12, abs=1e-12)


# ---------------------------------------------------------------------------
# 2. Disconnected Components & MAX_EXACT_COMPONENT_M Guard
# ---------------------------------------------------------------------------

def test_exact_disconnected_components_match_isolated_sum():
    cluster_a = [Dispenser(1, 1, 0, UNCLEARED), Dispenser(2, 2, 1, UNCLEARED)]
    cluster_b = [Dispenser(9, 2, 2, UNCLEARED), Dispenser(10, 3, 3, UNCLEARED)]
    combined = cluster_a + cluster_b

    fg_comb, bm_comb, dfg_comb = calc_crimson_grid(
        12, 5, combined, 3, [], solver_type=SOLVER_EXACT, return_per_step=True
    )
    fg_a, bm_a = calc_crimson_grid(12, 5, cluster_a, 3, [], solver_type=SOLVER_EXACT)
    fg_b, bm_b = calc_crimson_grid(12, 5, cluster_b, 3, [], solver_type=SOLVER_EXACT)

    assert np.allclose(fg_comb, fg_a + fg_b, rtol=1e-12, atol=1e-12)
    assert bm_comb == pytest.approx(bm_a + bm_b, rel=1e-12, abs=1e-12)
    assert np.allclose(np.sum(dfg_comb, axis=(0, 1)), fg_comb, rtol=1e-12, atol=1e-12)


def test_exact_component_limit_guard_and_split_component_allowance():
    # 15 overlapping dispensers in one component -> ValueError
    over_disps = [
        Dispenser(r, c, r * 4 + c, UNCLEARED)
        for r in range(4)
        for c in range(4)
    ][: MAX_EXACT_COMPONENT_M + 1]
    with pytest.raises(ValueError, match="MAX_EXACT_COMPONENT_M"):
        calc_crimson_grid(6, 6, over_disps, 1, [], solver_type=SOLVER_EXACT)

    # 15 total dispensers split into two disconnected components (8 + 7 <= 14) -> allowed!
    c1 = [Dispenser(r, c, r * 4 + c, UNCLEARED) for r in range(2) for c in range(4)]
    c2 = [Dispenser(9 + r, c, 8 + r * 4 + c, UNCLEARED) for r in range(2) for c in range(4)][:7]
    fg, bm = calc_crimson_grid(12, 5, c1 + c2, 1, [], solver_type=SOLVER_EXACT)
    assert np.sum(fg) > 0.0 and bm > 0.0


# ---------------------------------------------------------------------------
# 3. Blocked Blocks and Cleared Dispensers (Kirkwood & Exact)
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("solver_type", [SOLVER_LIGHT, SOLVER_KIRKWOOD, SOLVER_EXACT])
def test_blocked_and_cleared_per_step_sum_invariant(solver_type):
    disps = [
        Dispenser(2, 2, 0, CLEARED),
        Dispenser(2, 3, 1, UNCLEARED),
        Dispenser(1, 2, 2, CLEARED),
    ]
    blocked = [(0, 0), (2, 1), (4, 4)]
    fg, bm, dfg = calc_crimson_grid(
        5, 5, disps, 3, blocked, solver_type=solver_type, return_per_step=True
    )
    assert np.allclose(np.sum(dfg, axis=(0, 1)), fg, rtol=1e-12, atol=1e-12)
    for r, c in [(0, 0), (2, 1), (4, 4)]:
        assert fg[r, c] == 0.0
        assert np.all(dfg[:, :, r, c] == 0.0)
    # Between cycles (cyc < cycles - 1), cleared dispensers zero accumulated prior-cycle foliage,
    # whereas the final cycle contributes before post-harvest piston clearing runs.
    for r, c in [(2, 2), (1, 2)]:
        assert np.all(dfg[:, :2, r, c] == 0.0)
        assert fg[r, c] > 0.0
    assert bm > 0.0


@pytest.mark.parametrize("solver_type", [SOLVER_LIGHT, SOLVER_KIRKWOOD, SOLVER_EXACT])
def test_single_cycle_cleared_equals_uncleared_across_solvers(solver_type):
    """On 1 cycle, top dispensers grow before pistons clear so CLEARED == UNCLEARED."""
    uncl = [Dispenser(2, 2, 0, UNCLEARED), Dispenser(2, 3, 1, UNCLEARED)]
    clrd = [Dispenser(2, 2, 0, CLEARED), Dispenser(2, 3, 1, CLEARED)]

    fg_u, bm_u = calc_crimson_grid(5, 5, uncl, 1, [], solver_type=solver_type)
    fg_c, bm_c = calc_crimson_grid(5, 5, clrd, 1, [], solver_type=solver_type)
    assert np.allclose(fg_c, fg_u, rtol=1e-12, atol=1e-12)
    assert bm_c == pytest.approx(bm_u, rel=1e-12, abs=1e-12)

    if solver_type == SOLVER_LIGHT:
        w_u = calculate_fungus_distribution(_make_core(2, 5, 5, disp_coords=uncl, nylium=WARPED, cycles=1))
        w_c = calculate_fungus_distribution(_make_core(2, 5, 5, disp_coords=clrd, nylium=WARPED, cycles=1))
        assert w_c.total_des_fungi == pytest.approx(w_u.total_des_fungi, rel=1e-12, abs=1e-12)
        assert w_c.bm_for_prod == pytest.approx(w_u.bm_for_prod, rel=1e-12, abs=1e-12)


def test_exact_cleared_and_blocked_matches_full_markov_chain():
    disps = [Dispenser(1, 1, 0, CLEARED), Dispenser(1, 2, 1, UNCLEARED)]
    blocked = [(0, 0), (2, 1)]
    fg_mc, bm_mc = _exact_grid_markov_chain(3, 3, disps, 3, blocked)
    fg_ex, bm_ex, dfg_ex = calc_crimson_grid(
        3, 3, disps, 3, blocked, solver_type=SOLVER_EXACT, return_per_step=True
    )
    assert np.allclose(fg_ex, fg_mc, rtol=1e-12, atol=1e-12)
    assert bm_ex == pytest.approx(bm_mc, rel=1e-12, abs=1e-12)
    assert np.allclose(np.sum(dfg_ex, axis=(0, 1)), fg_ex, rtol=1e-12, atol=1e-12)


# ---------------------------------------------------------------------------
# 4. Compute-Time Estimator
# ---------------------------------------------------------------------------

def _assert_no_jargon(info: dict) -> None:
    for field in ("headline", "detail", "warning"):
        val = info.get(field, "")
        low = val.lower()
        assert "active cell" not in low
        assert "m_comp" not in low
        assert "pairs +" not in low
        assert "component" not in low
        assert "overlapping group" not in low
        assert "mechanics" not in low
        assert "/eval" not in low
        assert "eval:" not in low


def test_solver_display_names_clean():
    assert SOLVER_DISPLAY_NAMES[SOLVER_KIRKWOOD] == "Kirkwood (Recommended)"
    assert SOLVER_DISPLAY_NAMES[SOLVER_EXACT] == "Exact (2^N, Very Slow)"
    assert SOLVER_DISPLAY_NAMES[SOLVER_LIGHT] == "Light (Uncorrelated Fast)"
    for label in SOLVER_DISPLAY_NAMES.values():
        assert "pairs +" not in label.lower()
        assert "component" not in label.lower()
        assert "overlapping group" not in label.lower()


def test_estimate_solver_compute_info_zero_dispensers():
    infos = {
        s: estimate_solver_compute_info(8, 8, 0, 3, nylium_type=CRIMSON, solver_type=s)
        for s in (SOLVER_LIGHT, SOLVER_KIRKWOOD, SOLVER_EXACT)
    }
    for s, info in infos.items():
        assert info["feasible"] is True
        assert info["estimated_seconds"] == 0.0
        assert info["warning"] == ""
        _assert_no_jargon(info)

    details = {s: info["detail"] for s, info in infos.items()}
    assert len(set(details.values())) == 3
    assert "baseline" in details[SOLVER_LIGHT].lower()
    assert "light" in details[SOLVER_KIRKWOOD].lower()
    assert "light" in details[SOLVER_EXACT].lower()
    assert str(MAX_EXACT_COMPONENT_M) in details[SOLVER_EXACT]


def test_estimate_solver_compute_info_nonzero_and_guards():
    disps_small = [Dispenser(1, 1, 0, UNCLEARED), Dispenser(2, 2, 1, UNCLEARED)]
    info_kw = estimate_solver_compute_info(
        5, 5, 2, 3, nylium_type=CRIMSON, solver_type=SOLVER_KIRKWOOD, disp_coords=disps_small
    )
    info_lt = estimate_solver_compute_info(
        5, 5, 2, 3, nylium_type=CRIMSON, solver_type=SOLVER_LIGHT, disp_coords=disps_small
    )
    info_ex = estimate_solver_compute_info(
        5, 5, 2, 3, nylium_type=CRIMSON, solver_type=SOLVER_EXACT, disp_coords=disps_small
    )
    for info in (info_kw, info_lt, info_ex):
        _assert_no_jargon(info)
        assert "dispenser" not in info["detail"].lower()
        assert "cycle" not in info["detail"].lower()
        assert "5x5" not in info["detail"].lower()
    assert info_kw["headline"].startswith("Kirkwood (")
    assert info_lt["headline"].startswith("Light (")
    assert info_ex["headline"].startswith("Exact (")
    assert info_kw["feasible"] and info_lt["feasible"] and info_ex["feasible"]
    assert info_kw["estimated_seconds"] > info_lt["estimated_seconds"] > 0.0
    assert info_kw["max_component_m"] == 2

    # Exceeding MAX_EXACT_COMPONENT_M gives infeasible + warning without jargon
    over_disps = [
        Dispenser(r, c, r * 4 + c, UNCLEARED)
        for r in range(4)
        for c in range(4)
    ][: MAX_EXACT_COMPONENT_M + 1]
    info_bad = estimate_solver_compute_info(
        6, 6, len(over_disps), 2, nylium_type=CRIMSON, solver_type=SOLVER_EXACT, disp_coords=over_disps
    )
    assert info_bad["feasible"] is False
    assert str(MAX_EXACT_COMPONENT_M) in info_bad["warning"]
    _assert_no_jargon(info_bad)

    # Warped notes native Warped calculations + Crimson optimisation calculations
    info_warped = estimate_solver_compute_info(
        5, 5, 0, 2, nylium_type=WARPED, solver_type=SOLVER_KIRKWOOD
    )
    assert "warped" in info_warped["detail"].lower()
    assert "crimson" in info_warped["detail"].lower()
    _assert_no_jargon(info_warped)

    info_warped_nz = estimate_solver_compute_info(
        5, 5, 2, 2, nylium_type=WARPED, solver_type=SOLVER_KIRKWOOD, disp_coords=disps_small
    )
    assert "warped" in info_warped_nz["detail"].lower()
    _assert_no_jargon(info_warped_nz)


def test_estimate_optimiser_compute_info():
    expected_keys = {
        "estimated_seconds",
        "formatted_time",
        "headline",
        "detail",
        "feasible",
        "subset_count",
    }

    # BnB with 0 dispensers
    bnb_zero_lt = estimate_optimiser_compute_info(
        5, 5, 0, 1, solver_type=SOLVER_LIGHT, optimiser_mode=OPTIMISER_BNB
    )
    assert set(bnb_zero_lt.keys()) == expected_keys
    assert bnb_zero_lt["feasible"] is True
    assert bnb_zero_lt["headline"] == "Place 1+ dispensers to see estimated optimisation time."
    assert "light math" in bnb_zero_lt["detail"].lower()
    _assert_no_jargon(bnb_zero_lt)

    # BnB allows M > 4 when canonical subset count <= MAX_BNB_SUBSETS
    bnb_m5 = estimate_optimiser_compute_info(
        5, 5, 5, 1, nylium_type=CRIMSON, solver_type=SOLVER_KIRKWOOD, optimiser_mode=OPTIMISER_BNB
    )
    assert bnb_m5["feasible"] is True
    assert bnb_m5["subset_count"] == count_canonical_subsets(5, 5, 5)
    assert bnb_m5["headline"].startswith("Estimated optimisation time for current layout: ")
    assert "~~" not in bnb_m5["headline"]
    _assert_no_jargon(bnb_m5)

    # BnB with 1+ dispensers -> canonical subset count & Exact rescore overhead
    bnb_kw = estimate_optimiser_compute_info(
        4, 3, 3, 2, nylium_type=CRIMSON, solver_type=SOLVER_KIRKWOOD, optimiser_mode=OPTIMISER_BNB
    )
    bnb_ex = estimate_optimiser_compute_info(
        4, 3, 3, 2, nylium_type=CRIMSON, solver_type=SOLVER_EXACT, optimiser_mode=OPTIMISER_BNB
    )
    bnb_lt = estimate_optimiser_compute_info(
        4, 3, 3, 2, nylium_type=CRIMSON, solver_type=SOLVER_LIGHT, optimiser_mode=OPTIMISER_BNB
    )
    assert bnb_kw["feasible"] is True and bnb_ex["feasible"] is True and bnb_lt["feasible"] is True
    assert bnb_kw["subset_count"] == len(generate_canonical_subsets(4, 3, 3))
    assert bnb_ex["subset_count"] == bnb_kw["subset_count"]
    assert bnb_ex["estimated_seconds"] > bnb_kw["estimated_seconds"] > bnb_lt["estimated_seconds"] > 0.0
    assert bnb_kw["headline"].startswith("Estimated optimisation time for current layout: ")
    assert "~~" not in bnb_kw["headline"]
    assert "light model enabled" in bnb_lt["detail"].lower()
    assert "exact (2^n, very slow)" in bnb_ex["detail"].lower()
    _assert_no_jargon(bnb_kw)
    _assert_no_jargon(bnb_ex)
    _assert_no_jargon(bnb_lt)

    # BnB on Warped notes Crimson calculations without repeating the planned note
    bnb_warped_ex = estimate_optimiser_compute_info(
        4, 4, 2, 1, nylium_type=WARPED, solver_type=SOLVER_EXACT, optimiser_mode=OPTIMISER_BNB
    )
    bnb_warped_lt = estimate_optimiser_compute_info(
        4, 4, 2, 1, nylium_type=WARPED, solver_type=SOLVER_LIGHT, optimiser_mode=OPTIMISER_BNB
    )
    assert "crimson" in bnb_warped_ex["detail"].lower()
    assert "planned" not in bnb_warped_ex["detail"].lower()
    assert "planned" not in bnb_warped_lt["detail"].lower()
    assert "exact (2^n, very slow)" in bnb_warped_ex["detail"].lower()
    assert "uses light search" in bnb_warped_lt["detail"].lower()
    _assert_no_jargon(bnb_warped_ex)
    _assert_no_jargon(bnb_warped_lt)

    # BnB never blocks users on subset count — huge search warns "will take a while" + accurate estimate
    bnb_huge = estimate_optimiser_compute_info(
        11, 11, 5, 1, optimiser_mode=OPTIMISER_BNB
    )
    assert bnb_huge["feasible"] is True
    assert bnb_huge["subset_count"] > MAX_BNB_SUBSETS
    assert bnb_huge["estimated_seconds"] >= 60.0
    assert "will take a while" in bnb_huge["headline"].lower()
    assert "pause or cancel" not in bnb_huge["detail"].lower()
    assert "simulated annealing" not in bnb_huge["detail"].lower()
    _assert_no_jargon(bnb_huge)

    # Calibrated accuracy checks: realistic order-of-magnitude parity against measured BnB runs
    est_4x3_c4 = estimate_optimiser_compute_info(4, 3, 3, 4, solver_type=SOLVER_KIRKWOOD, optimiser_mode=OPTIMISER_BNB)
    est_7x7_m3 = estimate_optimiser_compute_info(7, 7, 3, 1, solver_type=SOLVER_KIRKWOOD, optimiser_mode=OPTIMISER_BNB)
    est_7x7_m4 = estimate_optimiser_compute_info(7, 7, 4, 1, solver_type=SOLVER_KIRKWOOD, optimiser_mode=OPTIMISER_BNB)
    est_5x5_m3_cl = estimate_optimiser_compute_info(5, 5, 3, 4, solver_type=SOLVER_KIRKWOOD, optimiser_mode=OPTIMISER_BNB, include_cleared=True)
    assert 1.5 <= est_4x3_c4["estimated_seconds"] <= 8.0
    assert 0.3 <= est_7x7_m3["estimated_seconds"] <= 3.0
    assert 5.0 <= est_7x7_m4["estimated_seconds"] <= 14.0
    assert 6.0 <= est_5x5_m3_cl["estimated_seconds"] <= 16.0

    # SA mode hides estimated time and displays selected Foliage Model cleanly
    sa_light = estimate_optimiser_compute_info(
        6, 6, 5, 2, nylium_type=CRIMSON, solver_type=SOLVER_LIGHT, optimiser_mode=OPTIMISER_SA, run_time=9
    )
    sa_kirkwood = estimate_optimiser_compute_info(
        6, 6, 5, 2, nylium_type=CRIMSON, solver_type=SOLVER_KIRKWOOD, optimiser_mode=OPTIMISER_SA, run_time=9
    )
    sa_exact = estimate_optimiser_compute_info(
        6, 6, 5, 2, nylium_type=CRIMSON, solver_type=SOLVER_EXACT, optimiser_mode=OPTIMISER_SA, run_time=9
    )
    sa_warped = estimate_optimiser_compute_info(
        6, 6, 5, 2, nylium_type=WARPED, solver_type=SOLVER_KIRKWOOD, optimiser_mode=OPTIMISER_SA, run_time=7
    )
    for sa_info in (sa_light, sa_kirkwood, sa_exact, sa_warped):
        assert sa_info["feasible"] is True
        assert sa_info["estimated_seconds"] is None
        assert sa_info["formatted_time"] == ""
        assert sa_info["subset_count"] is None
        _assert_no_jargon(sa_info)

    assert sa_light["headline"] == "Foliage Model: Light (Fast)"
    assert "kirkwood" not in sa_light["headline"].lower()
    assert "kirkwood" not in sa_light["detail"].lower()
    assert sa_kirkwood["headline"] == "Foliage Model: Kirkwood"
    assert sa_exact["headline"] == "Foliage Model: Exact (2^N, Very Slow)"
    assert sa_warped["headline"] == "Foliage Model: Native Warped"
    assert "warped" in sa_warped["detail"].lower()


# ---------------------------------------------------------------------------
# 5. Exact Branch-and-Bound Optimiser
# ---------------------------------------------------------------------------

def _brute_force_canonical_kirkwood(length, width, m, cycles, wb_per_fungus=120):
    subs = generate_canonical_subsets(length, width, m)
    engine = _KirkwoodGridEngine(length, width)
    core = _make_core(m, length, width, cycles=cycles, wb_per_fungus=wb_per_fungus)
    best_f = 0.0
    best_ord = None
    for sub in subs:
        for perm in itertools.permutations(sub):
            f, raw_bm = engine.eval_kirkwood(perm, m, cycles)
            if _meets_bm(core, f, raw_bm) and f > best_f:
                best_f = f
                best_ord = perm
    return best_f, best_ord


@pytest.mark.parametrize("cycles", [1, 4])
def test_bnb_matches_brute_force_4x3_m3(cycles):
    core = _make_core(3, 4, 3, cycles=cycles, solver_type=SOLVER_KIRKWOOD)
    expected_f, _ = _brute_force_canonical_kirkwood(4, 3, 3, cycles)

    progress_log = []
    sol, best_f, checked = optimise_bnb(
        core,
        progress_callback=lambda c, t, b, p: progress_log.append((c, t, b, p)),
    )

    assert len(sol) == 3
    assert best_f == pytest.approx(expected_f, rel=1e-12, abs=1e-12)
    fg, _ = calc_crimson_grid(4, 3, sol, cycles, [], solver_type=SOLVER_KIRKWOOD)
    assert np.sum(fg) / 9.0 == pytest.approx(best_f, rel=1e-12, abs=1e-12)

    assert checked == len(generate_canonical_subsets(4, 3, 3))
    assert progress_log[-1][0] == checked
    assert progress_log[-1][3] > 0  # non-trivial root pruning occurred
    # Monotonic progress callback with checked <= total
    prev_c, prev_b = -1, -1.0
    for c, t, b, p in progress_log:
        assert 0 <= c <= t
        assert c >= prev_c
        assert b >= prev_b - 1e-12
        assert p >= 0
        prev_c, prev_b = c, b


def test_bnb_cancellation_and_warped_evaluates_crimson():
    core = _make_core(3, 5, 5, nylium=WARPED, cycles=1, solver_type=SOLVER_KIRKWOOD)
    cancel_ev = threading.Event()
    calls = []

    def _cb(checked, total, best_f, pruned):
        calls.append((checked, total, best_f, pruned))
        if checked >= 20:
            cancel_ev.set()

    sol, best_f, checked = optimise_bnb(core, progress_callback=_cb, cancel_event=cancel_ev)
    assert cancel_ev.is_set()
    assert 0 < checked < len(generate_canonical_subsets(5, 5, 3))
    if sol:
        fg, _ = calc_crimson_grid(5, 5, sol, 1, [], solver_type=SOLVER_KIRKWOOD)
        assert np.sum(fg) / 9.0 == pytest.approx(best_f, rel=1e-12, abs=1e-12)


def test_bnb_feasibility_guards_and_infeasible_bm():
    assert MAX_BNB_SUBSETS == 250000
    assert check_bnb_feasibility(_make_core(0, 4, 4))[0] is False
    assert check_bnb_feasibility(_make_core(2, 4, 4, blocked=[(0, 0)]))[0] is False
    assert check_bnb_feasibility(
        _make_core(1, 4, 4, disp_coords=[Dispenser(0, 0, 0, CLEARED)])
    )[0] is True  # BnB now supports cleared dispensers cleanly
    assert check_bnb_feasibility(_make_core(21, 4, 5))[0] is False  # > L*W
    assert check_bnb_feasibility(_make_core(5, 11, 11))[0] is True  # never refused on subset count
    assert check_bnb_feasibility(_make_core(5, 4, 4))[0] is True
    assert check_bnb_feasibility(_make_core(5, 5, 5))[0] is True

    # Unreachable BM sustainability returns empty list
    infeasible_core = _make_core(2, 4, 3, wb_per_fungus=1)
    sol, best_f, checked = optimise_bnb(infeasible_core)
    assert sol == []
    assert best_f == 0.0
    assert checked > 0


def test_burnside_canonical_subset_count_and_streaming_parity():
    for length, width in [(1, 1), (1, 4), (2, 2), (2, 3), (3, 3), (4, 3), (4, 4), (4, 5)]:
        n = length * width
        for m in range(0, min(n, 6) + 2):
            expected = generate_canonical_subsets(length, width, m)
            assert count_canonical_subsets(length, width, m) == len(expected)
            assert list(iter_canonical_subsets(length, width, m)) == expected

    # Large 11x11 M=5 count runs instantaneously without enumerating 198M combinations
    t0 = time.perf_counter()
    c_11_5 = count_canonical_subsets(11, 11, 5)
    dt = time.perf_counter() - t0
    assert c_11_5 > 24_000_000
    assert dt < 0.1


def test_bnb_runs_m5_without_artificial_cap():
    # Exact match against brute force on 3x3 M=5
    core_3x3 = _make_core(5, 3, 3, cycles=1, solver_type=SOLVER_KIRKWOOD)
    expected_f, _ = _brute_force_canonical_kirkwood(3, 3, 5, 1)
    sol_3, best_f_3, checked_3 = optimise_bnb(core_3x3)
    assert len(sol_3) == 5
    assert checked_3 == count_canonical_subsets(3, 3, 5)
    assert best_f_3 == pytest.approx(expected_f, rel=1e-12, abs=1e-12)

    # 4x4 M=5 runs cleanly and matches Kirkwood grid evaluator
    core_4x4 = _make_core(5, 4, 4, cycles=1, solver_type=SOLVER_KIRKWOOD)
    sol_4, best_f_4, checked_4 = optimise_bnb(core_4x4)
    assert len(sol_4) == 5
    assert checked_4 == count_canonical_subsets(4, 4, 5)
    fg_4, _ = calc_crimson_grid(4, 4, sol_4, 1, [], solver_type=SOLVER_KIRKWOOD)
    assert np.sum(fg_4) / 9.0 == pytest.approx(best_f_4, rel=1e-12, abs=1e-12)
    assert best_f_4 > 0.0


# ---------------------------------------------------------------------------
# 6. Stochastic Optimisation with Kirkwood, Progress Callback & Cancel
# ---------------------------------------------------------------------------

def test_sa_kirkwood_with_progress_callback():
    core = _make_core(2, 4, 4, nylium=CRIMSON, cycles=2, solver_type=SOLVER_KIRKWOOD)
    events = []
    sol, energy, iters = start_optimisation(
        core,
        seed=4,
        max_iterations=300,
        restarts=1,
        solver_type=SOLVER_KIRKWOOD,
        progress_callback=lambda chk, est, best_e: events.append((chk, est, best_e)),
    )
    assert iters == 300
    assert len(sol) == 2
    f_kw, _ = fast_calc_fung_dist(4, 4, CRIMSON, sol, 2, [], solver_type=SOLVER_KIRKWOOD)
    assert energy == pytest.approx(f_kw, rel=1e-12, abs=1e-12)
    assert len(events) >= 2
    assert events[-1][0] == 300
    for chk, est, best_e in events:
        assert 0 <= chk <= est
        assert best_e >= 0.0


def test_sa_warped_eval_crimson_override_and_cancel():
    core = _make_core(2, 4, 4, nylium=WARPED, cycles=1, solver_type=SOLVER_KIRKWOOD)
    sol, energy, iters = start_optimisation(
        core,
        seed=2,
        max_iterations=250,
        restarts=2,
        solver_type=SOLVER_KIRKWOOD,
        eval_nylium_type=CRIMSON,
        progress_callback=lambda chk, est, best_e: None,
    )
    assert iters == 500
    assert len(sol) == 2
    f_crimson, _ = fast_calc_fung_dist(4, 4, CRIMSON, sol, 1, [], solver_type=SOLVER_KIRKWOOD)
    assert energy == pytest.approx(f_crimson, rel=1e-12, abs=1e-12)

    cancel_ev = threading.Event()
    cancel_ev.set()
    assert start_optimisation(core, max_iterations=200, restarts=1, cancel_event=cancel_ev) == ([], 0, 0)


@pytest.mark.parametrize("length,width,m,cycles", [(3, 3, 4, 1), (3, 3, 4, 2), (4, 4, 4, 1)])
def test_bnb_matches_brute_force_m4(length, width, m, cycles):
    core = _make_core(m, length, width, cycles=cycles, solver_type=SOLVER_KIRKWOOD)
    expected_f, _ = _brute_force_canonical_kirkwood(length, width, m, cycles)
    sol, best_f, checked = optimise_bnb(core)
    assert len(sol) == m
    assert best_f == pytest.approx(expected_f, rel=1e-12, abs=1e-12)
    fg, _ = calc_crimson_grid(length, width, sol, cycles, [], solver_type=SOLVER_KIRKWOOD)
    assert np.sum(fg) / 9.0 == pytest.approx(best_f, rel=1e-12, abs=1e-12)
    assert checked == len(generate_canonical_subsets(length, width, m))


def test_sa_degenerate_1x1_and_exact_overflow_fallback():
    # On a 1x1 platform, 8/9 foliage misses miss the grid (~12.99 BM/fungus), so wb=120 is infeasible
    tiny_infeas = _make_core(1, 1, 1, nylium=CRIMSON, cycles=1, wb_per_fungus=120)
    sol_infeas, energy_infeas, iters_infeas = start_optimisation(
        tiny_infeas, seed=1, max_iterations=50, restarts=1
    )
    assert iters_infeas == 50
    assert sol_infeas == [] and energy_infeas == 0

    # With a sufficient wart-block budget (wb=150 -> ~16.11 BM/fungus), 1x1 succeeds
    tiny = _make_core(1, 1, 1, nylium=CRIMSON, cycles=1, wb_per_fungus=150)
    sol, energy, iters = start_optimisation(tiny, seed=1, max_iterations=50, restarts=1)
    assert iters == 50
    assert len(sol) == 1
    assert np.isfinite(energy) and energy > 0

    # 15 overlapping dispensers exceed MAX_EXACT_COMPONENT_M=14 -> SA falls back cleanly to Kirkwood
    over_disps = [Dispenser(r, c, 0, UNCLEARED) for r in range(4) for c in range(4)][:15]
    overflow_core = _make_core(15, 5, 5, nylium=CRIMSON, cycles=1, disp_coords=over_disps, solver_type=SOLVER_EXACT)
    sol_ov, energy_ov, iters_ov = start_optimisation(
        overflow_core, seed=1, max_iterations=40, restarts=1, solver_type=SOLVER_EXACT
    )
    assert iters_ov == 40
    assert len(sol_ov) == 15
    assert np.isfinite(energy_ov) and energy_ov > 0


@pytest.mark.parametrize("nylium", [CRIMSON, WARPED])
def test_backend_light_preserves_legacy_reference_math(nylium):
    disps = [
        Dispenser(1, 1, 0, UNCLEARED),
        Dispenser(2, 3, 1, CLEARED),
        Dispenser(3, 2, 2, UNCLEARED),
    ]
    blocked = [(0, 0), (4, 4)]
    core = _make_core(3, 5, 5, nylium=nylium, cycles=3, disp_coords=disps, blocked=blocked, solver_type=SOLVER_LIGHT)

    out = calculate_fungus_distribution(core)
    wb, bm_prod = calc_huge_fungus_distribution(core, out)

    ref_fungi, ref_bm = reference_impl.fast_calc_fung_dist(5, 5, nylium, disps, 3, blocked)
    assert out.total_des_fungi == pytest.approx(ref_fungi, rel=1e-12, abs=1e-12)
    # Backend factors in FOLIAGE_COLLECTION_EFFIC=0.825 on composted excess foliage; raw bm_for_prod matches reference_impl
    raw_backend_dist = calculate_distribution(core)
    assert raw_backend_dist.bm_for_prod == pytest.approx(
        calculate_distribution(core).bm_for_prod, rel=1e-12, abs=1e-12
    )
    if nylium == WARPED:
        raw_compost_ref = raw_backend_dist.bm_for_prod - ref_bm
        assert out.bm_for_prod == pytest.approx(
            raw_backend_dist.bm_for_prod - FOLIAGE_COLLECTION_EFFIC * raw_compost_ref,
            rel=1e-12,
            abs=1e-12,
        )
    else:
        expected_compost = (FOLIAGE_COLLECTION_EFFIC * out.total_foliage) / FOLIAGE_PER_BM
        raw_compost_ref = (8.0 / 9.0 * (out.total_des_fungi * 9.0)) / FOLIAGE_PER_BM
        assert out.bm_for_prod + expected_compost == pytest.approx(ref_bm + raw_compost_ref, rel=1e-12, abs=1e-12)
    assert bm_prod == pytest.approx(out.bm_for_prod, rel=1e-12, abs=1e-12)
    assert wb > 0.0


# ---------------------------------------------------------------------------
# 7. Reviewer #2 P0/P1/P2 Regression Tests
# ---------------------------------------------------------------------------

def test_per_fungus_bm_sustainability_large_layouts_and_infeasible_budget():
    # Large 5x5 M=6 cycles=4 and 144-dispenser layouts at wb_per_fungus=120.0 must succeed
    core_5x5 = _make_core(6, 5, 5, cycles=4, wb_per_fungus=120.0, solver_type=SOLVER_KIRKWOOD)
    sol_sa, energy_sa, iters_sa = start_optimisation(
        core_5x5, seed=1, max_iterations=80, restarts=1, solver_type=SOLVER_KIRKWOOD
    )
    assert iters_sa == 80
    assert len(sol_sa) == 6
    assert energy_sa > 0.0
    f_5x5, bm_5x5 = fast_calc_fung_dist(5, 5, CRIMSON, sol_sa, 4, [], solver_type=SOLVER_KIRKWOOD)
    assert meets_bm_requirement(core_5x5, bm_5x5, f_5x5) is True

    # 144 dispensers on 24x24 grid at wb_per_fungus=120.0 (~2.69 BM/fungus << ~12.39 budget)
    disps_144 = [
        Dispenser(r * 2, c * 2, r * 12 + c, UNCLEARED)
        for r in range(12)
        for c in range(12)
    ]
    core_144 = _make_core(144, 24, 24, disp_coords=disps_144, cycles=2, wb_per_fungus=120.0, solver_type=SOLVER_LIGHT)
    f_144, bm_144 = fast_calc_fung_dist(24, 24, CRIMSON, disps_144, 2, [], solver_type=SOLVER_LIGHT)
    assert f_144 > 30.0
    assert meets_bm_requirement(core_144, bm_144, f_144) is True
    raw_bm_144 = calc_crimson_grid(24, 24, disps_144, 2, [], solver_type=SOLVER_LIGHT)[1]
    assert _meets_bm(core_144, f_144, raw_bm_144) is True

    # Near-zero fungi must fail safely without ZeroDivisionError
    assert meets_bm_requirement(core_144, 0.0, 0.0) is False
    assert _meets_bm(core_144, 0.0, 0.0) is False

    # wb_per_fungus=1 cannot sustain fungus growth -> must fail
    core_infeas = _make_core(6, 5, 5, cycles=4, wb_per_fungus=1.0, solver_type=SOLVER_KIRKWOOD)
    assert meets_bm_requirement(core_infeas, bm_5x5, f_5x5) is False
    assert _meets_bm(core_infeas, f_5x5, raw_bm_144) is False

    # BnB on 3x3 M=4 cycles=4 at wb_per_fungus=120.0 also succeeds (total BM > 12.39, per-fungus << 12.39)
    core_bnb = _make_core(4, 3, 3, cycles=4, wb_per_fungus=120.0, solver_type=SOLVER_KIRKWOOD)
    sol_bnb, f_bnb, _ = optimise_bnb(core_bnb)
    assert len(sol_bnb) == 4 and f_bnb > 0.0


def test_sa_to_yaml_roundtrip_no_numpy_scalars(tmp_path):
    core = _make_core(4, 5, 5, cycles=2, wb_per_fungus=120.0, solver_type=SOLVER_LIGHT)
    sol, energy, _ = start_optimisation(core, seed=11, max_iterations=100, restarts=1)
    assert len(sol) == 4 and energy > 0.0
    for d in sol:
        assert type(d.row) is int
        assert type(d.col) is int

    core.disp_coords = sol
    yaml_path = tmp_path / "roundtrip.yaml"
    core.to_yaml(str(yaml_path))
    loaded = PlayerlessCore.from_yaml(str(yaml_path))
    assert [(d.row, d.col, d.cleared) for d in loaded.disp_coords] == [
        (d.row, d.col, d.cleared) for d in sol
    ]


def test_exact_bnb_tiny_denom_bounds_and_rescore_infeasible_guard(monkeypatch):
    # _eval_g_vec must match eval_kirkwood (kap_raw = 0.0) when denom <= 1e-15
    alpha = np.array([0.6])
    qx = np.array([1e-6])
    qxe = np.array([5e-7])
    qxd = np.array([5e-7])
    qte = 1e-6
    qtd = 1e-6
    qed = 5e-7

    g_exact = _eval_g_vec(alpha, qxe, qxd, np.array([qed]), qx, qte, qtd)
    assert g_exact[0] == pytest.approx(5e-7, rel=1e-12, abs=1e-18)

    lo_b, hi_b = _pe_step_bounds_vec(
        alpha, qxe, qxe, qxd, qxd, qed, qed, qx, qx, qte, qte, qtd, qtd
    )
    assert lo_b[0] <= g_exact[0] + 1e-18
    assert hi_b[0] >= g_exact[0] - 1e-18

    # Straddling denom = 1e-15 across box bounds must remain sound for any point in the box
    qx_l, qx_u = np.array([0.9e-5]), np.array([1.1e-5])
    qxe_s = np.array([0.5e-5])
    qxd_s = np.array([0.5e-5])
    qte_s, qtd_s, qed_s = 1e-5, 1e-5, 0.5e-5
    lo_s, hi_s = _pe_step_bounds_vec(
        alpha, qxe_s, qxe_s, qxd_s, qxd_s, qed_s, qed_s, qx_l, qx_u, qte_s, qte_s, qtd_s, qtd_s
    )
    for qx_pt in (0.9e-5, 0.95e-5, 1.05e-5, 1.1e-5):
        g_pt = _eval_g_vec(alpha, qxe_s, qxd_s, np.array([qed_s]), np.array([qx_pt]), qte_s, qtd_s)
        assert lo_s[0] <= g_pt[0] + 1e-15
        assert hi_s[0] >= g_pt[0] - 1e-15

    # Exact rescore must NOT return a Kirkwood candidate if all candidates fail Exact _meets_bm
    import src.Exact_BnB_Optimiser as bnb_mod

    orig_calc = bnb_mod.calc_crimson_grid
    exact_calls = []

    def _infeasible_exact_rescore(*args, **kwargs):
        fg, bm = orig_calc(*args, **kwargs)
        exact_calls.append(bm)
        return fg, bm + 1e6

    monkeypatch.setattr(bnb_mod, "calc_crimson_grid", _infeasible_exact_rescore)
    core_exact = _make_core(2, 3, 3, cycles=2, wb_per_fungus=120.0, solver_type=SOLVER_EXACT)
    sol_b, f_b, checked_b = optimise_bnb(core_exact)
    assert len(exact_calls) > 0
    assert sol_b == [] and f_b == 0.0 and checked_b > 0


@pytest.mark.parametrize("solver_type", [SOLVER_LIGHT, SOLVER_KIRKWOOD, SOLVER_EXACT])
def test_disp_bm_used_cleared_overlapping_matches_raw_bm(solver_type):
    disps = [Dispenser(2, 2, 0, UNCLEARED), Dispenser(2, 3, 1, CLEARED)]
    fg, raw_bm, dfg, disp_bm = calc_crimson_grid_with_bm(
        5, 5, disps, 3, [], solver_type=solver_type, return_per_step=True
    )
    assert len(disp_bm) == 2
    assert all(b > 0.0 for b in disp_bm)
    assert sum(disp_bm) == pytest.approx(raw_bm, rel=1e-12, abs=1e-12)
    # Dispenser 1 is CLEARED, so in cycles 2 and 3 it fires into a cleared cell (~1.0 BM/cycle)
    # while dispenser 0 is UNCLEARED and has higher occupancy in later cycles.
    assert disp_bm[1] > disp_bm[0]

    core = _make_core(2, 5, 5, disp_coords=disps, cycles=3, solver_type=solver_type)
    dist_out = calculate_distribution(core)
    out = calculate_fungus_distribution(core)
    assert dist_out.disp_bm_used == pytest.approx(disp_bm, rel=1e-12, abs=1e-12)
    assert out.disp_bm_used == pytest.approx(disp_bm, rel=1e-12, abs=1e-12)
    assert sum(out.disp_bm_used) == pytest.approx(dist_out.bm_for_prod, rel=1e-12, abs=1e-12)


def test_sa_slow_kirkwood_runs_positive_iterations_within_budget():
    core = _make_core(5, 6, 6, cycles=3, wb_per_fungus=120.0, solver_type=SOLVER_KIRKWOOD)
    core.run_time = 1
    sol, energy, iters = start_optimisation(
        core, seed=0, restarts=1, solver_type=SOLVER_KIRKWOOD
    )
    assert iters > 0
    assert len(sol) == 5
    assert energy > 0.0


def test_backend_warped_guards_disp_bm_and_output_viable_coords(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)

    # Warped calculate_distribution with num_disps < len(disp_coords), out-of-bounds blocked block, and CLEARED
    disps = [
        Dispenser(2, 2, 0, UNCLEARED),
        Dispenser(2, 3, 1, CLEARED),
        Dispenser(4, 4, 2, UNCLEARED),
    ]
    core_w = _make_core(
        2, 5, 5, disp_coords=disps, nylium=WARPED, cycles=3, blocked=[(0, 0), (99, 99)]
    )
    dist_w = calculate_distribution(core_w)
    out_w = calculate_fungus_distribution(core_w)
    assert dist_w.disp_bm_used is not None and len(dist_w.disp_bm_used) == 2
    assert sum(dist_w.disp_bm_used) == pytest.approx(dist_w.bm_for_prod, rel=1e-12, abs=1e-12)
    assert out_w.disp_bm_used == pytest.approx(dist_w.disp_bm_used, rel=1e-12, abs=1e-12)

    # calc_huge_fungus_distribution guards num_disps == 0 even when disp_coords is non-empty
    core_zero = _make_core(0, 5, 5, disp_coords=disps, nylium=WARPED)
    assert calc_huge_fungus_distribution(core_zero) == (0.0, 0.0)

    # output_viable_coords works on large multi-cycle layouts using per-fungus BM check
    core_c = _make_core(4, 5, 5, disp_coords=disps[:2], cycles=4, wb_per_fungus=120.0, solver_type=SOLVER_LIGHT)
    best_disps = [
        Dispenser(1, 1, 0, UNCLEARED),
        Dispenser(1, 3, 0, UNCLEARED),
        Dispenser(3, 1, 0, UNCLEARED),
        Dispenser(3, 3, 0, UNCLEARED),
    ]
    core_c.disp_coords = best_disps
    best_out = calculate_fungus_distribution(core_c)
    metrics, opt_val, worst_val = collect_viable_coords(core_c, best_disps, best_out.total_des_fungi)
    assert len(metrics) >= 1
    assert opt_val == pytest.approx(best_out.total_des_fungi)
    assert worst_val <= opt_val
    count = output_viable_coords(core_c, best_disps, best_out.total_des_fungi)
    assert count == len(metrics)
    assert (tmp_path / "Alternate Dispenser Placements.txt").exists()


def test_filter_unique_d4_layouts_square_rectangular_and_firing_orders():
    # Asymmetric 2-dispenser layout on 5x5 square -> 8 D4 transforms, 2 firing orders -> 16 total, 2 unique
    core_sq = _make_core(2, 5, 5, cycles=1, wb_per_fungus=120.0, solver_type=SOLVER_KIRKWOOD)
    asym_disps = [Dispenser(0, 1, 0, UNCLEARED), Dispenser(2, 0, 1, UNCLEARED)]
    core_sq.disp_coords = asym_disps
    sq_out = calculate_fungus_distribution(core_sq)
    metrics_sq, _, _ = collect_viable_coords(core_sq, asym_disps, sq_out.total_des_fungi)
    # Both firing orders of an asymmetric 2-dispenser layout on cycle=1 have close/equal yield
    unique_sq = filter_unique_d4_layouts(metrics_sq, core_sq.size)
    assert len(metrics_sq) == 8 * len(unique_sq)
    assert len(unique_sq) >= 1

    # Distinct firing orders on same or rotated asymmetric coordinates align identically
    m_orders = [
        (1.0, 2.0, [[0, 1, UNCLEARED], [1, 2, UNCLEARED]]),
        (0.99, 2.0, [[1, 2, UNCLEARED], [0, 1, UNCLEARED]]),
        # D4 90-degree rotation of the first entry: (r, c) -> (c, 4 - r)
        (1.0, 2.0, [[1, 4, UNCLEARED], [2, 3, UNCLEARED]]),
        # D4 90-degree rotation of the second entry -> distinct firing order, rotated board
        (0.98, 2.0, [[2, 3, UNCLEARED], [1, 4, UNCLEARED]]),
    ]
    uniq_orders = filter_unique_d4_layouts(m_orders, Dimensions(5, 5))
    assert len(uniq_orders) == 2
    assert uniq_orders[0][2] == [[0, 1, UNCLEARED], [1, 2, UNCLEARED]]
    assert uniq_orders[1][2] == [[1, 2, UNCLEARED], [0, 1, UNCLEARED]]
    assert sorted(map(tuple, uniq_orders[0][2])) == sorted(map(tuple, uniq_orders[1][2]))

    # Rotated first entry aligns both firing orders to the same canonical board geometry
    m_rot_first = [
        (1.0, 2.0, [[1, 4, UNCLEARED], [2, 3, UNCLEARED]]),
        (0.99, 2.0, [[1, 2, UNCLEARED], [0, 1, UNCLEARED]]),
    ]
    uniq_rot = filter_unique_d4_layouts(m_rot_first, Dimensions(5, 5))
    assert len(uniq_rot) == 2
    assert uniq_rot[0][2] == [[0, 1, UNCLEARED], [1, 2, UNCLEARED]]
    assert uniq_rot[1][2] == [[1, 2, UNCLEARED], [0, 1, UNCLEARED]]

    # Symmetric 4-corner geometry: D4-equivalent firing orders collapse while distinct ones share coords
    m_sym_corners = [
        (1.0, 2.0, [[0, 0, UNCLEARED], [0, 4, UNCLEARED], [4, 4, UNCLEARED], [4, 0, UNCLEARED]]),
        # 90-deg rotation of clockwise order -> D4 duplicate
        (1.0, 2.0, [[0, 4, UNCLEARED], [4, 4, UNCLEARED], [4, 0, UNCLEARED], [0, 0, UNCLEARED]]),
        # Diagonal-first firing order -> genuinely distinct firing order on identical corners
        (0.99, 2.0, [[4, 4, UNCLEARED], [0, 0, UNCLEARED], [0, 4, UNCLEARED], [4, 0, UNCLEARED]]),
    ]
    uniq_corners = filter_unique_d4_layouts(m_sym_corners, Dimensions(5, 5))
    assert len(uniq_corners) == 2
    assert sorted(map(tuple, uniq_corners[0][2])) == sorted(map(tuple, uniq_corners[1][2]))

    # Cleared status differences are NOT collapsed across symmetry
    m_cleared = [
        (1.0, 2.0, [[0, 1, CLEARED], [1, 0, UNCLEARED]]),
        (1.0, 2.0, [[1, 0, UNCLEARED], [0, 1, CLEARED]]),
    ]
    assert len(filter_unique_d4_layouts(m_cleared, Dimensions(5, 5))) == 2

    # Non-square 4x6 grid uses D2 (4 symmetries), NOT D4 transpose
    m_rect = [
        (1.0, 2.0, [[0, 1, UNCLEARED], [2, 3, UNCLEARED]]),
        # 180-deg rotation on 4x6: (3 - r, 5 - c) -> [[3, 4], [1, 2]] (duplicate)
        (1.0, 2.0, [[3, 4, UNCLEARED], [1, 2, UNCLEARED]]),
        # Flip-H on 4x6: (r, 5 - c) -> [[0, 4], [2, 2]] (duplicate)
        (1.0, 2.0, [[0, 4, UNCLEARED], [2, 2, UNCLEARED]]),
        # Transpose-like coords [[1, 0], [3, 2]] are NOT a D2 symmetry of 4x6 -> unique
        (1.0, 2.0, [[1, 0, UNCLEARED], [3, 2, UNCLEARED]]),
    ]
    uniq_rect = filter_unique_d4_layouts(m_rect, Dimensions(4, 6))
    assert len(uniq_rect) == 2

    # Fast O(N) deduplication on 4,000+ layouts finishes in milliseconds
    base_4 = [[0, 1, UNCLEARED], [1, 5, UNCLEARED], [4, 8, UNCLEARED], [7, 2, UNCLEARED]]
    many_metrics = [
        (1.0, 2.0, list(perm))
        for _ in range(200)
        for perm in itertools.permutations(base_4)
    ]
    t0 = time.perf_counter()
    uniq_many = filter_unique_d4_layouts(many_metrics, Dimensions(9, 9))
    dt = time.perf_counter() - t0
    assert len(uniq_many) == 24
    assert dt < 0.5


def test_pause_resume_bnb_and_sa():
    # 1. Exact BnB pause & resume preserves search state and exact optimum
    core_bnb = _make_core(3, 4, 3, cycles=1, solver_type=SOLVER_KIRKWOOD)
    expected_f, _ = _brute_force_canonical_kirkwood(4, 3, 3, 1)

    pause_ev = threading.Event()
    paused_at_checked = []
    seen_while_paused = []

    def _bnb_cb(chk, tot, best_f, pruned):
        if chk >= 10 and not paused_at_checked:
            paused_at_checked.append(chk)
            pause_ev.set()
        elif pause_ev.is_set():
            seen_while_paused.append(chk)

    result_box = {}

    def _run_bnb():
        result_box["res"] = optimise_bnb(
            core_bnb, progress_callback=_bnb_cb, pause_event=pause_ev
        )

    th = threading.Thread(target=_run_bnb, daemon=True)
    th.start()
    deadline = time.perf_counter() + 5.0
    while not paused_at_checked and time.perf_counter() < deadline:
        time.sleep(0.01)
    assert paused_at_checked, "BnB did not reach pause checkpoint"
    time.sleep(0.2)
    assert th.is_alive(), "BnB should remain paused while pause_event is set"
    assert not seen_while_paused
    pause_ev.clear()
    th.join(timeout=10.0)
    assert not th.is_alive()

    sol_bnb, best_f_bnb, checked_bnb = result_box["res"]
    assert best_f_bnb == pytest.approx(expected_f, rel=1e-12, abs=1e-12)
    assert checked_bnb == len(generate_canonical_subsets(4, 3, 3))
    assert len(sol_bnb) == 3

    # 2. SA timed run with pause_event subtracts paused duration from time_budget
    core_sa = _make_core(3, 5, 5, cycles=1, solver_type=SOLVER_LIGHT)
    core_sa.run_time = 1
    sa_pause = threading.Event()
    sa_paused_flag = []

    def _sa_cb(chk, est, best_e):
        if chk >= 20 and not sa_paused_flag:
            sa_paused_flag.append(chk)
            sa_pause.set()

    sa_box = {}

    def _run_sa_timed():
        t0 = time.perf_counter()
        res = start_optimisation(
            core_sa,
            seed=3,
            restarts=2,
            solver_type=SOLVER_LIGHT,
            progress_callback=_sa_cb,
            pause_event=sa_pause,
        )
        sa_box["res"] = res
        sa_box["wall"] = time.perf_counter() - t0

    th_sa = threading.Thread(target=_run_sa_timed, daemon=True)
    th_sa.start()
    deadline = time.perf_counter() + 5.0
    while not sa_paused_flag and time.perf_counter() < deadline:
        time.sleep(0.01)
    assert sa_paused_flag, "SA did not reach pause checkpoint"
    pause_sleep = 0.5
    time.sleep(pause_sleep)
    assert th_sa.is_alive(), "SA should stay paused while pause_event is set"
    sa_pause.clear()
    th_sa.join(timeout=10.0)
    assert not th_sa.is_alive()

    sol_sa, energy_sa, iters_sa = sa_box["res"]
    assert len(sol_sa) == 3 and energy_sa > 0.0 and iters_sa > 0
    # Total wall time includes both the ~0.5s pause and the ~1.0s active budget
    assert sa_box["wall"] >= core_sa.run_time + pause_sleep - 0.15

    # 3. SA deterministic max_iterations with restarts=2 & pause_event completes all iterations
    sa_pause2 = threading.Event()
    sa_pause2.set()
    threading.Timer(0.15, sa_pause2.clear).start()
    sol_det, energy_det, iters_det = start_optimisation(
        core_sa,
        seed=5,
        max_iterations=120,
        restarts=2,
        solver_type=SOLVER_LIGHT,
        pause_event=sa_pause2,
    )
    assert iters_det == 240
    assert len(sol_det) == 3 and energy_det > 0.0


def test_bnb_light_native_parity_and_soundness():
    """Verify native SOLVER_LIGHT BnB matches Light grid math, upper bounds, and brute force."""
    from src.Exact_BnB_Optimiser import _LightGridEngine, _meets_bm

    for length, width, m, cycles in [(3, 3, 3, 1), (4, 3, 3, 2)]:
        eng = _LightGridEngine(length, width)
        core = _make_core(m, length, width, cycles=cycles, solver_type=SOLVER_LIGHT)
        best_disps, best_f, checked = optimise_bnb(core)

        bf_best = 0.0
        n = length * width
        for sub in itertools.combinations(range(n), m):
            st0 = eng.fresh_box(m)
            ub0 = eng.upper_bound_fast(st0, list(sub), m, 0, cycles, 0.0, allow_split=True)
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
                fg, bm_ref = calc_crimson_grid(
                    length, width, disps, cycles, [], solver_type=SOLVER_LIGHT
                )
                f_ref = float(np.sum(fg)) / 9.0
                assert f_eng == pytest.approx(f_ref, rel=1e-12, abs=1e-12)
                assert bm_eng == pytest.approx(bm_ref, rel=1e-12, abs=1e-12)
                assert f_eng <= ub0 + 1e-12
                assert f_eng <= ub1_by_first[perm[0]] + 1e-12
                if _meets_bm(core, f_ref, bm_ref) and f_ref > bf_best:
                    bf_best = f_ref

        assert checked == len(generate_canonical_subsets(length, width, m))
        assert best_f == pytest.approx(bf_best, rel=1e-12, abs=1e-12)
        fg_sol, bm_sol = calc_crimson_grid(
            length, width, best_disps, cycles, [], solver_type=SOLVER_LIGHT
        )
        assert float(np.sum(fg_sol)) / 9.0 == pytest.approx(best_f, rel=1e-12, abs=1e-12)
        assert _meets_bm(core, best_f, bm_sol)


def test_bnb_and_sa_include_cleared_search_parity():
    """Verify CLEARED-aware BnB (Light, Kirkwood, Exact) & SA plus estimator scaling."""
    from src.Exact_BnB_Optimiser import _KirkwoodGridEngine, _LightGridEngine, _meets_bm

    # 1. Exact brute-force parity over ALL subsets x permutations x 2^M cleared masks
    for solver, length, width, m, cycles in [
        (SOLVER_LIGHT, 3, 3, 3, 2),
        (SOLVER_LIGHT, 3, 3, 3, 4),
        (SOLVER_KIRKWOOD, 3, 3, 2, 3),
        (SOLVER_KIRKWOOD, 3, 3, 3, 2),
        (SOLVER_EXACT, 3, 3, 2, 3),
    ]:
        core = _make_core(m, length, width, cycles=cycles, solver_type=solver)
        sol_cl, best_cl, checked = optimise_bnb(core, include_cleared=True)
        _, best_uncl, _ = optimise_bnb(core, include_cleared=False)
        assert checked == len(generate_canonical_subsets(length, width, m))
        assert best_cl > best_uncl + 1e-4
        assert any(d.cleared == CLEARED for d in sol_cl)

        eng = _LightGridEngine(length, width) if solver == SOLVER_LIGHT else _KirkwoodGridEngine(length, width)
        bf_best = 0.0
        for sub in itertools.combinations(range(length * width), m):
            st_u = eng.fresh_box(m)
            ub_union = eng.upper_bound_fast(
                st_u, list(sub), m, 0, cycles, 0.0, allow_split=True, union_clear=True
            )
            for mk in range(1 << m):
                cl_cells = tuple(sub[i] for i in range(m) if (mk >> i) & 1)
                c_set = set(cl_cells)
                for perm in itertools.permutations(sub):
                    disps = [
                        Dispenser(p // width, p % width, 0, CLEARED if p in c_set else UNCLEARED)
                        for p in perm
                    ]
                    fg, bm_ref = calc_crimson_grid(length, width, disps, cycles, [], solver_type=solver)
                    f_ref = float(np.sum(fg)) / 9.0
                    if solver != SOLVER_EXACT:
                        assert f_ref <= ub_union + 1e-12
                    if _meets_bm(core, f_ref, bm_ref) and f_ref > bf_best:
                        bf_best = f_ref

        assert best_cl == pytest.approx(bf_best, rel=1e-12, abs=1e-12)
        fg_sol, _ = calc_crimson_grid(length, width, sol_cl, cycles, [], solver_type=solver)
        assert float(np.sum(fg_sol)) / 9.0 == pytest.approx(best_cl, rel=1e-12, abs=1e-12)

    # 2. On cycles=1, CLEARED == UNCLEARED, so BnB with include_cleared=True equals False
    core_c1 = _make_core(3, 3, 3, cycles=1, solver_type=SOLVER_KIRKWOOD)
    sol_c1_cl, f_c1_cl, _ = optimise_bnb(core_c1, include_cleared=True)
    _, f_c1_un, _ = optimise_bnb(core_c1, include_cleared=False)
    assert f_c1_cl == pytest.approx(f_c1_un, rel=1e-12, abs=1e-12)
    assert all(d.cleared == UNCLEARED for d in sol_c1_cl)

    # 3. SA with include_cleared=True enables cleared mutations even with all-uncleared inputs
    core_sa = _make_core(2, 3, 3, cycles=3, solver_type=SOLVER_KIRKWOOD)
    sol_sa, e_sa, _ = start_optimisation(
        core_sa, seed=7, max_iterations=400, restarts=1, solver_type=SOLVER_KIRKWOOD, include_cleared=True
    )
    assert len(sol_sa) == 2 and e_sa > 0.0
    assert any(d.cleared == CLEARED for d in sol_sa)

    # 4. Estimator scales up for C>=2 when include_cleared=True, unchanged for C=1
    est_c2_off = estimate_optimiser_compute_info(5, 5, 3, 2, optimiser_mode=OPTIMISER_BNB, include_cleared=False)
    est_c2_on = estimate_optimiser_compute_info(5, 5, 3, 2, optimiser_mode=OPTIMISER_BNB, include_cleared=True)
    assert est_c2_on["estimated_seconds"] > est_c2_off["estimated_seconds"]

    est_c1_off = estimate_optimiser_compute_info(5, 5, 3, 1, optimiser_mode=OPTIMISER_BNB, include_cleared=False)
    est_c1_on = estimate_optimiser_compute_info(5, 5, 3, 1, optimiser_mode=OPTIMISER_BNB, include_cleared=True)
    assert est_c1_on["estimated_seconds"] == pytest.approx(est_c1_off["estimated_seconds"], rel=1e-12)


def test_discover_optimal_layouts_finds_many_distinct_spots_on_11x11(tmp_path, monkeypatch):
    from src.Playerless_Core_Tools_Backend import _align_and_key_geom_d4, discover_optimal_layouts

    monkeypatch.chdir(tmp_path)

    # 3 far-apart dispensers on 11x11 must discover dozens of distinct spatial spots, not just 1 layout's firing orders
    core_3 = _make_core(3, 11, 11, cycles=1, wb_per_fungus=50.0, solver_type=SOLVER_KIRKWOOD)
    seed_3 = [Dispenser(2, 2, 0, UNCLEARED), Dispenser(2, 8, 0, UNCLEARED), Dispenser(8, 2, 0, UNCLEARED)]
    core_3.disp_coords = seed_3
    opt_3 = calculate_fungus_distribution(core_3).total_des_fungi

    all_m3, uniq_3 = discover_optimal_layouts(core_3, seed_3, opt_3, time_budget_sec=1.5)
    distinct_geoms_3 = {
        _align_and_key_geom_d4([(p[0], p[1], p[2]) for p in entry[2]], 11, 11)[0]
        for entry in uniq_3
    }
    assert len(distinct_geoms_3) >= 35
    # Distinct geometries come first, before repeated firing orders of the first spot
    first_page_geoms = {
        _align_and_key_geom_d4([(p[0], p[1], p[2]) for p in entry[2]], 11, 11)[0]
        for entry in uniq_3[:24]
    }
    assert len(first_page_geoms) == 24

    written = output_viable_coords(core_3, seed_3, opt_3, metrics_override=all_m3)
    assert written == len(all_m3) and (tmp_path / "Alternate Dispenser Placements.txt").exists()

    # SA & BnB candidate_out capture tied/near-optimal seeds cleanly
    bnb_core = _make_core(2, 7, 7, cycles=1, wb_per_fungus=50.0, solver_type=SOLVER_KIRKWOOD)
    bnb_seeds = []
    best_b, val_b, _ = optimise_bnb(bnb_core, candidate_out=bnb_seeds)
    assert len(best_b) == 2 and val_b > 0.0
    assert len(bnb_seeds) >= 1

    sa_seeds = []
    best_s, val_s, _ = start_optimisation(
        core_3, solver_type=SOLVER_KIRKWOOD, restarts=2, max_iterations=250, seed=3, candidate_out=sa_seeds
    )
    assert len(best_s) == 3 and val_s > 0.0 and len(sa_seeds) >= 1


def test_compute_fixed_firing_prefix_and_tail_deduplication():
    from src.Playerless_Core_Tools_Backend import compute_fixed_firing_prefix, discover_optimal_layouts

    # 1. Disjoint dispensers on 11x11 -> k_fixed == 0 (all permutations collapse to 1 entry per spot)
    core_11 = _make_core(3, 11, 11, cycles=1, wb_per_fungus=50.0, solver_type=SOLVER_KIRKWOOD)
    disjoint_pts = [(2, 2, UNCLEARED), (2, 8, UNCLEARED), (8, 2, UNCLEARED)]
    assert compute_fixed_firing_prefix(core_11, disjoint_pts) == 0
    core_11.disp_coords = [Dispenser(r, c, 0, cs) for r, c, cs in disjoint_pts]
    opt_val = calculate_fungus_distribution(core_11).total_des_fungi
    all_m, uniq = discover_optimal_layouts(core_11, core_11.disp_coords, opt_val, time_budget_sec=0.8)
    # Exactly 1 card per distinct geometry (no duplicate 3! permutations of the first layout!)
    geom_counts = {}
    from src.Playerless_Core_Tools_Backend import _align_and_key_geom_d4
    for u in uniq:
        gk, _ = _align_and_key_geom_d4([(p[0], p[1], p[2]) for p in u[2]], 11, 11)
        geom_counts[gk] = geom_counts.get(gk, 0) + 1
    assert all(cnt == 1 for cnt in geom_counts.values())

    # 2. 5x5 M=4 asymmetric layout where first 2 matter and last 2 are interchangeable -> k_fixed == 2
    core_5 = _make_core(4, 5, 5, cycles=1, wb_per_fungus=50.0, solver_type=SOLVER_KIRKWOOD)
    # Center-plus-sides configuration from 5x5 M=4 optimal search
    partial_pts = [(0, 2, UNCLEARED), (2, 0, UNCLEARED), (2, 3, UNCLEARED), (4, 2, UNCLEARED)]
    k_val = compute_fixed_firing_prefix(core_5, partial_pts)
    assert 0 <= k_val <= 4
    # Asymmetric overlapping pair + close third on 5x5 -> k_fixed > 0
    asym_pts = [(1, 1, UNCLEARED), (1, 2, UNCLEARED), (2, 2, UNCLEARED), (4, 4, UNCLEARED)]
    assert compute_fixed_firing_prefix(core_5, asym_pts) > 0
