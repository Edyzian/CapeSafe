# 归档说明（ARCHIVE）

- **仓库**：<https://github.com/Edyzian/CapeSafe>
- **归档日期**：2026-12-20
- **归档范围**：当前工作区可恢复的 CapeSafe 历版源码、启动脚本、技术文档与截图
- **统计**：823 个文件，约 222.5 MiB（未压缩）；最大文件如下

- `versions/v7.6/app/static/fonts/NotoSerifSC-VF.ttf` — 23.97 MiB
- `versions/v7.5/app/static/fonts/NotoSerifSC-VF.ttf` — 23.97 MiB
- `versions/v7.4/app/static/fonts/NotoSerifSC-VF.ttf` — 23.97 MiB
- `versions/v7.3/app/static/fonts/NotoSerifSC-VF.ttf` — 23.97 MiB
- `versions/v7.6/app/static/fonts/NotoSansSC-VF.ttf` — 16.95 MiB

（最大的两个文件是 v7.x 双主题主题字体 Noto Sans/Serif SC；Git 对相同内容只存一份。）

## 归档来源

| 归档目录 | 来源（本机现存） | 说明 |
|---|---|---|
| `versions/v7.6` | `CapeSafe_v7.6_双主题_2026-12-15` 离线包 + `v7.6_完整页面截图` | 完整源码、脚本、文档、完整页面截图 |
| `versions/v7.5` | `CapeSafe_v7.5_双主题_2026-12-15` | 完整源码 |
| `versions/v7.4` | `CapeSafe_v7.4_双主题_2026-12-14` | 完整源码 |
| `versions/v7.3` | `CapeSafe_v7.3_双主题_2026-12-14` | 完整源码 |
| `versions/v6.8` | `capesafe/`（APP_VERSION v6.8，12-13） | 四页版 + 事件新闻 |
| `versions/v2.7` | `CapeSafe_v2.7_代码版_2026-12-12.zip` 解压 | 四页代码版 |
| `versions/12-09_地图页` | `CapeSafe_12-09_地图页.zip` / `_stage/CapeSafe_12-09` | 早期地图页/四页骨架 |
| `versions/12-08_骨架` | `CapeSafe_12-08_骨架.zip` / `_stage/CapeSafe_12-08_骨架` | 最早四页骨架 |
| `legacy/v0.7_资料` | `v07/` | v0.7 资料；无 `app.py` |
| `legacy/12-08_数据应用` | `_ref/le1208/CapeSafe-Portable/app` | 数据读取原型 |
| `legacy/12-09_数据交接工具` | `_ref2/le1209/十年风浪清洁数据_2016-2025` | 清洁数据合并/质控原型 |
| `legacy/12-10_模块` | `_ref3/le_compare`、`le_route`、`hou`、`ran` | 模块化原型 |

## 过滤规则

复制时自动排除：

- 目录：`cache/`、`__pycache__/`、`.staging/`、`.venv/`、`python/`、`runtime/`、`node_modules/`；
- 数据：`data/raw/`、`data/clean/`、`data/out/` 的 `.nc`、`.npz`（`data/geo` 底图除外）；
- 文件类型：`.docx`、`.pdf`、`.pptx`、`.mp4`、`.zip`、`.7z`、`.pyc`、`.log`、`.exe`、`.dll`、`.pyd`、`.woff`；
- 内部/个人材料：`报告/`、`reference/`、`走查记录*`、`验收报告*`、`发群消息.md`、`自测记录.txt`、`启动日志.txt`；
- 其他：`参考对照` 中的大文件在 `legacy/12-08_数据应用` 仅保留小型 CSV/MD；`runtime` 下大文件全部排除。

保留：

- 全部应用源码（`*.py`）、`requirements.txt`、`.streamlit/config.toml`、`启动.bat`/自检脚本、
  `README.md`/`接口清单.md`/`变更说明.md`/`使用说明.txt`；
- 技术文档：`docs/B算法` 的 Markdown、图片、算例 CSV/JSON（过滤 Word/PDF）；
  `docs/数据验收` 的 CSV/JSON/Python（过滤 PDF）；`docs/截图`、`figs`；
- `data/geo/` 离线海岸线/海陆掩膜、`data/accidents.json`、占位说明文件；
- `static/` 字体（界面必需）与 v7.6 完整页面截图；
- 早期原型目录中的源码与说明。

## 未归档/缺失版本

- v6.9、v7.0、v7.1、v7.2（单主题夜航指挥台迭代）源码不在本机；
- v7.2 双主题版、Abyss/Aegean 初始双主题版（8511/8512）源码不在本机；
  v7.3 变更说明明确写其基于 `CapeSafe_v7.2_双主题_2026-12-14` 升级；
- v0.3–v0.6、v0.8–v1.2 的完整代码未保留（仅 v0.4–v1.2 变更说明随 v6.8/v2.7 的 docs 保存）；
- 本机无完整离线包入仓：原始数据、便携 Python、缓存、离线 ZIP、答辩/软著/报告/视频均未上传。

## 完整性校验（仓库侧）

- 文件数：823；未压缩大小约 222.5 MiB；
- 无 `.nc` 大文件、无 `.docx/.pdf/.pptx/.mp4/.zip`、无 `__pycache__`/`cache`；
- 每个版本保留原 `变更说明.md`、`使用说明.txt`（如有）与源码；新增 `VERSION.md` 说明来源与缺失项。
- 如需重新生成完整可运行环境：使用对应离线交付包中的 `python/`、`app/data/raw`、`app/data/clean`、
  `cache/` 与 `启动.bat`；本仓库只承担版本源码与文档归档。
