@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0" || exit /b 1
rem 先核对 Node 24.22.1，再请求匹配的开发服务保存退出，保护其他程序。
set PYTHONUTF8=1
uv run --no-project --python 3.12 python -B tools\launch.py --dev %*
if errorlevel 1 (
  echo [PlayGo] 调试启动失败。请检查 uv、Node.js 24.22.1 和 npm，或查看旧服务的存档状态。
  if "%~1"=="" pause
  exit /b 1
)
exit /b 0
