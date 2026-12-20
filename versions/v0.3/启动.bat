@echo off
chcp 65001 >nul
title CapeSafe 好望角海浪风险预警系统 · 便携版
setlocal EnableExtensions
set "ROOT=%~dp0"
set "LOG=%ROOT%启动日志.txt"
>"%LOG%" echo [%date% %time%] ===== 启动 CapeSafe =====
>>"%LOG%" echo 目录：%ROOT%

set "PYTHONHOME="
set "PYTHONPATH="
set "PYTHONUTF8=1"
set "PYTHONIOENCODING=utf-8"

if not exist "%ROOT%python\python.exe" goto NO_PYTHON
if not exist "%ROOT%app\app.py" goto NO_APP

cd /d "%ROOT%app"
>>"%LOG%" echo 工作目录：%CD%

echo ================================================================
echo   CapeSafe 好望角海浪风险预警系统（便携版 v0.3）
echo.
echo   正在启动，请稍候 3-5 秒，浏览器会自动打开：
echo       http://localhost:8501
echo.
echo   浏览器没自动打开？手动输入上面的地址。
echo   一直打不开？看本目录的「启动日志.txt」，
echo   或双击「环境自检.bat」检查文件是否完整。
echo.
echo   关闭本窗口即停止服务。
echo ================================================================
echo.

rem 延迟 6 秒再开浏览器，避免服务还没起来就显示“无法访问此网站”
start "" /b powershell -NoProfile -WindowStyle Hidden -Command "Start-Sleep -Seconds 6; Start-Process 'http://localhost:8501'"

"%ROOT%python\python.exe" -m streamlit run app.py --server.port=8501 --server.address=localhost --browser.gatherUsageStats=false >>"%LOG%" 2>&1
set "CODE=%ERRORLEVEL%"
>>"%LOG%" echo [%date% %time%] 服务退出，退出码 %CODE%

echo.
echo 服务已停止（退出码 %CODE%）。
echo 启动日志：%LOG%
pause
exit /b 0

:NO_PYTHON
>>"%LOG%" echo [错误] 找不到 python\python.exe
echo.
echo [错误] 找不到 python\python.exe
echo 说明压缩包没有完整解压。请把整个压缩包重新解压到新文件夹后再试。
pause
exit /b 1

:NO_APP
>>"%LOG%" echo [错误] 找不到 app\app.py
echo.
echo [错误] 找不到 app\app.py
echo 说明压缩包没有完整解压。请把整个压缩包重新解压到新文件夹后再试。
pause
exit /b 1
