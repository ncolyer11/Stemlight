"""Score every firing order of one set of dispenser positions in one go.

Same maths as the engines' ``eval_order``, but each numpy operation covers all the orders at once,
and orders that start the same way share that work. Far quicker than scoring them one by one.
"""
from typing import Optional, Sequence, Tuple

import numpy as np

from src.model import native

# beyond this the arrays stop fitting in the CPU cache and use a lot of memory
MAX_BATCH_DISPENSERS = 7


def kirkwood_triple(qx, qy, qz, qxy, qxz, qyz, xp=np):
    """[P1 Eq. 12 (eq:kirk), P2 Eq. 5 (eq:kappa)] Chance of three events at once from their singles and pairs: Kirkwood's
    ratio clipped to its Frechet range (its floor when the denominator is about 0). ``xp`` is NumPy or CuPy."""
    denom = qx * (qy * qz)
    positive = denom > 1e-15
    raw = xp.where(positive, (qxy * qxz * qyz) / xp.where(positive, denom, 1.0), 0.0)
    low = xp.maximum(0.0, xp.maximum(qxy + qxz - qx, xp.maximum(qxy + qyz - qy, qxz + qyz - qz)))
    return xp.minimum(xp.maximum(raw, low), xp.minimum(qxy, xp.minimum(qxz, qyz)))


class Unjammed:
    """What clearing needs to know about jams, for the Pairs + Kirkwood state of one or more firing orders.

    ``u[:, d, x]`` is the chance block x is empty and dispenser d isn't jammed, and ``both[:, d, e]`` that neither d nor
    e is. A jammed dispenser stops firing, so the blocks around it stay emptier: taking the two as independent
    (P1 Eq. 27, eq:jam_pair) overcounts what an edge cleared dispenser makes, more every cycle. With these rows
    clearing itself is exact, and only a firing needs Kirkwood's triple. Rows of uncleared dispensers aren't used."""

    def __init__(self, q, m):
        self.u = np.repeat(q[:, None, :], m, axis=1)  # nothing is jammed before the first clear
        self.both = np.ones((len(q), m, m))

    def fire(self, rows, d, cells, q0, q1, own, s, a):
        """Dispenser ``d`` fires in these rows: ``q0`` and ``q1`` are the empty chances before and after, ``own`` its
        pair row before, ``s`` the chance it covers each block and ``a`` the chances of not being jammed."""
        td = int(cells[d])
        u = self.u[rows]
        qed = u[:, :, td][:, :, None]
        kappa = kirkwood_triple(q0[:, None, :], a[:, :, None], q0[:, td][:, None, None], u, own[:, None, :], qed)
        new = u - s * kappa
        new[:, :, td] = u[:, :, td] * (1.0 - s[td])
        new[:, d] = u[:, d] - s * own  # exact: it only fires when it isn't jammed
        k = np.arange(len(cells))
        new[:, k, cells] = q1[:, cells]  # an empty block's dispenser isn't jammed
        self.u[rows] = new

    def limit(self, q, p, cells, a):
        """Before clearing, keep both within what's possible, and no higher than if jams and empty blocks were independent.
        Branch-and-Bound's boxes (P2 Eq. 15, eq:jam_pair_clear) rely on these limits."""
        a_d = a[:, :, None]
        self.u = np.minimum(np.maximum(self.u, np.maximum(p, q[:, None, :] + a_d - 1.0)), np.maximum(p, a_d * q[:, None, :]))
        pair, a_e = p[:, :, cells], a[:, None, :]
        self.both = np.minimum(np.maximum(self.both, np.maximum(pair, a_d + a_e - 1.0)), np.maximum(pair, a_d * a_e))


def clear_pairs(q, p, jams, d, cells, a, lam):
    """Clear dispenser ``d``'s block after a cycle, for the Pairs + Kirkwood state of one or more firing orders.

    ``q`` is (orders, blocks), ``p`` (orders, dispensers, blocks), ``a`` (orders, dispensers) the chance each isn't
    jammed and ``jams`` the ``Unjammed`` rows (after ``limit``), all changed in place. ``cells`` are the dispensers'
    blocks and ``lam`` the chance what grew on this one was grown into a stem, which jams it. Returns the chance
    something was on the block. The order dispensers are cleared in makes no difference."""
    td = int(cells[d])
    # [P1 §10.3, Eq. 26 (eq:jam_marginal)] occupancy a_d - Q(t_d); a'_d = Q'(t_d) = (1 - lambda_d) a_d + lambda_d Q(t_d)
    occupied = np.maximum(0.0, a[:, d] - q[:, td])
    new_a = q[:, td] + (1.0 - lam) * occupied
    # afterwards the block is empty just when it isn't jammed: it was clear already, or it wasn't and no stem grew
    row = p[:, d] + (1.0 - lam) * (jams.u[:, d] - p[:, d])
    row[:, td] = new_a
    both = jams.u[:, :, td] + (1.0 - lam) * (jams.both[:, d] - jams.u[:, :, td])
    q[:, td] = new_a
    a[:, d] = new_a
    p[:, :, td] = row[:, cells]
    p[:, d] = row
    jams.u[:, :, td] = both
    jams.u[:, d] = row
    jams.both[:, d] = both
    jams.both[:, :, d] = both
    return occupied


def score_all_orders(
    engine,
    cells: Sequence[int],
    cycles: int,
    cleared_cells: Tuple[int, ...] = (),
    first_choices: Optional[Sequence[int]] = None,
    beat: float = 0.0,
    return_compost: bool = False,
) -> tuple:
    """Return (orders, fungi, raw_bm): ``orders[i]`` are the cells in the order they fire.

    ``first_choices`` limits which positions in ``cells`` may fire first. With one cycle, orders that
    can no longer reach ``beat`` fungi are dropped part way through (not with ``cleared_cells``).
    With ``return_compost`` there is a fourth array: the foliage left over for composting.
    """
    cells = np.asarray(cells, dtype=np.intp)
    m, n = len(cells), engine.n
    pairs = engine.has_pair_state
    one_cycle = cycles == 1

    if native.available() and m <= native.MAX_DISPENSERS:
        # the optional C99 kernel scores every order (``beat`` only lets the NumPy code skip some), same numbers
        clear = np.array([[int(c) in set(map(int, cleared_cells)) for c in cells]])
        fungi, bm, compost, final = native.score_sets_y1(engine, cells[None], cycles, clear, first_choices=first_choices)
        # the rows in the order this function has always returned them: by the dispenser fired last, then the one before..., the
        # first by its place in ``first_choices``
        keys = final.T.copy()
        if first_choices is not None:
            place = {int(k): i for i, k in enumerate(first_choices)}
            keys[0] = [place[int(k)] for k in final[:, 0]]
        perm = np.lexsort(keys)
        final, fungi, bm, compost = final[perm], fungi[0][perm], bm[0][perm], compost[0][perm]
        return (cells[final], fungi, bm, compost) if return_compost else (cells[final], fungi, bm)

    q = np.ones((1, n))
    p = np.ones((1, m, n)) if pairs else None  # p[:, k, x]: block x and dispenser k's own block both empty
    bm = np.zeros(1)
    order = np.zeros((1, 0), dtype=np.intp)  # positions in `cells`, in firing order so far
    fired = np.zeros((1, m), dtype=bool)
    # what's left empty if every dispenser still to fire got to: no order can do better than this
    # [P2 Prop. 11.1 (prop:exact_bounds)(1)] U_ind on the prefix state, sound as Q' >= (1 - s_d) Q [P2 Prop. B.1 (lem:inv)]
    misses = 1.0 - engine.s_cell[cells]

    if cleared_cells:
        beat = 0.0
    for h in range(m):
        last_firing = one_cycle and h == m - 1
        parts = []
        for k in (first_choices if h == 0 and first_choices is not None else range(m)):
            rows = np.flatnonzero(~fired[:, k])
            if not rows.size:
                continue
            td = int(cells[k])
            q0 = q[rows]
            now_fired = fired[rows]  # a copy, as rows is an index array
            now_fired[:, k] = True
            new_bm = bm[rows] + q0[:, td]  # [P1 Eq. 13 (eq:final)] B_raw += Q(t_d)
            p0 = p[rows] if pairs else None
            # the pair rows still needed afterwards: with one cycle, only those yet to fire
            if not pairs or last_firing:
                others = None
            elif one_cycle and not cleared_cells:
                others = np.nonzero(~now_fired)[1].reshape(rows.size, m - h - 1)
            else:
                others = np.broadcast_to(np.delete(np.arange(m), k), (rows.size, m - 1))
            q1, p1 = _step(engine, cells, td, k, q0, p0, others)
            parts.append((q1, p1, new_bm, np.column_stack((order[rows], np.full(rows.size, k))), now_fired))

        q = np.concatenate([part[0] for part in parts])
        p = np.concatenate([part[1] for part in parts]) if pairs and not last_firing else None
        bm = np.concatenate([part[2] for part in parts])
        order = np.concatenate([part[3] for part in parts])
        fired = np.concatenate([part[4] for part in parts])

        if one_cycle and beat > 0.0 and 0 < h < m - 2:
            left = np.where(fired[:, :, None], 1.0, misses[None]).prod(axis=1)
            keep = (1.0 - q * left).sum(axis=1) / 9.0 >= beat - 1e-9  # [Heuristic — non-paper] float slack, keeps more
            if not keep.all():
                q, bm, order, fired = q[keep], bm[keep], order[keep], fired[keep]
                p = p[keep] if pairs else None
                if not keep.any():
                    break

    # the positions in `cells` that are cleared, and for each: not jammed, and what has been on its block
    clearing = [k for k in range(m) if cells[k] in cleared_cells]
    lam = engine.cleared_growth
    a = np.ones((len(q), m))
    items = np.zeros((len(q), m))
    jams = Unjammed(q, m) if clearing and pairs and cycles >= 2 else None
    for cycle in range(1, cycles):
        # [P1 §9, Prop. 6 (prop:clear_kw); §10.3 (subsec:stem_jam)] clear between cycles only
        if jams is not None:
            jams.limit(q, p, cells, a)
        for k in clearing:
            td = int(cells[k])
            if pairs:
                items[:, k] += clear_pairs(q, p, jams, k, cells, a, lam[td])
            else:
                occupied = np.maximum(0.0, a[:, k] - q[:, td])
                q[:, td] = a[:, k] = q[:, td] + (1.0 - lam[td]) * occupied
                items[:, k] += occupied
        for h in range(m):
            for k in range(m):
                rows = np.flatnonzero(order[:, h] == k)
                if not rows.size:
                    continue
                td = int(cells[k])
                bm[rows] += q[rows, td]
                if not pairs:
                    others = None
                elif cycle == cycles - 1:
                    # last cycle: only the pair rows of the dispensers still to fire are read again, so only those are kept up to date
                    done = np.zeros((rows.size, m), dtype=bool)
                    done[np.arange(rows.size)[:, None], order[rows, :h + 1]] = True
                    others = np.nonzero(~done)[1].reshape(rows.size, m - h - 1) if h < m - 1 else None
                else:
                    others = np.broadcast_to(np.delete(np.arange(m), k), (rows.size, m - 1))
                q0, p0 = q[rows], p[rows] if pairs else None
                own = p0[:, k].copy() if jams is not None else None
                q1, p1 = _step(engine, cells, td, k, q0, p0, others)
                if jams is not None and cycle < cycles - 1:
                    jams.fire(rows, k, cells, q0, q1, own, engine.s_cell[td], a[rows])
                q[rows] = q1
                if p1 is not None:
                    p[rows] = p1

    if len(order) and order.shape[1] < m:  # everything was dropped part way
        order = np.zeros((0, m), dtype=np.intp)
        q, bm, a, items = q[:0], bm[:0], a[:0], items[:0]
    # [P1 Eq. 13 (eq:final), Eq. 24 (eq:freal)] F; on cleared targets G_tot [P1 Eq. 21 (eq:conservation)] times lambda
    # [P1 Eq. 22 (eq:compost)] theta = 1: compost = G_tot - F_real
    occupancy = 1.0 - q
    fungi = occupancy.sum(axis=1) / 9.0
    total = occupancy.sum(axis=1)
    if clearing:
        at = cells[clearing]
        items = items[:, clearing] + np.maximum(0.0, a[:, clearing] - q[:, at])
        total = total - occupancy[:, at].sum(axis=1) + items.sum(axis=1)
        fungi = fungi - occupancy[:, at].sum(axis=1) / 9.0 + items @ lam[at]
    if return_compost:
        return cells[order], fungi, bm, total - fungi
    return cells[order], fungi, bm


def _step(engine, cells, td, k, q0, p0, others):
    """Fire the dispenser at cell ``td`` (position ``k``) in every state. Returns the new (q, p)."""
    if p0 is None and not engine.has_pair_state:  # Light
        # [P1 Eq. 2 (eq:stem)] Q'(x) = Q(x)(1 - s_d(x) Q(t_d)); the target Q'(t_d) = (1 - s_0) Q(t_d)
        at_td = q0[:, td]
        q1 = q0 * (1.0 - engine.s_cell[td] * at_td[:, None])
        q1[:, td] = at_td * engine.one_m_sdiag
        return q1, None

    own = p0[:, k]
    q1 = q0 - engine.s_cell[td] * own  # [P1 Eq. 8 (eq:c1), P2 Eq. 1 (eq:kirk_Q)]
    if others is None:
        return q1, None
    p1 = p0.copy()
    p1[:, k] = engine.m9_self[td] * own  # [P1 Eq. 9 (eq:c2), P2 Eq. 2 (eq:kirk_Pd)]
    p1[:, k, td] = q1[:, td]
    if others.shape[1] == 0:
        return q1, p1

    row = np.arange(len(q0))[:, None]
    te = cells[others]
    qxe = p0[row, others]
    qxd = own[:, None, :]
    qed = qxe[:, :, td][:, :, None]
    qte = q0[row, te][:, :, None]
    qtd = q0[:, td][:, None, None]
    qx = q0[:, None, :]

    # Kirkwood's estimate of all three being empty, held within what the pairs allow
    # [P1 Eq. 12 (eq:kirk), P2 Eq. 5 (eq:kappa), Prop. D.1(2) (prop:compact_engine)] 0/0 guard drops kappa to its floor
    denom = qx * (qte * qtd)
    positive = denom > 1e-15
    raw = np.where(positive, (qxe * qxd * qed) / np.where(positive, denom, 1.0), 0.0)
    low = np.maximum(
        0.0, np.maximum(qxe + qxd - qx, np.maximum(qxe + qed - qte, qxd + qed - qtd))
    )
    kappa = np.clip(raw, low, np.minimum(qxe, np.minimum(qxd, qed)))
    new = qxe - engine.alpha_all[td][te] * kappa  # [P1 Eq. 11 (eq:c4), P2 Eq. 4 (eq:kirk_Pe)]
    new[:, :, td] = engine.m9_pair_scalar[td, te] * qed[:, :, 0]  # [P1 Eq. 10 (eq:c3), P2 Eq. 3 (eq:kirk_Petd)]
    column = np.arange(te.shape[1])[None, :]
    new[row, column, te] = q1[row, te]
    p1[row, others] = new
    return q1, p1
