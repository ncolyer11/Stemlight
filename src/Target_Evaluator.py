"""Crimson fitness for many layouts at once that only tracks the dispensers' target cells.

A dispenser's window only ever changes foliage inside the 5x5 patch around its target, and the only
foliage that feeds back into later firings is the chance that each *target* is still empty. So the
firings can be simulated on M numbers per layout (one per dispenser), recording the chance each
dispenser actually fired. Every other cell's final value is then a product over those firings:
    1 - f_c = prod over firings (1 - a * s(c - target)),
and a dispenser's own target uses (1 - s_centre) for each of its own firings with no 'a' factor.
Gives the same numbers as Fast_Dispenser_Distribution._crimson_foliage_grid (crimson only)."""

import numpy as np
import torch

from src.Assets.constants import FOLIAGE_PER_BM, NETHER_FOLIAGE_SEL_CACHE

PAD = 2


def target_calc_fung_dist(length, width, rows, cols, cycles, blocked_blocks=(), cleared=None,
                          dtype=torch.float64, per_cycle=False):
    """Fungi per harvest and bone meal for B layouts (rows, cols: integer tensors (B, M)),
    returned as two tensors of shape (B,). Dispensers fire in column order each cycle.
    With per_cycle=True the results have shape (B, cycles): entry k is the result for harvesting
    after k + 1 cycles (not available together with cleared)."""
    if per_cycle and cleared is not None:
        raise ValueError("per_cycle does not support cleared targets")
    device = rows.device
    batch, num_disps = rows.shape
    off = np.abs(np.arange(-PAD, PAD + 1))
    sel = torch.tensor(NETHER_FOLIAGE_SEL_CACHE[off[:, None], off[None, :]], dtype=dtype,
                       device=device)

    allowed = torch.zeros(length + 2 * PAD, width + 2 * PAD, dtype=dtype, device=device)
    allowed[PAD:PAD + length, PAD:PAD + width] = 1
    for blocked_row, blocked_col in blocked_blocks:
        allowed[PAD + blocked_row, PAD + blocked_col] = 0

    # coupling[b, d, e]: chance one firing of dispenser d selects dispenser e's target
    d_row = rows[:, None, :] - rows[:, :, None]
    d_col = cols[:, None, :] - cols[:, :, None]
    near = (d_row.abs() <= PAD) & (d_col.abs() <= PAD)
    eye = torch.eye(num_disps, dtype=torch.bool, device=device)[None]
    target_ok = allowed[rows + PAD, cols + PAD]                       # (B, M) target not blocked
    coupling = sel[(d_row.clamp(-PAD, PAD) + PAD), (d_col.clamp(-PAD, PAD) + PAD)]
    coupling = coupling * (near & ~eye) * target_ok[:, None, :]
    centre = sel[PAD, PAD] * target_ok                                # (B, M)

    f = torch.zeros(batch, num_disps, dtype=dtype, device=device)
    a_all = torch.empty(batch, cycles, num_disps, dtype=dtype, device=device)
    bm_for_prod = torch.zeros(batch, dtype=dtype, device=device)
    keep = None if cleared is None else (~cleared).to(dtype)

    for k in range(cycles):
        for d in range(num_disps):
            a = 1 - f[:, d]                                           # chance it fires
            a_all[:, k, d] = a
            bm_for_prod += a
            new = a[:, None] * coupling[:, d, :]
            new[:, d] = centre[:, d]                                  # don't double multiply
            f = f + (1 - f) * new
        if keep is not None:
            f = f * keep

    # Every cell's final value, as a product over all firings that could have selected it
    cell_rows = torch.arange(length, device=device).repeat_interleave(width)       # (N,)
    cell_cols = torch.arange(width, device=device).repeat(length)
    c_row = cell_rows[None, :, None] - rows[:, None, :]                            # (B, N, M)
    c_col = cell_cols[None, :, None] - cols[:, None, :]
    cell_near = (c_row.abs() <= PAD) & (c_col.abs() <= PAD)
    cell_sel = sel[(c_row.clamp(-PAD, PAD) + PAD), (c_col.clamp(-PAD, PAD) + PAD)]
    cell_ok = allowed[cell_rows + PAD, cell_cols + PAD]                             # (N,)
    cell_sel = cell_sel * cell_near * cell_ok[None, :, None]
    own = (c_row == 0) & (c_col == 0)                                               # (B, N, M)

    x = a_all[:, None, :, :] * cell_sel[:, :, None, :]                              # (B, N, K, M)
    x = torch.where(own[:, :, None, :], (centre[:, None, None, :] * 1).expand_as(x), x)
    log_terms = torch.log1p(-x).sum(dim=3)                                          # (B, N, K)
    if per_cycle:
        f_cell = 1 - torch.exp(torch.cumsum(log_terms, dim=2))                      # (B, N, K)
        total = f_cell.sum(dim=1)                                                   # (B, K)
        bm_used = torch.cumsum(a_all.sum(dim=2), dim=1)                             # (B, K)
        return total / 9, bm_used - (8 / 9 * total) / FOLIAGE_PER_BM
    f_cell = 1 - torch.exp(log_terms.sum(dim=2))
    if cleared is not None:
        f_cell = f_cell * (1 - (own & cleared[:, None, :]).any(dim=2).to(dtype))
    total = f_cell.sum(dim=1)
    return total / 9, bm_for_prod - (8 / 9 * total) / FOLIAGE_PER_BM
