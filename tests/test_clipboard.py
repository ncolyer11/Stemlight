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
