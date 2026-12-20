# CapeSafe v2.7（四页版·代码版）

- **归档日期**：2026-12-12
- **主题**：浅色/单主题（四页版）
- **源码入口**：`app.py`
- **本版说明**：四页版代码：海况监测、极端海况识别、航线风险、船型对比与事件新闻；含核心算法、页面、离线底图、B 算法正式 V1.0 文档与算例（非代码类办公文档已过滤）。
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
