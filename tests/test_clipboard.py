"""The clipboard image format built for Windows matches what Pillow's BMP encoder writes."""

import io

import pytest

from src.ui.common.clipboard import image_to_dib

Image = pytest.importorskip("PIL.Image")


@pytest.mark.parametrize("size", [(4, 3), (5, 2), (7, 7)])  # widths whose rows need 0, 1, 3 bytes of padding
def test_dib_is_a_bmp_without_its_file_header(size):
    image = Image.effect_noise(size, 80).convert("RGB")
    image.putpixel((0, 0), (255, 0, 0))
    buffer = io.BytesIO()
    image.save(buffer, format="BMP")
    assert image_to_dib(image) == buffer.getvalue()[14:]


def test_linux_copy_falls_through_the_mechanisms_and_reports_the_last_error(monkeypatch):
    from src.ui.common import clipboard

    calls = []

    def fake_run(command, png, env=None):
        calls.append(command[0])
        if command[0] != "xclip":
            raise clipboard.ClipboardError(f"{command[0]} failed (exit status 1): boom")

    monkeypatch.setenv("WAYLAND_DISPLAY", "wayland-0")
    monkeypatch.setenv("DISPLAY", ":0")
    monkeypatch.setattr(clipboard.shutil, "which", lambda name: "/usr/bin/" + name)
    monkeypatch.setattr(clipboard, "_is_wsl", lambda: True)
    monkeypatch.setattr(clipboard, "_run", fake_run)
    monkeypatch.setattr(clipboard, "_copy_with_powershell", lambda png: calls.append("powershell"))
    image = Image.new("RGB", (2, 2))

    clipboard._copy_linux(image)
    assert calls == ["wl-copy", "xclip"]  # stops at the first that works

    calls.clear()
    monkeypatch.setattr(clipboard, "_run", lambda command, png, env=None: (_ for _ in ()).throw(clipboard.ClipboardError("boom " + command[0])))
    monkeypatch.setattr(clipboard, "_copy_with_powershell", lambda png: (_ for _ in ()).throw(clipboard.ClipboardError("ps boom")))
    with pytest.raises(clipboard.ClipboardError, match="ps boom"):
        clipboard._copy_linux(image)
