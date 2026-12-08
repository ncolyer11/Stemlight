"""Score every firing order of one set of dispenser positions in one go.

Same maths as the engines' ``eval_order``, but each numpy operation covers all the orders at once,
and orders that start the same way share that work. Far quicker than scoring them one by one.
"""
from typing import Optional, Sequence, Tuple

import numpy as np

# beyond this the arrays stop fitting in the CPU cache and use a lot of memory
MAX_BATCH_DISPENSERS = 7


def score_all_orders(
    engine,
    cells: Sequence[int],
    cycles: int,
    cleared_cells: Tuple[int, ...] = (),
    first_choices: Optional[Sequence[int]] = None,
    beat: float = 0.0,
) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Return (orders, fungi, raw_bm): ``orders[i]`` are the cells in the order they fire.

    ``first_choices`` limits which positions in ``cells`` may fire first. With one cycle, orders that
    can no longer reach ``beat`` fungi are dropped part way through.
    """
    cells = np.asarray(cells, dtype=np.intp)
    m, n = len(cells), engine.n
    pairs = engine.has_pair_state
    one_cycle = cycles == 1

    q = np.ones((1, n))
    p = np.ones((1, m, n)) if pairs else None  # p[:, k, x]: block x and dispenser k's own block both empty
    bm = np.zeros(1)
    order = np.zeros((1, 0), dtype=np.intp)  # positions in `cells`, in firing order so far
    fired = np.zeros((1, m), dtype=bool)
    # what's left empty if every dispenser still to fire got to: no order can do better than this
    misses = 1.0 - engine.s_cell[cells]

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
            new_bm = bm[rows] + q0[:, td]
            p0 = p[rows] if pairs else None
            # the pair rows still needed afterwards: with one cycle, only those yet to fire
            if not pairs or last_firing:
                others = None
            elif one_cycle:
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
            keep = (1.0 - q * left).sum(axis=1) / 9.0 >= beat - 1e-9
            if not keep.all():
                q, bm, order, fired = q[keep], bm[keep], order[keep], fired[keep]
                p = p[keep] if pairs else None
                if not keep.any():
                    break

    cleared = np.asarray(cleared_cells, dtype=np.intp)
    for _ in range(1, cycles):
        if cleared.size:
            q[:, cleared] = 1.0
            if pairs:
                for k in range(m):
                    if cells[k] in cleared_cells:
                        p[:, k] = q
                p[:, :, cleared] = q[:, cells][:, :, None]
        for h in range(m):
            for k in range(m):
                rows = np.flatnonzero(order[:, h] == k)
                if not rows.size:
                    continue
                td = int(cells[k])
                bm[rows] += q[rows, td]
                others = np.broadcast_to(np.delete(np.arange(m), k), (rows.size, m - 1)) if pairs else None
                q1, p1 = _step(engine, cells, td, k, q[rows], p[rows] if pairs else None, others)
                q[rows] = q1
                if pairs:
                    p[rows] = p1

    if len(order) and order.shape[1] < m:  # everything was dropped part way
        order = np.zeros((0, m), dtype=np.intp)
        q, bm = q[:0], bm[:0]
    return cells[order], (1.0 - q).sum(axis=1) / 9.0, bm


def _step(engine, cells, td, k, q0, p0, others):
    """Fire the dispenser at cell ``td`` (position ``k``) in every state. Returns the new (q, p)."""
    if p0 is None and not engine.has_pair_state:  # Light
        at_td = q0[:, td]
        q1 = q0 * (1.0 - engine.s_cell[td] * at_td[:, None])
        q1[:, td] = at_td * engine.one_m_sdiag
        return q1, None

    own = p0[:, k]
    q1 = q0 - engine.s_cell[td] * own
    if others is None:
        return q1, None
    p1 = p0.copy()
    p1[:, k] = engine.m9_self[td] * own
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
    denom = qx * (qte * qtd)
    positive = denom > 1e-15
    raw = np.where(positive, (qxe * qxd * qed) / np.where(positive, denom, 1.0), 0.0)
    low = np.maximum(
        0.0, np.maximum(qxe + qxd - qx, np.maximum(qxe + qed - qte, qxd + qed - qtd))
    )
    kappa = np.clip(raw, low, np.minimum(qxe, np.minimum(qxd, qed)))
    new = qxe - engine.alpha_all[td][te] * kappa
    new[:, :, td] = engine.m9_pair_scalar[td, te] * qed[:, :, 0]
    column = np.arange(te.shape[1])[None, :]
    new[row, column, te] = q1[row, te]
    p1[row, others] = new
    return q1, p1
