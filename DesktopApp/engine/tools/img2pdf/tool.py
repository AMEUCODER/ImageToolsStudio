"""Image to PDF: puts the image on a page and makes a one-page PDF file.

The image you see afterwards is the page exactly as it will print. The PDF itself rides along
with it (engine/outputs.py): the desktop app saves it, the API returns it for ?format=pdf.
"""
from __future__ import annotations

import io

from PIL import Image

from engine.outputs import attach_output
from engine.tool_kit import choice, integer, tool

PAGE_MM = {"A4": (210.0, 297.0), "Letter": (215.9, 279.4)}
FIT = "Fit to image"

# label -> (dots per inch, JPEG quality). PDFs store photos as JPEG, so quality decides the file size.
QUALITY = {
    "Draft (small file)": (150, 70),
    "Standard": (200, 85),
    "High (sharp print)": (300, 92),
}


@tool(
    label="Image to PDF",
    description="Puts the image on an A4 or Letter page (or makes the page fit the image) and saves a PDF.",
    produces="pdf",
    params=[
        choice("page", "Page size", "A4", ["A4", "Letter", FIT],
               help="'Fit to image' makes the page exactly as big as the picture"),
        choice("orientation", "Orientation", "Auto", ["Auto", "Portrait", "Landscape"],
               help="Auto follows the picture. Not used for 'Fit to image'"),
        integer("margin", "Margin (mm)", 10, 0, 40, help="White border around the picture. Not used for 'Fit to image'"),
        choice("quality", "Quality", "Standard", list(QUALITY), help="Higher = sharper and a bigger file"),
    ],
)
def img2pdf(image: Image.Image, page: str, orientation: str, margin: int, quality: str) -> Image.Image:
    dpi, jpeg_quality = QUALITY[quality]
    flat = _on_white(image)
    sheet = flat if page == FIT else _place_on_page(flat, PAGE_MM[page], orientation, margin, dpi)

    buffer = io.BytesIO()
    sheet.save(buffer, "PDF", resolution=dpi, quality=jpeg_quality)
    return attach_output(sheet, buffer.getvalue(), "application/pdf", "pdf")


def _on_white(image: Image.Image) -> Image.Image:
    """PDF pages have no see-through areas, so transparency becomes white."""
    if image.mode == "RGBA":
        white = Image.new("RGBA", image.size, (255, 255, 255, 255))
        return Image.alpha_composite(white, image).convert("RGB")
    return image.convert("RGB")


def _place_on_page(image: Image.Image, size_mm: tuple[float, float], orientation: str, margin_mm: int, dpi: int) -> Image.Image:
    portrait = size_mm
    landscape = (size_mm[1], size_mm[0])
    if orientation == "Auto":
        orientation = "Landscape" if image.width > image.height else "Portrait"
    page_mm = landscape if orientation == "Landscape" else portrait

    page_w, page_h = (round(mm / 25.4 * dpi) for mm in page_mm)
    margin = min(round(margin_mm / 25.4 * dpi), (min(page_w, page_h) - 2) // 2)
    area_w, area_h = page_w - 2 * margin, page_h - 2 * margin

    scale = min(area_w / image.width, area_h / image.height)          # fit inside the margins
    new_size = (max(1, round(image.width * scale)), max(1, round(image.height * scale)))
    resample = Image.LANCZOS if scale < 1 else Image.BICUBIC
    placed = image.resize(new_size, resample)

    sheet = Image.new("RGB", (page_w, page_h), "white")
    sheet.paste(placed, ((page_w - new_size[0]) // 2, (page_h - new_size[1]) // 2))
    return sheet
