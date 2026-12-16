"""Tests for the heatmap preview: figure layout, cube-shaped 3D blocks and in-place slice updates."""

import numpy as np
import pytest

from src.ui.common import helpers
from src.core.constants import CLEARED, CRIMSON, SOLVER_KIRKWOOD, UNCLEARED
from src.core.data_classes import Dimensions, Dispenser, PlayerlessCore
from src.ui.playerless.heatmap_preview import (
    _apply_slice,
    _layout_figure,
    build_heatmap_preview_figure,
    compute_heatmap_preview_data,
)

FigureCanvasAgg = pytest.importorskip("matplotlib.backends.backend_agg").FigureCanvasAgg


def _layout(length=5, width=4, dispensers=True):
    disps = [Dispenser(0, 0, 0, UNCLEARED), Dispenser(length - 1, width - 1, 1, CLEARED)] if dispensers else []
    return PlayerlessCore(
        num_disps=len(disps),
        disp_coords=disps,
        size=Dimensions(length, width),
        nylium_type=CRIMSON,
        cycles=2,
        blocked_blocks=[],
        wb_per_fungus=50.0,
        blast_chamber_effic=0.85,
        run_time=10,
        additional_property=False,
        solver_type=SOLVER_KIRKWOOD,
    )


def _pixels(fig):
    fig.canvas.draw()
    return np.asarray(fig.canvas.buffer_rgba()).copy()


def _figure(data, size=None, **kwargs):
    fig = build_heatmap_preview_figure(data, **kwargs)
    FigureCanvasAgg(fig)
    if size is not None:
        fig.set_size_inches(size[0] / fig.dpi, size[1] / fig.dpi)
        _layout_figure(fig)
        _apply_slice(fig, kwargs.get("active_slice_ix"))
    return fig


def test_3d_blocks_are_cubes():
    fig = _figure(compute_heatmap_preview_data(_layout(11, 3)))
    ax3d = fig._stemlight.ax3d
    spans = [np.ptp(limits) for limits in (ax3d.get_xlim3d(), ax3d.get_ylim3d(), ax3d.get_zlim3d())]
    per_block = np.asarray(ax3d.get_box_aspect()) / spans
    assert per_block == pytest.approx([per_block[0]] * 3)


def test_in_place_slice_updates_match_a_fresh_build():
    data = compute_heatmap_preview_data(_layout())
    reused = _figure(data)
    for ix in (0, 10, None):
        fresh = _figure(data, active_slice_ix=ix)
        _apply_slice(reused, ix)
        assert np.array_equal(_pixels(reused), _pixels(fresh)), ix


def test_figure_text_stays_inside_and_clear_of_the_colour_bar(monkeypatch):
    """Checked at the tightest case: a small window with the large font."""
    size = (870, 450)
    monkeypatch.setattr(helpers, "_font_size_preset", "large")
    fig = _figure(compute_heatmap_preview_data(_layout(11, 11)), size=size)
    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    refs = fig._stemlight
    ax3d = refs.ax3d

    def _extent(artist):
        return artist.get_window_extent(renderer)

    titles = [*refs.header, refs.title3d, refs.ax_top.title, refs.ax_slice.title, refs.ax_prof.title]
    labels = [axis.label for ax in (refs.ax_top, refs.ax_slice, refs.ax_prof) for axis in (ax.xaxis, ax.yaxis)]
    labels_3d = [axis.label for axis in (ax3d.xaxis, ax3d.yaxis, ax3d.zaxis) if axis.label.get_text()]
    bar_label = refs.cbar.ax.xaxis.label
    for artist in [*titles, *labels, *labels_3d, bar_label]:
        box = _extent(artist)
        assert box.x0 >= -1 and box.y0 >= -1, artist.get_text()
        assert box.x1 <= size[0] + 1 and box.y1 <= size[1] + 1, artist.get_text()
    for i, first in enumerate(titles + labels):
        for second in (titles + labels)[i + 1:]:
            assert not _extent(first).overlaps(_extent(second)), (first.get_text(), second.get_text())

    bar_top = refs.cbar.ax.get_window_extent(renderer).y1
    for artist in [*labels_3d, refs.title3d]:
        assert _extent(artist).y0 > bar_top, artist.get_text()
    if refs.empty_note is not None:
        assert not _extent(refs.empty_note).overlaps(_extent(refs.title3d))


def test_view_zoom_scales_the_projected_box_and_survives_a_rebuild():
    from mpl_toolkits.mplot3d import proj3d

    from src.ui.playerless.heatmap_preview import set_view_zoom

    data = compute_heatmap_preview_data(_layout())
    fig = build_heatmap_preview_figure(data)
    ax = fig._stemlight.ax3d
    corners = np.array([(x, y, z) for x in ax.get_xlim3d() for y in ax.get_ylim3d() for z in ax.get_zlim3d()]).T

    def extent():
        xs, _, _ = proj3d.proj_transform(*corners, ax.get_proj())
        return np.ptp(xs)

    fitted = extent()
    assert set_view_zoom(fig, 2.0) == 2.0
    assert 1.7 * fitted < extent() < 2.3 * fitted  # perspective keeps it from being exactly double
    assert set_view_zoom(fig, 100.0) == 8.0  # limited
    rebuilt = build_heatmap_preview_figure(data, fig=fig, zoom=2.0)
    assert rebuilt._stemlight.view_zoom == 2.0
