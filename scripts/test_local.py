"""本地启动器的跨平台路径、进程识别与停止边界。"""
import json
from pathlib import Path, PureWindowsPath
import tempfile
import unittest
from unittest.mock import patch

import local
import local_platform as platform


class LauncherTests(unittest.TestCase):
    def test_virtualenv_paths(self):
        backend = PureWindowsPath(r"D:\财经 项目\backend")
        python, uvicorn = platform.backend_tools(backend, windows=True)
        self.assertEqual(python, backend / ".venv/Scripts/python.exe")
        self.assertEqual(uvicorn, backend / ".venv/Scripts/uvicorn.exe")
        self.assertEqual(platform.backend_tools(Path("backend"), windows=False)[0],
                         Path("backend/.venv/bin/python"))

    def test_windows_project_identity(self):
        folder = PureWindowsPath(r"D:\财经 项目\frontend")
        command = r'node "d:\财经 项目\frontend\node_modules\vite\bin\vite.js"'
        self.assertTrue(platform.windows_matches(command, folder, "vite/bin/vite.js"))
        self.assertFalse(platform.windows_matches(command.replace("frontend", "frontend-copy"), folder, "vite"))
        backend = PureWindowsPath(r"D:\财经 项目\backend")
        self.assertTrue(platform.windows_matches(
            r'python -m uvicorn app.main:app --app-dir "D:\财经 项目\backend" --port 8000',
            backend, "app.main:app",
        ))

    @patch.object(platform, "WINDOWS", True)
    @patch.object(platform, "powershell", return_value="5173 110\r\n8000 222")
    def test_windows_listeners(self, _):
        self.assertEqual(platform.listeners(), {5173: 110, 8000: 222})

    def test_reused_pid_is_never_stopped(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(local, "RUN", Path(tmp)):
            (Path(tmp) / "backend.json").write_text(json.dumps([123, "old"]))
            with patch.object(local, "started_at", return_value="new"), patch.object(local, "terminate") as kill:
                local.stop("backend")
                kill.assert_not_called()


if __name__ == "__main__":
    unittest.main()
