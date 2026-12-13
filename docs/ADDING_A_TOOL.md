# Adding a tool

A tool is **one folder with one file**. You do not register it anywhere. The desktop app, the API
and the web app all find it by themselves.

## The 60-second version

```bash
cd DesktopApp
python toolbox.py new "Sepia"              # creates engine/tools/sepia/ with a tool that already works
python toolbox.py try sepia photo.png      # runs it right now, no window or server. Saves to data/outputs/
```

Edit `engine/tools/sepia/tool.py`, run `try` again, repeat. When it looks right, open the app: the tool is
already in the list.

To see it in the web app while you work, start everything with one command from the project root:

```bash
python dev.py          # backend restarts when you save a tool, and the web app picks the tool up within seconds
```

## What a tool looks like

```python
from PIL import Image, ImageOps

from engine.tool_kit import slider, tool


@tool(
    label="Sepia",                                   # the name people see
    description="Warm, old-photo brown.",            # one sentence under the name
    params=[slider("strength", "Strength", 1.0, 0, 1, step=0.05)],     # the controls
)
def sepia(image, strength):                          # the picture, then one argument per control
    gray = ImageOps.grayscale(image)
    toned = ImageOps.colorize(gray, "#2b1a0a", "#f4e3c1").convert(image.mode)
    return Image.blend(image, toned, strength)       # return a NEW picture
```

- **The tool's name is the folder name** (`engine/tools/sepia/` is `sepia`, and its URL is `POST /api/tools/sepia`).
  Pass `name="..."` to `@tool` if you want something else.
- **The controls are drawn for you** in the desktop app and the web app, from the `params` list.
- The function must **return a new image** and must not change the one it was given.

### Controls

| Helper | What the user gets | Example |
|---|---|---|
| `slider(name, label, default, min, max, step=)` | a slider, decimals allowed | `slider("amount", "Amount", 0.5, 0, 1)` |
| `integer(name, label, default, min, max)` | a slider, whole numbers | `integer("margin", "Margin", 10, 0, 40)` |
| `choice(name, label, default, [..])` | a menu or buttons | `choice("mode", "Mode", "fast", ["fast", "best"])` |
| `toggle(name, label, default)` | an on/off switch | `toggle("invert", "Invert")` |
| `text(name, label, default)` | a text box | `text("caption", "Caption")` |
| `color(name, label, default)` | a color picker | `color("tint", "Tint", "#ff8800")` |

Add `help="..."` to any of them for a small hint under the control.

### Mistakes are caught when the app starts

A control with no matching argument (or the other way round) fails immediately with a message that says what
to add. `python toolbox.py list` shows every tool and the reason any of them failed to load, and the desktop
app shows a warning in its status bar. A broken tool never stops the others from loading.

## Checks you get for free

Run `pytest` in `DesktopApp/`. `tests/test_every_tool.py` runs **every** tool in `engine/tools/`, including yours:
it must load, run with its default options, leave the input picture untouched and describe itself completely.
You do not have to write a test to get this.

## Models and the device

Ask for `ctx` as the last argument and you get the model loader and the device:

```python
@tool(label="Cutout", params=[])
def cutout(image, ctx):
    model = ctx.models.get("selfie_segmenter")       # models are declared in engine/models/manifest.json
    ...
```

## PDFs

| You want | Add to `@tool(...)` | In the function |
|---|---|---|
| to read the **opened PDF** (every page), not just its preview picture | `accepts="pdf"` | `from engine.pdf_reader import ...` (see `tools/pdf2img/tool.py`) |
| to **make a file** (a PDF) as well as a preview picture | `produces="pdf"` | `return attach_output(preview, pdf_bytes, "application/pdf", "pdf")` |

A tool that makes a file still returns a picture, which is what the screen shows. The file travels with it:
the desktop app offers it in **Save**, the web app's button becomes **Download PDF**, and the API returns it for
`format=pdf`. See `tools/img2pdf/tool.py` for a complete example.

## What you never edit

`tool_registry.py`, `engine.py`, the backend, the web app, the sidebar. The only optional extra is an icon:
the web app shows a neutral icon for tools it does not know, and `frontend/src/components/Icons.tsx` has one
`case` per tool if you want a custom one.

## Bigger tools

A tool that needs real structure can still be a `BaseTool` subclass (see `tools/blur/tool.py`). Both styles live
side by side. Reach for the class only when a function gets in the way.

## If something does not show up

1. `python toolbox.py list` shows loaded and failed tools, with the reason.
2. The folder needs an `__init__.py` (the `new` command creates it) and the file must be called `tool.py`.
3. The backend only scans at start-up: use `python dev.py`, or restart it.
4. A tool that needs a new library: add it to `backend/requirements.txt` and `DesktopApp/requirements.txt`.
