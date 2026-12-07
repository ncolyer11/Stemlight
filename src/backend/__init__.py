"""A program that helps calculate the optimal position to place n dispensers on a custom size grid of nylium"""

from .foliage import (
    selection_chance,
    calculate_distribution,
    generate_foliage,
    get_totals,
    calculate_fungus_distribution,
    calc_huge_fungus_distribution,
)
from .estimates import (
    _format_eval_duration,
    estimate_solver_compute_info,
    recommended_anneal_seconds,
    estimate_optimiser_compute_info,
    _estimate_bm_window_cached,
    estimate_bm_efficiency_window,
)
from .heatmaps import (
    compute_custom_heatmap_grids,
    _HEATMAP_KERNEL_XZY,
)
from .symmetry import (
    remove_duplicates,
    generate_transformations,
    _normalize_placements,
    _align_and_key_d4,
    _align_and_key_geom_d4,
    _canonical_d4_layout_key,
    _canonical_simplified_key_d4,
    filter_unique_d4_layouts,
)
from .discovery import (
    compute_fixed_firing_prefix,
    collect_viable_coords,
    discover_optimal_layouts,
    output_viable_coords,
    export_alt_placements,
)
from .constants import (
    NULL_TIME,
)
