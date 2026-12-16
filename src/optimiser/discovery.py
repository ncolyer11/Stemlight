import itertools
import numpy as np
import os
import time
from src.core.constants import (
    OPTIMAL_TOL_EXACT,
    AVG_BM_TO_GROW_FUNG,
    CLEARED,
    DEFAULT_OPTIMISER,
    DEFAULT_SOLVER,
    OPTIMISER_SA,
    UNCLEARED,
    WARTS_PER_BM,
)
from src.core.data_classes import (
    Dimensions,
    Dispenser,
    PlayerlessCore,
)
from src.core.settings import outputs_dir
from typing import (
    List,
    Optional,
    Tuple,
)
from collections import deque
from src.core.constants import NULL_TIME
from .symmetry import (
    _align_and_key_geom_d4,
    _canonical_simplified_key_d4,
    _normalize_placements,
    filter_unique_d4_layouts,
    generate_transformations,
)
from src.model.foliage import calc_net_bm, calculate_fungus_distribution


def _clears_marked_block(pts, marks) -> bool:
    """Whether a layout of ``(row, col, cleared)`` has a cleared dispenser on a block marked as unable to take one."""
    return bool(marks) and any(cs == CLEARED and (r, c) in marks for r, c, cs in pts)


def compute_fixed_firing_prefix(
    L: PlayerlessCore,
    placements,
    *,
    tol_rel: Optional[float] = None,
) -> int:
    """[Heuristic — non-paper] Find the smallest ``k`` (``0 <= k <= M``) such that sorting ``placements[k:]`` does not matter (uses exact 5x5 overlap components of [P1 Sec. 5, Prop. 4 (prop:blocked_inv)(3)], then heuristic tail probing).

    - ``k == 0``: Firing order of all ``M`` dispensers is interchangeable (unlabelled).
    - ``0 < k < M - 1``: First ``k`` dispensers require order ``1..k``; remaining ``M - k`` share ``k + 1``.
    - ``k >= M - 1``: Every position matters (labelled ``1..M``).

    Orders count as interchangeable when they score within ``tol_rel`` of each other (relative): by default
    only true ties for the exact searches, and a little looser for Simulated Annealing's near-optima.
    """
    pts = _normalize_placements(placements)
    m = len(pts)
    if m <= 1:
        return m

    # [P1 Sec. 5, Prop. 4 (prop:blocked_inv)(3)] Exact component check: two dispensers can only interact if 5x5 regions overlap (|dr|<=4 and |dc|<=4)
    parent = list(range(m))

    def _find(x: int) -> int:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for i in range(m):
        ri, ci, _ = pts[i]
        for j in range(i + 1, m):
            rj, cj, _ = pts[j]
            if abs(ri - rj) <= 4 and abs(ci - cj) <= 4:
                ai, aj = _find(i), _find(j)
                if ai != aj:
                    parent[aj] = ai

    comp_ids = [_find(i) for i in range(m)]
    eval_solver = getattr(L, "solver_type", DEFAULT_SOLVER) or DEFAULT_SOLVER
    eval_core = PlayerlessCore(
        num_disps=m,
        disp_coords=[Dispenser(r, c, NULL_TIME, cs) for r, c, cs in pts],
        size=L.size,
        nylium_type=L.nylium_type,
        cycles=L.cycles,
        blocked_blocks=L.blocked_blocks,
        wb_per_fungus=L.wb_per_fungus,
        blast_chamber_effic=L.blast_chamber_effic,
        run_time=L.run_time,
        additional_property=False,
        solver_type=eval_solver,
        optimiser_mode=getattr(L, "optimiser_mode", DEFAULT_OPTIMISER),
        min_net_bm=L.min_net_bm,
    )

    ref_out = calculate_fungus_distribution(eval_core)
    ref_fungi = float(ref_out.total_des_fungi)
    if tol_rel is None:
        exact = getattr(L, "optimiser_mode", DEFAULT_OPTIMISER) != OPTIMISER_SA
        tol_rel = OPTIMAL_TOL_EXACT if exact else 1e-6
    tol_abs = max(1e-3 * tol_rel, abs(ref_fungi) * tol_rel)
    min_net_bm = eval_core.min_net_bm

    def _matches(cand_pts: List[Tuple[int, int, int]]) -> bool:
        eval_core.disp_coords = [Dispenser(r, c, NULL_TIME, cs) for r, c, cs in cand_pts]
        out = calculate_fungus_distribution(eval_core)
        f = float(out.total_des_fungi)
        if abs(f - ref_fungi) > tol_abs:
            return False
        if ref_fungi > 1e-12:
            if f <= 1e-12:
                return False
            if min_net_bm is not None and calc_net_bm(eval_core, out) < float(min_net_bm):
                return False
        return True

    rng = np.random.default_rng(42)
    for k in range(m - 1):
        tail_comps = comp_ids[k:]
        # If every dispenser in the tail sits in its own isolated component, order among them cannot change output
        if len(set(tail_comps)) == len(tail_comps):
            return k

        prefix = pts[:k]
        tail = pts[k:]
        tail_len = len(tail)

        # Fast-reject asymmetry probes before exhaustive/sampled tail permutations
        probes = [tail[::-1]]
        if tail_len >= 2:
            sw = list(tail)
            sw[0], sw[1] = sw[1], sw[0]
            probes.append(sw)
            if tail_len >= 3:
                probes.append(tail[1:] + tail[:1])
                probes.append([tail[-1]] + tail[:-1])

        ok = True
        for pr in probes:
            if not _matches(prefix + pr):
                ok = False
                break
        if not ok:
            continue

        if tail_len <= 5:
            seen_probes = {tuple(tail)} | {tuple(p) for p in probes}
            for perm in itertools.permutations(tail):
                if perm in seen_probes:
                    continue
                if not _matches(prefix + list(perm)):
                    ok = False
                    break
        else:
            # Test all pairwise swaps + 24 random tail shuffles cleanly
            for a in range(tail_len):
                for b in range(a + 1, tail_len):
                    sw = list(tail)
                    sw[a], sw[b] = sw[b], sw[a]
                    if not _matches(prefix + sw):
                        ok = False
                        break
                if not ok:
                    break
            if ok:
                for _ in range(24):
                    idx_perm = rng.permutation(tail_len)
                    if not _matches(prefix + [tail[int(idx)] for idx in idx_perm]):
                        ok = False
                        break
        if ok:
            return k

    return m


def collect_viable_coords(
    L: PlayerlessCore,
    optimal_coords,
    optimal_value,
    *,
    cancel_event=None,
    progress_callback=None,
    time_budget_sec: Optional[float] = None,
    tol: float = OPTIMAL_TOL_EXACT,
) -> Tuple[List[Tuple[float, float, list]], float, float]:
    """[P2 Thm. 7.1 (thm:sym_blocked), Cor. 7.2 (cor:clear_disabled), Thm. 8.2 (thm:global_opt_ext), Eq. 13-14 (eq:bm_feas, eq:bm_pred)] Evaluate all reflections, rotations, and firing-order permutations of ``optimal_coords``.

    Returns ``(metrics, optimal_value, worst_value)`` where ``metrics`` is sorted descending
    by desired fungi and contains ``(total_des_fungi, bm_for_prod, coords)`` entries within
    ``tol`` (relative) of ``optimal_value`` that meet the bone meal requirement.

    With a ``time_budget_sec`` it stops there, having tried the firing orders of ``optimal_coords``
    as given before those of its rotations and reflections (which score the same).
    """
    """[Heuristic — non-paper] BFS single-dispenser relocation search for gallery diversity; filters candidates via [P2 Thm. 7.1, Cor. 7.2, Thm. 8.2, Eq. 13-14]."""
    started = time.perf_counter()
    org_disp_coords = L.disp_coords
    worst_value = float(optimal_value)
    coords_list_metrics: List[Tuple[float, float, list]] = []
    min_net_bm = L.min_net_bm
    transforms = generate_transformations(optimal_coords, L.size, L.blocked_blocks)
    total_transforms = len(transforms)
    emit_step = max(1, total_transforms // 32) if total_transforms > 0 else 1
    if progress_callback is not None:
        progress_callback(0, total_transforms, 0)
    try:
        marks = {(int(r), int(c)) for r, c in L.no_clear_blocks}
        for idx, coords in enumerate(transforms, start=1):
            if cancel_event is not None and cancel_event.is_set():
                break
            # [P2 Cor. 7.2 (cor:clear_disabled)] a rotation or reflection can land a cleared dispenser on a clear-disabled block
            if _clears_marked_block(coords, marks):
                continue
            if time_budget_sec is not None and idx > 1 and time.perf_counter() - started >= time_budget_sec:
                break
            L.disp_coords = [
                Dispenser(pos[0], pos[1], NULL_TIME, pos[2]) for pos in coords
            ]
            dist_data = calculate_fungus_distribution(L)
            total_des_fungi = float(dist_data.total_des_fungi)
            bm_for_prod = float(dist_data.bm_for_prod)

            bm_req = total_des_fungi > 1e-12 and (
                min_net_bm is None or calc_net_bm(L, dist_data) >= float(min_net_bm)
            )
            if total_des_fungi < worst_value and bm_req:
                worst_value = total_des_fungi
            if (
                optimal_value > 1e-12
                and abs(total_des_fungi - optimal_value) / optimal_value <= tol
                and bm_req
            ):
                coords_list_metrics.append((total_des_fungi, bm_for_prod, coords))
            if progress_callback is not None and (idx % emit_step == 0 or idx == total_transforms):
                progress_callback(idx, total_transforms, len(coords_list_metrics))
    finally:
        L.disp_coords = org_disp_coords

    coords_list_metrics.sort(key=lambda row: row[0], reverse=True)
    return coords_list_metrics, float(optimal_value), float(worst_value)


def discover_optimal_layouts(
    L: PlayerlessCore,
    optimal_coords,
    optimal_value: float,
    seed_layouts: Optional[List] = None,
    *,
    tol: float = OPTIMAL_TOL_EXACT,
    max_unique_geoms: int = 300,
    max_evals: int = 3500,
    time_budget_sec: float = 0.75,
    total_budget_sec: float = 3.5,
    cancel_event=None,
    progress_callback=None,
) -> Tuple[List[Tuple[float, float, list]], List[Tuple[float, float, list]]]:
    """Explore distinct spatial dispenser placements within ``tol`` of ``optimal_value``.

    Expands outward from ``optimal_coords`` and any solver ``seed_layouts`` via BFS over
    single-dispenser relocations, deduplicating D4/D2 symmetry orbits so large platforms
    surface many distinct spatial geometries instead of only firing-order permutations of one.
    Returns ``(all_metrics, unique_prioritized)`` with distinct spatial geometries ordered first.
    """
    base_checked = [0]
    deadline = time.perf_counter() + total_budget_sec

    def _out_of_time() -> bool:
        return time.perf_counter() >= deadline or (cancel_event is not None and cancel_event.is_set())

    def _on_base_prog(done_i: int, total_i: int, found_i: int):
        base_checked[0] = done_i
        if progress_callback is not None:
            pct = (45.0 * done_i / total_i) if total_i > 0 else 45.0
            progress_callback(pct, done_i, total_i + max_evals, found_i)

    base_metrics, _, _ = collect_viable_coords(
        L, optimal_coords, optimal_value, cancel_event=cancel_event, progress_callback=_on_base_prog,
        time_budget_sec=0.4 * total_budget_sec, tol=tol,
    )
    base_unique = filter_unique_d4_layouts(base_metrics, L.size, L.blocked_blocks)
    if not optimal_coords or optimal_value <= 1e-12:
        if progress_callback is not None:
            progress_callback(100.0, base_checked[0], base_checked[0], len(base_unique))
        return base_metrics, base_unique

    length, width = int(L.size.length), int(L.size.width)
    m = len(optimal_coords)
    blocked_set = {(int(r), int(c)) for r, c in L.blocked_blocks}
    marks = {(int(r), int(c)) for r, c in L.no_clear_blocks}
    free_cells = [
        (r, c)
        for r in range(length)
        for c in range(width)
        if (r, c) not in blocked_set
    ]
    if m <= 0 or m > len(free_cells):
        return base_metrics, base_unique

    # Prioritise interior cells (border distance >= 2) first, interleaved cleanly across the grid
    free_cells.sort(
        key=lambda rc: (
            -min(min(rc[0], length - 1 - rc[0], rc[1], width - 1 - rc[1]), 2),
            (rc[0] * 37 + rc[1] * 53) % 97,
            rc[0],
            rc[1],
        )
    )

    min_net_bm = L.min_net_bm
    min_fungi = float(optimal_value) * (1.0 - tol) - 1e-12
    eval_core = PlayerlessCore(
        num_disps=m,
        disp_coords=[],
        size=L.size,
        nylium_type=L.nylium_type,
        cycles=L.cycles,
        blocked_blocks=L.blocked_blocks,
        wb_per_fungus=L.wb_per_fungus,
        blast_chamber_effic=L.blast_chamber_effic,
        run_time=L.run_time,
        additional_property=False,
        solver_type=getattr(L, "solver_type", DEFAULT_SOLVER),
        optimiser_mode=getattr(L, "optimiser_mode", DEFAULT_OPTIMISER),
        min_net_bm=L.min_net_bm,
        no_clear_blocks=L.no_clear_blocks,
    )

    def _eval_pts(pts: List[Tuple[int, int, int]]) -> Optional[Tuple[float, float]]:
        eval_core.disp_coords = [Dispenser(r, c, NULL_TIME, cs) for r, c, cs in pts]
        dist_data = calculate_fungus_distribution(eval_core)
        fungi = float(dist_data.total_des_fungi)
        bm = float(dist_data.bm_for_prod)
        if fungi <= 1e-12:
            return None
        if min_net_bm is not None and calc_net_bm(eval_core, dist_data) < float(min_net_bm):
            return None
        if fungi < min_fungi:
            return None
        return fungi, bm

    seen_geom: set = set()
    geom_entries: dict = {}
    q: deque = deque()
    t_start = time.perf_counter()
    eval_count = 0

    raw_seeds = [optimal_coords] + list(seed_layouts or [])
    for raw in raw_seeds:
        pts = _normalize_placements(raw)
        if len(pts) != m or any((r, c) in blocked_set or not (0 <= r < length and 0 <= c < width) for r, c, _ in pts):
            continue
        if len({(r, c) for r, c, _ in pts}) != m or _clears_marked_block(pts, marks):
            continue
        gkey, aligned = _align_and_key_geom_d4(pts, length, width, blocked_set)
        if gkey in seen_geom:
            continue
        seen_geom.add(gkey)
        eval_count += 1
        res = _eval_pts(pts)
        if res is not None:
            geom_entries[gkey] = (res[0], res[1], aligned)
            q.append(pts)

    branch_limit = min(len(free_cells), 48)
    last_emit_t = t_start
    while (
        q
        and len(geom_entries) < max_unique_geoms
        and eval_count < max_evals
        and (time.perf_counter() - t_start) < time_budget_sec
    ):
        if cancel_event is not None and cancel_event.is_set():
            break
        cur = q.popleft()
        occ = {(r, c) for r, c, _ in cur}
        start_i = eval_count % m
        for offset in range(m):
            idx = (start_i + offset) % m
            _, _, cs_i = cur[idx]
            tried = 0
            # Offset scan start so later BFS nodes inspect fresh board coordinates
            cell_off = (eval_count + idx * 17) % len(free_cells)
            for step in range(len(free_cells)):
                if (
                    len(geom_entries) >= max_unique_geoms
                    or eval_count >= max_evals
                    or (time.perf_counter() - t_start) >= time_budget_sec
                    or tried >= branch_limit
                ):
                    break
                nr, nc = free_cells[(cell_off + step) % len(free_cells)]
                if (nr, nc) in occ:
                    continue
                tried += 1
                cand = list(cur)
                cand[idx] = (nr, nc, cs_i)
                if _clears_marked_block(cand, marks):
                    continue
                gkey, aligned = _align_and_key_geom_d4(cand, length, width, blocked_set)
                if gkey in seen_geom:
                    continue
                seen_geom.add(gkey)
                eval_count += 1
                res = _eval_pts(cand)
                if res is not None:
                    geom_entries[gkey] = (res[0], res[1], aligned)
                    q.append(cand)
                if progress_callback is not None and (
                    eval_count % 25 == 0 or (time.perf_counter() - last_emit_t) >= 0.05
                ):
                    now_t = time.perf_counter()
                    last_emit_t = now_t
                    bfs_frac = max(
                        eval_count / max(1, max_evals),
                        (now_t - t_start) / max(0.05, time_budget_sec),
                        len(geom_entries) / max(1, max_unique_geoms),
                    )
                    pct = 45.0 + 45.0 * min(1.0, bfs_frac)
                    progress_callback(
                        pct,
                        base_checked[0] + eval_count,
                        base_checked[0] + max_evals,
                        max(len(base_unique), len(geom_entries)),
                    )
            if (
                len(geom_entries) >= max_unique_geoms
                or eval_count >= max_evals
                or (time.perf_counter() - t_start) >= time_budget_sec
            ):
                break

    distinct_geoms = sorted(geom_entries.values(), key=lambda row: row[0], reverse=True)
    if not distinct_geoms:
        if progress_callback is not None:
            progress_callback(100.0, base_checked[0] + eval_count, base_checked[0] + eval_count, len(base_unique))
        return base_metrics, base_unique

    if progress_callback is not None:
        progress_callback(
            92.0,
            base_checked[0] + eval_count,
            base_checked[0] + eval_count,
            max(len(base_unique), len(geom_entries)),
        )

    # Build prioritised gallery list: collapse tail-order duplicates (via compute_fixed_firing_prefix)
    # so order-invariant layouts appear once instead of repeated firing-order clones.
    k_cache: dict = {}

    def _get_fixed_k(pts_list: List[Tuple[int, int, int]]) -> int:
        key = tuple(pts_list)
        if key not in k_cache:
            k_cache[key] = compute_fixed_firing_prefix(eval_core, pts_list)
        return k_cache[key]

    unique_prioritized: List[Tuple[float, float, list]] = []
    seen_simplified_keys: set = set()
    pos_groups: dict = {}
    for entry in [*distinct_geoms, *base_unique]:
        if len(unique_prioritized) >= max(500, len(distinct_geoms)) or (unique_prioritized and _out_of_time()):
            break
        pts = _normalize_placements(entry[2])
        k_fixed = _get_fixed_k(pts)
        skey = _canonical_simplified_key_d4(pts, k_fixed, length, width, blocked_set)
        if skey not in seen_simplified_keys:
            seen_simplified_keys.add(skey)
            unique_prioritized.append(entry)
            gkey, _ = _align_and_key_geom_d4(pts, length, width, blocked_set)
            pos_groups.setdefault(gkey, []).append(entry)

    # Keep all firing-order variants for a given spatial Position grouped together
    # in order of first appearance (highest-fungi Positions first).
    unique_prioritized = [entry for group in pos_groups.values() for entry in group]

    # Combine spatial discoveries + baseline transforms for alternate_dispenser_placements.txt
    all_metrics: List[Tuple[float, float, list]] = []
    seen_raw_simple: set = set()
    for entry in [*distinct_geoms, *base_metrics]:
        if all_metrics and _out_of_time():
            break
        pts = _normalize_placements(entry[2])
        k_fixed = _get_fixed_k(pts)
        raw_skey = (k_fixed, tuple(pts[:k_fixed]), tuple(sorted(pts[k_fixed:])))
        if raw_skey not in seen_raw_simple:
            seen_raw_simple.add(raw_skey)
            all_metrics.append(entry)
            if len(all_metrics) >= 1500:
                break
    all_metrics.sort(key=lambda row: row[0], reverse=True)
    if progress_callback is not None:
        progress_callback(100.0, base_checked[0] + eval_count, base_checked[0] + eval_count, len(unique_prioritized))
    return all_metrics, unique_prioritized


def output_viable_coords(L: PlayerlessCore, optimal_coords, optimal_value, metrics_override=None,
                         tol: float = OPTIMAL_TOL_EXACT):
    """Run through all reflections, rotations, and permutations of the optimal coordinates
    and record all solutions within ``tol`` of the best solution to a file."""
    start_time = time.time()
    if metrics_override is not None:
        coords_list_metrics = list(metrics_override)
        opt_val = float(optimal_value)
        worst_value = min((float(m[0]) for m in coords_list_metrics), default=opt_val)
    else:
        coords_list_metrics, opt_val, worst_value = collect_viable_coords(
            L, optimal_coords, optimal_value, tol=tol
        )
    return export_alt_placements(
        L.size, coords_list_metrics, opt_val, worst_value, start_time, L.blocked_blocks
    )


def export_alt_placements(size: Dimensions, metrics, optimal_value, worst_value, start_time,
                          blocked_blocks) -> int:
    """Write the sorted list to a file"""
    num_alt_placements = len(metrics)
    blocked_set = {(int(r), int(c)) for r, c in blocked_blocks}
    with open(os.path.join(outputs_dir(), "alternate_dispenser_placements.txt"), "w") as f:
        f.write(f"Number of alternate placements: {num_alt_placements}\n")
        lost_f = optimal_value - worst_value
        worst_loss = round(lost_f / optimal_value * 100, 5) if optimal_value > 1e-12 else 0.0
        lost_f = round(lost_f, 5)
        f.write(f"Max efficiency loss without caring about order: {worst_loss}% ({lost_f} fungi/cycle)\n\n")
        for i, (total_des_fungi, bm_for_prod, placements) in enumerate(metrics, start=1):
            pos_map = {}
            coords_parts = []
            for j, pos in enumerate(placements, start=1):
                r, c = int(pos[0]), int(pos[1])
                cs = int(pos[2]) if len(pos) > 2 else int(UNCLEARED)
                pos_map.setdefault((r, c), (j, cs))
                coords_parts.append(f"{{{r}, {c}}}" if cs == CLEARED else f"[{r}, {c}]")
            coords_str = "[" + ", ".join(coords_parts) + "]"

            f.write(f"#{i}:\n")
            f.write(f"Desired Fungi: {round(total_des_fungi, 5)}\n"
                    f"Bone Meal Used: {round(bm_for_prod, 5)}\n")
            f.write(f"Coords: {coords_str}\n")
            for row in range(size.length):
                for col in range(size.width):
                    info = pos_map.get((row, col))
                    if info is not None:
                        order_idx, cs = info
                        f.write(f"{{{order_idx}}}" if cs == CLEARED else f"[{order_idx}]")
                    elif (row, col) in blocked_set:
                        f.write("[/]")
                    else:
                        f.write("[ ]")
                f.write("\n")
            f.write("\n")
    return num_alt_placements
