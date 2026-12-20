# 12-09 算法便携包（B 组算法 v0.2，2026-12-08/09）

B 组算法模块的早期便携包：`capesafe/core/`（逐格点阈值、风险指数、遭遇周期、航线剖面与
`api` 接口）、`scripts/` 验证/预计算脚本、`docs/` 算法说明，以及一个把算法“点开看”的
Streamlit 预览界面 `capesafe/app_preview.py`（不是正式四页应用；正式四页见
`12-09_地图页` 与 `v2.7`）。

- 原 README 标注：**当前版本 v0.2（2026-12-08）：真实数据版**。
- 顶层 `启动CapeSafe.bat`、`打开浏览器.bat`、`使用说明.txt` 来自原便携包，需要便携
  `python/` 与数据；本仓库不含运行时/数据。
- 已排除：`data/`、`cache/`、`.streamlit/credentials.toml`、本地测试脚本 `.apptest.py`。
