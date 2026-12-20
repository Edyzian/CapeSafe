@echo off
setlocal EnableExtensions
cd /d "%~dp0"
title CapeSafe Route Risk

rem If the page is already running, just open it again.
powershell -NoProfile -Command "try { $r = Invoke-WebRequest -Uri 'http://127.0.0.1:8501/_stcore/health' -UseBasicParsing -TimeoutSec 2; if ($r.StatusCode -eq 200) { exit 0 } else { exit 1 } } catch { exit 1 }" >nul 2>nul
if not errorlevel 1 (
    start "" http://127.0.0.1:8501
    exit /b 0
)

rem Prefer a bundled runtime or project virtual environment, then the py launcher.
set "PYTHON_EXE="
set "PYTHON_CMD="
if exist "%~dp0runtime\python.exe" set "PYTHON_EXE=%~dp0runtime\python.exe"
if not defined PYTHON_EXE if exist "%~dp0.venv\Scripts\python.exe" set "PYTHON_EXE=%~dp0.venv\Scripts\python.exe"

if not defined PYTHON_EXE (
    if not defined PYTHON_CMD (
        py -c "import streamlit, plotly" >nul 2>nul
        if not errorlevel 1 set "PYTHON_CMD=py"
    )
)
if not defined PYTHON_EXE (
    if not defined PYTHON_CMD (
        python -c "import streamlit, plotly" >nul 2>nul
        if not errorlevel 1 set "PYTHON_CMD=python"
    )
)

if not defined PYTHON_EXE (
    if not defined PYTHON_CMD (
        echo [ERROR] No Python environment with Streamlit was found.
        echo.
        echo Install dependencies first:
        echo     py -m pip install streamlit plotly pandas numpy
        echo.
        pause
        exit /b 1
    )
)

set "PYTHONUTF8=1"
set "STREAMLIT_BROWSER_GATHER_USAGE_STATS=false"

echo Starting CapeSafe route-risk page...
echo The browser should open automatically at http://127.0.0.1:8501
echo Close this window to stop the server.
echo.

if defined PYTHON_EXE (
    "%PYTHON_EXE%" -m streamlit run "%~dp0app.py" --server.headless=false --server.showEmailPrompt=false --browser.gatherUsageStats=false --server.address=127.0.0.1 --server.port=8501
) else (
    %PYTHON_CMD% -m streamlit run "%~dp0app.py" --server.headless=false --server.showEmailPrompt=false --browser.gatherUsageStats=false --server.address=127.0.0.1 --server.port=8501
)

if errorlevel 1 (
    echo.
    echo [ERROR] The page failed to start. Check the messages above.
    pause
)

endlocal