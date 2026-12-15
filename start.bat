@echo off
setlocal
cd /d "%~dp0" || exit /b 1
if exist "backend\.venv\Scripts\python.exe" (
  "backend\.venv\Scripts\python.exe" -B scripts\local.py start %*
) else (
  where py.exe >nul 2>nul
  if errorlevel 1 (
    python -B scripts\local.py start %*
  ) else (
    py -3 -B scripts\local.py start %*
  )
)
set "result=%errorlevel%"
if not "%result%"=="0" pause
exit /b %result%
