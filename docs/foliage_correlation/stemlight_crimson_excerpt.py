"""The part of Stemlight's Fast_Dispenser_Distribution.py that this note discusses:
crimson nylium, no blocked blocks, no clearing pistons. Runnable on its own (needs numpy)."""

from collections import namedtuple

import numpy as np

Disp = namedtuple("Disp", "row col")  # a dispenser's target, in (row, col)
CRMS_FUNG_CHANCE = 11 / 99            # chance that a new crimson foliage block is a fungus

# Chance that a block at offset (|i|, |j|) from the target is picked at least once in one
# firing, s = 1 - (1 - k/81)^9 with k = (3 - |i|)(3 - |j|).
SEL = np.array([[1 - (1 - (3 - i) * (3 - j) / 81) ** 9 for j in range(3)] for i in range(3)])


def _build_windows(length, width, disp_coords):
    """Each dispenser's 5x5 window, clipped at the grid's edge, with its selection chances."""
    windows = []
    for disp in disp_coords:
        disp_row, disp_col = disp.row, disp.col
        row0, row1 = max(0, disp_row - 2), min(length, disp_row + 3)
        col0, col1 = max(0, disp_col - 2), min(width, disp_col + 3)

        row_off = np.abs(np.arange(row0, row1) - disp_row)
        col_off = np.abs(np.arange(col0, col1) - disp_col)
        sel_chance = SEL[row_off[:, None], col_off[None, :]]

        centre_row, centre_col = disp_row - row0, disp_col - col0
        windows.append((disp_row, disp_col, (slice(row0, row1), slice(col0, col1)), sel_chance,
                        centre_row, centre_col, sel_chance[centre_row, centre_col]))
    return windows


def _crimson_foliage_grid(length, width, disp_coords, cycles):
    """Chance each cell is filled (f_c), and the expected bone meal used."""
    foliage_grid = np.zeros((length, width))
    windows = _build_windows(length, width, disp_coords)

    bm_for_prod = 0.0
    for _ in range(cycles):
        for disp_row, disp_col, win, sel_chance, centre_row, centre_col, centre_sel in windows:
            disp_chance = 1 - foliage_grid[disp_row, disp_col]               # (repo line 66)
            bm_for_prod += disp_chance

            # Don't double multiply the air chance above a selected dispenser
            new_foliage = sel_chance * disp_chance                           # (repo line 70)
            new_foliage[centre_row, centre_col] = centre_sel                 # (repo line 71)
            window = foliage_grid[win]                                       # (repo line 72)
            window += (1 - window) * new_foliage                             # (repo line 73)

    return foliage_grid, bm_for_prod


def expected_fungi(length, width, disp_coords, cycles):
    """Expected crimson fungi per harvest and bone meal used, Stemlight's way."""
    grid, bm = _crimson_foliage_grid(length, width, disp_coords, cycles)
    return grid.sum() * CRMS_FUNG_CHANCE, bm


if __name__ == "__main__":
    # Example A of the note: 5x5, targets (2,2) then (1,3), 3 cycles -> 1.3322 fungi
    print(expected_fungi(5, 5, [Disp(2, 2), Disp(1, 3)], 3))
    # Example B: 6x5, targets (1,1), (2,3), (4,2), 4 cycles -> 1.9429 fungi
    print(expected_fungi(6, 5, [Disp(1, 1), Disp(2, 3), Disp(4, 2)], 4))
