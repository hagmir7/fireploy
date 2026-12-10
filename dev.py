"""Run Django and Next.js together: python dev.py (Windows) / python3 dev.py (Linux)."""

import os
from pathlib import Path
import shutil
import signal
import socket
import subprocess
import sys
import threading
import time

ROOT = Path(__file__).resolve().parent
WINDOWS = os.name == "nt"
HOST = "127.0.0.1"
BACKEND_PORT = 8000
FRONTEND_PORT = 3000


def port_in_use(port):
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(1)
        return sock.connect_ex((HOST, port)) == 0


def show_output(name, process):
    for line in process.stdout:
        print(f"[{name}] {line.rstrip()}", flush=True)


def stop_server(process):
    if WINDOWS:
        # Include Django's autoreloader and Next.js worker processes.
        subprocess.run(
            ["taskkill", "/PID", str(process.pid), "/T", "/F"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
        )
    else:
        try:
            os.killpg(process.pid, signal.SIGTERM)
        except ProcessLookupError:
            return
    try:
        process.wait(timeout=5)
    except subprocess.TimeoutExpired:
        if WINDOWS:
            process.kill()
        else:
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
        process.wait()


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    python = (
        ROOT / "backend" / "venv" / ("Scripts/python.exe" if WINDOWS else "bin/python")
    )
    local_node = ROOT / ".tools" / "node-v26.14.0-win-x64" / "node.exe"
    node = str(local_node) if WINDOWS and local_node.is_file() else shutil.which("node")
    next_cli = ROOT / "frontend" / "node_modules" / "next" / "dist" / "bin" / "next"

    if not python.is_file() or not node or not next_cli.is_file():
        print(
            "Setup is incomplete. Follow README.txt to create the backend venv, install Node.js, and install frontend dependencies.",
            file=sys.stderr,
        )
        return 1

    busy = [port for port in (BACKEND_PORT, FRONTEND_PORT) if port_in_use(port)]
    if busy:
        for port in busy:
            print(
                f"Port {port} is already in use. Stop that process first.",
                file=sys.stderr,
            )
        return 1

    env = os.environ.copy()
    env["PYTHONUNBUFFERED"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    env["PATH"] = str(Path(node).parent) + os.pathsep + env.get("PATH", "")
    options = (
        {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP}
        if WINDOWS
        else {"start_new_session": True}
    )
    servers = []

    def interrupt(signum, frame):
        raise KeyboardInterrupt

    signal.signal(signal.SIGTERM, interrupt)
    if WINDOWS:
        signal.signal(signal.SIGBREAK, interrupt)
    try:
        for name, command, directory in [
            (
                "backend",
                [str(python), "manage.py", "runserver", f"{HOST}:{BACKEND_PORT}"],
                ROOT / "backend",
            ),
            (
                "frontend",
                [
                    node,
                    str(next_cli),
                    "dev",
                    "--hostname",
                    HOST,
                    "--port",
                    str(FRONTEND_PORT),
                ],
                ROOT / "frontend",
            ),
        ]:
            process = subprocess.Popen(
                command,
                cwd=directory,
                env=env,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                encoding="utf-8",
                errors="replace",
                **options,
            )
            servers.append(process)
            threading.Thread(
                target=show_output, args=(name, process), daemon=True
            ).start()

        print(
            f"Frontend: http://{HOST}:{FRONTEND_PORT}\nAPI: http://{HOST}:{BACKEND_PORT}/api/\nPress Ctrl+C to stop both servers.",
            flush=True,
        )
        while True:
            for process in servers:
                status = process.poll()
                if status is not None:
                    print(
                        f"A server exited (code {status}); stopping both servers.",
                        flush=True,
                    )
                    return status
            time.sleep(0.2)
    except KeyboardInterrupt:
        print("\nStopping both servers...", flush=True)
        return 0
    except OSError as error:
        print(f"Could not start the development servers: {error}", file=sys.stderr)
        return 1
    finally:
        for process in reversed(servers):
            stop_server(process)


if __name__ == "__main__":
    sys.exit(main())
