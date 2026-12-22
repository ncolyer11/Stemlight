"""Score every firing order of one or many sets with the y+1 options (wart occlusion, root popping) and finite
post-round growth, all orders at once, on the CPU.

Same maths as ``calc_crimson_grid`` (Light and Pairs + Kirkwood) with ``_MidHarvestCanopies`` and
``crimson_fungus_chances_per_cycle``, scored per order, but every numpy operation covers all the orders (and all the
sets of a chunk) at once and orders that start the same way share their work. The structure follows the GPU scorer
(``src.optimiser.gpu_scoring``): a firing tree for the first cycle, the same order table for later ones, and the
cycle boundary (clearing, hats, popped roots, wart blocks) done for every row together.

Cells are the engine's cell numbers (``engine.raw_to_act``): the platform's blocks less its blocked ones.
"""
import itertools
from typing import Optional, Sequence, Tuple

import numpy as np

from src.model import native
from src.model.batch_orders import kirkwood_triple
from src.core.constants import (
    CRMS_FUNG_CHANCE, CRMS_ROOTS_CHANCE, FUNG_GROWTH_CHANCE,
    WART_Y1_LOW_PROB, WART_Y1_RING2_AIR_PROB, WART_Y1_RING2_PROB,
)

# the orders of a set grow as m!; beyond this the arrays stop fitting in the cache
MAX_Y1_DISPENSERS = 7
# about this many bytes of pair state (sets x orders x m x blocks x 8) per chunk of sets
CHUNK_BYTES = 24 * 1024 * 1024
# the native kernel scores this many (set, order) pairs per call (24 bytes of results each)
NATIVE_CHUNK_TASKS = 1 << 18

_trees: dict = {}


def _firing_tree(m: int, first_choices: Optional[Tuple[int, ...]] = None) -> tuple:
    """(levels, later, final): ``levels[h]`` is (parent row, position firing, positions still to fire after it, all
    other positions) for firing h of the first cycle; ``later[h]`` is the last three for every order in later
    cycles; ``final`` the orders (positions), in itertools.permutations order."""
    key = (m, first_choices)
    if key not in _trees:
        levels, prefixes = [], [()]
        for h in range(m):
            parent, fires, remain, others, nxt = [], [], [], [], []
            for row, prefix in enumerate(prefixes):
                for k in (first_choices if h == 0 and first_choices is not None else range(m)):
                    if k not in prefix:
                        parent.append(row)
                        fires.append(k)
                        remain.append([e for e in range(m) if e != k and e not in prefix])
                        others.append([e for e in range(m) if e != k])
                        nxt.append(prefix + (k,))
            levels.append((
                np.array(parent, dtype=np.intp), np.array(fires, dtype=np.intp),
                np.array(remain, dtype=np.intp).reshape(len(fires), m - h - 1),
                np.array(others, dtype=np.intp).reshape(len(fires), m - 1),
            ))
            prefixes = nxt
        final = np.array(prefixes, dtype=np.intp).reshape(len(prefixes), m)
        later = [
            (final[:, h].copy(), np.ascontiguousarray(final[:, h + 1:]),
             np.array([[e for e in range(m) if e != row[h]] for row in prefixes], dtype=np.intp).reshape(len(prefixes), m - 1))
            for h in range(m)
        ]
        _trees[key] = (levels, later, final)
    return _trees[key]


def all_orders(m: int) -> np.ndarray:
    """Every firing order as positions, in the column order of ``score_sets_y1``'s results."""
    return _firing_tree(m)[2]


def _fire(engine, cells, q0, p, parent, fires, others, keep_own):
    """Fire position ``fires[r]`` in row r of every set. Returns (q, p, bone meal used); ``p`` None when no pair rows
    were wanted (always, for Light). With ``parent`` None the rows carry on and ``p`` is changed in place."""
    n = engine.n
    td = cells[:, fires]  # (sets, rows)
    qtd = np.take_along_axis(q0, td[:, :, None], axis=2)  # [P1 Eq. 13 (eq:final)] B_raw += Q(t_d)
    at_td = np.arange(n) == td[:, :, None]
    if p is None:
        # [P1 Eq. 2 (eq:stem)] Light: Q'(x) = Q(x)(1 - s_d(x) Q(t_d)); the target Q'(t_d) = (1 - s_0) Q(t_d)
        q1 = q0 * (1.0 - engine.s_cell[td] * qtd)
        return np.where(at_td, qtd * engine.one_m_sdiag, q1), None, qtd[:, :, 0]
    rows = np.arange(len(fires))
    own = p[:, rows if parent is None else parent, fires]
    q1 = q0 - engine.s_cell[td] * own  # [P1 Eq. 8 (eq:c1), P2 Eq. 1 (eq:kirk_Q)]
    count = others.shape[1]
    if not count and not keep_own:
        return q1, None, qtd[:, :, 0]
    p1 = p if parent is None else p[:, parent]
    if keep_own:
        q1td = np.take_along_axis(q1, td[:, :, None], axis=2)
        p1[:, rows, fires] = np.where(at_td, q1td, engine.m9_self[td] * own)  # [P1 Eq. 9 (eq:c2)]
    if count:
        te = cells[:, others]  # (sets, rows, count)
        qxe = p1[:, rows[:, None], others]
        qed = np.take_along_axis(qxe, td[:, :, None, None], axis=3)
        qte = np.take_along_axis(q0, te, axis=2)[..., None]
        q1te = np.take_along_axis(q1, te, axis=2)[..., None]
        qtd4 = qtd[:, :, :, None]
        qx = q0[:, :, None, :]
        qxd = own[:, :, None, :]
        # [P1 Eq. 12 (eq:kirk), P2 Eq. 5 (eq:kappa)] Kirkwood triple clipped to its Frechet range; 0/0 guard drops kappa to its floor
        denom = qx * (qte * qtd4)
        positive = denom > 1e-15
        raw = np.where(positive, (qxe * qxd * qed) / np.where(positive, denom, 1.0), 0.0)
        low = np.maximum(0.0, np.maximum(qxe + qxd - qx, np.maximum(qxe + qed - qte, qxd + qed - qtd4)))
        kappa = np.minimum(np.maximum(raw, low), np.minimum(qxe, np.minimum(qxd, qed)))
        alpha = engine.alpha_all[td[:, :, None, None], te[..., None], np.arange(n)]
        new = qxe - alpha * kappa  # [P1 Eq. 11 (eq:c4)]
        new = np.where(at_td[:, :, None, :], engine.m9_pair_scalar[td[:, :, None], te][..., None] * qed, new)  # [P1 Eq. 10 (eq:c3)]
        new = np.where(np.arange(n) == te[..., None], q1te, new)
        p1[:, rows[:, None], others] = new
    return q1, p1, qtd[:, :, 0]


def _at(values, cells, xp=np):
    """``values[set, row, cells[set, k]]`` for every dispenser k: (sets, rows, m)."""
    index = xp.broadcast_to(cells[:, None, :], (cells.shape[0], values.shape[1], cells.shape[1]))
    return xp.take_along_axis(values, xp.ascontiguousarray(index), axis=2)


# ``jams`` is ``batch_orders.Unjammed`` for every row of every set: [u, both], (sets, rows, m, blocks) and
# (sets, rows, m, m). These four take ``xp``, NumPy or CuPy, as the GPU scoring uses them too.

def _new_jams(xp, q, m):
    sets, rows, n = q.shape
    return [xp.repeat(q[:, :, None, :], m, axis=2), xp.ones((sets, rows, m, m), dtype=q.dtype)]


def _fire_jams(xp, s_cell, cells, q0, q1, own, jams, a, fires):
    """``Unjammed.fire`` for position ``fires[r]`` in row r of every set."""
    u = jams[0]
    sets, rows, m, n = u.shape
    td = cells[:, fires]
    at_td = (xp.arange(n) == td[:, :, None])[:, :, None, :]
    s = s_cell[td]
    qed = xp.take_along_axis(u, xp.repeat(td[:, :, None, None], m, axis=2), axis=3)
    qtd = xp.take_along_axis(q0, td[:, :, None], axis=2)[..., None]
    kappa = kirkwood_triple(q0[:, :, None, :], a[..., None], qtd, u, own[:, :, None, :], qed, xp)
    new = xp.where(at_td, u * (1.0 - s[:, :, None, :]), u - s[:, :, None, :] * kappa)
    r = xp.arange(rows)
    new[:, r, fires] = u[:, r, fires] - s * own  # exact: it only fires when it isn't jammed
    k = xp.arange(m)
    new[xp.arange(sets)[:, None, None], r[None, :, None], k[None, None, :], cells[:, None, :]] = _at(q1, cells, xp)
    jams[0] = new


def _limit_jams(xp, cells, q, p, jams, a):
    """``Unjammed.limit`` for every row."""
    u, both = jams
    sets, rows, m, _ = u.shape
    a_d, qx = a[..., None], q[:, :, None, :]
    jams[0] = xp.minimum(xp.maximum(u, xp.maximum(p, qx + a_d - 1.0)), xp.maximum(p, a_d * qx))
    k = xp.arange(m)
    pair = p[xp.arange(sets)[:, None, None, None], xp.arange(rows)[None, :, None, None], k[None, None, :, None], cells[:, None, None, :]]
    a_e = a[:, :, None, :]
    jams[1] = xp.minimum(xp.maximum(both, xp.maximum(pair, a_d + a_e - 1.0)), xp.maximum(pair, a_d * a_e))


def _clear_slot(xp, growth, cells, q, p, state, jams, fires, clearing):
    """Clear the dispenser at position ``fires[r]`` of row r, after a cycle, where ``clearing`` (sets, rows) says it is
    a cleared one: ``batch_orders.clear_pairs`` for all rows at once. ``p``, ``state`` and ``jams`` (None for Light)
    change in place; returns q. ``state`` is (a, items, grown): the chance it isn't jammed and the foliage it has had,
    per position, and the fungi grown on the cleared blocks. ``growth`` is each block's lambda."""
    a, items, grown = state
    sets, rows_n, n = q.shape
    rows = xp.arange(rows_n)
    td = cells[:, fires]
    lam = growth[td]
    a_k = a[:, rows, fires]
    at_td = xp.arange(n) == td[:, :, None]
    qtd = xp.take_along_axis(q, td[:, :, None], axis=2)[:, :, 0]
    # [P1 §10.3, Eq. 26 (eq:jam_marginal)] occupancy a_d - Q(t_d); a'_d = Q'(t_d) = (1 - lambda_d) a_d + lambda_d Q(t_d)
    occupied = xp.maximum(0.0, a_k - qtd)
    new_a = qtd + (1.0 - lam) * occupied
    if p is not None:
        u, both = jams
        m = cells.shape[1]
        here, keep = clearing[:, :, None], (1.0 - lam)[:, :, None]
        at_set, at_row, k = xp.arange(sets)[:, None, None], rows[None, :, None], xp.arange(m)[None, None, :]
        own = p[:, rows, fires]
        row = xp.where(at_td, new_a[:, :, None], own + keep * (u[:, rows, fires] - own))
        at = (at_set, at_row, k, td[:, :, None])
        u_td = u[at]
        pair = u_td + keep * (both[:, rows, fires] - u_td)
        p[at] = xp.where(here, _at(row, cells, xp), p[at])
        p[:, rows, fires] = xp.where(here, row, own)
        u[at] = xp.where(here, pair, u_td)
        u[:, rows, fires] = xp.where(here, row, u[:, rows, fires])
        both[:, rows, fires] = xp.where(here, pair, both[:, rows, fires])
        at = (at_set, at_row, k, fires[None, :, None])
        both[at] = xp.where(here, pair, both[at])
    q = xp.where(at_td & clearing[:, :, None], new_a[:, :, None], q)
    a[:, rows, fires] = xp.where(clearing, new_a, a_k)
    gone = xp.where(clearing, occupied, 0.0)
    items[:, rows, fires] += gone
    if grown is not None:  # [P1 §11.1] a fungus grows on the cleared block with chance lambda of what was on it
        grown[xp.arange(sets)[:, None], rows[None, :], td] += lam * gone
    return q


def _pop_jams(jams, chance, a):
    """A hat empties each occupied block with ``chance``, jammed dispenser or not."""
    cx = chance[:, :, None, :]
    jams[0] = cx * a[..., None] + (1.0 - cx) * jams[0]


def _wall_jams(jams, sigma, sigma_t):
    """No new wart block lands on each block with chance ``sigma``, ``sigma_t`` at the dispensers (there it jams)."""
    jams[0] *= sigma[:, :, None, :] * sigma_t[..., None]
    jams[1] *= sigma_t[:, :, :, None] * sigma_t[:, :, None, :]


class _Hats:
    """What the hats of the fungi grown between cycles do to each block (``_MidHarvestCanopies.grow``), for any
    number of rows at once, by shifting the platform's grid (blocked blocks hold no fungi, so they stay 0)."""

    def __init__(self, engine, wart_occlusion, root_popping):
        self.length, self.width = engine.length, engine.width
        self.raw = np.asarray(engine.cells, dtype=np.intp)
        self.wart_occlusion, self.root_popping = bool(wart_occlusion), bool(root_popping)
        self.p1 = WART_Y1_LOW_PROB
        self.p2 = WART_Y1_RING2_AIR_PROB if wart_occlusion else WART_Y1_LOW_PROB
        length, width = self.length, self.width
        self.offsets = []
        for dr in range(-2, 3):
            for dc in range(-2, 3):
                if dr == dc == 0:
                    continue
                self.offsets.append((
                    max(abs(dr), abs(dc)),
                    (Ellipsis, slice(max(0, dr), length + min(0, dr)), slice(max(0, dc), width + min(0, dc))),
                    (Ellipsis, slice(max(0, -dr), length + min(0, -dr)), slice(max(0, -dc), width + min(0, -dc)))))

    def __call__(self, grown):
        """(sigma, pop) over the active blocks: the chance no new y+1 wart block lands on each, and that a hat pops
        its roots. ``grown`` is (sets, rows, blocks)."""
        sets, rows, n = grown.shape
        full = np.zeros((sets, rows, self.length * self.width))
        full[:, :, self.raw] = grown
        full = full.reshape(sets, rows, self.length, self.width)
        miss = sigma = f1 = f2 = fs = None
        if self.root_popping:
            miss = np.ones_like(full)
            f1, f2 = 1.0 - full * self.p1, 1.0 - full * self.p2
        if self.wart_occlusion:
            sigma = np.ones_like(full)
            fs = 1.0 - full * WART_Y1_RING2_PROB
        for ring, y, z in self.offsets:
            if miss is not None:
                miss[y] *= (f1 if ring == 1 else f2)[z]
            if sigma is not None and ring == 2:
                sigma[y] *= fs[z]
        flat = lambda a: a.reshape(sets, rows, -1)[:, :, self.raw]  # noqa: E731
        return (flat(sigma) if sigma is not None else None), (1.0 - flat(miss) if miss is not None else None)


def _between_cycles(hats, engine, cells, q, p, roots, waiting, state, cleared, jams):
    """What the fungi grown during the harvest do between two cycles, in every row at once. Returns (q, roots, waiting)
    and changes ``p``, ``state`` and ``jams`` in place. ``_kirkwood_canopy_step`` for all rows."""
    grown = FUNG_GROWTH_CHANCE * waiting
    waiting = waiting - grown
    if state is not None and state[2] is not None:
        grown = grown + state[2]
        state[2][...] = 0.0
    if cleared is not None:
        roots = roots * (1.0 - cleared)
    sigma, pop = hats(grown)
    if hats.root_popping:
        occupied = np.maximum(1.0 - q, 1e-300)
        chance = np.clip(pop * roots / occupied, 0.0, 1.0)  # a hat empties an occupied block with this chance
        roots = roots * (1.0 - pop)
        if p is not None:
            ct, qt = _at(chance, cells)[..., None], _at(q, cells)[..., None]
            cx = chance[:, :, None, :]
            # P_e'(x) = E[e'_x e'_te] when each block is emptied independently with chance c
            p[...] = cx * ct + cx * (1.0 - ct) * qt + (1.0 - cx) * ct * q[:, :, None, :] + (1.0 - cx) * (1.0 - ct) * p
        q = chance + (1.0 - chance) * q
        if jams is not None:
            _pop_jams(jams, chance, state[0])
    if hats.wart_occlusion:
        sigma_t = _at(sigma, cells)
        q = q * sigma
        if p is not None:
            p *= sigma[:, :, None, :]
            p *= sigma_t[..., None]
        if state is not None:  # a wart block on an emptied cleared block can't be cleared: jammed for good
            state[0] *= sigma_t
        if jams is not None:
            _wall_jams(jams, sigma, sigma_t)
    if p is not None:
        sets, rows, _ = q.shape
        k = np.arange(cells.shape[1])
        p[np.arange(sets)[:, None, None], np.arange(rows)[None, :, None], k[None, None, :], cells[:, None, :]] = _at(q, cells)
        if jams is not None:
            jams[0][np.arange(sets)[:, None, None], np.arange(rows)[None, :, None], k[None, None, :], cells[:, None, :]] = _at(q, cells)
    return q, roots, waiting


def score_sets_y1(
    engine, cells: np.ndarray, cycles: int, clear: Optional[np.ndarray] = None,
    wart_occlusion: bool = False, root_popping: bool = False, post_growth_cycles: Optional[int] = None,
    first_choices: Optional[Sequence[int]] = None, chunk_bytes: int = CHUNK_BYTES,
    floor: Optional[float] = None, use_native: Optional[bool] = None, orders: Optional[np.ndarray] = None,
) -> tuple:
    """Score every firing order of many sets. ``cells`` is (sets, m) engine cell numbers, ``clear`` (sets, m) True
    where that position is a cleared dispenser. Returns (fungi, raw_bm, compost, final): the first three are
    (sets, orders), and column j fires ``cells[s][final[j]]`` in order (``final`` is (orders, m) positions, the same
    for every set; ``all_orders(m)`` unless ``first_choices`` limits what may fire first).

    ``fungi`` is the sum over cycles of the foliage each put on times its chance of becoming a fungus (1/9, times
    gamma_c with finite ``post_growth_cycles``, lambda on a cleared block), raw_bm the bone meal used and compost the
    rest of the foliage; as ``bnb._crimson_full`` has them.

    With ``floor`` (a score a row must still be able to reach), a row whose exact state when the last cycle starts
    can't reach it even with the largest foliage that cycle could put on (``_last_cycle_bound``) is not carried
    through that cycle: its ``fungi`` is -inf and its other results are 0. Every other row is scored as without.

    With the optional native kernel built (``src.model.native``) it does the same per order in C for Kirkwood (the same bound and
    1e-9 slack, never in Light, where it would cost as much as it saves; a row is left out on its own, where NumPy leaves a row out only if no set of the batch reaches the
    floor, so the kernel may leave out a row NumPy scores; both only ever leave out rows below the floor) with the same
    results to rounding error; ``use_native`` False forces NumPy, True insists on the kernel.

    ``orders`` ((rows, m) positions) scores just those firing orders instead of every one (``first_choices`` is then
    ignored): for a search that can leave some out (it needs no firing tree with the kernel).
    """
    cells = np.asarray(cells, dtype=np.intp)
    sets, m = cells.shape
    first = None if first_choices is None else tuple(int(k) for k in first_choices)
    final = _firing_tree(m, first)[2] if orders is None else np.asarray(orders, dtype=np.intp).reshape(-1, m)
    if use_native or (use_native is None and sets and native.available() and m <= native.MAX_DISPENSERS):
        step = max(1, NATIVE_CHUNK_TASKS // max(1, len(final)))
        parts = [native.score_sets_y1(engine, cells[a:a + step], cycles, None if clear is None else np.asarray(clear)[a:a + step],
                                      wart_occlusion, root_popping, post_growth_cycles, orders=final, floor=floor)
                 for a in range(0, sets, step)]
        if not parts:
            empty = np.zeros((0, len(final)))
            return empty, empty.copy(), empty.copy(), final
        return (*(np.concatenate([part[i] for part in parts]) for i in range(3)), final)
    if orders is not None:  # NumPy: every order, then the asked-for columns
        every = _firing_tree(m, None)[2]
        where = {tuple(row): i for i, row in enumerate(every.tolist())}
        keep = np.array([where[tuple(row)] for row in final.tolist()], dtype=np.intp)
        fungi, bm, compost, _ = score_sets_y1(engine, cells, cycles, clear, wart_occlusion, root_popping,
                                              post_growth_cycles, None, chunk_bytes, floor, False)
        return fungi[:, keep], bm[:, keep], compost[:, keep], final
    if clear is not None:
        clear = np.asarray(clear, dtype=bool).reshape(sets, m)
    per_set = max(1, len(final) * m * engine.n * 8)
    step = max(1, chunk_bytes // per_set)
    parts = [
        _score_chunk(engine, cells[a:a + step], cycles, None if clear is None else clear[a:a + step],
                     wart_occlusion, root_popping, post_growth_cycles, first, floor)
        for a in range(0, sets, step)
    ]
    if not parts:
        empty = np.zeros((0, len(final)))
        return empty, empty.copy(), empty.copy(), final
    return (*(np.concatenate([part[i] for part in parts]) for i in range(3)), final)


def score_all_orders_y1(
    engine, cells: Sequence[int], cycles: int, cleared_cells: Tuple[int, ...] = (),
    wart_occlusion: bool = False, root_popping: bool = False, post_growth_cycles: Optional[int] = None,
    first_choices: Optional[Sequence[int]] = None, floor: Optional[float] = None, orders: Optional[np.ndarray] = None,
) -> tuple:
    """(orders, fungi, raw_bm, compost) for one set, like ``batch_orders.score_all_orders`` with
    ``return_compost``: ``orders[i]`` are the cells in the order they fire, and fungi / raw_bm / compost are what
    ``calc_crimson_grid`` (with the same options, per order) gives. ``cleared_cells`` are cells of ``cells``."""
    cells = np.asarray(cells, dtype=np.intp)
    clear = np.array([[int(c) in set(map(int, cleared_cells)) for c in cells]])
    fungi, bm, compost, final = score_sets_y1(
        engine, cells[None], cycles, clear, wart_occlusion, root_popping, post_growth_cycles, first_choices, floor=floor,
        orders=orders)
    return cells[final], fungi[0], bm[0], compost[0]


def _last_cycle_bound(engine, cells, q, p, fungi, weight):
    """Upper bound on a row's fungi once the last cycle is done, from its exact state when that cycle starts (``q``,
    ``p`` and the ``fungi`` of the cycles before, all (sets, rows, ...)); ``weight`` (sets, 1, blocks) is what a unit
    of foliage put on each block is worth (1/9 x gamma_c, or lambda on a cleared block).

    The foliage the cycle puts on block x is G(x) = sum over the firings d of s_d(x) P_d(x) at that moment (Light:
    Q(x) Q(t_d); the target takes s_0 Q(t_d)), and neither Q nor any P_d ever rises inside a cycle, so
    G(x) <= min(Q(x), sum_d s_d(x) P_d(x)) with every term taken at the start of the cycle."""
    sd = engine.s_cell[cells]  # (sets, m, blocks): s_d(x)
    if p is None:
        qtd = _at(q, cells)  # (sets, rows, m)
        at_td = np.arange(engine.n) == cells[:, :, None]  # (sets, m, blocks)
        off = np.where(at_td, 0.0, sd)
        g = q * (qtd @ off) + engine.s_diag * q * at_td.any(axis=1)[:, None, :]
    else:
        g = np.zeros_like(q)
        for k in range(cells.shape[1]):
            g += sd[:, k][:, None, :] * p[:, :, k, :]
    return fungi + (weight * np.minimum(q, g)).sum(axis=2)


def _score_chunk(engine, cells, cycles, clear, wart_occlusion, root_popping, post_growth_cycles, first, floor=None):
    sets, m = cells.shape
    n = engine.n
    light = not engine.has_pair_state
    levels, later, final = _firing_tree(m, first)
    if post_growth_cycles is None:
        chances = None
    else:
        r_pre = max(0, int(post_growth_cycles))
        chances = [CRMS_FUNG_CHANCE * (1.0 - (1.0 - FUNG_GROWTH_CHANCE) ** ((cycles - c) + r_pre)) for c in range(cycles)]
    hats = _Hats(engine, wart_occlusion, root_popping) if (wart_occlusion or root_popping) and cycles >= 2 else None
    clearing_any = clear is not None and bool(clear.any())  # cleared blocks grow fungi by their own chance, even in one cycle
    is_clear = clear if clearing_any else None
    cleared_cells = lam_pos = None
    if clearing_any:
        lam_pos = engine.cleared_growth[cells]
        cleared_cells = np.zeros((sets, 1, n))
        cleared_cells[np.arange(sets)[:, None], 0, cells] = is_clear
    # [P1 Eq. (eq:freal_timed)] fungi = sum over cycles of (foliage the cycle put on) x its chance; composted = all foliage - fungi
    track = hats is not None or chances is not None or clearing_any

    q = np.ones((sets, 1, n))
    p = None if light else np.ones((sets, 1, m, n))  # p[:, :, k, x]: block x and dispenser k's block both empty
    bm = np.zeros((sets, 1))
    box = {"fungi": None, "total": None, "roots": None, "waiting": None, "state": None, "jams": None, "qs": None, "q": q, "p": p}

    def cycle_ends(cycle):
        q, p = box["q"], box["p"]
        put_on = box["qs"] - q  # the foliage this cycle put on, before any hats act
        total = put_on.sum(axis=2)
        chance = CRMS_FUNG_CHANCE if chances is None else chances[cycle]
        if clearing_any:  # a cleared block's foliage grows into fungi with its own chance
            on_cleared = _at(put_on, cells) * is_clear[:, None, :]
            fungi_c = chance * (total - on_cleared.sum(axis=2)) + (on_cleared * lam_pos[:, None, :]).sum(axis=2)
        else:
            fungi_c = chance * total
        box["fungi"] = fungi_c if box["fungi"] is None else box["fungi"] + fungi_c
        box["total"] = total if box["total"] is None else box["total"] + total
        if cycle < cycles - 1:
            if hats is not None:
                add = CRMS_ROOTS_CHANCE * put_on
                box["roots"] = add if box["roots"] is None else box["roots"] + add
                keep = CRMS_FUNG_CHANCE * put_on if cleared_cells is None else CRMS_FUNG_CHANCE * put_on * (1.0 - cleared_cells)
                box["waiting"] = keep if box["waiting"] is None else box["waiting"] + keep
            if clearing_any:  # (cycles >= 2 here) [P1 §9, Prop. 6 (prop:clear_kw)] clear between cycles only, one at a time in firing order
                if box["state"] is None:
                    rows_n = q.shape[1]
                    box["state"] = [np.ones((sets, rows_n, m)), np.zeros((sets, rows_n, m)),
                                    np.zeros((sets, rows_n, n)) if hats is not None else None]
                    if p is not None:
                        box["jams"] = _new_jams(np, q, m)
                if p is not None:
                    _limit_jams(np, cells, q, p, box["jams"], box["state"][0])
                for fires, _remain, _others in later:
                    q = _clear_slot(np, engine.cleared_growth, cells, q, p, box["state"], box["jams"], fires, is_clear[:, fires])
            if hats is not None:
                q, box["roots"], box["waiting"] = _between_cycles(
                    hats, engine, cells, q, p, box["roots"], box["waiting"], box["state"], cleared_cells, box["jams"])
        box["q"] = q
        box["qs"] = q

    # in the last cycle only the dispensers yet to fire still need their pair rows
    for parent, fires, remain, others in levels:
        last = cycles == 1
        q, p, used = _fire(engine, cells, q[:, parent], p, parent, fires, remain if last else others, not last)
        bm = bm[:, parent] + used
    box["q"], box["p"], box["qs"] = q, p, np.ones_like(q)
    if track:
        cycle_ends(0)
    alive = None
    rows_all = q.shape[1]
    for cycle in range(1, cycles):
        last = cycle == cycles - 1
        if last and floor is not None and track:
            base = CRMS_FUNG_CHANCE if chances is None else chances[cycle]
            weight = np.full((sets, 1, n), base)
            if clearing_any:  # a cleared block's foliage is worth its own lambda
                weight[np.arange(sets)[:, None], 0, cells] = np.where(is_clear, lam_pos, base)
            bound = _last_cycle_bound(engine, cells, box["q"], box["p"], box["fungi"], weight)
            # 1e-9 under the floor: the bound is a float sum, and a row that ties the floor must be scored
            alive = (bound >= floor - 1e-9).any(axis=0)
            if not alive.any():
                none = np.zeros((sets, rows_all))
                return np.full((sets, rows_all), -np.inf), none, none.copy()
            if not alive.all():
                keep = np.flatnonzero(alive)
                box["q"] = box["q"][:, keep]
                box["qs"] = box["qs"][:, keep]
                if box["p"] is not None:
                    box["p"] = box["p"][:, keep]
                box["fungi"], box["total"], bm = box["fungi"][:, keep], box["total"][:, keep], bm[:, keep]
                later = [(f[keep], r[keep], o[keep]) for f, r, o in later]
            else:
                alive = None
        for fires, remain, others in later:
            q0, jams = box["q"], None if last else box["jams"]
            own = box["p"][:, np.arange(len(fires)), fires] if jams is not None else None  # a copy, as _fire changes p
            q, p1, used = _fire(engine, cells, q0, box["p"], None, fires, remain if last else others, not last)
            if jams is not None:
                _fire_jams(np, engine.s_cell, cells, q0, q, own, jams, box["state"][0], fires)
            box["q"] = q
            if p1 is not None:
                box["p"] = p1
            bm = bm + used
        if track:
            cycle_ends(cycle)
    if not track:  # [P1 Eq. 13 (eq:final)]
        total = (1.0 - box["q"]).sum(axis=2)
        fungi = total * CRMS_FUNG_CHANCE
    else:
        fungi, total = box["fungi"], box["total"]
    compost = total - fungi
    if alive is not None:  # the rows left out: -inf, nothing else
        full = [np.full((sets, rows_all), -np.inf), np.zeros((sets, rows_all)), np.zeros((sets, rows_all))]
        for out, part in zip(full, (fungi, bm, compost)):
            out[:, alive] = part
        return tuple(full)
    return fungi, bm, compost
