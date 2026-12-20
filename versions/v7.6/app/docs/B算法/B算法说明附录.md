# CapeSafe 算法说明附录（B 组）

> **文档定位**：对应团队任务书要求的“算法说明附录（公式、参数、验证方法）”，可直接粘贴进《CapeSafe 软件研发计划书》《软件说明书》或研究报告的算法章节。
>
> **本附录对应代码版本 v0.2（2026-12-08；算法模块 v0.1 为基础版，真实数据适配层/接口层升级为 v0.2，版本信息见 `core.api.meta()` 的 `algorithm_version`）**。数据版本：A 组交付的 **CMEMS WAVERYS 真实格点数据包**（2016—2025，14612 时次，30°S—42°S、15°E—25°E，0.2°，61×51）及 4 个域尺度统计 CSV（2026-12-08）。
>
> **数字标注约定**：**【真实统计】**来自 A 组真实数据（格点场/统计 CSV/质控报告），可直接引用；**【合成样本演示】**来自 `core/sample.py` 生成的合成样本场，为 v0.1 后备方案，只用于无真实数据时的软件联调与代码验证，**禁止写入研究结果**（见 §2.5）；**待补**仅表示非阻塞的后续事项（如文献出处、pandas 交叉对照），不影响本版结论。

## 1. 模块清单与对外接口

六个模块：四个算法模块（`core/threshold.py`、`risk.py`、`ships.py`、`route.py`）+ 真实数据访问层 `core/cmems.py` + Streamlit 界面接口层 `core/api.py`。算法模块均为纯函数实现：不打印、不修改入参、导入无副作用；算法模块间唯一依赖是 `risk → ships`（取船型权重与脆弱度），接口层依赖算法模块与数据层。`core/sample.py` 是合成样本工具，不属于算法结果，使用边界见 §2.5。

### 1.1 算法模块公共接口总表（签名与代码 v0.2，2026-12-08 完全一致）

| 模块 | 公共接口（实际签名） | 输入（单位） | 输出（形状/单位） | 异常 |
|---|---|---|---|---|
| threshold | `calc_threshold(da, p95=95.0, p99=99.0, time_dim="time", time_axis=0, inclusive=False)` | 三维海水场（xarray 或 numpy，默认第 0 维为时间；Hs 单位 m）；分位数为百分数 | `ThresholdResult(mask95, mask99, thr95, thr99)`：mask 同输入形状（bool），阈值场为去掉时间维的空间形状（float64，m） | ValueError：分位数不在 (0,100)、输入为空/标量、DataArray 缺时间维 |
| threshold | `calc_mask(da, q=95.0, time_dim="time", time_axis=0, inclusive=False)` | 同上，单分位数 | 单个超阈掩膜（bool） | 同上 |
| threshold | `calc_threshold_global(da, p95=95.0, p99=99.0, time_dim="time", time_axis=0, inclusive=False)` | 同上，全域合并取分位 | dict：`p95`/`p99` 标量（m）、`mask95`/`mask99`、`frac95`/`frac99`（占全部“时次-格点”比例） | 同上 |
| threshold | `exceed_count(mask, time_dim="time", time_axis=0)` / `count_events(mask, time_dim="time", time_axis=0)` | 布尔掩膜 | 每格点超阈时次数 / 极端事件数（连续超阈合并，空间形状，整数） | ValueError：维度非法 |
| threshold | `event_statistics(mask, time_dim="time", time_axis=0)` | 布尔掩膜 | dict 5 键：`extreme_cells`、`extreme_cell_frac`、`total_exceed_cells`、`n_events`、`max_events_cell` | 同上 |
| threshold | `summarize_threshold(thr)` | 阈值场（DataArray/ndarray） | dict 7 键：`min`/`p05`/`mean`/`median`/`p95`/`max`/`nan_frac`（阈值 m） | 无 |
| threshold | `load_thresholds_from_csv(path)` | 统计 CSV 路径 | DataFrame，列 `label, thr95, thr99`（m） | ValueError：表中无 P95/P99 列 |
| risk | `wave_steepness(hs, tp)` | Hs（m）、Tp（s，>0） | 波陡（无量纲）；标量→float，数组→ndarray；NaN 透传 | ValueError：Tp≤0 |
| risk | `normalize_indicator(x, thresholds)` | 指标值 + 四级阈值（4 个、严格递增、首阈值>0） | 归一化值 [0,1]；标量/数组；NaN 透传 | ValueError：阈值非法 |
| risk | `classify_level(x, thresholds)` | 同上 | 等级 0—3（标量→int，数组→int 数组）；NaN→−1 | ValueError：阈值非法 |
| risk | `risk_index(hs, steep, wind=None, ship=None, weights=None, fragility=None)` | 三指标（可广播）；`wind=None` 表示风项缺测、按 §4.7 两因素重归一化；ship 可为键名/中英文名/ShipType；weights 三元组和为 1 | R∈[0,1]；标量→float，数组→ndarray；NaN 透传 | ValueError：权重非法，或风缺测时 w1+w2≤0；KeyError：船型无法识别 |
| risk | `risk_level(R)` | R（0—1，可含 NaN） | 等级 0—3；NaN→−1；越界按首/末级 | 无 |
| risk | `risk_to_dict(R)` | 单个 R 标量 | `{risk, level, level_name}`；NaN→level −1、“未知” | TypeError：传入多元素数组 |
| ships | `ShipType`（frozen dataclass，含 `SHIP_TYPES` 三船型常量） | 字段 `key, name_cn, name_en, loa_m, beam_m, draft_m, design_speed_kn, fragility, weights` | 不可变船型参数对象；构造时校验权重 3 个且和为 1 | ValueError：权重非法 |
| ships | `get_ship(ship=None, default="container")` | None / ShipType / 键名 / 中英文名（忽略大小写与首尾空格） | `ShipType` | KeyError：无法识别（列出全部可用取值） |
| ships | `design_speed_ms(ship="container")` | 船型标识 | 设计航速（m/s），1 kn = 0.5144444444 m/s | KeyError |
| ships | `encounter_period(Tp, U, beta, g=G)` | Tp（s，>0）、U（m/s，≥0）、beta（rad）；可广播 | Te（s）；共振 `\|ωe\|<1e-9` 时返回 `inf`；NaN 透传 | ValueError：Tp≤0、U<0、g≤0 |
| ships | `encounter_frequency(Tp, U, beta, g=G)` | 同上 | fe=1/Te（Hz）；Te=inf→0.0；NaN 透传 | 同上 |
| ships | `TP_FROM_TM02_FACTOR`（常量）/ `tm02_to_tp(tm02, factor=TP_FROM_TM02_FACTOR)` | Tm02（s，>0）；factor 默认 1.20 | Tp≈1.20×Tm02（s）；标量→float，数组→ndarray；NaN 透传 | ValueError：factor≤0 或 Tm02≤0 |
| ships | `encounter_period_from_tm02(tm02, U, beta, factor=TP_FROM_TM02_FACTOR, g=G)` | Tm02（s）、U、beta；可广播 | 先按经验系数换成 Tp 再算 Te（s） | 同 `encounter_period` |
| ships | `ship_table()` | — | `list[dict]`（11 键，含设计航速 m/s 与三项权重），可直接写报告表 | 无 |
| route | `haversine_km(lon1, lat1, lon2, lat2)` / `initial_bearing_deg(lon1, lat1, lon2, lat2)` | 经纬度（度，可广播；纬度∈[−90,90]） | 球面距离 km / 初始方位角（度，[0,360)）；标量→float，数组→ndarray；NaN 透传 | ValueError：纬度越界/非数值 |
| route | `great_circle_nodes(lon1, lat1, lon2, lat2, n=DEFAULT_NODES)` | 起终点标量（度）+ 节点数 n（≥2 整数） | dict：`lon`/`lat`（n,）、`dist_km`（n,）、`total_km`、`bearing_deg`（n−1,） | ValueError：n 非法/纬度越界/非数值 |
| route | `sample_grid(field, lons, lats, lon_q, lat_q, method="bilinear")` | 二维场（第 0 维纬度、第 1 维经度）、一维单调坐标、查询点；方法 bilinear/nearest | 采样值；标量→float，数组→ndarray；双线性 4 角点任一 NaN→NaN | ValueError：维度/形状/单调性/方法非法 |
| route | `route_profile(lon1, lat1, lon2, lat2, speed, risk_field=None, lons=None, lats=None, ship=None, n=DEFAULT_NODES)` | 起终点、航速 kn（>0 有限）；可选二维风险场与网格 | dict 10 键（口径见 §6.4）；`ship` 为接口占位、当前不参与计算 | ValueError：航速/经纬度/n/风险场参数非法 |
| route | `route_summary_text(profile)` | `route_profile` 返回值 | 一句中文摘要字符串 | ValueError：profile 非法或缺字段 |

- `calc_threshold` 返回的具名元组可直接解包：`mask95, mask99, thr95, thr99 = calc_threshold(da)`；`.mask` 属性返回 `mask95`（界面②默认掩膜）。公共常量：`risk.G`、`ships.G`（9.81 m/s²），`ships.KN_TO_MS`（0.5144444444），`route.EARTH_RADIUS_KM`（6371.0088）、`route.DEFAULT_NODES`（100）、`route.KNOT_TO_MS`；阈值/权重/分级常量集中在 §8。
- 注：`event_statistics` 的 docstring 与实现已对齐，均返回上表 5 个键（2026-12-08 修复）。

### 1.2 真实数据访问层 `core/cmems.py`（v0.2，只读）

| 接口（实际签名） | 作用 / 输出 | 异常 |
|---|---|---|
| `data_root(refresh=False)` / `raw_dir()` / `aux_dir()` / `cache_dir()` | 数据包根目录（环境变量 `CAPESAFE_CMEMS_DIR` 优先，其次常见路径）、raw/out/cache 目录 | FileNotFoundError：找不到数据包 |
| `available_years()` / `available_months(year=None)` / `year_file(year)` / `grid()` | 可用年份与 (年,月) 列表、年度文件路径；经纬度升序网格 dict（`lat`/`lon`/`lat_order`/`lon_order`/`shape`） | FileNotFoundError：年度文件缺失 |
| `ocean_mask()` / `aux_stats()` / `land_fraction()` | 海面掩膜（优先 A 组 `ocean`，否则由 swh 推断）；A 组辅助场 dict（`hs_mean`/`hs_p90`/`hs_p95`/`hs_p99`/`exceed_frac`/`ocean`）；陆地格点占比（约 24.88%） | 无 |
| `month_slice(year, month, var="swh")` / `monthly_mean(year, month, var="swh")` | 某年某月完整时序 `(nt, lat, lon)` float32 / 月平均二维场 + meta（meta 注明“月平均仅用于地图，不得用于 P95/P99”） | ValueError：月份非法或无时次 |
| `load_series(years=None, var="swh", dtype=np.float32)` | 多年拼接 `(time, lat, lon)`；10 年 swh 约 182 MB（float32），仅供阈值预计算 | 无 |
| `load_cached_thresholds(path=None)` / `THRESHOLD_CACHE` | 读取 `cache/thresholds_cmems_2016_2025.npz`（thr95/thr99/exceed95/events95/exceed99/events99/monthly_exceed*/ocean 等） | FileNotFoundError：提示先运行 `scripts/precompute_real.py` |
| `VARIABLE_INFO` | 变量元信息：`swh` 有效波高（m）、`mwp` Tm02（s）、`mwd` 来向（°） | — |

> 读取约定：中文路径固定使用 `h5netcdf` 引擎（netCDF4 在中文路径下会报 FileNotFoundError）；缺测保留 NaN、**不填 0**；本层只读，不写研究数据。

### 1.3 Streamlit 界面接口层 `core/api.py`（v0.2，最终清单）

| 接口（实际签名） | 对应界面/作用 | 返回/说明 |
|---|---|---|
| `data_status()` / `meta()` | 启动/关于页 | 数据与阈值缓存状态；区域/时间/阈值范围与 caveats |
| `available_months(year=None)` / `grid()` | 下拉/绘图 | (年,月) 升序列表；lat/lon/shape |
| `month_field(year, month, var="swh")` | ① 海况监测 | values/lat/lon/ocean/label/unit/meta/caveat（月平均仅用于地图） |
| `threshold_fields()` | ② 极端识别 | 逐格点 thr95/thr99 场 + meta（来源/时次/口径） |
| `month_extreme(year, month, q=95)` | ② 极端识别 | `mask_peak`（峰值时次极端区，界面标红）、`peak_field`、`peak_time`、`mask_any`、`exceed_count`、`events`、`n_events`、`n_extreme_cells`/`extreme_frac`（按 mask_peak）、`n_extreme_cells_month`/`extreme_frac_month`（按 mask_any）、`top_cells`、`threshold_field`；q 仅 95/99 |
| `risk_map(year, month, ship="container", stat="mean")` | ③④ 风险场 | `values`、`level`(0—3)、`level_names`、`hs_field`、`steep_field`、`stat`、`stats`（mean_risk/max_risk/level_area_frac_pct 四级）、`note`；stat 只支持 mean（默认）/p95/max——先逐时次算风险再按该方式汇总 |
| `route_risk(lon1, lat1, lon2, lat2, speed_kn=None, year=2025, month=7, ship="container", n_nodes=100, stat="mean")` | ③ 航线风险 | 在 `route_profile` 基础上附加 ship/speed_kn/level_names/text/note |
| `compare_ships(year, month, lon1=None, lat1=None, lon2=None, lat2=None, speed_kn=None, stat="mean")` | ④ 船型对比 | 三船型面尺度 rows、risk_maps、profiles（给起终点时）、text |
| `ship_table()` / `encounter_table(year=2025, month=7, beta_deg=0.0)` | ④/船型周期 | 船型参数表；各船型 Tm02、Tp 估计、Te 表 |
| `clear_cache()` / `RISK_STATS` | 维护/常量 | 清接口层缓存；stat 取值说明 dict |

> 本清单为 B 组最终版（2026-12-08）；接口层只返回 Python 字典/数组/列表，不返回 xarray 对象，便于 Streamlit/Plotly 直接使用；口径与 §8 参数表一致。

### 1.4 配套脚本（B 组交付）

| 脚本 | 作用 | 产物 |
|---|---|---|
| `scripts/precompute_real.py` | 真实阈值预计算 + 与 A 组辅助场逐格点核验（约 7 s） | `cache/thresholds_cmems_2016_2025.npz`、`docs/算例数字_真实数据.md`、`cache/thresholds_real_summary.json` |
| `scripts/demo_real.py` | 真实数据端到端演示（阈值→极端→风险→航线，5 张图） | `figs/real/fig_real01—05.png`、`cache/算例数字_真实数据_demo.json` |
| `scripts/check_api.py` | Streamlit 接口冒烟测试 | 控制台输出 |
| `tests/test_real_data.py`、`tests/test_risk_extensions.py` | 真实数据/接口集成、风项与 Tm02 扩展测试 | 单元测试结果（12 + 8 条） |

## 2. 数据与统计口径

### 2.1 数据三层结构

| 层级 | 内容 | 用途 | 限制 |
|---|---|---|---|
| ① 真实格点数据（已交付） | CMEMS WAVERYS 2016—2025 十年度 `.nc`，`(time, lat, lon)` 完整序列；另附质控记录、逐格点辅助场、SHA256 清单 | 计算真实逐格点 P95/P99、真实掩膜、真实风险与航线剖面 | 无风场（u10/v10 未交付）；周期只有 Tm02 |
| ② 域尺度统计 CSV（已交付） | 逐年/逐月/2025 年 CMEMS-ERA5 对照的域尺度统计 | 兜底阈值、年际/季节分析、数据源对照校验 | 无经纬度维，**不能**当逐格点阈值 |
| ③ 合成样本场（仅联调） | `core/sample.py` 生成的合成场，统计特征按 2025 CMEMS 标定 | 真实数据到位前的界面联调、单元测试、占位图 | **禁止写入研究结果**（§2.5） |

### 2.2 真实格点数据（A 组交付，2026-12-08）

| 项目 | 内容 |
|---|---|
| 交付路径 | `C:\Users\军婷\Desktop\CapeSafe_CMEMS海浪_2016-2025\` |
| 产品/数据集 | CMEMS WAVERYS `GLOBAL_MULTIYEAR_WAV_001_032`；`cmems_mod_glo_wav_my_0.2deg_PT3H-i`（202411） |
| 原始文件 | `data/raw/cmems_wave_YYYY.nc`（2016—2025 共 10 个年度文件） |
| 维度/网格 | `(time, latitude, longitude)`；纬度 61（−42.0°—−30.0°，0.2°）、经度 51（15.0°—25.0°，0.2°） |
| 时间 | 2016-01-01 00:00 — 2025-12-31 18:00 UTC，每天 00/06/12/18 UTC（6 小时间隔），共 **14612** 时次（闰年 1464、平年 1460） |
| 变量 | `swh` 有效波高（m；原始 int16、比例因子 0.01，读取后自动解码）；`mwp` 平均周期（**Tm02**，s）；`mwd` 平均波向来向（度，0=北、顺时针） |
| 缺测 | 海上格点 **2337**、陆地格点 **774**（合计 3111）；陆地全 NaN，缺测比例 **24.88%**；海面无缺测，**不得填 0** |
| 辅助场 | `data/out/cmems_stats_grids.nc`：`hs_mean`/`hs_p90`/`hs_p95`/`hs_p99`/`exceed_frac`/`ocean`（61×51）；`threshold_m=6.0`；`exceed_frac` 为“日最大波高>6 m 的日数占比（仅海面）”。A 组明确：辅助场**不代替 B 组对原始数据和算法的独立核验** |
| 质控/校验 | `data/out/cmems_qc_report.txt`（时次/网格/缺测/变量范围）；`文件清单_SHA256.json`（逐文件 SHA256 与时间轴核验）；`读取示例.py`（中文路径 staging 读取示例） |

> **【真实统计】**数据范围（质控报告）：`swh` 0.23—13.60 m（均值 3.29 m）、`mwp` 2.43—13.91 s（均值 7.38 s）、`mwd` 0—360°（均值 216.50°）。质控报告同时说明：`ocean` 掩膜由海浪数据有效性推得，不等同独立地理陆海掩膜。

### 2.3 4 个域尺度统计 CSV（对照/校验用）

| CSV 文件 | 行×列 | 统计口径 | 含经纬度维 | 可读取阈值 | 本版用途 |
|---|---|---|---|---|---|
| `cmems_stats_yearly.csv` | 10×9 | CMEMS 逐年（2016—2025）域尺度统计 | 否 | P95、P99 | 兜底阈值、年际对照 |
| `cmems_stats_monthly.csv` | 12×6 | CMEMS 多年月平均域尺度统计 | 否 | 无 | 月际/季节分析 |
| `compare_2025_fixed.csv` | 3×8 | 2025 年 CMEMS(WAVERYS) 与 ERA5 **同口径**域尺度对比（末行为相对偏差） | 否 | P95、P99 | 数据源对照、兜底常量 |
| `compare_monthly_2025.csv` | 12×4 | 2025 年逐月平均波高对比 | 否 | 无 | 月尺度数据源偏差 |

**关键口径**：这些 CSV 每行是“1 年 / 1 月 / 1 数据源”的一个数，没有 `(lat, lon)` 格点维、也没有原始时间序列，只能作**全域统一阈值/兜底常量**（`calc_threshold_global`、`load_thresholds_from_csv` 的用途）；逐格点阈值必须用 §2.2 的格点场沿完整时间轴计算，**不能用月平均场或全域汇总分位数代替**。

**【真实统计】**`cmems_stats_yearly.csv` 可引用的核心数字：10 年域尺度 P95 在 5.42—5.95 m（均值 5.72 m，2024 年最高 5.95 m），P99 在 6.99—7.68 m（均值 7.26 m，2024 年最高 7.68 m）。

### 2.4 数据源对照与三条必须写清的口径

**【真实统计】**2025 年 CMEMS WAVERYS 与 ERA5 同口径对照（同年、同网格、同海域、`cos(lat)` 面积加权）：平均波高 3.297 m vs 3.093 m（**+6.6%**）；最大波高 9.900 m vs 9.004 m（+10.0%）；P95 **5.72 m vs 5.31 m（+7.7%）**、P90/P99 分别为 4.97/7.14 m vs 4.62/6.71 m（约 +6—8%）；周期 Tm-1 9.771 s vs 9.310 s（**+5.0%**）；超 6 m 日占比 6.80% vs 4.85%（**+40.2%**）。解读：CMEMS 波高系统性偏高约 6—7%，周期同口径后仅差 5%（此前约 21% 的差异主要来自周期定义不同），超 6 m 日占比对尾部极敏感、偏高 40%。

三条口径（引自 `参考对照/数据源说明与对照口径.md`，报告必须一致）：

1. **ERA5 海浪并非纯模型输出**：其 WAM 同化了卫星高度计波高，两套产品差异应归因于分辨率、模式版本、同化方案与权重不同，**不能**归因于“有无同化”。
2. **周期定义不可混用**：本数据包 `mwp` 是 Tm02（谱二阶矩，约 7.3 s）；ERA5 `mwp` 是 Tm-1（倒频率矩，约 9.8 s vs 9.3 s）。凡比较周期必须标注定义；Tm02 **不能**当峰值周期 Tp 或 ERA5 的 Tm-1 使用。
3. **对照必须同年、同网格、同海域**：`compare_2025_fixed.csv` 已按“都筛 2025 → CMEMS 插值到 ERA5 0.25° 网格 → 只取两边都是海面 → `cos(lat)` 面积加权”计算，引用时不得另换口径。

### 2.5 合成样本场的使用边界（学术规范红线）

`core/sample.py` 生成**合成三维场**（`swh` m、`tp` s、`wind` m/s，维度 `(time, lat, lon)`），按 2025 年 CMEMS 域统计标定。真实格点数据已交付，合成场为 **v0.1 后备方案**，从此只在无真实数据环境作为联调/测试保底：

- **允许**：单元测试、界面联调占位、演示视频临时图（须标注“合成样本”）；
- **禁止**：作为研究结果写进申报书/论文/答辩 PPT 的数据图表——《挑战杯项目执行手册》第九条“不可以用于生成数据、生成结果”的硬性要求；
- 代码已三重标注：`attrs["data_kind"]="synthetic_sample"`、`attrs["warning"]` 明确禁止、`demo_b.py` 图件带红色水印；本文所有合成数字再加【合成样本演示】标签。

## 3. 逐格点 P95/P99 阈值算法

### 3.1 分位数定义（沿完整时间轴、逐格点）

对任一格点 (i,j)，时间序列去掉 NaN 后的升序有效值为 `x[0..n-1]`。q 分位数取位置 `h = (n-1)·q/100`，令 `k = floor(h)`，则 `θ_q(i,j) = x[k] + (h-k)·(x[k+1] - x[k])`（h 为整数时即 `x[h]`）——即**线性插值**分位数，与 `numpy.nanpercentile(..., method="linear")`、`pandas.quantile(interpolation="linear")` 口径一致。

**真实数据计算口径**：对每个海上格点沿**完整 14612 个时次**（6 小时间隔，2016-01-01 00:00 — 2025-12-31 18:00 UTC）计算；阈值场只随空间变化、时间上不变。**不得**用月平均二维场、逐年阈值拼贴或全域汇总分位数代替逐格点完整时序阈值。陆地格点全 NaN，其阈值记 NaN、掩膜恒 False（§3.2）。超阈掩膜默认严格大于 `M_q(t,i,j) = [Hs(t,i,j) > θ_q(i,j)]`，`inclusive=True` 时为 `≥`；该口径必须在报告与界面中写明，否则极端事件计数会差一截（§7.2 手算：`1..5 m` 取 P50=3 m，严格大于计 2 个时次、含等号计 3 个）。

### 3.2 NaN 与边界处理

| 情形 | 处理 |
|---|---|
| 格点部分时次 NaN | 只用有效值求分位数；NaN 时次掩膜记 False |
| 格点全为 NaN（本数据 774 个陆地格点） | 阈值 NaN、掩膜恒 False，且不产生 RuntimeWarning（内部按设计静默） |
| NaN 与阈值比较 | numpy 语义为 False，不计入超阈 |
| 掩膜求和 | mask 为纯 bool 数组（无 NaN），可直接求和/统计 |
| 分位数越界（≤0 或 ≥100）、空数组、标量输入 | ValueError |
| DataArray 缺少时间维 | ValueError（提示用 `time_dim` 指定） |

### 3.3 输出形状与类型

| 输入 | mask 输出 | 阈值场输出 | 标签 |
|---|---|---|---|
| numpy `(T, lat, lon)` 或 `(T, P)` | 同输入形状，bool | 去掉时间维：`(lat, lon)` 或 `(P,)`，float64 | 无 |
| xarray `(time, lat, lon)` | 维度同输入（含时间维），bool | `(lat, lon)`，float64，保留 coords | `mask_p95`/`mask_p99`/`thr_p95`/`thr_p99` |

时间维可不在第 0 维（按 `dims` 找轴，numpy 可用 `time_axis` 指定），结果与维度顺序无关。真实数据为 `(time, latitude, longitude)`（纬度降序），可直接传入；纬度方向不影响逐格点计算。

### 3.4 复杂度

逐格点分位数沿时间轴 partition，平均每格点 O(T)、最坏 O(T log T)，N 个格点合计**平均 O(N·T)**。真实数据 N=2337 个海上格点（含陆地 3111 个）、T=14612，计算量在普通笔记本上可承受；掩膜与输入同形（bool，1 字节/元素），阈值场仅 O(N)。

### 3.5 逐格点阈值 vs 全域统一阈值的必要性

**【真实统计】域尺度**：即便只看域尺度，阈值也随年份变化——10 年域尺度 P95 在 5.42—5.95 m（相差 0.53 m），P99 在 6.99—7.68 m（相差 0.69 m）；换数据源更明显：2025 年 ERA5 的 P95（5.31 m）比 CMEMS（5.72 m）低 **7.7%**，P99（6.71 m）比 CMEMS（7.14 m）低 6.4%——软件必须固定 CMEMS(WAVERYS) 数据源并在说明书中注明。**【真实统计】逐格点**：B 组已基于完整 14612 时次算出真实逐格点阈值场：P95 阈值 1.650—6.500 m（中位数 5.865 m，极差 **4.850 m**），P99 阈值 2.319—8.010 m（中位数 7.360 m，极差 5.691 m）；与 A 组辅助场 `hs_p95`/`hs_p99` 逐格点对比 r≈1.000、最大绝对差 <4×10⁻⁷ m（§3.8）。

**合成样本上的历史算法验证**（v0.1 后备方案，仅说明算法行为，非研究结论）：逐格点 P95 阈值场为 3.84—8.72 m（中位数 5.57 m），**极差 4.88 m**；逐格点 P95 掩膜与全域统一 P95 掩膜的判定不一致的“时次-格点”占 **3.12%**（两者掩膜面积占比分别为 5.04% 与 5.00%）。差异集中在低波高背景区（局地阈值低、更易触发）与厄加勒斯流强流边缘（局地阈值高、更难触发）。结论：界面②必须使用逐格点掩膜。

### 3.6 全域统一阈值与 CSV 兜底

`calc_threshold_global()` 把所有时次、所有格点合并求分位数，返回标量阈值与掩膜，可作降级方案/对比基线；`load_thresholds_from_csv()` 从 `cmems_stats_yearly.csv` / `compare_2025_fixed.csv` 读取 P95/P99（自动丢弃“相对偏差”等非数值行），得到全域常数阈值（例：2025 年 CMEMS P95=5.717 m 可作兜底常量）。任务书建议的“全海域固定 6 m”属界面/配置层决策：本模块支持任意常量阈值，但未硬编码 6 m，降级时必须注明“简化”。

### 3.7 掩膜统计口径（界面②“事件数量”）

- `exceed_count`：每格点**超阈时次数**（同一格点累计多少个时次超阈）。
- `count_events`：每格点**极端事件数**——连续超阈时次合并为 1 次；序列首个时次即超阈也记 1 次。
- 全海域事件数 = 各格点事件数之和（`event_statistics["n_events"]`），报告与界面必须沿用这一口径。**【真实统计】**（`docs/算例数字_真实数据.md`）：P95 逐格点平均超阈 726.998 次、单格点最多 731 次，超阈总“时次-格点”1 698 994、极端事件总数 456 757、单格点最多 230 次；P99 对应为 146.017 次 / 147 次、341 242、134 041、69 次。

### 3.8 真实数据验证结果（已完成）

已执行数字来自 `scripts/precompute_real.py` 自动生成的 `docs/算例数字_真实数据.md` 与 `cache/thresholds_real_summary.json`（2026-12-08），**非人工估读**：

1. **独立实现**：B 组用 `core/cmems.py` 读取 10 个年度 `cmems_wave_YYYY.nc`，拼成完整 `(14612, 61, 51)`，对 2337 个海上格点沿 14612 时次独立计算 P95/P99（`np.nanpercentile(..., method="linear")`、忽略 NaN），**不直接采用** A 组辅助场数值参与计算。
2. **逐格点对比**：与 A 组 `cmems_stats_grids.nc` 的 `hs_p95`/`hs_p99` 在 2337 个海上格点逐点比较（陆地 774 格点保留 NaN、不参与统计），报告相关系数 r、偏差 bias、RMSE、最大绝对差与 `|Δ|≤0.05/0.10 m` 占比；另给出**格点等权**与 **cos(lat) 面积加权**（`Σθ·cosφ/Σcosφ`）两套口径。
3. **与域尺度 CSV 交叉校验**：10 年全部海上时次按等权分位计算的域值，与 `cmems_stats_yearly.csv` 的 P95 5.42—5.95 m、P99 6.99—7.68 m 对照。
4. **时间子集敏感性**：仅用 2025 年（1460 时次）与全时序（14612 时次）的逐格点阈值差异（见下表）。
5. **原始 nc 解码抽样**：随机抽 10 个时次-格点（其中 2 个落在陆地 fill 值），核对 h5netcdf 解码值与 `int16×0.01+add_offset` 手算值。

| 验证项 | 指标准则 | 实测数值 | 结论 |
|---|---|---|---|
| P95 vs 辅助场 hs_p95（2337 海格点） | r / bias / RMSE / 最大绝对差 | r=1.000（0.99999999999998）；bias=−1.31×10⁻⁸ m；RMSE=1.39×10⁻⁷ m；最大绝对差=3.17×10⁻⁷ m；\|差\|≤0.05 m 占比 100% | 通过（独立实现与辅助场一致） |
| P99 vs 辅助场 hs_p99（2337 海格点） | 同上 | r=1.000（0.99999999999999）；bias=−2.81×10⁻⁸ m；RMSE=1.48×10⁻⁷ m；最大绝对差=3.95×10⁻⁷ m；\|差\|≤0.05 m 占比 100% | 通过 |
| 逐格点阈值场范围 | min / median / max | P95：1.650 / 5.865 / 6.500 m（极差 4.850 m）；P99：2.319 / 7.360 / 8.010 m（极差 5.691 m）；陆地 NaN 占比 24.9% | 通过（阈值随空间变化） |
| 10 年域值 vs `cmems_stats_yearly.csv` | 偏差（注明加权口径） | B 组等权：均值 3.290、P90 4.970、P95 5.720、P99 7.240、最大 13.600 m；cos(lat) 加权均值 3.274 m；CSV 10 年 P95 均值 5.72 m、P99 均值 7.26 m | 通过（同量级，口径已注明） |
| 2025 单年 vs 全时序阈值敏感性 | 平均差 / 最大绝对差 / RMSE | P95：−0.0207 / 0.3600 / 0.1281 m；P99：−0.2343 / 0.6543 / 0.2826 m（单年偏低，P99 更明显） | 必须用 10 年全时序阈值 |
| 原始 nc 解码抽样（10 时次-格点） | 最大绝对误差 | 2 个抽样点为陆地 fill；8 个有效点 h5netcdf 解码值与 `int16×0.01+add_offset` 手算值最大误差 0.0 m | 通过 |

**结论（诚实表述）**：独立实现与 A 组预处理结果完全一致，说明读取、网格对齐与分位数实现无误；但这只证明**实现一致**，不证明方法本身最优。敏感性分析表明：单年样本对 P95 尚可（平均差 −0.0207 m），对 P99 偏差明显（平均差 −0.2343 m、最大绝对差 0.6543 m、RMSE 0.2826 m，单年偏低），因此软件必须使用 10 年全时序阈值——这正是“时间窗口够不够”问题的定量回答。

## 4. 风险指数

### 4.1 三指标与四级阈值

| 指标 | 符号/单位 | t1 | t2 | t3 | t4 | 单指标等级（0/1/2/3） |
|---|---|---|---|---|---|---|
| 有效波高 | Hs / m | 2 | 4 | 6 | 8 | 安全 / 注意 / 危险 / 极端 |
| 波陡 | s / 无量纲 | 0.02 | 0.035 | 0.05 | 0.07 | 同上 |
| 10 m 风速 | U / m/s | 10 | 15 | 20 | 25 | 同上 |

指标**分级**（`classify_level`）只用前三个阈值 t1—t3，阈值点归入下一级；t4 只作归一化上限（达到/超过 t4 时归一化值取 1）。例如风速 25 m/s 在分级中与 20 m/s 同为第 3 级。

### 4.2 归一化映射

映射节点 `[0, t1, t2, t3, t4] → [0, 0.25, 0.5, 0.75, 1.0]`；记 t0=0、f0=0、fi=0.25·i（i=1..4），对 `t(i-1) ≤ x < ti` 有 `x' = f(i-1) + (x - t(i-1)) / (ti - t(i-1)) · (fi - f(i-1))`；`x ≤ 0` 取 0，`x ≥ t4` 取 1（`numpy.interp` 边界外推为常数），节点间线性插值；指标恰在阈值点时归一化值恰为该节点值，与“阈值点进下一级”一致；NaN 透传。

| 有效波高 | 0 m | 1 m | 2 m | 3 m | 4 m | 6 m | 8 m | 10 m |
|---|---|---|---|---|---|---|---|---|
| H' | 0 | 0.125 | 0.25 | 0.375 | 0.5 | 0.75 | 1.0 | 1.0 |

波陡与风速同理（例：波陡 0.035→0.5；风速 15 m/s→0.5）。

### 4.3 权重与船型脆弱度

| 取值来源 | 船型 | 脆弱度 f | w1（波高） | w2（波陡） | w3（风速） | 权重和 |
|---|---|---|---|---|---|---|
| `DEFAULT_WEIGHTS`（不传 ship） | — | 1.0 | 0.50 | 0.30 | 0.20 | 1 |
| `SHIP_TYPES["container"]` | 集装箱船 | 1.15 | 0.50 | 0.30 | 0.20 | 1 |
| `SHIP_TYPES["bulk"]` | 散货船 | 0.85 | 0.55 | 0.25 | 0.20 | 1 |
| `SHIP_TYPES["tanker"]` | 油轮 | 0.95 | 0.45 | 0.30 | 0.25 | 1 |

参数优先级：`weights` 显式给出 > 船型权重 > `DEFAULT_WEIGHTS`；`fragility` 显式给出 > 船型脆弱度 > 1.0。权重须为 3 个有限值、和与 1 偏差 ≤1e-6，否则 ValueError。脆弱度关系：集装箱船 1.15 > 油轮 0.95 > 散货船 0.85。

### 4.4 综合风险指数 R 与四级分级

`R = clip( f · ( w1·H' + w2·s' + w3·U' ), 0, 1 )`（风项缺测时按 §4.7 重归一化）

H'、s'、U' 为有效波高、波陡、风速经 §4.2 归一化后的无量纲值；f 为船型脆弱度；R 恒在 [0,1]，NaN 输入对应位置为 NaN（不当作 0）。

| R 区间 | 等级 | 名称 | 界面含义 |
|---|---|---|---|
| R < 0.25 | 0 | 低风险 | 正常航行 |
| 0.25 ≤ R < 0.5 | 1 | 中风险 | 需关注 |
| 0.5 ≤ R < 0.75 | 2 | 高风险 | 预警 |
| R ≥ 0.75 | 3 | 极高风险 | 强预警 |
| NaN | −1 | 未知 | 数据缺测兜底 |

阈值点归入下一级（R=0.25→等级 1，R=0.5→等级 2，R=0.75→等级 3）。

### 4.5 波陡的算法

按深水波近似：深水波长 `L = g·Tp²/(2π)`，故 `s = H/L = 2π·Hs/(g·Tp²)`（Hs 为 m、Tp 为 s、g=9.81 m/s²，s 无量纲）。Tp≤0 抛 ValueError，NaN 透传。Tp 的取值见 §5.2（本数据包只有 Tm02，软件按经验近似换算）。好望角海区水深远大于本项目波周期的深水波长量级，深水近似成立；该假设列入 §9.2 局限。

### 4.6 手算例子（可直接写进说明书）

取 `hs=4 m、steep=0.035、wind=15 m/s`：三项恰好都是第二级阈值，归一化均 0.5，故 `R = f·(0.50×0.5+0.30×0.5+0.20×0.5) = 0.5·f`。

| 船型/取值 | f | R 计算 | R | 风险等级 |
|---|---|---|---|---|
| 默认（不区分船型） | 1.0 | 1.0×0.5 | 0.500 | 2 高风险 |
| 集装箱船 | 1.15 | 1.15×0.5 | 0.575 | 2 高风险 |
| 散货船 | 0.85 | 0.85×0.5 | 0.425 | 1 中风险 |
| 油轮 | 0.95 | 0.95×0.5 | 0.475 | 1 中风险 |

其他边界：三项全 0（平静海况）→ R=0；`hs=8 m、s=0.07、wind=25 m/s`（三项均达 t4）→ 默认 R=1.0，集装箱船 1.15 被裁剪为 1.0，散货船 0.85、油轮 0.95。

### 4.7 风项缺测处理（当前版本限制）

**本数据包不含 u10/v10 风场**，因此当前软件风险指数为**两因素版本**（有效波高 + 波陡），必须按可用权重**重归一化**，**绝不能把缺测风设为 0**（设 0 会把风险系统性压低，且违反数据缺测不填零的约定）。该处理已直接内置在 `core/risk.py` 的 `risk_index` 中：

`R = clip( f · ( w1·H' + w2·s' ) / ( w1 + w2 ), 0, 1 )`（`wind=None` 分支）

- 默认权重 `(w1,w2)=(0.50,0.30)`：`R = f·(0.50·H' + 0.30·s') / 0.80`；
- 各船型用各自权重同式重归一化（集装箱 0.50/0.30、散货 0.55/0.25、油轮 0.45/0.30）；风速权重 w3 暂不参与，报告须写清这是“权重暂不参与”而非“风速为 0”；
- 若传入 `wind=NaN`，按 NaN 透传输出 NaN（不会被当成 0）；风缺测且 `w1+w2=0` 时抛 ValueError；
- `core/api.py` 的 `risk_map`/`route_risk` 已按 `wind=None` 调用，接口层输出带“两因素版本”说明；
- 待 u10/v10 交付后恢复三因素权重 `(0.50, 0.30, 0.20)` 并重算风险与分级，前后版本结果不可直接比较；该差异列入 §9.2 已知局限。

## 5. 船型参数与遭遇周期

### 5.1 三种目标船型参数（`core/ships.py` 真实取值）

| 船型 | key | 总长 m | 型宽 m | 满载吃水 m | 设计航速 kn | 设计航速 m/s | 脆弱度 f | 权重（波高, 波陡, 风速） |
|---|---|---|---|---|---|---|---|---|
| 集装箱船 | `container` | 300.0 | 40.0 | 13.0 | 20.0 | 10.289 | 1.15 | (0.50, 0.30, 0.20) |
| 散货船 | `bulk` | 225.0 | 32.0 | 12.5 | 14.0 | 7.202 | 0.85 | (0.55, 0.25, 0.20) |
| 油轮 | `tanker` | 330.0 | 60.0 | 20.5 | 15.0 | 7.717 | 0.95 | (0.45, 0.30, 0.25) |

> 表内为工程**典型值**，用于算法与界面演示；作为研究结论引用前须补真实文献出处（§9.2）。

### 5.2 遭遇周期公式与 Tp 的取法

设谱峰周期 Tp（s）、船舶相对波浪的航速 U（m/s）、波浪传播方向与航向夹角 beta（rad；beta=0 顺浪/随浪、π/2 横浪、π 迎浪/顶浪）：

`ω = 2π/Tp`，`k = ω²/g`，`ωe = |ω − k·U·cos(beta)|`，`Te = 2π/ωe`，`fe = 1/Te`

其中 ω 为波浪圆频率（rad/s）、k 为深水波数（1/m）、ωe 为遭遇圆频率（rad/s）、Te 为遭遇周期（s）、fe 为遭遇频率（Hz），全部采用国际单位制。

**Tp 的来源与近似（必须写清）**：本数据包只有 `mwp`=Tm02（谱二阶矩平均周期，均值 7.38 s），**不是**峰值周期 Tp，也不能当 ERA5 的 Tm-1 使用。代码提供了 `core/ships.py` 的 `tm02_to_tp(tm02, factor=TP_FROM_TM02_FACTOR)` 与 `encounter_period_from_tm02(...)`，默认常量 `TP_FROM_TM02_FACTOR = 1.20`，即 `Tp ≈ 1.20·Tm02`（Tm02 均值 7.38 s 时 Tp≈8.86 s）。该系数来自风浪充分成长时 `Tp/Tm02` 约 1.1—1.3 的工程近似，**不是数据自带 Tp**；报告中须注明近似性质，并给出系数敏感性分析（1.1/1.2/1.3 等）；Tm02 与 Tm-1 的对照见 §2.4，`core/api.py` 的 `encounter_table` 即按该近似输出三船型遭遇周期表。

### 5.3 奇异情形与异常

- U=0 时 ωe=ω、Te=Tp（自检恒等式，测试中用作校验）；
- `|ωe| < 1e-9 rad/s` 视为共振，Te 返回 `inf`（避免除零），fe 返回 0.0；
- NaN 输入对应位置输出 NaN；Tp≤0、U<0、g≤0 或数组中任一有限元素非法时抛 ValueError；纯标量返回 float，数组按 numpy 广播规则返回 ndarray。

### 5.4 算例（可直接用于答辩）

| Tp (s) | U (m/s) | beta | ωe (rad/s) | Te (s) | 说明 |
|---|---|---|---|---|---|
| 8 | 0 | 0 | 0.785398 | 8.0000 | 船速为 0，Te=Tp |
| 8 | 10 | 0 | 0.156601 | 40.1223 | 顺浪（随浪），遭遇周期变长 |
| 8 | 10 | π/2 | 0.785398 | 8.0000 | 横浪，cos=0，Te=Tp |
| 8 | 10 | π | 1.414196 | 4.4429 | 迎浪（顶浪），遭遇周期变短 |
| 8 | 12.4904799 | 0 | ≈0 | inf | 共振（U=g/ω） |

真实数据算例（2025-07 月均 Tm02=7.89 s → Tp≈9.468 s，β=0 按 `core/ships.py` 定义为**顺浪/随浪**）：集装箱船 Te≈31.15 s、散货船 18.46 s、油轮 19.81 s（设计航速 20/14/15 kn；存档 `cache/算例数字_真实数据_demo.json`）。

### 5.5 在软件中的定位

遭遇周期只影响船舶运动响应（纵摇/垂荡等），**本版软件用它做船型差异说明，尚未进入 R 公式**——R 仍只由波高、波陡、风速（当前风缺测，按 §4.7 两因素）加权并乘船型脆弱度。把 Te 纳入船型响应修正项列入后续工作。

## 6. 航线风险剖面

### 6.1 大圆航线离散（slerp）

把起终点经纬度转为单位球直角坐标 A、B，令 `θ = arccos(A·B)`、节点参数 `f = k/(n-1)`（k=0..n-1），球面线性插值节点为 `v(f) = [ sin((1-f)·θ)·A + sin(f·θ)·B ] / sinθ`，再转回经纬度。边界处理：起终点重合（θ<1e-10 rad）退化为经纬度线性插值；近对跖点（π−θ<1e-10 rad）改用起点切向参数化避免 sinθ→0；首末节点钉在输入坐标上；经度输出归一化到 [−180,180)。段距离用 haversine 逐段累加为 `dist_km`，各段初始方位角范围 [0,360)。

### 6.2 球面距离（haversine）

`a = sin²(Δφ/2) + cosφ1·cosφ2·sin²(Δλ/2)`，`c = 2·atan2(√a, √(1−a))`，`d = R·c`；φ、λ 为纬度、经度（弧度），地球半径 `R = 6371.0088 km`；赤道经度差 1° 的距离为 `R·π/180 = 111.195 km`（单测校验值）。

### 6.3 风险场采样与航时

- **双线性采样**（`sample_grid`，默认 bilinear）：按查询点定位周围 4 个格点，权重 `(1−tx)(1−ty)`、`tx(1−ty)`、`(1−tx)ty`、`tx·ty`；4 角点任一 NaN 则结果 NaN（不论权重是否为 0）；查询点超出网格时钳制到边界；经度用模运算处理 360° 周期（361°≡1°）；降序网格内部自动翻转为升序；`nearest` 按最近格点原值返回。真实数据的 0.2° 网格含陆地 NaN，航线若擦过陆地格点，采样结果按 NaN 处理（界面显示“缺测”，不得当 0）。
- **航速推进**：航速单位 kn，`1 kn = 1.852 km/h = 0.5144444 m/s`；累计航时 `time_h = dist_km / (speed_kn × 1.852)`。
- 默认航线节点数 100（含首末）。

### 6.4 风险分级与危险段口径

逐节点风险值按 `0.25 / 0.5 / 0.75` 分 0—3 级（NaN→−1）。对连接节点 i 与 i+1 的航段，只要**两端节点至少一端等级 ≥2（高风险及以上）**，该段航程与航时即计入 `danger_km` / `danger_hours`，故危险统计包含危险节点区间前后各“半段”。`danger_segments` 把等级 ≥2 的连续节点合并为区间 `{i0, i1, km = dist_km[i1] − dist_km[i0]}`，其 km 是首末节点间累计航程，合计通常略小于 `danger_km`。

| 汇总字段 | 单位/类型 | 口径 |
|---|---|---|
| `total_km` / `total_hours` | km / h | 航线总里程 / 总航时 |
| `n_nodes` | int | 节点数（含首末） |
| `max_risk` / `mean_risk` | — | 有效风险最大值 / 有效节点算术平均；全 NaN 时 None |
| `max_risk_index` | int | 最大风险节点序号；全 NaN 时 −1 |
| `max_risk_lon` / `max_risk_lat` | 度 | 最大风险节点经纬度；无有效值时 None |
| `danger_nodes` | int | 等级 ≥2 的节点数 |
| `danger_km` / `danger_hours` | km / h | 危险航段里程 / 航时（段两端至少一端等级 ≥2） |
| `danger_segments` | list[dict] | 连续危险节点区间 `{i0, i1, km}` |

### 6.5 真实数据演示算例【真实数据】

设置：CMEMS WAVERYS 2025-07，研究区 30°S—42°S/15°E—25°E；阈值用 2016—2025 全时序逐格点 P95/P99；风险为两因素版本（无风场，hs+波陡按 §4.7 重归一化，stat=mean）；航线起终点 `(17.0°E, 35.0°S) → (24.5°E, 38.5°S)`，100 节点。数字存档 `cache/算例数字_真实数据_demo.json`，图件 `figs/real/fig_real01—05.png`。

**界面②极端识别（2025-07）**：

| 阈值 | 峰值时次 | 峰值时次极端格点（mask_peak） | 占海面比例 | 当月事件总数 |
|---|---|---|---|---|
| P95 | 2025-07-17T18:00 | 2220 | 95.0% | 11 047 |
| P99 | 2025-07-17T18:00 | 1171 | 50.1% | 3 022 |

**风险场（2025-07，stat=mean）**：

| 船型 | 面平均 R | 面最大 R | 高风险以上面积占比 |
|---|---|---|---|
| 集装箱船 | 0.523 | 0.660 | 67.7% |
| 散货船 | 0.392 | 0.495 | 0.0% |
| 油轮 | 0.429 | 0.541 | 14.3% |

**航线风险剖面（全长 772.9 km）**：

| 船型 | 设计航速 kn | 总航时 h | 平均风险 | 最大风险 | 危险航段 km / h |
|---|---|---|---|---|---|
| 集装箱船 | 20 | 20.9 | 0.527 | 0.60（节点 60，21.5°E, 37.2°S） | 507.5 / 13.7 |
| 散货船 | 14 | 29.8 | 0.395 | 0.45（节点 60） | 0 / 0 |
| 油轮 | 15 | 27.8 | 0.433 | 0.49（节点 59，21.4°E, 37.1°S） | 0 / 0 |

- 集装箱船摘要原文：“航线全长 772.9 km，预计航行 20.9 h；最大风险 0.60（节点 60，21.5°E, 37.2°S）；高风险以上航段合计 507.5 km / 13.7 h。”
- 三船型最大风险排序（集 0.60 > 油 0.49 > 散 0.45）与脆弱度排序一致（1.15 > 0.95 > 0.85）；风险值整体偏低，因无风项且分级阈值为规格经验值（§9.2）。
- 集装箱船危险航段 `danger_segments` 为节点 35—99、区间 499.65 km；`danger_km` 按“段两端至少一端等级 ≥2”口径为 507.5 km / 13.7 h，符合 §6.4。

> **合成样本演示（v0.1 后备方案，仅在无真实数据环境使用）**：航线 1380.4 km、集装箱 20 kn→37.3 h、三船型最大风险 1.00/0.79/0.87（集/散/油）；该组数字仅用于界面联调，禁止写入研究结果。

## 7. 验证方法与结果

### 7.1 单元测试（可复现）

运行环境：`C:\Users\军婷\.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\python\python.exe`；运行前设 `PYTHONPATH=E:\大创\.pylibs`、`PYTHONIOENCODING=utf-8`、`MPLBACKEND=Agg`。2026-12-08 实测：

| 测试文件 | 用例数 | 主要覆盖点 | 结果 |
|---|---|---|---|
| `tests/test_threshold.py` | 23 | 分位数手算与 numpy 对照；严格/含等号；NaN 与全 NaN；形状/dtype/2D/DataArray 时间维顺序；全局阈值；`exceed_count`/`count_events`/`event_statistics`；阈值场描述统计；真实 CSV 读取（10 年表、2025 对比表、缺 P95 列表） | ALL TESTS PASSED (23 tests) |
| `tests/test_risk_ships.py` | 18 | 三船型参数与权重；`get_ship` 别名与 KeyError；航速换算；Te 标量/向量/广播/NaN/异常/共振；fe；船型表；风险常量；波陡；归一化/分级；R 默认/参数优先/广播/范围/NaN；风险分级；`risk_to_dict` | ALL TESTS PASSED (18 tests) |
| `tests/test_route.py` | 23 | 常量；haversine 与方位角；大圆节点（赤道/极点/重合/极短/跨日期线/对跖/非法 n）；网格采样（线性场精确/最近邻/钳制/360° 环绕/NaN 角点/降序/非法参数）；航线剖面（几何/航时/风险采样/分级/危险段/多危险区间/常阈值场/非法参数）；摘要文本 | ALL TESTS PASSED (23 tests) |
| `tests/test_risk_extensions.py` | 8 | 风项缺测 `wind=None` 重归一化（默认权重/船型权重/数组与 NaN/可达高风险级）；`tm02_to_tp` 及非法参数；`encounter_period_from_tm02`；真实量级样例 | ALL TESTS PASSED (8 tests) |
| `tests/test_real_data.py` | 12 | 数据状态/元信息；网格与海陆掩膜；月切片对齐；月平均场；阈值缓存与阈值场；与 A 组辅助场逐格点一致；month_extreme；risk_map 与船型排序；risk_map 统计模式；route_risk；compare_ships；encounter_table | ALL TESTS PASSED (12 tests) |

合计 **84 条**全部通过（`python tests/run_all.py`：23 + 18 + 23 + 8 + 12）。测试只验证“代码算得是否正确”，真实海区结果精度见 §3.8 与 §7.4。

### 7.2 手算校验样例

| 校验项 | 手算/解析值 | 断言 |
|---|---|---|
| 逐格点分位位置 | n=20、取值 1..20：q=95 时 h=(20−1)×0.95=18.05，θ=19+0.05×(20−19)=**19.05 m**；q=99 时 h=18.81，θ=**19.81 m** | 一致（1e-9） |
| 风险指数 | 4 m/0.035/15 m/s：默认 **R=0.50**；集装箱 0.575；散货 0.425；油轮 0.475 | 一致（1e-12） |
| 遭遇周期 | Tp=8、U=0→**8.0 s**；U=10、beta=0（顺浪）→ωe=0.156601、**Te=40.1223 s**；beta=π（迎浪）→**4.4429 s**；共振 U=9.81/ω=12.4905→**inf** | 一致（1e-12）；规格近似值 40.126 s 在 0.01 s 容差内 |
| 球面距离 | 赤道 1°：6371.0088×π/180=**111.195 km** | 一致（1e-9） |
| 航线解析解 | 线性风险场 R=0.1+0.06·lon：沿程采样逐点等于解析值；危险节点 34 个、危险段 34 段、`danger_segments` 1 段（节点 67—100） | 一致（1e-12 / 1e-6） |

### 7.3 合成样本统计链路自洽性（v0.1 后备方案，仅联调）

合成场统计与 2025 年 CMEMS 参考值对照（`docs/算例数字_threshold.md` §2.1）：

| 统计量 | 2025 CMEMS 参考 m | 合成样本场 m | 相对偏差 |
|---|---|---|---|
| 平均波高 | 3.297 | 3.297 | +0.00% |
| P90 | 4.971 | 4.985 | +0.28% |
| P95 | 5.717 | 5.762 | +0.78% |
| P99 | 7.139 | 7.688 | +7.69% |

均值/P90/P95 已校准到参考值 1% 以内，P99 偏高 +7.69%；它只用于验证算法链路，**不代表真实海况**。

### 7.4 真实数据验证结果与状态（已完成）

| 序号 | 验证项 | 方法 | 实测/输出 | 状态 |
|---|---|---|---|---|
| 1 | 真实数据访问层 | `core/cmems.py` 读取 10 个年度 nc、拼接完整时间轴 | 14612 时次 × 61 × 51；海 2337 / 陆 774；无异常 | 已完成 |
| 2 | 原始 nc 解码抽样 | 随机 10 个时次-格点（2 个陆地 fill），h5netcdf 解码 vs `int16×0.01+add_offset` 手算 | 8 个有效点最大误差 **0.0 m** | 已完成 |
| 3 | 逐格点阈值独立核验 | 与 A 组 `hs_p95`/`hs_p99` 逐格点比较 | r=1.000000；最大绝对差 ~1e-7 m；\|Δ\|≤0.05 m 占比 100.00% | 已完成（§3.8） |
| 4 | 分位数交叉验证 | 与 `numpy.nanpercentile(method="linear")` 一致；pandas 对照 | numpy 口径一致；pandas 交叉对照可后续补（非阻塞） | 已完成（numpy） |
| 5 | 域统计一致性 | 真实场 10 年海面格点等权域值 vs `cmems_stats_yearly.csv` | 均值 3.290、P90 4.970、P95 5.720、P99 7.240、最大 13.600 m；cos(lat) 加权均值 3.274 m；与 CSV 10 年 P95 5.72 / P99 7.26 一致 | 已完成 |
| 6 | 真实事件统计 | 按 §3.7 口径统计 | P95：超阈总数 1 698 994、事件总数 456 757、单格点最多 230；P99：341 242、134 041、69 | 已完成（§3.7） |
| 7 | 真实风险/航线演示 | `api.risk_map`/`route_risk`（2025-07，stat=mean，两因素） | 面平均风险 0.523 / 0.392 / 0.429；航线 772.9 km、集装箱 20.9 h、最大风险 0.60、危险航段 507.5 km / 13.7 h | 已完成（§6.5） |
| 8 | 2025 子集敏感性 | 2025 单年 vs 全时序逐格点阈值 | P95：平均差 −0.0207、最大绝对差 0.3600、RMSE 0.1281 m；P99：−0.2343、0.6543、0.2826 m（单年偏低） | 已完成（结论：必须用 10 年全时序） |
| 9 | 接口集成测试 | `tests/test_real_data.py`（12 条）+ `scripts/check_api.py` | 全部通过 | 已完成 |
| 10 | 真实图件 | `scripts/demo_real.py` | `figs/real/fig_real01—05.png` | 已完成 |

**仍未完成（非阻塞/后续）**：pandas 分位数交叉对照；2025 子集敏感性图件；风险分级阈值的 AIS/事故样本校准（§9.2）。

## 8. 参数汇总表

### 8.1 算法参数与常量

| 参数/常量 | 取值 | 单位 | 定义位置 | 说明 |
|---|---|---|---|---|
| 默认分位数 p95 / p99 | 95.0 / 99.0 | % | `threshold.calc_threshold` | 百分数，非 0—1 小数 |
| 超阈口径 | 严格大于 `>` | — | `inclusive=False` 默认 | `inclusive=True` 为 `≥` |
| 有效波高四级阈值 | 2 / 4 / 6 / 8 | m | `risk.HS_THRESHOLDS` | 分级用前三个，t4 仅归一化上限 |
| 波陡四级阈值 | 0.02 / 0.035 / 0.05 / 0.07 | 无量纲 | `risk.STEEP_THRESHOLDS` | 同上 |
| 风速四级阈值 | 10 / 15 / 20 / 25 | m/s | `risk.WIND_THRESHOLDS` | 同上（当前风缺测，暂不参与） |
| 默认指标权重 | (0.50, 0.30, 0.20) | — | `risk.DEFAULT_WEIGHTS` | 波高/波陡/风速，和为 1 |
| 船型权重 | 集 (0.50,0.30,0.20)；散 (0.55,0.25,0.20)；油 (0.45,0.30,0.25) | — | `ships.SHIP_TYPES` | 三者和均为 1 |
| 船型脆弱度 f | 集 1.15 / 散 0.85 / 油 0.95 | — | `ships.SHIP_TYPES` | 越大风险越高 |
| 权重归一容差 | 1e-6 | — | `risk._validate_weights`、`ships.ShipType` | 超差抛 ValueError |
| 风险四级分级线 | 0.25 / 0.5 / 0.75 | — | `risk.RISK_LEVEL_THRESHOLDS`（`route` 同值） | 阈值点进下一级 |
| 重力加速度 g | 9.81 | m/s² | `risk.G`、`ships.G` | 两模块同值 |
| 节→米每秒 | 0.5144444444 | m/s per kn | `ships.KN_TO_MS`、`route.KNOT_TO_MS` | 1 kn = 0.5144444 m/s |
| 节→千米每小时 | 1.852 | km/h per kn | `route._KMH_PER_KNOT` | 航时换算 |
| 地球半径 R | 6371.0088 | km | `route.EARTH_RADIUS_KM` | haversine 与大圆插值 |
| 航线默认节点数 | 100 | 个 | `route.DEFAULT_NODES` | 含起终点；经度输出归一化到 [−180,180) |
| 大圆退化阈值 | 1e-10 | rad | `route._SLERP_EPS_RAD`、`_ANTIPODAL_EPS_RAD` | 重合/近对跖分支 |
| 共振阈值 | 1e-9 | rad/s | `ships.encounter_period` | `\|ωe\|` 小于该值取 inf |
| Tm02→Tp 经验系数 | 1.20 | — | `ships.TP_FROM_TM02_FACTOR` | `Tp ≈ 1.20×Tm02`（工程近似，需敏感性分析） |
| 风项缺测处理 | `wind=None` 两因素重归一化 | — | `risk.risk_index` | 权重按 w1+w2 归一，严禁 wind=0 |
| 缺测约定 | 全流程统一 NaN（含陆地格点） | — | 四个模块 | NaN 不当作 0，不参与超阈、风险与采样 |

### 8.2 真实数据与对照参数

| 参数 | 取值 | 说明 |
|---|---|---|
| 产品/数据集 | CMEMS WAVERYS `GLOBAL_MULTIYEAR_WAV_001_032`；`cmems_mod_glo_wav_my_0.2deg_PT3H-i`（202411） | 主用海浪数据 |
| 范围/网格 | 30°S—42°S、15°E—25°E；0.2°；61×51（lat −42…−30，lon 15…25） | 海上 2337、陆地 774 |
| 时间 | 2016-01-01 00:00 — 2025-12-31 18:00 UTC；每天 00/06/12/18；14612 时次 | 6 小时间隔 |
| 变量 | `swh`（m，int16×0.01 解码）、`mwp`（Tm02，s）、`mwd`（来向，度） | 无 u10/v10 风场 |
| 缺测处理 | 陆地 NaN、海面无缺测；缺测比例 24.88%；**不填 0** | 分母须注明：海上格点日/格点数/面积及是否 cos(lat) 加权 |
| 辅助场 | `cmems_stats_grids.nc` 的 `hs_*`/`exceed_frac`/`ocean`，`threshold_m=6.0` | 仅辅助，不替代独立核验 |
| 周期口径 | Tm02（本包 `mwp`）≠ Tm-1（ERA5 `mwp`）≠ Tp | 比较周期必须同口径 |
| Tp 近似系数 | `TP_FROM_TM02_FACTOR = 1.20`（`Tp≈1.20×Tm02`） | 经验近似，非数据自带 Tp |
| 风险风项 | 缺测 → 两因素重归一化 `R = f·(w1H'+w2s')/(w1+w2)` | 严禁 wind=0 |
| 面积权重 | `cos(lat)`（面积加权时） | 报告须注明加权口径 |
| 阈值缓存 | `cache/thresholds_cmems_2016_2025.npz`；摘要 `cache/thresholds_real_summary.json` | `scripts/precompute_real.py` 生成 |

### 8.3 合成样本参数（v0.1 后备方案，仅无数据环境联调）

| 参数 | 取值 | 说明 |
|---|---|---|
| 默认区域/网格 | 20°S—50°S、10°E—35°E，0.5°（61×51） | `sample.DEFAULT_REGION`，非项目真实网格 |
| 默认时段/种子 | 2016—2025 年、2 天步长（1827 时次）、种子 20261208 | 可复现联调 |
| 校准目标 | 均值 3.297、P90 4.971、P95 5.717、P99 7.139 m | 来自 2025 CMEMS 真实统计 |
| 变量与标记 | `swh`/`tp`/`wind`；`attrs` 标记 `synthetic_sample` | 禁止作为研究结果 |

## 9. 降级方案与已知局限

### 9.1 对应任务书“卡住了”条款的降级方案

| 任务书条款 | 任务书要求 | 本实现状态 | 说明/证据 |
|---|---|---|---|
| 阈值算不出 | 全海域固定值（如 6 m），注明简化 | **部分覆盖** | `calc_threshold_global` 输出全域统一下限阈值；`load_thresholds_from_csv` 可把 2025 CMEMS P95=5.717 m 作兜底常量；模块支持任意常量阈值，未硬编码 6 m，界面接入时须注明“简化方案” |
| 航线写不出 | 三条固定航线硬编码 | **未覆盖（待界面组）** | `route_profile` 支持任意起终点/航速/网格，界面层硬编码三条航线端点后直接调用即可；B 组模块不内置具体航线 |
| 三船型结果一样 | 只改脆弱度系数 | **已覆盖** | 三船型脆弱度 1.15/0.85/0.95 且权重不同；真实数据演示面平均风险 0.523 / 0.392 / 0.429、面最大 0.660 / 0.495 / 0.541，已明显区分（§6.5） |

### 9.2 已知局限

| 局限 | 影响 | 现状与处置 |
|---|---|---|
| 风场未交付（u10/v10 缺） | 当前风险指数为两因素版本，风险绝对值偏低、不可与含风版本直接比较 | 按 §4.7 重归一化并标注“两因素版本”；待风场到位恢复三因素重算 |
| 本数据周期只有 Tm02 | Tm02 不是 Tp/Tm-1，遭遇周期/波陡输入需近似 | 已提供 `tm02_to_tp`（系数 `TP_FROM_TM02_FACTOR=1.20`）与 `encounter_period_from_tm02`；仍须做系数敏感性分析，周期比较严格同口径 |
| 单年窗口对 P99 偏低 | 仅用 2025 年时 P99 阈值平均差 −0.2343 m、最大绝对差 0.6543 m、RMSE 0.2826 m | 软件固定用 10 年全时序阈值（§3.8）；单年仅作快速排查 |
| 阈值对数据源敏感 | 2025 年 ERA5 P95（5.31 m）比 CMEMS（5.72 m）低 7.7%，换源后极端计数整体偏移 | 固定 CMEMS(WAVERYS) 数据源并写明；换源必须重算阈值 |
| 再分析产品非观测真值 | CMEMS/ERA5 差异成因复杂（分辨率、模式、同化方案与权重） | 报告只表述“产品间差异”，不认定任一方为真值，不归因于“有无同化” |
| 船型参数为工程典型值；风险分级阈值为规格经验值 | 风险绝对值与等级判定存在不确定性（真实演示风险值偏保守） | 船型参数待补真实文献；风险分级阈值 0.25/0.5/0.75 **需用 AIS/事故样本校准，属后续工作** |
| 未做流—浪订正 | 厄加勒斯流对局地波高/风险的影响未进入模型 | 列入项目后续工作 |
| 遭遇周期采用深水、忽略海流假设 | Te 为近似值 | 后续可加入流致多普勒与有限水深修正 |
| 合成样本 P99 偏高 +7.69% | 合成场极端区偏多 | v0.1 后备方案，仅用于联调，禁止作为研究结论 |
| `route_profile` 的 `ship` 参数为占位 | 航线风险不会自动随船型切换 | 调用方先按船型算风险场再传入 |
| 风险指数为相对指数而非概率 | 不应表述为“发生概率” | 报告统一表述为“综合风险指数（0—1）” |

## 10. 复现步骤

### 10.1 环境与命令（PowerShell，Windows）

```powershell
$py = 'C:\Users\军婷\.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\python\python.exe'
$env:PYTHONPATH = 'E:\大创\.pylibs'; $env:PYTHONIOENCODING = 'utf-8'; $env:MPLBACKEND = 'Agg'
cd 'E:\大创\capesafe'
& $py tests\test_threshold.py        # 期望：ALL TESTS PASSED (23 tests)
& $py tests\test_risk_ships.py       # 期望：ALL TESTS PASSED (18 tests)
& $py tests\test_route.py            # 期望：ALL TESTS PASSED (23 tests)
& $py tests\test_risk_extensions.py  # 期望：ALL TESTS PASSED (8 tests)
& $py tests\test_real_data.py        # 期望：ALL TESTS PASSED (12 tests)
& $py tests\run_all.py               # 期望：合计 84 条；通过 84 条；失败 0 条
& $py scripts\precompute_real.py     # 真实阈值预计算：重建 cache/thresholds_cmems_2016_2025.npz、docs/算例数字_真实数据.md、cache/thresholds_real_summary.json
& $py scripts\demo_real.py           # 真实数据 5 张图：figs/real/fig_real01—05.png、cache/算例数字_真实数据_demo.json
& $py scripts\check_api.py           # Streamlit 接口冒烟测试（需先有阈值缓存）
# 注：B 组统一用 h5netcdf/h5py 引擎直读中文路径（core/cmems.py）；netCDF4 在中文路径下会报 FileNotFoundError，
#     数据包 读取示例.py 的 staging 写法仅供 netCDF4 用户参考。
& $py "C:\Users\军婷\Desktop\CapeSafe_CMEMS海浪_2016-2025\读取示例.py"
```

### 10.2 产物与数据路径

| 产物/数据 | 路径 | 性质 |
|---|---|---|
| 真实格点数据 | `C:\Users\军婷\Desktop\CapeSafe_CMEMS海浪_2016-2025\data\raw\cmems_wave_YYYY.nc` | 【真实数据】 |
| 质控与辅助场 | 同包 `data/out/cmems_qc_report.txt`、`cmems_stats_grids.nc` | 【真实数据】辅助 |
| 域尺度统计 CSV | 同包 `data/out/`、`参考对照/`；仓库内 `data/csv/` 4 个 CSV | 【真实统计】 |
| 真实阈值缓存/摘要 | `cache/thresholds_cmems_2016_2025.npz`、`cache/thresholds_real_summary.json` | 【真实数据】B 组计算 |
| 真实数据算例 | `docs/算例数字_真实数据.md` | 【真实统计】自动生成 |
| 真实演示数字 | `cache/算例数字_真实数据_demo.json` | 【真实数据】演示 |
| 真实图件 | `figs/real/fig_real01—05.png` | 【真实数据】图件 |
| 单元测试结果 | 控制台 `ALL TESTS PASSED (...)` | 代码验证 |
| 接口冒烟测试 | `python scripts/check_api.py` 输出 | 接口验证 |
| 合成演示图/数字（v0.1 后备） | `figs/fig01—fig04*.png`、`cache/算例数字_demo.json`、`cache/sample_swh.nc` | 【合成样本演示】备用 |

注意：`precompute_real.py` / `demo_real.py` 生成真实数据产物；`demo_b.py` / `validate_with_csv.py` 只生成合成后备产物。本附录真实数字以 2026-12-08 运行存档为准（`docs/算例数字_真实数据.md`、`cache/算例数字_真实数据_demo.json`），合成数字仅用于无数据环境联调。

## 11. AI 使用与学术规范声明

1. **AI 辅助范围**：本附录及 `core/threshold.py`、`risk.py`、`ships.py`、`route.py` 与三份测试由 AI 辅助生成；B 组对算法逻辑逐条人工核验。
2. **核验方式**：84 条可复现单元测试（23 + 18 + 23 + 8 + 12，含手算样例、与 numpy 对照、真实 CSV 读取、真实数据集成、风项缺测与 Tm02 扩展）+ 代码走查；2026-12-08 全部通过。真实格点数据的阈值核验按 §3.8 执行，数字由 `scripts/precompute_real.py` 自动生成（非人工填写），风险/航线演示数字由 `scripts/demo_real.py` 自动生成。
3. **未使用 AI 生成任何研究数据或研究结果**：真实数据与真实统计全部来自 A 组交付的 CMEMS WAVERYS / ERA5 数据与统计；合成样本为 v0.1 后备方案，仅为软件联调用，已在代码 `attrs`、文件命名、图件水印与本文档中多重标注，禁止写入申报书/论文/答辩材料；真实数据验证数字由 B 组脚本计算生成，未编造任何未实测数字。
4. **遵守学术规范**：执行《挑战杯项目执行手册》第九条“不得用 AI 生成数据与结果”；本附录不虚构参考文献，船型参数的真实文献出处待 B 组补引（当前作为工程典型值使用）。
