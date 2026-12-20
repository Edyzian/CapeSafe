@echo off
setlocal EnableExtensions
chcp 65001 >nul
cd /d "%~dp0"
title 船型风险对比

set "APP_URL=http://127.0.0.1:8501"
set "HEALTH_URL=%APP_URL%/_stcore/health"
set "HEADLESS=false"
if /I "%~1"=="--headless" set "HEADLESS=true"

rem 如果页面已经在运行，直接打开浏览器，避免重复启动服务。
powershell -NoProfile -Command "try { $r = Invoke-WebRequest -Uri '%HEALTH_URL%' -UseBasicParsing -TimeoutSec 2; if ($r.StatusCode -eq 200) { exit 0 } else { exit 1 } } catch { exit 1 }" >nul 2>nul
if not errorlevel 1 (
    start "" "%APP_URL%"
    exit /b 0
)

rem 优先使用随项目附带的 Python，其次使用虚拟环境，最后使用系统的 py / python。
set "PYTHON_EXE="
set "PYTHON_CMD="
if exist "%~dp0runtime\python.exe" set "PYTHON_EXE=%~dp0runtime\python.exe"
if not defined PYTHON_EXE if exist "%~dp0.venv\Scripts\python.exe" set "PYTHON_EXE=%~dp0.venv\Scripts\python.exe"

if not defined PYTHON_EXE (
    if not defined PYTHON_CMD (
        py -c "import streamlit, plotly" >nul 2>&1
        if not errorlevel 1 set "PYTHON_CMD=py"
    )
)
if not defined PYTHON_EXE (
    if not defined PYTHON_CMD (
        python -c "import streamlit, plotly" >nul 2>&1
        if not errorlevel 1 set "PYTHON_CMD=python"
    )
)

if not defined PYTHON_EXE if not defined PYTHON_CMD (
    echo [错误] 未找到可用的 Python 运行环境。
    echo.
    echo 请确认复制了完整的 runtime 文件夹，并且它与 start.bat 在同一目录；
    echo 也可以在本机安装 Python 后执行：
    echo     py -m pip install streamlit plotly
    echo.
    pause
    exit /b 1
)

set "PYTHONHOME="
set "PYTHONPATH="
set "PYTHONNOUSERSITE=1"
set "PYTHONUTF8=1"
set "PYTHONIOENCODING=utf-8"
set "STREAMLIT_BROWSER_GATHER_USAGE_STATS=false"

echo 正在启动“船型风险对比”页面...
if exist "%~dp0runtime\python.exe" echo 已内置便携 Python，目标电脑无需安装 Python。
echo 页面地址：%APP_URL%
if /I "%HEADLESS%"=="false" echo 浏览器将自动打开；关闭本窗口即可停止服务。
echo.

if defined PYTHON_EXE (
    "%PYTHON_EXE%" -m streamlit run "%~dp0app.py" --server.headless=%HEADLESS% --server.showEmailPrompt=false --browser.gatherUsageStats=false --server.address=127.0.0.1 --server.port=8501
) else (
    %PYTHON_CMD% -m streamlit run "%~dp0app.py" --server.headless=%HEADLESS% --server.showEmailPrompt=false --browser.gatherUsageStats=false --server.address=127.0.0.1 --server.port=8501
)

if errorlevel 1 (
    echo.
    echo [错误] 页面启动失败，请检查上方提示。
    pause
)
endlocal
