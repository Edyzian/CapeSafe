# CapeSafe v1.1（四页版·代码版）

- **日期**：2026-12-11
- **主题**：四页版（浅色）
- **源码入口**：`app.py`
- **本版说明**：v1.1 修正版代码快照（来自 `CapeSafe_v1.1_代码版_2026-12-11.zip`）；四页结构，随附 `v1.1变更说明.md`。v1.0–v1.2 的早期演进说明保留在 docs 中。
- **随附文档**：`v1.1变更说明.md`、`README.md`、`接口清单.md`、`docs/`

## 目录

- `app/`：Streamlit 应用源码、核心算法、静态资源、技术文档与 `data/geo` 离线底图/事故样本
- 原离线包随附说明与启动/自检脚本（保留原文）
- 未包含：便携 `python/`、`app/data/raw` 与 `app/data/clean` 的 CMEMS/ERA5 数据、`cache/`、离线 zip

## 运行

本目录是源码归档，不含便携 Python 与数据。请安装 `requirements.txt`，把 CMEMS/ERA5 数据放到
`data/raw`（v7.0/v5.3/v0.3 为 `app/data/raw`）与 `data/clean` 后运行 `streamlit run app.py`；
或使用对应的完整离线交付包。
