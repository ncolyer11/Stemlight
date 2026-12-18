"""VRM Decoder: efficiencies are worked out at full precision and rounding is only for display."""
import random
from unittest.mock import MagicMock

import pytest
from litemapy import BlockState, Region, Schematic

from src.ui import vrm_decoder as decoder
from src.core import constants as const
from src.model import heatmap_loader, vrm
from src.core import settings
from src.ui.layer_preview import load_layers

RED = "minecraft:red_concrete"
VRM_BLOCKS = [RED, "minecraft:blue_concrete", "minecraft:cyan_concrete", "minecraft:light_blue_concrete"]
FULL_LAYOUT = "src/assets/full_vrm0_layout.litematic"
# (X, Y, Z) of every block in the encoding volume
VOLUME = [(x, y, z) for x in range(const.NT_MAX_WD) for y in range(const.NT_MAX_HT) for z in range(const.NT_MAX_WD)]


def _encoded(position, blockid):
    x, y, z = position
    return x, y, z, const.NT_MAX_HT - 1 - y, x + const.NT_MAX_WD * z, blockid


def _decode(monkeypatch, encoded_blocks):
    """Decode a layout without the cost of writing it to a .litematic first"""
    monkeypatch.setattr(vrm, "_validate_and_load_encoding_grid", lambda _path: encoded_blocks)
    return vrm.schem_layout_to_efficiency_and_vrms("layout.litematic")


def _efficiencies(out):
    return out.stems_effic, out.shrooms_effic, out.wb_per_fungus


def _shown_at_every_dp(monkeypatch, out):
    """Mount the tool with a decoded layout and pick each Decimal Places setting in turn.
    Returns {dp: (texts of the three efficiency labels, values held by the tool)}"""
    fake_tk = MagicMock()
    labels, menus = [], []

    def _widget(store):
        def _make(*_args, **kwargs):
            widget = MagicMock()
            widget.kwargs = kwargs
            store.append(widget)
            return widget
        return _make

    class _IntVar:
        def __init__(self, value=0):
            self.value = value

        def get(self):
            return self.value

        def set(self, value):
            self.value = value

    fake_tk.Label.side_effect = _widget(labels)
    fake_tk.Menu.side_effect = _widget(menus)
    fake_tk.IntVar = _IntVar
    monkeypatch.setattr(decoder, "tk", fake_tk)
    monkeypatch.setattr(decoder, "get_ui_scale", lambda _w=None: 1.0)
    monkeypatch.setattr(decoder, "create_view_header", MagicMock())
    monkeypatch.setattr(decoder, "_create_menu_bar", MagicMock())
    monkeypatch.setattr(decoder.helpers, "add_global_config_menu", MagicMock())

    view = decoder.mount(MagicMock(), host_window=MagicMock(), saved_state={"values": out})
    # Value labels are created in order: each block's average then its efficiency
    value_labels = [label for label in labels if label.kwargs.get("text") == "—"]
    effic_labels = [value_labels[i] for i in (1, 3, 5)]
    dp_commands = {c.kwargs["value"]: c.kwargs["command"] for m in menus for c in m.add_radiobutton.call_args_list}
    assert sorted(dp_commands) == [1, 2, 3, 4, 5]

    shown = {}
    # Down and back up again, so a value overwritten by its rounded self would be noticed
    for d_p in [5, 4, 3, 2, 1, 2, 3, 4, 5]:
        dp_commands[d_p]()
        texts = tuple(label.configure.call_args.kwargs["text"] for label in effic_labels)
        held = view["get_state"]()["values"]
        assert shown.setdefault(d_p, (texts, held)) == (texts, held)
    return shown


def test_full_layout_is_exactly_100_percent(monkeypatch, tmp_path):
    shipped = vrm.schem_layout_to_efficiency_and_vrms(settings.resource_path(FULL_LAYOUT))
    assert _efficiencies(shipped) == (1.0, 1.0, 1.0)
    for d_p, (texts, _held) in _shown_at_every_dp(monkeypatch, shipped).items():
        assert texts == (f"{100:.{d_p}f}%",) * 3

    # The Rates Calculator decodes the same file to exactly 100% too
    stems, _, _, stem_e, shroom_e, wart_e = vrm.schem_layout_to_rates_data(
        settings.resource_path(FULL_LAYOUT))
    assert stems == pytest.approx(const.AVG_STEMS, abs=1e-12)
    assert (stem_e, shroom_e, wart_e) == pytest.approx((1.0, 1.0, 1.0), abs=1e-12)

    # Filling the positions which never grow anything as well changes nothing, and nor does the order
    region = Region(0, 0, 0, const.NT_MAX_WD, const.NT_MAX_HT, const.NT_MAX_WD)
    for position in VOLUME:
        region[position] = BlockState(RED)
    path = str(tmp_path / "full.litematic")
    Schematic(name="full", regions={"main": region}).save(path)
    assert _efficiencies(vrm.schem_layout_to_efficiency_and_vrms(path)) == (1.0, 1.0, 1.0)
    blocks = [_encoded(position, RED) for position in VOLUME]
    random.Random(0).shuffle(blocks)
    assert _efficiencies(_decode(monkeypatch, blocks)) == (1.0, 1.0, 1.0)


def test_decimal_places_only_change_the_display(monkeypatch):
    rng = random.Random(1)
    out = _decode(monkeypatch, [_encoded(p, rng.choice(VRM_BLOCKS)) for p in rng.sample(VOLUME, 600)])
    original = decoder._unpack_layout_values(out)
    for d_p, (texts, held) in _shown_at_every_dp(monkeypatch, out).items():
        assert held == original
        assert texts == tuple(f"{100 * value:.{d_p}f}%" for value in _efficiencies(out))


def test_random_layouts_never_exceed_100_percent(monkeypatch):
    rng = random.Random(2)
    stems = heatmap_loader.heatmap_array[vrm.STEMS_SHEET_IDX]
    for i in range(200):
        # Half of them are only a few blocks short of full, where going over would happen first
        size = len(VOLUME) - rng.randint(0, 30) if i % 2 else rng.randint(1, len(VOLUME))
        positions = rng.sample(VOLUME, size)
        out = _decode(monkeypatch, [_encoded(p, RED) for p in positions])
        assert all(0.0 <= value <= 1.0 for value in _efficiencies(out))
        # VRM raises wart block yields but can't raise the other two past their maximum
        mixed = _decode(monkeypatch, [_encoded(p, rng.choice(VRM_BLOCKS)) for p in positions])
        assert mixed.stems_effic == out.stems_effic <= 1.0
        assert mixed.shrooms_effic == out.shrooms_effic <= 1.0
        # Stem chances are whole 120ths, adding up to 1105 of them for a full layout
        blocks = [_encoded(p, RED) for p in positions]
        units = sum(round(float(stems[row][col]) * 120) for _x, _y, _z, row, col, _id in blocks)
        assert out.stems_effic == pytest.approx(units / 1105, rel=1e-15)


def test_missing_a_harvestable_block_is_below_100_percent(monkeypatch):
    sheets = heatmap_loader.heatmap_array
    full = [_encoded(p, RED) for p in VOLUME]
    for idx, sheet in enumerate((vrm.STEMS_SHEET_IDX, vrm.SHROOMS_SHEET_IDX, vrm.WARTS_SHEET_IDX)):
        harvestable = [b for b in full if sheets[sheet][b[3]][b[4]] > 0]
        smallest = min(harvestable, key=lambda b: sheets[sheet][b[3]][b[4]])
        out = _decode(monkeypatch, [b for b in full if b != smallest])
        assert _efficiencies(out)[idx] < 1.0


def test_only_wart_blocks_can_beat_a_full_layout_using_vrm(monkeypatch):
    """Efficiency is relative to harvesting everything without VRM, so VRM positions can go over."""
    out = _decode(monkeypatch, [_encoded(p, "minecraft:blue_concrete") for p in VOLUME])
    assert (out.stems_effic, out.shrooms_effic) == (1.0, 1.0)
    assert out.wb_per_fungus == pytest.approx(1.571749211361, rel=1e-6)


def test_layout_preview_layers_count_up_from_the_nylium(tmp_path):
    region = Region(0, 0, 0, 7, 28, 7)
    region[3, 0, 3] = BlockState("minecraft:crimson_nylium")
    region[2, 6, 5] = BlockState(RED)
    path = str(tmp_path / "layout.litematic")
    region.as_schematic().save(path)

    layers = load_layers(path)
    assert len(layers) == const.NT_MAX_HT
    assert {i: layer for i, layer in enumerate(layers) if layer} == {5: {(2, 5): RED}}
    assert load_layers("") == load_layers(str(tmp_path / "missing.litematic")) == []


def test_unreadable_litematic_gives_one_friendly_error(tmp_path):
    junk = tmp_path / "junk.litematic"
    junk.write_bytes(b"hello, not a schematic")
    with pytest.raises(vrm.SchematicLoadError, match="isn't a valid .litematic schematic"):
        vrm.schem_layout_to_efficiency_and_vrms(str(junk))
    with pytest.raises(vrm.SchematicLoadError, match="isn't a valid .litematic schematic"):
        vrm.schem_layout_to_rates_data(str(junk))
