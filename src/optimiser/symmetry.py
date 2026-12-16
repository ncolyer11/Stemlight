import itertools
from src.core.data_classes import Dimensions
from typing import (
    List,
    Optional,
    Tuple,
)
from src.core.constants import UNCLEARED


def remove_duplicates(nested_list):
    """Remove duplicate sublists from a list of sublists of coordinates, keeping their order"""
    # Convert each sublist of coordinates to a tuple of tuples
    unique = dict.fromkeys(tuple(map(tuple, sublist)) for sublist in nested_list)
    # Convert back to a list of lists
    unique_list = [list(map(list, sublist)) for sublist in unique]
    return unique_list


def generate_transformations(coords, s: Dimensions, blocked=()):
    """[P2 Thm. 7.1 (thm:sym_blocked)] Generate all reflections, rotations, and permutations of the optimal coordinates.

    Only the rotations and reflections that leave the blocked blocks where they were are used: any
    other would move dispensers onto them, or to a layout on a different platform."""
    if not coords:
        return []
    placements = [[list(pt) for pt in view]
                  for view in _symmetric_views(_normalize_placements(coords), s.length, s.width, blocked)]

    # [Heuristic — non-paper] Skip if there are more than 8 dispensers as the number of permutations is too high
    if len(coords) > 8:
        return remove_duplicates(placements)

    # Generate all permutations of dispenser order including new reflections and rotations
    perms = []
    for placement in placements:
        perms.extend(list(perm) for perm in itertools.permutations(placement))
    # Remove duplicate permutations to lower computation time
    return remove_duplicates(perms)


def _normalize_placements(placements) -> List[Tuple[int, int, int]]:
    """Normalize dispenser placements to ``[(row, col, cleared), ...]`` in firing order."""
    pts: List[Tuple[int, int, int]] = []
    for pos in placements:
        if hasattr(pos, "row"):
            pts.append((int(pos.row), int(pos.col), int(pos.cleared)))
        else:
            pts.append((int(pos[0]), int(pos[1]), int(pos[2]) if len(pos) > 2 else int(UNCLEARED)))
    return pts


def _symmetric_views(pts, length: int, width: int, blocked=()) -> list:
    """``pts`` under each rotation and reflection that leaves the platform as it was, identity first.

    [P2 Thm. 7.1 (thm:sym_blocked)] G_B: the D4 (square) or D2 symmetries with tau(B) = B. Cleared state moves
    with each cell, so equal views share F and B_raw (equivariance, part 1).

    A blocked block is part of the platform, so a symmetry only counts if it maps the blocked blocks
    onto each other: otherwise the mirrored layout is a different one with a different score.
    """
    l_max, w_max = length - 1, width - 1
    moves = [
        lambda r, c: (r, c),
        lambda r, c: (l_max - r, c),
        lambda r, c: (r, w_max - c),
        lambda r, c: (l_max - r, w_max - c),
    ]
    if length == width:
        moves += [
            lambda r, c: (c, r),
            lambda r, c: (c, l_max - r),
            lambda r, c: (w_max - c, r),
            lambda r, c: (w_max - c, l_max - r),
        ]
    walls = {(int(r), int(c)) for r, c in blocked if 0 <= r < length and 0 <= c < width}
    return [
        [(*move(r, c), cs) for r, c, cs in pts]
        for move in moves
        if all(move(r, c) in walls for r, c in walls)
    ]


def _align_and_key_d4(
    pts: List[Tuple[int, int, int]], length: int, width: int, blocked=()
) -> Tuple[Tuple[Tuple[int, int, int], ...], list]:
    """[P2 Thm. 7.1 (thm:sym_blocked)] Return ``(canonical_ordered_key, aligned_placements)`` under the platform's symmetries.

    ``canonical_ordered_key`` deduplicates equivalent firing-ordered layouts, while
    ``aligned_placements`` applies the first symmetry that minimises the unordered
    ``(row, col, cleared)`` geometry so differing firing orders share one orientation.
    """
    if not pts:
        return (), []
    views = _symmetric_views(pts, length, width, blocked)
    ordered_key = min(tuple(view) for view in views)
    aligned = min(views, key=lambda view: tuple(sorted(view)))
    return ordered_key, [[r, c, cs] for r, c, cs in aligned]


def _align_and_key_geom_d4(
    pts: List[Tuple[int, int, int]], length: int, width: int, blocked=()
) -> Tuple[Tuple[Tuple[int, int, int], ...], list]:
    """[P2 Thm. 7.1 (thm:sym_blocked)] Return canonical unordered geometry key and aligned ordered list under the platform's symmetries."""
    if not pts:
        return (), []
    aligned = min(_symmetric_views(pts, length, width, blocked), key=lambda view: tuple(sorted(view)))
    return tuple(sorted(aligned)), [[r, c, cs] for r, c, cs in aligned]


def _canonical_d4_layout_key(
    placements, length: int, width: int, blocked=()
) -> Tuple[Tuple[int, int, int], ...]:
    """[P2 Thm. 7.1 (thm:sym_blocked)] Return the canonical symmetry orbit key for a firing-ordered layout."""
    pts = _normalize_placements(placements)
    ordered_key, _ = _align_and_key_d4(pts, length, width, blocked)
    return ordered_key


def _canonical_simplified_key_d4(
    pts: List[Tuple[int, int, int]],
    fixed_k: int,
    length: int,
    width: int,
    blocked=(),
) -> tuple:
    """[P2 Thm. 7.1 (thm:sym_blocked)] Symmetry-canonical key fixing ordered ``pts[:fixed_k]`` and unordered ``pts[fixed_k:]``."""
    if not pts:
        return (0, (), ())
    k = max(0, min(len(pts), int(fixed_k)))
    return min(
        (k, tuple(view[:k]), tuple(sorted(view[k:])))
        for view in _symmetric_views(pts, length, width, blocked)
    )


def filter_unique_d4_layouts(
    metrics: List[Tuple[float, float, list]],
    size: Dimensions,
    blocked=(),
) -> List[Tuple[float, float, list]]:
    """Remove symmetry duplicates from layout metrics, one per G_B orbit [P2 Thm. 7.1 (thm:sym_blocked)].

    Aligns layouts sharing the same physical block geometry (up to symmetry) to one canonical
    board orientation so entries differing only in firing order orient identically, while
    preserving cleared status and deduplicating symmetry-equivalent firing orders in O(N) time.
    """
    seen = set()
    unique: List[Tuple[float, float, list]] = []
    length, width = size.length, size.width
    for fungi, bm, placements in metrics:
        pts = _normalize_placements(placements)
        key, aligned = _align_and_key_d4(pts, length, width, blocked)
        if key not in seen:
            seen.add(key)
            unique.append((fungi, bm, aligned))
    return unique
