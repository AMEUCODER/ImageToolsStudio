"""Reading images (and PDFs) from disk or bytes into a clean PIL image.

A PDF opens as its first page. The PDF itself stays attached to that image (see pdf_reader),
so a tool such as "PDF to Images" can still reach every page.
"""
from __future__ import annotations

import io
from pathlib import Path

from PIL import Image, ImageOps

from engine.pdf_reader import first_page_image, is_pdf_bytes


def _normalize(image: Image.Image) -> Image.Image:
    image = ImageOps.exif_transpose(image)          # respect phone-camera rotation
    if image.mode not in ("RGB", "RGBA"):
        image = image.convert("RGB")
    image.load()                                    # detach from the file handle
    return image


def _looks_like_pdf(path: str | Path) -> bool:
    """Judge by the file's first bytes, not its name: a PDF renamed to .png is still a PDF."""
    try:
        with open(path, "rb") as handle:
            return is_pdf_bytes(handle.read(5))
    except OSError:
        return False                                # let Pillow report the real problem


def load_image(path: str | Path) -> Image.Image:
    if _looks_like_pdf(path):
        return first_page_image(path)
    with Image.open(path) as img:
        return _normalize(img)


def image_from_bytes(data: bytes) -> Image.Image:
    if is_pdf_bytes(data):
        return first_page_image(data)
    with Image.open(io.BytesIO(data)) as img:
        return _normalize(img)
