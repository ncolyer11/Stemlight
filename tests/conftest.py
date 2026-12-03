"""Shared pytest setup: let the non-GUI modules import on machines without a display or tkinter."""
import sys
from pathlib import Path
from unittest.mock import MagicMock

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

for name in ("tkinter", "tkinter.font", "tkinter.messagebox", "tkinter.filedialog", "tkinter.ttk"):
    try:
        __import__(name)
    except Exception:
        sys.modules[name] = MagicMock()
