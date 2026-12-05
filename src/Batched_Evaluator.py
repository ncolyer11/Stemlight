"""Scores many candidate crimson layouts at once with PyTorch (CPU or GPU).

A dispenser only ever touches the 5x5 patch of blocks around its target, and that patch's selection
chances are a fixed filter. Here every layout in a batch keeps its own foliage grid and all of them
are updated in the same tensor operations, firing by firing. It reproduces the update used by
Fast_Dispenser_Distribution._crimson_foliage_grid exactly (same maths, same order), just for B
layouts at a time. Needs torch, which is optional for the rest of the project."""

import numpy as np
import torch

from src.Assets.constants import CLEARED, FOLIAGE_PER_BM, NETHER_FOLIAGE_SEL_CACHE

PAD = 2  # a window reaches 2 blocks past its target


def _filter(dtype, device):
    """The 5x5 selection chances around a target, indexed [row offset + 2, col offset + 2]"""
    off = np.abs(np.arange(-PAD, PAD + 1))
    return torch.tensor(NETHER_FOLIAGE_SEL_CACHE[off[:, None], off[None, :]], dtype=dtype,
                        device=device)


def layouts_to_tensors(layouts, device=None):
    """Turns a list of layouts (each a list of Dispenser) into (rows, cols, cleared) tensors of
    shape (B, M). Every layout needs the same number of dispensers."""
    rows = torch.tensor([[d.row for d in layout] for layout in layouts], device=device)
    cols = torch.tensor([[d.col for d in layout] for layout in layouts], device=device)
    cleared = torch.tensor([[d.cleared == CLEARED for d in layout] for layout in layouts],
                           device=device)
    return rows, cols, cleared


def batch_crimson_grids(length, width, rows, cols, cycles, blocked_blocks=(), cleared=None,
                        dtype=torch.float64):
    """Foliage grids (B, length, width) and bone meal used (B,) for B layouts of M dispensers.

    rows, cols: integer tensors (B, M), dispensers fire in column order each cycle.
    cleared: optional bool tensor (B, M), True where a piston clears foliage on that dispenser."""
    device = rows.device
    batch, num_disps = rows.shape
    sel = _filter(dtype, device)

    # allowed[r, c] = 1 where a draw can land: on the platform and not a blocked block
    allowed = torch.zeros(length + 2 * PAD, width + 2 * PAD, dtype=dtype, device=device)
    allowed[PAD:PAD + length, PAD:PAD + width] = 1
    for blocked_row, blocked_col in blocked_blocks:
        allowed[PAD + blocked_row, PAD + blocked_col] = 0

    grid = torch.zeros(batch, length + 2 * PAD, width + 2 * PAD, dtype=dtype, device=device)
    bm_for_prod = torch.zeros(batch, dtype=dtype, device=device)

    arange = torch.arange(batch, device=device)
    batch_idx = arange[:, None, None]
    offsets = torch.arange(-PAD, PAD + 1, device=device)
    row_off = offsets[None, :, None]
    col_off = offsets[None, None, :]

    for _ in range(cycles):
        for m in range(num_disps):
            r = rows[:, m] + PAD
            c = cols[:, m] + PAD
            rr = r[:, None, None] + row_off          # (B, 5, 1)
            cc = c[:, None, None] + col_off          # (B, 1, 5)

            disp_chance = 1 - grid[arange, r, c]
            bm_for_prod += disp_chance

            # Selection chances in the window, zero off the platform and on blocked blocks
            window_sel = sel[None] * allowed[rr, cc]
            new_foliage = window_sel * disp_chance[:, None, None]
            # Don't double multiply the air chance above a selected dispenser
            new_foliage[:, PAD, PAD] = window_sel[:, PAD, PAD]

            window = grid[batch_idx, rr, cc]
            grid[batch_idx, rr, cc] = window + (1 - window) * new_foliage

        if cleared is not None:
            # Replicate triggering pistons to clear foliage on top of selected dispensers
            for m in range(num_disps):
                mask = cleared[:, m]
                grid[arange[mask], rows[mask, m] + PAD, cols[mask, m] + PAD] = 0

    return grid[:, PAD:PAD + length, PAD:PAD + width], bm_for_prod


def batch_calc_fung_dist(length, width, rows, cols, cycles, blocked_blocks=(), cleared=None,
                         dtype=torch.float64):
    """Crimson fungi per harvest and bone meal per fungus-equivalent cost for B layouts, the same
    two numbers fast_calc_fung_dist returns (each as a tensor of shape (B,))."""
    grid, bm_for_prod = batch_crimson_grids(length, width, rows, cols, cycles, blocked_blocks,
                                            cleared, dtype)
    total_foliage = grid.sum(dim=(1, 2))
    bm_from_compost = (8 / 9 * total_foliage) / FOLIAGE_PER_BM
    return total_foliage / 9, bm_for_prod - bm_from_compost
