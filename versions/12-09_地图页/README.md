# CapeSafe · 好望角海域极端海浪智能识别与航行风险预警系统

挑战杯 2026 参赛作品（软件系统）。四个页面：**海况监测 / 极端海况识别 / 航线风险 / 船型对比**。

技术栈：Python + Streamlit + Plotly + Xarray；底图离线绘制，不依赖 cartopy、瓦片服务或网络。

---

## 快速开始

Windows 用户可直接**双击 `启动.bat`**：脚本会自动寻找可用的 Python（项目 `.venv` →
环境变量 `CAPESAFE_PYTHON` → 本机 Python → `py` 启动器），缺依赖时自动安装，然后打开
<http://localhost:8501>。命令行方式：

```bash
# 1. 安装依赖（建议用项目的虚拟环境）
pip install -r requirements.txt

# 2. 放数据：把 A 组数据包的 cmems_wave_YYYY.nc 放到 data/raw/
#    或把整个数据包解压到项目根目录（程序会自动找）
#    或用环境变量指定：
#    set CAPESAFE_DATA_DIR=D:\path\to\好望角数据包_2016-2025

# 3. 启动
streamlit run app.py
```

### 双击没反应 / 提示找不到 Python？

Windows 的 `python` 命令有可能指向**微软商店的空壳别名**（`WindowsApps\python.exe`），
执行时会提示 “Python was not found”。两种处理：

1. 找到本机真正的 `python.exe`，设置环境变量后再双击：
   ```bat
   set CAPESAFE_PYTHON=C:\Users\你的用户名\AppData\Local\Python\pythoncore-3.14-64\python.exe
   ```
2. 或安装 Python 3.11+（安装时勾选 *Add python.exe to PATH*），再双击 `启动.bat`。

`启动.bat` 会先验证 `streamlit / plotly / xarray / netCDF4` 四个依赖，缺了就自动
`pip install -r requirements.txt`（清华源），成功后再启动服务。

浏览器打开终端提示的地址（默认 <http://localhost:8501>）。

> ⚠️ 本应用是 Streamlit 应用，**不能**用 `python app.py` 直接运行。

---

## 目录结构

```
CapeSafe/
├─ app.py                  # 入口：侧边栏四页切换
├─ ui/                     # 四个页面
│  ├─ common.py            # 统一页头与占位版式
│  ├─ page_map.py          # ① 海况监测（可用）
│  ├─ page_extreme.py      # ② 极端海况识别（12-10 联调）
│  ├─ page_route.py        # ③ 航线风险（12-11 联调）
│  └─ page_compare.py      # ④ 船型对比（12-12 联调）
├─ core/
│  ├─ data.py              # 数据读盘层（load_field / month_slice / ocean_mask）
│  └─ geo.py               # 离线世界底图（Natural Earth 110m）
├─ data/
│  ├─ raw/                 # cmems_wave_2016.nc … cmems_wave_2025.nc
│  ├─ out/                 # A 组预计算统计场、质控记录（仅用于校验）
│  └─ geo/world_110m.json  # 海岸线数据
├─ .streamlit/config.toml  # 关闭邮箱提示与使用统计
├─ requirements.txt
├─ 接口清单.md              # 四页 ↔ 数据/算法接口冻结表
└─ README.md
```

---

## 数据说明

| 项 | 内容 |
|---|---|
| 来源 | CMEMS WAVERYS 全球海浪再分析（`GLOBAL_MULTIYEAR_WAV_001_032`） |
| 范围 | 30°S—42°S、15°E—25°E，61×51 格点（约 0.2°） |
| 时间 | 2016-01-01 00:00 — 2025-12-31 18:00 UTC，每日 4 个时次，共 14612 个时次 |
| 变量 | `swh` 有效波高 (m)、`mwp` 平均周期 Tm02 (s)、`mwd` 平均波向 (°) |
| 缺测 | 陆地格点为 NaN（约 25%），**不填零**；海上有效格点 2337 个 |

数据包支持三种布局，程序自动探测：

1. `data/raw/cmems_wave_YYYY.nc`
2. `data/cmems_wave_YYYY.nc`
3. `01_海浪_CMEMS/YYYY/cmems_wave_YYYY.nc`（好望角数据包 12-09 版）

中文路径已处理（netCDF4 在 Windows 中文路径下会报 `FileNotFoundError`，程序会先复制到纯英文临时目录）。

---

## 四页状态（2026-12-09）

| 页 | 名称 | 状态 | 说明 |
|---|---|---|---|
| ① | 海况监测 | ✅ 可用 | 年月 + 变量切换，Viridis 热力图 + 离线海岸线，图高 600 |
| ② | 极端海况识别 | 🚧 12-10 | 页面壳已就位，待接 `api.month_extreme` |
| ③ | 航线风险 | 🚧 12-11 | 待接 `api.route_risk` |
| ④ | 船型对比 | 🚧 12-12 | 待接 `api.compare_ships` |

接口约定见 [接口清单.md](接口清单.md)。

---

## 已验证（2026-12-09）

- **四页切换**：`streamlit.testing.v1.AppTest` 四页均无异常，页面标题正确
- **地图页数值**：2025-07 有效波高月均 **3.97 m**（最大 5.05 m），海上有效格点 **2337/3111**，月内 **124** 个时次
- **变量切换**：有效波高 3.97 m / 平均周期 **7.89 s** / 波向 235°，均正常出图
- **交叉核对**：本页读出的 2025-07 Tm02 月均 7.89 s，与 B 组《算法要点一页》的 7.89 s 完全一致
- **数据核对**：61×51、2337 海上格点、2016 闰年 1464 时次，与 A 组数据说明一致
- **浏览器实渲染**：Edge headless 1600×1300 四页截图（交付包 `docs/截图/`）
- **数据口径**：`mwd` 圆平均、`NaN` 保持不填零、月平均不参与 P95/P99

---

## 常见问题

**Q：侧边栏显示「数据未就绪」？**
把 `cmems_wave_2016.nc … cmems_wave_2025.nc` 放进 `data/raw/`，或设置 `CAPESAFE_DATA_DIR`。

**Q：页面打开很慢？**
首次读盘要打开 27 MB 的年度 nc 文件；换年月后会命中 `st.cache_data` 缓存。把整个项目放在纯英文路径下更快。

**Q：端口被占用？**
`streamlit run app.py --server.port 8502`。

**Q：地貌底图为什么不用 cartopy？**
cartopy 安装依赖 GEOS/PROJ，评委机器上容易失败；项目自带 Natural Earth 110m topojson，离线解码即可，答辩断网也能出图。
