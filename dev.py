"""Start everything for development with one command:   python dev.py

  backend   http://127.0.0.1:8000   restarts by itself when you edit or add a tool in DesktopApp/
  web app   http://localhost:5173   opens a new tool in its list within seconds, no reload needed

Needs: pip install -r backend/requirements.txt   (once)   and   Node.js.   Stop with Ctrl+C.
"""
from __future__ import annotations

import os
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def stop(process: subprocess.Popen) -> None:
    if process.poll() is not None:
        return
    if sys.platform == "win32":          # npm starts child processes; take the whole tree down
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(process.pid)], capture_output=True)
    else:
        os.killpg(process.pid, signal.SIGTERM)
    try:
        process.wait(timeout=8)
    except subprocess.TimeoutExpired:
        process.kill()


def main() -> int:
    npm = shutil.which("npm")
    if npm is None:
        print("Node.js is not installed (npm not found). Install it from https://nodejs.org and run again.")
        return 1
    if not (ROOT / "frontend" / "node_modules").exists():
        print("First run: installing the web app's packages (a minute)...")
        if subprocess.run([npm, "install"], cwd=ROOT / "frontend").returncode != 0:
            return 1

    own_group = {} if sys.platform == "win32" else {"start_new_session": True}   # so stop() can end the whole group
    backend = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "main:app", "--port", "8000",
         "--reload", "--reload-dir", ".", "--reload-dir", "../DesktopApp"],
        cwd=ROOT / "backend", **own_group,
    )
    web = subprocess.Popen([npm, "run", "dev"], cwd=ROOT / "frontend", **own_group)
    print("\nBackend  http://127.0.0.1:8000/api/health\nWeb app  http://localhost:5173\nCtrl+C to stop.\n")
    try:
        while backend.poll() is None and web.poll() is None:
            time.sleep(0.5)
        if backend.poll() not in (None, 0):
            print("The backend stopped. If it says a module is missing: pip install -r backend/requirements.txt")
    except KeyboardInterrupt:
        pass
    finally:
        stop(web)
        stop(backend)
    return 0


if __name__ == "__main__":
    sys.exit(main())
