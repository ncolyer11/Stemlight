"""Extract real Block-36 TNT modules from '30gt self-sus NTF.litematic' and assemble
complete core + TNT + timing-sign schematics for any optimized layout.
"""
from __future__ import annotations

import os
import sys
from typing import Sequence

from litemapy import BlockState, Region, Schematic

STEMLIGHT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if STEMLIGHT_ROOT not in sys.path:
    sys.path.insert(0, STEMLIGHT_ROOT)

from src.core.data_classes import PlayerlessCore
from src.model.schematic_export import (
    DATA_VERSION,
    LITEMATIC_SUBVERSION,
    LITEMATIC_VERSION,
    _sign_entity,
    save_core_schematic,
)
from tnt_mc_validator import TntDuper, ValidationResult

REF_SCHEM_PATH = "/home/nc/dev/nether-silviculture/30gt self-sus NTF.litematic"


def _extract_b36_module(side: str = "left") -> tuple[Region, tuple[int, int, int]]:
    """Extract the 4x6x6 B36 TNT module from the reference schematic.
    Returns (region, tnt_local_xyz) where tnt_local_xyz is the TNT block offset inside the module."""
    ref = Schematic.load(REF_SCHEM_PATH)
    reg = ref.regions["30gt self-sus NTF"]
    # Left module sits at x=[0..3], y=[16..21], z=[6..11], TNT at (2, 20, 8)
    # Right module sits at x=[12..15], y=[16..21], z=[6..11], TNT at (13, 20, 8)
    x0 = 0 if side == "left" else 12
    y0, z0 = 16, 6
    mod = Region(0, 0, 0, 4, 6, 6)
    for dx in range(4):
        for dy in range(6):
            for dz in range(6):
                mod[dx, dy, dz] = reg[x0 + dx, y0 + dy, z0 + dz]
    tnt_local = (2 if side == "left" else 1, 4, 2)
    return mod, tnt_local


def assemble_core_and_tnt_schematic(
    core: PlayerlessCore,
    dupers: Sequence[TntDuper],
    mc: ValidationResult,
    out_path: str,
    reset_ticks: int = 16,
) -> None:
    """Export a .litematic combining the Stemlight core, extracted B36 TNT modules at each
    optimized blast point, and labelled signs for every duper's period & phase offset."""
    tmp_core = out_path + ".core.tmp.litematic"
    save_core_schematic(core, tmp_core)
    core_schem = Schematic.load(tmp_core)
    if os.path.exists(tmp_core):
        os.remove(tmp_core)

    core_reg = next(iter(core_schem.regions.values()))
    L, W = core.size.length, core.size.width

    # Find nylium origin in core_reg
    nyl_pts = [
        (x, y, z)
        for x in range(core_reg.width)
        for y in range(core_reg.height)
        for z in range(core_reg.length)
        if "nylium" in core_reg[x, y, z].id
    ]
    ox = min(p[0] for p in nyl_pts) if nyl_pts else 2
    oy = min(p[1] for p in nyl_pts) if nyl_pts else 2
    oz = min(p[2] for p in nyl_pts) if nyl_pts else 2

    # Build expanded region (margin 6 on X/Z, height up to max duper dy + 10)
    pad_x, pad_z = 6, 6
    max_dy = max((int(round(d.dy)) for d in dupers), default=14)
    H = max(core_reg.height + 4, oy + max_dy + 8)
    SX = core_reg.width + 2 * pad_x
    SZ = core_reg.length + 2 * pad_z
    out_reg = Region(0, 0, 0, SX, H, SZ)

    for x in range(core_reg.width):
        for y in range(core_reg.height):
            for z in range(core_reg.length):
                out_reg[x + pad_x, y, z + pad_z] = core_reg[x, y, z]
    for te in core_reg.tile_entities:
        # Copy signs/dispensers shifted by (pad_x, 0, pad_z)
        te_copy = te
        te_copy.position = (te.position[0] + pad_x, te.position[1], te.position[2] + pad_z)
        out_reg.tile_entities.append(te_copy)

    ox_out, oz_out = ox + pad_x, oz + pad_z

    # Place B36 TNT modules if reference schematic exists
    if os.path.exists(REF_SCHEM_PATH):
        mod_left, tnt_l = _extract_b36_module("left")
        mod_right, tnt_r = _extract_b36_module("right")
        for idx, d in enumerate(dupers):
            use_left = (d.dx <= L * 0.5)
            mod, tnt_off = (mod_left, tnt_l) if use_left else (mod_right, tnt_r)
            tx = int(round(ox_out + d.dx))
            ty = int(round(oy + d.dy))
            tz = int(round(oz_out + d.dz))
            mx0 = max(0, min(SX - 4, tx - tnt_off[0]))
            my0 = max(0, min(H - 6, ty - tnt_off[1]))
            mz0 = max(0, min(SZ - 6, tz - tnt_off[2]))
            for mx in range(4):
                for my in range(6):
                    for mz in range(6):
                        blk = mod[mx, my, mz]
                        if blk.id != "minecraft:air":
                            out_reg[mx0 + mx, my0 + my, mz0 + mz] = blk
            # Label duper timing on a sign at module top
            sx, sy, sz = mx0, min(H - 1, my0 + 6), mz0
            out_reg[sx, sy, sz] = BlockState("minecraft:crimson_sign", rotation="0")
            out_reg.tile_entities.append(
                _sign_entity(
                    "minecraft:sign", sx, sy, sz,
                    [
                        f"TNT #{idx} ({'L' if use_left else 'R'})",
                        f"d=({d.dx:.1f},{d.dy:.1f},{d.dz:.1f})",
                        f"P={d.period_gt}gt +{d.phase_gt}gt",
                        f"rst={reset_ticks}gt",
                    ],
                )
            )

    # Summary sign at origin corner
    out_reg[0, oy + 1, 0] = BlockState("minecraft:crimson_sign", rotation="0")
    out_reg.tile_entities.append(
        _sign_entity(
            "minecraft:sign", 0, oy + 1, 0,
            [
                f"{L}x{W} M={core.num_disps} K={core.cycles} pg={core.post_growth_cycles}",
                f"Harv {mc.stems_harv_hr:,.0f}/h",
                f"Eff S{mc.blast_effic_stems:.0%} W{mc.blast_effic_warts:.0%}",
                f"NetBM {mc.net_bm_per_round:+.2f}",
            ],
        )
    )

    schem = Schematic(
        name=f"{L}x{W}_M{core.num_disps}_K{core.cycles}_pg{core.post_growth_cycles}",
        author="Stemlight TNT Co-Opt",
        description=f"Harv={mc.stems_harv_hr:.0f}/hr, NetBM={mc.net_bm_per_round:+.2f}, rst={reset_ticks}gt",
        regions={"Core_and_TNT": out_reg},
        mc_version=DATA_VERSION,
        lm_version=LITEMATIC_VERSION,
        lm_subversion=LITEMATIC_SUBVERSION,
    )
    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    schem.save(out_path)
