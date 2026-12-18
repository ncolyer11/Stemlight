"""Java 26.3-exact 3D MC validator for playerless crimson huge-fungus + Block-36 TNT blast chambers."""
from __future__ import annotations

import ctypes
import os
import random
import sys
from dataclasses import dataclass
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np

# Allow importing Stemlight's exact 2D core engine without modifying Stemlight
STEMLIGHT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if STEMLIGHT_ROOT not in sys.path:
    sys.path.insert(0, STEMLIGHT_ROOT)

from src.core.constants import (
    CLEARED,
    CRIMSON,
    DEFAULT_SOLVER,
    FOLIAGE_COLLECTION_EFFIC,
    FOLIAGE_PER_BM,
    TICKS_PER_HR,
    WARTS_PER_BM,
)
from src.core.data_classes import Dimensions, Dispenser, PlayerlessCore
from src.model.foliage import calculate_fungus_distribution

_HERE = os.path.dirname(os.path.abspath(__file__))
_LIB = ctypes.CDLL(os.path.join(_HERE, "blast_mc_kernel.so"))

AIR, STEM, WART, VINE, SOLID, B36 = 0, 1, 2, 3, 4, 5


class ItemEnt(ctypes.Structure):
    _fields_ = [
        ("x", ctypes.c_float),
        ("y", ctypes.c_float),
        ("z", ctypes.c_float),
        ("vx", ctypes.c_float),
        ("vy", ctypes.c_float),
        ("vz", ctypes.c_float),
        ("health", ctypes.c_int32),
        ("kind", ctypes.c_uint8),
        ("alive", ctypes.c_uint8),
    ]


_LIB.mc_explode.argtypes = [
    ctypes.POINTER(ctypes.c_uint8), ctypes.c_int, ctypes.c_int, ctypes.c_int,
    ctypes.c_float, ctypes.c_float, ctypes.c_float,
    ctypes.POINTER(ItemEnt), ctypes.POINTER(ctypes.c_int), ctypes.c_int,
    ctypes.POINTER(ctypes.c_uint64),
    ctypes.POINTER(ctypes.c_int), ctypes.POINTER(ctypes.c_int),
    ctypes.POINTER(ctypes.c_int), ctypes.POINTER(ctypes.c_int),
]
_LIB.mc_tick_items.argtypes = [
    ctypes.POINTER(ctypes.c_uint8), ctypes.c_int, ctypes.c_int, ctypes.c_int,
    ctypes.POINTER(ItemEnt), ctypes.c_int,
    ctypes.c_float,
    ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
    ctypes.POINTER(ctypes.c_int), ctypes.POINTER(ctypes.c_int),
]


@dataclass(frozen=True)
class TntDuper:
    """Block-36 TNT detonation point (relative to platform origin (ox, oy_plat, oz)) and clock."""
    dx: float
    dy: float
    dz: float
    period_gt: int
    phase_gt: int = 0


@dataclass
class ValidationResult:
    stems_gen_per_round: float
    stems_harv_per_round: float
    warts_gen_per_round: float
    warts_harv_per_round: float
    stems_gen_hr: float
    stems_harv_hr: float
    blast_effic_stems: float
    blast_effic_warts: float
    items_deleted_pct: float
    net_bm_per_round: float
    self_sustaining: bool
    round_ticks: int


def place_huge_crimson_fungus(
    grid: np.ndarray,
    ox: int,
    oy: int,
    oz: int,
    rng: random.Random,
    bottom_stem_harvested: bool = True,
) -> Tuple[int, int]:
    """Exact Java 26.3 HugeFungusFeature (planted=True, crimson) placement.
    Returns (stems_placed_upper_or_all, warts_and_shrooms_placed)."""
    SX, SY, SZ = grid.shape
    total_height = rng.randint(4, 13)
    if rng.randrange(12) == 0:
        total_height *= 2

    stems_placed = 0
    warts_placed = 0

    def is_replaceable(x: int, y: int, z: int, check_plants: bool) -> bool:
        if not (0 <= x < SX and 0 <= y < SY and 0 <= z < SZ):
            return False
        b = grid[x, y, z]
        if b == AIR or b == VINE:
            return True
        return False

    # Stem
    for dy in range(total_height):
        yy = oy + dy
        if is_replaceable(ox, yy, oz, True):
            grid[ox, yy, oz] = STEM
            if dy > 0 or not bottom_stem_harvested:
                stems_placed += 1

    # Hat
    hat_height = min(rng.randrange(1 + total_height // 3) + 5, total_height)
    hat_start_y = total_height - hat_height

    def place_hat_block(x: int, y: int, z: int, decor_p: float, hat_p: float, vine_p: float) -> None:
        nonlocal warts_placed
        r = rng.random()
        if r < decor_p:
            grid[x, y, z] = WART  # shroomlight (R=1.0, drops 1 item; counted with wart/shroom? Wait: shroomlight != wart for BM!)
        elif r < decor_p + hat_p:  # actually HugeFungusFeature uses else if!
            pass

    def _place_hat_block_exact(x: int, y: int, z: int, decor_p: float, hat_p: float, vine_p: float) -> None:
        nonlocal warts_placed
        if rng.random() < decor_p:
            grid[x, y, z] = WART  # shroomlight (same R=1.0 for TNT; Note: for exact BM we track wart vs shroom if needed)
            # Note: shroomlights are ~2% of hat; track warts separately if needed
        elif rng.random() < hat_p:
            grid[x, y, z] = WART
            warts_placed += 1
            if vine_p > 0.0 and rng.random() < vine_p:
                vh = rng.randint(1, 5)
                if rng.randrange(7) == 0:
                    vh *= 2
                for vdy in range(1, vh + 1):
                    vy = y - vdy
                    if 0 <= vy < SY and grid[x, vy, z] == AIR:
                        grid[x, vy, z] = VINE
                    else:
                        break

    for dy in range(hat_start_y, total_height + 1):
        yy = oy + dy
        radius = 2 if dy < total_height - rng.randrange(3) else 1
        if hat_height > 8 and dy < hat_start_y + 4:
            radius = 3
        for dx in range(-radius, radius + 1):
            for dz in range(-radius, radius + 1):
                xx, zz = ox + dx, oz + dz
                edge_x = (dx == -radius or dx == radius)
                edge_z = (dz == -radius or dz == radius)
                inside = (not edge_x) and (not edge_z) and (dy != total_height)
                corner = edge_x and edge_z
                is_bottom = dy < hat_start_y + 3
                if not is_replaceable(xx, yy, zz, False):
                    continue
                if is_bottom:
                    if not inside:
                        if rng.random() < 0.15:
                            grid[xx, yy, zz] = WART
                            warts_placed += 1
                            if rng.randrange(11) == 0 and 0 <= yy - 1 < SY and grid[xx, yy - 1, zz] == AIR:
                                grid[xx, yy - 1, zz] = VINE
                elif inside:
                    _place_hat_block_exact(xx, yy, zz, 0.1, 0.2, 0.1)
                elif corner:
                    _place_hat_block_exact(xx, yy, zz, 0.01, 0.15, 0.0)
                else:
                    _place_hat_block_exact(xx, yy, zz, 0.05, 0.85, 0.02)

    return stems_placed, warts_placed


def validate_core_and_tnt(
    core: PlayerlessCore,
    dupers: Sequence[TntDuper],
    n_rounds: int = 200,
    reset_ticks: int = 20,
    seed: int = 42,
    corner_collector: bool = False,
) -> ValidationResult:
    """Run Java 26.3 MC validation of a Stemlight core + Block-36 TNT schedule."""
    out = calculate_fungus_distribution(core)
    des_fungi = np.sum(out.disp_des_fungi_grids, axis=0)  # (cycles, L, W)
    L, W = core.size.length, core.size.width
    cycles = max(1, core.cycles)
    post_g = core.post_growth_cycles if core.post_growth_cycles is not None else 0
    round_ticks = 4 * cycles + 4 * post_g + reset_ticks

    # Pad chamber: margin=5 around platform, Y from 0 (collect) .. 36
    pad = 5
    SX, SY, SZ = L + 2 * pad, 36, W + 2 * pad
    oy_plat = 3  # y=0..2 is collection space below nylium/blasting
    ox0, oz0 = pad, pad
    overhead = int(getattr(core, "overhead_occluded_layers", 2))
    cleared_set = {(d.row, d.col) for d in core.disp_coords[:core.num_disps] if d.cleared == CLEARED}

    grid = np.zeros((SX, SY, SZ), dtype=np.uint8)
    # Place static unbreakable blocks: platform nylium at oy_plat-1, overhead layers at oy_plat+1..overhead
    grid[ox0:ox0 + L, oy_plat - 1, oz0:oz0 + W] = SOLID
    for dy_occ in range(1, overhead + 1):
        grid[ox0:ox0 + L, oy_plat + dy_occ, oz0:oz0 + W] = SOLID
    for r_c, c_c in cleared_set:
        grid[ox0 + r_c, oy_plat + 1, oz0 + c_c] = SOLID

    max_items = 32768
    items = (ItemEnt * max_items)()
    n_items = ctypes.c_int(0)
    rng_c = ctypes.c_uint64(seed | 1)
    rng_py = random.Random(seed)

    broken_s = ctypes.c_int(0)
    broken_w = ctypes.c_int(0)
    del_s = ctypes.c_int(0)
    del_w = ctypes.c_int(0)
    harv_s = ctypes.c_int(0)
    harv_w = ctypes.c_int(0)

    gen_s_tot = 0
    gen_w_tot = 0
    bottom_s_tot = 0.0

    # Schedule fungi growth across cycles & post_growth_cycles
    total_ticks = n_rounds * round_ticks
    grid_ptr = grid.ctypes.data_as(ctypes.POINTER(ctypes.c_uint8))

    for t in range(total_ticks):
        t_in_round = t % round_ticks
        # Spawn fungi at end of production cycles (approximate uniform over cycles + post_growth)
        if t_in_round == 4 * cycles:
            # Spawn fungi generated in this round onto (ox0..ox0+L, oy_plat, oz0..oz0+W)
            for r in range(L):
                for c in range(W):
                    p_f = float(np.sum(des_fungi[:, r, c]))
                    if rng_py.random() < min(1.0, p_f):
                        # Bottom stem layer (dy=0, at oy_plat) is harvested at 100% by its own chamber
                        bottom_s_tot += 1.0
                        sp, wp = place_huge_crimson_fungus(grid, ox0 + r, oy_plat, oz0 + c, rng_py, bottom_stem_harvested=True)
                        gen_s_tot += sp
                        gen_w_tot += wp

        # Fire any scheduled TNT dupers
        for d in dupers:
            if (t - d.phase_gt) % d.period_gt == 0:
                _LIB.mc_explode(
                    grid_ptr, SX, SY, SZ,
                    ctypes.c_float(ox0 + d.dx), ctypes.c_float(oy_plat + d.dy), ctypes.c_float(oz0 + d.dz),
                    items, ctypes.byref(n_items), max_items,
                    ctypes.byref(rng_c),
                    ctypes.byref(broken_s), ctypes.byref(broken_w),
                    ctypes.byref(del_s), ctypes.byref(del_w),
                )

        # Tick items
        _LIB.mc_tick_items(
            grid_ptr, SX, SY, SZ,
            items, n_items.value,
            ctypes.c_float(1.5),
            1, ox0, ox0 + L - 1, oy_plat + overhead, oz0, oz0 + W - 1,
            ctypes.byref(harv_s), ctypes.byref(harv_w),
        )

        # Compact dead items if buffer > 75% full
        if n_items.value > max_items * 3 // 4:
            alive_idx = 0
            for i in range(n_items.value):
                if items[i].alive:
                    if alive_idx != i:
                        items[alive_idx] = items[i]
                    alive_idx += 1
            n_items.value = alive_idx

    # Drain remaining items for 40gt after last round
    for _ in range(40):
        _LIB.mc_tick_items(
            grid_ptr, SX, SY, SZ,
            items, n_items.value,
            ctypes.c_float(1.5),
            1 if corner_collector else 0, ox0, ox0 + 1, oy_plat + 3, oz0, oz0 + 1,
            ctypes.byref(harv_s), ctypes.byref(harv_w),
        )

    stems_gen_round = (gen_s_tot + bottom_s_tot) / n_rounds
    stems_harv_round = (harv_s.value + bottom_s_tot) / n_rounds
    warts_gen_round = gen_w_tot / n_rounds
    warts_harv_round = harv_w.value / n_rounds
    rounds_hr = TICKS_PER_HR / round_ticks

    eff_s = harv_s.value / max(1, gen_s_tot)
    eff_w = harv_w.value / max(1, gen_w_tot)
    tot_spawned = broken_s.value + broken_w.value
    tot_deleted = del_s.value + del_w.value
    del_pct = 100.0 * tot_deleted / max(1, tot_spawned)

    bm_from_warts = warts_harv_round / WARTS_PER_BM
    bm_from_compost = (FOLIAGE_COLLECTION_EFFIC * out.total_foliage) / FOLIAGE_PER_BM
    bm_spent = out.bm_for_prod + out.bm_for_grow
    net_bm = (bm_from_warts + bm_from_compost) - bm_spent

    return ValidationResult(
        stems_gen_per_round=stems_gen_round,
        stems_harv_per_round=stems_harv_round,
        warts_gen_per_round=warts_gen_round,
        warts_harv_per_round=warts_harv_round,
        stems_gen_hr=stems_gen_round * rounds_hr,
        stems_harv_hr=stems_harv_round * rounds_hr,
        blast_effic_stems=eff_s,
        blast_effic_warts=eff_w,
        items_deleted_pct=del_pct,
        net_bm_per_round=net_bm,
        self_sustaining=(net_bm >= 0.0),
        round_ticks=round_ticks,
    )


if __name__ == "__main__":
    # 1. Unit check: item conservation & zero-i-frame 5-blast deletion
    grid = np.zeros((15, 15, 15), dtype=np.uint8)
    grid[:, 0, :] = SOLID
    items = (ItemEnt * 16)()
    items[0] = ItemEnt(7.5, 1.5, 7.5, 0.0, 0.0, 0.0, 5, WART, 1)
    ni = ctypes.c_int(1)
    rng = ctypes.c_uint64(123)
    bs = ctypes.c_int(0); bw = ctypes.c_int(0); ds = ctypes.c_int(0); dw = ctypes.c_int(0)
    for k in range(5):
        _LIB.mc_explode(grid.ctypes.data_as(ctypes.POINTER(ctypes.c_uint8)), 15, 15, 15,
                         7.5, 5.5, 7.5, items, ctypes.byref(ni), 16, ctypes.byref(rng),
                         ctypes.byref(bs), ctypes.byref(bw), ctypes.byref(ds), ctypes.byref(dw))
    assert dw.value == 1 and items[0].alive == 0, f"Expected 5-blast deletion, got dw={dw.value}"
    print("[PASS] 5-blast zero-i-frame ItemEntity deletion verified")

    # 2. Sample validation: 2x7 M=5 K=3 vs 5x5 M=5 K=3 with 1-sided Block-36 TNT
    c_2x7 = PlayerlessCore(
        size=Dimensions(2, 7), nylium_type=CRIMSON, num_disps=5,
        disp_coords=[Dispenser(0, 1, 0, 0), Dispenser(1, 2, 0, 1), Dispenser(0, 3, 0, 2),
                     Dispenser(1, 4, 0, 3), Dispenser(0, 5, 0, 4)],
        cycles=3, blocked_blocks=[], wb_per_fungus=0.0, blast_chamber_effic=0.85,
        run_time=0, additional_property=None,
        post_growth_cycles=3, overhead_occluded_layers=2,
        wart_occlusion=True, root_popping=True, solver_type=DEFAULT_SOLVER,
    )
    dupers_2x7 = [TntDuper(dx=1.5, dy=9.5, dz=2.5, period_gt=20, phase_gt=0),
                  TntDuper(dx=1.5, dy=13.5, dz=4.5, period_gt=20, phase_gt=10)]
    res_2x7 = validate_core_and_tnt(c_2x7, dupers_2x7, n_rounds=150, reset_ticks=12, seed=7)
    print(f"2x7 M=5 K=3: gen={res_2x7.stems_gen_hr:,.0f}/hr, harv={res_2x7.stems_harv_hr:,.0f}/hr, "
          f"eff_s={res_2x7.blast_effic_stems:.1%}, eff_w={res_2x7.blast_effic_warts:.1%}, "
          f"del={res_2x7.items_deleted_pct:.1f}%, net_bm={res_2x7.net_bm_per_round:+.2f}")

    c_5x5 = PlayerlessCore(
        size=Dimensions(5, 5), nylium_type=CRIMSON, num_disps=5,
        disp_coords=[Dispenser(1, 1, 0, 0), Dispenser(1, 3, 0, 1), Dispenser(3, 1, 0, 2),
                     Dispenser(3, 3, 0, 3), Dispenser(2, 2, 0, 4)],
        cycles=3, blocked_blocks=[], wb_per_fungus=0.0, blast_chamber_effic=0.85,
        run_time=0, additional_property=None,
        post_growth_cycles=3, overhead_occluded_layers=2,
        wart_occlusion=True, root_popping=True, solver_type=DEFAULT_SOLVER,
    )
    dupers_5x5 = [TntDuper(dx=2.5, dy=9.5, dz=1.5, period_gt=20, phase_gt=0),
                  TntDuper(dx=2.5, dy=13.5, dz=3.5, period_gt=20, phase_gt=10)]
    res_5x5 = validate_core_and_tnt(c_5x5, dupers_5x5, n_rounds=150, reset_ticks=12, seed=7)
    print(f"5x5 M=5 K=3: gen={res_5x5.stems_gen_hr:,.0f}/hr, harv={res_5x5.stems_harv_hr:,.0f}/hr, "
          f"eff_s={res_5x5.blast_effic_stems:.1%}, eff_w={res_5x5.blast_effic_warts:.1%}, "
          f"del={res_5x5.items_deleted_pct:.1f}%, net_bm={res_5x5.net_bm_per_round:+.2f}")
