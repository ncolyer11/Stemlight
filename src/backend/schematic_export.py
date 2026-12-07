"""Build a litematic of a playerless core: the nylium platform with its dispensers underneath.

Axes match the heatmaps: length runs along X (east) and width along Z (south), so north is -Z.
From the bottom up: [hanging signs, only if needed], dispensers and signs, platform, clearing pistons.
"""
from dataclasses import replace
from typing import List

from litemapy import BlockState, Region, TileEntity
from nbtlib import Byte, Compound, Int, String
from nbtlib import List as NbtList

from src.assets.constants import CLEARED, SOLVER_LIGHT, WARPED
from src.assets.data_classes import PlayerlessCore
from src.backend.discovery import compute_fixed_firing_prefix

# 1.20.4: the first sign format with front and back text; newer versions upgrade it on loading
_DATA_VERSION = 3700


def firing_numbers(L: PlayerlessCore) -> List[int]:
    """The number for each dispenser, in the order they fire.

    Dispensers whose order no longer matters share a number (all of them are 1 if none matters).
    """
    placements = [(d.row, d.col, d.cleared) for d in sorted(L.disp_coords, key=lambda d: d.timestamp)]
    count = len(placements)
    needs_light = L.nylium_type != WARPED and (L.blocked_blocks or any(p[2] == CLEARED for p in placements))
    core = replace(L, solver_type=SOLVER_LIGHT) if needs_light else L  # only Light models those
    fixed = compute_fixed_firing_prefix(core, placements)
    if fixed < count - 1:
        return [min(i, fixed) + 1 for i in range(count)]
    return list(range(1, count + 1))


def _sign_entity(entity_id: str, x: int, y: int, z: int, number: int) -> TileEntity:
    def _text(lines):
        return Compound({
            "messages": NbtList[String]([String(f'{{"text":"{line}"}}') for line in lines]),
            "color": String("black"),
            "has_glowing_text": Byte(0),
        })

    return TileEntity(Compound({
        "id": String(entity_id),
        "x": Int(x), "y": Int(y), "z": Int(z),
        "is_waxed": Byte(1),
        "front_text": _text(["", str(number), "", ""]),
        "back_text": _text(["", "", "", ""]),
    }))


def save_core_schematic(L: PlayerlessCore, path: str) -> None:
    """Write the core in `L` to a .litematic file.

    A dispenser with another one directly to its north has no room for a sign there, so its sign
    hangs underneath instead, still facing north.
    """
    ordered = sorted(L.disp_coords, key=lambda d: d.timestamp)
    numbers = firing_numbers(L)
    cells = {(d.row, d.col) for d in ordered}
    base = 1 if any((d.row, d.col - 1) in cells for d in ordered) else 0  # room for hanging signs
    dispenser_y, platform_y, piston_y = base, base + 1, base + 2
    height = piston_y + 1 if any(d.cleared == CLEARED for d in ordered) else platform_y + 1
    north = 1  # one spare row along Z for the signs on the northern edge

    region = Region(0, 0, 0, L.size.length, height, L.size.width + north)
    nylium = BlockState("minecraft:warped_nylium" if L.nylium_type == WARPED else "minecraft:crimson_nylium")
    blocked = {(int(b[0]), int(b[1])) for b in L.blocked_blocks}
    for row in range(L.size.length):
        for col in range(L.size.width):
            block = BlockState("minecraft:black_concrete") if (row, col) in blocked else nylium
            region[row, platform_y, col + north] = block

    for disp, number in zip(ordered, numbers):
        x, z = disp.row, disp.col + north
        region[x, dispenser_y, z] = BlockState("minecraft:dispenser", facing="up")
        if (disp.row, disp.col - 1) in cells:
            sign_pos, entity_id = (x, dispenser_y - 1, z), "minecraft:hanging_sign"
            region[sign_pos] = BlockState("minecraft:crimson_hanging_sign", rotation="8", attached="false")
        else:
            sign_pos, entity_id = (x, dispenser_y, z - 1), "minecraft:sign"
            region[sign_pos] = BlockState("minecraft:crimson_wall_sign", facing="north")
        region.tile_entities.append(_sign_entity(entity_id, *sign_pos, number))
        if disp.cleared == CLEARED:
            region[x, piston_y, z] = BlockState("minecraft:piston", facing="down")

    schematic = region.as_schematic(
        name="Stemlight playerless core", author="Stemlight",
        description=f"{L.size.length}x{L.size.width} core", mc_version=_DATA_VERSION,
    )
    schematic.save(path)
