import src.assets.helpers as _helpers_mod
from src.assets import i18n
import tkinter as tk
from src.assets.constants import (
    SOLVER_DISPLAY_NAMES,
    SOLVER_EXACT,
    SOLVER_KIRKWOOD,
    SOLVER_LIGHT,
)
from tkinter import messagebox
from .constants import (
    _CLEARING_NOTE,
    _INFO_MESSAGE,
)


class HelpMixin:
    def _show_help(self, title: str, message: str):
        def _open():
            if self._cleaned_up:
                return
            help_fn = getattr(_helpers_mod, "show_help_dialog", None)
            if callable(help_fn):
                help_fn(title, message, parent=self.host_window, width=600)
            else:
                messagebox.showinfo(title, message, icon="info", parent=self.host_window)

        if isinstance(self.host_window, tk.Misc):
            try:
                self.host_window.after(15, _open)
                return
            except Exception:
                pass
        _open()

    def show_info_message(self):
        self._show_help("Information", _INFO_MESSAGE + "\n\n" + _CLEARING_NOTE)

    def show_use_message(self):
        self._show_help(
            "How to Use this Tool",
            "Each playerless nether tree farm core uses a platform of nylium with 1 or more dispensers.\n\n"
            "1. Set Length, Width, and Cycles using the - / + buttons or text boxes.\n"
            "2. Left-click tiles to place dispensers (in firing order) and check live outputs on the right. "
            "Click a placed dispenser's bottom-right order number to swap firing order.\n"
            "3. Choose Foliage Model "
            f"({i18n.tr(SOLVER_DISPLAY_NAMES[SOLVER_KIRKWOOD])}, {i18n.tr(SOLVER_DISPLAY_NAMES[SOLVER_LIGHT])}, or "
            f"{i18n.tr(SOLVER_DISPLAY_NAMES[SOLVER_EXACT])}) and Optimiser Mode "
            "(Exact Branch-and-Bound, Simulated Annealing, or Exact Brute Force) before clicking Optimise.\n"
            "4. Use Pause / Resume or Cancel while optimising, and adjust Config -> Decimal Places (1-5) at any time.",
        )

    def show_advanced_features(self):
        self._show_help(
            "Advanced Features",
            "Middle-click or Ctrl+Left-click a dispenser to toggle a clearing dispenser, or on nylium to toggle a blocked block.\n\n"
            "Right-click any tile to inspect block and dispenser stats.\n\n"
            "Click the bottom-right corner badge of a placed dispenser (when 2+ dispensers are placed) to swap its firing order.\n\n"
            "Shift-click Reset Grid (or use Reset All) to restore Crimson defaults.\n\n"
            "Shift-click Export YAML / Import YAML to copy or paste layout YAML via clipboard.\n\n"
            "Double-click the Bone Meal / Fungus or Blast Chamber Eff. slider to reset it to its default.",
        )
