@echo off
setlocal EnableExtensions
cd /d "%~dp0"
title CapeSafe 好望角海浪风险预警系统

echo ============================================
echo   CapeSafe 好望角海浪风险预警系统
echo   正在启动，浏览器地址 http://localhost:8501
echo   关闭本窗口即停止服务
echo ============================================
echo.

set "PYEXE="

if exist "%CD%\.venv\Scripts\python.exe" set "PYEXE=%CD%\.venv\Scripts\python.exe"
if not defined PYEXE if exist "%CAPESAFE_PYTHON%" set "PYEXE=%CAPESAFE_PYTHON%"
if not defined PYEXE if exist "%LocalAppData%\Python\pythoncore-3.14-64\python.exe" set "PYEXE=%LocalAppData%\Python\pythoncore-3.14-64\python.exe"
if not defined PYEXE (
  where py >nul 2>nul && set "PYEXE=py"
)

if not defined PYEXE goto :nopython

"%PYEXE%" -c "import streamlit, plotly, xarray, netCDF4" >nul 2>nul
if errorlevel 1 goto :installdeps
goto :run

:installdeps
echo [提示] 首次运行，正在安装依赖（约 1-3 分钟，请勿关闭窗口）...
"%PYEXE%" -m pip install -r requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple
if errorlevel 1 goto :pipfail

:run
echo 使用解释器：%PYEXE%
echo 正在打开浏览器...
start "" http://localhost:8501
"%PYEXE%" -m streamlit run app.py --server.port 8501 --browser.gatherUsageStats false
echo.
echo 服务已停止。
pause
exit /b 0

:pipfail
echo.
echo [错误] 依赖安装失败。请联网后手动执行：
echo   "%PYEXE%" -m pip install -r requirements.txt
pause
exit /b 1

:nopython
echo.
echo [错误] 没有找到可用的 Python 解释器。
echo 请安装 Python 3.11 或更高版本（安装时勾选 Add python.exe to PATH），
echo 或设置环境变量 CAPESAFE_PYTHON 指向 python.exe 的完整路径。
pause
exit /b 1
