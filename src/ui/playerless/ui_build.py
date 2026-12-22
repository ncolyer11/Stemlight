import tkinter as tk
from typing import Optional
from src.ui.common.helpers import ToolTip, create_view_header
from src.ui.common import colours
from tkinter import ttk
from .constants import (
    right_pane_width,
    CARD_BG,
    CARD_BORDER,
    DISABLED_FG,
)


class UIBuildMixin:
    def _configure_ttk_styles(self):
        try:
            style = ttk.Style(self.host_window)
            try:
                existing_elems = set(style.element_names())
            except Exception:
                existing_elems = set()
            # Use clam elements for Stemlight.TCombobox so Windows native theme doesn't force a white background,
            # without mutating the process-wide ttk theme via style.theme_use("clam").
            try:
                if "Stemlight.Combobox.field" not in existing_elems:
                    style.element_create("Stemlight.Combobox.field", "from", "clam", "Combobox.field")
                if "Stemlight.Combobox.downarrow" not in existing_elems:
                    style.element_create("Stemlight.Combobox.downarrow", "from", "clam", "Combobox.downarrow")
                style.layout(
                    "Stemlight.TCombobox",
                    [
                        (
                            "Stemlight.Combobox.field",
                            {
                                "sticky": "nswe",
                                "children": [
                                    ("Stemlight.Combobox.downarrow", {"side": "right", "sticky": "ns"}),
                                    (
                                        "Combobox.padding",
                                        {
                                            "expand": "1",
                                            "sticky": "nswe",
                                            "children": [
                                                ("Combobox.textarea", {"sticky": "nswe"}),
                                            ],
                                        },
                                    ),
                                ],
                            },
                        )
                    ],
                )
            except Exception:
                pass
            style.configure(
                "Stemlight.TCombobox",
                fieldbackground=colours.bg_widget,
                background=colours.dark_blue_grey,
                foreground=colours.fg,
                arrowcolor=colours.fg,
                bordercolor=colours.bg_widget,
                lightcolor=colours.bg_widget,
                darkcolor=colours.bg_widget,
                selectbackground=colours.bg_widget,
                selectforeground=colours.fg,
            )
            style.map(
                "Stemlight.TCombobox",
                fieldbackground=[
                    ("disabled", colours.off_black),
                    ("readonly", colours.bg_widget),
                    ("active", colours.bg_widget),
                ],
                foreground=[("disabled", DISABLED_FG), ("readonly", colours.fg), ("active", colours.fg)],
                background=[
                    ("disabled", colours.off_black),
                    ("active", "#3A4E61"),
                    ("readonly", colours.dark_blue_grey),
                ],
                selectbackground=[("readonly", colours.bg_widget)],
                selectforeground=[("readonly", colours.fg)],
            )
            try:
                self.host_window.option_add("*TCombobox*Listbox.background", colours.bg_widget)
                self.host_window.option_add("*TCombobox*Listbox.foreground", colours.fg)
                self.host_window.option_add("*TCombobox*Listbox.selectBackground", colours.dark_blue_grey)
                self.host_window.option_add("*TCombobox*Listbox.selectForeground", colours.fg)
                self.host_window.option_add("*TCombobox*Listbox.font", self._scaled_font("Segoe UI", 9))
            except Exception:
                pass
            style.configure(
                "Stemlight.Horizontal.TProgressbar",
                troughcolor=colours.bg,
                background=colours.crimson,
                bordercolor=colours.bg_widget,
                lightcolor=colours.crimson,
                darkcolor=colours.crimson,
                thickness=max(10, int(round(12 * self.ui_scale))),
            )
        except Exception:
            pass

    @staticmethod
    def _wrap_to_width(label):
        """Let a label that fills its row wrap at that width, not at a fixed one."""
        label.bind("<Configure>", lambda e: label.configure(wraplength=max(1, e.width - 8)), add="+")

    @staticmethod
    def _flow_row(frame, items, gap_x, gap_y, right_items=(), pad_x=0, pad_y=0, squeeze=False):
        """Lay the widgets out left to right and wrap onto further lines when the row is too narrow.

        Unlike a packed row this asks for almost no width, so the window can shrink without
        clipping the last buttons. right_items sit at the right edge of the last line. With ``squeeze`` the items are
        buttons, and they lose some of the space around their text (as in long translations) before the row wraps.
        """
        frame.configure(padx=0, pady=0, width=1, height=1)
        frame.pack_propagate(False)
        frame.pack_configure(padx=pad_x, pady=pad_y)
        state = {"sig": None}
        roomy = [int(str(w.cget("padx"))) for w in items] if squeeze else []

        def fit(avail):
            """Give the buttons the most padding that keeps them on one line, then narrow the gaps, or leave it all
            as it was if that isn't enough. Returns the gap to use."""
            bare = sum(w.winfo_reqwidth() - 2 * int(str(w.cget("padx"))) for w in items)
            tries = [(gap_x, less) for less in range(max(roomy))]
            tries += [(gap, max(roomy)) for gap in range(gap_x, min(2, gap_x) - 1, -1)]
            for gap, less in tries:
                pads = [max(min(1, full), full - less) for full in roomy]
                if bare + 2 * sum(pads) + gap * (len(items) - 1) <= avail:
                    break
            else:
                gap, pads = gap_x, roomy
            for w, pad in zip(items, pads):
                if int(str(w.cget("padx"))) != pad:
                    w.configure(padx=pad)
            return gap

        def layout(_event=None):
            avail = frame.winfo_width()
            gap = fit(avail) if roomy and avail > 1 else gap_x
            sizes = [(w, w.winfo_reqwidth(), w.winfo_reqheight()) for w in (*items, *right_items)]
            sig = (avail, gap, tuple(sizes[i][1:] for i in range(len(sizes))))
            if avail <= 1 or sig == state["sig"]:
                return
            state["sig"] = sig
            x = y = row_h = 0
            for w, rw, rh in sizes[:len(items)]:
                if x and x + rw > avail:
                    x, y, row_h = 0, y + row_h + gap_y, 0
                w.place(x=x, y=y)
                x += rw + gap
                row_h = max(row_h, rh)
            right = sizes[len(items):]
            right_w = sum(rw for _w, rw, _rh in right) + gap_x * max(0, len(right) - 1)
            if right and x and x - gap_x + gap_x + right_w > avail:
                x, y, row_h = 0, y + row_h + gap_y, 0
            rx = max(0, avail - right_w)
            for w, rw, rh in right:
                w.place(x=rx, y=y)
                rx += rw + gap_x
                row_h = max(row_h, rh)
            frame.configure(height=y + row_h)

        frame.bind("<Configure>", layout, add="+")
        for w in (*items, *right_items):
            w.bind("<Configure>", layout, add="+")
        frame.after_idle(layout)

    def _build_ui(self):
        self.container.configure(bg=colours.bg)
        header = create_view_header(
            self.container,
            "Playerless Core Tools",
            on_back=self.on_back,
            bar_bg=CARD_BG,
            border_bg=CARD_BORDER,
            fg=colours.fg,
            btn_bg=colours.bg_widget,
        )
        header.pack(fill=tk.X, padx=self._pad(8), pady=(self._pad(6), self._pad(4)))

        # Quick file actions on the right of the header bar
        for attr_name, text, cmd in [
            ("reset_all_btn", "Reset All", lambda: self.reset_all()),
            ("export_schematic_btn", "Export Schematic", self.export_schematic),
            ("export_yaml_btn", "Export YAML", self.export_layout),
            ("import_yaml_btn", "Import YAML", self.import_layout),
        ]:
            btn = tk.Button(
                header,
                text=text,
                command=cmd,
                bg=colours.bg_widget,
                fg=colours.fg,
                activebackground="#444443",
                activeforeground=colours.fg,
                relief=tk.RAISED,
                bd=2,
                highlightthickness=0,
                font=self._scaled_font("Segoe UI Semibold", 9),
                padx=self._pad(9),
                pady=self._pad(3),
                cursor="hand2",
            )
            btn.pack(side=tk.RIGHT, padx=(self._pad(4), self._pad(4)), pady=self._pad(5))
            setattr(self, attr_name, btn)
            self._utility_buttons.append(btn)

        def _shift_export(_event=None):
            self.export_layout_to_clipboard()
            return "break"

        def _shift_import(_event=None):
            self.import_layout_from_clipboard()
            return "break"

        self.export_yaml_btn.bind("<Shift-ButtonRelease-1>", _shift_export, add="+")
        self.import_yaml_btn.bind("<Shift-ButtonRelease-1>", _shift_import, add="+")
        ToolTip(self.export_yaml_btn, "Click: save layout to a YAML file.\nShift+Click: copy layout YAML to clipboard.")
        ToolTip(self.import_yaml_btn, "Click: load layout from a YAML file.\nShift+Click: paste layout YAML from clipboard.")

        # Two-column workspace container (fixed non-elastic right pane width so divider never shifts)
        right_w = right_pane_width(self.ui_scale)
        self.workspace = tk.Frame(self.container, bg=colours.bg)
        self.workspace.pack(fill=tk.BOTH, expand=True, padx=self._pad(8), pady=(0, self._pad(8)))
        self.workspace.grid_columnconfigure(0, weight=1, minsize=int(round(460 * self.ui_scale)))
        self.workspace.grid_columnconfigure(1, weight=0, minsize=right_w)
        self.workspace.grid_rowconfigure(0, weight=1)

        self._build_left_pane()
        self._build_right_pane()

    def _make_stepper(
        self,
        parent,
        label_text: str,
        var: tk.StringVar,
        min_val: int,
        max_val: int,
        callback,
        tooltip_text: Optional[str] = None,
    ):
        holder = tk.Frame(parent, bg=CARD_BG)
        holder.pack(side=tk.LEFT, padx=(0, self._pad(8)))
        lbl = tk.Label(
            holder,
            text=label_text,
            bg=CARD_BG,
            fg=colours.fg,
            font=self._scaled_font("Segoe UI", 9),
        )
        lbl.pack(side=tk.LEFT, padx=(0, self._pad(4)))

        def _step(delta: int):
            if self._is_optimising or self._syncing_controls:
                return
            cur = self._clamp_int_var(var, min_val, max_val, min_val)
            nxt = max(min_val, min(max_val, cur + delta))
            if nxt != cur or var.get() != str(nxt):
                var.set(str(nxt))
            callback()

        box = tk.Frame(holder, bg=CARD_BG)
        box.pack(side=tk.LEFT)
        box.grid_rowconfigure(0, weight=1)

        btn_font = self._scaled_font("Segoe UI Semibold", 9)
        btn_kwargs = dict(
            width=2,
            bg=colours.bg_widget,
            fg=colours.fg,
            activebackground="#444443",
            activeforeground=colours.fg,
            disabledforeground=DISABLED_FG,
            relief=tk.RAISED,
            bd=2,
            highlightthickness=0,
            font=btn_font,
            padx=0,
            pady=0,
            cursor="hand2",
        )
        minus_btn = tk.Button(box, text="-", command=lambda: _step(-1), **btn_kwargs)
        minus_btn.grid(row=0, column=0, sticky="ns")

        entry = tk.Entry(
            box,
            width=3,
            textvariable=var,
            justify=tk.CENTER,
            bg=colours.bg_widget,
            fg=colours.fg,
            insertbackground=colours.fg,
            disabledbackground=colours.off_black,
            disabledforeground=DISABLED_FG,
            relief=tk.FLAT,
            bd=0,
            highlightbackground=CARD_BORDER,
            highlightthickness=1,
            font=btn_font,
        )
        entry.grid(row=0, column=1, padx=self._pad(2), sticky="ns")

        def _on_stepper_enter(_e=None, ent=entry):
            callback()
            self._deselect_entry(ent)
            return "break"

        entry.bind("<Return>", _on_stepper_enter, add="+")
        entry.bind("<KP_Enter>", _on_stepper_enter, add="+")
        entry.bind("<FocusOut>", lambda _e: callback(), add="+")

        plus_btn = tk.Button(box, text="+", command=lambda: _step(1), **btn_kwargs)
        plus_btn.grid(row=0, column=2, sticky="ns")

        holder._label = lbl
        holder._entry = entry
        holder._minus_btn = minus_btn
        holder._plus_btn = plus_btn
        if tooltip_text:
            for w in (lbl, entry, minus_btn, plus_btn):
                ToolTip(w, tooltip_text)
        return holder

    def _make_readout_entry(self, parent, var: tk.StringVar, commit_cb, tooltip_text: Optional[str] = None):
        """Create a compact dark editable Entry badge paired with a parameter slider."""
        entry = tk.Entry(
            parent,
            width=7,
            textvariable=var,
            justify=tk.CENTER,
            bg=colours.bg_widget,
            fg=colours.fg,
            insertbackground=colours.fg,
            disabledbackground=colours.off_black,
            disabledforeground=DISABLED_FG,
            relief=tk.FLAT,
            bd=0,
            highlightbackground=CARD_BORDER,
            highlightcolor=colours.warped,
            highlightthickness=1,
            font=self._scaled_font("Segoe UI Semibold", 9),
        )
        def _on_readout_enter(_e=None, ent=entry):
            commit_cb()
            self._deselect_entry(ent)
            return "break"

        entry.bind("<FocusIn>", lambda _e, ent=entry: ent.select_range(0, tk.END), add="+")
        entry.bind("<Return>", _on_readout_enter, add="+")
        entry.bind("<KP_Enter>", _on_readout_enter, add="+")
        entry.bind("<FocusOut>", lambda _e: commit_cb(), add="+")
        if tooltip_text:
            ToolTip(entry, tooltip_text)
        return entry

    def _deselect_entry(self, entry) -> None:
        """Clear text selection and move keyboard focus off an Entry after Enter."""
        try:
            entry.selection_clear()
            entry.icursor(tk.END)
        except Exception:
            pass
        for target in (getattr(self, "canvas", None), getattr(self, "host_window", None)):
            if target is not None:
                try:
                    target.focus_set()
                    return
                except Exception:
                    pass
        try:
            entry.winfo_toplevel().focus_set()
        except Exception:
            pass

    def _make_scale(self, parent, *, from_: float, to: float, resolution: float, command):
        """Create a dark-mode Scale with consistent high-contrast thumb visuals."""
        return tk.Scale(
            parent,
            from_=from_,
            to=to,
            orient=tk.HORIZONTAL,
            resolution=resolution,
            showvalue=0,
            troughcolor="#121212",
            bg="#555553",
            fg=colours.fg,
            activebackground=colours.warped,
            relief=tk.RAISED,
            sliderrelief=tk.RAISED,
            sliderlength=18,
            width=11,
            bd=1,
            highlightthickness=0,
            command=command,
        )
