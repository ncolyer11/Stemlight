"""Build a litematic of a playerless core: the nylium platform with its dispensers underneath.

Axes match the heatmaps: length runs along X (east) and width along Z (south), so north is -Z.
From the bottom up: [hanging signs, only if needed], dispensers and their signs, platform and stat
signs, blocked blocks (on netherrack), then clearing pistons above a block of air.
"""
from dataclasses import replace
from typing import List

from litemapy import BlockState, Region, TileEntity
import numpy as np
from nbtlib import Byte, Compound, Int, String
from nbtlib import List as NbtList

from src.assets.constants import CLEARED, SOLVER_LIGHT, WARPED
from src.assets.data_classes import PlayerlessCore
from src.backend.discovery import compute_fixed_firing_prefix
from src.backend.foliage import calculate_fungus_distribution
from src.backend.heatmaps import compute_custom_heatmap_grids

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


def stat_sign_lines(L: PlayerlessCore) -> List[List[str]]:
    """The text of the two signs summing up what the core makes over all its cycles."""
    try:
        data = calculate_fungus_distribution(L)
    except ValueError:  # the chosen foliage model can't do this grid, but Light can
        data = calculate_fungus_distribution(replace(L, solver_type=SOLVER_LIGHT))
    fungi = data.total_des_fungi
    stems, shrooms, warts = np.sum(compute_custom_heatmap_grids(
        L.size.length, L.size.width, np.sum(data.disp_des_fungi_grids, axis=(0, 1)))[:3], axis=(1, 2, 3))
    per_fungus = data.bm_for_prod / fungi if fungi > 1e-12 else 0.0
    def _six(value: float) -> str:  # 6 significant figures
        return f"{value:#.6g}"

    return [
        # "BM/fung", as "BM/fungus" and 6 figures are too wide for a sign
        [f"Cycles: {L.cycles}", f"Fungi: {_six(fungi)}", f"BM/fung: {_six(per_fungus)}", ""],
        [f"Warts: {_six(warts * L.blast_chamber_effic)}", f"Stems: {_six(stems)}", f"Shrooms: {_six(shrooms)}", ""],
    ]


def _sign_entity(entity_id: str, x: int, y: int, z: int, lines: List[str]) -> TileEntity:
    def _text(lines):
        return Compound({
            "messages": NbtList[String]([String(f'{{"text":"{line}"}}') for line in lines]),
            "color": String("white"),
            "has_glowing_text": Byte(1),
        })

    return TileEntity(Compound({
        "id": String(entity_id),
        "x": Int(x), "y": Int(y), "z": Int(z),
        "is_waxed": Byte(1),
        "front_text": _text(lines),
        "back_text": _text(["", "", "", ""]),
    }))


def _full_dispenser_entity(x: int, y: int, z: int) -> TileEntity:
    """A dispenser holding a stack of bone meal in each of its 9 slots."""
    return TileEntity(Compound({
        "id": String("minecraft:dispenser"),
        "x": Int(x), "y": Int(y), "z": Int(z),
        "Items": NbtList[Compound]([
            Compound({"Slot": Byte(slot), "id": String("minecraft:bone_meal"), "Count": Byte(64)})
            for slot in range(9)
        ]),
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
    dispenser_y, platform_y, blocked_y, piston_y = base, base + 1, base + 2, base + 3
    blocked = {(int(b[0]), int(b[1])) for b in L.blocked_blocks}
    if any(d.cleared == CLEARED for d in ordered):
        height = piston_y + 1
    else:
        height = (blocked_y if blocked else platform_y) + 1
    north = 1  # one spare row along Z for the signs on the northern edge
    south = 1 if L.size.length == 1 else 0  # nowhere else for the second stat sign

    region = Region(0, 0, 0, L.size.length, height, north + L.size.width + south)
    nylium = BlockState("minecraft:warped_nylium" if L.nylium_type == WARPED else "minecraft:crimson_nylium")
    for row in range(L.size.length):
        for col in range(L.size.width):
            if (row, col) in blocked:
                region[row, platform_y, col + north] = BlockState("minecraft:netherrack")
                region[row, blocked_y, col + north] = BlockState("minecraft:black_concrete")
            else:
                region[row, platform_y, col + north] = nylium

    def _place_sign(pos, block, entity_id, lines):
        region[pos] = block
        region.tile_entities.append(_sign_entity(entity_id, *pos, lines))

    for disp, number in zip(ordered, numbers):
        x, z = disp.row, disp.col + north
        region[x, dispenser_y, z] = BlockState("minecraft:dispenser", facing="up")
        region.tile_entities.append(_full_dispenser_entity(x, dispenser_y, z))
        lines = ["", str(number), "", ""]
        if (disp.row, disp.col - 1) in cells:
            _place_sign((x, dispenser_y - 1, z),
                        BlockState("minecraft:dark_oak_hanging_sign", rotation="8", attached="false"),
                        "minecraft:hanging_sign", lines)
        else:
            _place_sign((x, dispenser_y, z - 1), BlockState("minecraft:dark_oak_wall_sign", facing="north"),
                        "minecraft:sign", lines)
        if disp.cleared == CLEARED:
            region[x, piston_y, z] = BlockState("minecraft:piston", facing="down")

    # on the side of the platform: read from the north, east is on the left
    first, second = stat_sign_lines(L)
    north_facing = BlockState("minecraft:dark_oak_wall_sign", facing="north")
    if south:
        _place_sign((0, platform_y, 0), north_facing, "minecraft:sign", first)
        _place_sign((0, platform_y, north + L.size.width),
                    BlockState("minecraft:dark_oak_wall_sign", facing="south"), "minecraft:sign", second)
    else:
        _place_sign((1, platform_y, 0), north_facing, "minecraft:sign", first)
        _place_sign((0, platform_y, 0), north_facing, "minecraft:sign", second)

    schematic = region.as_schematic(
        name="Stemlight playerless core", author="Stemlight",
        description=f"{L.size.length}x{L.size.width} core", mc_version=_DATA_VERSION,
    )
    schematic.save(path)
