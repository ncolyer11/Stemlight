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
