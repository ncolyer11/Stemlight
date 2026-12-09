"""Extract candidate user-facing English strings for translation -> src/i18n/locales/_source_strings.json.

Heuristic and intentionally over-inclusive: translators must discard non-UI strings (identifiers,
file paths, dict keys, regexes, etc.). Usage: python tools/extract_ui_strings.py
"""
import ast
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FILES = [ROOT / "stemlight.py", *sorted((ROOT / "src/ui").rglob("*.py")), *sorted((ROOT / "src/optimiser").rglob("*.py")),
         *sorted((ROOT / "src/model").rglob("*.py")), ROOT / "src/core/data_classes.py", ROOT / "src/core/constants.py",
         ROOT / "src/core/settings.py"]
UI_KW = {"text", "label", "title", "message", "tooltip_text", "header", "headline", "detail",
         "subtitle", "description", "prompt", "placeholder", "caption"}
UI_FUNCS = {"show_custom_message", "show_help_dialog", "ToolTip", "showinfo", "showwarning",
            "showerror", "askyesno", "askokcancel", "set", "title", "add_command", "add_cascade",
            "add_radiobutton", "add_checkbutton", "Label", "Button", "Checkbutton"}
LETTERS = re.compile(r"[A-Za-z]{3,}")
SKIP = re.compile(r"^(src[/.]|[\w./\\-]+\.(py|png|jpg|yaml|json|xlsx|npz|ico|xbm)$|#[0-9a-fA-F]{3,8}$|%|\{.*\}$)")


def flatten(node):
    """Return the string for Constant or JoinedStr (f-string -> '{}' placeholders)."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.JoinedStr):
        return "".join(v.value if isinstance(v, ast.Constant) else "{}" for v in node.values)
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        l, r = flatten(node.left), flatten(node.right)
        if l is not None and r is not None:
            return l + r
    return None


out: dict[str, set] = {}
for f in FILES:
    tree = ast.parse(f.read_text(encoding="utf-8"))
    rel = str(f.relative_to(ROOT))

    def add(s, line):
        if not s or not LETTERS.search(s) or SKIP.match(s.strip()):
            return
        out.setdefault(s, set()).add(f"{rel}:{line}")

    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            fname = getattr(node.func, "attr", getattr(node.func, "id", ""))
            for kw in node.keywords:
                if kw.arg in UI_KW:
                    add(flatten(kw.value), node.lineno)
            if fname in UI_FUNCS:
                for a in node.args:
                    add(flatten(a), node.lineno)
        elif isinstance(node, (ast.Assign, ast.AnnAssign)):
            v = getattr(node, "value", None)
            s = flatten(v) if v is not None else None
            if s and (len(s) > 20 and " " in s):
                add(s, node.lineno)
        elif isinstance(node, ast.Dict):
            for v in node.values:
                s = flatten(v) if v is not None else None
                if s and " " in s and len(s) > 12:
                    add(s, node.lineno)
        elif isinstance(node, (ast.Tuple, ast.List)):
            for e in node.elts:
                s = flatten(e)
                if s and " " in s and len(s) > 12:
                    add(s, node.lineno)
        elif isinstance(node, ast.Return):
            s = flatten(node.value) if node.value is not None else None
            if s and " " in s and len(s) > 12:
                add(s, node.lineno)

res = [{"en": k, "where": sorted(v)[:3]} for k, v in sorted(out.items())]
dest = ROOT / "src/i18n/locales/_source_strings.json"
dest.write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
print(f"{len(res)} candidate strings -> {dest}")
