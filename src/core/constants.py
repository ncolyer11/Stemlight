import numpy as np

from src.core.data_classes import ClearedStatus, NyliumType

### Program/GUI
# Pinned dispensers and dispenser-count ranges. Built, but hidden until v1.1.0 (Playerless Core Tools'
# File menu has a testing switch for it). Read as ``constants.FEATURES_V1_1``, not imported by name
FEATURES_V1_1 = True
PIN_FREE, PIN_POSITION, PIN_FULL = 0, 1, 2  # a dispenser's lock: free, cell fixed, cell and cleared state fixed
YES_OPTIONS = {"y", "yes", "on", "1", "yeah", "true", "sure", "yup",
               "ja", "si", "sí", "haan", "हाँ", "oui", "はい", "da"}
WARP_OPTIONS = {"blue", "b", "warped", "w", "warp"}
CRMS_OPTIONS = {"red", "r", "crimson", "c", "crim"}
BASE_CPU_ITER_TIME = 5.5e-4
WARPED: NyliumType = 0
CRIMSON: NyliumType = 1
UNCLEARED: ClearedStatus = 0
CLEARED: ClearedStatus = 1

SOLVER_LIGHT = "light"
SOLVER_KIRKWOOD = "kirkwood"
SOLVER_EXACT = "exact"
DEFAULT_SOLVER = SOLVER_KIRKWOOD
MAX_EXACT_COMPONENT_M = 14
MAX_EXACT_STATE_BITS = 20  # overlapping dispensers plus those of them that can jam, to fit in memory
SOLVER_DISPLAY_NAMES = {
    SOLVER_KIRKWOOD: "Kirkwood (Recommended)",
    SOLVER_EXACT: "Exact Tracking (2^N, Very Slow)",
    SOLVER_LIGHT: "Light (Uncorrelated Fast)",
}

OPTIMISER_BNB = "bnb"
OPTIMISER_SA = "sa"
OPTIMISER_BRUTE = "brute"
DEFAULT_OPTIMISER = OPTIMISER_BNB
OPTIMISER_DISPLAY_NAMES = {
    OPTIMISER_BNB: "Branch-and-Bound (Exact) (Recommended)",
    OPTIMISER_SA: "Simulated Annealing (Versatile)",
    OPTIMISER_BRUTE: "Brute Force (C·P(B,N))",
}
# Shown instead when cleared states are searched too (needs 2+ cycles): C cycles, B blocks, N dispensers
OPTIMISER_BRUTE_CLEARED_NAME = "Brute Force (C·2^N·P(B,N))"
OPTIMISER_BRUTE_TOOLTIP = 'C = number of cycles\nB = number of blocks (length × width − blocked)\nN = number of dispensers\nP(B,N) = permutations: B! / (B−N)!'
OPTIMISER_BRUTE_CLEARED_TOOLTIP = OPTIMISER_BRUTE_TOOLTIP + "\n2^N = each dispenser cleared or not"

# def get_dpi_scale_factor():
#     """Get the resolution scale factor based on monitor DPI."""
#     try:
#         # Set process DPI awareness (for newer versions of Windows)
#         windll.shcore.SetProcessDpiAwareness(1)
        
#         # Obtain the monitor handle for the primary monitor
#         hdc = windll.user32.GetDC(0)
        
#         # Get the DPI (LOGPIXELSX = 88)
#         dpi = windll.gdi32.GetDeviceCaps(hdc, 88)
        
#         # Release the device context handle
#         windll.user32.ReleaseDC(0, hdc)

#         # Standard DPI is 96, calculate the scale factor based on this
#         return 1.25
#         return dpi / 96.0
#     except:
#         return 1.25  # Default fallback

# # Resolution Scale Factor
# RSF = get_dpi_scale_factor() if windll else 1.25  # Automatically set based on DPI
# Lets just chill with aint any scaling for now shall we?
RSF = 1

### Minecraft
TICKS_PER_HR = 72000
DSPNR_CLDWN = 4

### Huge Fungi Growth
NT_MAX_RAD = 3
NT_MAX_HT = 27
NT_MAX_WD = 7
TRUNK_DIST = 7 * [0, 1 / 120] + 3 * [11 / 120, 12 / 120] + 4 * [11 / 120] + 3 * [0.0]
CUML_TRUNK_DIST = [0.0] * (len(TRUNK_DIST) + 1)
for index in range(1, len(TRUNK_DIST)):
    CUML_TRUNK_DIST[index] = (CUML_TRUNK_DIST[index - 1] + TRUNK_DIST[index])
CUML_TRUNK_DIST = CUML_TRUNK_DIST[NT_MAX_HT - 1::-1]

### Huge Fungi Farming
# [Foundations §1, P1 §10.1 (eq:bprod, prop:wald), P2 Eq. 13 (eq:bm_feas)] composter conversion rates (137/17 warts/BM, 133/13 foliage/BM)
WARTS_PER_BM = 137 / 17
FOLIAGE_PER_BM = 133 / 13
UNCONSTRAINED_WB_PER_FUNGUS = 1_000_000.0
DEFAULT_MIN_NET_BM = 1.0
# [Heuristic — non-paper] legacy empirical constant
BM_FOR_CRMS_FUNG = (TICKS_PER_HR / DSPNR_CLDWN - 11423) / 14608
# [Paper 03 — deferred] 3D huge-fungus average block yields
AVG_STEMS = 221 / 24
AVG_SHROOMS = 2.03192455026454
AVG_WARTS = 63.0252319962964
BLOCK_TYPES = ["Stems", "Shroomlights", "Wart Blocks (VRM 0)"]
# [Foundations Table 1, P1 §10.1] default foliage collection efficiency eta_col = 0.825
FOLIAGE_COLLECTION_EFFIC = 0.825 # Takes into account avg effic and des fungi aren't accounted for

### Small Fungi
# [P1 §10.2, Prop. 10 (prop:wald)] single-bonemeal growth chance p_g = 0.4 and expected growth BM 1/p_g = 2.5
FUNG_GROWTH_CHANCE = 0.4
AVG_BM_TO_GROW_FUNG = 1 / FUNG_GROWTH_CHANCE
FUNG_SPREAD_RAD = 3
FUNG_SPREAD_DIA = 5
# [Foundations §1, P1 §1] crimson fungus weight 11/99 = 1/9; crimson roots weight 87/99
CRMS_FUNG_CHANCE = 11 / 99
CRMS_ROOTS_CHANCE = 87 / 99
# [P1 §11.1 (subsec:wart_replacement)] y_plat+1 lowest-layer hat probabilities (hatStartY == 0):
# p_low = 11/40 = 0.275, ring-2 wart psi_z = 33/800 = 0.04125, ring-2 air = 187/800 = 0.23375
WART_Y1_LOW_PROB = 11 / 40
WART_Y1_RING2_PROB = 33 / 800
WART_Y1_RING2_AIR_PROB = 187 / 800
# [P1 §10.2] gamma(x) = 0.4 on exterior cleared targets, 0 inside
# Chance per cycle that foliage on a cleared dispenser on the platform's edge gets grown, by the growth
# dispenser beside it. Inside the platform there's no room for one
CLEARED_EDGE_GROWTH_CHANCE = 0.4
WARP_FUNG_CHANCE = 13 / 100
# [P1 Eq. 1 (eq:p)] s_d(x) = 1 - (1 - p_d(x))^9 per-firing selection chance on 5x5 window
# Chance of each block offset from the origin nylium block being picked for new foliage
NETHER_FOLIAGE_SEL_CACHE = np.array([
    [1 - (1 - 9 / 81) ** 9, 1 - (1 - 6 / 81) ** 9, 1 - (1 - 3 / 81) ** 9],
    [1 - (1 - 6 / 81) ** 9, 1 - (1 - 4 / 81) ** 9, 1 - (1 - 2 / 81) ** 9],
    [1 - (1 - 3 / 81) ** 9, 1 - (1 - 2 / 81) ** 9, 1 - (1 - 1 / 81) ** 9],
])
# Per cycle chance = (1 / 7) * (1 / 7) * (2 / 3), 9 cycles, 1 / 8 chance of trying to grow initially
TWISTING_SEL_CHANCE = (1 - (1 - 2 / 147) ** 9) / 8 

# How far below the best (relative) a layout may score and still be listed as optimal
OPTIMAL_TOL_EXACT = 1e-12  # exact searches: only true ties, which differ by floating point error (about 4e-16)
OPTIMAL_TOL_ANNEAL = 1e-4  # simulated annealing: within 0.01%


NULL_TIME = 0
