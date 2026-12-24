from src.core import constants as _constants
import src.ui.common.helpers as _helpers_mod
from src import i18n
import tkinter as tk
from src.core.constants import (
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

LOCK_HELP = (
    "Shift-click a placed dispenser to lock it. It goes from Unlocked to Position Locked (outline padlock) to "
    "Fully Locked (solid padlock) and back. A Position Locked dispenser stays on its block, but its firing order "
    "(and its cleared state, when cleared dispensers are searched) can still change. A Fully Locked one keeps its "
    "block and its cleared state, and only its firing order can change."
)
RANGE_HELP = (
    "Dispenser range searches every number of dispensers from the first value to the second and keeps the one "
    "best layout. It can't start below the number of locked dispensers."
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
        self._show_help("Information", i18n.tr(_INFO_MESSAGE) + "\n\n" + i18n.tr(_CLEARING_NOTE))  # (each part has its own translation)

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
            "(Branch-and-Bound (Exact), Simulated Annealing, or Brute Force) before clicking Optimise.\n"
            "4. Use Pause / Resume or Cancel while optimising, and adjust View -> Decimal Places (1-5) at any time.",
        )

    def show_gpu_help(self):
        self._show_help(
            "What Does the GPU Do?",
            'Optimise looks for the dispenser positions and firing order that grow the most fungi. Even a small platform has millions of possible layouts, and each has to be worked out separately.\n\n'
            'Normally your processor (CPU) does this on a handful of cores. A graphics card (GPU) has thousands of small cores that can do the same sum on many layouts at once, so the Research Edition can hand it that part of the work.\n\n'
            'The GPU scores every firing order for a large batch of dispenser positions together, using fast, slightly rounded numbers. The CPU then works out the few best again at full precision, so you get the same answer as without the GPU, only sooner on large searches.\n\n'
            'It is used on large searches with Branch-and-Bound (Exact) or Brute Force, with the Light or Kirkwood foliage model and 2 to 10 dispensers (on Warped nylium, Brute Force only). Blocked blocks, cleared dispensers and the model options are all supported. Exact Tracking and Simulated Annealing run on the CPU as usual.\n\n'
            "You need an NVIDIA graphics card and the Research Edition, and can turn it on or off with Config -> Use NVIDIA GPU. If the GPU can't be used, the progress line says why for a few seconds and the search carries on with the CPU.",
        )

    def show_advanced_features(self):
        message = self._advanced_features_text()
        if self._features_on():  # each part is translated on its own, as the catalogues hold these separately
            message = i18n.tr(message) + "\n\n" + i18n.tr(LOCK_HELP) + "\n\n" + i18n.tr(RANGE_HELP)
        self._show_help("Advanced Features", message)

    @staticmethod
    def _advanced_features_text() -> str:
        return (
            "Middle-click or Ctrl+Left-click a dispenser to toggle a clearing dispenser, or on nylium to toggle a blocked block.\n\n"
            "A cleared dispenser inside the platform only produces foliage. One on the edge also grows fungi "
            "(40% per cycle) and a grown stem jams it. Details are under Help -> What's this Tool For?\n\n"
            + (
                "With 2+ cycles, switch on the No-clear brush under the grid (or Alt+click a tile) and click or drag over blocks "
                "that can't support a cleared dispenser to mark them. All three optimisers then never clear a dispenser "
                "there.\n\n" if _constants.FEATURES_V1_1 else ""
            ) +
            "Right-click any tile to inspect block and dispenser stats.\n\n"
            "Click the bottom-right corner badge of a placed dispenser (when 2+ dispensers are placed) to swap its firing order.\n\n"
            "Shift-click Reset Grid (or use Reset All) to restore Crimson defaults.\n\n"
            "Shift-click Export YAML / Import YAML to copy or paste layout YAML via clipboard.\n\n"
            "Double-click the Min. Net Bone Meal or Blast Chamber Eff. slider to reset it to its default."
        )
