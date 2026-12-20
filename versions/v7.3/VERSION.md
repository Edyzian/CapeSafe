# CapeSafe v7.3（双主题）

- **归档日期**：2026-12-14
- **主题**：Abyss 夜航 / Aegean 日间 双主题
- **源码入口**：`app/app.py`
- **本版说明**：双主题版增量更新：总览移除三块态势板与旧 Hero 按钮，保留 Hero 地图；修复框选取点模式需要框两次才添加航线的问题；继承 v7.2 双主题、中文路径数据暂存、优化页与遭遇分析等能力。
- **详细文档**：`变更说明.md`、`使用说明.txt`、`app/docs/`（B 算法、数据验收等；办公文档与内部报告已过滤）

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
