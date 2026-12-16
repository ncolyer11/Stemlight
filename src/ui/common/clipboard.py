"""Put an image on the system clipboard (as an image, not a file path).

Windows uses the CF_DIB format through ctypes, Linux pipes a PNG into ``wl-copy`` or ``xclip``. Where neither
is available (macOS, a bare Linux session) :class:`ClipboardUnavailable` explains why.
"""

import io
import os
import shutil
import struct
import subprocess
import sys
import time

CF_DIB = 8
GMEM_MOVEABLE = 0x0002
GA_ROOT = 2


class ClipboardUnavailable(RuntimeError):
    """There is no way to copy an image to the clipboard on this system."""


class ClipboardError(RuntimeError):
    """A clipboard mechanism exists but the copy failed."""


def image_to_dib(image) -> bytes:
    """Packed DIB (a BMP file without its 14-byte file header) of `image`: 24-bit, bottom-up, rows padded to 4 bytes."""
    rgb = image.convert("RGB")
    width, height = rgb.size
    stride = (width * 3 + 3) & ~3
    pixels = rgb.tobytes("raw", "BGR", stride, -1)  # -1: bottom row first
    header = struct.pack("<IiiHHIIiiII", 40, width, height, 1, 24, 0, len(pixels), 3780, 3780, 0, 0)  # 3780 px/m = 96 dpi, as Pillow writes
    return header + pixels


def _copy_windows(image, owner) -> None:
    import ctypes
    from ctypes import wintypes

    user32 = ctypes.WinDLL("user32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.GlobalAlloc.argtypes = [wintypes.UINT, ctypes.c_size_t]
    kernel32.GlobalAlloc.restype = wintypes.HGLOBAL
    kernel32.GlobalLock.argtypes = [wintypes.HGLOBAL]
    kernel32.GlobalLock.restype = ctypes.c_void_p
    kernel32.GlobalUnlock.argtypes = [wintypes.HGLOBAL]
    kernel32.GlobalUnlock.restype = wintypes.BOOL
    kernel32.GlobalFree.argtypes = [wintypes.HGLOBAL]
    kernel32.GlobalFree.restype = wintypes.HGLOBAL
    user32.OpenClipboard.argtypes = [wintypes.HWND]
    user32.OpenClipboard.restype = wintypes.BOOL
    user32.EmptyClipboard.argtypes = []
    user32.EmptyClipboard.restype = wintypes.BOOL
    user32.SetClipboardData.argtypes = [wintypes.UINT, wintypes.HANDLE]
    user32.SetClipboardData.restype = wintypes.HANDLE
    user32.CloseClipboard.argtypes = []
    user32.CloseClipboard.restype = wintypes.BOOL
    user32.GetAncestor.argtypes = [wintypes.HWND, wintypes.UINT]
    user32.GetAncestor.restype = wintypes.HWND
    user32.GetActiveWindow.argtypes = []
    user32.GetActiveWindow.restype = wintypes.HWND

    # The clipboard needs a real owner window: with none, EmptyClipboard succeeds but SetClipboardData fails
    hwnd = None
    if owner is not None:
        hwnd = user32.GetAncestor(owner.winfo_id(), GA_ROOT)
    if not hwnd:
        hwnd = user32.GetActiveWindow()

    dib = image_to_dib(image)
    handle = kernel32.GlobalAlloc(GMEM_MOVEABLE, len(dib))
    if not handle:
        raise ClipboardError("Could not allocate memory for the image.")
    try:
        ptr = kernel32.GlobalLock(handle)
        if not ptr:
            raise ClipboardError("Could not lock the image memory.")
        try:
            ctypes.memmove(ptr, dib, len(dib))
        finally:
            kernel32.GlobalUnlock(handle)

        for _ in range(20):  # another program may hold the clipboard for a moment
            if user32.OpenClipboard(hwnd):
                break
            time.sleep(0.05)
        else:
            raise ClipboardError("The clipboard is in use by another program.")
        try:
            if not user32.EmptyClipboard():
                raise ClipboardError("Could not clear the clipboard.")
            if not user32.SetClipboardData(CF_DIB, handle):
                raise ClipboardError("Could not place the image on the clipboard.")
            handle = None  # the system owns the memory now
        finally:
            user32.CloseClipboard()
    finally:
        if handle:
            kernel32.GlobalFree(handle)


def _linux_command():
    """Command that reads a PNG on stdin and puts it on the clipboard, or None."""
    if os.environ.get("WAYLAND_DISPLAY") and shutil.which("wl-copy"):
        return ["wl-copy", "--type", "image/png"]
    if os.environ.get("DISPLAY") and shutil.which("xclip"):
        return ["xclip", "-selection", "clipboard", "-t", "image/png", "-i"]
    return None


def _copy_linux(image) -> None:
    command = _linux_command()
    if command is None:
        raise ClipboardUnavailable("Install wl-clipboard (Wayland) or xclip (X11) to copy images.")
    buffer = io.BytesIO()
    image.convert("RGB").save(buffer, format="PNG")
    try:
        subprocess.run(
            command,
            input=buffer.getvalue(),
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=5,
            check=True,
        )
    except (OSError, subprocess.SubprocessError) as err:
        raise ClipboardError(str(err)) from err


def copy_image_to_clipboard(image, owner=None) -> None:
    """Copy a PIL image to the clipboard. `owner` is a Tk widget (needed on Windows to own the clipboard).

    Raises :class:`ClipboardUnavailable` or :class:`ClipboardError`.
    """
    if sys.platform == "win32":
        _copy_windows(image, owner)
    elif sys.platform == "darwin":
        raise ClipboardUnavailable("Copying images to the clipboard is not supported on macOS yet. Use Save Image instead.")
    else:
        _copy_linux(image)
