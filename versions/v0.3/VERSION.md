# CapeSafe v0.3 便携包（代码内 APP_VERSION 显示 v0.2）

- **日期**：2026-12-09
- **主题**：早期四页版（浅色）
- **源码入口**：`app/app.py`
- **本版说明**：12-09 的完整四页便携包：海况监测 / 极端海况识别 / 航线风险 / 船型对比，含核心算法、离线底图与数据接口；此版尚无独立总览、事件新闻页与航向航速优化页。包名为 v0.3，但 app.py 内 APP_VERSION 为 v0.2（2026-12-09），归档时保留原样。
- **随附文档**：`使用说明.txt`、`app/README.md`、`app/接口清单.md`、`app/docs/`

## 目录

- `app/`：Streamlit 应用源码、核心算法、静态资源、技术文档与 `data/geo` 离线底图/事故样本
- 原离线包随附说明与启动/自检脚本（保留原文）
- 未包含：便携 `python/`、`app/data/raw` 与 `app/data/clean` 的 CMEMS/ERA5 数据、`cache/`、离线 zip

## 运行

本目录是源码归档，不含便携 Python 与数据。请安装 `requirements.txt`，把 CMEMS/ERA5 数据放到
`data/raw`（v7.0/v5.3/v0.3 为 `app/data/raw`）与 `data/clean` 后运行 `streamlit run app.py`；
或使用对应的完整离线交付包。
