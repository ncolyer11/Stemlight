"""Deterministic 3D TNT + Item-Survival model calibrated against Java 26.3 MC."""
from __future__ import annotations

import ctypes
import os
import sys
import time
from dataclasses import dataclass
from typing import Sequence, Tuple

import numpy as np

STEMLIGHT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if STEMLIGHT_ROOT not in sys.path:
    sys.path.insert(0, STEMLIGHT_ROOT)

from src.core.constants import (
    CLEARED,
    FOLIAGE_COLLECTION_EFFIC,
    FOLIAGE_PER_BM,
    TICKS_PER_HR,
    WARTS_PER_BM,
)
from src.core.data_classes import PlayerlessCore
from src.model.foliage import calculate_fungus_distribution
from src.model.heatmaps import compute_custom_heatmap_grids
from tnt_mc_validator import TntDuper, validate_core_and_tnt

_HERE = os.path.dirname(os.path.abspath(__file__))
_DET = ctypes.CDLL(os.path.join(_HERE, "blast_det_kernel.so"))

_DET.det_eval_schedule.argtypes = [
    ctypes.POINTER(ctypes.c_float), ctypes.POINTER(ctypes.c_float), ctypes.POINTER(ctypes.c_uint8),
    ctypes.c_int, ctypes.c_int, ctypes.c_int,
    ctypes.c_int, ctypes.c_int, ctypes.c_int,
    ctypes.POINTER(ctypes.c_float), ctypes.POINTER(ctypes.c_float), ctypes.POINTER(ctypes.c_float),
    ctypes.POINTER(ctypes.c_int), ctypes.POINTER(ctypes.c_int), ctypes.c_int,
    ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
    ctypes.POINTER(ctypes.c_float), ctypes.POINTER(ctypes.c_float),
]


@dataclass
class DetResult:
    stems_gen_hr: float
    stems_harv_hr: float
    warts_harv_round: float
    blast_effic_stems: float
    blast_effic_warts: float
    net_bm_per_round: float
    self_sustaining: bool
    round_ticks: int


def build_core_3d_densities(core: PlayerlessCore) -> Tuple[np.ndarray, np.ndarray, np.ndarray, dict]:
    """Compute exact 2D+3D per-round stem & wart voxel densities (dq_stem, dq_wart, solid) for a core."""
    out = calculate_fungus_distribution(core)
    des_fungi = np.sum(out.disp_des_fungi_grids, axis=(0, 1))
    L, W = core.size.length, core.size.width
    overhead = int(getattr(core, "overhead_occluded_layers", 2))
    cleared_cells = [(d.row, d.col) for d in core.disp_coords[:core.num_disps] if d.cleared == CLEARED]

    # hf_grids: (3, L+6, W+6, 27) -> [stems, shrooms, warts]
    hf = compute_custom_heatmap_grids(
        L, W, des_fungi,
        cleared_cells=cleared_cells,
        overhead_occluded_layers=overhead,
    )
    pad = 5
    SX, SY, SZ = L + 2 * pad, 36, W + 2 * pad
    oy_plat = 3
    ox0, oz0 = pad, pad

    dq_stem = np.zeros((SX, SY, SZ), dtype=np.float32)
    dq_wart = np.zeros((SX, SY, SZ), dtype=np.float32)
    solid = np.zeros((SX, SY, SZ), dtype=np.uint8)

    # Map hf (L+6, W+6, 27) at offset (pad-3 .. pad+L+3) and y=oy_plat .. oy_plat+27
    # Bottom stem layer dy=0 (y=oy_plat) is harvested by bottom chamber, so only upper layers dy>=1 enter TNT chamber
    x_s = ox0 - 3
    z_s = oz0 - 3
    dq_stem[x_s:x_s + L + 6, oy_plat + 1:oy_plat + 27, z_s:z_s + W + 6] = hf[0, :, :, 1:27].transpose(0, 2, 1)
    dq_wart[x_s:x_s + L + 6, oy_plat + 1:oy_plat + 27, z_s:z_s + W + 6] = (hf[1, :, :, 1:27] + hf[2, :, :, 1:27]).transpose(0, 2, 1)

    solid[ox0:ox0 + L, oy_plat - 1, oz0:oz0 + W] = 1
    for dy_occ in range(1, overhead + 1):
        solid[ox0:ox0 + L, oy_plat + dy_occ, oz0:oz0 + W] = 1
    for r_c, c_c in cleared_cells:
        solid[ox0 + r_c, oy_plat + 1, oz0 + c_c] = 1

    bottom_stems = float(np.sum(hf[0, :, :, 0]))
    upper_stems = float(np.sum(hf[0, :, :, 1:]))
    warts_tot = float(np.sum(hf[2, :, :, :]))
    compost_bm = (FOLIAGE_COLLECTION_EFFIC * out.total_foliage) / FOLIAGE_PER_BM
    bm_spent = out.bm_for_prod + out.bm_for_grow

    meta = {
        "L": L, "W": W, "ox0": ox0, "oz0": oz0, "oy_plat": oy_plat, "oy_roof": oy_plat + overhead,
        "bottom_stems": bottom_stems, "upper_stems": upper_stems, "warts_tot": warts_tot,
        "compost_bm": compost_bm, "bm_spent": bm_spent,
    }
    return np.ascontiguousarray(dq_stem), np.ascontiguousarray(dq_wart), np.ascontiguousarray(solid), meta


def eval_det_schedule(
    core: PlayerlessCore,
    dupers: Sequence[TntDuper],
    reset_ticks: int = 12,
    n_sim_ticks: int = 240,
    cached_3d: tuple | None = None,
) -> DetResult:
    """Fast deterministic evaluation of (core, dupers) for Simulated Annealing."""
    if cached_3d is None:
        dq_stem, dq_wart, solid, meta = build_core_3d_densities(core)
    else:
        dq_stem, dq_wart, solid, meta = cached_3d

    SX, SY, SZ = dq_stem.shape
    cycles = max(1, core.cycles)
    post_g = core.post_growth_cycles if core.post_growth_cycles is not None else 0
    round_ticks = 4 * cycles + 4 * post_g + reset_ticks
    spawn_tick = 4 * cycles
    # Ensure exact integer rounds after warmup (warmup = 1/3 of n_sim_ticks in C)
    n_rounds_sim = max(6, (n_sim_ticks // (3 * round_ticks)) * 3)
    n_sim_ticks = n_rounds_sim * round_ticks

    n_tnt = len(dupers)
    tx = (ctypes.c_float * n_tnt)(*(meta["ox0"] + d.dx for d in dupers))
    ty = (ctypes.c_float * n_tnt)(*(meta["oy_plat"] + d.dy for d in dupers))
    tz = (ctypes.c_float * n_tnt)(*(meta["oz0"] + d.dz for d in dupers))
    tp = (ctypes.c_int * n_tnt)(*(int(d.period_gt) for d in dupers))
    tph = (ctypes.c_int * n_tnt)(*(int(d.phase_gt) for d in dupers))

    hs_tick = ctypes.c_float(0.0)
    hw_tick = ctypes.c_float(0.0)
    _DET.det_eval_schedule(
        dq_stem.ctypes.data_as(ctypes.POINTER(ctypes.c_float)),
        dq_wart.ctypes.data_as(ctypes.POINTER(ctypes.c_float)),
        solid.ctypes.data_as(ctypes.POINTER(ctypes.c_uint8)),
        SX, SY, SZ,
        round_ticks, spawn_tick, n_sim_ticks,
        tx, ty, tz, tp, tph, n_tnt,
        meta["ox0"], meta["L"], meta["oz0"], meta["W"], meta["oy_roof"],
        ctypes.byref(hs_tick), ctypes.byref(hw_tick),
    )

    rounds_hr = TICKS_PER_HR / round_ticks
    upper_harv_round = hs_tick.value * round_ticks
    warts_harv_round = hw_tick.value * round_ticks
    stems_gen_round = meta["bottom_stems"] + meta["upper_stems"]
    stems_harv_round = meta["bottom_stems"] + upper_harv_round

    eff_s = min(1.0, upper_harv_round / max(1e-9, meta["upper_stems"]))
    eff_w = min(1.0, warts_harv_round / max(1e-9, meta["warts_tot"]))
    net_bm = (warts_harv_round / WARTS_PER_BM + meta["compost_bm"]) - meta["bm_spent"]

    return DetResult(
        stems_gen_hr=stems_gen_round * rounds_hr,
        stems_harv_hr=stems_harv_round * rounds_hr,
        warts_harv_round=warts_harv_round,
        blast_effic_stems=eff_s,
        blast_effic_warts=eff_w,
        net_bm_per_round=net_bm,
        self_sustaining=(net_bm >= 0.0),
        round_ticks=round_ticks,
    )


if __name__ == "__main__":
    from src.core.constants import CRIMSON, DEFAULT_SOLVER
    from src.core.data_classes import Dimensions, Dispenser

    for name, L, W, coords, dupers in [
        ("2x7 M=5 K=3 (dy=9.5,13.5 p=20)", 2, 7,
         [(0, 1), (1, 2), (0, 3), (1, 4), (0, 5)],
         [TntDuper(1.5, 9.5, 2.5, 20, 0), TntDuper(1.5, 13.5, 4.5, 20, 10)]),
        ("2x7 M=5 K=3 (dy=9.5,13.5 p=32)", 2, 7,
         [(0, 1), (1, 2), (0, 3), (1, 4), (0, 5)],
         [TntDuper(1.5, 9.5, 2.5, 32, 0), TntDuper(1.5, 13.5, 4.5, 32, 16)]),
        ("5x5 M=5 K=3 (dy=9.5,13.5 p=28)", 5, 5,
         [(1, 1), (1, 3), (3, 1), (3, 3), (2, 2)],
         [TntDuper(2.5, 9.5, 1.5, 28, 0), TntDuper(2.5, 13.5, 3.5, 28, 14)]),
    ]:
        core = PlayerlessCore(
            size=Dimensions(L, W), nylium_type=CRIMSON, num_disps=len(coords),
            disp_coords=[Dispenser(r, c, 0, i) for i, (r, c) in enumerate(coords)],
            cycles=3, blocked_blocks=[], wb_per_fungus=0.0, blast_chamber_effic=0.85,
            run_time=0, additional_property=None,
            post_growth_cycles=4, overhead_occluded_layers=2,
            wart_occlusion=True, root_popping=True, solver_type=DEFAULT_SOLVER,
        )
        t0 = time.perf_counter()
        det = eval_det_schedule(core, dupers, reset_ticks=12, n_sim_ticks=160)
        dt_det = (time.perf_counter() - t0) * 1000
        mc = validate_core_and_tnt(core, dupers, n_rounds=120, reset_ticks=12, seed=11)
        print(f"{name}:")
        print(f"  DET ({dt_det:5.2f} ms): harv={det.stems_harv_hr:,.0f}/hr, eff_s={det.blast_effic_stems:.1%}, eff_w={det.blast_effic_warts:.1%}, net_bm={det.net_bm_per_round:+.2f}")
        print(f"  MC  (120 rds):    harv={mc.stems_harv_hr:,.0f}/hr, eff_s={mc.blast_effic_stems:.1%}, eff_w={mc.blast_effic_warts:.1%}, net_bm={mc.net_bm_per_round:+.2f}")
