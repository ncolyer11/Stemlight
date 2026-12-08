"""Shared pytest setup: let the non-GUI modules import on machines without a display or tkinter."""
import sys
from pathlib import Path
from unittest.mock import MagicMock

import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

for name in ("tkinter", "tkinter.font", "tkinter.messagebox", "tkinter.filedialog", "tkinter.ttk"):
    try:
        __import__(name)
    except Exception:
        sys.modules[name] = MagicMock()


@pytest.fixture(autouse=True)
def _isolated_outputs_dir(monkeypatch, tmp_path):
    """Keep generated files out of the repo's outputs/ folder."""
    from src.assets import helpers

    monkeypatch.setattr(helpers, "OUTPUTS_ROOT", tmp_path / "outputs")


@pytest.fixture(autouse=True)
def _default_foliage_collection(monkeypatch):
    """Ignore the developer's saved foliage collection percentage."""
    from src.assets import helpers

    monkeypatch.setattr(helpers, "_foliage_collection_effic", helpers.FOLIAGE_COLLECTION_EFFIC)


_chart_images = {}


@pytest.fixture(autouse=True)
def _decode_each_chart_once(monkeypatch):
    """Chart Viewer tests mount the gallery several times; decoding the 20 PNGs once is enough."""
    from src import Chart_Display

    real = Chart_Display._load_scaled

    def _cached(path, max_w, max_h):
        key = (path, max_w, max_h)
        if key not in _chart_images:
            _chart_images[key] = real(path, max_w, max_h)
        return _chart_images[key]

    monkeypatch.setattr(Chart_Display, "_load_scaled", _cached)


@pytest.fixture(autouse=True)
def _no_side_button_polling(monkeypatch):
    """Windows polls the mouse on a timer, which a fake Tk running timers at once would recurse on."""
    import Main_Menu

    monkeypatch.setattr(Main_Menu.MainMenuApp, "_poll_side_buttons", lambda _self: None)
