@echo off
setlocal
set "ROOT=%~dp0"
set "PYTHONPATH=%ROOT%libs"
set "PYTHONIOENCODING=utf-8"
set "STREAMLIT_GLOBAL_DEVELOPMENT_MODE=false"
rem Create Streamlit credentials once so it never asks for an email address.
if not exist "%USERPROFILE%\.streamlit\credentials.toml" (
    mkdir "%USERPROFILE%\.streamlit" 2>nul
    copy /y "%ROOT%.streamlit\credentials.toml" "%USERPROFILE%\.streamlit\credentials.toml" >nul 2>&1
)
cd /d "%ROOT%capesafe"
echo ==================================================
echo   CapeSafe - Cape of Good Hope Wave Risk System
echo   Portable Edition (no Python install required)
echo.
echo   Starting... the browser will open automatically
echo   in about 12 seconds.
echo   If it does not open, double-click:
echo       open_browser.bat
echo   or open this address manually:
echo       http://127.0.0.1:8501
echo.
echo   Close this window (or press Ctrl+C) to stop.
echo ==================================================
echo.
start "" /b powershell -NoProfile -WindowStyle Hidden -Command "Start-Sleep -Seconds 12; try { Start-Process 'http://127.0.0.1:8501' } catch { }"
"%ROOT%python\python.exe" -m streamlit run "app_preview.py" --server.port 8501 --server.address 127.0.0.1 --server.headless true --browser.gatherUsageStats false
echo.
echo Program exited. If port 8501 was busy, close the app using it and retry.
pause