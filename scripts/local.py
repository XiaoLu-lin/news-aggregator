"""本地开发服务管理。复用手动启动的服务，只关闭本脚本启动的进程。"""
import argparse
import json
from pathlib import Path
import shutil
import socket
import subprocess
import time
import urllib.request
import webbrowser

from local_platform import (
    backend_tools, background_options, exclusive, listeners, matches, started_at, terminate,
)

ROOT = Path(__file__).resolve().parents[1]
RUN = ROOT / ".local-run"
HOST = "127.0.0.1"
BACK = ROOT / "backend"
FRONT = ROOT / "frontend"


def available(port):
    with socket.socket() as sock:
        try:
            sock.bind((HOST, port))
            return True
        except OSError:
            return False


def launch(name, cwd, command):
    with (RUN / (name + ".log")).open("wb") as log:
        proc = subprocess.Popen(
            command, cwd=cwd, stdin=subprocess.DEVNULL, stdout=log, stderr=log,
            **background_options(),
        )
    try:
        started = started_at(proc.pid)
        if not started:
            raise RuntimeError(f"{name} 未能启动，请查看 {RUN}/{name}.log")
        (RUN / (name + ".json")).write_text(json.dumps([proc.pid, started]))
    except BaseException:
        if proc.poll() is None:
            terminate(proc.pid)
        raise
    return proc


def wait_ready(name, url, proc):
    deadline = time.monotonic() + 40
    while time.monotonic() < deadline:
        if proc and proc.poll() is not None:
            break
        try:
            with urllib.request.urlopen(url, timeout=1) as response:
                if response.status == 200:
                    return
        except OSError:
            pass
        time.sleep(0.25)
    raise RuntimeError(f"{name} 未就绪，请检查 {url} 和 {RUN}/{name}.log")


def stop(name):
    record = RUN / (name + ".json")
    if not record.exists():
        return
    pid, started = json.loads(record.read_text())
    folder, marker = (BACK, "app.main:app") if name == "backend" else (FRONT, "vite/bin/vite.js")
    if type(pid) is not int or pid <= 0 or not started:
        raise RuntimeError(f"进程记录异常，请检查 {record}")
    if started_at(pid) == started and matches(pid, folder, marker):
        terminate(pid)
        for _ in range(60):
            if started_at(pid) != started or not matches(pid, folder, marker):
                break
            time.sleep(0.2)
        else:
            raise RuntimeError(f"{name} 仍在关闭，稍后请再次停止")
        print(f"已停止 {name}")
    record.unlink()


def start(no_open):
    python, uvicorn = backend_tools(BACK)
    vite = FRONT / "node_modules/vite/bin/vite.js"
    node = shutil.which("node")
    if not python.exists() or not uvicorn.exists():
        raise RuntimeError("请先在 backend 运行 uv sync --group dev")
    if not node or not vite.exists():
        raise RuntimeError("请确认已安装 Node.js，并在 frontend 运行 pnpm install")
    ports = listeners()
    if 8000 in ports:
        if not matches(ports[8000], BACK, "app.main:app"):
            raise RuntimeError("8000 已被其他进程占用，请先释放该端口")
    elif not available(8000):
        raise RuntimeError("8000 已被其他进程占用，请先释放该端口")
    port = next((p for p, pid in ports.items() if 5173 <= p <= 5273 and matches(pid, FRONT, "vite")), None)
    owned = []
    try:
        backend = None
        if 8000 not in ports:
            backend = launch("backend", BACK, [str(python), "-m", "uvicorn", "app.main:app", "--app-dir", str(BACK),
                             "--host", HOST, "--port", "8000", "--timeout-graceful-shutdown", "5"])
            owned.append("backend")
        wait_ready("backend", f"http://{HOST}:8000/healthz", backend)
        frontend = None
        if port is None:
            port = next((p for p in range(5173, 5274) if available(p)), None)
            if not port:
                raise RuntimeError("没有可用的前端端口")
            frontend = launch("frontend", FRONT, [node, str(vite), "--host", HOST, "--port", str(port), "--strictPort"])
            owned.append("frontend")
        url = f"http://{HOST}:{port}/"
        wait_ready("frontend", url, frontend)
    except (Exception, KeyboardInterrupt):
        for name in reversed(owned):
            stop(name)
        raise
    print("项目已就绪", url)
    if not no_open and not webbrowser.open(url):
        print("未能打开默认浏览器，请手动访问上面的地址。")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["start", "stop"])
    parser.add_argument("--no-open", action="store_true")
    args = parser.parse_args()
    try:
        RUN.mkdir(exist_ok=True)
        with exclusive(RUN / "lock"):
            if args.action == "start":
                start(args.no_open)
            else:
                stop("frontend")
                stop("backend")
                print("一键启动的服务已停止，手动启动的服务不受影响。")
    except BlockingIOError:
        raise SystemExit("另一项启停操作正在进行，请稍后重试")
    except (RuntimeError, OSError, ValueError, subprocess.CalledProcessError) as exc:
        raise SystemExit(str(exc))
