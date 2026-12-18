import os
import tkinter as tk
from src.core.constants import (
    CRIMSON,
    DEFAULT_OPTIMISER,
    DEFAULT_SOLVER,
    UNCONSTRAINED_WB_PER_FUNGUS,
)
from src.core.data_classes import (
    Dimensions,
    PlayerlessCore,
)
from PIL import (
    Image,
    ImageFont,
    ImageTk,
)
from typing import Tuple
from src.core.settings import resource_path
from .constants import (
    DEFAULT_RUN_TIME,
    DEFAULT_SIDE_LEN,
    MAX_RT_SLIDER,
    NET_BM_DEFAULT,
    _PKG_ROOT,
)


def format_efficiency_label(effic: float) -> str:
    """Format blast chamber efficiency cleanly as a percentage label."""
    pct = effic * 100.0
    if abs(pct - round(pct)) < 1e-6:
        return f"{int(round(pct))}%"
    return f"{pct:.1f}%"


def parse_efficiency_label(label: str) -> float:
    """Parse percentage string such as '85%' into a 0..1 float."""
    cleaned = str(label).strip().rstrip("%").strip()
    return max(0.0, min(1.0, float(cleaned) / 100.0))


def decompose_run_time(seconds: int) -> Tuple[int, str]:
    """Choose a fitting (1..60 value, unit) pair for a duration in seconds."""
    sec = max(1, int(seconds))
    if sec >= 3600 and sec % 3600 == 0 and sec // 3600 <= MAX_RT_SLIDER:
        return sec // 3600, "hr"
    if sec >= 60 and sec % 60 == 0 and sec // 60 <= MAX_RT_SLIDER:
        return sec // 60, "min"
    if sec <= MAX_RT_SLIDER:
        return sec, "s"
    if sec > MAX_RT_SLIDER * 60:
        return max(1, min(MAX_RT_SLIDER, int(round(sec / 3600.0)))), "hr"
    return max(1, min(MAX_RT_SLIDER, int(round(sec / 60.0)))), "min"


def _load_badge_font(font_px: int):
    """Load a crisp TrueType font at >=13px for tile badges, with Pillow fallback."""
    size = max(13, int(font_px))
    for candidate in (
        "DejaVuSans-Bold.ttf",
        "DejaVuSans.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "seguisb.ttf",
        "segoeui.ttf",
        "arialbd.ttf",
        "arial.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    ):
        try:
            return ImageFont.truetype(candidate, size)
        except Exception:
            continue
    try:
        return ImageFont.load_default(size=size)
    except TypeError:
        return ImageFont.load_default()


def build_default_core() -> PlayerlessCore:
    """Build a fresh default Crimson PlayerlessCore layout."""
    return PlayerlessCore(
        num_disps=0,
        disp_coords=[],
        size=Dimensions(DEFAULT_SIDE_LEN, DEFAULT_SIDE_LEN),
        nylium_type=CRIMSON,
        cycles=1,
        blocked_blocks=[],
        wb_per_fungus=UNCONSTRAINED_WB_PER_FUNGUS,
        blast_chamber_effic=0.65,  # the default for platforms wider than 2
        run_time=DEFAULT_RUN_TIME,
        additional_property=False,
        solver_type=DEFAULT_SOLVER,
        optimiser_mode=DEFAULT_OPTIMISER,
        min_net_bm=None,  # off at the start; the entry still opens at NET_BM_DEFAULT when it is switched on
    )


def _resolve_asset_path(rel_path: str) -> str:
    """Resolve an asset path robustly regardless of current working directory."""
    candidate = resource_path(rel_path)
    if os.path.exists(candidate):
        return candidate
    fallback = os.path.join(_PKG_ROOT, rel_path)
    if os.path.exists(fallback):
        return fallback
    return candidate


def _create_tk_photo(file_path: str, master=None):
    """Create tk.PhotoImage bound to master, falling back cleanly if a mock rejects kwargs."""
    if master is not None:
        try:
            return tk.PhotoImage(file=file_path, master=master)
        except TypeError:
            pass
    return tk.PhotoImage(file=file_path)


def _create_pil_photo(pil_img: Image.Image, master=None):
    """Create ImageTk.PhotoImage bound to master, falling back cleanly if a mock rejects kwargs."""
    if master is not None:
        try:
            return ImageTk.PhotoImage(pil_img, master=master)
        except TypeError:
            pass
    return ImageTk.PhotoImage(pil_img)
