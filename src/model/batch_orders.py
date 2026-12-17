"""Score every firing order of one set of dispenser positions in one go.

Same maths as the engines' ``eval_order``, but each numpy operation covers all the orders at once,
and orders that start the same way share that work. Far quicker than scoring them one by one.
"""
from typing import Optional, Sequence, Tuple

import numpy as np

from src.model import native

# beyond this the arrays stop fitting in the CPU cache and use a lot of memory
MAX_BATCH_DISPENSERS = 7


def clear_pairs(q, p, d, td, others, te, a, lam):
    """Clear block ``td`` after a cycle, for the Pairs + Kirkwood state of one or more firing orders.

    ``q`` is (orders, blocks) and ``p`` (orders, dispensers, blocks), both changed in place. ``d`` is the
    cleared dispenser's row of ``p``, ``others`` the other rows and ``te`` their dispensers' blocks.
    ``a`` is the chance it isn't jammed and ``lam`` the chance what grew on it was grown into a stem,
    which jams it. Returns (chance something was on the block, the new ``a``).
    """
    own = p[:, d]
    # [P1 §10.3, Eq. 26 (eq:jam_marginal)] occupancy a_d - Q(t_d); a'_d = Q'(t_d) = (1 - lambda_d) a_d + lambda_d Q(t_d)
    occupied = np.maximum(0.0, a - q[:, td])
    new_a = q[:, td] + (1.0 - lam) * occupied
    # [P1 §10.3, Eq. 27 (eq:jam_pair)] P'_d(x) = clip(P + (1 - lambda)(clip(a Q(x), P, Q(x)) - P), 0, min(Q(x), a'_d)),
    # the first case of [P2 Prop. 10.2, Eq. 15 (eq:jam_pair_clear)] with P1's clips; lambda = 0 is [P1 Eq. 19 (eq:clear_kw)]
    # block x empty and the dispenser not jammed, only known exactly before any jamming
    unjammed = np.minimum(np.maximum(a[:, None] * q, own), q)
    row = np.maximum(0.0, np.minimum(own + (1.0 - lam) * (unjammed - own),
                                     np.minimum(q, new_a[:, None])))
    row[:, td] = new_a
    q[:, td] = new_a
    p[:, d] = row
    if len(others):
        p[:, others, td] = row[:, te]
    return occupied, new_a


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
    for cycle in range(1, cycles):
        # [P1 §9, Prop. 6 (prop:clear_kw); §10.3 (subsec:stem_jam)] clear between cycles only
        # [P2 Prop. 10.2 (prop:jam_box)] applied one at a time, in firing order; on reachable states this equals its simultaneous clear (measured: order changes nothing)
        # one at a time in firing order, as each changes what the next one sees
        for h in range(m if clearing else 0):
            for k in clearing:
                rows = np.flatnonzero(order[:, h] == k)
                if not rows.size:
                    continue
                td = int(cells[k])
                if pairs:
                    q_rows, p_rows = q[rows], p[rows]
                    others = np.delete(np.arange(m), k)
                    occupied, new_a = clear_pairs(q_rows, p_rows, k, td, others, cells[others],
                                                  a[rows, k], lam[td])
                    q[rows], p[rows] = q_rows, p_rows
                else:
                    occupied = np.maximum(0.0, a[rows, k] - q[rows, td])
                    new_a = q[rows, td] + (1.0 - lam[td]) * occupied
                    q[rows, td] = new_a
                a[rows, k] = new_a
                items[rows, k] += occupied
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
                q1, p1 = _step(engine, cells, td, k, q[rows], p[rows] if pairs else None, others)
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
