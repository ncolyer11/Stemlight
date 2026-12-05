"""The same crimson fitness as Batched_Evaluator, as one fused CUDA kernel (needs CuPy).

Each GPU thread scores one whole layout, keeping its foliage grid in its own memory, so there is no
per-firing launch or memory traffic like the torch version has. Arrays go in and come out as CuPy
arrays (cupy.asarray(torch_tensor) and torch.as_tensor(cupy_array) share memory, no copy)."""

from pathlib import Path

import cupy as cp
import numpy as np

from src.Assets.constants import FOLIAGE_PER_BM, NETHER_FOLIAGE_SEL_CACHE

PAD = 2
THREADS = 128
_SOURCE = (Path(__file__).parent / "crimson_fused.cu").read_text()
_KERNELS = {}


def _kernel(length, width, dtype):
    key = (length, width, dtype)
    if key not in _KERNELS:
        real = "float" if dtype == np.float32 else "double"
        options = (f"-DREAL={real}", f"-DPL={length + 2 * PAD}", f"-DPW={width + 2 * PAD}",
                   f"-DFOLIAGE_PER_BM={FOLIAGE_PER_BM!r}")
        _KERNELS[key] = cp.RawKernel(_SOURCE, "crimson_fused", options=options)
    return _KERNELS[key]


def allowed_mask(length, width, blocked_blocks=()):
    """1 where a draw can land (on the platform, not blocked), padded by 2 on every side"""
    allowed = np.zeros((length + 2 * PAD, width + 2 * PAD), dtype=np.uint8)
    allowed[PAD:PAD + length, PAD:PAD + width] = 1
    for row, col in blocked_blocks:
        allowed[PAD + row, PAD + col] = 0
    return allowed


def fused_calc_fung_dist(length, width, rows, cols, cycles, blocked_blocks=(), cleared=None,
                         dtype=np.float32):
    """Crimson fungi per harvest and bone meal for B layouts, shapes (B, M) in, (B,) out.
    rows, cols: integer arrays on the GPU; cleared: optional bool array (B, M)."""
    dtype = np.dtype(dtype).type
    rows = cp.ascontiguousarray(cp.asarray(rows), dtype=cp.int32)
    cols = cp.ascontiguousarray(cp.asarray(cols), dtype=cp.int32)
    batch, num_disps = rows.shape
    cleared = cp.zeros((batch, num_disps), dtype=cp.uint8) if cleared is None \
        else cp.ascontiguousarray(cp.asarray(cleared), dtype=cp.uint8)

    off = np.abs(np.arange(-PAD, PAD + 1))
    sel = cp.asarray(NETHER_FOLIAGE_SEL_CACHE[off[:, None], off[None, :]].astype(dtype))
    allowed = cp.asarray(allowed_mask(length, width, blocked_blocks))
    out_fung = cp.empty(batch, dtype=dtype)
    out_bm = cp.empty(batch, dtype=dtype)

    blocks = (batch + THREADS - 1) // THREADS
    _kernel(length, width, dtype)((blocks,), (THREADS,),
                                  (rows, cols, cleared, np.int32(batch), np.int32(num_disps),
                                   np.int32(cycles), allowed, sel, out_fung, out_bm))
    return out_fung, out_bm
