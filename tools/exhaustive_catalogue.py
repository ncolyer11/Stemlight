"""Search for the best crimson dispenser layouts on a small platform.

Default mode, for each dispenser count M:
  1. every set of M cells is scored with the dispensers firing in row-major order;
  2. the best sets by fungi and by bone meal per fungus have their firing order improved by trying
     every ordered choice of the first k dispensers (k = max(3, min(M // 3, 8))) with the rest in
     their current order, then best swaps, repeated until nothing improves;
  3. everything is re-scored in 64-bit.
This is not a proof for M >= 8: the order search is a heuristic.

--exact mode scores every set (one per symmetry class) in every possible firing order. That is a
true exhaustive search, but it costs about C(N, M) / 8 * M! evaluations: fine up to M = 6 on a CPU,
M = 7 and maybe 8 on a GPU.

Only uncleared dispensers and no blocked blocks.
Run from the repo root:
    python tools/exhaustive_catalogue.py 5 5 --max-disps 15
    python tools/exhaustive_catalogue.py 5 5 --exact --min-disps 7 --max-disps 7
Writes docs/catalogue/crimson_<L>x<W>[_exact].json."""
import argparse
import functools
import itertools
import math
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import numpy as np
import torch

from src.Target_Evaluator import target_calc_fung_dist


def evaluate(length, width, cells, cycles, dtype, device):
    """cells: (B, M) integer tensor of cell indices in firing order -> fungi, bone meal"""
    rows, cols = cells // width, cells % width
    return target_calc_fung_dist(length, width, rows.to(device), cols.to(device), cycles,
                                 dtype=dtype)


SEARCH_DTYPE = torch.float64  # float32 on a GPU, set in main
REFINE_FIRST = 0  # first dispensers to permute when refining (0 = automatic)


def best_k(values, k, largest):
    k = min(k, values.numel())
    return torch.topk(values, k, largest=largest).indices


def update_pool(pool, key, cells, score, top, largest):
    """Keep the best `top` (cells, score) pairs seen so far under pool[key]"""
    idx = best_k(score, top, largest)
    cand = (cells[idx], score[idx])
    if pool.get(key) is not None:
        cand = (torch.cat([pool[key][0], cand[0]]), torch.cat([pool[key][1], cand[1]]))
        keep = best_k(cand[1], top, largest)
        cand = (cand[0][keep], cand[1][keep])
    pool[key] = cand


def scan(length, width, num_disps, cycles, top, chunk, dtype, device):
    """Best `top` position sets (firing in cell order) for each harvest after 1..cycles cycles by
    fungi, and by bone meal per fungus for the full number of cycles. One pass scores them all.
    Returns ({("fungi", k): ...} and {("efficiency", cycles): ...}) and the number of sets."""
    n = length * width
    combos = itertools.combinations(range(n), num_disps)
    pool = {}
    count = 0
    while True:
        block = list(itertools.islice(combos, chunk))
        if not block:
            break
        cells = torch.tensor(block, dtype=torch.long)
        rows, cols = cells // width, cells % width
        fung, bm = target_calc_fung_dist(length, width, rows.to(device), cols.to(device), cycles,
                                         dtype=dtype, per_cycle=True)
        fung, bm = fung.double().cpu(), bm.double().cpu()
        count += len(block)
        for k in range(1, cycles + 1):
            update_pool(pool, ("fungi", k), cells, fung[:, k - 1], top, True)
        eff = torch.where(fung[:, -1] > 0, bm[:, -1] / fung[:, -1],
                          torch.full_like(fung[:, -1], float("inf")))
        update_pool(pool, ("efficiency", cycles), cells, eff, top, False)
    return pool, count


@functools.lru_cache(maxsize=1)
def first_orders(num, first):
    """Index rows (P, M): every ordered choice of `first` dispensers to fire first, the rest
    following in their original order"""
    firsts = torch.tensor(list(itertools.permutations(range(num), first)), dtype=torch.long)
    in_first = torch.zeros(len(firsts), num, dtype=torch.bool)
    in_first.scatter_(1, firsts, True)
    rest = torch.arange(num)[None].expand(len(firsts), num)[~in_first].view(len(firsts),
                                                                             num - first)
    return torch.cat([firsts, rest], dim=1)


def scan_first(length, width, num_disps, cycles, top, chunk, dtype, device, first):
    """Like scan, but every position set (one per symmetry class) is tried with every ordered
    choice of its first `first` dispensers (the rest in cell order), keeping the best order per
    set. The pools hold the best `top` sets, as ordered layouts, for each cycle count."""
    maps = symmetry_maps(length, width)
    idx = first_orders(num_disps, first)
    n_perm = len(idx)
    perm_chunk = min(n_perm, chunk)
    sets_per_block = max(1, chunk // perm_chunk)
    combos = itertools.combinations(range(length * width), num_disps)
    pool, count = {}, 0
    while True:
        block = list(itertools.islice(combos, 200000))
        if not block:
            break
        cells = torch.tensor(block, dtype=torch.long)
        cells = cells[canonical_mask(cells, maps)]
        for i in range(0, len(cells), sets_per_block):
            sub = cells[i:i + sets_per_block]
            ar = torch.arange(len(sub))
            best_f = [None] * cycles          # per cycle count: (score, layout) for each set
            best_e = None
            for j in range(0, n_perm, perm_chunk):
                layouts = sub[:, idx[j:j + perm_chunk]]                 # (S, P, M)
                flat = layouts.reshape(-1, num_disps)
                rows, cols = flat // width, flat % width
                fung, bm = target_calc_fung_dist(length, width, rows.to(device),
                                                 cols.to(device), cycles, dtype=dtype,
                                                 per_cycle=True)
                fung = fung.double().cpu().view(len(sub), -1, cycles)
                bm = bm.double().cpu().view(len(sub), -1, cycles)
                count += fung.shape[0] * fung.shape[1]

                def merge(old, score, pick, larger):
                    new = (score, layouts[ar, pick])
                    if old is None:
                        return new
                    keep = (new[0] > old[0]) if larger else (new[0] < old[0])
                    return (torch.where(keep, new[0], old[0]),
                            torch.where(keep[:, None], new[1], old[1]))

                for k in range(cycles):
                    score, pick = fung[:, :, k].max(dim=1)
                    best_f[k] = merge(best_f[k], score, pick, True)
                eff = torch.where(fung[:, :, -1] > 0, bm[:, :, -1] / fung[:, :, -1],
                                  torch.full_like(fung[:, :, -1], float("inf")))
                score, pick = eff.min(dim=1)
                best_e = merge(best_e, score, pick, False)
            for k in range(cycles):
                update_pool(pool, ("fungi", k + 1), best_f[k][1], best_f[k][0], top, True)
            update_pool(pool, ("efficiency", cycles), best_e[1], best_e[0], top, False)
    return pool, count


def all_orders(cells_row):
    return torch.tensor(list(itertools.permutations(cells_row.tolist())), dtype=torch.long)


def first_k(num):
    return max(3, min(num // 3, 8))


def improve_order(length, width, cells, cycles, device, key):
    """Better firing order for one position set (every order for M <= 7, otherwise a search).
    key(fung, bm) -> score, larger is better."""
    num = cells.numel()
    if num <= 7:
        orders = all_orders(cells)
        fung, bm = evaluate(length, width, orders, cycles, SEARCH_DTYPE, device)
        return orders[int(torch.argmax(key(fung.cpu(), bm.cpu())))]

    def score_of(batch):
        fung, bm = evaluate(length, width, batch, cycles, SEARCH_DTYPE, device)
        return key(fung.cpu(), bm.cpu())

    current = cells.clone()
    best = score_of(current[None])[0]
    k = min(REFINE_FIRST, num - 1) if REFINE_FIRST > 0 else first_k(num)
    pairs = list(itertools.combinations(range(num), 2))
    for _ in range(20):
        start = best
        # every ordered choice of which k dispensers fire first, the rest keep their order
        idx = first_orders(num, k)
        scores = torch.cat([score_of(current[idx[i:i + 20000]])
                            for i in range(0, len(idx), 20000)])
        j = int(torch.argmax(scores))
        if scores[j] > best + 1e-12:
            best, current = scores[j], current[idx[j]]
        # then best single swap, repeatedly
        for _ in range(50):
            cand = current.repeat(len(pairs), 1)
            for j, (x, y) in enumerate(pairs):
                cand[j, x], cand[j, y] = current[y].item(), current[x].item()
            scores = score_of(cand)
            j = int(torch.argmax(scores))
            if scores[j] <= best + 1e-12:
                break
            best, current = scores[j], cand[j]
        if best <= start + 1e-12:
            break
    return current


def symmetry_maps(length, width):
    """Cell-index permutations for the symmetries of the platform (4, or 8 if it is square)"""
    grid = np.arange(length * width).reshape(length, width)
    maps = [grid, grid[::-1], grid[:, ::-1], grid[::-1, ::-1]]
    if length == width:
        maps += [grid.T, grid.T[::-1], grid.T[:, ::-1], grid.T[::-1, ::-1]]
    return [torch.tensor(np.ascontiguousarray(m).reshape(-1), dtype=torch.long) for m in maps]


def canonical_mask(cells, maps):
    """True for sets that are the smallest (as a bitmask) of their symmetry class"""
    bits = (1 << cells).sum(dim=1)
    smallest = bits.clone()
    for m in maps[1:]:
        smallest = torch.minimum(smallest, (1 << m[cells]).sum(dim=1))
    return bits == smallest


def exact_search(length, width, num_disps, cycles, top, device, dtype):
    """Every set (one per symmetry class) in every firing order. Returns the best by fungi and by
    bone meal per fungus as (cells, fungi, bone meal) lists, plus the number of layouts scored."""
    maps = symmetry_maps(length, width)
    perms = torch.tensor(list(itertools.permutations(range(num_disps))), dtype=torch.long)
    n_perm = len(perms)
    sets_per_block = max(1, 20000 // n_perm) if n_perm < 20000 else 1
    combos = itertools.combinations(range(length * width), num_disps)
    best = {"fungi": [], "efficiency": []}
    scored = 0
    while True:
        block = list(itertools.islice(combos, 20000))
        if not block:
            break
        cells = torch.tensor(block, dtype=torch.long)
        cells = cells[canonical_mask(cells, maps)]
        for i in range(0, len(cells), sets_per_block):
            sub = cells[i:i + sets_per_block]
            layouts = sub[:, perms].reshape(-1, num_disps)
            for j in range(0, len(layouts), 20000):
                chunk = layouts[j:j + 20000]
                fung, bm = evaluate(length, width, chunk, cycles, dtype, device)
                fung, bm = fung.double().cpu(), bm.double().cpu()
                eff = torch.where(fung > 0, bm / fung, torch.full_like(fung, float("inf")))
                scored += len(chunk)
                for name, score, largest in (("fungi", fung, True), ("efficiency", eff, False)):
                    idx = best_k(score, top, largest)
                    best[name] += [(chunk[t].tolist(), fung[t].item(), bm[t].item()) for t in idx]
                    best[name].sort(key=lambda e: -e[1] if largest else e[2] / e[1])
                    best[name] = best[name][:top]
    return best, scored


def describe(length, width, cells, cycles, device):
    fung, bm = evaluate(length, width, cells[None], cycles, torch.float64, device)
    f, b = fung.item(), bm.item()
    return {"cells": [[int(c) // width, int(c) % width] for c in cells.tolist()],
            "fungi": f, "bone_meal": b, "bone_meal_per_fungus": b / f if f > 0 else None}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("length", type=int)
    ap.add_argument("width", type=int)
    ap.add_argument("--max-disps", type=int, default=15)
    ap.add_argument("--min-disps", type=int, default=1)
    ap.add_argument("--cycles", type=int, default=5)
    ap.add_argument("--top", type=int, default=200)
    ap.add_argument("--chunk", type=int, default=100000)
    ap.add_argument("--refine-top", type=int, default=40,
                    help="how many of the best sets per kind get their order improved")
    ap.add_argument("--first-k", type=int, default=-1,
                    help="try every ordering of this many first-firing dispensers for every "
                         "position set (0 = only cell order, -1 = auto: the largest of 3 to 5 "
                         "that fits in --budget layouts)")
    ap.add_argument("--budget", type=float, default=2e10,
                    help="most layouts to score per dispenser count when --first-k is auto")
    ap.add_argument("--refine-first", type=int, default=0,
                    help="in the order refinement, try every ordering of this many first-firing "
                         "dispensers (0 = automatic, max(3, min(M/3, 8)))")
    ap.add_argument("--exact", action="store_true",
                    help="every set in every firing order (true exhaustive, only for small M)")
    args = ap.parse_args()

    device = "cuda" if torch.cuda.is_available() else "cpu"
    dtype = torch.float32 if device == "cuda" else torch.float64
    global SEARCH_DTYPE, REFINE_FIRST
    REFINE_FIRST = args.refine_first
    SEARCH_DTYPE = dtype
    max_disps = min(args.max_disps, args.length * args.width)
    out_dir = Path(__file__).resolve().parent.parent / "docs" / "catalogue"
    out_dir.mkdir(parents=True, exist_ok=True)
    results = {"length": args.length, "width": args.width, "cycles": args.cycles,
               "nylium": "crimson", "device": device, "exact": args.exact, "by_cycles": {}}
    suffix = "_exact" if args.exact else ""
    path = out_dir / f"crimson_{args.length}x{args.width}{suffix}.json"
    for k in range(1, args.cycles + 1):
        results["by_cycles"][str(k)] = {"by_disps": {}}

    def save():
        results["by_disps"] = results["by_cycles"][str(args.cycles)]["by_disps"]
        path.write_text(json.dumps(results, indent=1))

    fungi_key = lambda f, b: f
    eff_key = lambda f, b: -torch.where(f > 0, b / f, torch.full_like(f, 1e9))

    def refine(tops, cycles, key):
        scored = [describe(args.length, args.width,
                           improve_order(args.length, args.width, cells, cycles, device, key),
                           cycles, device) for cells in tops[:args.refine_top]]
        return scored

    for m in range(args.min_disps, max_disps + 1):
        start = time.perf_counter()
        if args.exact:
            for k in range(1, args.cycles + 1):
                best, count = exact_search(args.length, args.width, m, k, 20, device, dtype)
                entry = {"layouts_scored": count}
                for name in ("fungi", "efficiency"):
                    entry[f"best_by_{name}"] = [describe(args.length, args.width, torch.tensor(c),
                                                         k, device) for c, _, _ in best[name]]
                results["by_cycles"][str(k)]["by_disps"][str(m)] = entry
            top = entry["best_by_fungi"][0]
            print(f"M={m:2d}: {count:>12,} layouts per cycle count in "
                  f"{time.perf_counter() - start:7.1f}s, best fungi {top['fungi']:.6f}", flush=True)
            save()
            continue
        # The per-cell products need about N x cycles x M numbers per layout, so shrink the chunk
        # for big M instead of running out of memory
        per_layout_bytes = args.length * args.width * args.cycles * m * 8 * 4
        chunk = max(1000, min(args.chunk, int(1.5e9 / per_layout_bytes)))
        first = args.first_k
        if first < 0:
            sets = math.comb(args.length * args.width, m) / len(symmetry_maps(args.length,
                                                                              args.width))
            first = 3
            for k in (4, 5):
                if k < m and sets * math.perm(m, k) <= args.budget:
                    first = k
        if first > 0 and m > first:
            print(f"M={m}: trying every order of the first {first} dispensers", flush=True)
            pool, count = scan_first(args.length, args.width, m, args.cycles, args.top, chunk,
                                     dtype, device, first)
        else:
            pool, count = scan(args.length, args.width, m, args.cycles, args.top, chunk, dtype,
                               device)
        for k in range(1, args.cycles + 1):
            entry = {"position_sets_scored": count}
            entry["best_by_fungi"] = sorted(refine(pool[("fungi", k)][0], k, fungi_key),
                                            key=lambda e: -e["fungi"])
            if k == args.cycles:
                entry["best_by_efficiency"] = sorted(
                    refine(pool[("efficiency", k)][0], k, eff_key),
                    key=lambda e: e["bone_meal_per_fungus"] if e["bone_meal_per_fungus"] is not None
                    else 1e9)
            results["by_cycles"][str(k)]["by_disps"][str(m)] = entry
        best = results["by_cycles"][str(args.cycles)]["by_disps"][str(m)]["best_by_fungi"][0]
        print(f"M={m:2d}: {count:>9,} sets in {time.perf_counter() - start:6.1f}s, best fungi "
              f"{best['fungi']:.4f} after {args.cycles} cycles", flush=True)
        save()


if __name__ == "__main__":
    main()
