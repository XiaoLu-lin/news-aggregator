"""本地开发启动器的平台差异。仅依赖 Python 标准库和系统工具。"""
import json
import os
import shutil
import signal
import subprocess
from contextlib import contextmanager

WINDOWS = os.name == "nt"


def backend_tools(folder, windows=WINDOWS):
    base = folder / ".venv"
    if windows:
        return base / "Scripts/python.exe", base / "Scripts/uvicorn.exe"
    return base / "bin/python", base / "bin/uvicorn"


@contextmanager
def exclusive(path):
    with path.open("a+b") as lock:
        if WINDOWS:
            import msvcrt
            lock.seek(0)
            try:
                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            except PermissionError as error:
                raise BlockingIOError from error
        else:
            import fcntl
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        # 关闭文件描述符会释放两种平台的锁。
        yield


def output(*args):
    return subprocess.run(args, capture_output=True, text=True).stdout.strip()


def powershell(script):
    # Windows PowerShell 默认输出编码跟随系统区域，显式使用 UTF-8 兼容中文路径。
    command = "[Console]::OutputEncoding=[Text.UTF8Encoding]::new(); $ErrorActionPreference='Stop'; " + script
    result = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", command],
                            capture_output=True, encoding="utf-8", errors="replace")
    if result.returncode:
        raise RuntimeError("无法读取本地服务状态：" + result.stderr.strip())
    return result.stdout.strip()


def listeners():
    if WINDOWS:
        rows = powershell(
            "Get-NetTCPConnection -State Listen | Where-Object { $_.LocalAddress -eq '127.0.0.1' } "
            "| ForEach-Object { '{0} {1}' -f $_.LocalPort,$_.OwningProcess }"
        )
        return {int(port): int(pid) for port, pid in (line.split() for line in rows.splitlines())}

    if not shutil.which("lsof"):
        raise RuntimeError("需要 lsof 来区分已启动的项目，请先安装 lsof")
    result = {}
    for line in output("lsof", "-nP", "-iTCP", "-sTCP:LISTEN", "-Fpn").splitlines():
        if line.startswith("p"):
            pid = int(line[1:])
        elif line.startswith("n127.0.0.1:"):
            result[int(line.split(":")[-1])] = pid
    return result


def windows_process(pid):
    raw = powershell(
        f'Get-CimInstance Win32_Process -Filter "ProcessId={int(pid)}" | '
        "Select-Object CommandLine,@{n='Started';e={$_.CreationDate.ToFileTimeUtc().ToString()}} "
        "| ConvertTo-Json -Compress"
    )
    return json.loads(raw) if raw else {}


def started_at(pid):
    if WINDOWS:
        return windows_process(pid).get("Started", "")
    return output("ps", "-p", str(pid), "-o", "lstart=")


def windows_matches(command, folder, marker):
    # Windows 没有 lsof 的 cwd 字段，启动命令中带上绝对项目路径。
    normalized = (command or "").replace(chr(92), "/").casefold()
    path = str(folder).replace(chr(92), "/").casefold()
    if marker not in normalized:
        return False
    return path + "/" in normalized or ('"' + path + '"') in normalized or path in normalized.split()


def matches(pid, folder, marker):
    if WINDOWS:
        return windows_matches(windows_process(pid).get("CommandLine"), folder, marker)
    cwd = output("lsof", "-a", "-p", str(pid), "-d", "cwd", "-Fn")
    return "n" + str(folder) in cwd.splitlines() and marker in output("ps", "-p", str(pid), "-o", "command=")


def background_options():
    if WINDOWS:
        return {"creationflags": subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP}
    return {"start_new_session": True}


def terminate(pid):
    if WINDOWS:
        # Windows venv 的 python.exe 可能是启动器，需同时结束它创建的子进程。
        subprocess.run(["taskkill.exe", "/PID", str(pid), "/T", "/F"], check=True)
    else:
        os.kill(pid, signal.SIGTERM)
