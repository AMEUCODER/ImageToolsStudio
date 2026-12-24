# Image Tools Studio

One Python image engine, three front doors.

| Folder | What it is |
|---|---|
| `DesktopApp/` | The engine (`engine/`) and the CustomTkinter desktop app |
| `backend/` | FastAPI service exposing the same engine at `/api` |
| `frontend/` | React + TypeScript PWA (installable, light/dark) |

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

## To do

- [x] Add a GitHub Actions workflow for the DesktopApp unit tests
- [ ] Run the desktop app on a real display and fix visual issues
- [ ] Add frontend tests (only `npm run typecheck` runs today)
- [ ] Add backend tests and frontend typecheck jobs to GitHub Actions
- [ ] Add screenshots of the desktop app and the PWA to this README
- [x] Add background removal tool (`background_remove` with guided-filter edge refinement & halo de-fringing)
- [ ] Add the remaining planned tools: object removal, inpainting, outpainting, upscaling, colorization, relighting, style transfer, image to text
- [ ] Update `DesktopApp/README.md`, where the status section is out of date
