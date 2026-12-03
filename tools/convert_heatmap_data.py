"""Converts src/Assets/heatmap_data.py into src/Assets/heatmap_data.npz.

Run from the repo root: python tools/convert_heatmap_data.py
The arrays keep their exact dtype and values (heatmap_array was a nested list of floats so it
is stored as the float64 array numpy makes from it)."""

import os
import sys

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from src.Assets import heatmap_data

ARRAY_NAMES = ("heatmap_array", "heatmap_array_xyz", "compressed_heatmap_array")


def main():
    arrays = {name: np.asarray(getattr(heatmap_data, name)) for name in ARRAY_NAMES}
    out_path = os.path.join(ROOT, "src", "Assets", "heatmap_data.npz")
    np.savez_compressed(out_path, **arrays)
    for name, array in arrays.items():
        print(f"{name}: {array.dtype} {array.shape}")
    print(f"wrote {out_path} ({os.path.getsize(out_path)} bytes)")


if __name__ == "__main__":
    main()
