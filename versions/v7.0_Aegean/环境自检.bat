@echo off
chcp 65001 >nul
title CapeSafe v7.0 环境自检
setlocal EnableExtensions
cd /d "%~dp0"

echo ============================================================
echo   CapeSafe v7.0 环境自检（把本窗口截图发给队长即可定位问题）
echo ============================================================
echo.
echo 当前目录：%CD%
echo 版本：晴海版（AEGEAN）
echo.
if exist "python\python.exe" (echo [OK]   python\python.exe) else (echo [缺失] python\python.exe   ^<-- 压缩包没解压完整)
if exist "python\Lib\site-packages\streamlit" (echo [OK]   streamlit 依赖) else (echo [缺失] streamlit 依赖)
if exist "app\app.py" (echo [OK]   app\app.py) else (echo [缺失] app\app.py)
if exist "app\ui\page_home.py" (echo [OK]   总览页 page_home.py) else (echo [缺失] app\ui\page_home.py)
if exist "app\ui\_base.css" (echo [OK]   设计系统 _base.css) else (echo [缺失] app\ui\_base.css)
if exist "app\ui\palette.py" (echo [OK]   0–8 标准色 palette.py) else (echo [缺失] app\ui\palette.py)
if exist "app\static\fonts\NotoSansSC-VF.ttf" (echo [OK]   内置中文字体) else (echo [缺失] app\static\fonts)
if exist "app\data\raw\cmems_wave_2025.nc" (echo [OK]   分年海浪数据) else (echo [缺失] app\data\raw\cmems_wave_*.nc)
if exist "app\data\clean" (echo [OK]   十年风浪数据目录) else (echo [缺失] app\data\clean)
if exist "app\cache\thresholds_cmems_2016_2025.npz" (echo [OK]   阈值缓存) else (echo [缺失] 阈值缓存)
echo.
echo ---- 当前主题 ----
if exist "app\ui\theme.txt" (type "app\ui\theme.txt") else (echo [缺失] app\ui\theme.txt)
echo.
echo ---- Python 版本 ----
"python\python.exe" --version 2>nul || echo [失败] python 无法运行
echo.
echo ---- 8501 端口 ----
netstat -ano | findstr ":8501"
if errorlevel 1 echo [未占用]
echo.
echo 自检结束，按任意键关闭。
pause >nul
