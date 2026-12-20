# CapeSafe v7.6（双主题）

- **归档日期**：2026-12-15
- **主题**：Abyss 夜航 / Aegean 日间 双主题
- **源码入口**：`app/app.py`
- **本版说明**：最新归档版本。地图缩放约束（初始视图即最小视图，只能放大、平移不越界）、海况监测波向箭头按有效波高分级着色、7 页完整长截图；保留 v7.5 的浏览器打开修复、v7.4 帮助框修复、v7.3 总览精简/单次框选、v7.2 双主题与中文路径暂存等全部能力。
- **详细文档**：`变更说明.md`、`使用说明.txt`、`app/docs/`（B 算法、数据验收等；办公文档与内部报告已过滤）

另含 `screenshots/`：完整页面长截图、波向视图与截图清单。

## 目录

- `app/`：Streamlit 应用源码、核心算法、静态资源、技术文档与 `data/geo` 离线底图/事故样本
- `变更说明.md` / `使用说明.txt`：原离线交付包随附说明（保留原文）
- `启动.bat`、`check.py`、`launch.py`、`tests.py`、`open_browser.ps1` 等：原离线包的启动与自检脚本
- 未包含：`python/` 便携运行时、`app/data/raw` 与 `app/data/clean` 的 CMEMS/ERA5 数据、`cache/`、离线 zip

## 运行

本目录是源码归档，不含便携 Python 与数据。请先准备 Python 环境并安装 `app/requirements.txt`，
再把 CMEMS/ERA5 数据放入 `app/data/raw`（`cmems_wave_YYYY.nc`）与 `app/data/clean`
（`capesafe_clean_2016_2025.nc`），按 `app/scripts/precompute_cache.py` 生成缓存后运行
`streamlit run app.py`；或直接使用对应的完整离线交付包。
