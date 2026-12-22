"""Text that looks like a label but can be highlighted and copied."""
import math
import tkinter as tk

from src import i18n


def selectable_label(parent, text: str = "", *, anchor: str = "w", **style):
    """A flat read-only Entry that takes `text` in config() and cget() the way a Label does."""
    entry = tk.Entry(
        parent, relief=tk.FLAT, bd=0, highlightthickness=0, takefocus=0, cursor="xterm",
        justify=tk.RIGHT if anchor == "e" else tk.LEFT,
        readonlybackground=style.pop("bg", None), selectbackground="#2F5F85", selectforeground="#FFFFFF", **style,
    )
    real_configure, real_cget = entry.configure, entry.cget
    current = [""]

    def _chars_needed(shown: str) -> int:
        """Entry widths are counted in digit widths, which says little about proportional or CJK text."""
        try:
            # asked of Tk directly: making a Font object for it is about 100 times slower
            wide, digit = (int(entry.tk.call("font", "measure", real_cget("font"), "-displayof", entry, text))
                           for text in (shown, "0"))
            return max(1, math.ceil(wide / max(1, digit)))
        except Exception:
            return max(1, len(shown))

    def _configure(cnf=None, **kw):
        if "text" in kw:
            current[0] = str(kw.pop("text"))
            shown = i18n.tr(current[0])
            real_configure(state=tk.NORMAL)
            entry.delete(0, tk.END)
            entry.insert(0, shown)
            real_configure(state="readonly", width=_chars_needed(shown))
        if cnf is not None:
            return real_configure(cnf, **kw)
        return real_configure(**kw) if kw else None

    entry.config = entry.configure = _configure
    entry.cget = lambda key: current[0] if key == "text" else real_cget(key)
    entry.shown_text = lambda: i18n.tr(current[0])
    _configure(text=text)
    return entry


def add_copy_menu(widgets, all_rows):
    """Right-clicking any of `widgets` offers to copy it, or every (name, value) pair from `all_rows()`."""
    def _copy(widget, text: str):
        widget.clipboard_clear()
        widget.clipboard_append(text)

    def _popup(event):
        widget = event.widget
        selected = widget.selection_get() if widget.selection_present() else widget.shown_text()
        menu = tk.Menu(widget, tearoff=0)
        menu.add_command(label="Copy", command=lambda: _copy(widget, selected.strip()))
        menu.add_command(label="Copy All", command=lambda: _copy(widget, "\n".join(
            f"{name.shown_text().strip()}: {value.shown_text()}" for name, value in all_rows()
        )))
        menu.tk_popup(event.x_root, event.y_root)

    for widget in widgets:
        widget.bind("<Button-3>", _popup, add="+")
