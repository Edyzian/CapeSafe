@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
title CapeSafe v7.3 双主题
set "PYTHONHOME="
set "PYTHONPATH="
set "PYTHONUTF8=1"
if not exist "python\python.exe" goto incomplete
if not exist "app\app.py" goto incomplete
if not exist "app\data\clean\capesafe_clean_2016_2025.nc" goto incomplete
"python\python.exe" -B "launch.py"
if errorlevel 1 pause
exit /b
:incomplete
echo 请先完整解压便携包，保留 app 和 python 文件夹，然后双击启动.bat。
pause
exit /b 1
