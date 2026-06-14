from pathlib import Path

from app.services.pdf import pdf_to_images

GOLDEN_DIR = Path(__file__).resolve().parents[1] / "eval" / "golden_invoices"
PNG_MAGIC = b"\x89PNG\r\n\x1a\n"


def test_pdf_to_images_returns_valid_png_bytes() -> None:
    sample = GOLDEN_DIR / "invoice_001.pdf"
    assert sample.exists(), f"Run generate_test_invoices.py first: {sample}"
    images = pdf_to_images(sample)
    assert len(images) >= 1
    for png in images:
        assert isinstance(png, bytes)
        assert png.startswith(PNG_MAGIC)
        assert len(png) > 1000  # sanity: real rendered image
