@echo off
setlocal
cd /d "%~dp0"

set "PYTHON_EXE="
if exist ".venv\Scripts\python.exe" set "PYTHON_EXE=.venv\Scripts\python.exe"

if not defined PYTHON_EXE (
  for /d %%D in ("%~dp0..\CapeSafe_*") do (
    if exist "%%~fD\.venv\Scripts\python.exe" set "PYTHON_EXE=%%~fD\.venv\Scripts\python.exe"
  )
)

if not defined PYTHON_EXE (
  echo [ERROR] No Python environment with Streamlit was found.
  echo Install dependencies with: py -m pip install -r requirements.txt
  pause
  exit /b 1
)

echo Starting CapeSafe extreme-wave page ...
echo Press Ctrl+C to stop.
echo.
"%PYTHON_EXE%" -m streamlit run app.py %*
pause
