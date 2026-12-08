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


def _align_and_key_d4(
    pts: List[Tuple[int, int, int]], length: int, width: int
) -> Tuple[Tuple[Tuple[int, int, int], ...], list]:
    """Return ``(canonical_ordered_key, aligned_placements)`` under D4/D2 symmetry.

    ``canonical_ordered_key`` deduplicates D4/D2-equivalent firing-ordered layouts, while
    ``aligned_placements`` applies the first symmetry transform that minimises the
    unordered ``(row, col, cleared)`` geometry so differing firing orders share one orientation.
    """
    if not pts:
        return (), []

    sym_count = 8 if length == width else 4
    l_max = length - 1
    w_max = width - 1
    best_ordered_key: Optional[Tuple[Tuple[int, int, int], ...]] = None
    best_geom_key: Optional[Tuple[Tuple[int, int, int], ...]] = None
    best_aligned: Optional[List[Tuple[int, int, int]]] = None

    for sym_id in range(sym_count):
        if sym_id == 0:
            transformed = pts
        elif sym_id == 1:
            transformed = [(l_max - r, c, cs) for r, c, cs in pts]
        elif sym_id == 2:
            transformed = [(r, w_max - c, cs) for r, c, cs in pts]
        elif sym_id == 3:
            transformed = [(l_max - r, w_max - c, cs) for r, c, cs in pts]
        elif sym_id == 4:
            transformed = [(c, r, cs) for r, c, cs in pts]
        elif sym_id == 5:
            transformed = [(c, l_max - r, cs) for r, c, cs in pts]
        elif sym_id == 6:
            transformed = [(w_max - c, r, cs) for r, c, cs in pts]
        else:
            transformed = [(w_max - c, l_max - r, cs) for r, c, cs in pts]

        ordered_key = tuple(transformed)
        if best_ordered_key is None or ordered_key < best_ordered_key:
            best_ordered_key = ordered_key

        geom_key = tuple(sorted(transformed))
        if best_geom_key is None or geom_key < best_geom_key:
            best_geom_key = geom_key
            best_aligned = transformed

    aligned_list = [[r, c, cs] for r, c, cs in (best_aligned if best_aligned is not None else pts)]
    return best_ordered_key if best_ordered_key is not None else (), aligned_list


def _align_and_key_geom_d4(
    pts: List[Tuple[int, int, int]], length: int, width: int
) -> Tuple[Tuple[Tuple[int, int, int], ...], list]:
    """Return canonical unordered geometry key and aligned ordered list under D4/D2 symmetry."""
    if not pts:
        return (), []
    sym_count = 8 if length == width else 4
    l_max = length - 1
    w_max = width - 1
    best_geom_key: Optional[Tuple[Tuple[int, int, int], ...]] = None
    best_aligned: Optional[List[Tuple[int, int, int]]] = None
    for sym_id in range(sym_count):
        if sym_id == 0:
            transformed = pts
        elif sym_id == 1:
            transformed = [(l_max - r, c, cs) for r, c, cs in pts]
        elif sym_id == 2:
            transformed = [(r, w_max - c, cs) for r, c, cs in pts]
        elif sym_id == 3:
            transformed = [(l_max - r, w_max - c, cs) for r, c, cs in pts]
        elif sym_id == 4:
            transformed = [(c, r, cs) for r, c, cs in pts]
        elif sym_id == 5:
            transformed = [(c, l_max - r, cs) for r, c, cs in pts]
        elif sym_id == 6:
            transformed = [(w_max - c, r, cs) for r, c, cs in pts]
        else:
            transformed = [(w_max - c, l_max - r, cs) for r, c, cs in pts]
        geom_key = tuple(sorted(transformed))
        if best_geom_key is None or geom_key < best_geom_key:
            best_geom_key = geom_key
            best_aligned = transformed
    aligned_list = [[r, c, cs] for r, c, cs in (best_aligned if best_aligned is not None else pts)]
    return best_geom_key if best_geom_key is not None else (), aligned_list


def _canonical_d4_layout_key(
    placements, length: int, width: int
) -> Tuple[Tuple[int, int, int], ...]:
    """Return the canonical D4 (square) or D2 (rectangular) orbit key for a firing-ordered layout."""
    pts = _normalize_placements(placements)
    ordered_key, _ = _align_and_key_d4(pts, length, width)
    return ordered_key


def _canonical_simplified_key_d4(
    pts: List[Tuple[int, int, int]],
    fixed_k: int,
    length: int,
    width: int,
) -> tuple:
    """Return D4/D2 canonical key fixing ordered ``pts[:fixed_k]`` and unordered ``pts[fixed_k:]``."""
    if not pts:
        return (0, (), ())
    m = len(pts)
    k = max(0, min(m, int(fixed_k)))
    sym_count = 8 if length == width else 4
    l_max = length - 1
    w_max = width - 1
    best_key = None
    for sym_id in range(sym_count):
        if sym_id == 0:
            transformed = pts
        elif sym_id == 1:
            transformed = [(l_max - r, c, cs) for r, c, cs in pts]
        elif sym_id == 2:
            transformed = [(r, w_max - c, cs) for r, c, cs in pts]
        elif sym_id == 3:
            transformed = [(l_max - r, w_max - c, cs) for r, c, cs in pts]
        elif sym_id == 4:
            transformed = [(c, r, cs) for r, c, cs in pts]
        elif sym_id == 5:
            transformed = [(c, l_max - r, cs) for r, c, cs in pts]
        elif sym_id == 6:
            transformed = [(w_max - c, r, cs) for r, c, cs in pts]
        else:
            transformed = [(w_max - c, l_max - r, cs) for r, c, cs in pts]
        key = (k, tuple(transformed[:k]), tuple(sorted(transformed[k:])))
        if best_key is None or key < best_key:
            best_key = key
    return best_key if best_key is not None else (0, (), ())


def filter_unique_d4_layouts(
    metrics: List[Tuple[float, float, list]],
    size: Dimensions,
) -> List[Tuple[float, float, list]]:
    """Remove D4 (square) or D2 (rectangular) symmetry duplicates from layout metrics.

    Aligns layouts sharing the same physical block geometry (up to symmetry) to one canonical
    board orientation so entries differing only in firing order orient identically, while
    preserving cleared status and deduplicating symmetry-equivalent firing orders in O(N) time.
    """
    seen = set()
    unique: List[Tuple[float, float, list]] = []
    length, width = size.length, size.width
    for fungi, bm, placements in metrics:
        pts = _normalize_placements(placements)
        key, aligned = _align_and_key_d4(pts, length, width)
        if key not in seen:
            seen.add(key)
            unique.append((fungi, bm, aligned))
    return unique
