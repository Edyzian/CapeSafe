@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
title CapeSafe v7.6 双主题
set "PYTHONHOME="
set "PYTHONPATH="
set "PYTHONUTF8=1"
if not exist "python\python.exe" goto incomplete
if not exist "app\app.py" goto incomplete
if not exist "app\data\clean\capesafe_clean_2016_2025.nc" goto incomplete
if exist "browser_url.txt" del /q "browser_url.txt" >nul 2>&1
rem 与 v6.8 相同的打开方式：后台 PowerShell 等服务就绪后用 Start-Process 打开默认浏览器（Edge）
start "" /b powershell -NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File "%~dp0open_browser.ps1"
"python\python.exe" -B "launch.py"
set "CODE=%ERRORLEVEL%"
if exist "browser_url.txt" del /q "browser_url.txt" >nul 2>&1
if not "%CODE%"=="0" pause
exit /b %CODE%
:incomplete
echo 请先完整解压便携包，保留 app 和 python 文件夹，然后双击启动.bat。
pause
exit /b 1
