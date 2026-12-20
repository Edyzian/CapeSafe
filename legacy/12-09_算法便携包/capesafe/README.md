# CapeSafe · B 组算法模块（真实数据版）

好望角海域极端海浪智能识别与航行风险预警系统（CapeSafe）的**算法层**代码。
本目录由团队 B 组（算法）维护，负责四个核心算法模块，并把它们封装成
Streamlit 界面可以直接调用的接口。

> 项目背景：红海危机后船舶绕行好望角，暴露在厄加勒斯强流区的极端海浪中。
> 软件用 8 天做一个“选时间→看海况→识别极端区→画航线→出风险曲线→换船型再算”
> 能跑通的演示原型（见 `CapeSafe_软件研发计划书.docx`）。

**当前版本 v0.2（2026-12-08）：真实数据版。**
A 组已交付 CMEMS WAVERYS 2016—2025 真实格点数据，B 组四个模块已全部在真实数据上
跑通：逐格点 P95/P99 阈值、多因子风险指数、船舶遭遇周期、航线沿程风险剖面，
并输出 Streamlit 接口层 `core/api.py`。

---

## 1. 目录结构

```
capesafe/
├─ core/                     # ★ B 组负责的算法模块
│  ├─ threshold.py           # 逐格点 P95/P99 阈值 + 极端海况布尔掩膜
│  ├─ risk.py                # 多因子归一化加权 + 船型权重 → 0—1 风险指数
│  ├─ ships.py               # 三种船型参数 + 船舶遭遇周期 ωe（含 Tm02→Tp 近似）
│  ├─ route.py               # 大圆插值 → 逐节点风险剖面
│  ├─ cmems.py               # 真实 CMEMS NetCDF 数据访问层（新）
│  ├─ api.py                 # Streamlit 界面调用的算法接口层（新）
│  └─ sample.py              # 无真实数据时的合成样本场（★ 禁止用于研究结果）
├─ tests/                    # 单元测试 + 真实数据集成测试（共 84 条）
│  ├─ test_threshold.py      # 23 条
│  ├─ test_risk_ships.py     # 18 条
│  ├─ test_route.py          # 23 条
│  ├─ test_risk_extensions.py#  8 条（风项缺测、Tm02→Tp）
│  ├─ test_real_data.py      # 12 条（真实数据 + Streamlit 接口集成）
│  └─ run_all.py             # 一次跑完全部测试
├─ scripts/
│  ├─ precompute_real.py     # 真实数据：逐格点阈值预计算 + 与 A 组辅助场核验
│  ├─ demo_real.py           # 真实数据：出 5 张演示图 + 算例数字
│  ├─ check_api.py           # Streamlit 接口冒烟测试（界面联调前先跑）
│  ├─ validate_with_csv.py   # 真实统计 CSV + 合成样本：算例数字（Markdown）
│  ├─ demo_b.py              # 合成样本演示（无真实数据时的后备）
│  ├─ md_to_docx.py          # Markdown → Word
│  └─ plot_utils.py          # 中文字体、配色、保存
├─ data/csv/                 # A 组交付的 4 个域尺度统计表（只读）
├─ cache/                    # 阈值缓存 npz + 算例数字 JSON + 合成样本 nc
├─ figs/                     # 演示图：figs/*（合成）、figs/real/*（真实数据）
├─ docs/                     # 算例数字、算法说明附录、算法要点一页
└─ requirements.txt
```

> 计划书里约定的 A/C/队长文件（`app.py`、`core/data.py`、`ui/page_*.py`）不在本目录内。
> B 组实现遵循计划书 3.2 节接口约定，可直接对接；A 组的 `core/data.py` 到位后，
> 把 `core/cmems.py` 的读取函数替换过去即可。

---

## 2. 快速开始（真实数据）

```bash
pip install -r requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple

# 0) 确认数据包位置：默认找 C:\Users\军婷\Desktop\CapeSafe_CMEMS海浪_2016-2025
#    放到别处时设置环境变量 CAPESAFE_CMEMS_DIR 指向数据包根目录

# 1) 一次性预计算逐格点 P95/P99 阈值（约 7 s，生成 cache/thresholds_cmems_2016_2025.npz）
python scripts/precompute_real.py

# 2) 全部单元测试 + 真实数据集成测试（84 条）
python tests/run_all.py

# 3) Streamlit 接口冒烟测试（界面组联调前先跑）
python scripts/check_api.py

# 4) 生成真实数据演示图（figs/real/）与算例数字
python scripts/demo_real.py
```

输出：

| 产物 | 内容 | 对应界面 |
|---|---|---|
| `figs/real/fig_real01_wave_field.png` | 冬/夏季月平均波高、P95 阈值场、峰值快照 | 界面① 海况监测 |
| `figs/real/fig_real02_extreme_mask.png` | P95/P99 极端区标红、逐月超阈次数、事件数 | 界面② 极端识别 |
| `figs/real/fig_real03_risk_map.png` | 风险指数场、四级分级、船型差异、三船型柱状 | 界面③④ |
| `figs/real/fig_real04_route_profile.png` | 航线 + 沿程风险曲线（三船型） | 界面③ 航线风险 |
| `figs/real/fig_real05_validation.png` | 与 A 组辅助场逐格点核验 | 报告附录 |
| `docs/算例数字_真实数据.md` | 真实数据阈值/掩膜/域统计/核验数字 | 报告引用 |

没有真实数据包时，可退回合成样本流程：`python scripts/demo_b.py`
（`core/sample.py` 生成的合成场仅用于联调演示，**禁止**写进论文/申报书）。

---

## 3. 数据（A 组 2026-12-08 交付）

| 项目 | 内容 |
|---|---|
| 主数据 | CMEMS WAVERYS（`GLOBAL_MULTIYEAR_WAV_001_032`，数据集 `cmems_mod_glo_wav_my_0.2deg_PT3H-i`） |
| 时间 | 2016-01-01 00:00 — 2025-12-31 18:00 UTC，共 14612 个时次（每天 00/06/12/18） |
| 区域 | 30°S—42°S、15°E—25°E，0.2°，61×51 网格（海上 2337、陆地 774） |
| 变量 | `swh` 有效波高 (m)、`mwp` 平均周期 Tm02 (s)、`mwd` 平均波向（来向，度） |
| 辅助场 | `cmems_stats_grids.nc`：A 组预计算的逐格点 hs_mean/hs_p90/hs_p95/hs_p99/exceed_frac（只作对照） |
| 域统计 | `data/csv/`：逐年/逐月统计、2025 年 CMEMS/ERA5 对照（对照必须同年同网格、cos(lat) 加权） |

**三个必须注意的口径**（详见数据包 `参考对照/数据源说明与对照口径.md`）：

1. ERA5 海浪同化了卫星高度计，两套产品差异**不能**归因于“有无同化”；
2. `mwp` 是 **Tm02**，不能当峰值周期 Tp，也不能与 ERA5 的 Tm-1 混用；
3. 本数据包**不含风场**（u10/v10 未交付），风险指数按“波高 + 波陡”重归一化权重，
   绝不把缺测风当 0；`mwd` 是来向，平均/插值须先转 sin/cos。

---

## 4. 接口

### 4.1 算法模块（计划书 3.2 节约定）

| 文件 | 对外函数 | 返回 |
|---|---|---|
| `core/threshold.py` | `calc_threshold(da, p95=95, p99=99)` | `ThresholdResult(mask95, mask99, thr95, thr99)`，可解包 |
| `core/threshold.py` | `calc_mask(da, q=95)` / `event_statistics(mask)` | 布尔掩膜 / 事件统计 |
| `core/risk.py` | `risk_index(hs, steep, wind=None, ship=None)` | 0—1 风险值；`wind=None` 时风项权重重归一化 |
| `core/ships.py` | `encounter_period(Tp, U, beta)` | 遭遇周期 Te（s） |
| `core/ships.py` | `tm02_to_tp(tm02, factor=1.2)` / `encounter_period_from_tm02(...)` | Tm02 → Tp 近似 / Te |
| `core/route.py` | `route_profile(lon1, lat1, lon2, lat2, speed, risk_field=..., ...)` | 沿程距离、时间、逐节点风险、危险段汇总 |

### 4.2 Streamlit 接口层 `core/api.py`（C 组直接用）

| 界面 | 接口 | 返回（纯 dict + numpy，可直接喂 Plotly/st.dataframe） |
|---|---|---|
| 启动 | `api.data_status()` / `api.meta()` | 数据状态 / 区域、时间、阈值范围、口径提醒 |
| ① 海况 | `api.month_field(year, month, var="swh")` | `values`(61×51)、`lat`、`lon`、`label`、`unit`、`meta` |
| ② 极端 | `api.threshold_fields()` / `api.month_extreme(year, month, q=95)` | 阈值场 / `mask_peak`、`peak_field`、`exceed_count`、`events`、`n_events`、`top_cells` |
| ③ 风险 | `api.risk_map(year, month, ship, stat="mean")` | 风险场、四级 `level`、`stats`（面平均/最大/各级面积占比） |
| ③ 航线 | `api.route_risk(lon1, lat1, lon2, lat2, speed_kn=None, year=2025, month=7, ship=...)` | 沿程 `lon/lat/dist_km/time_h/risk/level`、`summary`、中文 `text` |
| ④ 对比 | `api.compare_ships(year, month, lon1=None, ...)` / `api.ship_table()` | 三船型对比表 / 船型参数表 |
| 船型 | `api.encounter_table(year, month)` | 三船型 Tm02、Tp 估计、遭遇周期表 |

`stat` 可选 `"mean"`（默认，典型海况）/`"p95"`（极端情景）/`"max"`（最不利），
表示先逐时次算风险再按该统计方式汇总。

示例：

```python
import streamlit as st
from core import api

status = api.data_status()
st.sidebar.json(status)

year, month = st.sidebar.select_slider("年月", options=api.available_months(), value=(2025, 7))
field = api.month_field(year, month)            # 界面①
extreme = api.month_extreme(year, month, q=95)  # 界面②
risk = api.risk_map(year, month, ship="container")  # 界面③
profile = api.route_risk(17.0, -35.0, 24.5, -38.5, year=year, month=month)  # 界面③
comparison = api.compare_ships(year, month, 17.0, -35.0, 24.5, -38.5)       # 界面④
```

单位约定：波高 m、风速 m/s、周期 s、经纬度 度（南纬为负）、
`route_profile` 航速为节（kn），`encounter_period` 航速为 m/s。

---

## 5. 验证与复现

* 84 条测试全部通过：`python tests/run_all.py`
  （threshold 23 / risk+ships 18 / route 23 / 扩展 8 / 真实数据集成 12）；
* **独立核验**：B 组从原始 `swh` 独立计算的逐格点 P95/P99 与 A 组
  `cmems_stats_grids.nc` 的辅助场逐格点完全一致（差异仅 float32 精度 ~1e-7 m，
  见 `figs/real/fig_real05_validation.png` 与 `docs/算例数字_真实数据.md`）；
* 阈值口径：沿**完整 14612 个时次**逐格点计算，严格大于阈值记为超阈，
  域尺度分位数为海面格点等权（与 A 组质控记录一致）；
* 公式、参数、验证口径详见 `docs/B算法说明附录.md`。

关键真实数据数字（详见 `docs/算例数字_真实数据.md`）：

| 指标 | 数值 |
|---|---|
| 逐格点 P95 阈值范围 | 1.65—6.50 m（中位数 5.87 m） |
| 逐格点 P99 阈值范围 | 2.32—8.01 m（中位数 7.36 m） |
| 域尺度 P95 / P99（海面格点等权） | 5.72 m / 7.24 m |
| 域平均波高（等权 / cos(lat) 加权） | 3.290 m / 3.274 m |
| 2025 年 CMEMS vs ERA5 | 平均波高 +6.6%，P95 +7.7%，超 6 m 日占比 +40.2% |

---

## 6. 版本

| 版本 | 日期 | 说明 |
|---|---|---|
| v0.1 | 2026-12-08 | B 组四模块 + 测试 + 合成样本 + 演示图 |
| v0.2 | 2026-12-08 | 接入真实 CMEMS 数据：数据访问层、逐格点阈值预计算与核验、Streamlit 接口层、真实数据演示图与算例数字、风项缺测与 Tm02→Tp 处理 |
