# CapeSafe v7.0 双主题 · 晴海 AEGEAN

- **日期**：2026-12-14
- **主题**：Aegean 晴海（双主题之一）
- **源码入口**：`app/app.py`
- **本版说明**：v7.0 界面重做版：按软著申报书图 1–图 4 的图例语言重做全部界面；含总览（Hero + 三块态势板 + 四个主界面入口）、四个主界面（海况监测 / 极端识别 / 航线风险 / 船型对比）与事件新闻；本包默认 Aegean 晴海主题。此版尚无航向航速优化页与方向谱（后续版本加入）；与另一主题包代码基本一致、默认主题不同。
- **随附文档**：`README_v7.0.md`、`版本说明.md`、`设计说明_UI_v7.0.md`、`使用说明.txt`、`app/docs/`

## 目录

- `app/`：Streamlit 应用源码、核心算法、静态资源、技术文档与 `data/geo` 离线底图/事故样本
- 原离线包随附说明与启动/自检脚本（保留原文）
- 未包含：便携 `python/`、`app/data/raw` 与 `app/data/clean` 的 CMEMS/ERA5 数据、`cache/`、离线 zip

## 运行

本目录是源码归档，不含便携 Python 与数据。请安装 `requirements.txt`，把 CMEMS/ERA5 数据放到
`data/raw`（v7.0/v5.3/v0.3 为 `app/data/raw`）与 `data/clean` 后运行 `streamlit run app.py`；
或使用对应的完整离线交付包。
