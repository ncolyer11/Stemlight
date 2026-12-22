"""A minimal program that helps calculate the optimal position to place
n dispensers on a custom size grid of nylium as fast as possible"""

import numpy as np

from src.core.constants import (
    CLEARED, CLEARED_EDGE_GROWTH_CHANCE, CRMS_FUNG_CHANCE, CRMS_ROOTS_CHANCE,
    FOLIAGE_PER_BM, FUNG_GROWTH_CHANCE, MAX_EXACT_STATE_BITS, MAX_EXACT_STATES, NETHER_FOLIAGE_SEL_CACHE,
    NT_MAX_HT, NT_MAX_RAD, NT_MAX_WD, SOLVER_EXACT, SOLVER_KIRKWOOD, SOLVER_LIGHT,
    TWISTING_COMPOST_WEIGHT, TWISTING_RADIUS, TWISTING_SEL_CHANCE, WARPED, WARP_FUNG_CHANCE,
    WART_Y1_LOW_PROB, WART_Y1_RING2_AIR_PROB, WART_Y1_RING2_PROB,
)
from src.model import native
from src.model.heatmap_loader import heatmap_array_xyz
from src.model.batch_orders import Unjammed, clear_pairs


# The following functions are designed to have little to no looped function calls,
# resulting in some repetitive code

# If you've ever done assembly coding, you'd know how expensive function calls are

_SEL_WINDOW_CACHE = {}

def cleared_growth_chance(row, col, length, width) -> float:
    """Chance foliage on a cleared dispenser's block gets grown into a fungus each cycle (Crimson).

    On the platform's edge there's a growth dispenser beside it, inside there's no room for one."""
    # [P1 §10.2, Eq. 24 (eq:freal)] gamma = 0.4 on exterior (border) cleared targets, 0 inside
    on_edge = row in (0, length - 1) or col in (0, width - 1)
    # [P2 Prop. 10.2 (prop:jam_box)] lambda_d = gamma(t_d) / 9
    return CLEARED_EDGE_GROWTH_CHANCE * CRMS_FUNG_CHANCE if on_edge else 0.0


def warped_cleared_growth_chance(row, col, length, width) -> float:
    """Same as cleared_growth_chance, for Warped: the share of a cleared block's foliage that grows a fungus."""
    on_edge = row in (0, length - 1) or col in (0, width - 1)
    return CLEARED_EDGE_GROWTH_CHANCE * WARP_FUNG_CHANCE if on_edge else 0.0


def warped_fungus_weights(length, width, disp_coords) -> np.ndarray:
    """Per-block share of Warped foliage that becomes desired fungi (cleared blocks use the jam chance)."""
    weights = np.full((length, width), WARP_FUNG_CHANCE)
    for row, col, cleared in _extract_disp_specs(disp_coords):
        if cleared and 0 <= row < length and 0 <= col < width:
            weights[row, col] = warped_cleared_growth_chance(row, col, length, width)
    return weights


def warped_fungus_weights_per_cycle(length, width, disp_coords, cycles, post_growth_cycles=None) -> np.ndarray:
    """Per-cycle ``warped_fungus_weights`` (cycles, L, W). With finite post-round growth only the share gamma_c of a
    cycle's fungi grows before the reset, on uncleared blocks: a cleared one keeps its jam chance (as on Crimson)."""
    base = warped_fungus_weights(length, width, disp_coords)
    out = base[None, :, :] * post_growth_factors(cycles, post_growth_cycles)[:, None, None]
    for row, col, cleared in _extract_disp_specs(disp_coords):
        if cleared and 0 <= row < length and 0 <= col < width:
            out[:, row, col] = base[row, col]
    return out


def crimson_fungus_chances(length, width, disp_coords) -> np.ndarray:
    """What part of each block's Crimson foliage is grown into fungi. The rest gets composted."""
    # [P1 Eq. 13 (eq:final), Eq. 24 (eq:freal)] 1/9 of foliage is fungi (gamma_fin = 1 when uncleared);
    # cleared targets use gamma(x) / 9, with gamma_fin = gamma
    chances = np.full((length, width), CRMS_FUNG_CHANCE)
    for row, col, cleared in _extract_disp_specs(disp_coords):
        if cleared and 0 <= row < length and 0 <= col < width:
            chances[row, col] = cleared_growth_chance(row, col, length, width)
    return chances


def crimson_fungus_chances_per_cycle(
    length, width, disp_coords, cycles, post_growth_cycles=None
) -> np.ndarray:
    """[P1 §10.4, Eq. (eq:gamma_c), Eq. (eq:freal_timed)] Per-cycle crimson fungus growth fraction (cycles, L, W).

    When ``post_growth_cycles`` is None, every cycle uses the static ``crimson_fungus_chances``.
    When ``post_growth_cycles`` is an int r_pre >= 0, uncleared cells in cycle c receive
    (cycles - c) + r_pre stop-on-grow attempts (gamma_c = 1 - (1 - 0.4)^r_c), while cleared
    targets keep their per-cycle side-growth chance.
    """
    base = crimson_fungus_chances(length, width, disp_coords)
    if post_growth_cycles is None:
        return np.broadcast_to(base, (cycles, length, width)).copy()
    r_pre = max(0, int(post_growth_cycles))
    cleared_pos = {(r, c) for r, c, cl in _extract_disp_specs(disp_coords) if cl and 0 <= r < length and 0 <= c < width}
    out = np.empty((cycles, length, width), dtype=np.float64)
    for c in range(cycles):
        attempts = (cycles - c) + r_pre
        gamma_unclr = 1.0 - (1.0 - FUNG_GROWTH_CHANCE) ** attempts
        out[c] = CRMS_FUNG_CHANCE * gamma_unclr
        for cr, cc in cleared_pos:
            out[c, cr, cc] = base[cr, cc]
    return out


def post_growth_factors(cycles, post_growth_cycles=None) -> np.ndarray:
    """[P1 Eq. (eq:gamma_c)] gamma_c = 1 - (1 - 0.4)^((K - c) + r_pre) for each cycle c, all 1 when growth is unlimited.

    The share of a cycle's fungi on an uncleared block that grow before the reset sweeps them away."""
    if post_growth_cycles is None:
        return np.ones(max(0, cycles), dtype=np.float64)
    r_pre = max(0, int(post_growth_cycles))
    return np.array([1.0 - (1.0 - FUNG_GROWTH_CHANCE) ** ((cycles - c) + r_pre) for c in range(max(0, cycles))])


def _light_cleared(length, width, disp_coords):
    """[P1 §10.3, P2 Prop. A.1] [row, col, jam chance, chance not jammed, foliage so far] for each cleared dispenser."""
    return [[d.row, d.col, cleared_growth_chance(d.row, d.col, length, width), 1.0, 0.0]
            for d in disp_coords if d.cleared == CLEARED]


def _clear_light(foliage_grid, cleared):
    """Break what's on the cleared blocks after a cycle, apart from where a stem has jammed one."""
    for state in cleared:
        row, col, lam, unjammed, _ = state
        # [P1 §10.3, Eq. 26 (eq:jam_marginal); P2 Prop. A.1 (prop:light_box)] clearable occupancy a_d - Q(t_d), then
        # a'_d = (1 - lambda_d) a_d + lambda_d Q(t_d) = Q'(t_d); lambda_d = 0 is the plain clear of P1 Eq. 19 (eq:clear_kw)
        occupied = max(0.0, unjammed - (1.0 - foliage_grid[row, col]))
        new_unjammed = unjammed - lam * occupied
        foliage_grid[row, col] = 1.0 - new_unjammed
        state[3] = new_unjammed
        state[4] += occupied


def _harvest_light(foliage_grid, cleared):
    """A cleared block's figure is all the foliage it had over the harvest, not what's left standing."""
    for row, col, _, unjammed, total in cleared:
        # [P1 Eq. 21 (eq:conservation)] G_tot = foliage cleared each cycle + final unjammed occupancy
        foliage_grid[row, col] = total + max(0.0, unjammed - (1.0 - foliage_grid[row, col]))


# Short plain reasons the y+1 options (wart occlusion, root popping) can't change anything, shown in the menu
# label, so kept short enough for it to fit (Warped isn't modelled yet; with 1 cycle they just change nothing, which is fine)
Y1_REASON_WARPED = "not modelled on Warped"


def y1_unavailable_reasons(nylium_type) -> list:
    """Why the y+1 options can't apply to this platform, or [] when they do (every Crimson model, cleared or not)."""
    reasons = []
    if nylium_type == WARPED:
        reasons.append(Y1_REASON_WARPED)
    return reasons


class _MidHarvestCanopies:
    """[P1 §11.1 (subsec:wart_replacement), eq:dyn_block; §11.2 (subsec:future_timing)] y_plat+1 effects of huge
    fungi grown during the harvest, shared by the Light, Kirkwood and Exact models (mean-field, like PBLOCK).

    Fungi grow between cycles on two kinds of block:
    * an edge cleared dispenser's block: lambda times its clearable occupancy (the stem jam, P1 §10.3);
    * any other block: the 4 gt overhead growth dispensers fire through the harvest (Stage 1), so each waiting
      crimson fungus grows with chance 0.4 per cycle, the same timing as gamma_c (eq:gamma_c). P1's sigma only
      sums over cleared targets; these grown uncleared fungi put out the same canopy, so they are counted too.
    A fungus grown at z has its lowest hat layer at y_plat+1 with chance p_low = 11/40. That hat pops the
    crimson roots (87/99 of foliage, never the fungi) in its 5x5 footprint, and with wart occlusion on puts a
    wart block on each ring-2 block with chance 33/800 (0.15 of p_low), leaving the rest air (187/800).

    The solver keeps the joint state; this keeps the per-block expected roots, the fungi still waiting to grow
    and the foliage generated (G_tot, which replaces 1 - Q when blocks can be emptied or walled up)."""

    def __init__(self, length, width, disp_specs, blocked_set, wart_occlusion, root_popping):
        self.wart_occlusion = bool(wart_occlusion)
        self.root_popping = bool(root_popping)
        self.length, self.width = length, width
        self.generated = np.zeros((length, width), dtype=np.float64)
        self.roots = np.zeros((length, width), dtype=np.float64)
        self.waiting = np.zeros((length, width), dtype=np.float64)
        self.can_wait = np.ones((length, width), dtype=np.float64)
        self.cleared_cells = [(r, c) for r, c, cl in disp_specs if cl]
        for r, c in self.cleared_cells:  # a cleared block's fungus grows by its own rule, or is cleared away
            self.can_wait[r, c] = 0.0
        for r, c in blocked_set:
            self.can_wait[r, c] = 0.0
        # the 24 neighbours of a fungus: blocks y = z + (dr, dc) inside the platform, z = the grown fungus
        self._offsets = []
        for dr in range(-2, 3):
            for dc in range(-2, 3):
                if dr == dc == 0:
                    continue
                self._offsets.append((
                    dr, dc, max(abs(dr), abs(dc)),
                    slice(max(0, dr), length + min(0, dr)), slice(max(0, dc), width + min(0, dc)),
                    slice(max(0, -dr), length + min(0, -dr)), slice(max(0, -dc), width + min(0, -dc))))

    def add_generated(self, rows, cols, delta):
        """Foliage newly placed on these blocks by one firing."""
        self.generated[rows, cols] += delta
        self.roots[rows, cols] += CRMS_ROOTS_CHANCE * delta
        self.waiting[rows, cols] += CRMS_FUNG_CHANCE * delta * self.can_wait[rows, cols]

    def after_clear(self):
        """Clearing breaks everything on a cleared block apart from a jammed stem: no roots left there."""
        for r, c in self.cleared_cells:
            self.roots[r, c] = 0.0

    def grow(self, cleared_grown):
        """Grow this cycle's fungi and return (sigma, pop): per block, the chance no new y+1 wart block lands
        on it, and the chance a hat pops its roots. ``cleared_grown`` maps cleared blocks to fungi grown there."""
        grown = FUNG_GROWTH_CHANCE * self.waiting
        self.waiting -= grown
        for (r, c), amount in cleared_grown.items():
            grown[r, c] += amount
        sigma = np.ones((self.length, self.width), dtype=np.float64)
        miss = np.ones((self.length, self.width), dtype=np.float64)
        if not grown.any():
            return sigma, np.zeros_like(miss)
        pop_ring2 = WART_Y1_RING2_AIR_PROB if self.wart_occlusion else WART_Y1_LOW_PROB
        for dr, dc, ring, y_r, y_c, z_r, z_c in self._offsets:
            g = grown[z_r, z_c]
            if self.root_popping:
                # no hat pops a block's roots: prod (1 - g p) over the grown fungi around it
                miss[y_r, y_c] *= 1.0 - g * (WART_Y1_LOW_PROB if ring == 1 else pop_ring2)
            if self.wart_occlusion and ring == 2:
                sigma[y_r, y_c] *= 1.0 - g * WART_Y1_RING2_PROB
        return sigma, 1.0 - miss

    def pop_chance(self, pop_grid, q_marg, rows=slice(None), cols=slice(None)):
        """Chance each occupied block (at rows, cols, emptiness q_marg) is emptied: a hat sweeps it with
        chance pop and only its roots go. Their roots are taken off."""
        pop = pop_grid[rows, cols]
        roots = self.roots[rows, cols]
        occupied = np.maximum(1.0 - q_marg, 1e-300)
        chance = np.clip(pop * roots / occupied, 0.0, 1.0)
        self.roots[rows, cols] = roots * (1.0 - pop)
        return chance


def _check_not_blocked(disp_coords, blocked_blocks):
    """[P1 §8] dispensers stand on active blocks only (T in A), so one on a blocked block is refused."""
    blocked = {(int(r), int(c)) for r, c in blocked_blocks}
    if blocked and any(spec[:2] in blocked for spec in _extract_disp_specs(disp_coords)):
        raise ValueError("Dispenser cannot be placed on a blocked block")


def _build_windows(length, width, disp_coords, blocked_blocks):
    """Precompute each dispenser's clipped 5x5 window and its selection chances.

    A dispenser can't select anything more than 2 blocks away, so everything outside that window
    can be skipped. Blocked blocks are masked inside the window here, once per call, instead of
    once per dispenser per cycle. Each entry is (disp_row, disp_col, window slices, sel_chance
    sub-array, dispenser's index inside the window, its own selection chance)."""
    windows = []
    for disp in disp_coords:
        disp_row, disp_col = disp.row, disp.col
        row0, row1 = max(0, disp_row - 2), min(length, disp_row + 3)
        col0, col1 = max(0, disp_col - 2), min(width, disp_col + 3)

        # The window's selection chances only depend on how it gets clipped at the grid's edges
        key = (disp_row - row0, row1 - disp_row, disp_col - col0, col1 - disp_col)
        sel_chance = _SEL_WINDOW_CACHE.get(key)
        if sel_chance is None:
            row_off = np.abs(np.arange(row0, row1) - disp_row)
            col_off = np.abs(np.arange(col0, col1) - disp_col)
            sel_chance = NETHER_FOLIAGE_SEL_CACHE[row_off[:, None], col_off[None, :]]
            sel_chance.flags.writeable = False
            _SEL_WINDOW_CACHE[key] = sel_chance

        # [P1 Eq. 14 (eq:p_blocked)] draws landing on a blocked block are lost: no reroll
        masked = False
        for row2, col2 in blocked_blocks:
            if row0 <= row2 < row1 and col0 <= col2 < col1:
                if not masked:
                    # Copy before masking so the cached window stays untouched
                    sel_chance = sel_chance.copy()
                    masked = True
                sel_chance[row2 - row0, col2 - col0] = 0

        centre_row, centre_col = disp_row - row0, disp_col - col0
        # [P1 §8] dispensers stand on active blocks only (T in A): the grid never keeps a blocked block under one
        windows.append((disp_row, disp_col, (slice(row0, row1), slice(col0, col1)), sel_chance,
                        centre_row, centre_col, sel_chance[centre_row, centre_col]))
    return windows

def _crimson_foliage_grid(length, width, disp_coords, cycles, blocked_blocks, return_disp_bm=False):
    """Foliage distribution and bone meal used for crimson nylium"""
    foliage_grid = np.zeros((length, width))
    windows = _build_windows(length, width, disp_coords, blocked_blocks)
    cleared = _light_cleared(length, width, disp_coords)

    bm_for_prod = 0.0
    disp_bm_used = [0.0] * len(disp_coords) if return_disp_bm else None
    for cyc in range(cycles):
        for d, (disp_row, disp_col, win, sel_chance, centre_row, centre_col, centre_sel) in enumerate(windows):
            disp_chance = 1 - foliage_grid[disp_row, disp_col]
            # [P1 Eq. 13 (eq:final)] B_raw += Q(t_d)
            bm_for_prod += disp_chance
            if disp_bm_used is not None:
                disp_bm_used[d] += float(disp_chance)

            # [P1 Eq. 2 (eq:stem)] Light: f' = f + (1 - f)(1 - f_t) s; the target itself takes (1 - f_t) s once
            # Don't double multiply the air chance above a selected dispenser
            new_foliage = sel_chance * disp_chance
            new_foliage[centre_row, centre_col] = centre_sel
            window = foliage_grid[win]
            window += (1 - window) * new_foliage

        if cyc < cycles - 1:
            _clear_light(foliage_grid, cleared)

    _harvest_light(foliage_grid, cleared)
    if return_disp_bm:
        return foliage_grid, bm_for_prod, disp_bm_used
    return foliage_grid, bm_for_prod

# [Warped v1.2.0 — unpapered] everything Warped below: sprouts, twisting vines, plain clearing
def warped_foliage_chances(length, width, disp_coords, cycles, blocked_blocks):
    """Foliage placed on each block of a Warped platform over the harvest (over 1 on a cleared block is possible)."""
    return _warped_foliage_grids(length, width, disp_coords, cycles, blocked_blocks)[0]


def _warped_foliage_grids(length, width, disp_coords, cycles, blocked_blocks, post_growth_cycles=None):
    """Foliage, desired fungi, sprouts and twisting vines distributions, and bone meal used for
    warped nylium. With finite post-round growth, a cycle's fungi on uncleared blocks only count the share
    gamma_c that grows before the reset (the rest is composted).

    The distributions are everything placed over the harvest: clearing a block empties it, but what
    was on it still counts."""
    _check_not_blocked(disp_coords, blocked_blocks)
    foliage_grid = np.zeros((length, width))  # all placed over the harvest
    occupancy = np.zeros((length, width))  # what's on each block now
    # 2D array for storing distribution of desired fungus
    des_fungi_grid = np.zeros((length, width))
    # Keep track of sprouts to deduct later from foliage compost total
    sprouts_grid = np.zeros((length, width))
    twisting_grid = np.zeros((length, width))
    windows = _build_windows(length, width, disp_coords, blocked_blocks)
    blocked_cells = {(int(r), int(c)) for r, c in blocked_blocks if 0 <= int(r) < length and 0 <= int(c) < width}
    cleared = [(disp.row, disp.col) for disp in disp_coords if disp.cleared == CLEARED]
    fungus_weights = warped_fungus_weights_per_cycle(length, width, disp_coords, cycles, post_growth_cycles)

    # 'bm_for_prod': bone meal used during 1 cycle of firing all the given dispensers
    bm_for_prod = 0.0
    for cyc in range(cycles):
        for disp_row, disp_col, win, sel_chance, centre_row, centre_col, centre_sel in windows:
            disp_chance = 1 - occupancy[disp_row, disp_col]
            bm_for_prod += disp_chance
            # Again, don't double multiply the air chance above a selected dispenser
            foliage_chance = sel_chance * disp_chance
            foliage_chance[centre_row, centre_col] = centre_sel

            window = occupancy[win]
            not_foliage = 1 - window
            new_foliage = not_foliage * foliage_chance
            des_fungi_grid[win] += new_foliage * fungus_weights[cyc][win]
            window += new_foliage
            foliage_grid[win] += new_foliage

            # As it's warped nylium, generate sprouts
            sprouts_chance = (1 - window) * foliage_chance
            window += sprouts_chance
            foliage_grid[win] += sprouts_chance
            sprouts_grid[win] += sprouts_chance

            # Also generate twisting vines: they spread over the 7x7 area around the dispenser
            # (1/7 per axis in TWISTING_SEL_CHANCE) and can't go on blocked blocks.
            new_disp_chance = 1 - occupancy[disp_row, disp_col]
            tw = (slice(max(0, disp_row - TWISTING_RADIUS), disp_row + TWISTING_RADIUS + 1),
                  slice(max(0, disp_col - TWISTING_RADIUS), disp_col + TWISTING_RADIUS + 1))
            twisting_chance = np.zeros((length, width))
            twisting_chance[tw] = (1 - occupancy[tw]) * (TWISTING_SEL_CHANCE * new_disp_chance)
            twisting_chance[disp_row, disp_col] = (1 - occupancy[disp_row, disp_col]) \
                                                  * TWISTING_SEL_CHANCE
            for row_b, col_b in blocked_cells:
                twisting_chance[row_b, col_b] = 0
            occupancy += twisting_chance
            foliage_grid += twisting_chance
            twisting_grid += twisting_chance

        # Clear foliage only between cycles (top dispensers grow fungi before post-cycle clearing)
        if cyc < cycles - 1:
            for disp_row, disp_col in cleared:
                occupancy[disp_row, disp_col] = 0

    return foliage_grid, des_fungi_grid, sprouts_grid, twisting_grid, bm_for_prod

def _extract_disp_specs(disp_coords):
    """Extract (row, col, is_cleared) tuples from Dispenser objects or coordinate tuples."""
    specs = []
    for disp in disp_coords:
        if hasattr(disp, "row"):
            specs.append((int(disp.row), int(disp.col), bool(disp.cleared == CLEARED)))
        else:
            r = int(disp[0])
            c = int(disp[1])
            cl = bool(disp[2] == CLEARED) if len(disp) > 2 else False
            specs.append((r, c, cl))
    return specs


def _crimson_foliage_grid_per_step(
    length, width, disp_coords, cycles, blocked_blocks, return_disp_bm=False,
    wart_occlusion=False, root_popping=False,
):
    """Light uncorrelated foliage evaluation that also tracks per-(dispenser, cycle) deltas.

    Same maths as ``_crimson_foliage_grid`` [P1 Eq. 2 (eq:stem), Eq. 13 (eq:final)], plus the y_plat+1
    effects of fungi grown during the harvest when asked (``_MidHarvestCanopies``)."""
    foliage_grid = np.zeros((length, width), dtype=np.float64)
    disp_foliage_grids = np.zeros((len(disp_coords), cycles, length, width), dtype=np.float64)
    windows = _build_windows(length, width, disp_coords, blocked_blocks)
    cleared = _light_cleared(length, width, disp_coords)
    canopies = None
    if wart_occlusion or root_popping:
        blocked_set = {(int(r), int(c)) for r, c in blocked_blocks if 0 <= int(r) < length and 0 <= int(c) < width}
        canopies = _MidHarvestCanopies(length, width, _extract_disp_specs(disp_coords), blocked_set,
                                       wart_occlusion, root_popping)

    bm_for_prod = 0.0
    disp_bm_used = [0.0] * len(disp_coords) if return_disp_bm else None
    for cyc in range(cycles):
        for d, (disp_row, disp_col, win, sel_chance, centre_row, centre_col, centre_sel) in enumerate(windows):
            disp_chance = 1.0 - foliage_grid[disp_row, disp_col]
            bm_for_prod += disp_chance
            if disp_bm_used is not None:
                disp_bm_used[d] += float(disp_chance)

            new_foliage = sel_chance * disp_chance
            new_foliage[centre_row, centre_col] = centre_sel
            window = foliage_grid[win]
            delta = (1.0 - window) * new_foliage
            disp_foliage_grids[d, cyc, win[0], win[1]] = delta
            window += delta
            if canopies is not None:
                canopies.add_generated(win[0], win[1], delta)

        if cyc < cycles - 1:
            # stems grown on edge cleared blocks this cycle: lambda times the clearable occupancy
            cleared_grown = {(row, col): lam * max(0.0, unjammed - (1.0 - foliage_grid[row, col]))
                             for row, col, lam, unjammed, _ in cleared if lam > 0.0}
            _clear_light(foliage_grid, cleared)
            if canopies is not None:
                canopies.after_clear()
                sigma, pop = canopies.grow(cleared_grown)
                if root_popping:
                    # Q' = Q + c (1 - Q): an occupied block is emptied with chance c
                    foliage_grid *= 1.0 - canopies.pop_chance(pop, 1.0 - foliage_grid)
                if wart_occlusion:
                    # [P1 §11.1 PBLOCK] Q' = sigma Q; a wart block on an emptied cleared block jams it for good
                    foliage_grid[:] = 1.0 - sigma * (1.0 - foliage_grid)
                    for state in cleared:
                        state[3] *= sigma[state[0], state[1]]

    if canopies is not None:
        # [P1 §11.1] blocks can be emptied or walled up, so foliage is the firing-step total G_tot, never 1 - Q_N
        foliage_grid = canopies.generated.copy()
    else:
        _harvest_light(foliage_grid, cleared)
    if return_disp_bm:
        return foliage_grid, bm_for_prod, disp_foliage_grids, disp_bm_used
    return foliage_grid, bm_for_prod, disp_foliage_grids


def _collect_active_cells(length, width, disp_specs, blocked_set):
    """Collect sorted unique unblocked cells covered by at least one dispenser's 5x5 window.

    [P2 Prop. D.1 (prop:compact_engine); P1 §8, Prop. 4 (prop:blocked_inv)] state lives on active cells only; cells no window reaches never change."""
    act_set = set()
    for dr, dc, _ in disp_specs:
        r0, r1 = max(0, dr - 2), min(length, dr + 3)
        c0, c1 = max(0, dc - 2), min(width, dc + 3)
        for r in range(r0, r1):
            for c in range(c0, c1):
                if (r, c) not in blocked_set:
                    act_set.add((r, c))
    return sorted(act_set)


def _format_crimson_output(
    foliage_grid, bm_for_prod, disp_foliage_grids, disp_bm_used, return_per_step, return_disp_bm
):
    """Return requested tuple shape from Crimson grid evaluators."""
    if return_per_step and return_disp_bm:
        return foliage_grid, float(bm_for_prod), disp_foliage_grids, [float(x) for x in disp_bm_used]
    if return_per_step:
        return foliage_grid, float(bm_for_prod), disp_foliage_grids
    if return_disp_bm:
        return foliage_grid, float(bm_for_prod), [float(x) for x in disp_bm_used]
    return foliage_grid, float(bm_for_prod)


def _crimson_kirkwood_grid(
    length, width, disp_specs, cycles, blocked_set, return_per_step, return_disp_bm=False,
    wart_occlusion=False, root_popping=False,
):
    """Vectorised Pairs + Frechet-clipped Kirkwood closure for crimson nylium."""
    m = len(disp_specs)
    act_cells = _collect_active_cells(length, width, disp_specs, blocked_set)
    if not act_cells:
        foliage_grid = np.zeros((length, width), dtype=np.float64)
        dfg = np.zeros((m, cycles, length, width), dtype=np.float64) if return_per_step else None
        return _format_crimson_output(foliage_grid, 0.0, dfg, [0.0] * m, return_per_step, return_disp_bm)

    n_act = len(act_cells)
    cell_to_idx = {cell: i for i, cell in enumerate(act_cells)}
    act_r = np.array([r for r, _ in act_cells], dtype=np.intp)
    act_c = np.array([c for _, c in act_cells], dtype=np.intp)

    p_cell = np.zeros((m, n_act), dtype=np.float64)
    for d, (dr, dc, _) in enumerate(disp_specs):
        dr_arr = np.abs(act_r - dr)
        dc_arr = np.abs(act_c - dc)
        in_win = (dr_arr <= 2) & (dc_arr <= 2)
        # [P1 Eq. 1 (eq:p), Eq. 14 (eq:p_blocked)] p_d(x) = (3-|i|)(3-|j|)/81, 0 off the active cells
        p_cell[d, in_win] = ((3 - dr_arr[in_win]) * (3 - dc_arr[in_win])) / 81.0
    # [P1 Eq. 1 (eq:p)] s_d(x) = 1 - (1 - p_d(x))^9 = 1 - m_d({x})
    s_cell = 1.0 - (1.0 - p_cell) ** 9

    t_idx = np.array([cell_to_idx[(dr, dc)] for dr, dc, _ in disp_specs], dtype=np.intp)
    # cleared dispensers: {firing index: jam chance}
    cleared_lam = {
        d: cleared_growth_chance(dr, dc, length, width)
        for d, (dr, dc, cl) in enumerate(disp_specs) if cl
    }
    unjammed = np.ones(m, dtype=np.float64)
    jams = None  # from the first clear on
    items = np.zeros(m, dtype=np.float64)

    q = np.ones(n_act, dtype=np.float64)
    p_mat = np.ones((m, n_act), dtype=np.float64)
    canopies = None
    if wart_occlusion or root_popping:
        canopies = _MidHarvestCanopies(length, width, disp_specs, blocked_set, wart_occlusion, root_popping)
    disp_foliage_grids = (
        np.zeros((m, cycles, length, width), dtype=np.float64) if return_per_step else None
    )

    bm_for_prod = 0.0
    disp_bm_used = np.zeros(m, dtype=np.float64)
    for cyc in range(cycles):
        for d in range(m):
            td_i = int(t_idx[d])
            q0 = q.copy()
            p0 = p_mat.copy()

            # [P1 Eq. 13 (eq:final)] B_raw += Q(t_d)
            step_bm = float(q0[td_i])
            disp_bm_used[d] += step_bm
            bm_for_prod += step_bm
            # [P1 Eq. 8 (eq:c1), P2 Eq. 1 (eq:kirk_Q)] Q'(x) = Q(x) - s_d(x) P_d(x)
            q = q0 - s_cell[d] * p0[d]
            p_td = float(p_cell[d, td_i])
            # [P1 Eq. 9 (eq:c2), P2 Eq. 2 (eq:kirk_Pd)] P_d'(x) = m_d({x, t_d}) P_d(x), and P_d(t_d) = Q(t_d)
            p_mat[d] = ((1.0 - p_cell[d] - p_td) ** 9) * p0[d]
            p_mat[d, td_i] = q[td_i]

            other_valid = [e for e in range(m) if e != d]
            if other_valid:
                ov = np.asarray(other_valid, dtype=np.intp)
                te_i = t_idx[ov]
                pte = p_cell[d, te_i][:, None]
                px = p_cell[d][None, :]
                p_sum = px + pte
                qx = q0[None, :]
                qte = q0[te_i][:, None]
                qtd = q0[td_i]
                qxe = p0[ov]
                qxd = p0[d][None, :]
                qed = p0[ov, td_i][:, None]

                # [P1 Eq. 12 (eq:kirk), P2 Eq. 5 (eq:kappa)] Kirkwood triple, clipped to its Frechet range
                # [P2 Prop. D.1(2) (prop:compact_engine)] 0/0 guard: below 1e-15 kappa falls to its Frechet floor
                denom = qx * qte * qtd
                mask_pos = denom > 1e-15
                raw = np.zeros_like(qxe)
                np.divide(qxe * qxd * qed, denom, out=raw, where=mask_pos)
                lo = np.maximum(
                    0.0,
                    np.maximum(
                        qxe + qxd - qx,
                        np.maximum(qxe + qed - qte, qxd + qed - qtd),
                    ),
                )
                hi = np.minimum(qxe, np.minimum(qxd, qed))
                kap = np.clip(raw, lo, hi)
                # [P1 Eq. 11 (eq:c4), P2 Eq. 4 (eq:kirk_Pe)] P_e'(x) = P_e(x) - (1 - m_d({x, t_e})) kappa
                alpha = 1.0 - (1.0 - p_sum) ** 9
                p_other = qxe - alpha * kap
                # [P1 Eq. 10 (eq:c3), P2 Eq. 3 (eq:kirk_Petd)] P_e'(t_d) = m_d({t_d, t_e}) P_e(t_d)
                p_other[:, td_i] = ((1.0 - p_td - pte[:, 0]) ** 9) * p0[ov, td_i]
                p_other[np.arange(len(ov)), te_i] = q[te_i]
                p_mat[ov] = p_other
            if jams is not None and cyc < cycles - 1:
                jams.fire(slice(None), d, t_idx, q0[None], q[None], p0[d][None], s_cell[d], unjammed[None])

            if canopies is not None:
                canopies.add_generated(act_r, act_c, q0 - q)
            if return_per_step:
                disp_foliage_grids[d, cyc, act_r, act_c] = q0 - q

        # [P1 §9, Prop. 6 (prop:clear_kw); §10.3, Eq. 26-27 (eq:jam_marginal, eq:jam_pair)] clear between cycles only, see clear_pairs
        if cyc < cycles - 1 and (cleared_lam or canopies is not None):
            cleared_grown = {}
            if cleared_lam:
                if jams is None:
                    jams = Unjammed(q[None], m)
                jams.limit(q[None], p_mat[None], t_idx, unjammed[None])
            for d, lam in cleared_lam.items():
                occupied = float(clear_pairs(q[None], p_mat[None], jams, d, t_idx, unjammed[None], lam)[0])
                items[d] += occupied
                if lam > 0.0:
                    cleared_grown[disp_specs[d][:2]] = lam * occupied

            if canopies is not None:
                _kirkwood_canopy_step(canopies, cleared_grown, q, p_mat, t_idx, act_r, act_c,
                                      unjammed, cleared_lam, jams)

    foliage_grid = np.zeros((length, width), dtype=np.float64)
    if canopies is not None:
        # [P1 §11.1] under PBLOCK, sum foliage via firing-step accumulator G_tot(x), never 1 - Q_N(x)
        foliage_grid[act_r, act_c] = canopies.generated[act_r, act_c]
    else:
        foliage_grid[act_r, act_c] = 1.0 - q
        for d in cleared_lam:
            dr, dc, _ = disp_specs[d]
            # [P1 Eq. 21 (eq:conservation)] G_tot on a cleared target
            foliage_grid[dr, dc] = items[d] + max(0.0, unjammed[d] - q[t_idx[d]])
    return _format_crimson_output(
        foliage_grid, bm_for_prod, disp_foliage_grids, disp_bm_used, return_per_step, return_disp_bm
    )


def _kirkwood_canopy_step(canopies, cleared_grown, q, p_mat, t_idx, act_r, act_c, unjammed, cleared_lam, jams):
    """[P1 §11.1] Pairs + Kirkwood update for this cycle's mid-harvest hats, in place on q, p_mat, unjammed, jams."""
    canopies.after_clear()
    sigma_grid, pop_grid = canopies.grow(cleared_grown)
    if canopies.root_popping:
        # each block is emptied independently with chance c: e' = c + (1 - c) e, so
        # Q'(x) = c_x + (1 - c_x) Q(x) and P_e'(x) = E[e'_x e'_te] over the four cases
        c = canopies.pop_chance(pop_grid, q, act_r, act_c)
        c_t = c[t_idx][:, None]
        q_t = q[t_idx][:, None]
        p_mat[:] = (c[None, :] * c_t + c[None, :] * (1.0 - c_t) * q_t
                    + (1.0 - c[None, :]) * c_t * q[None, :] + (1.0 - c[None, :]) * (1.0 - c_t) * p_mat)
        q[:] = c + (1.0 - c) * q
        if jams is not None:  # x emptied with chance c: U_d'(x) = c_x a_d + (1 - c_x) U_d(x)
            jams.u[:] = c * unjammed[None, :, None] + (1.0 - c) * jams.u
    if canopies.wart_occlusion:
        # [P1 §11.1 PBLOCK] Q'(x) = sigma(x) Q(x), P_e'(x) = sigma(x) sigma(t_e) P_e(x)
        sigma = sigma_grid[act_r, act_c]
        q *= sigma
        p_mat *= sigma[None, :] * sigma[t_idx][:, None]
        for e in cleared_lam:  # a wart block on an emptied cleared block can't be cleared: jammed for good
            unjammed[e] *= sigma[int(t_idx[e])]
        if jams is not None:
            sigma_t = sigma[t_idx]
            jams.u *= sigma * sigma_t[None, :, None]
            jams.both *= sigma_t[:, None] * sigma_t[None, :]
    for e in range(len(t_idx)):
        p_mat[e, int(t_idx[e])] = q[int(t_idx[e])]
        if jams is not None:
            jams.u[0, e, int(t_idx[e])] = q[int(t_idx[e])]


def _partition_connected_components(length, width, disp_specs, blocked_set):
    """Partition dispensers into connected components where unblocked 5x5 windows intersect.

    [P1 Prop. 4 (prop:blocked_inv)] components whose windows don't meet evolve independently."""
    m = len(disp_specs)
    parent = list(range(m))

    def find(a):
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    def union(a, b):
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[rb] = ra

    cell_owner = {}
    win_cells = []
    for d, (dr, dc, _) in enumerate(disp_specs):
        r0, r1 = max(0, dr - 2), min(length, dr + 3)
        c0, c1 = max(0, dc - 2), min(width, dc + 3)
        cells = []
        for r in range(r0, r1):
            for c in range(c0, c1):
                if (r, c) not in blocked_set:
                    rc = (r, c)
                    cells.append(rc)
                    first = cell_owner.get(rc)
                    if first is None:
                        cell_owner[rc] = d
                    else:
                        union(first, d)
        win_cells.append(cells)

    groups = {}
    for d in range(m):
        groups.setdefault(find(d), []).append(d)
    return list(groups.values()), win_cells


def _fire_in_place(x, alpha, db):
    """x[..., S] -= alpha[S] * x[..., S + db] in place (x[..., S + db] read before it changes).

    The gather S -> S | db is a bit split of the last axis: where the bit is clear it reads the set half, where
    it is set it reads itself. Same arithmetic as the old gather-and-subtract, without the gathered copy."""
    if db == 0:
        x -= alpha * x
        return
    hi = x.shape[-1] // (2 * db)
    v = x.reshape(x.shape[:-1] + (hi, 2, db))
    a = alpha.reshape(alpha.shape[:-1] + (hi, 2, db))
    x1 = v[..., 1, :]
    v[..., 0, :] -= a[..., 0, :] * x1
    x1 -= a[..., 1, :] * x1


def _fire_rows(q_c, rows, alpha, db):
    """``_fire_in_place`` on the blocks ``rows`` (first axis) of q_c, all of them without a copy."""
    if len(rows) == q_c.shape[0]:
        _fire_in_place(q_c, alpha, db)
        return
    sub = q_c[rows]
    _fire_in_place(sub, alpha, db)
    q_c[rows] = sub


def _crimson_exact_grid(
    length, width, disp_specs, cycles, blocked_set, return_per_step, return_disp_bm=False,
    wart_occlusion=False, root_popping=False,
):
    """Connected-component exact 2^M_comp subset-emptiness recursion for crimson nylium.

    [P1 Prop. 3, Eq. 7 (eq:master)] per component [P1 Prop. 5 (prop:clear_exact)]: q_t[mask] = Q(targets in mask)
    and q_c[x, mask] = Q({x} + targets in mask), the 2^|T_l| table that stays closed under firing.
    With wart occlusion or root popping the components share mid-harvest hats, so they step through the
    cycles together and the hats act on the tables mean-field (``_MidHarvestCanopies``)."""
    m = len(disp_specs)
    if m and cycles > 0 and native.available():  # the C version of everything below; None: too big, NumPy handles it
        got = native.exact_grid(length, width, disp_specs, cycles, blocked_set, return_per_step, wart_occlusion, root_popping)
        if got is not None:
            return _format_crimson_output(got[0], got[1], got[2], got[3], return_per_step, return_disp_bm)
    components, win_cells = _partition_connected_components(length, width, disp_specs, blocked_set)
    canopies = None
    if wart_occlusion or root_popping:
        canopies = _MidHarvestCanopies(length, width, disp_specs, blocked_set, wart_occlusion, root_popping)
    track_marg = return_per_step or canopies is not None

    foliage_grid = np.zeros((length, width), dtype=np.float64)
    disp_foliage_grids = (
        np.zeros((m, cycles, length, width), dtype=np.float64) if return_per_step else None
    )
    bm_for_prod = 0.0
    disp_bm_used = np.zeros(m, dtype=np.float64)

    comps = [_ExactComponent(comp, win_cells, disp_specs, length, width, wart_occlusion, track_marg)
             for comp in components]
    for cyc in range(cycles):
        for st in comps:
            for orig_d, db, gather, alpha_t, in_local, out_local, alpha_in in st.step_data:
                # [P1 Eq. 13 (eq:final)] B_raw += Q({t_d})
                step_bm = 1.0 if db == 0 else float(st.q_t[:, db].sum())
                disp_bm_used[orig_d] += step_bm
                bm_for_prod += step_bm

                # [P1 Eq. 7 (eq:master)] Q'(S) = Q(S) - (1 - m_d(S)) Q(S + {t_d}), in place on bit-split views
                _fire_in_place(st.q_t, alpha_t, db)
                if len(st.non_t_idx) > 0:
                    if len(in_local) > 0:
                        _fire_rows(st.q_c, in_local, alpha_in[:, None, :], db)
                    if len(out_local) > 0:
                        _fire_rows(st.q_c, out_local, alpha_t, db)

                if track_marg:
                    q_marg_new = st.marginals()
                    delta = st.q_marg - q_marg_new
                    if return_per_step:
                        disp_foliage_grids[orig_d, cyc, st.u_r, st.u_c] = delta
                    if canopies is not None:
                        canopies.add_generated(st.u_r, st.u_c, delta)
                    st.q_marg = q_marg_new

        if cyc < cycles - 1:
            cleared_grown = {}
            for st in comps:
                cleared_grown.update(st.clear())
            if canopies is not None:
                canopies.after_clear()
                sigma, pop = canopies.grow(cleared_grown)
                for st in comps:
                    st.apply_canopies(canopies, sigma, pop)

    for st in comps:
        if canopies is not None:
            # [P1 §11.1] blocks can be emptied or walled up, so foliage is the firing-step total G_tot
            foliage_grid[st.u_r, st.u_c] = canopies.generated[st.u_r, st.u_c]
            continue
        k = len(st.unique_targets)
        if k > 0:
            foliage_grid[st.u_r[st.t_u_idx], st.u_c[st.t_u_idx]] = 1.0 - st.q_t[:, st.t_single_bits].sum(axis=0)
        if len(st.non_t_idx) > 0:
            foliage_grid[st.non_t_r, st.non_t_c] = 1.0 - st.q_c[:, :, 0].sum(axis=1)
        for i, (bit, _, dr, dc, own_jam) in enumerate(st.cleared):
            # [P1 Eq. 21 (eq:conservation)] G_tot on a cleared target
            foliage_grid[dr, dc] = st.items[i] + st.occupied_unjammed(bit, own_jam)

    return _format_crimson_output(
        foliage_grid, bm_for_prod, disp_foliage_grids, disp_bm_used, return_per_step, return_disp_bm
    )


class _ExactComponent:
    """One connected component's 2^k tables for ``_crimson_exact_grid``."""

    def __init__(self, comp, win_cells, disp_specs, length, width, wart_occlusion, track_marg):
        u_set = set()
        for orig_d in comp:
            u_set.update(win_cells[orig_d])
        u_cells = sorted(u_set)

        n_u = len(u_cells)
        u_to_idx = {cell: i for i, cell in enumerate(u_cells)}
        self.u_to_idx = u_to_idx
        self.u_r = np.array([r for r, _ in u_cells], dtype=np.intp)
        self.u_c = np.array([c for _, c in u_cells], dtype=np.intp)

        unique_targets = []
        t_cell_to_bit = {}
        for orig_d in comp:
            rc = (disp_specs[orig_d][0], disp_specs[orig_d][1])
            if rc in u_to_idx and rc not in t_cell_to_bit:
                t_cell_to_bit[rc] = len(unique_targets)
                unique_targets.append(rc)
        self.unique_targets = unique_targets
        self.t_cell_to_bit = t_cell_to_bit

        k = len(unique_targets)
        n_mask = 1 << k
        masks = np.arange(n_mask, dtype=np.intp)
        self.masks = masks
        self.non_t_idx = np.array([i for i, cell in enumerate(u_cells) if cell not in t_cell_to_bit], dtype=np.intp)
        self.t_u_idx = np.array([u_to_idx[cell] for cell in unique_targets], dtype=np.intp)
        self.t_single_bits = np.array([1 << j for j in range(k)], dtype=np.intp)
        non_t_idx = self.non_t_idx

        self.non_t_r = self.u_r[non_t_idx]
        self.non_t_c = self.u_c[non_t_idx]

        # Precompute per-dispenser transition probabilities across all 2^k masks
        step_data = []
        for orig_d in comp:
            dr, dc, _ = disp_specs[orig_d]
            rc = (dr, dc)
            db = (1 << t_cell_to_bit[rc]) if rc in t_cell_to_bit else 0

            # [P1 Eq. 7 (eq:master)] 1 - m_d(S), m_d(S) = (1 - sum_{x in S} p_d(x))^9, for every target set S
            p_t = np.zeros(n_mask, dtype=np.float64)
            for j, (tr, tc) in enumerate(unique_targets):
                adr, adc = abs(dr - tr), abs(dc - tc)
                if adr <= 2 and adc <= 2:
                    pt_j = ((3 - adr) * (3 - adc)) / 81.0
                    half = 1 << j
                    p_t.reshape(-1, 2 * half)[:, half:] += pt_j
            alpha_t = 1.0 - (1.0 - p_t) ** 9

            if len(non_t_idx) > 0:
                adr_arr = np.abs(self.non_t_r - dr)
                adc_arr = np.abs(self.non_t_c - dc)
                in_mask = (adr_arr <= 2) & (adc_arr <= 2)
                in_local = np.flatnonzero(in_mask)
                out_local = np.flatnonzero(~in_mask)
                if len(in_local) > 0:
                    px_in = ((3 - adr_arr[in_local]) * (3 - adc_arr[in_local])) / 81.0
                    alpha_in = 1.0 - (1.0 - (px_in[:, None] + p_t[None, :])) ** 9
                else:
                    alpha_in = None
            else:
                in_local = np.empty(0, dtype=np.intp)
                out_local = np.empty(0, dtype=np.intp)
                alpha_in = None

            gather = None if db == 0 else (masks | db)
            step_data.append((orig_d, db, gather, alpha_t, in_local, out_local, alpha_in))
        self.step_data = step_data

        # cleared dispensers in firing order: (block's bit, jam chance, row, col, bit of the jam state).
        # One that can jam doubles the states, the first axis of q_t (second of q_c) being which have.
        # With wart occlusion any cleared block can be walled up by a wart block, so each gets a jam bit.
        cleared = []
        jam_bits = 0
        for orig_d in comp:
            dr, dc, is_cleared = disp_specs[orig_d]
            if is_cleared and (dr, dc) in t_cell_to_bit:
                lam = cleared_growth_chance(dr, dc, length, width)
                can_jam = lam > 0.0 or wart_occlusion
                cleared.append((1 << t_cell_to_bit[(dr, dc)], lam, dr, dc, 1 << jam_bits if can_jam else 0))
                jam_bits += can_jam
        self.cleared = cleared
        # [P1 §10.3 (subsec:stem_jam)] exact in 2^M with one jam bit per growing cleared target
        # [Heuristic — non-paper] memory cap on the state bits
        if jam_bits and k + jam_bits > MAX_EXACT_STATE_BITS:
            raise ValueError("Exact Tracking has too many overlapping dispensers that can jam")
        if (1 << k + jam_bits) * (1 + len(non_t_idx)) > MAX_EXACT_STATES:
            raise ValueError("Exact Tracking has too many overlapping dispensers")
        self.n_jam = 1 << jam_bits

        self.q_t = np.zeros((self.n_jam, n_mask), dtype=np.float64)
        self.q_t[0] = 1.0
        self.q_c = np.zeros((len(non_t_idx), self.n_jam, n_mask), dtype=np.float64)
        self.q_c[:, 0] = 1.0
        self.q_marg = np.ones(n_u, dtype=np.float64) if track_marg else None
        self.items = [0.0] * len(cleared)

    def marginals(self):
        """Q({x}) for every block of the component."""
        q_marg = np.empty(len(self.u_r), dtype=np.float64)
        if len(self.unique_targets) > 0:
            q_marg[self.t_u_idx] = self.q_t[:, self.t_single_bits].sum(axis=0)
        if len(self.non_t_idx) > 0:
            q_marg[self.non_t_idx] = self.q_c[:, :, 0].sum(axis=1)
        return q_marg

    def occupied_unjammed(self, bit, own_jam):
        """Chance a cleared block has foliage on it that isn't a jammed stem."""
        rows = [j for j in range(self.n_jam) if not j & own_jam]
        return float(np.sum(self.q_t[rows, 0] - self.q_t[rows, bit]))

    def clear(self):
        """[P1 Eq. 16 (eq:clear_map)] Q'(S) = Q(S minus C) on unjammed states; jammed ones keep the stem.

        Returns {cleared block: fungi grown there this cycle (the stems that jam it)}."""
        grown = {}
        masks = self.masks
        for i, (bit, lam, dr, dc, own_jam) in enumerate(self.cleared):
            occupied = self.occupied_unjammed(bit, own_jam)
            self.items[i] += occupied
            if lam > 0.0:
                grown[(dr, dc)] = lam * occupied
            without = masks & ~bit
            for j in range(self.n_jam):
                if j & own_jam:  # already jammed: the stem stays
                    continue
                for name in ("q_t", "q_c"):
                    state = getattr(self, name)
                    before = state[..., j, :].copy()
                    after = before[..., without]
                    if own_jam and lam > 0.0:
                        # of the states with something on the block, `lam` jam, the rest are broken
                        jammed = lam * (after - before[..., without | bit])
                        state[..., j | own_jam, :] += np.where(masks & bit, 0.0, jammed)
                        after = after - jammed
                    state[..., j, :] = after
            if self.q_marg is not None:
                self.q_marg[self.u_to_idx[(dr, dc)]] = float(self.q_t[:, bit].sum())
        return grown

    def apply_canopies(self, canopies, sigma_grid, pop_grid):
        """This cycle's mid-harvest hats on the 2^k tables (each block emptied or walled up independently)."""
        masks = self.masks
        if canopies.root_popping:
            # e' = c + (1 - c) e on each block: Q'(S + y) = c_y Q'(S) + (1 - c_y) Q'(S + y), one block at a time
            c = canopies.pop_chance(pop_grid, self.marginals(), self.u_r, self.u_c)
            for j, cell in enumerate(self.unique_targets):
                c_j = float(c[self.u_to_idx[cell]])
                if c_j <= 0.0:
                    continue
                bit = 1 << j
                for state in (self.q_t, self.q_c):
                    v = state.reshape(state.shape[:-1] + (len(masks) // (2 * bit), 2, bit))
                    v[..., 1, :] = c_j * v[..., 0, :] + (1.0 - c_j) * v[..., 1, :]
            if len(self.non_t_idx) > 0:
                c_x = c[self.non_t_idx][:, None, None]
                self.q_c *= 1.0 - c_x
                self.q_c += c_x * self.q_t[None]
        if canopies.wart_occlusion:
            # [P1 §11.1 PBLOCK] Q'(S) = prod_{y in S} sigma(y) Q(S) on blocks that can't be cleared
            sig = sigma_grid[self.u_r, self.u_c]
            jam_of = {bit: (own_jam, i) for i, (bit, _, _, _, own_jam) in enumerate(self.cleared)}
            factor = np.ones(len(masks), dtype=np.float64)
            for j, cell in enumerate(self.unique_targets):
                bit = 1 << j
                s_j = float(sig[self.u_to_idx[cell]])
                if bit in jam_of:
                    if s_j < 1.0:
                        self._wall_up(bit, jam_of[bit][0], 1.0 - s_j)
                    continue
                factor[(masks & bit) != 0] *= s_j
            self.q_t *= factor
            if len(self.non_t_idx) > 0:
                self.q_c *= factor
                self.q_c *= sig[self.non_t_idx][:, None, None]
        if self.q_marg is not None:
            self.q_marg = self.marginals()

    def _wall_up(self, bit, own_jam, chance):
        """A wart block lands on an empty cleared block with ``chance``: it can't be cleared, so it jams for good.

        On unjammed states Q_j(S) -> Q_j(S) - w Q_j(S + t); the walled-up ones (t full) join the jammed states."""
        hi = len(self.masks) // (2 * bit)
        for j in range(self.n_jam):
            if j & own_jam:
                continue
            for state in (self.q_t, self.q_c):
                v = state[..., j, :].reshape(state[..., j, :].shape[:-1] + (hi, 2, bit))
                walled = chance * v[..., 1, :]
                t = state[..., j | own_jam, :].reshape(v.shape)
                t[..., 0, :] += walled
                v[..., 0, :] -= walled
                v[..., 1, :] -= walled


def calc_crimson_grid(
    length,
    width,
    disp_coords,
    cycles,
    blocked_blocks,
    solver_type=SOLVER_KIRKWOOD,
    return_per_step=False,
    return_disp_bm=False,
    wart_occlusion=False,
    root_popping=False,
):
    """Evaluate Crimson nylium foliage grid and bone meal using the requested solver.

    Supports ``SOLVER_LIGHT`` (uncorrelated), ``SOLVER_KIRKWOOD`` (Pairs + Frechet-clipped
    Kirkwood closure), and ``SOLVER_EXACT`` (connected-component 2^M_comp subset recursion).
    """
    if solver_type not in (SOLVER_LIGHT, SOLVER_KIRKWOOD, SOLVER_EXACT):
        raise ValueError(f"Unknown solver_type: {solver_type!r}")
    _check_not_blocked(disp_coords, blocked_blocks)

    m = len(disp_coords)
    if m == 0 or cycles <= 0:
        foliage_grid = np.zeros((length, width), dtype=np.float64)
        dfg = np.zeros((m, max(0, cycles), length, width), dtype=np.float64) if return_per_step else None
        return _format_crimson_output(
            foliage_grid, 0.0, dfg, [0.0] * m, return_per_step, return_disp_bm
        )

    if solver_type == SOLVER_LIGHT:
        if return_per_step or wart_occlusion or root_popping:
            out = _crimson_foliage_grid_per_step(
                length, width, disp_coords, cycles, blocked_blocks, return_disp_bm=return_disp_bm,
                wart_occlusion=wart_occlusion, root_popping=root_popping,
            )
            if return_per_step:
                return out
            return out[:2] + out[3:]  # drop the per-step grids nobody asked for
        return _crimson_foliage_grid(
            length, width, disp_coords, cycles, blocked_blocks, return_disp_bm=return_disp_bm
        )

    disp_specs = _extract_disp_specs(disp_coords)
    blocked_set = {
        (int(r), int(c)) for r, c in blocked_blocks if 0 <= int(r) < length and 0 <= int(c) < width
    }
    if solver_type == SOLVER_KIRKWOOD:
        return _crimson_kirkwood_grid(
            length, width, disp_specs, cycles, blocked_set, return_per_step,
            return_disp_bm=return_disp_bm, wart_occlusion=wart_occlusion, root_popping=root_popping,
        )
    return _crimson_exact_grid(
        length, width, disp_specs, cycles, blocked_set, return_per_step, return_disp_bm=return_disp_bm,
        wart_occlusion=wart_occlusion, root_popping=root_popping,
    )


def calc_crimson_grid_with_bm(
    length,
    width,
    disp_coords,
    cycles,
    blocked_blocks,
    solver_type=SOLVER_KIRKWOOD,
    return_per_step=False,
):
    """Evaluate Crimson nylium grid along with exact per-dispenser bone meal used."""
    return calc_crimson_grid(
        length,
        width,
        disp_coords,
        cycles,
        blocked_blocks,
        solver_type=solver_type,
        return_per_step=return_per_step,
        return_disp_bm=True,
    )


def fast_calc_fung_dist(length, width, nylium_type, disp_coords, cycles, blocked_blocks,
                        solver_type=SOLVER_LIGHT, compost_effic=1.0,
                        post_growth_cycles=None, wart_occlusion=False, root_popping=False):
    """Calculate the distribution of foliage for a given set of dispenser offsets fast"""
    if nylium_type == WARPED:
        return warped_calc_fung_dist(length, width, disp_coords, cycles, blocked_blocks, compost_effic,
                                     post_growth_cycles=post_growth_cycles)

    need_per_step = post_growth_cycles is not None
    out = calc_crimson_grid(
        length, width, disp_coords, cycles, blocked_blocks,
        solver_type=solver_type, return_per_step=need_per_step,
        wart_occlusion=wart_occlusion, root_popping=root_popping,
    )
    if need_per_step:
        foliage_grid, bm_for_prod, disp_foliage_grids = out
        chances_c = crimson_fungus_chances_per_cycle(length, width, disp_coords, cycles, post_growth_cycles)
        fungi = float(np.sum(disp_foliage_grids * chances_c[None, :, :, :]))
    else:
        foliage_grid, bm_for_prod = out
        # [P1 Eq. 24 (eq:freal)] F_real
        fungi = np.sum(foliage_grid * crimson_fungus_chances(length, width, disp_coords))
    # [P1 Eq. 22-23 (eq:compost, eq:bprod)] theta = 1: C_comp = G_tot - F_real, B_prod = B_raw - eta C_comp / (133/13)
    bm_from_compost = compost_effic * (np.sum(foliage_grid) - fungi) / FOLIAGE_PER_BM
    return fungi, bm_for_prod - bm_from_compost

def warped_calc_fung_dist(length, width, disp_coords, cycles, blocked_blocks, compost_effic=1.0,
                          post_growth_cycles=None):
    """Calculate the distribution of foliage for warped separately to crimson as it's slower"""
    foliage_grid, des_fungi_grid, sprouts_grid, twisting_grid, bm_for_prod = \
        _warped_foliage_grids(length, width, disp_coords, cycles, blocked_blocks, post_growth_cycles)

    total_des_fungi = np.sum(des_fungi_grid)
    # Sprouts don't drop as an item here, and twisting vines only have a 1/3 chance of dropping
    composted_plants = np.sum(foliage_grid - sprouts_grid - (1 - TWISTING_COMPOST_WEIGHT) * twisting_grid) - total_des_fungi
    bm_from_compost = compost_effic * composted_plants / FOLIAGE_PER_BM
    return total_des_fungi, bm_for_prod - bm_from_compost

def fast_calc_hf_dist(length, width, nylium_type, disp_coords, cycles, blocked_blocks,
                      solver_type=SOLVER_LIGHT):
    """Doesn't take into account stem occlusion (for speed), but should still optimise fine

    [Heuristic — non-paper] wart blocks from the measured huge fungus heatmap."""
    p_length = length
    p_width = width
    if nylium_type == WARPED:
        return warped_calc_hf_dist(p_length, p_width, disp_coords, cycles, blocked_blocks)
    
    foliage_grid, bm_for_prod = calc_crimson_grid(
        p_length, p_width, disp_coords, cycles, blocked_blocks, solver_type=solver_type
    )

    fungi_grid = foliage_grid * crimson_fungus_chances(p_length, p_width, disp_coords)
    bm_from_compost = (np.sum(foliage_grid) - np.sum(fungi_grid)) / FOLIAGE_PER_BM
    bm_for_prod -= bm_from_compost

    hf_width = NT_MAX_RAD + p_width + NT_MAX_RAD
    hf_length = NT_MAX_RAD + p_length + NT_MAX_RAD
    hf_grid = np.zeros((NT_MAX_HT, hf_length, hf_width))  # indexed [y, z (length), x (width)]

    # Create coordinate grids
    nylium_x, nylium_z = np.meshgrid(np.arange(p_width), np.arange(p_length))
    y, z, x = np.meshgrid(np.arange(NT_MAX_HT), np.arange(NT_MAX_WD), np.arange(NT_MAX_WD))

    # Calculate heatmap weighting
    heatmap_weighting = fungi_grid

    # Iterate through each x,z coord in the nylium grid/platform 
    for nylium_x_idx, nylium_z_idx in np.ndindex(nylium_x.shape):
        nylium_x_curr = nylium_x[nylium_x_idx, nylium_z_idx]
        nylium_z_curr = nylium_z[nylium_x_idx, nylium_z_idx]
        heatmap_weighting_curr = heatmap_weighting[nylium_x_idx, nylium_z_idx]

        # Calculate weighted chance for all y,z,x coordinates
        weighted_chance = heatmap_weighting_curr * heatmap_array_xyz[2, y, z, x]

        # Update hf_grid for all y,z,x coordinates
        curr = hf_grid[y, nylium_z_curr + z, nylium_x_curr + x]
        hf_grid[y, nylium_z_curr + z, nylium_x_curr + x] += (1 - curr) * weighted_chance

    total_wb = np.sum(hf_grid)
    return total_wb, bm_for_prod

def warped_calc_hf_dist(p_length, p_width, disp_coords, cycles, blocked_blocks):
    """Calculate the distribution of foliage and wart blocks for warped separately to crimson"""
    foliage_grid, des_fungi_grid, sprouts_grid, twisting_grid, bm_for_prod = \
        _warped_foliage_grids(p_length, p_width, disp_coords, cycles, blocked_blocks)

    # Only 1 in 3 twisting vines drop an item, same as in warped_calc_fung_dist and the backend
    bm_from_compost = np.sum(
        foliage_grid - des_fungi_grid - sprouts_grid - (1 - TWISTING_COMPOST_WEIGHT) * twisting_grid
    ) / FOLIAGE_PER_BM

    width = NT_MAX_RAD + p_width + NT_MAX_RAD
    length = NT_MAX_RAD + p_length + NT_MAX_RAD
    hf_grid = np.zeros((NT_MAX_HT, length, width))  # indexed [y, z (length), x (width)]

    # Create coordinate grids
    nylium_x, nylium_z = np.meshgrid(np.arange(p_width), np.arange(p_length))
    y, z, x = np.meshgrid(np.arange(NT_MAX_HT), np.arange(NT_MAX_WD), np.arange(NT_MAX_WD))

    # Iterate through each x,z coord in the nylium grid/platform 
    for nylium_x_idx, nylium_z_idx in np.ndindex(nylium_x.shape):
        nylium_x_curr = nylium_x[nylium_x_idx, nylium_z_idx]
        nylium_z_curr = nylium_z[nylium_x_idx, nylium_z_idx]

        heatmap_weighting_curr = des_fungi_grid[nylium_x_idx, nylium_z_idx]

        # Calculate weighted chance for all y,z,x coordinates
        weighted_chance = heatmap_weighting_curr * heatmap_array_xyz[2, y, z, x]

        # Update hf_grid for all y,z,x coordinates
        curr = hf_grid[y, nylium_z_curr + z, nylium_x_curr + x]
        hf_grid[y, nylium_z_curr + z, nylium_x_curr + x] += (1 - curr) * weighted_chance

    total_wb = np.sum(hf_grid)
    return total_wb, bm_for_prod - bm_from_compost
