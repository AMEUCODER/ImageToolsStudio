"""The short way to write a tool: one function and a list of options.

    from engine.tool_kit import tool, slider

    @tool(
        label="Invert colors",
        description="Flips every color to its opposite.",
        params=[slider("amount", "Amount", 1.0, 0, 1, step=0.05)],
    )
    def invert_colors(image, amount):
        ...                       # return a NEW PIL image

Rules (checked when the app starts, so a mistake is reported at once, not at the first click):
  * the first argument is the image
  * then one argument per option, named exactly like the option's `name`
  * add `ctx` as the last argument only if you need models or the device (ctx.models, ctx.device)

The tool's name is its folder name (engine/tools/invert_colors/ -> "invert_colors"), which is
also its URL: POST /api/tools/invert_colors. Pass name="..." to choose another one.
Bigger tools can still be written as a BaseTool subclass; both kinds sit side by side.
"""
from __future__ import annotations

import inspect
from typing import Any, Callable, Iterable

from engine.base_tool import BaseTool
from engine.schemas.requests import ParamSpec


# ---------------------------------------------------------------- options
def slider(name: str, label: str, default: float, min: float, max: float,   # noqa: A002
           step: float | None = None, help: str = "") -> ParamSpec:       # noqa: A002
    """A number between min and max (decimals allowed)."""
    _in_range(name, default, min, max)
    return ParamSpec(name, label, "slider", default, min=min, max=max, step=step, help=help)


def integer(name: str, label: str, default: int, min: int, max: int, help: str = "") -> ParamSpec:  # noqa: A002
    """A whole number between min and max."""
    _in_range(name, default, min, max)
    return ParamSpec(name, label, "int", default, min=min, max=max, help=help)


def choice(name: str, label: str, default: str, choices: list[str], help: str = "") -> ParamSpec:  # noqa: A002
    """One of a fixed list of texts."""
    if default not in choices:
        raise ValueError(f"Option '{name}': default {default!r} is not one of {choices}")
    return ParamSpec(name, label, "choice", default, choices=list(choices), help=help)


def toggle(name: str, label: str, default: bool = False, help: str = "") -> ParamSpec:  # noqa: A002
    """An on/off switch."""
    return ParamSpec(name, label, "bool", default, help=help)


def text(name: str, label: str, default: str = "", max_length: int = 200, help: str = "") -> ParamSpec:  # noqa: A002
    """A short piece of text."""
    return ParamSpec(name, label, "text", default, max=max_length, help=help)


def color(name: str, label: str, default: str = "#ffffff", help: str = "") -> ParamSpec:  # noqa: A002
    """A color such as "#ff8800"."""
    return ParamSpec(name, label, "color", default, help=help)


def _in_range(name: str, default: float, low: float, high: float) -> None:
    if not low <= default <= high:
        raise ValueError(f"Option '{name}': default {default} is outside {low}..{high}")


# ---------------------------------------------------------------- the decorator
def tool(
    fn: Callable | None = None,
    /,
    *,
    label: str | None = None,
    description: str | None = None,
    params: Iterable[ParamSpec] = (),
    name: str | None = None,
    accepts: str = "image",
    produces: str = "image",
):
    """Turn a function into a tool. Use `@tool(...)`, or plain `@tool` when it has no options."""

    def decorate(func: Callable) -> type[BaseTool]:
        specs = list(params)
        wants_ctx = _check_signature(func, specs)
        tool_name = name or _default_name(func)
        doc = inspect.getdoc(func) or ""

        def run(self, image, options, ctx):
            kwargs: dict[str, Any] = dict(options)
            if wants_ctx:
                kwargs["ctx"] = ctx
            return func(image, **kwargs)

        namespace = {
            "name": tool_name,
            "label": label or tool_name.replace("_", " ").strip().title(),
            "description": description if description is not None else doc.split("\n\n")[0].replace("\n", " "),
            "params": specs,
            "accepts": accepts,
            "produces": produces,
            "run": run,
            "function": staticmethod(func),            # call the plain function directly in your own tests
            "__module__": func.__module__,             # the registry only registers tools defined in their own file
            "__doc__": doc,
        }
        class_name = "".join(part.title() for part in tool_name.split("_")) + "Tool"
        return type(BaseTool)(class_name, (BaseTool,), namespace)

    return decorate(fn) if callable(fn) else decorate


def _default_name(func: Callable) -> str:
    parts = func.__module__.split(".")
    if len(parts) >= 3 and parts[-1] == "tool" and "tools" in parts:
        return parts[-2]                                # the folder name
    return func.__name__


def _check_signature(func: Callable, specs: list[ParamSpec]) -> bool:
    """Fail loudly if the function and its options do not match. Returns True if it wants `ctx`."""
    signature = inspect.signature(func)
    names = list(signature.parameters)
    where = f"{func.__module__}.{func.__name__}()"
    if not names:
        raise TypeError(f"{where} must take the image as its first argument.")

    accepts_anything = any(p.kind is inspect.Parameter.VAR_KEYWORD for p in signature.parameters.values())
    arguments = [n for n in names[1:] if n != "ctx" and signature.parameters[n].kind is not inspect.Parameter.VAR_KEYWORD]
    declared = [s.name for s in specs]

    duplicates = sorted({n for n in declared if declared.count(n) > 1})
    if duplicates:
        raise TypeError(f"{where}: option name used twice: {', '.join(duplicates)}")
    unused = [n for n in declared if n not in arguments]
    if unused and not accepts_anything:
        raise TypeError(f"{where} has no argument for the option(s): {', '.join(unused)}. "
                        f"Add them after `image`, e.g. def {func.__name__}(image, {unused[0]}).")
    unknown = [n for n in arguments if n not in declared]
    if unknown:
        raise TypeError(f"{where} has argument(s) with no matching option: {', '.join(unknown)}. "
                        f"Add them to params=[...] (for example slider('{unknown[0]}', ...)).")
    return "ctx" in names[1:]
