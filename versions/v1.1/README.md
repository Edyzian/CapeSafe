# CapeSafe · 好望角海域极端海浪智能识别与航行风险预警系统

挑战杯 2026 参赛作品（软件系统）。四个页面：**海况监测 / 极端海况识别 / 航线风险 / 船型对比**。

技术栈：Python + Streamlit + Plotly + Xarray；底图离线绘制，不依赖 cartopy、瓦片服务或网络。

---

## 快速开始

Windows 用户可直接**双击 `启动.bat`**：脚本会自动寻找可用的 Python（项目 `.venv` →
环境变量 `CAPESAFE_PYTHON` → 本机 Python → `py` 启动器），缺依赖时自动安装，然后打开
<http://localhost:8501>。命令行方式：

```bash
pip install -r requirements.txt
streamlit run app.py
```

### 双击没反应 / 提示找不到 Python？

Windows 的 `python` 命令有可能指向**微软商店的空壳别名**（`WindowsApps\python.exe`）。
设置环境变量指向真正的解释器后再双击：

```bat
set CAPESAFE_PYTHON=C:\Users\你的用户名\AppData\Local\Python\pythoncore-3.14-64\python.exe
```

或安装 Python 3.11+（勾选 *Add python.exe to PATH*）。

---

## 目录结构

```
CapeSafe/
├─ app.py                  # 入口：侧边栏四页切换
├─ ui/
│  ├─ common.py            # 统一页头
│  ├─ mapbase.py           # 公共底图（离线 Natural Earth 110m）+ 坐标轴
│  ├─ page_map.py          # ① 海况监测
│  ├─ page_extreme.py      # ② 极端海况识别
│  ├─ page_route.py        # ③ 航线风险
│  └─ page_compare.py      # ④ 船型对比
├─ core/
│  ├─ data.py              # 数据读盘层（load_field / month_slice / ocean_mask）
│  ├─ geo.py               # 离线世界底图
│  ├─ cmems.py             # B 组算法 → core.data 适配层（含 ERA5 风场）
│  ├─ api.py               # B 组算法接口层 v0.3（四页共用）
│  ├─ threshold.py / risk.py / ships.py / route.py / sample.py
├─ cache/
│  └─ thresholds_cmems_2016_2025.npz   # 逐格点 P95/P99 阈值
├─ data/
│  ├─ raw/cmems_wave_2016.nc … 2025.nc # 分年海浪（约 261 MB）
│  ├─ clean/capesafe_clean_2016_2025.nc # 十年风浪清洁数据（约 792 MB，含风场）
│  ├─ out/                              # A 组预计算统计与质控
│  └─ geo/world_110m.json
├─ docs/                   # 说明、走查记录、四页截图、B 算法文档
├─ 启动.bat / README.md / 接口清单.md
```

---

## 数据说明

| 项 | 内容 |
|---|---|
| 海浪 | CMEMS WAVERYS 全球海浪再分析（`GLOBAL_MULTIYEAR_WAV_001_032`），0.2°，61×51 |
| 风场 | ERA5 10 m 风，已双线性插值到 0.2° 海浪网格，`wind_speed = √(u10²+v10²)` |
| 时间 | 2016-01-01 00:00 — 2025-12-31 18:00 UTC，每日 4 时次，共 14612 个时次 |
| 变量 | `swh` 有效波高 m、`mwp` Tm02 周期 s、`mwd` 波向 °、`u10/v10/wind_speed` 风 |
| 缺测 | 陆地格点 NaN（约 25%），不填零；海上有效格点 2337 个 |

数据包支持多种布局，程序自动探测：`data/raw/`、`data/cmems_wave/`、`01_海浪_CMEMS/YYYY/`，
也可用环境变量 `CAPESAFE_DATA_DIR` 指定。中文路径已处理（自动转存到英文临时目录）。

---

## 附：乐版极端识别（C 组 12-09 原版）

乐 12.9 的原版应用（两页：极端识别 / 事件新闻）**未做任何代码改动**，放在零安装便携包的
`LeVersion/` 目录里，由 `打开乐版.bat` 启动（端口 8503）。本项目目录只保留四页应用。

- 便携包解压后：双击 `打开乐版.bat` → <http://localhost:8503>；
- 事件新闻是原版的独立页面（`/news`），从红区弹窗进入；
- 乐版数据在其 `LeVersion/data/raw/`（随包自带）；
- 建议便携包解压到英文路径，乐版对中文路径兼容有限。

---

## 四页状态（2026-12-09 整合版）

| 页 | 名称 | 状态 | 说明 |
|---|---|---|---|
| ① | 海况监测 | ✅ 可用 | 年月 + 变量切换，Viridis 热力图 + 离线海岸线，图高 600 |
| ② | 极端海况识别 | ✅ 可用 | C 组 12-09 原版：月平均场空间分位 P95/P99、8 邻域事件编号可点击、事件新闻标签 |
| ③ | 航线风险 | ✅ 可用 | 预设/自定义航线、船型与航速、风险场+航线、沿程剖面、危险航段 |
| ④ | 船型对比 | ✅ 可用 | 三船型风险对比表、风险场并排、指标柱状图、参数权重表、沿程对比 |

接口约定见 [接口清单.md](接口清单.md)。

---

## 已验证（2026-12-09）

- **四页切换**：`AppTest` 四页均无异常，浏览器 1600×1300 实渲染截图见 `docs/截图/`
- **① 海况**：2025-07 有效波高月均 **3.97 m**（最大 5.05），海上格点 2337/3111，124 时次
- **② 极端**（C 组 12-09 版）：2025-01 月均空间 P95 阈值 **3.55 m**，红区 **117 格点 / 3 个 8 邻域连通事件**；阈值按当月海上有效格点空间分位计算，页面已标注“仅用于界面识别演示”
- **② 备选**（B 组逐格点版，未启用）：2025-07 逐格点超阈事件 11047 次、峰值时次超阈 2220/2337 格点、P95 阈值 1.65—6.50 m
- **③ 航线**：好望角外海穿越 **772.9 km / 20.9 h**，沿程最大风险 0.47
- **④ 对比**：面平均风险 集装箱 0.417 / 散货 0.422 / 油轮 0.406；高风险面积 10.4% / 13.7% / 3.3%
- **数据口径**：`mwd` 圆平均、NaN 不填零、月平均不参与 P95/P99、缺风不填 0

---

## 常见问题

**Q：侧边栏显示「数据未就绪」？**
确认 `data/raw/cmems_wave_2016.nc … 2025.nc` 与 `cache/thresholds_cmems_2016_2025.npz` 都在。

**Q：页面打开很慢？**
首次要打开 27 MB 分年文件与 792 MB 十年风浪文件；换年月后会命中 `st.cache_data` 缓存。
放在纯英文路径下（如 `D:\CapeSafe`）比中文路径更快。

**Q：端口被占用？**
`streamlit run app.py --server.port 8502`，或关掉之前的黑窗口。

**Q：底图为什么不用 cartopy？**
cartopy 安装依赖 GEOS/PROJ，评委机器上容易失败；项目自带 Natural Earth 110m topojson，
离线解码即可，答辩断网也能出图。
