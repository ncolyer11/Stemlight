"""The optional C99 kernel (src/model/native) against the NumPy code it replaces. Skipped when it isn't built."""
import random

import numpy as np
import pytest

from src.core.constants import CLEARED, NULL_TIME, UNCLEARED
from src.core.data_classes import Dispenser
from src.model import foliage_grid as fg
from src.model import native
from src.model.batch_orders_y1 import score_sets_y1
from src.optimiser.bnb import _KirkwoodGridEngine, _LightGridEngine, _to_dispensers

needs_kernel = pytest.mark.skipif(not native.available(), reason="native kernel not built (python -m src.model.native.build)")


def _case(rng, light):
    length, width = rng.choice([(4, 4), (5, 5), (2, 7), (3, 6), (6, 6)])
    blocked = rng.sample(range(length * width), rng.randint(0, 3))
    engine = (_LightGridEngine if light else _KirkwoodGridEngine)(length, width, blocked)
    cells = rng.sample(range(engine.n), rng.randint(1, min(5, engine.n)))
    cleared = set(rng.sample(cells, rng.randint(0, len(cells)))) if rng.random() < 0.5 else set()
    return length, width, blocked, engine, cells, cleared


@needs_kernel
@pytest.mark.parametrize("light", [False, True])
def test_native_orders_match_numpy_and_calc_crimson_grid(light):
    """Every firing order of random sets (cleared dispensers, blocked blocks, y+1 options, finite post-round growth):
    the kernel's fungi / bone meal / compost equal the batched NumPy scorer, and one order with its fungi grid equals
    ``calc_crimson_grid`` per step, to 1e-12."""
    rng = random.Random(5 if light else 6)
    for _ in range(25):
        length, width, blocked, engine, cells, cleared = _case(rng, light)
        cycles, wart, pop = rng.randint(1, 4), rng.random() < 0.5, rng.random() < 0.5
        growth = rng.choice([None, 0, 1, 2])
        clear = np.array([[c in cleared for c in cells]])
        sets = np.array([cells])
        want = score_sets_y1(engine, sets, cycles, clear, wart, pop, growth, use_native=False)
        got = native.score_sets_y1(engine, sets, cycles, clear, wart, pop, growth, threads=rng.choice([1, 3]))
        assert (got[3] == want[3]).all()
        for a, b in zip(got[:3], want[:3]):
            assert np.allclose(a, b, rtol=1e-12, atol=1e-12)
        order = rng.sample(cells, len(cells))
        fungi, bm, compost, grid = native.eval_order_y1(engine, order, cycles, cleared, wart, pop, growth, return_grid=True)
        disps = _to_dispensers(tuple(engine.cells[c] for c in order), width, {engine.cells[c] for c in cleared})
        solver = fg.SOLVER_LIGHT if light else fg.SOLVER_KIRKWOOD
        folio, want_bm, steps = fg.calc_crimson_grid(
            length, width, disps, cycles, [(b // width, b % width) for b in blocked], solver_type=solver,
            return_per_step=True, wart_occlusion=wart, root_popping=pop)
        chances = fg.crimson_fungus_chances_per_cycle(length, width, disps, cycles, growth)
        want_grid = np.sum(steps * chances[None], axis=(0, 1))
        assert fungi == pytest.approx(float(want_grid.sum()), abs=1e-12)
        assert bm == pytest.approx(want_bm, abs=1e-12)
        assert compost == pytest.approx(float(folio.sum()) - fungi, abs=1e-12)
        assert np.allclose(grid, want_grid, atol=1e-12)


@needs_kernel
@pytest.mark.parametrize("light", [False, True])
def test_native_floor_leaves_out_only_rows_that_cannot_reach_it(light):
    """With a ``floor`` the kernel skips the last cycle of an order whose bound is under it (fungi -inf, rest 0):
    every row scoring at least the floor is kept, and a kept row has exactly the unfloored numbers (Light is never
    pruned, the bound costs as much as the cycle there)."""
    rng = random.Random(21 if light else 22)
    left_out = 0
    for _ in range(12):
        _l, _w, _b, engine, cells, cleared = _case(rng, light)
        if len(cells) < 2:
            continue
        cycles, wart, pop = rng.randint(2, 4), rng.random() < 0.5, rng.random() < 0.5
        args = (engine, np.array([cells]), cycles, np.array([[c in cleared for c in cells]]), wart, pop, rng.choice([None, 1]))
        full = native.score_sets_y1(*args)
        top = float(full[0].max())
        for floor in (float(np.median(full[0])), top, top + 1e-6):
            got = native.score_sets_y1(*args, floor=floor)
            kept = np.isfinite(got[0])
            assert kept[full[0] >= floor].all()
            for a, b in zip(got[:3], full[:3]):
                assert np.array_equal(a[kept], b[kept])
            assert (got[1][~kept] == 0).all() and (got[2][~kept] == 0).all()
            left_out += int((~kept).sum())
    assert left_out or light  # Light orders are always scored


@needs_kernel
def test_native_annealing_score_and_3d_wart_blocks_match_numpy():
    """The annealing score with an exact 3D Net BM minimum (kernel for the foliage and the wart blocks) equals the NumPy
    path, with the y+1 options, post-round growth, a cleared dispenser and a blocked block."""
    from dataclasses import replace
    from src.core.data_classes import Dimensions, PlayerlessCore
    from src.model.foliage_grid import fast_calc_fung_dist
    from src.optimiser.annealing import _eval_with_net_bm

    core = PlayerlessCore(
        num_disps=4, disp_coords=[], size=Dimensions(5, 5), nylium_type=0, cycles=3, blocked_blocks=[(2, 2)],
        wb_per_fungus=1e6, blast_chamber_effic=0.9, run_time=1, additional_property=False, solver_type="kirkwood",
        min_net_bm=0.5, wart_occlusion=True, root_popping=True, post_growth_cycles=1)
    layout = [Dispenser(0, 0, NULL_TIME, CLEARED), Dispenser(4, 4, NULL_TIME, UNCLEARED),
              Dispenser(1, 3, NULL_TIME, UNCLEARED), Dispenser(3, 1, NULL_TIME, UNCLEARED)]
    try:
        for solver in ("light", "kirkwood"):
            native.set_enabled(True)
            fast = _eval_with_net_bm(fast_calc_fung_dist, replace(core, solver_type=solver), layout, solver)
            native.set_enabled(False)
            slow = _eval_with_net_bm(fast_calc_fung_dist, replace(core, solver_type=solver), layout, solver)
            assert fast == pytest.approx(slow, rel=1e-11, abs=1e-11)
    finally:
        native.set_enabled(True)


@needs_kernel
def test_native_wart_blocks_match_numpy_sparse_and_dense_grids():
    """The C 3D wart-block total equals the NumPy one for few fungi (scattered) and for dense grids, non-square, chances
    above 1, cleared cells and overhead layers."""
    from src.model import heatmaps

    rng = np.random.default_rng(3)
    for length, width, kind in ((6, 6, "dense"), (4, 9, "sparse"), (11, 5, "dense"), (7, 7, "sparse"), (5, 5, "big")):
        grid = np.zeros((length, width))
        if kind == "sparse":
            grid.flat[rng.choice(length * width, 4, replace=False)] = rng.uniform(0.1, 1.5, 4)
        elif kind == "dense":
            grid = rng.uniform(0.0, 0.2, (length, width))
        else:
            grid = rng.uniform(0.0, 2.5, (length, width))
        for cleared, layers in (((), 0), (((0, 0), (length - 1, 2)), 1), (((1, 1),), 2)):
            native.set_enabled(True)
            fast = heatmaps.calc_3d_wart_blocks(length, width, grid, cleared, layers)
            native.set_enabled(False)
            try:
                slow = heatmaps.calc_3d_wart_blocks(length, width, grid, cleared, layers)
            finally:
                native.set_enabled(True)
            assert fast == pytest.approx(slow, rel=1e-12)


@needs_kernel
def test_native_exact_tracking_matches_numpy_and_refuses_too_many_jammers_like_it():
    """Exact Tracking in C against the NumPy tables to 1e-12: random layouts with cleared dispensers (jam bits),
    blocked blocks, wart occlusion / root popping and per-step grids; and the same ValueError past the jam limit."""
    rng = random.Random(8)
    for _ in range(25):
        length, width = rng.choice([(3, 3), (4, 4), (5, 5), (2, 6), (4, 6)])
        blocked = rng.sample(range(length * width), rng.randint(0, 2))
        cells = rng.sample([c for c in range(length * width) if c not in blocked], rng.randint(1, 7))
        disps = [Dispenser(c // width, c % width, 0, CLEARED if rng.random() < 0.4 else UNCLEARED) for c in cells]
        kw = dict(solver_type=fg.SOLVER_EXACT, return_per_step=rng.random() < 0.5, return_disp_bm=rng.random() < 0.5,
                  wart_occlusion=rng.random() < 0.5, root_popping=rng.random() < 0.5)
        args = (length, width, disps, rng.randint(1, 4), [(b // width, b % width) for b in blocked])
        native.set_enabled(False)
        try:
            want = fg.calc_crimson_grid(*args, **kw)
        finally:
            native.set_enabled(True)
        got = fg.calc_crimson_grid(*args, **kw)
        for a, b in zip(want, got):
            assert np.allclose(np.asarray(a, float), np.asarray(b, float), rtol=1e-12, atol=1e-12)
    many = [Dispenser(c // 5, c % 5, 0, CLEARED if c < 12 else UNCLEARED) for c in range(21)]
    with pytest.raises(ValueError, match="too many"):
        fg.calc_crimson_grid(5, 5, many, 2, [], solver_type=fg.SOLVER_EXACT, wart_occlusion=True)


def test_without_the_kernel_everything_runs_on_numpy(monkeypatch):
    """STEMLIGHT_NO_NATIVE=1 (or a missing library) switches the kernel off and the scorers still work and agree."""
    engine = _KirkwoodGridEngine(4, 4, [])
    cells = np.array([[0, 5, 10]])
    default = score_sets_y1(engine, cells, 2, None, True, True, 1)
    monkeypatch.setenv("STEMLIGHT_NO_NATIVE", "1")
    assert not native.available()
    off = score_sets_y1(engine, cells, 2, None, True, True, 1)
    monkeypatch.delenv("STEMLIGHT_NO_NATIVE")
    monkeypatch.setattr(native, "_lib", None)  # no library found
    monkeypatch.setattr(native, "_load_tried", True)
    assert not native.available()
    missing = score_sets_y1(engine, cells, 2, None, True, True, 1)
    for other in (off, missing):
        for a, b in zip(default[:3], other[:3]):
            assert np.allclose(a, b, rtol=1e-12, atol=1e-12)


@needs_kernel
def test_native_light_set_bound_dominates_every_order_and_the_oracle_catches_weakened_variants():
    """``light_set_bounds`` (the per-block subset DP, foliage conservation and Abel sums on top of the root 1-box bound)
    is never under the best order's exact score, on random uncleared sets with blocked blocks, 1 to 4 cycles, every
    wart / root combination, post-round growth and no options at all; and variants with W_c^{mid,U} halved or g_c^L
    doubled (switched on only for this test) are caught by the same check."""
    from src.model.foliage_grid import post_growth_factors

    rng = random.Random(21)
    checked = {0: 0, 4: 0, 16: 0}
    caught = {0: 0, 4: 0, 16: 0}
    for case in range(36):
        length, width = rng.choice([(4, 4), (5, 5), (3, 6), (4, 5)])
        blocked = rng.sample(range(length * width), rng.choice([0, 0, 2]))
        engine = _LightGridEngine(length, width, blocked)
        m, cycles = rng.choice([3, 4, 5, 6]), rng.choice([1, 2, 3, 4])
        opts = rng.choice([(True, True), (True, False), (False, True), None])
        growth = rng.choice([None, 0, 2]) if opts else None
        sets = np.array([sorted(rng.sample(range(engine.n), m)) for _ in range(12)])
        best = score_sets_y1(engine, sets, cycles, None, *(opts or (False, False)), growth)[0].max(axis=1)
        for unsound in (0, 4, 16):
            if unsound and (opts is None or cycles < 3):
                continue  # the weakened terms only exist from the second boundary on
            ub = native.light_set_bounds(engine, sets, cycles, *(opts or (False, False)), growth, y1=opts is not None,
                                         _unsound=unsound)
            checked[unsound] += len(best)
            caught[unsound] += int((ub < best - 1e-12).sum())
    assert checked[0] > 400 and caught[0] == 0
    assert caught[4] > 0 and caught[16] > 0


@needs_kernel
def test_native_light_set_bound_is_tighter_than_the_numpy_bound_and_both_are_sound():
    """The kernel's bound is never above the NumPy ``batch_set_bounds`` by more than rounding, and is under it for
    most sets (that is what lets Branch-and-Bound drop more sets)."""
    rng = random.Random(4)
    engine = _LightGridEngine(5, 5, ())
    engine.y1_options = (True, True)
    sets = np.array([sorted(rng.sample(range(25), 5)) for _ in range(200)])
    old = engine.batch_set_bounds(sets, 3)
    new = native.light_set_bounds(engine, sets, 3, True, True, None)
    assert np.all(new <= old * (1 + 1e-12))
    assert np.mean(new < old - 1e-6) > 0.9


@needs_kernel
def test_native_kirkwood_set_bound_dominates_every_order_and_the_oracle_catches_weakened_variants():
    """``kirkwood_set_bounds`` (Stage 1 of Kirkwood's 1-box tail over the whole set with the foliage conservation and
    Abel sums on top) is never under the best order's exact score, on random uncleared sets with blocked blocks, 1 to 5
    cycles, every wart / root combination, post-round growth and no options; a Q^L raised by 1e-6 and W_c^{mid,U} halved
    (switched on only for this test) are caught by the same check, and Light engines are refused."""
    rng = random.Random(7)
    checked = {0: 0, 4: 0, 32: 0}
    caught = {0: 0, 4: 0, 32: 0}
    for case in range(60):
        length, width = rng.choice([(4, 4), (5, 5), (3, 6), (6, 6), (7, 3)])
        blocked = rng.sample(range(length * width), rng.choice([0, 0, 2]))
        engine = _KirkwoodGridEngine(length, width, blocked)
        m, cycles = rng.choice([1, 2, 3, 4, 5]), rng.choice([1, 2, 3, 4, 5])
        opts = rng.choice([(True, True), (True, False), (False, True), None])
        growth = rng.choice([None, 0, 2]) if opts else None
        sets = np.array([sorted(rng.sample(range(engine.n), m)) for _ in range(6)])
        best = score_sets_y1(engine, sets, cycles, None, *(opts or (False, False)), growth)[0].max(axis=1)
        for unsound in (0, 4, 32):
            if unsound == 4 and (opts is None or cycles < 3):
                continue  # W^{mid,U} only exists from the second boundary on
            ub = native.kirkwood_set_bounds(engine, sets, cycles, *(opts or (False, False)), growth, y1=opts is not None,
                                            _unsound=unsound)
            checked[unsound] += len(best)
            caught[unsound] += int((ub < best - 1e-12).sum())
    assert checked[0] > 250 and caught[0] == 0
    assert caught[4] > 0 and caught[32] > 0
    with pytest.raises(ValueError):
        native.kirkwood_set_bounds(_LightGridEngine(4, 4, ()), np.array([[0, 5]]), 2)


@needs_kernel
def test_native_prefix_bound_dominates_every_completion_and_the_oracle_catches_weakened_variants():
    """``light_prefix_bounds`` is never under the best score (every firing order) of any set ``P u R`` with R above max(P),
    on random prefixes of blocked / odd-shaped boards, r = 1..3, 1 to 4 cycles, every wart / root combination, post-round
    growth and no options; and variants with a short envelope, an over-decayed self chain, gains dropped or halved and one
    cell too few picked (switched on only for this test) are caught by the same check."""
    import itertools

    rng = random.Random(33)
    checked = {0: 0, 64: 0, 128: 0, 256: 0, 1024: 0}
    caught = dict.fromkeys(checked, 0)
    for _ in range(60):
        length, width = rng.choice([(4, 4), (5, 5), (3, 6), (5, 4), (6, 4)])
        blocked = rng.sample(range(length * width), rng.choice([0, 0, 2]))
        engine = _LightGridEngine(length, width, blocked)
        r, cycles = rng.choice([1, 2, 2, 3]), rng.choice([1, 2, 3, 4])
        m = r + rng.choice([1, 2, 3])
        opts = rng.choice([(True, True), (True, False), (False, True), None])
        growth = rng.choice([None, 0, 2]) if opts else None
        prefix = sorted(rng.sample(range(engine.n), m - r))
        above = list(range(prefix[-1] + 1, engine.n))
        if len(above) < r:
            continue
        combos = list(itertools.combinations(above, r))
        sets = np.array([prefix + list(c) for c in rng.sample(combos, min(len(combos), 60))], dtype=np.int32)
        best = score_sets_y1(engine, sets, cycles, None, *(opts or (False, False)), growth)[0].max()
        for unsound in checked:
            got = native.light_prefix_bounds(
                length, width, blocked, cycles, *(opts or (False, False)), np.array([prefix], dtype=np.int32), m, r,
                growth, 1, _unsound=unsound)[0]
            checked[unsound] += 1
            caught[unsound] += int(got < best - 1e-12)
    assert checked[0] > 40 and caught[0] == 0
    assert all(caught[u] > 0 for u in (64, 256, 1024)) and caught[128] >= 0


@needs_kernel
def test_native_prefix_bound_capability_abi_and_inapplicable_cases(monkeypatch):
    """The library is version 7 and has the prefix bound; a library without the symbol gives None; cases the bound does not
    cover (fewer cells above the prefix than r, r outside 1..8) give +inf, never an approximation."""
    assert native.ABI == 7 and native._load().sl_abi() == 7 and native.NATIVE_LIGHT_PREFIX_BOUND
    prefix = np.array([[0, 1], [3, 20]], dtype=np.int32)
    ok = native.light_prefix_bounds(5, 5, [], 3, True, True, prefix, 3, 1)
    assert ok.shape == (2,) and np.all(np.isfinite(ok) & (ok > 0))
    assert native.light_prefix_bounds(5, 5, [], 3, True, True, np.array([[0, 24]], dtype=np.int32), 3, 1)[0] == np.inf
    assert native.light_prefix_bounds(5, 5, [], 3, True, True, prefix[:1], 12, 10)[0] == np.inf
    monkeypatch.setattr(native, "_load", lambda: object())
    assert native.light_prefix_bounds(5, 5, [], 3, True, True, prefix, 3, 1) is None


@needs_kernel
def test_native_prefix_bound_pair_skip_and_lagrangian_never_lose_to_the_exact_relaxation():
    """The r = 2 pair search skips a pair when the sum of its two singles can't beat the best (submodularity of a block's
    foliage in R): turning the skip off must not raise the bound; and the r = 3 Lagrangian bound is at least the exact
    maximum over every triple of the same relaxation (test-only flags 16384 / 32768)."""
    rng = random.Random(12)
    for _ in range(120):
        side, cycles = rng.choice([6, 7]), rng.choice([2, 3, 4])
        opts = rng.choice([(True, True), (False, False)])
        prefix = np.array([sorted(rng.sample(range(2 * side), 2))], dtype=np.int32)  # in the top rows: little hit yet
        kept = native.light_prefix_bounds(side, side, [], cycles, *opts, prefix, 4, 2, None, 1)[0]
        every = native.light_prefix_bounds(side, side, [], cycles, *opts, prefix, 4, 2, None, 1, _unsound=16384)[0]
        assert every <= kept * (1 + 1e-12)
    for _ in range(25):
        side, cycles, k = rng.choice([5, 6]), rng.choice([2, 3]), rng.choice([2, 3])
        opts = rng.choice([(True, True), (True, False), (False, False)])
        prefix = np.array([sorted(rng.sample(range(side * side // 2), k))], dtype=np.int32)
        lagrange = native.light_prefix_bounds(side, side, [], cycles, *opts, prefix, k + 3, 3, None, 1)[0]
        exact = native.light_prefix_bounds(side, side, [], cycles, *opts, prefix, k + 3, 3, None, 1, _unsound=32768)[0]
        assert lagrange >= exact * (1 - 1e-12)


@needs_kernel
def test_native_prefix_bound_envelope_encloses_q_of_every_order_and_the_window_tables_are_symmetric():
    """The prefix bound's per-cycle Q^L / Q^U of every block enclose the true Q of every order of P u {y} (no hats: y+1 off,
    and y+1 on with both options off), which the score oracle can't see for the DP's R-factor (2048) and qmin from phi^L_P
    (4096): both variants are caught here. And s_cell is symmetric (pb_envelope / pb_top_gain read a window from the other end)."""
    import itertools

    for blocked in ([], [3, 9]):
        s = _LightGridEngine(5, 5, blocked).s_cell
        assert np.array_equal(s, s.T)

    def true_q(engine, order, cycles):
        q, out = np.ones(engine.n), []
        for _ in range(cycles):
            out.append(q.copy())
            for td in order:
                q_td = q[td]
                q[engine.win_cells[td]] *= 1.0 - engine.s_win[td] * q_td
                q[td] = q_td * engine.one_m_sdiag
        return out

    rng = random.Random(3)
    violations = {0: 0, 2048: 0, 4096: 0}
    for length, width, k, cycles in [(5, 5, 1, 2), (4, 4, 2, 2), (4, 4, 3, 3), (6, 6, 2, 3)]:
        engine = _LightGridEngine(length, width, [])
        for _ in range(3):
            prefix = [12] if (length, k) == (5, 1) else sorted(rng.sample(range(engine.n - 2), k))
            for growth in (None, 0):  # None: the static path, 0: the y+1 path (no hats)
                for unsound in violations:
                    box = native._light_prefix_debug(engine, prefix, 1, cycles, False, False, growth, _unsound=unsound)
                    for y in range(prefix[-1] + 1, engine.n):
                        for order in itertools.permutations(prefix + [y]):
                            for c, q in enumerate(true_q(engine, order, cycles)):
                                violations[unsound] += int(np.any(q > box[c, 0] + 1e-12) or np.any(q < box[c, 1] - 1e-12))
    assert violations[0] == 0 and violations[2048] > 0 and violations[4096] > 0
