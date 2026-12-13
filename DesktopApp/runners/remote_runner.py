"""Runs tools on the FastAPI backend. Same interface as LocalRunner.

Backend contract (to implement in backend/):
    GET  /api/tools            -> [ToolInfo.to_dict(), ...]
    POST /api/tools/{name}     multipart: file=<image or PDF>, params=<json string>, format=png|pdf
                               -> 200 with the result image bytes (PNG), or the file a tool made (pdf)
                               -> 4xx/5xx with {"detail": "message"}
Auth: "Authorization: Bearer <token>" when a token is configured.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from PIL import Image

from engine.image_exporter import image_to_bytes
from engine.image_loader import image_from_bytes
from engine.outputs import attach_output
from engine.pdf_reader import PDF_INFO_KEY
from engine.schemas.responses import ToolInfo
from runners.base_runner import BaseRunner, RunnerError


class RemoteRunner(BaseRunner):
    def __init__(self, server_url: str, token: str = "", timeout: float = 300):
        self.base = server_url.rstrip("/")
        self.token = token
        self.timeout = timeout
        self._infos: dict[str, ToolInfo] = {}

    def _headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self.token}"} if self.token else {}

    @staticmethod
    def _requests():
        try:
            import requests
        except ImportError as exc:
            raise RunnerError("Remote mode needs requests: pip install requests") from exc
        return requests

    @staticmethod
    def _error_text(response) -> str:
        try:
            return str(response.json().get("detail", response.text))
        except ValueError:
            return response.text or f"HTTP {response.status_code}"

    def describe_tools(self) -> list[ToolInfo]:
        requests = self._requests()
        try:
            response = requests.get(f"{self.base}/api/tools", headers=self._headers(), timeout=15)
        except requests.RequestException as exc:
            raise RunnerError(f"Cannot reach server at {self.base}: {exc}") from exc
        if not response.ok:
            raise RunnerError(self._error_text(response))
        infos = [ToolInfo.from_dict(item) for item in response.json()]
        self._infos = {info.name: info for info in infos}
        return infos

    def _info(self, tool: str) -> ToolInfo | None:
        if not self._infos:
            try:
                self.describe_tools()
            except RunnerError:
                return None
        return self._infos.get(tool)

    @staticmethod
    def _pdf_bytes(source) -> bytes:
        if isinstance(source, bytes):
            return source
        try:
            return Path(source).read_bytes()
        except OSError as exc:
            raise RunnerError(f"Could not read the PDF again: {exc}") from exc

    def _post(self, tool: str, upload: tuple[str, bytes, str], params: dict[str, Any], fmt: str) -> bytes:
        requests = self._requests()
        try:
            response = requests.post(
                f"{self.base}/api/tools/{tool}",
                headers=self._headers(),
                files={"file": upload},
                data={"params": json.dumps(params), "format": fmt},
                timeout=self.timeout,
            )
        except requests.RequestException as exc:
            raise RunnerError(f"Cannot reach server at {self.base}: {exc}") from exc
        if not response.ok:
            raise RunnerError(self._error_text(response))
        return response.content

    def run(self, tool: str, image: Image.Image, params: dict[str, Any] | None = None) -> Image.Image:
        params = params or {}
        info = self._info(tool)

        source = image.info.get(PDF_INFO_KEY)
        if info is not None and info.accepts == "pdf" and source is not None:
            upload = ("document.pdf", self._pdf_bytes(source), "application/pdf")   # the PDF, not its preview
        else:
            upload = ("image.png", image_to_bytes(image, "PNG"), "image/png")

        result = image_from_bytes(self._post(tool, upload, params, "png"))
        if info is not None and info.produces != "image":                           # the tool also made a file
            mime = "application/pdf" if info.produces == "pdf" else "application/octet-stream"
            attach_output(result, self._post(tool, upload, params, info.produces), mime, info.produces)
        return result
