@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0" || exit /b 1
uv run --no-project --python 3.12 python -B tools\package_app.py %*
if errorlevel 1 (
  echo [PlayGo] 构建失败，已保留原有版本。
  exit /b 1
)
echo [PlayGo] 构建完成。candidate 目录只用于本机验收。
