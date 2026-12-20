# 【正式 V1.0 冻结版】算法代码封存说明

- **版本**：正式 V1.0 冻结版
- **日期**：2026-12-12
- **状态**：已封存；不再修改算法核心逻辑
- **封存目录**：`CapeSafe_正式V1.0冻结版_2026-12-12`

---

## 1. 冻结范围

| 文件 | 角色 |
|---|---|
| `risk.py` | 三指标归一化、加权风险指数、风险等级、波陡换算 |
| `ships.py` | 三船型权重与参数、船型查询、遭遇周期 |
| `route.py` | 大圆距离、累计航程、逐节点风险、沿程剖面 |
| `plot_route_risk.py` | 真实 CMEMS/ERA5 数据的三船型曲线 |
| `plot_report_figures.py` | 三张报告图（沿程/船型/fixed-quantile） |
| `case_studies.py` | 三组正式算例生成 |
| `summarize_cases.py` | 三算例统计汇总表与说明文档 |
| `make_figure_docx.py` | 三张成果图 Word 图页 |
| `make_core_doc.py` | 一页纸算法核心要点文档 |
| `selftest.py` | 常量、risk、ships、route 集中自检 |
| `README.md` / `requirements.txt` | 运行说明与依赖清单 |

`capesafe/core` 为界面/API 集成层，不在本次算法代码冻结清单内；其阈值、权重与冻结常量一致，未做修改。

---

## 2. 固定参数

| 项目 | 固定值 |
|---|---|
| 有效波高阈值 `HS_THRESHOLDS` | `(2.0, 4.0, 6.0, 8.0)` m |
| 波陡阈值 `STEEP_THRESHOLDS` | `(0.02, 0.035, 0.05, 0.07)` |
| 风速阈值 `WIND_THRESHOLDS` | `(10.0, 15.0, 20.0, 25.0)` m/s |
| 默认权重 `DEFAULT_WEIGHTS` | `(0.50, 0.30, 0.20)` |
| 风险分级线 `RISK_LEVEL_THRESHOLDS` | `(0.25, 0.50, 0.75)` |
| 集装箱船权重 | `(0.50, 0.30, 0.20)` |
| 散货船权重 | `(0.55, 0.25, 0.20)` |
| 油轮权重 | `(0.45, 0.30, 0.25)` |
| 地球半径 | `6371.0088 km` |
| 重力加速度 | `9.81 m/s²` |

固定公式：

```text
R = clip(w_Hs·Hs' + w_S·S' + w_U·U', 0, 1)

fixed:
    i = digitize(x, bins, right=False)
    lo = b(i-1)（i=0 时取 0），hi = b(i)
    x' = (i + (x - lo)/(hi - lo)) / 4

quantile:
    x' = clip(x / P95, 0, 1)

S = 2π·Hs / (g·Tp²)
```

风险等级：`0≤R<0.25` 安全（0）；`0.25≤R<0.5` 注意（1）；`0.5≤R<0.75` 危险（2）；`0.75≤R≤1` 极端（3）；`R=NaN` 为 -1。

---

## 3. 最终校验结果

### 3.1 集中自检

```text
PASS: constants
PASS: risk
PASS: ships
PASS: route
ALL 4 TEST GROUPS PASSED
```

覆盖内容：

- 阈值、权重、分级线、地球半径、重力加速度逐项断言；
- 6 条风险指数主用例 + 阈值/负值/等级/船型名称边界；
- 三船型权重、遭遇周期、非法参数；
- 5 节点沿程 fixed/quantile、三船型、NaN、距离。

### 3.2 静态编译

10 个 Python 文件 `py_compile` 全部通过（退出码 0）。

### 3.3 生成脚本冒烟测试

| 脚本 | 结果 |
|---|---|
| `summarize_cases.py` | 退出码 0 |
| `plot_report_figures.py` | 退出码 0，三张 PNG |
| `plot_route_risk.py` | 退出码 0，三船型曲线 |
| `case_studies.py` | 退出码 0 |
| `make_figure_docx.py` | 退出码 0 |
| `make_core_doc.py` | 退出码 0，一页纸文档 |

### 3.4 调试代码审计

- `risk.py`、`ships.py`、`route.py`：无 `print`、无内嵌测试块；
- 全部绘图/算例/文档脚本：无 `print`；
- 仅 `selftest.py` 保留测试 PASS 输出。

---

## 4. 完整性校验

- 代码文件 SHA256 见 `SHA256SUMS.txt`；
- 机器可读版本、常量与哈希见 `FREEZE_MANIFEST.json`；
- 封存包 SHA256 在交付时另行给出。

---

## 5. 冻结政策

1. 本目录内 `risk.py`、`ships.py`、`route.py` 的公式、阈值、权重、分级线、归一化逻辑不再修改。
2. 如确需修改算法核心，必须升级为 V1.1，重新运行 `selftest.py`、重新生成 `SHA256SUMS.txt` 并重新封存。
3. 绘图、算例、文档脚本可在不改变风险数值的前提下调整版式；涉及风险序列的改动须回到本冻结版本重新生成。
4. 数据依赖不随代码冻结：CMEMS 海浪、ERA5 风场、算例 CSV 仍按原路径或 `CAPESAFE_CMEMS_DIR` 配置。
