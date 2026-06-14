from pathlib import Path

import fitz  # PyMuPDF


def pdf_to_images(pdf_path: str | Path, dpi: int = 200) -> list[bytes]:
    """Render each page of a PDF to PNG bytes at the given DPI."""
    pdf_path = Path(pdf_path)
    images: list[bytes] = []
    zoom = dpi / 72.0
    matrix = fitz.Matrix(zoom, zoom)
    with fitz.open(pdf_path) as doc:
        for page in doc:
            pix = page.get_pixmap(matrix=matrix, alpha=False)
            images.append(pix.tobytes("png"))
    return images
