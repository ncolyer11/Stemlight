"""Coupled Simulated Annealing co-optimizer for (Core Layout + Block-36 TNT Schedule),
with automatic Java 26.3 MC validation of the top candidates.
"""
from __future__ import annotations

import math
import random
import sys
import time
from dataclasses import dataclass
from typing import List, Sequence, Tuple

import os
STEMLIGHT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if STEMLIGHT_ROOT not in sys.path:
    sys.path.insert(0, STEMLIGHT_ROOT)

from src.core.constants import CRIMSON, DEFAULT_SOLVER
from src.core.data_classes import Dimensions, Dispenser, PlayerlessCore
from tnt_det_model import DetResult, build_core_3d_densities, eval_det_schedule
from tnt_mc_validator import TntDuper, validate_core_and_tnt


@dataclass
class CoOptState:
    L: int
    W: int
    disp_coords: List[Tuple[int, int]]
    cycles: int
    post_growth: int
    dupers: List[TntDuper]


def make_core(st: CoOptState) -> PlayerlessCore:
    return PlayerlessCore(
        size=Dimensions(st.L, st.W),
        nylium_type=CRIMSON,
        num_disps=len(st.disp_coords),
        disp_coords=[Dispenser(r, c, 0, i) for i, (r, c) in enumerate(st.disp_coords)],
        cycles=st.cycles,
        blocked_blocks=[],
        wb_per_fungus=0.0,
        blast_chamber_effic=0.85,
        run_time=0,
        additional_property=None,
        post_growth_cycles=st.post_growth,
        overhead_occluded_layers=2,
        wart_occlusion=True,
        root_popping=True,
        solver_type=DEFAULT_SOLVER,
    )


def score_state(
    st: CoOptState,
    min_net_bm: float = 0.0,
    reset_ticks: int = 12,
    cached_3d: tuple | None = None,
) -> Tuple[float, DetResult, tuple]:
    core = make_core(st)
    if cached_3d is None:
        cached_3d = build_core_3d_densities(core)
    det = eval_det_schedule(core, st.dupers, reset_ticks=reset_ticks, n_sim_ticks=240, cached_3d=cached_3d)
    if det.net_bm_per_round >= min_net_bm:
        obj = det.stems_harv_hr
    else:
        deficit = min_net_bm - det.net_bm_per_round
        obj = det.stems_harv_hr - 4000.0 * deficit - 1000.0 * (deficit ** 2)
    return obj, det, cached_3d


def run_coopt_sa(
    L: int,
    W: int,
    m_disps: int,
    n_dupers: int = 2,
    n_steps: int = 400,
    min_net_bm: float = 0.25,
    reset_ticks: int = 12,
    seed: int = 42,
) -> Tuple[CoOptState, DetResult]:
    rng = random.Random(seed)
    all_cells = [(r, c) for r in range(L) for c in range(W)]
    init_disps = rng.sample(all_cells, m_disps)
    init_dupers = [
        TntDuper(
            dx=L * 0.5,
            dy=5.5 + 4.0 * (i % 2),
            dz=(i + 1) * W / (n_dupers + 1),
            period_gt=24,
            phase_gt=(12 * i) % 24,
        )
        for i in range(n_dupers)
    ]
    cur = CoOptState(L=L, W=W, disp_coords=init_disps, cycles=3, post_growth=4, dupers=init_dupers)
    cur_obj, cur_det, cur_3d = score_state(cur, min_net_bm=min_net_bm, reset_ticks=reset_ticks)
    best, best_obj, best_det = cur, cur_obj, cur_det

    t_start, t_end = 1500.0, 20.0
    for step in range(n_steps):
        frac = step / max(1, n_steps - 1)
        temp = t_start * ((t_end / t_start) ** frac)

        # Propose move: 65% TNT schedule move (reuses cached_3d!), 35% core move
        move_tnt = rng.random() < 0.65
        nxt_disps = list(cur.disp_coords)
        nxt_cycles = cur.cycles
        nxt_post = cur.post_growth
        nxt_dupers = list(cur.dupers)

        if move_tnt:
            di = rng.randrange(n_dupers)
            d = nxt_dupers[di]
            kind = rng.randrange(4)
            if kind == 0:  # nudge dx/dz (including just outside platform edges for lower item damage)
                ndx = min(float(L) + 1.5, max(-1.5, d.dx + rng.choice([-1.0, -0.5, 0.5, 1.0])))
                ndz = min(float(W) + 1.5, max(-1.5, d.dz + rng.choice([-1.0, -0.5, 0.5, 1.0])))
                nxt_dupers[di] = TntDuper(ndx, d.dy, ndz, d.period_gt, d.phase_gt)
            elif kind == 1:  # nudge dy (height 4.5 .. 15.5)
                ndy = min(15.5, max(4.5, d.dy + rng.choice([-1.0, -0.5, 0.5, 1.0])))
                nxt_dupers[di] = TntDuper(d.dx, ndy, d.dz, d.period_gt, d.phase_gt)
            elif kind == 2:  # period 16..40 gt
                np = min(40, max(16, d.period_gt + rng.choice([-4, -2, 2, 4])))
                nxt_dupers[di] = TntDuper(d.dx, d.dy, d.dz, np, d.phase_gt % np)
            else:  # phase offset
                nph = (d.phase_gt + rng.choice([-4, -2, 2, 4])) % d.period_gt
                nxt_dupers[di] = TntDuper(d.dx, d.dy, d.dz, d.period_gt, nph)
            nxt_3d_hint = cur_3d
        else:
            kind = rng.randrange(3)
            if kind == 0:  # move a dispenser
                idx = rng.randrange(m_disps)
                free = [c for c in all_cells if c not in nxt_disps]
                if free:
                    nxt_disps[idx] = rng.choice(free)
            elif kind == 1:  # cycles 2..5
                nxt_cycles = min(5, max(2, nxt_cycles + rng.choice([-1, 1])))
            else:  # post_growth 1..6
                nxt_post = min(6, max(1, nxt_post + rng.choice([-1, 1])))
            nxt_3d_hint = None

        nxt = CoOptState(L=L, W=W, disp_coords=nxt_disps, cycles=nxt_cycles, post_growth=nxt_post, dupers=nxt_dupers)
        nxt_obj, nxt_det, nxt_3d = score_state(nxt, min_net_bm=min_net_bm, reset_ticks=reset_ticks, cached_3d=nxt_3d_hint)

        delta = nxt_obj - cur_obj
        if delta >= 0.0 or rng.random() < math.exp(delta / temp):
            cur, cur_obj, cur_det, cur_3d = nxt, nxt_obj, nxt_det, nxt_3d
            if cur_obj > best_obj:
                best, best_obj, best_det = cur, cur_obj, cur_det

    return best, best_det


def mc_polish(
    st: CoOptState,
    mc_rounds: int = 80,
    reset_ticks: int = 12,
    n_polish: int = 24,
    seed: int = 123,
) -> Tuple[CoOptState, object]:
    """Direct Java 26.3 MC hill-climb on TNT placement, period, offset, and post_growth to guarantee Net BM > 0."""
    rng = random.Random(seed)
    def _mc_obj(s: CoOptState):
        mc = validate_core_and_tnt(make_core(s), s.dupers, n_rounds=mc_rounds, reset_ticks=reset_ticks, seed=99)
        if mc.net_bm_per_round >= 0.0:
            return mc.stems_harv_hr, mc
        return mc.stems_harv_hr - 6000.0 * abs(mc.net_bm_per_round) - 1000.0 * (mc.net_bm_per_round ** 2), mc

    cur = st
    cur_obj, cur_mc = _mc_obj(cur)
    for _ in range(n_polish):
        nxt_dupers = list(cur.dupers)
        nxt_post = cur.post_growth
        if rng.random() < 0.25:
            nxt_post = min(8, max(1, cur.post_growth + rng.choice([-1, 1])))
        else:
            di = rng.randrange(len(nxt_dupers))
            d = nxt_dupers[di]
            k = rng.randrange(4)
            if k == 0:
                nxt_dupers[di] = TntDuper(
                    min(float(cur.L) + 1.5, max(-1.5, d.dx + rng.choice([-1.0, 1.0]))),
                    d.dy,
                    min(float(cur.W) + 1.5, max(-1.5, d.dz + rng.choice([-1.0, 1.0]))),
                    d.period_gt, d.phase_gt,
                )
            elif k == 1:
                nxt_dupers[di] = TntDuper(d.dx, min(15.5, max(5.0, d.dy + rng.choice([-1.0, 1.0]))), d.dz, d.period_gt, d.phase_gt)
            elif k == 2:
                np = min(40, max(16, d.period_gt + rng.choice([-4, 4])))
                nxt_dupers[di] = TntDuper(d.dx, d.dy, d.dz, np, d.phase_gt % np)
            else:
                nxt_dupers[di] = TntDuper(d.dx, d.dy, d.dz, d.period_gt, (d.phase_gt + rng.choice([-4, 4])) % d.period_gt)
        nxt = CoOptState(cur.L, cur.W, cur.disp_coords, cur.cycles, nxt_post, nxt_dupers)
        nxt_obj, nxt_mc = _mc_obj(nxt)
        if nxt_obj > cur_obj:
            cur, cur_obj, cur_mc = nxt, nxt_obj, nxt_mc
    return cur, cur_mc


if __name__ == "__main__":
    for L, W, m, n_dupers in [(2, 7, 4, 2), (2, 7, 5, 2), (3, 6, 5, 2), (5, 5, 4, 2), (5, 5, 5, 2)]:
        t0 = time.perf_counter()
        best_st, best_det = run_coopt_sa(L, W, m, n_dupers=n_dupers, n_steps=450, min_net_bm=3.5, reset_ticks=12, seed=17)
        pol_st, _ = mc_polish(best_st, mc_rounds=80, reset_ticks=12, n_polish=25, seed=31)
        mc = validate_core_and_tnt(make_core(pol_st), pol_st.dupers, n_rounds=250, reset_ticks=12, seed=99)
        dt = time.perf_counter() - t0
        print(f"\n=== {L}x{W} M={m} ({n_dupers} Block-36 dupers) solved in {dt:.2f}s ===")
        print(f"Core: K={pol_st.cycles}, post_growth={pol_st.post_growth}, disps={pol_st.disp_coords}")
        for i, d in enumerate(pol_st.dupers):
            print(f"  TNT[{i}]: (dx={d.dx:.1f}, dy={d.dy:.1f}, dz={d.dz:.1f}), period={d.period_gt}gt, phase={d.phase_gt}gt")
        print(f"  MC (250 rds): harv={mc.stems_harv_hr:,.0f}/hr (gen={mc.stems_gen_hr:,.0f}), "
              f"eff_s={mc.blast_effic_stems:.1%}, eff_w={mc.blast_effic_warts:.1%}, del={mc.items_deleted_pct:.1f}%, net_bm={mc.net_bm_per_round:+.2f}")
