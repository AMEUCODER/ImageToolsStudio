"""POST /api/open: read a file once and get back something a browser can show.

A browser cannot display a PDF inside <img>, so the web app sends PDFs here and gets page 1 as a PNG.
Images come back as a normal PNG. The headers say what the file was:
    X-Source-Kind: image | pdf        X-Pdf-Pages: <number of pages, PDFs only>
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, File, Response, UploadFile

from api.dependencies import get_service, require_auth
from engine.pdf_reader import PDF_INFO_KEY, PDF_PAGES_KEY
from services.image_service import ImageService

router = APIRouter(prefix="/open", tags=["files"], dependencies=[Depends(require_auth)])


@router.post("")
def open_file(file: UploadFile = File(...), service: ImageService = Depends(get_service)) -> Response:
    image = service.decode(service.read_upload(file.file))
    is_pdf = PDF_INFO_KEY in image.info
    content, media_type = service.encode(image, "png")
    headers = {
        "X-Image-Width": str(image.width),
        "X-Image-Height": str(image.height),
        "X-Source-Kind": "pdf" if is_pdf else "image",
        "Cache-Control": "no-store",
    }
    if is_pdf:
        headers["X-Pdf-Pages"] = str(image.info.get(PDF_PAGES_KEY, 1))
    return Response(content=content, media_type=media_type, headers=headers)
