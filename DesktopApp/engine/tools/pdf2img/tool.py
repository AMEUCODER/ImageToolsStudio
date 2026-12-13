from __future__ import annotations

from typing import Any

import numpy as np
from PIL import Image

from engine.base_tool import BaseTool, ToolContext
from engine.errors import EngineError
from engine.pdf_reader import PDF_INFO_KEY, open_pdf, page_pixel_size, render_page_bgr
from engine.schemas.requests import ParamSpec

LAYOUTS = ["One page", "All pages (stacked)", "All pages (grid)"]
CLEANUPS = ["None", "Grayscale", "Sharpen", "Black & white (scan)"]

MAX_RENDER_PIXELS = 80_000_000      # all selected pages together, checked BEFORE rendering anything
MAX_OUTPUT_PIXELS = 40_000_000      # the final picture is shrunk to fit this
GAP = 16                            # pixels between pages in the stacked / grid layouts
BACKGROUND = (214, 214, 214)        # BGR grey shown around and between pages (like a PDF viewer)


class PdfToImagesTool(BaseTool):
    name = "pdf_to_images"
    label = "PDF to Images"
    description = "Turns the opened PDF into pictures: one page, every page stacked, or a contact sheet."
    accepts = "pdf"                 # clients send the PDF itself, not the preview picture
    params = [
        ParamSpec("layout", "Output", "choice", "One page", choices=LAYOUTS,
                  help="One page = just the page you pick. Stacked = a long image. Grid = a contact sheet"),
        ParamSpec("page", "Page number", "int", 1, min=1, max=1000, help="Used by 'One page'"),
        ParamSpec("dpi", "Quality (DPI)", "int", 150, min=50, max=400,
                  help="72 = screen, 150 = good, 300 = print"),
        ParamSpec("clean", "Clean-up", "choice", "None", choices=CLEANUPS,
                  help="Black & white (scan) gives crisp text on scanned pages"),
        ParamSpec("columns", "Grid columns", "int", 3, min=1, max=6),
        ParamSpec("max_pages", "Max pages", "int", 20, min=1, max=100,
                  help="Safety limit for the stacked and grid layouts"),
    ]

    # ------------------------------------------------------------------ the result
    def run(self, image: Image.Image, params: dict[str, Any], ctx: ToolContext) -> Image.Image:
        import cv2                                              # only imported when this tool runs

        source = image.info.get(PDF_INFO_KEY)
        if source is None:
            raise EngineError("Open a PDF file first (Open, then choose a .pdf file).")

        dpi = params["dpi"]
        pdf = open_pdf(source)
        try:
            indexes = self._pick_pages(len(pdf), params)
            self._check_budget(pdf, indexes, dpi)
            pages = [self._clean(cv2, render_page_bgr(pdf, i, dpi), params["clean"], dpi) for i in indexes]
        finally:
            pdf.close()

        sheet = self._fit(cv2, self._layout(cv2, pages, params))
        out = Image.fromarray(np.ascontiguousarray(sheet[:, :, ::-1]))     # OpenCV BGR -> PIL RGB
        out.info[PDF_INFO_KEY] = source                                    # so Run can be pressed again
        return out

    # ------------------------------------------------------------------ which pages
    @staticmethod
    def _pick_pages(count: int, params: dict[str, Any]) -> list[int]:
        if params["layout"] == "One page":
            if params["page"] > count:
                raise EngineError(f"This PDF has {count} page(s); page {params['page']} does not exist.")
            return [params["page"] - 1]
        return list(range(min(count, params["max_pages"])))

    @staticmethod
    def _check_budget(pdf, indexes: list[int], dpi: int) -> None:
        total = 0
        for i in indexes:
            width, height = page_pixel_size(pdf, i, dpi)
            total += width * height
        if total > MAX_RENDER_PIXELS:
            raise EngineError(
                f"These pages need {total / 1e6:.0f} megapixels at {dpi} DPI (limit {MAX_RENDER_PIXELS // 1_000_000}). "
                "Lower the DPI or the number of pages."
            )

    # ------------------------------------------------------------------ OpenCV: clean-up
    @staticmethod
    def _clean(cv2, bgr: np.ndarray, mode: str, dpi: int) -> np.ndarray:
        if mode == "None":
            return bgr
        if mode == "Sharpen":                                   # unsharp mask
            soft = cv2.GaussianBlur(bgr, (0, 0), 3)
            return cv2.addWeighted(bgr, 1.6, soft, -0.6, 0)
        gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
        if mode == "Black & white (scan)":                      # adaptive threshold copes with uneven light
            block = int(dpi / 5) | 1                            # odd window, about 1/5 inch
            gray = cv2.adaptiveThreshold(gray, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
                                         cv2.THRESH_BINARY, block, 12)
        return cv2.cvtColor(gray, cv2.COLOR_GRAY2BGR)           # keep 3 channels so layouts can mix

    # ------------------------------------------------------------------ OpenCV: layout
    @staticmethod
    def _center(cv2, page: np.ndarray, width: int, height: int) -> np.ndarray:
        """Put the page in the middle of a width x height grey cell."""
        top, left = (height - page.shape[0]) // 2, (width - page.shape[1]) // 2
        return cv2.copyMakeBorder(page, top, height - page.shape[0] - top, left, width - page.shape[1] - left,
                                  cv2.BORDER_CONSTANT, value=BACKGROUND)

    def _layout(self, cv2, pages: list[np.ndarray], params: dict[str, Any]) -> np.ndarray:
        if len(pages) == 1:
            return pages[0]

        cell_w = max(p.shape[1] for p in pages)
        cell_h = max(p.shape[0] for p in pages)
        columns = 1 if params["layout"] == "All pages (stacked)" else min(params["columns"], len(pages))

        cells = [self._center(cv2, p, cell_w, cell_h) for p in pages]
        while len(cells) % columns:                                         # fill the last row
            cells.append(np.full((cell_h, cell_w, 3), BACKGROUND, np.uint8))

        v_gap = np.full((cell_h, GAP, 3), BACKGROUND, np.uint8)
        rows = []
        for start in range(0, len(cells), columns):
            row = cells[start:start + columns]
            parts = [row[0]]
            for cell in row[1:]:
                parts += [v_gap, cell]
            rows.append(np.hstack(parts))

        h_gap = np.full((GAP, rows[0].shape[1], 3), BACKGROUND, np.uint8)
        parts = [rows[0]]
        for row in rows[1:]:
            parts += [h_gap, row]
        return np.vstack(parts)

    @staticmethod
    def _fit(cv2, sheet: np.ndarray) -> np.ndarray:
        height, width = sheet.shape[:2]
        if height * width <= MAX_OUTPUT_PIXELS:
            return sheet
        k = (MAX_OUTPUT_PIXELS / (height * width)) ** 0.5
        return cv2.resize(sheet, (int(width * k), int(height * k)), interpolation=cv2.INTER_AREA)