"""Lightweight UI translation layer (English / Mandarin Chinese / Spanish / German / Swedish).

Design
------
* English strings in the code are the lookup keys, so no call sites need rewriting.
* Catalogs live in ``src/i18n/locales/<code>.py`` and expose:
    - ``TRANSLATIONS``: ``{english_exact_string: translated_string}``
    - ``TEMPLATES``:    ``{english_with_{}_placeholders: translated_with_same_placeholders}``
      used for dynamic strings (f-strings) that embed numbers/names.
* ``install_tk_hooks()`` patches tkinter so ``text=``, ``label=``, window titles
  and ``messagebox`` text are translated transparently at widget-build time.
* StringVars are only translated when bound as the ``textvariable`` of a display-only widget
  (Label / Message / Button). Variables used as widget *state* (radiobutton values, Combobox / Entry
  contents) are never touched. Combobox ``values=`` must call ``tr()`` explicitly.
* Anything missing from a catalog falls back to the English original, never an error.
* The language is a persisted preference (``"language"``); windows opened afterwards use it.
"""
from __future__ import annotations

import importlib
import re

LANGUAGES = {"en": "English", "zh": "中文 (简体)", "es": "Español", "de": "Deutsch", "sv": "Svenska"}
DEFAULT_LANGUAGE = "en"

_language = DEFAULT_LANGUAGE
_catalogs: dict[str, tuple[dict, list]] = {}
_hooks_installed = False
# Memoise lookups (English -> translated) per language.
_cache: dict[tuple[str, str], str] = {}


def normalise_language(code) -> str:
    key = str(code or "").strip().lower()
    if key in LANGUAGES:
        return key
    for short in LANGUAGES:
        if key.startswith(short):
            return short
    return DEFAULT_LANGUAGE


def _compile_template(english: str, translated: str):
    parts = re.split(r"(\{\})", english)
    pattern = "".join("(.*?)" if p == "{}" else re.escape(p) for p in parts)
    return re.compile(f"^{pattern}$", re.DOTALL), translated


def _load(code: str):
    if code in _catalogs:
        return _catalogs[code]
    exact: dict = {}
    templates: list = []
    if code != DEFAULT_LANGUAGE:
        try:
            mod = importlib.import_module(f"src.i18n.locales.{code}")
            exact = dict(getattr(mod, "TRANSLATIONS", {}))
            # Most literal text first, so specific templates win over generic ones with more slots.
            entries = dict(getattr(mod, "TEMPLATES", {})).items()
            for eng, tra in sorted(entries, key=lambda item: -len(item[0].replace("{}", ""))):
                templates.append(_compile_template(eng, tra))
        except Exception:
            exact, templates = {}, []
    _catalogs[code] = (exact, templates)
    return _catalogs[code]


def get_language() -> str:
    return _language


def set_language(code, *, persist: bool = False) -> str:
    """Set the active UI language (a code from LANGUAGES) and optionally persist it."""
    global _language
    _language = normalise_language(code)
    if persist:
        try:
            from src.core import settings
            settings.save_preference("language", _language)
        except Exception:
            pass
    return _language


def init_from_preferences() -> str:
    try:
        from src.core import settings
        return set_language(settings.get_preference("language", DEFAULT_LANGUAGE))
    except Exception:
        return _language


# A time on its own, such as "5 s", "~1.5 min" or "2m 30s"
_TIME_PART = r"(\d+(?:\.\d+)?)( ?)(ms|s|min|hr|h|m)"
_TIME = re.compile(rf"~?{_TIME_PART}(?: {_TIME_PART})*")


def _tr_time(text: str, exact: dict):
    """`text` with its unit shorthands translated, or None if it isn't just a time."""
    if not _TIME.fullmatch(text):
        return None
    same_as = {"h": "hr", "m": "min"}
    return re.sub(_TIME_PART, lambda m: m[1] + m[2] + exact.get(same_as.get(m[3], m[3]), m[3]), text)


# words the app puts into a longer line, translated there too (anything else put in is left as it is)
_TRANSLATED_PARTS = {"positions", "layouts", "estimating...", "\u2265 50 hours left (too long!!)", "Paused \u2022 ",
                     " (Crimson objective used; Warped metrics shown)"}


def tr(text):
    """Translate *text* into the active language; returns it unchanged if no translation exists."""
    if not isinstance(text, str) or not text or _language == DEFAULT_LANGUAGE:
        return text
    key = (_language, text)
    hit = _cache.get(key)
    if hit is not None:
        return hit
    exact, templates = _load(_language)
    out = exact.get(text)
    if out is None:
        stripped = text.strip()
        if stripped != text and stripped in exact:
            lead = text[: len(text) - len(text.lstrip())]
            trail = text[len(text.rstrip()):]
            out = lead + exact[stripped] + trail
    if out is None:
        out = _tr_time(text, exact)
    if out is None:
        for rx, tra in templates:
            m = rx.match(text)
            if m:
                try:
                    out = tra.replace("{}", "\0").replace("\0", "{}")
                    for g in m.groups():
                        # times inside a longer line ("2s", "~3s left") are translated too
                        part = tr(g) if g.startswith("~") or g in _TRANSLATED_PARTS else (_tr_time(g, exact) or g)
                        out = out.replace("{}", part, 1)
                except Exception:
                    out = None
                break
    if out is None:
        out = text
    if len(_cache) >= 5000:  # a long search's progress line is new text several times a second
        _cache.clear()
    _cache[key] = out
    return out


# --------------------------------------------------------------------------- tk hooks
_TEXT_OPTION_KEYS = {"-text", "-label", "-title"}
_DISPLAY_WIDGETS = {"label", "message", "button", "ttk::label", "ttk::button"}
_display_vars: set = set()


_VALUE_GAP = re.compile(r"(?<=\w:) (?=[\d~<\u2265+-])")


def glue_values(text: str) -> str:
    """Join each "Label: value" so a wrapping line moves the whole pair down, not just the number."""
    return _VALUE_GAP.sub("\u00a0", text)


def english_of(var) -> str:
    """What a StringVar was set to before it was translated for display."""
    text = getattr(var, "_english", None)
    return text if isinstance(text, str) else var.get()


def install_tk_hooks() -> None:
    """Patch tkinter so static UI text is translated as widgets are created/configured."""
    global _hooks_installed
    if _hooks_installed:
        return
    _hooks_installed = True
    import tkinter as tk
    from tkinter import messagebox

    orig_options = tk.Misc._options

    def _options(self, cnf, kw=None):
        res = orig_options(self, cnf, kw)
        if not res:
            return res
        out = list(res)
        is_display = getattr(self, "widgetName", "") in _DISPLAY_WIDGETS
        for i in range(0, len(out) - 1, 2):
            key = out[i]
            if key == "-textvariable" and is_display:
                _display_vars.add(str(out[i + 1]))
                _retranslate_var(out[i + 1])
            elif _language != DEFAULT_LANGUAGE and key in _TEXT_OPTION_KEYS and isinstance(out[i + 1], str):
                out[i + 1] = tr(out[i + 1])
        return tuple(out)

    tk.Misc._options = _options

    def _retranslate_var(var):
        """Translate the current value of a display variable (when bound after being filled)."""
        if _language == DEFAULT_LANGUAGE or not isinstance(var, tk.Variable):
            return
        try:
            cur = var.get()
            new = tr(cur)
            if new != cur:
                var._english = cur
                orig_var_set(var, new)
        except Exception:
            pass

    orig_var_set = tk.StringVar.set

    def var_set(self, value):
        self._english = value
        if isinstance(value, str) and _language != DEFAULT_LANGUAGE and str(self) in _display_vars:
            value = tr(value)
        if isinstance(value, str) and getattr(self, "_glue_values", False):
            value = glue_values(value)
        return orig_var_set(self, value)

    tk.StringVar.set = var_set

    orig_title = tk.Wm.wm_title

    def wm_title(self, string=None):
        return orig_title(self, tr(string) if isinstance(string, str) else string)

    tk.Wm.wm_title = wm_title
    tk.Wm.title = wm_title

    for name in ("showinfo", "showwarning", "showerror", "askyesno", "askokcancel",
                 "askyesnocancel", "askretrycancel", "askquestion"):
        orig = getattr(messagebox, name, None)
        if orig is None:
            continue

        def make(fn):
            def wrapper(title=None, message=None, *a, **kw):
                return fn(tr(title) if isinstance(title, str) else title,
                          tr(message) if isinstance(message, str) else message, *a, **kw)
            return wrapper

        setattr(messagebox, name, make(orig))
