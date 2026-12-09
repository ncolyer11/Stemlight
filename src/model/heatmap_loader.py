"""Loads the huge fungus block heatmaps from heatmap_data.npz.

This exposes the same names as the old heatmap_data.py module (heatmap_array,
heatmap_array_xyz and compressed_heatmap_array) but reads them from a compressed numpy file
instead of parsing thousands of lines of python source at startup. Regenerate the .npz with
tools/convert_heatmap_data.py.

heatmap_array used to be a nested list, it's now an ndarray with the same shape and values, so
heatmap_array[sheet][row][col] still works (it just returns a numpy float).

It resolves its own path (rather than using settings.resource_path), so it needs nothing else from the app."""

import os
import sys

import numpy as np

HEATMAP_FILE_NAME = "heatmap_data.npz"


def _find_heatmap_file():
    """Look next to this file first, then in PyInstaller's extraction folder"""
    candidates = [os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets", HEATMAP_FILE_NAME)]
    bundle_dir = getattr(sys, "_MEIPASS", None)
    if bundle_dir is not None:
        candidates.append(os.path.join(bundle_dir, "src", "assets", HEATMAP_FILE_NAME))
    for path in candidates:
        if os.path.isfile(path):
            return path
    raise FileNotFoundError(f"Couldn't find {HEATMAP_FILE_NAME}, looked in: {candidates}")


with np.load(_find_heatmap_file()) as _data:
    heatmap_array = _data["heatmap_array"]
    heatmap_array_xyz = _data["heatmap_array_xyz"]
    compressed_heatmap_array = _data["compressed_heatmap_array"]
