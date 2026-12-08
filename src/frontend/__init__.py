"""Calculates distribution of fungus, and bone meal usage,
for a given grid of nylium, and placement and fire order of dispensers."""

import threading
import time
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from PIL import ImageTk
from src.assets.constants import CLEARED, UNCLEARED

from .constants import *  # noqa: F401,F403  (public constants)
from .constants import (
    _BNB_FAMILY,
    CLEARED_SUMMARY,
    _CLEARING_NOTE,
    _INFO_MESSAGE,
    _LANCZOS,
    _NEAREST,
    _OPTIMISER_KEY_ORDER,
    _OPTIMISER_LABEL_TO_KEY,
    _PKG_ROOT,
    _RT_UNITS,
    _RT_UNIT_SECONDS,
    _SOLVER_KEY_ORDER,
    _SOLVER_LABEL_TO_KEY,
    _TILE_TEXTURE_PATHS,
)
from .utils import (
    format_efficiency_label,
    parse_efficiency_label,
    decompose_run_time,
    _load_badge_font,
    build_default_core,
    _resolve_asset_path,
    _create_tk_photo,
    _create_pil_photo,
)
from .widgets import SlideSwitch
from .app import PlayerlessCoreToolsApp
from .entry import mount, start

# Preserve legacy class alias
App = PlayerlessCoreToolsApp
