from PIL import Image, ImageDraw
from pathlib import Path

from invoice_ai.ocr_service import _preprocess


def test_preprocess_adds_safe_image_padding(tmp_path):
    image_path = tmp_path / "edge_text.png"

    image = Image.new("RGB", (300, 100), "white")
    draw = ImageDraw.Draw(image)
    draw.text((0, 35), "Item 1", fill="black")
    image.save(image_path)

    processed_path = _preprocess(str(image_path))

    try:
        with Image.open(processed_path) as processed:
            # Original dimensions + 20px border on each side, then 2x resize.
            assert processed.size == (680, 280)

            # Confirm the added left border is white.
            assert processed.getpixel((10, 140)) == 255

            # Confirm the added top border is white.
            assert processed.getpixel((340, 10)) == 255

    finally:
        Path(processed_path).unlink(missing_ok=True)