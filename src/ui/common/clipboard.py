"""Put an image on the system clipboard (as an image, not a file path).

Windows uses the CF_DIB format through ctypes, Linux pipes a PNG into ``wl-copy`` or ``xclip`` and, on WSL, falls back to PowerShell. Where neither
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


_POWERSHELL_COPY = (
    "$ErrorActionPreference = 'Stop'; "
    "Add-Type -AssemblyName System.Windows.Forms,System.Drawing; "
    "$img = [System.Drawing.Image]::FromFile($env:STEMLIGHT_CLIP_PNG); "
    "try { [System.Windows.Forms.Clipboard]::SetImage($img) } finally { $img.Dispose() }"
)
_TIMEOUT = 10


def _is_wsl() -> bool:
    try:
        with open("/proc/version", encoding="utf-8") as handle:
            return "microsoft" in handle.read().lower()
    except OSError:
        return False


def _run(command, png: bytes | None, env=None) -> None:
    """Run one clipboard command; raises ClipboardError holding its stderr when it fails or times out."""
    name = command[0]
    try:
        done = subprocess.run(
            command,
            input=png,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            timeout=_TIMEOUT,
            env=env,
        )
    except subprocess.TimeoutExpired as err:
        raise ClipboardError(f"{name} did not finish within {_TIMEOUT} seconds.") from err
    except OSError as err:
        raise ClipboardError(f"{name}: {err}") from err
    if done.returncode != 0:
        detail = (done.stderr or b"").decode("utf-8", "replace").strip()
        raise ClipboardError(f"{name} failed (exit status {done.returncode})" + (f": {detail}" if detail else "."))


def _copy_with_powershell(png: bytes) -> None:
    """WSL: put the image on the Windows clipboard through a temporary PNG that PowerShell loads."""
    import tempfile

    path = None
    try:
        with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as handle:
            handle.write(png)
            path = handle.name
        windows_path = subprocess.run(
            ["wslpath", "-w", path], capture_output=True, text=True, timeout=_TIMEOUT, check=True
        ).stdout.strip()
        env = dict(os.environ, STEMLIGHT_CLIP_PNG=windows_path, WSLENV=os.environ.get("WSLENV", "") + ":STEMLIGHT_CLIP_PNG")
        _run(["powershell.exe", "-NoProfile", "-NonInteractive", "-STA", "-Command", _POWERSHELL_COPY], None, env)
    except (OSError, subprocess.SubprocessError) as err:
        raise ClipboardError(f"powershell.exe: {err}") from err
    finally:
        if path:
            try:
                os.unlink(path)
            except OSError:
                pass


def _linux_attempts(png: bytes) -> list:
    """The ways to copy on this system, best first, each a callable that raises ClipboardError on failure."""
    attempts = []
    if os.environ.get("WAYLAND_DISPLAY") and shutil.which("wl-copy"):
        attempts.append(lambda: _run(["wl-copy", "--type", "image/png"], png))
    if os.environ.get("DISPLAY") and shutil.which("xclip"):
        attempts.append(lambda: _run(["xclip", "-selection", "clipboard", "-t", "image/png", "-i"], png))
    if shutil.which("powershell.exe") and shutil.which("wslpath") and _is_wsl():
        attempts.append(lambda: _copy_with_powershell(png))
    return attempts


def _copy_linux(image) -> None:
    buffer = io.BytesIO()
    image.convert("RGB").save(buffer, format="PNG")
    attempts = _linux_attempts(buffer.getvalue())
    if not attempts:
        raise ClipboardUnavailable("Install wl-clipboard (Wayland) or xclip (X11) to copy images.")
    error = None
    for attempt in attempts:
        try:
            attempt()
            return
        except ClipboardError as err:
            error = err
    raise error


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
