# 归档说明（ARCHIVE）

- **仓库**：<https://github.com/Edyzian/CapeSafe>
- **归档日期**：2026-12-20（历版源码归档）
- **归档范围**：当前工作区与 `E:\比赛\挑战杯2026\成果` 中可恢复的 CapeSafe 历版源码、技术文档与截图
- **统计**：1526 个文件，约 376.1 MiB（未压缩）；最大文件如下

- `versions/v7.6/app/static/fonts/NotoSerifSC-VF.ttf` — 23.97 MiB
- `versions/v7.5/app/static/fonts/NotoSerifSC-VF.ttf` — 23.97 MiB
- `versions/v7.4/app/static/fonts/NotoSerifSC-VF.ttf` — 23.97 MiB
- `versions/v7.3/app/static/fonts/NotoSerifSC-VF.ttf` — 23.97 MiB
- `versions/v7.0_Aegean/app/static/fonts/NotoSerifSC-VF.ttf` — 23.97 MiB

（最大的是 v7.x 双主题字体 Noto Serif/Sans SC；Git 对相同内容只存一份。）

## 归档来源

| 归档目录 | 来源 | 说明 |
|---|---|---|
| `versions/v7.6` | `交付/CapeSafe_v7.6_双主题_2026-12-15` + `v7.6_完整页面截图` | 完整源码、脚本、文档、完整页面截图 |
| `versions/v7.5` | `CapeSafe_v7.5_双主题_2026-12-15` | 完整源码 |
| `versions/v7.4` | `CapeSafe_v7.4_双主题_2026-12-14` | 完整源码 |
| `versions/v7.3` | `CapeSafe_v7.3_双主题_2026-12-14` | 完整源码 |
| `versions/v7.0_Abyss` / `v7.0_Aegean` | `成果/乐/1214/CapeSafe_v7.0_Abyss_2026-12-14.zip`、`CapeSafe_v7.0_Aegean_2026-12-14.zip` | v7.0 界面重做版的双主题两包 |
| `versions/v6.8` | `capesafe/`（APP_VERSION v6.8） | 四页版 + 事件新闻 |
| `versions/v5.3` | `成果/朱/1212/CapeSafe_v5.3_2026-12-12.zip` | 早期四页完整包 |
| `versions/v2.7` | `CapeSafe_v2.7_代码版_2026-12-12.zip` | 四页代码版 |
| `versions/v1.9` | `成果/朱/1211/CapeSafe_v1.9_代码版_2026-12-11.zip` | v1.9 代码版 + 变更说明 |
| `versions/v1.1` | `成果/朱/1210/CapeSafe_v1.1_代码版_2026-12-11.zip` | v1.1 修正版代码 + 变更说明 |
| `versions/v0.3` | `成果/朱/12.9/CapeSafe_Portable_免安装_v0.3_2026-12-09/…/app` | v0.3 便携包（代码内 v0.2） |
| `versions/12-09_地图页` | `CapeSafe_12-09_地图页.zip` / `_stage/CapeSafe_12-09` | 早期地图页/四页骨架 |
| `versions/12-08_骨架` | `CapeSafe_12-08_骨架.zip` / `_stage/CapeSafe_12-08_骨架` | 最早四页骨架 |
| `legacy/v0.7_资料` | `v07/` | v0.7 资料；无 `app.py` |
| `legacy/12-08_数据应用` | `_ref/le1208/CapeSafe-Portable/app` | 数据读取原型 |
| `legacy/12-09_数据交接工具` | `_ref2/le1209/十年风浪清洁数据_2016-2025` | 清洁数据合并/质控原型 |
| `legacy/12-09_算法便携包` | `_ref2/ran1209/CapeSafe_Portable_2026-12-09` | B 组算法 v0.2、预览界面、脚本与算法文档 |
| `legacy/12-10_模块` | `_ref3/le_compare`、`le_route`、`hou`、`ran` | 模块化原型 |
| `legacy/版本升级脚本` | `_patch/bump_v*.py`、`v*.py` | v1.0→v5.9 版本/页面升级补丁脚本 |

## 过滤规则

复制时自动排除：

- 目录：`cache/`、`__pycache__/`、`.staging/`、`.venv/`、`python/`、`runtime/`、`node_modules/`；
- 数据：`data/raw/`、`data/clean/`、`data/out/` 的 `.nc`、`.npz`（`data/geo` 底图除外）；
- 文件类型：`.docx`、`.pdf`、`.pptx`、`.mp4`、`.zip`、`.7z`、`.pyc`、`.log`、`.exe`、`.dll`、`.pyd`、`.woff`；
- 内部/个人材料：`报告/`、`reference/`、`走查记录*`、`验收报告*`、`发群消息.md`、`自测记录.txt`、
  `启动日志.txt`、`credentials.toml`、`.apptest.py`；
- 成果目录中的报告、论文、答辩材料、申报书与软著材料不纳入本仓库；仅保留其中可恢复的源码版本与算法资料；
  视频与其他成员的旧版压缩包未上传；
- 其他：`参考对照` 中的大文件在 `legacy/12-08_数据应用` 仅保留小型 CSV/MD；`runtime` 下大文件全部排除。

保留：

- 全部应用源码（`*.py`）、`requirements.txt`、`.streamlit/config.toml`、启动/自检脚本、
  `README.md`/`接口清单.md`/`变更说明.md`/`使用说明.txt`；
- 技术文档：`docs/B算法` 的 Markdown、图片、算例 CSV/JSON（过滤 Word/PDF）；
  `docs/数据验收` 的 CSV/JSON/Python（过滤 PDF）；`docs/截图`、`figs`；
- `data/geo/` 离线海岸线/海陆掩膜、`data/accidents.json`、占位说明文件；
- `static/` 字体（界面必需）与 v7.6 完整页面截图；
- 早期原型目录中的源码与说明。

## 版本覆盖与缺失

现归档版本：`v7.6`、`v7.5`、`v7.4`、`v7.3`、`v7.0_Abyss`、`v7.0_Aegean`、`v6.8`、`v5.3`、
`v2.7`、`v1.9`、`v1.1`、`v0.3`、`12-09_地图页`、`12-08_骨架`；以及 legacy 中的
v0.7 资料、B 组算法 v0.2 便携包、数据应用/交接工具、12-10 模块与 v1.0→v5.9 升级脚本。

仍缺失完整源码：

- v0.4–v1.0、v1.2–v1.8、v2.0–v2.6、v2.8–v5.2、v6.0–v6.7：原项目 `capesafe` 在同一目录持续升级，
  没有为每个小版本保留独立目录；仅留 v0.4–v1.2 变更说明、v0.7 资料与升级脚本；
- v6.9、v7.1、v7.2（单主题迭代与双主题 v7.2 / 初始 8511/8512 版）源码不在本机；
- 本机无完整离线包入仓：原始数据、便携 Python、缓存、离线 ZIP、视频与成果类文档均未上传。

## 完整性校验（仓库侧）

- 文件数：1526；未压缩大小约 376.1 MiB；
- 无 `.nc` 大文件、无 `.docx/.pdf/.pptx/.mp4/.zip`、无 `__pycache__`/`cache`；
- 每个版本保留原 `变更说明.md`、`使用说明.txt`（如有）与源码；新增 `VERSION.md` 说明来源与缺失项；
- 如需重新生成完整可运行环境：使用对应离线交付包中的 `python/`、`app/data/raw`、`app/data/clean`、
  `cache/` 与 `启动.bat`；本仓库只承担版本源码与文档归档。
