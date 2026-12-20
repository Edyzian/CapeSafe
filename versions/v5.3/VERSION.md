# CapeSafe v5.3（四页版·早期完整包）

- **日期**：2026-12-12
- **主题**：早期四页版
- **源码入口**：`app/app.py`
- **本版说明**：v5.3 完整便携包中的 app 源码：海况监测 / 极端识别 / 航线风险 / 船型对比 + 事件新闻，含日期滚轮、缓存与图表模块；此版尚无独立总览与航向航速优化页，是从四页版走向 v6.8 的中间版本。
- **随附文档**：`使用说明.txt`、`app/docs/`、`app/README.md`

## 目录

- `app/`：Streamlit 应用源码、核心算法、静态资源、技术文档与 `data/geo` 离线底图/事故样本
- 原离线包随附说明与启动/自检脚本（保留原文）
- 未包含：便携 `python/`、`app/data/raw` 与 `app/data/clean` 的 CMEMS/ERA5 数据、`cache/`、离线 zip

## 运行

本目录是源码归档，不含便携 Python 与数据。请安装 `requirements.txt`，把 CMEMS/ERA5 数据放到
`data/raw`（v7.0/v5.3/v0.3 为 `app/data/raw`）与 `data/clean` 后运行 `streamlit run app.py`；
或使用对应的完整离线交付包。
