# Image Tools Studio

One Python image engine, three front doors.

| Folder | What it is |
|---|---|
| `DesktopApp/` | The engine (`engine/`) and the CustomTkinter desktop app |
| `backend/` | FastAPI service exposing the same engine at `/api` |
| `frontend/` | React + TypeScript PWA (installable, light/dark) |

## How It Works (Process Flow)

### 1. Web / API Flow
```text
Input (Image or PDF bytes)
  --> frontend/src/services/api.ts (multipart POST /api/tools/{name})
  --> backend/api/routes/tools.py
  --> backend/services/image_service.py (read_upload + decode -> PIL.Image)
  --> DesktopApp/engine/engine.py (Engine.run + schemas/validation.py)
  --> DesktopApp/engine/tools/<tool>/tool.py (+ model_manager.py / adapters/)
  --> backend/services/image_service.py (encode -> PNG / JPEG / WebP / PDF bytes)
  --> Output (Processed Image or PDF bytes)
```

### 2. Desktop App Flow
```text
Input (Local Image or PDF path)
  --> DesktopApp/run_desktop.py (loads config/settings.py)
  --> DesktopApp/interface/main_window.py (user picks tool & params)
  --> DesktopApp/controllers/editor_controller.py (worker thread + undo history)
  --> DesktopApp/runners/local_runner.py (or remote_runner.py -> FastAPI)
  --> DesktopApp/engine/engine.py (Engine.run)
  --> DesktopApp/engine/tools/<tool>/tool.py
  --> DesktopApp/interface/canvas.py & engine/image_exporter.py
  --> Output (Updated preview + saved Image or PDF file)
```

**Step-by-step:**
1. **Load & Decode:** `image_loader.py` / `pdf_reader.py` turns uploaded bytes or a local file into a `PIL.Image` (rendering page 1 if the input is a PDF).
2. **Validate & Dispatch:** `Engine.run()` looks up the tool in `ToolRegistry` and validates user parameters against its `ParamSpec` definitions in `schemas/validation.py`.
3. **Execute Tool & Models:** `tool.py` transforms the `PIL.Image` and, when needed, requests a lazy-loaded model from `ToolContext.models` (`model_manager.py` + `models/adapters/`).
4. **Encode & Output:** The resulting `PIL.Image` (or attached `OutputFile` such as a generated PDF) is either encoded to HTTP response bytes by `ImageService.encode()` or rendered on the desktop canvas and saved via `image_exporter.py`.

## Run locally

```bash
pip install -r backend/requirements.txt
python dev.py        # backend http://127.0.0.1:8000 + web app http://localhost:5173
```

Or run each front door individually:

```bash
# Desktop app
cd DesktopApp && pip install -r requirements.txt && python run_desktop.py

# Backend API (http://127.0.0.1:8000, Swagger docs at /docs)
cd backend && pip install -r requirements.txt && uvicorn main:app --port 8000

# Frontend PWA (http://localhost:5173, proxies /api to the backend)
cd frontend && npm install && npm run dev
```

## Add a tool

```bash
cd DesktopApp
python toolbox.py new "Sepia"          # creates a tool in engine/tools/sepia/
python toolbox.py try sepia photo.png  # test it from the CLI
```

The desktop app, FastAPI backend, and web app automatically discover tools registered in `DesktopApp/engine/tools/`. See [docs/ADDING_A_TOOL.md](docs/ADDING_A_TOOL.md).

## PDFs

Open a PDF like any image (renders page 1). **PDF to Images** converts pages into images, and **Image to PDF** exports an image to PDF (A4, Letter, or fit-to-image).

## Backend API

All routes are mounted under `/api`. When `IMAGE_STUDIO_TOKEN` is set, pass `Authorization: Bearer <token>`.

| Method & Path | Description |
|---|---|
| `GET /api/health` | Health check endpoint |
| `POST /api/open` | Decode an uploaded image or PDF (page 1) and return PNG bytes with `X-Image-Width`, `X-Image-Height`, `X-Source-Kind`, and `X-Pdf-Pages` headers |
| `GET /api/tools` | List available tools and their parameter schemas |
| `POST /api/tools/{name}` | Run a tool (`file` upload, `params` JSON string, `format` output format) and return processed image bytes |

Examples:

```bash
# List available tools
curl http://127.0.0.1:8000/api/tools

# Run blur on an image
curl -X POST http://127.0.0.1:8000/api/tools/blur \
  -F "file=@photo.png" \
  -F 'params={"radius": 8}' \
  -F "format=png" \
  --output blurred.png
```

## Run with Docker

```bash
docker compose up --build        # open http://localhost:8080
```

Set `IMAGE_STUDIO_TOKEN` to require a Bearer token. Model weights are kept in the `weights` volume.

## Tests

```bash
cd DesktopApp && pytest tests -q
cd backend && pip install -r requirements-dev.txt && pytest
cd frontend && npm run typecheck
```

## Status

In development. The desktop app, FastAPI backend, and React PWA all share one engine with 10 tools including **Blur**, **Auto Enhance**, **Crop**, **Rotate / Flip**, **Adjust**, **Text Watermark**, **Face Blur**, **Background Remove**, **Image to PDF**, and **PDF to Images**. See [`DesktopApp/README.md`](DesktopApp/README.md) for the engine design.

## Architecture Diagram

```mermaid
flowchart TD
    subgraph Clients["Front Doors"]
        PWA["frontend/ (React + TypeScript PWA)"]
        GUI["DesktopApp/interface/ (CustomTkinter GUI)"]
        API["backend/ (FastAPI /api)"]
    end

    subgraph DesktopFlow["Desktop Control & Runners"]
        CTRL["controllers/editor_controller.py"]
        LOCAL["runners/local_runner.py"]
        REMOTE["runners/remote_runner.py"]
    end

    subgraph Engine["Shared Python Engine (DesktopApp/engine/)"]
        ENG["engine.py (Engine.run)"]
        REG["tool_registry.py (ToolRegistry)"]
        VAL["schemas/validation.py"]
        TOOLS["tools/*/tool.py (10 tools)"]
        MM["model_manager.py + models/adapters/"]
        IO["image_loader.py / pdf_reader.py / image_exporter.py"]
    end

    PWA -- "HTTP multipart /api/tools/{name}" --> API
    GUI --> CTRL
    CTRL --> LOCAL
    CTRL --> REMOTE
    REMOTE -- "HTTP /api" --> API
    LOCAL --> ENG
    API -- "services/image_service.py" --> ENG

    ENG --> REG
    ENG --> VAL
    ENG --> TOOLS
    TOOLS --> MM
    IO --> ENG
```

## File Structure

```text
image_tools_studio/
├── dev.py                          # Starts backend (:8000) + frontend (:5173) together
├── docker-compose.yml              # Multi-container setup (web + api + weights volume)
├── README.md
├── docs/
│   └── ADDING_A_TOOL.md            # Guide for adding new engine tools
├── DesktopApp/
│   ├── run_desktop.py              # Desktop app entry point
│   ├── toolbox.py                  # CLI to scaffold & test tools (new / try)
│   ├── config/
│   │   ├── settings.py             # Local vs remote runner & appearance config
│   │   └── paths.py                # App data, cache, and output paths
│   ├── interface/                  # CustomTkinter UI (main_window, canvas, sidebar, workspace)
│   ├── controllers/
│   │   └── editor_controller.py    # Manages image state, undo history, background worker thread
│   ├── runners/
│   │   ├── local_runner.py         # Runs Engine() in-process
│   │   └── remote_runner.py        # Calls backend /api over HTTP
│   ├── engine/
│   │   ├── engine.py               # Single Engine.run(tool, image, params) entry point
│   │   ├── tool_registry.py        # Auto-discovers tools in engine/tools/
│   │   ├── base_tool.py            # BaseTool & ToolContext
│   │   ├── model_manager.py        # Lazy-loads & caches ML models from manifest.json
│   │   ├── device_manager.py       # CPU / GPU device selection
│   │   ├── image_loader.py         # File / bytes -> PIL.Image
│   │   ├── pdf_reader.py           # Renders PDFs & attaches source PDF bytes
│   │   ├── image_exporter.py       # PIL.Image -> PNG / JPEG / WebP / file
│   │   ├── outputs.py              # Non-image output attachment (e.g., PDF export)
│   │   ├── pipeline.py             # Multi-step tool chaining
│   │   ├── schemas/                # ParamSpec, ToolInfo, and parameter validation
│   │   ├── models/
│   │   │   ├── manifest.json       # Model URLs, filenames, adapter mapping
│   │   │   └── adapters/           # Model wrappers (mediapipe_selfie, opencv_yunet, etc.)
│   │   └── tools/                  # Self-contained tools (adjust, auto_enhance,
│   │                               # background_remove, blur, crop, face_blur,
│   │                               # img2pdf, pdf2img, rotate_flip, watermark)
│   └── tests/                      # Engine, controller, PDF, and per-tool unit tests
├── backend/
│   ├── main.py                     # FastAPI app factory & lifespan (creates Engine)
│   ├── settings.py                 # Upload limits, CORS, token auth, device/weights config
│   ├── api/routes/                 # Thin HTTP routes (health.py, files.py, tools.py)
│   ├── services/
│   │   └── image_service.py        # Upload validation, decode, concurrency gate, encode
│   └── tests/                      # FastAPI endpoint tests
└── frontend/
    ├── index.html
    ├── vite.config.ts              # Dev proxy (/api -> :8000) & PWA config
    └── src/
        ├── main.tsx                # React entry point
        ├── App.tsx                 # Top-level editor layout
        ├── services/api.ts         # Fetch client for /api/health, /api/open, /api/tools
        ├── editor/                 # Editor state hook (useEditor.ts) & param helpers
        ├── hooks/                  # useTools, useHealth, useTheme, useToasts, useInstallPrompt
        └── components/             # Stage, Compare, ToolRail, Inspector, Filmstrip, etc.
```

## To do

- [x] Add a GitHub Actions workflow for the DesktopApp unit tests
- [ ] Run the desktop app on a real display and fix visual issues
- [ ] Add frontend tests (only `npm run typecheck` runs today)
- [ ] Add backend tests and frontend typecheck jobs to GitHub Actions
- [ ] Add screenshots of the desktop app and the PWA to this README
- [x] Add background removal tool (`background_remove` with guided-filter edge refinement & halo de-fringing)
- [ ] Add the remaining planned tools: object removal, inpainting, outpainting, upscaling, colorization, relighting, style transfer, image to text
- [ ] Update `DesktopApp/README.md`, where the status section is out of date
