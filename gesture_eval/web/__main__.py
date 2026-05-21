from __future__ import annotations

from pathlib import Path
import argparse
import os
import signal
import subprocess
import sys
import time
import urllib.request

import uvicorn

from gesture_eval.web import db
from gesture_eval.web.app import create_app

PID_FILE = Path("runs/web-server.pid")
OUT_LOG = Path("runs/web-server.out.log")
ERR_LOG = Path("runs/web-server.err.log")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="FastAPI web UI for gesture dataset management.")
    subparsers = parser.add_subparsers(dest="command")

    serve_parser = subparsers.add_parser("serve", help="Start the FastAPI web server.")
    serve_parser.add_argument("--db", default="data/gesture_data.sqlite")
    serve_parser.add_argument("--host", default="127.0.0.1")
    serve_parser.add_argument("--port", type=int, default=8765)
    serve_parser.add_argument("--env-file", default=None, help="Load deployment environment variables from this file.")
    serve_parser.add_argument("--mediapipe-assets", choices=["cdn", "local"], default="cdn")

    start_parser = subparsers.add_parser("start", help="Start the web UI in background mode.")
    start_parser.add_argument("--db", default="data/gesture_data.sqlite")
    start_parser.add_argument("--host", default="127.0.0.1")
    start_parser.add_argument("--port", type=int, default=8765)
    start_parser.add_argument("--env-file", default=None, help="Load deployment environment variables from this file.")
    start_parser.add_argument("--mediapipe-assets", choices=["cdn", "local"], default="cdn")
    start_parser.add_argument("--open-browser", action="store_true")

    stop_parser = subparsers.add_parser("stop", help="Stop the background web UI process.")
    stop_parser.add_argument("--pid-file", default=str(PID_FILE))

    status_parser = subparsers.add_parser("status", help="Show background web UI process status.")
    status_parser.add_argument("--pid-file", default=str(PID_FILE))

    export_parser = subparsers.add_parser("export", help="Export gesture records to evaluation JSONL.")
    export_parser.add_argument("--db", default="data/gesture_data.sqlite")
    export_parser.add_argument("--output", default="data/exported_dataset.jsonl")
    return parser


def main(argv: list[str] | None = None) -> int:
    args_list = list(sys.argv[1:] if argv is None else argv)
    if not args_list or args_list[0] not in {"serve", "start", "stop", "status", "export", "-h", "--help"}:
        args_list.insert(0, "serve")
    args = build_parser().parse_args(args_list)
    if args.command == "start":
        return start_background(args.db, args.host, args.port, args.mediapipe_assets, env_file=args.env_file, open_browser=args.open_browser)
    if args.command == "stop":
        return stop_background(Path(args.pid_file))
    if args.command == "status":
        return status_background(Path(args.pid_file))
    if args.command == "export":
        db_path = Path(args.db).expanduser().resolve()
        conn = db.connect(db_path)
        try:
            db.init_db(conn)
            count = db.export_jsonl(conn, args.output)
        finally:
            conn.close()
        print(f"Database: {db_path}")
        print(f"Exported {count} records to {Path(args.output).expanduser().resolve()}")
        return 0

    app = create_app(
        args.db,
        env_path=args.env_file,
        mediapipe_assets=args.mediapipe_assets,
        cloudflare_local_url=_cloudflare_local_url(args.host, args.port),
    )
    uvicorn.run(app, host=args.host, port=args.port, log_level="info")
    return 0


def start_background(
    db_path: str,
    host: str,
    port: int,
    mediapipe_assets: str = "cdn",
    env_file: str | None = None,
    open_browser: bool = False,
) -> int:
    url = f"http://{host}:{port}"
    pid_file = PID_FILE
    if pid_file.is_file():
        existing_pid = _read_pid(pid_file)
        if existing_pid and _process_exists(existing_pid):
            print(f"Server is already running at {url} (pid {existing_pid}).")
            return 0
        pid_file.unlink(missing_ok=True)

    pid_file.parent.mkdir(parents=True, exist_ok=True)
    OUT_LOG.parent.mkdir(parents=True, exist_ok=True)
    creationflags = 0
    if os.name == "nt":
        creationflags = subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.DETACHED_PROCESS | subprocess.CREATE_BREAKAWAY_FROM_JOB
    with OUT_LOG.open("ab") as stdout, ERR_LOG.open("ab") as stderr:
        command = [
            sys.executable,
            "-m",
            "gesture_eval.web",
            "serve",
            "--db",
            db_path,
            "--host",
            host,
            "--port",
            str(port),
            "--mediapipe-assets",
            mediapipe_assets,
        ]
        if env_file:
            command.extend(["--env-file", env_file])
        process = subprocess.Popen(
            command,
            cwd=Path.cwd(),
            stdin=subprocess.DEVNULL,
            stdout=stdout,
            stderr=stderr,
            close_fds=True,
            creationflags=creationflags,
        )
    if _wait_until_ready(url, process):
        pid_file.write_text(str(process.pid), encoding="utf-8")
        print(f"Server started at {url}")
        print(f"PID file: {pid_file}")
        print(f"Logs: {OUT_LOG}, {ERR_LOG}")
        if open_browser:
            import webbrowser

            webbrowser.open(url)
        return 0
    print("Server did not become ready.")
    return 1


def stop_background(pid_file: Path) -> int:
    pid = _read_pid(pid_file)
    if not pid:
        print(f"No pid file found at {pid_file}.")
        return 0
    if not _process_exists(pid):
        pid_file.unlink(missing_ok=True)
        print(f"Process {pid} is not running.")
        return 0
    try:
        os.kill(pid, signal.SIGTERM)
    except OSError:
        if os.name == "nt":
            subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], check=False, capture_output=True)
        else:
            raise
    pid_file.unlink(missing_ok=True)
    print(f"Stopped server process {pid}.")
    return 0


def status_background(pid_file: Path) -> int:
    pid = _read_pid(pid_file)
    if pid and _process_exists(pid):
        print(f"Server process is running: pid {pid}")
        return 0
    print("Server process is not running.")
    return 1


def _wait_until_ready(url: str, process: subprocess.Popen[bytes], timeout_seconds: float = 12) -> bool:
    deadline = time.time() + timeout_seconds
    while time.time() < deadline:
        if process.poll() is not None:
            return False
        try:
            with urllib.request.urlopen(url, timeout=1) as response:
                return response.status < 500
        except Exception:
            time.sleep(0.2)
    return False


def _cloudflare_local_url(host: str, port: int) -> str:
    local_host = "127.0.0.1" if host in {"0.0.0.0", "::"} else host
    return f"http://{local_host}:{port}"


def _read_pid(path: Path) -> int | None:
    if not path.is_file():
        return None
    try:
        return int(path.read_text(encoding="utf-8").strip())
    except ValueError:
        return None


def _process_exists(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    return True


if __name__ == "__main__":
    raise SystemExit(main())
