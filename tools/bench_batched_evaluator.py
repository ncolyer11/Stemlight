"""Times the one-at-a-time crimson fitness against the batched torch version and the fused CUDA
kernel (if CuPy is installed), in 64 and 32 bit.
Run from the repo root: python tools/bench_batched_evaluator.py [length width num_disps cycles]"""
import random
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import numpy as np
import torch

from src import Fast_Dispenser_Distribution as fast
from src.Assets.constants import CRIMSON
from src.Assets.data_classes import Dispenser
from src.Batched_Evaluator import batch_calc_fung_dist, layouts_to_tensors

try:
    import cupy as cp
    from src.Fused_Evaluator import fused_calc_fung_dist
except ImportError:
    cp = None

BATCHES = (1000, 10000, 100000, 1000000)
DTYPES = (("f64", torch.float64, np.float64), ("f32", torch.float32, np.float32))


def sync(device):
    if device == "cuda":
        torch.cuda.synchronize()


def rate_of(func, batch, device, repeats=3):
    func()  # warm up (also compiles the fused kernel the first time)
    sync(device)
    best = float("inf")
    for _ in range(repeats):
        start = time.perf_counter()
        out = func()
        sync(device)
        best = min(best, time.perf_counter() - start)
    return batch / best, out


def main():
    length, width, num_disps, cycles = (int(a) for a in sys.argv[1:5]) if len(sys.argv) >= 5 \
        else (16, 16, 12, 5)
    rnd = random.Random(0)
    cells = [(r, c) for r in range(length) for c in range(width)]
    devices = ["cpu"] + (["cuda"] if torch.cuda.is_available() else [])

    for batch in BATCHES:
        base = [[Dispenser(r, c, i, 0) for i, (r, c) in enumerate(rnd.sample(cells, num_disps))]
                for _ in range(min(batch, 20000))]
        layouts = (base * (batch // len(base) + 1))[:batch]
        sample = layouts[:200]
        start = time.perf_counter()
        for layout in sample:
            fast.fast_calc_fung_dist(length, width, CRIMSON, layout, cycles, [])
        loop_rate = len(sample) / (time.perf_counter() - start)
        print(f"\n{length}x{width}, {num_disps} disps, {cycles} cycles, batch {batch}: "
              f"loop {loop_rate:,.0f} layouts/s")

        for device in devices:
            if device == "cpu" and batch > 100000:
                continue
            rows, cols, _ = layouts_to_tensors(layouts, device=device)
            ref = None
            for name, t_dtype, n_dtype in DTYPES:
                if batch <= 100000:  # the torch version's intermediates don't fit past this
                    rate, (fung, _) = rate_of(lambda: batch_calc_fung_dist(
                        length, width, rows, cols, cycles, dtype=t_dtype), batch, device)
                    if name == "f64":
                        ref = fung.double()
                    err = "" if name == "f64" else \
                        f", max rel error vs f64 {((fung.double() - ref).abs() / ref).max():.1e}"
                    print(f"  torch {device} {name}: {rate:>12,.0f} layouts/s "
                          f"({rate / loop_rate:,.0f}x loop){err}")
                elif name == "f64":
                    rate, (ref, _) = rate_of(lambda: fused_calc_fung_dist(
                        length, width, rows, cols, cycles, dtype=np.float64), batch, device)
                    ref = torch.as_tensor(ref, device="cuda")

                if device == "cuda" and cp is not None:
                    rate, (fung, _) = rate_of(lambda: fused_calc_fung_dist(
                        length, width, rows, cols, cycles, dtype=n_dtype), batch, device)
                    fung = torch.as_tensor(fung, device="cuda").double()
                    err = f"max rel error vs f64 {((fung - ref).abs() / ref).max():.1e}"
                    print(f"  fused cuda {name}: {rate:>10,.0f} layouts/s "
                          f"({rate / loop_rate:,.0f}x loop), {err}")
            del rows, cols
            if device == "cuda":
                torch.cuda.empty_cache()
    if cp is None:
        print("\n(CuPy isn't installed, so the fused kernel wasn't timed: pip install cupy-cuda12x)")


if __name__ == "__main__":
    main()
