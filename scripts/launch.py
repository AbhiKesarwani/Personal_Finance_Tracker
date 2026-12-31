#!/usr/bin/env python
"""Run the FinTrack backend and frontend together.

Run through runapplication.bat or runapplication.sh.

  --backend-port N    default: FINTRACK_PORT, else 8000
  --frontend-port N   default: 5173
  --check             start both, verify them without changing data, stop and exit

Ctrl+C stops both. Only processes started here are ever stopped.
"""

import argparse
import json
import os
import shutil
import signal
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FRONTEND = ROOT / "frontend"
WINDOWS = os.name == "nt"
sys.path.insert(0, str(ROOT))

# Local requests must not go through a configured HTTP proxy.
HTTP = urllib.request.build_opener(urllib.request.ProxyHandler({}))


class LaunchError(Exception):
    pass


def fetch(url: str, headers: dict | None = None):
    with HTTP.open(urllib.request.Request(url, headers=headers or {}), timeout=10) as response:
        return response.headers, response.read().decode("utf-8")


def port_in_use(port: int) -> bool:
    for family, host in ((socket.AF_INET, "127.0.0.1"), (socket.AF_INET6, "::1")):
        try:
            with socket.socket(family) as probe:
                probe.settimeout(0.5)
                if probe.connect_ex((host, port)) == 0:
                    return True
        except OSError:
            continue  # no IPv6 on this machine
    with socket.socket() as probe:
        if not WINDOWS:  # on Windows this option would allow binding a busy port
            probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            probe.bind(("127.0.0.1", port))
        except OSError:
            return True
    return False


def preflight(backend_port: int, frontend_port: int) -> str:
    """Check that setup was done and both ports are free. Returns the npm executable."""
    setup = "run setupdev.bat (Windows) or ./setupdev.sh (Linux) first"
    try:
        import uvicorn  # noqa: F401
        from app.core.config import get_settings
        from app.db.readiness import check_database
    except ImportError as exc:
        raise LaunchError(f"backend packages are missing ({exc.name}); {setup}") from None
    npm = shutil.which("npm")
    if not npm:
        raise LaunchError("npm was not found; install Node.js")
    if not (FRONTEND / "node_modules" / "vite").is_dir():
        raise LaunchError(f"frontend packages are missing; {setup}")
    try:
        check_database(get_settings().database_path)
    except Exception as exc:
        raise LaunchError(f"database is not ready: {exc}\n{setup}") from None
    if backend_port == frontend_port:
        raise LaunchError("backend and frontend need different ports")
    for name, port, option in (("backend", backend_port, "--backend-port"),
                               ("frontend", frontend_port, "--frontend-port")):
        if port_in_use(port):
            raise LaunchError(f"{name} port {port} is already in use. Nothing was stopped. "
                              f"Free it or choose another with {option} N.")
    return npm


def start(command: list[str], cwd: Path, env: dict) -> subprocess.Popen:
    # A new session lets the whole tree (npm -> node) be signalled. On Windows the
    # children stay in this console and are stopped with taskkill /T.
    return subprocess.Popen(command, cwd=cwd, env=env, start_new_session=not WINDOWS)


def stop(process: subprocess.Popen) -> None:
    if WINDOWS:
        if process.poll() is None:
            subprocess.run(["taskkill", "/PID", str(process.pid), "/T", "/F"], capture_output=True)
    else:
        for signum, patience in ((signal.SIGTERM, 8), (signal.SIGKILL, 2)):
            try:
                os.killpg(process.pid, signum)
                deadline = time.monotonic() + patience
                while time.monotonic() < deadline:
                    process.poll()  # reap, so an exited leader leaves the group
                    os.killpg(process.pid, 0)
                    time.sleep(0.05)
            except (ProcessLookupError, PermissionError):
                break
    try:
        process.wait(timeout=10)
    except subprocess.TimeoutExpired:
        print(f"WARNING: process {process.pid} did not stop", file=sys.stderr)


def wait_until(name: str, process: subprocess.Popen, ready, seconds: int) -> None:
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise LaunchError(f"the {name} exited during startup; see its messages above")
        try:
            if ready():
                return
        except (OSError, ValueError):
            pass
        time.sleep(0.2)
    raise LaunchError(f"the {name} was not ready after {seconds} seconds")


def backend_ready(api: str) -> bool:
    if json.loads(fetch(f"{api}/health")[1]) != {"status": "ok"}:
        return False
    return json.loads(fetch(f"{api}/openapi.json")[1])["info"]["title"].startswith("FinTrack")


def verify(api: str, app: str, configured: str) -> None:
    """Read-only checks of the running application."""
    assert "swagger" in fetch(f"{api}/docs")[1].lower(), "Swagger UI did not load"
    rows = json.loads(fetch(f"{api}/transactions/")[1])
    assert isinstance(rows, list), "transaction list is not a list"
    assert "<title>FinTrack" in fetch(app)[1], "dashboard page did not load"
    assert configured in fetch(f"{app}/src/api/client.ts")[1], "frontend has the wrong API URL"
    headers, _ = fetch(f"{api}/health", {"Origin": app})
    assert headers.get("access-control-allow-origin") == app, "backend does not allow the frontend origin"
    print(f"CHECK PASSED: health, Swagger UI, {len(rows)} transactions, dashboard, "
          f"API URL {configured}, CORS for {app}")


def interrupt(*_):
    raise KeyboardInterrupt


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--backend-port", type=int)
    parser.add_argument("--frontend-port", type=int, default=5173)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args(argv)
    try:
        backend_port = args.backend_port
        if backend_port is None:
            backend_port = int(os.environ.get("FINTRACK_PORT", "8000"))
    except ValueError:
        parser.error("FINTRACK_PORT must be a number")
    if not all(1 <= p <= 65535 for p in (backend_port, args.frontend_port)):
        parser.error("ports must be between 1 and 65535")

    for name in ("SIGTERM", "SIGHUP", "SIGBREAK"):
        if hasattr(signal, name):
            signal.signal(getattr(signal, name), interrupt)

    api = f"http://127.0.0.1:{backend_port}"
    app = f"http://localhost:{args.frontend_port}"
    browser_api = f"http://localhost:{backend_port}"
    processes: list[tuple[str, subprocess.Popen]] = []
    try:
        npm = preflight(backend_port, args.frontend_port)
        env = dict(os.environ, PYTHONUNBUFFERED="1")
        origins = env.get("FINTRACK_CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173")
        if args.frontend_port != 5173:
            origins += f",{app},http://127.0.0.1:{args.frontend_port}"
        env["FINTRACK_CORS_ORIGINS"] = origins

        print("Starting backend...", flush=True)
        backend = start([sys.executable, str(ROOT / "main.py"), "--port", str(backend_port)], ROOT, env)
        processes.append(("backend", backend))
        wait_until("backend", backend, lambda: backend_ready(api), 60)

        print("Starting frontend...", flush=True)
        # A process variable takes priority over frontend/.env and .env.local.
        frontend = start([npm, "start", "--", "--port", str(args.frontend_port), "--strictPort"],
                         FRONTEND, dict(env, VITE_API_BASE_URL=browser_api))
        processes.append(("frontend", frontend))
        wait_until("frontend", frontend, lambda: "<title>FinTrack" in fetch(app)[1], 90)

        print(f"\nFinTrack is running.\n  Dashboard  {app}\n  Swagger UI {browser_api}/docs\n"
              "Press Ctrl+C to stop.\n", flush=True)
        if args.check:
            verify(api, app, browser_api)
            return 0
        while True:
            for name, process in processes:
                if process.poll() is not None:
                    raise LaunchError(f"the {name} stopped unexpectedly (exit {process.returncode})")
            time.sleep(0.5)
    except KeyboardInterrupt:
        print("\nStopping...", flush=True)
        return 0
    except (LaunchError, AssertionError, OSError, ValueError) as exc:
        print(f"\nERROR: {exc}", file=sys.stderr)
        return 1
    finally:
        for name, process in reversed(processes):
            stop(process)
            print(f"{name} stopped", flush=True)


if __name__ == "__main__":
    raise SystemExit(main())
