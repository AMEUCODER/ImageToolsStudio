"""Files a tool produces besides its preview image (for example the PDF made by Image to PDF).

A tool still returns an image, which is what every screen shows. If it also made a file, it
attaches it to that image with attach_output(). Clients ask for the file when they save or
download: the desktop app saves it, the API returns it for ?format=pdf.
"""
from __future__ import annotations

from dataclasses import dataclass

from PIL import Image

OUTPUT_INFO_KEY = "output_file"


@dataclass(frozen=True)
class OutputFile:
    data: bytes
    mime: str            # "application/pdf"
    extension: str       # "pdf" (no dot)


def attach_output(image: Image.Image, data: bytes, mime: str, extension: str) -> Image.Image:
    image.info[OUTPUT_INFO_KEY] = OutputFile(data, mime, extension.lstrip(".").lower())
    return image


def get_output(image: Image.Image) -> OutputFile | None:
    found = image.info.get(OUTPUT_INFO_KEY)
    return found if isinstance(found, OutputFile) else None
