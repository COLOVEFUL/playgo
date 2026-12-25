@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"

rem 调试时重建前端再启动。Windows 用单进程支持异步子进程。

echo [PlayGo] 检查运行环境...
where uv >nul 2>nul
if errorlevel 1 (
  echo [错误] 未找到 uv，请先安装：https://docs.astral.sh/uv/
  pause
  exit /b 1
)
where node >nul 2>nul
if errorlevel 1 (
  echo [错误] 未找到 Node.js，请先安装 Node 18+。
  pause
  exit /b 1
)

rem 沿父进程链找到启动器，连同本实例的 KataGo 一起停止。
powershell -NoProfile -Command "$roots=@{}; Get-NetTCPConnection -LocalPort 8900 -State Listen -ErrorAction SilentlyContinue | ForEach-Object { $p=$_.OwningProcess; while($true){ $proc=Get-CimInstance Win32_Process -Filter ('ProcessId='+$p); if(-not $proc){break}; $par=Get-CimInstance Win32_Process -Filter ('ProcessId='+$proc.ParentProcessId); if($par -and $par.Name -match '^(python|pythonw|uv|uvicorn)\.exe$'){$p=$par.ProcessId}else{break} }; $roots[$p]=1 }; foreach($r in $roots.Keys){ taskkill /F /T /PID $r | Out-Null }; exit $roots.Count" >nul 2>nul
if errorlevel 1 (
  echo [PlayGo] 已终止旧服务进程，准备以最新代码重启
) else (
  echo [PlayGo] 端口 8900 空闲，直接启动
)

rem ── 2. 部署最新代码：后端依赖 + 前端强制重建 ──
cd backend
uv sync --group dev
if errorlevel 1 ( echo [错误] 后端依赖同步失败 & pause & exit /b 1 )
cd ..\frontend
if not exist node_modules call npm install
call npm run build
if errorlevel 1 ( echo [错误] 前端构建失败，请检查上方 TS/打包报错 & pause & exit /b 1 )
cd ..\backend

rem ── 3. 启动（延迟 2 秒再开浏览器，避免抢在端口就绪之前）──
echo [PlayGo] 启动服务：http://127.0.0.1:8900
echo [PlayGo] 点击页面右上角的「退出程序」或按 Ctrl+C 停止服务。
start /b cmd /c "timeout /t 2 /nobreak >nul && start http://127.0.0.1:8900"
uv run python -m playgo
endlocal
