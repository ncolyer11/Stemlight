import itertools
from src.assets.data_classes import Dimensions
from typing import (
    List,
    Optional,
    Tuple,
)
from src.assets.constants import UNCLEARED


def remove_duplicates(nested_list):
    """Remove duplicate sublists from a list of sublists of coordinates, keeping their order"""
    # Convert each sublist of coordinates to a tuple of tuples
    unique = dict.fromkeys(tuple(map(tuple, sublist)) for sublist in nested_list)
    # Convert back to a list of lists
    unique_list = [list(map(list, sublist)) for sublist in unique]
    return unique_list


def generate_transformations(coords, s: Dimensions):
    """Generate all reflections, rotations, and permutations of the optimal coordinates"""
    if not coords:
        return []
    alt_coords = []
    l = s.length
    w = s.width
    coords = [[coord.row, coord.col, coord.cleared] for coord in coords]
    for coord in coords:
        transformed_coords = [coord]
        # cs: cleared status
        row, col, cs = coord
        # 180deg rotation
        transformed_coords.append([l-1-row, w-1-col, cs])
        # 90deg ccw and cw rotations are only equivalent for square grids
        if l == w:
            transformed_coords.append([col, l-1-row, cs])
            transformed_coords.append([w-1-col, row, cs])
        for i, sub_coord in enumerate(transformed_coords):
            if i > 3:
                break
            row1 = sub_coord[0]
            col1 = sub_coord[1]
            # Up/down reflection
            transformed_coords.append([row1, w-1-col1, cs])
            # Right/left reflection
            transformed_coords.append([l-1-row1, col1, cs])
        alt_coords.append(transformed_coords)
    alt_placements = []
    # Grab equally transformed sets of coords to group into consecutive sets of alternate optimal coords
    for i in range(len(alt_coords[0])):
        alt_placements.append([coords[i] for coords in alt_coords])

    # Skip if there are more than 8 dispensers as the number of permutations is too high
    if len(coords) > 8:
        return remove_duplicates(alt_placements)
    
    # Generate all permutations of dispenser order including new reflections and rotations
    perms = []
    for placement in alt_placements:
        sub_perms = list(itertools.permutations(placement))
        sub_perms_list = [list(perm) for perm in sub_perms]
        perms.extend(sub_perms_list)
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
    """Return ``(canonical_ordered_key, aligned_placements)`` under the platform's symmetries.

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
    """Return canonical unordered geometry key and aligned ordered list under the platform's symmetries."""
    if not pts:
        return (), []
    aligned = min(_symmetric_views(pts, length, width, blocked), key=lambda view: tuple(sorted(view)))
    return tuple(sorted(aligned)), [[r, c, cs] for r, c, cs in aligned]


def _canonical_d4_layout_key(
    placements, length: int, width: int, blocked=()
) -> Tuple[Tuple[int, int, int], ...]:
    """Return the canonical symmetry orbit key for a firing-ordered layout."""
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
    """Symmetry-canonical key fixing ordered ``pts[:fixed_k]`` and unordered ``pts[fixed_k:]``."""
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
    """Remove symmetry duplicates from layout metrics.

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
