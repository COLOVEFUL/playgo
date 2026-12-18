@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0" || goto failed
set "PLAYGO_URL=http://127.0.0.1:8900/"

rem 再次双击时复用正在运行的 PlayGo，不占用第二份引擎资源。
curl.exe -q -fs --noproxy "*" --connect-timeout 0.25 --max-time 1 "%PLAYGO_URL%" 2>nul | findstr /l /c:"PlayGo</title>" >nul
if not errorlevel 1 (
  echo [PlayGo] 正在打开已运行的服务 %PLAYGO_URL%
  start "" "%PLAYGO_URL%"
  exit /b 0
)

echo [PlayGo] 检查运行环境...

rem ── 前端：无构建产物则构建 ──
if not exist "frontend\dist\index.html" (
  echo [PlayGo] 首次运行：构建前端页面...
  where node >nul 2>nul
  if errorlevel 1 (
    echo [错误] 未找到 Node.js，请先安装 Node 18+ 或手动执行 frontend 目录的构建。
    pause
    exit /b 1
  )
  cd frontend || goto failed
  if not exist node_modules (
    call npm install || goto failed
  )
  call npm run build || goto failed
  cd .. || goto failed
)

rem ── 后端依赖 ──
where uv >nul 2>nul
if errorlevel 1 (
  echo [错误] 未找到 uv，请先安装：https://docs.astral.sh/uv/
  pause
  exit /b 1
)
cd backend || goto failed
uv sync || goto failed

rem 等首页可访问后再打开浏览器，不阻塞下方的服务启动。
echo [PlayGo] 正在启动 %PLAYGO_URL%
echo [PlayGo] 请保留此窗口。按 Ctrl+C 停止服务。
start "" /b powershell.exe -NoProfile -NonInteractive -Command ^
  "$ProgressPreference = 'SilentlyContinue';" ^
  "$deadline = (Get-Date).AddSeconds(30);" ^
  "while ((Get-Date) -lt $deadline) {" ^
  "  try {" ^
  "    $page = Invoke-WebRequest -UseBasicParsing -Uri $env:PLAYGO_URL -TimeoutSec 1 -MaximumRedirection 0;" ^
  "    if ($page.StatusCode -eq 200 -and $page.Content -like '*PlayGo*') { Start-Process $env:PLAYGO_URL; exit }" ^
  "  } catch {}" ^
  "  Start-Sleep -Milliseconds 250" ^
  "}; Write-Host '[PlayGo]' $env:PLAYGO_URL"
uv run --no-sync uvicorn playgo.main:app --host 127.0.0.1 --port 8900 || goto failed
exit /b 0

:failed
echo [错误] PlayGo 启动失败，请查看上方的错误信息。
pause
exit /b 1
