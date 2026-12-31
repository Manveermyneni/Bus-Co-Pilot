"""Single-command launcher for both the FastAPI backend and React frontend.

Usage:
    .venv\\Scripts\\python.exe run_app.py
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
FRONTEND_DIR = ROOT / "frontend"


def _find_npm() -> str:
    """Resolve npm executable cleanly on Windows (avoiding npm.ps1 policy errors)."""
    if os.name == "nt":
        for candidate in ("npm.cmd", r"C:\Program Files\nodejs\npm.cmd"):
            found = shutil.which(candidate)
            if found:
                return found
            if Path(candidate).exists():
                return candidate
    return shutil.which("npm") or "npm"


def _terminate_process(proc: subprocess.Popen[bytes] | subprocess.Popen[str]) -> None:
    """Terminate a child process and its tree cleanly on shutdown."""
    if proc.poll() is not None:
        return
    if os.name == "nt":
        subprocess.run(
            ["taskkill", "/F", "/T", "/PID", str(proc.pid)],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
        )
    else:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()


def main() -> int:
    """Start FastAPI (port 8000) and Vite (port 5173) together until Ctrl+C."""
    npm_cmd = _find_npm()
    backend_cmd = [
        sys.executable,
        "-m",
        "uvicorn",
        "backend.main:app",
        "--reload",
        "--port",
        "8000",
    ]
    frontend_cmd = [npm_cmd, "run", "dev", "--", "--port", "5173"]

    print("Starting FastAPI backend at http://localhost:8000 ...")
    backend_proc = subprocess.Popen(backend_cmd, cwd=str(ROOT))

    # Give uvicorn a brief head start so Vite's first proxy request succeeds
    time.sleep(1.5)

    print("Starting React frontend at http://localhost:5173 ...")
    frontend_proc = subprocess.Popen(frontend_cmd, cwd=str(FRONTEND_DIR))

    print("\nBoth servers are running. Open http://localhost:5173 in your browser.")
    print("Press Ctrl+C to stop both servers.\n")

    try:
        while True:
            if backend_proc.poll() is not None:
                print(f"Backend exited with code {backend_proc.returncode}.")
                return backend_proc.returncode or 1
            if frontend_proc.poll() is not None:
                print(f"Frontend exited with code {frontend_proc.returncode}.")
                return frontend_proc.returncode or 1
            time.sleep(0.5)
    except KeyboardInterrupt:
        print("\nStopping backend and frontend servers...")
        return 0
    finally:
        _terminate_process(frontend_proc)
        _terminate_process(backend_proc)


if __name__ == "__main__":
    raise SystemExit(main())
