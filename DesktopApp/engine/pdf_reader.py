from __future__ import annotations

import math
from pathlib import Path
from typing import Union

import numpy as np
from PIL import Image

from engine.errors import EngineError, ModelUnavailable

PdfSource = Union[str, Path, bytes]

PDF_MAGIC = b"%PDF-"
PDF_INFO_KEY = "pdf_source"     # the opened PDF travels with its preview image in image.info
PDF_PAGES_KEY = "pdf_pages"     # how many pages the opened PDF has (also in image.info)
PREVIEW_MAX_PIXELS = 12_000_000  # the on-screen preview of page 1 never needs more than this
MAX_SIDE_PX = 9000              # a page is never rendered larger than this on its longest side
PREVIEW_DPI = 150


def is_pdf_bytes(data: bytes) -> bool:
    return data[:5] == PDF_MAGIC


def open_pdf(source: PdfSource):
    """Open a PDF from a path or from bytes. The caller must call .close() on the result."""
    try:
        import pypdfium2 as pdfium
    except ImportError:
        raise ModelUnavailable("PDF support needs pypdfium2. Install it with: pip install pypdfium2") from None
    try:
        return pdfium.PdfDocument(source if isinstance(source, bytes) else str(source))
    except pdfium.PdfiumError as exc:
        if "password" in str(exc).lower():
            raise EngineError("This PDF is password protected.") from None
        raise EngineError("This file is not a readable PDF.") from None


def _scale(page, dpi: int, max_pixels: int | None = None) -> float:
    """PDF pages are measured in points (1/72 inch), so DPI / 72 is the zoom factor."""
    width, height = page.get_size()
    scale = min(dpi / 72, MAX_SIDE_PX / max(width, height))
    if max_pixels and width * height * scale * scale > max_pixels:
        scale = (max_pixels / (width * height)) ** 0.5
    return scale


def page_pixel_size(pdf, index: int, dpi: int) -> tuple[int, int]:
    """(width, height) in pixels the page will have, without rendering it."""
    page = pdf[index]
    try:
        scale = _scale(page, dpi)
        width, height = page.get_size()
        return max(1, math.ceil(width * scale)), max(1, math.ceil(height * scale))   # PDFium rounds up
    finally:
        page.close()


def render_page_bgr(pdf, index: int, dpi: int, max_pixels: int | None = None) -> np.ndarray:
    """Render one page on a white background as an (H, W, 3) uint8 BGR array."""
    page = pdf[index]
    try:
        return page.render(scale=_scale(page, dpi, max_pixels)).to_numpy().copy()
    finally:
        page.close()


def first_page_image(source: PdfSource, dpi: int = PREVIEW_DPI) -> Image.Image:
    """What 'opening a PDF' gives the app: page 1 as a normal RGB image.

    The PDF itself is attached to image.info so a tool (pdf_to_images) can reach the other pages.
    """
    pdf = open_pdf(source)
    try:
        pages = len(pdf)
        if pages == 0:
            raise EngineError("This PDF has no pages.")
        bgr = render_page_bgr(pdf, 0, dpi, PREVIEW_MAX_PIXELS)
    finally:
        pdf.close()
    image = Image.fromarray(np.ascontiguousarray(bgr[:, :, ::-1]))      # BGR -> RGB
    image.info[PDF_INFO_KEY] = source if isinstance(source, bytes) else str(source)
    image.info[PDF_PAGES_KEY] = pages
    return image
