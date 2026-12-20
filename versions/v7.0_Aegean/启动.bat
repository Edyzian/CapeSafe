@echo off
chcp 65001 >nul
title CapeSafe v7.0 · 晴海版 · 好望角海域航行风险预警系统
setlocal EnableExtensions
set "ROOT=%~dp0"
set "LOG=%ROOT%启动日志.txt"
>"%LOG%" echo [%date% %time%] ===== 启动 CapeSafe v7.0 =====
>>"%LOG%" echo 版本：晴海版（AEGEAN）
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
echo   CapeSafe v7.0 好望角海域航行风险预警系统（便携版）
echo   当前版本：晴海版 · AEGEAN
echo.
echo   正在启动，首次解压后首次启动可能需要 10-30 秒（杀毒扫描/冷启动）。
echo   浏览器会在服务就绪后自动打开：
echo       http://localhost:8501
echo.
echo   浏览器没有自动打开？等本窗口出现 Local URL 后手动打开上面的地址，
echo   或双击「环境自检.bat」检查。
echo   关闭本窗口即停止服务。
echo ================================================================
echo.

rem 轮询服务健康检查，就绪后再开浏览器，避免“无法访问此网站”
start "" /b powershell -NoProfile -WindowStyle Hidden -Command "for($i=0;$i -lt 120;$i++){ try { if((Invoke-WebRequest -Uri 'http://localhost:8501/_stcore/health' -UseBasicParsing -TimeoutSec 1).StatusCode -eq 200){ break } } catch {}; Start-Sleep -Seconds 1 }; Start-Process 'http://localhost:8501'"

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
