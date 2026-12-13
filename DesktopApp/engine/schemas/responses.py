"""Data contracts describing what the engine reports back."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any

from engine.schemas.requests import ParamSpec


@dataclass
class ToolInfo:
    """Public description of a tool. This is what GET /api/tools returns."""

    name: str
    label: str
    description: str = ""
    params: list[ParamSpec] = field(default_factory=list)
    accepts: str = "image"      # "image", or "pdf" when the tool reads the opened PDF
    produces: str = "image"     # "image", or "pdf" when it also makes a PDF file

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ToolInfo":
        params = [ParamSpec(**p) for p in data.get("params", [])]
        return cls(
            name=data["name"],
            label=data.get("label", data["name"]),
            description=data.get("description", ""),
            params=params,
            accepts=data.get("accepts", "image"),
            produces=data.get("produces", "image"),
        )
