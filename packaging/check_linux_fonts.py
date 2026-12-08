"""Exit with an error if this Python's Tk can't draw smooth fonts.

Some builds of Tk, conda's among them, come without Xft and fall back to old bitmap fonts, which a build
made with them carries along.
"""
import _tkinter
import re
import subprocess
import sys


def libraries(path):
    return subprocess.run(["ldd", path], capture_output=True, text=True).stdout


tk = re.search(r"libtk\S* => (\S+)", libraries(_tkinter.__file__))
if tk is None or "libXft" not in libraries(tk.group(1)):
    sys.exit("This Python's Tk has no Xft, so the app would be built with bitmap fonts. "
             "Build with the system Python's Poetry environment instead.")
