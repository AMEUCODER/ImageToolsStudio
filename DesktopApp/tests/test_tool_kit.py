"""The @tool helper: the short way to write a tool."""
import sys

import pytest
from PIL import Image

import engine.tools as tools_package
from engine.base_tool import ToolContext
from engine.tool_kit import choice, color, integer, slider, text, toggle, tool
from engine.tool_registry import ToolRegistry
from toolbox import create_tool


def red(size=(8, 6)):
    return Image.new("RGB", size, "red")


# ---- writing a tool ------------------------------------------------------------------------
def test_a_function_becomes_a_tool():
    @tool(label="Shrink", description="Makes it smaller.", params=[slider("factor", "Factor", 0.5, 0.1, 1)])
    def shrink(image, factor):
        return image.resize((int(image.width * factor), int(image.height * factor)))

    instance = shrink()
    info = instance.info()
    assert (info.name, info.label, info.description) == ("shrink", "Shrink", "Makes it smaller.")
    assert info.params[0].name == "factor" and info.params[0].kind == "slider"
    assert instance.run(red((10, 10)), {"factor": 0.5}, ToolContext.__new__(ToolContext)).size == (5, 5)
    assert shrink.function(red((10, 10)), 1).size == (10, 10)          # the plain function stays callable


def test_a_tool_without_options_and_the_label_comes_from_the_name():
    @tool
    def flip_it(image):
        """Turns the picture upside down.

        More detail that should not end up in the one-line description.
        """
        return image.transpose(Image.FLIP_TOP_BOTTOM)

    info = flip_it().info()
    assert info.label == "Flip It" and info.description == "Turns the picture upside down."


def test_ctx_is_passed_only_to_tools_that_ask_for_it():
    seen = {}

    @tool(params=[toggle("loud", "Loud")])
    def needs_ctx(image, loud, ctx):
        seen["ctx"], seen["loud"] = ctx, loud
        return image

    marker = object()
    needs_ctx().run(red(), {"loud": True}, marker)
    assert seen == {"ctx": marker, "loud": True}


# ---- mistakes are caught at start-up with a message that says what to do --------------------
def test_an_option_the_function_does_not_accept():
    with pytest.raises(TypeError, match="no argument for the option.*strength"):
        @tool(params=[slider("strength", "Strength", 1, 0, 2)])
        def forgot(image):
            return image


def test_an_argument_with_no_option():
    with pytest.raises(TypeError, match="no matching option.*mystery"):
        @tool
        def extra(image, mystery):
            return image


def test_a_function_that_takes_nothing():
    with pytest.raises(TypeError, match="image as its first argument"):
        @tool
        def nothing():
            pass


def test_option_helpers_reject_bad_defaults():
    with pytest.raises(ValueError, match="outside"):
        slider("a", "A", 5, 0, 1)
    with pytest.raises(ValueError, match="not one of"):
        choice("b", "B", "x", ["y", "z"])
    assert integer("c", "C", 3, 1, 5).kind == "int"
    assert text("d", "D").kind == "text" and color("e", "E").default == "#ffffff"


# ---- dropping a folder in is all it takes -------------------------------------------------
@pytest.fixture
def extra_tools_dir(tmp_path, monkeypatch):
    """Let engine.tools also look in tmp_path, as if the folders were created inside engine/tools/."""
    monkeypatch.setattr(tools_package, "__path__", [*tools_package.__path__, str(tmp_path)])
    yield tmp_path
    for name in [n for n in sys.modules if n.startswith("engine.tools.") and n.split(".")[2] not in _REAL]:
        del sys.modules[name]


_REAL = {"adjust", "auto_enhance", "blur", "crop", "face_blur", "img2pdf", "pdf2img", "rotate_flip", "watermark"}


def test_a_new_folder_is_found_with_no_other_edits(extra_tools_dir):
    path = create_tool("Image to Text", "Reads the text.", tools_dir=extra_tools_dir)      # what `toolbox.py new` does
    assert path.parent.name == "image_to_text"

    registry = ToolRegistry()
    registry.discover()
    assert registry.failed == {}
    tool_instance = registry.get("image_to_text")                          # name = folder name
    assert tool_instance.info().label == "Image to Text"
    result = tool_instance.run(red(), {"amount": 1.0}, None)               # the template works out of the box
    assert result.size == (8, 6)


def test_a_broken_new_tool_is_reported_not_fatal(extra_tools_dir):
    folder = extra_tools_dir / "oops"
    folder.mkdir()
    (folder / "__init__.py").write_text("")
    (folder / "tool.py").write_text(
        "from engine.tool_kit import tool, slider\n"
        "@tool(params=[slider('x', 'X', 1, 0, 2)])\n"
        "def oops(image):\n    return image\n"
    )
    registry = ToolRegistry()
    registry.discover()
    assert registry.get("blur").name == "blur"                              # everything else still loads
    assert "oops" in " ".join(registry.failed) and "no argument for the option" in " ".join(registry.failed.values())
