"""Checks that run on EVERY tool in engine/tools/, including ones you add later.

You do not write a test for a new tool to get these: drop the folder in and run `pytest`.
"""
import io

import pytest
from PIL import Image, ImageChops

from engine.engine import Engine
from engine.errors import ModelUnavailable
from engine.pdf_reader import first_page_image
from engine.schemas.responses import ToolInfo
from engine.schemas.validation import validate_params

ENGINE = Engine(device="cpu")
NAMES = ENGINE.list_tools()


def sample_for(info: ToolInfo) -> Image.Image:
    if info.accepts == "pdf":
        buffer = io.BytesIO()
        pages = [Image.new("RGB", (200, 280), c) for c in ("pink", "lightgreen")]
        pages[0].save(buffer, "PDF", save_all=True, append_images=pages[1:])
        return first_page_image(buffer.getvalue())
    image = Image.new("RGB", (160, 120))
    image.putdata([(x * 255 // 160, y * 255 // 120, 128) for y in range(120) for x in range(160)])
    return image


def test_no_tool_failed_to_load():
    assert ENGINE.registry.failed == {}, (
        "These tools could not be loaded (folder: reason). Run `python toolbox.py list`.\n"
        + "\n".join(f"  {folder}: {reason}" for folder, reason in ENGINE.registry.failed.items())
    )


@pytest.mark.parametrize("name", NAMES)
def test_tool_runs_with_its_default_options(name):
    info = next(i for i in ENGINE.describe_tools() if i.name == name)
    source = sample_for(info)
    before = source.copy()
    try:
        result = ENGINE.run(name, source, {})
    except ModelUnavailable as exc:
        pytest.skip(f"{name} needs a model that is not available here: {exc}")
    assert isinstance(result, Image.Image) and result.width > 0 and result.height > 0
    assert source.size == before.size and ImageChops.difference(source.convert("RGB"), before.convert("RGB")).getbbox() is None, \
        "the tool changed the picture it was given. Return a NEW image instead"


@pytest.mark.parametrize("name", NAMES)
def test_tool_description_is_complete(name):
    info = next(i for i in ENGINE.describe_tools() if i.name == name)
    assert info.label and info.description, "give the tool a label and a description"
    assert info.accepts in ("image", "pdf") and info.produces in ("image", "pdf")
    assert ToolInfo.from_dict(info.to_dict()) == info                  # survives the trip over the API
    names = [p.name for p in info.params]
    assert len(names) == len(set(names)), "two options share a name"
    validate_params(info.params, {})                                    # every default is itself valid
