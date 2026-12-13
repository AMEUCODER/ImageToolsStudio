"""Helper for building tools. Run it from the DesktopApp folder.

    python toolbox.py new "Image to Text"                make a working tool in engine/tools/image_to_text/
    python toolbox.py list                               every tool, and why any of them failed to load
    python toolbox.py try blur photo.jpg --set strength=20
                                                         run a tool on a file, no window or server needed

A new tool shows up in the desktop app, the API and the web app by itself (restart the backend,
or start it with --reload). Nothing else has to be edited.
"""
from __future__ import annotations

import argparse
import keyword
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

TOOLS_DIR = ROOT / "engine" / "tools"

TEMPLATE = '''"""{label}: {description}"""
from __future__ import annotations

from PIL import Image, ImageOps

from engine.tool_kit import slider, tool


@tool(
    label="{label}",
    description="{description}",
    params=[
        # One line per option the user can change. The desktop app and the web app draw the controls for you.
        # Other kinds: integer(), choice(), toggle(), text(), color(). See engine/tool_kit.py.
        slider("amount", "Amount", 0.5, 0, 1, step=0.05, help="Example option. Rename it or delete it."),
    ],
)
def {slug}(image, amount):
    """Receives the picture and one argument per option above. Return a NEW picture."""
    # Example so the tool works straight away: fade the picture towards black and white.
    gray = ImageOps.grayscale(image).convert(image.mode)
    return Image.blend(image, gray, amount)
'''


# ---------------------------------------------------------------- new
def slugify(title: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "_", title.lower()).strip("_")
    if slug and slug[0].isdigit():
        slug = f"tool_{slug}"
    if not slug or keyword.iskeyword(slug):
        raise ValueError(f"'{title}' can't be turned into a tool name. Try something like \"Image to Text\".")
    return slug


def create_tool(title: str, description: str = "", tools_dir: Path = TOOLS_DIR) -> Path:
    """Create tools_dir/<slug>/{__init__.py, tool.py} and return the tool.py path."""
    slug = slugify(title)
    folder = tools_dir / slug
    if folder.exists():
        raise FileExistsError(f"There is already a tool folder called '{slug}'.")
    folder.mkdir(parents=True)
    (folder / "__init__.py").write_text("")
    description = (description or "Describe what this tool does in one sentence.").replace('"', "'")
    target = folder / "tool.py"
    target.write_text(TEMPLATE.format(label=title.strip().replace('"', "'"), description=description, slug=slug))
    return target


def cmd_new(args: argparse.Namespace) -> int:
    try:
        path = create_tool(args.title, args.description)
    except (ValueError, FileExistsError) as exc:
        print(f"Error: {exc}")
        return 1
    slug = path.parent.name
    print(f"Created {path.relative_to(ROOT)}\n")
    print("Next:")
    print(f"  1. python toolbox.py try {slug} some_photo.png      (runs it right now, no window needed)")
    print(f"  2. edit {path.relative_to(ROOT)}")
    print("  3. open the app: the tool is already in the list (restart the backend, or run it with --reload)")
    return 0


# ---------------------------------------------------------------- list
def cmd_list(_args: argparse.Namespace) -> int:
    from engine.engine import Engine

    engine = Engine(device="cpu")
    infos = engine.describe_tools()
    print(f"{len(infos)} tool(s) loaded:\n")
    for info in infos:
        kind = ""
        if info.accepts != "image" or info.produces != "image":
            kind = f"  [{info.accepts} -> {info.produces}]"
        print(f"  {info.name:<16} {info.label}{kind}")
        for p in info.params:
            print(f"      {p.name:<12} {p.kind:<7} default={p.default!r}")
    if engine.registry.failed:
        print(f"\n{len(engine.registry.failed)} tool(s) FAILED to load:\n")
        for folder, reason in sorted(engine.registry.failed.items()):
            print(f"  {folder}: {reason}")
        return 1
    return 0


# ---------------------------------------------------------------- try
def cmd_try(args: argparse.Namespace) -> int:
    from engine.engine import Engine
    from engine.errors import EngineError
    from engine.image_exporter import save_image
    from engine.image_loader import load_image
    from engine.outputs import get_output

    engine = Engine(device="cpu")
    if args.tool not in engine.list_tools():
        print(f"No tool called '{args.tool}'. Available: {', '.join(engine.list_tools())}")
        if engine.registry.failed:
            print(f"(failed to load: {', '.join(engine.registry.failed)} - run `python toolbox.py list`)")
        return 1

    params = {}
    for item in args.set or []:
        key, sep, value = item.partition("=")
        if not sep:
            print(f"--set needs key=value, got '{item}'")
            return 1
        params[key] = value                         # the engine converts "20" to a number, "true" to a bool

    try:
        image = load_image(args.file)
        started = time.perf_counter()
        result = engine.run(args.tool, image, params)
    except (EngineError, OSError) as exc:
        print(f"Error: {exc}")
        return 1
    ms = round((time.perf_counter() - started) * 1000)

    out = Path(args.out) if args.out else ROOT / "data" / "outputs" / f"{args.tool}_{Path(args.file).stem}.png"
    save_image(result, out)
    print(f"Saved {out}  ({result.width}x{result.height}, {ms} ms)")
    made = get_output(result)
    if made:
        file_path = out.with_suffix(f".{made.extension}")
        file_path.write_bytes(made.data)
        print(f"Saved {file_path}  ({len(made.data) // 1024} KB)")
    return 0


# ---------------------------------------------------------------- entry
def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="toolbox.py", description="Helper for building tools.")
    commands = parser.add_subparsers(dest="command", required=True)

    new = commands.add_parser("new", help="create a new, working tool")
    new.add_argument("title", help='what the tool is called, e.g. "Image to Text"')
    new.add_argument("-d", "--description", default="", help="one sentence shown under the tool's name")
    new.set_defaults(run=cmd_new)

    listing = commands.add_parser("list", help="show every tool, and why any failed to load")
    listing.set_defaults(run=cmd_list)

    trying = commands.add_parser("try", help="run a tool on a file")
    trying.add_argument("tool")
    trying.add_argument("file", help="an image or a PDF")
    trying.add_argument("--set", action="append", metavar="KEY=VALUE", help="an option, e.g. --set strength=20")
    trying.add_argument("--out", help="where to save (default: data/outputs/)")
    trying.set_defaults(run=cmd_try)

    args = parser.parse_args(argv)
    return args.run(args)


if __name__ == "__main__":
    sys.exit(main())
