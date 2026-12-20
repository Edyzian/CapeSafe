@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
title CapeSafe v7.5 双主题
set "PYTHONHOME="
set "PYTHONPATH="
set "PYTHONUTF8=1"
"python\python.exe" -B check.py
if errorlevel 1 goto failed
"python\python.exe" -B launch.py --check
if errorlevel 1 goto failed
echo [通过] 服务启动成功，已关闭自检进程。
pause
exit /b 0
:failed
echo [失败] 请核对解压目录、数据文件和上方提示。
pause
exit /b 1
