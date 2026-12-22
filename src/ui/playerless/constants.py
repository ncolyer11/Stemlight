import sys
import os
from PIL import Image
from src.ui.common.helpers import get_font_scale_factor
from src.core.constants import (
    OPTIMISER_BNB,
    OPTIMISER_BRUTE,
    OPTIMISER_BRUTE_CLEARED_NAME,
    OPTIMISER_DISPLAY_NAMES,
    OPTIMISER_SA,
    SOLVER_DISPLAY_NAMES,
    SOLVER_EXACT,
    SOLVER_KIRKWOOD,
    SOLVER_LIGHT,
    WARTS_PER_BM,
)
from src import i18n as _i18n
from src.ui.common import colours


#################
### CONSTANTS ###
#################

DEFAULT_RUN_TIME = 5
DEFAULT_SIDE_LEN = 5
MAX_SIDE_LEN = 11
SLIDER_MAX_CYCLES = 20
MAX_CYCLES = 20
MAX_RT_SLIDER = 60
DEFAULT_DP = 2
GALLERY_PAGE_SIZE = 24
_RT_UNIT_SECONDS = {"s": 1, "min": 60, "hr": 3600}
_RT_UNITS = ("s", "min", "hr")
DP = 5


WDTH = 62
HGHT = 31
RAD = 15
SWITCH_BASE_W = WDTH
SWITCH_BASE_H = HGHT
SWITCH_BASE_R = RAD
NATIVE_TILE_PX = 54
# Size of a grid tile at 100% zoom, before the UI scale is applied
DEFAULT_TILE_PX = 62
MIN_TILE_PX = 28
# Linux fonts run wider than Segoe UI, so the right pane needs a little more room there
RIGHT_PANE_BASE_W = 450 if sys.platform.startswith("win") else 457


def right_pane_width(ui_scale: float) -> int:
    """Windows' larger text sizes need the pane widened with them to keep the dropdowns readable."""
    grow = max(1.0, get_font_scale_factor() / 1.25) if sys.platform.startswith("win") else 1.0
    return int(round(RIGHT_PANE_BASE_W * ui_scale * grow))
WB_THRESHOLD_MIN = 20.0
NET_BM_SLIDER_MIN = -10.0
NET_BM_SLIDER_MAX = 10.0
NET_BM_SLIDER_STEP = 0.05
NET_BM_DEFAULT = 1.0
BM_SLIDER_MIN = NET_BM_SLIDER_MIN
BM_SLIDER_MAX = NET_BM_SLIDER_MAX
BM_SLIDER_STEP = NET_BM_SLIDER_STEP
WB_THRESHOLD_MAX = round(10.0 * WARTS_PER_BM, 2)
UNCONSTRAINED_WB_THRESHOLD = 10_000.0

CARD_BORDER = colours.bg_widget
CARD_BG = colours.off_black
HEADER_BG = colours.dark_blue_grey
MUTED_FG = "#B5B5B5"
DISABLED_FG = "#7A7A7A"
BTN_DARK_FG = "#111111"

_TILE_TEXTURE_PATHS = {
    "dispenser": "src/assets/images/sprites/dispenser.png",
    "cleared": "src/assets/images/sprites/cleared_dispenser.png",
    "crimson": "src/assets/images/sprites/crimson_nylium.png",
    "warped": "src/assets/images/sprites/warped_nylium.png",
    "blocked": "src/assets/images/sprites/blocked_block.png",
}
_PKG_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

_SOLVER_KEY_ORDER = [SOLVER_KIRKWOOD, SOLVER_LIGHT, SOLVER_EXACT]
_OPTIMISER_KEY_ORDER = [OPTIMISER_BNB, OPTIMISER_SA, OPTIMISER_BRUTE]
_SOLVER_LABEL_TO_KEY = {SOLVER_DISPLAY_NAMES[k]: k for k in _SOLVER_KEY_ORDER}
_OPTIMISER_LABEL_TO_KEY = {OPTIMISER_DISPLAY_NAMES[k]: k for k in _OPTIMISER_KEY_ORDER}
_OPTIMISER_LABEL_TO_KEY[OPTIMISER_BRUTE_CLEARED_NAME] = OPTIMISER_BRUTE
_BNB_FAMILY = (OPTIMISER_BNB, OPTIMISER_BRUTE)

_INFO_MESSAGE = (
    "This tool evaluates and optimises dispenser placement and firing order on a platform of nylium "
    "to maximise fungus production while meeting a minimum Net Bone Meal buffer."
)
CLEARED_SUMMARY = (
    "A piston clears the foliage off a cleared dispenser's nylium between cycles.\n"
    'On the edge (a side touching the border), a growth dispenser fits beside it. A fungus that '
    'generates there has a 40% chance to grow, and its stem then jams the clearing piston until the core '
    'resets.\n'
    "Inside the platform there's no room for one, so it never jams, but its fungi never grow."
)
_CLEARING_NOTE = (
    'Cleared dispensers\n'
    '\n'
    "A piston clears the foliage off a cleared dispenser's nylium between cycles, so it can produce "
    'again.\n'
    '\n'
    "On the edge (a side touching the platform's border), a growth dispenser fits beside it. A fungus "
    'that generates there has a 40% chance to grow each cycle, and its stem then jams the clearing '
    'piston, so that dispenser produces nothing more until the core resets after the last cycle.\n'
    '\n'
    "Inside the platform there's no room for a growth dispenser, so it never jams, but its fungi never "
    'grow either. Everything it produces is composted.\n'
    '\n'
    'Wart blocks from grown fungi filling nearby gaps are covered by the Wart Occlusion & Jamming option in the '
    'Config menu. Not modelled yet: blocked blocks beside a cleared dispenser.\n'
    '\n'
    'On Warped nylium, cleared dispensers follow the same rule: no fungus stays on the block, inside ones add '
    'nothing, and edge ones get a 40% growth chance each cycle.'
)
# Dropdown labels are shown translated; accept both English and translated text when mapping back.
_SOLVER_LABEL_TO_KEY.update({_i18n.tr(SOLVER_DISPLAY_NAMES[k]): k for k in _SOLVER_KEY_ORDER})
_OPTIMISER_LABEL_TO_KEY.update({_i18n.tr(OPTIMISER_DISPLAY_NAMES[k]): k for k in _OPTIMISER_KEY_ORDER})

_NEAREST = getattr(getattr(Image, "Resampling", Image), "NEAREST", Image.NEAREST)
_LANCZOS = getattr(getattr(Image, "Resampling", Image), "LANCZOS", Image.LANCZOS)
LIVE_BUTTON_BG = "#B48CF2"
CANCEL_CONFIRM_SEC = 5.0  # how long a first click on Cancel waits for the second
TRACE_MS = 100  # how often the live view's graph notes where the search is
CANCEL_PROMPT = "Click Cancel again to stop (Shift+click skips this)"
