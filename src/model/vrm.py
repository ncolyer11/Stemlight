import gzip
import itertools
import math
import time
import zlib
from collections import Counter

import numpy as np
import xlsxwriter
from litemapy import Schematic

from src.core.constants import (
    AVG_STEMS, BLOCK_TYPES, NT_MAX_HT, NT_MAX_RAD, NT_MAX_WD, TICKS_PER_HR
)
from src.core.data_classes import PlayerfulCoreOutput, Dimensions
from src.model import heatmap_loader


VALID_ENCODING_BLOCKS = {'minecraft:red_concrete', 'minecraft:blue_concrete',
                         'minecraft:cyan_concrete','minecraft:light_blue_concrete'}
STEMS_SHEET_IDX = 0
SHROOMS_SHEET_IDX = 1
WARTS_SHEET_IDX = 2  # No VRM, sheets 3 to 5 are VRM 1 to 3

def export_custom_heatmaps(p: Dimensions, des_fungi_grid, output_path: str = r"weighted_fungi_heatmap.xlsx",
                           cleared_cells=(), overhead_occluded_layers: int = 0):
    """
    Export the custom nether tree heatmap data, generated\n 
    from the dispenser placements, to an Excel file.
    Params:
    - p: Dimensions object containing the dimensions of the platform
    - des_fungi_grid: 2D array of the des fungi grid
    """
    try:
        outSheet = []
        outWorkbook = xlsxwriter.Workbook(output_path)
        start_time = time.time()
        
        from src.model.heatmaps import compute_custom_heatmap_grids

        hf = Dimensions(
            NT_MAX_RAD + p.length + NT_MAX_RAD,
            NT_MAX_RAD + p.width + NT_MAX_RAD
        )
        hf_grids = compute_custom_heatmap_grids(
            p.length, p.width, des_fungi_grid,
            cleared_cells=cleared_cells, overhead_occluded_layers=overhead_occluded_layers,
        )

        # Write data to Excel file for each block type
        y_range, z_range, x_range = range(NT_MAX_HT), range(hf.width), range(hf.length)
        for b, block_type in enumerate(BLOCK_TYPES):   # 0 = stems, 1 = shrooms, 2 = vrm0/warts
            outSheet.append(outWorkbook.add_worksheet(block_type))
            for y, z, x in itertools.product(y_range, z_range, x_range):
                col = z + (hf.width * x)
                row = NT_MAX_HT - 1 - y
                heatmap_data_point = hf_grids[b][x][z][y]
                outSheet[b].write(row, col, heatmap_data_point)
                        
        end_time = time.time()
        elapsed_time = end_time - start_time
        outWorkbook.close()
        return 0
    except Exception as e:
        return e

TRUNK_COL = NT_MAX_RAD * (NT_MAX_WD + 1)  # X = Z = 3, as col = X + NT_MAX_WD * Z
VRM_SHEETS = {"minecraft:red_concrete": WARTS_SHEET_IDX, "minecraft:blue_concrete": WARTS_SHEET_IDX + 1,
              "minecraft:cyan_concrete": WARTS_SHEET_IDX + 2, "minecraft:light_blue_concrete": WARTS_SHEET_IDX + 3}


def _chance_maps():
    """Each heatmap sheet as an array. Stem chances are whole 120ths (see TRUNK_DIST) but stored rounded to 5 places."""
    maps = np.array(heatmap_loader.heatmap_array, dtype=float)
    maps[STEMS_SHEET_IDX] = np.round(maps[STEMS_SHEET_IDX] * 120) / 120
    return maps


def hourly_drop_maps(growth_chance, disp_period, trunk_period, hat_period):
    """Long run hourly output of one fungus spot, for periods in whole game ticks.

    `growth_chance` is the chance that one firing grows the fungus into a tree.

    Assumptions:
    - all three clocks start together
    - on a shared tick, harvesting happens before the dispensers fire
    - at most one tree grows between two trunk harvests, as its layer 1 stem occupies the nylium
    - the trunk harvest clears the centre column (stems and the wart on top); the hat harvest clears
      every other position, which holds one block however many trees try to fill it before then

    Returns (trees per hour, drops per hour harvested from each position), the latter an array shaped
    like the heatmaps: [sheet, row, col].
    """
    cycle = math.lcm(disp_period, trunk_period, hat_period)
    tree_chances = {}  # per hat interval with a firing: {trunk window: chance}
    window = no_tree_yet = None
    for fire in range(0, cycle, disp_period):
        if fire // trunk_period != window:
            window, no_tree_yet = fire // trunk_period, 1.0
        by_window = tree_chances.setdefault(fire // hat_period, {})
        by_window[window] = by_window.get(window, 0.0) + no_tree_yet * growth_chance
        no_tree_yet *= 1.0 - growth_chance
    # the clocks repeat every `cycle`, so one cycle gives the long run rates
    per_hr = TICKS_PER_HR / cycle
    trees = per_hr * math.fsum(c for by_window in tree_chances.values() for c in by_window.values())
    chances = _chance_maps()
    # a hat position is empty at harvest only if every trunk window's tree missed it. Windows with the same
    # chance are raised to a power and equal intervals done once, as an interval can span thousands of windows
    intervals = Counter(frozenset(Counter(by_window.values()).items()) for by_window in tree_chances.values())
    hat = per_hr * sum(count * (1 - np.prod([(1 - chances * c) ** k for c, k in window_chances], axis=0))
                       for window_chances, count in intervals.items())
    return trees, np.where(np.arange(chances.shape[-1]) == TRUNK_COL, trees * chances, hat)

NYLIUM_BLOCKS = {"minecraft:crimson_nylium", "minecraft:warped_nylium"}


def _read_region_block_id(reg, x: int, y: int, z: int) -> str:
    """Return block ID at (x, y, z) across litemapy versions and mock regions."""
    try:
        blk = reg[x, y, z]
        bid = getattr(blk, "id", None) or getattr(blk, "blockid", None)
        if bid:
            return str(bid)
    except Exception:
        pass
    blk = reg.getblock(x, y, z)
    return str(getattr(blk, "id", None) or getattr(blk, "blockid", ""))


class SchematicLoadError(ValueError):
    """A file that can't be read as a .litematic schematic, with a message fit to show the user."""


def load_schematic(path: str) -> Schematic:
    """`Schematic.load` with every read/parse failure turned into one friendly `SchematicLoadError`."""
    try:
        return Schematic.load(path)
    except FileNotFoundError:
        raise SchematicLoadError("That file could not be found.") from None
    except PermissionError:
        raise SchematicLoadError("That file could not be opened (permission denied).") from None
    except (EOFError, zlib.error):
        raise SchematicLoadError("That file isn't a valid .litematic schematic. The file looks truncated or corrupted.") from None
    except OSError as exc:  # gzip.BadGzipFile and friends
        if "gzip" in str(exc).lower() or isinstance(exc, gzip.BadGzipFile):
            raise SchematicLoadError("That file isn't a valid .litematic schematic. It isn't a compressed Litematica file.") from None
        raise SchematicLoadError("That file isn't a valid .litematic schematic. The file could not be read.") from None
    except Exception:  # nbtlib / litemapy raise assorted types for malformed data
        raise SchematicLoadError("That file isn't a valid .litematic schematic. It doesn't contain readable Litematica data.") from None


def _validate_and_load_encoding_grid(path: str) -> list[tuple[int, int, int, int, int, str]]:
    """Validate an encoded 7x27x7 or 7x28x7 (center-nylium-base) NTF schematic and extract encoding blocks."""
    if not path:
        return []
    schem = load_schematic(path)
    regions = list(getattr(schem, "regions", {}).values())
    if not regions:
        raise ValueError("Invalid schematic: no regions found in the .litematic file.")
    reg = regions[0]

    Xrange = list(reg.xrange())
    Yrange = list(reg.yrange())
    Zrange = list(reg.zrange())
    if not Xrange or not Yrange or not Zrange:
        raise ValueError("Invalid schematic: empty region bounds.")

    x_len, y_len, z_len = len(Xrange), len(Yrange), len(Zrange)
    if x_len != NT_MAX_WD or z_len != NT_MAX_WD or y_len not in (NT_MAX_HT, NT_MAX_HT + 1):
        raise ValueError(
            f"Invalid schematic dimensions {x_len}x{y_len}x{z_len} (X x Y x Z): "
            f"expected {NT_MAX_WD}x{NT_MAX_HT}x{NT_MAX_WD} (above nylium) or "
            f"{NT_MAX_WD}x{NT_MAX_HT + 1}x{NT_MAX_WD} (including center nylium at base)."
        )

    min_x, min_y, min_z = min(Xrange), min(Yrange), min(Zrange)
    has_base_nylium_layer = y_len == NT_MAX_HT + 1
    if has_base_nylium_layer:
        center_bid = _read_region_block_id(reg, min_x + NT_MAX_RAD, min_y, min_z + NT_MAX_RAD)
        if center_bid not in NYLIUM_BLOCKS:
            raise ValueError(
                "Invalid 7x28x7 schematic: missing Crimson or Warped Nylium at center base position (3, 0, 3)."
            )

    encoded_blocks: list[tuple[int, int, int, int, int, str]] = []
    for y in Yrange:
        Y_raw = y - min_y
        if has_base_nylium_layer:
            if Y_raw == 0:
                continue
            Y = Y_raw - 1
        else:
            Y = Y_raw
        row = NT_MAX_HT - 1 - Y
        for x in Xrange:
            X = x - min_x
            for z in Zrange:
                Z = z - min_z
                bid = _read_region_block_id(reg, x, y, z)
                if bid in NYLIUM_BLOCKS:
                    raise ValueError(
                        "Invalid schematic: unexpected Nylium inside the 7x27x7 concrete encoding volume "
                        "(check bottom Y alignment)."
                    )
                if bid in VALID_ENCODING_BLOCKS:
                    col = X + (NT_MAX_WD * Z)
                    encoded_blocks.append((X, Y, Z, row, col, bid))

    if not encoded_blocks:
        raise ValueError(
            "Invalid schematic: missing encoded concrete blocks "
            "(red, blue, cyan, or light blue concrete) in the 7x27x7 encoding volume."
        )
    return encoded_blocks


def schem_layout_to_rates_data(path, drop_maps=None, layer2_dispenser=False):
    """Decode a 7x27x7 or 7x28x7 (XYZ) encoded layout .litematic and total its stems, shroomlights and wart
    blocks from `drop_maps` (see hourly_drop_maps; per tree if omitted), then each as a share of harvesting
    every position (warts against VRM 0, so VRM layouts can exceed 100%). A layer 2 dispenser takes the
    place of the stem above the fungus."""
    if not path:
        return 0, 0, 0, 0, 0, 0
    maps = _chance_maps() if drop_maps is None else drop_maps
    totals = ([], [], [])
    for _X, Y, _Z, row, col, blockid in _validate_and_load_encoding_grid(path):
        if layer2_dispenser and col == TRUNK_COL and Y == 1:
            continue
        for total, sheet in zip(totals, (STEMS_SHEET_IDX, SHROOMS_SHEET_IDX, VRM_SHEETS[blockid])):
            total.append(maps[sheet, row, col])
    sums = [math.fsum(total) for total in totals]
    # Against the heatmaps' own totals: they're rounded, so AVG_SHROOMS and AVG_WARTS would put a full layout
    # slightly over or under 100%
    fulls = [math.fsum(maps[sheet].flat) for sheet in (STEMS_SHEET_IDX, SHROOMS_SHEET_IDX, WARTS_SHEET_IDX)]
    return (*sums, *(part / full if full else 0.0 for part, full in zip(sums, fulls)))

def get_cell_value(sheet_name: int, row_number: int, column_number: int) -> float:
    """
    Return the value of the cell at the given row and column in the given sheet.
    """
    return heatmap_loader.heatmap_array[sheet_name][row_number][column_number]

def schem_layout_to_efficiency_and_vrms(path: str | None) -> PlayerfulCoreOutput:
    """
    A helper function that takes an input of a 7x27x7 or 7x28x7 (XYZ) schematic in the .litematic format, representing the blocks a
    given nether tree farm layout harvests per cycle, and decodes the 3D data inside that file to compare it to
    pre-calculated heatmaps in a python array to work out the average stems, shroomlights and wart blocks harvested per
    cycle for that nether tree farm layout.
    For more info on how this & the heatmaps were made visit the huge fungi huggers discord: https://discord.gg/EKKkyfcPPV

    The efficiencies are fractions of what a layout harvesting every position without VRM gets, so only wart
    blocks can go above 1 (VRM positions yield more than that). All values are returned unrounded.
    """
    start_time = time.time()
    out = PlayerfulCoreOutput(0, 0, 0, 0, 0, 0, 0, 0, 0, 0)
    if not path:
        return out

    encoded_blocks = _validate_and_load_encoding_grid(path)
    stem_values, shroom_values, wart_values = [], [], []
    for _X, _Y, _Z, row, col, blockid in encoded_blocks:
        if blockid == "minecraft:red_concrete":  # vrm 0
            vrm = 2
            if get_cell_value(vrm, row, col) > 0:
                out.vrm0s += 1
        elif blockid == "minecraft:blue_concrete":  # vrm 1
            vrm = 3
            if get_cell_value(vrm, row, col) > 0:
                out.vrm1s += 1
        elif blockid == "minecraft:cyan_concrete":  # vrm 2
            vrm = 4
            if get_cell_value(vrm, row, col) > 0:
                out.vrm2s += 1
        elif blockid == "minecraft:light_blue_concrete":  # vrm 3
            vrm = 5
            if get_cell_value(vrm, row, col) > 0:
                out.vrm3s += 1
        else:
            continue
        stem_values.append(get_cell_value(STEMS_SHEET_IDX, row, col))
        shroom_values.append(get_cell_value(SHROOMS_SHEET_IDX, row, col))
        wart_values.append(get_cell_value(vrm, row, col))

    # calculating average stem, shroomlight and wart block values
    # Stem chances are whole 120ths (see TRUNK_DIST) but the heatmap stores them rounded to 5 places,
    # so recover the real values, which add up to exactly AVG_STEMS
    out.avg_stems = sum(round(float(value) * 120) for value in stem_values) / 120  # exact 120ths
    # fsum doesn't depend on the order of the blocks, so a full layout matches the maximum exactly
    out.avg_shrooms = math.fsum(shroom_values)
    out.avg_warts = math.fsum(wart_values)

    # The shroomlight and wart block heatmaps are rounded too, so compare them against their own totals
    # rather than AVG_SHROOMS and AVG_WARTS, which would put a full layout slightly over or under 100%
    out.stems_effic = out.avg_stems / AVG_STEMS
    out.shrooms_effic = out.avg_shrooms / math.fsum(heatmap_loader.heatmap_array[SHROOMS_SHEET_IDX].flat)
    out.wb_per_fungus = out.avg_warts / math.fsum(heatmap_loader.heatmap_array[WARTS_SHEET_IDX].flat)
    # wart blocks max doesn't take into account vrm and the actual max warts including VRM is around 82 but that's infeasible in reality

    return out

def create_dispenser_distribution(size):
    """Create the dispenser distribution matrix for foliage generated after bone-mealing nylium.
    \n Note that the matrix is padded with 0's surrounding the centred distribution for sizes > 5"""
    # [P1 Eq. 1 (eq:p)] Selection probabilities s_d(x) = 1 - (1 - p_d(x))^9 around a centred dispenser on a 5x5 grid of nylium
    sp = [
        0.10577931226910778, 0.20149313967509574,
        0.28798973593014715, 0.3660553272880777,
        0.4997510328685407, 0.6535605838853813
    ]
    
    dist_5x5 = np.array([
        [sp[0], sp[1], sp[2], sp[1], sp[0]],
        [sp[1], sp[3], sp[4], sp[3], sp[1]],
        [sp[2], sp[4], sp[5], sp[4], sp[2]],
        [sp[1], sp[3], sp[4], sp[3], sp[1]],
        [sp[0], sp[1], sp[2], sp[1], sp[0]],
    ])
    
    padded_dist = np.zeros((size, size))
    # Find the start indices for centering the 5x5 matrix within the SIZE x SIZE matrix
    offset = (size - 5) // 2
    # Insert the 5x5 matrix into the SIZE x SIZE matrix
    padded_dist[offset:offset+5, offset:offset+5] = dist_5x5
    
    return padded_dist
