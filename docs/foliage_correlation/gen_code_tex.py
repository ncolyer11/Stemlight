"""Writes code_styles.tex, code_listing.tex and inline snippets (pre-highlighted, light colours)
so the note builds without pygments or -shell-escape."""
import sys
sys.path.insert(0, ".")
from pygments import highlight
from pygments.formatters import LatexFormatter
from pygments.lexers import PythonLexer
from lightclean import LightClean

fm = LatexFormatter(style=LightClean, commandprefix="PY", nowrap=True)
open("code_styles.tex", "w").write(fm.get_style_defs())

def hl(src):
    return highlight(src, PythonLexer(), fm).rstrip("\n")

open("code_listing.tex", "w").write(hl(open("stemlight_crimson_excerpt.py").read()) + "\n")
snips = {
 "a": "disp_chance = 1 - foliage_grid[disp_row, disp_col]",
 "b": "new_foliage = sel_chance * disp_chance",
 "c": "new_foliage[centre_row, centre_col] = centre_sel",
 "d": "window += (1 - window) * new_foliage",
}
for k, v in snips.items():
    open(f"snip_{k}.tex", "w").write(hl(v))
