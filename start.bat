@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0" || exit /b 1
set PYTHONUTF8=1
if exist "backend\.venv\Scripts\python.exe" (
  "backend\.venv\Scripts\python.exe" -B tools\launch.py %*
) else (
  uv run --no-project --python 3.12 python -B tools\launch.py %*
)
if errorlevel 1 (
  echo [PlayGo] 启动失败。请查看上方错误，首次准备需要 uv 及网络。
  if "%~1"=="" pause
  exit /b 1
)
exit /b 0
