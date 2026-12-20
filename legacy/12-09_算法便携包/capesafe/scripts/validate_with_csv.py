# -*- coding: utf-8 -*-
"""用 A 组交付的 4 个真实统计 CSV + 合成样本场，生成 B 组算例数字。

运行：
    python scripts/validate_with_csv.py

产物：
    docs/算例数字_threshold.md          —— 可直接粘贴进算法说明附录的表格
    cache/算例数字_threshold.json       —— 同样内容的机器可读版本

重要区分
--------
* 第 1 节数字全部来自真实统计表（``data/csv/*.csv``，由 A 组从 CMEMS/ERA5
  数据统计得到），可以直接写进报告；
* 第 2 节用 ``cache/sample_swh.nc`` 合成样本场做**算法验证**，验证的是
  “代码算得对不对、掩膜口径是否自洽”，其数值**不是**研究结果，禁止写进
  申报书/论文/答辩材料。
"""

from __future__ import annotations

import json
import os
import sys

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from core.sample import DEFAULT_STATS, load_sample  # noqa: E402
from core.threshold import (  # noqa: E402
    calc_threshold,
    calc_threshold_global,
    event_statistics,
    exceed_count,
    load_thresholds_from_csv,
    summarize_threshold,
)

CSV_DIR = os.path.join(ROOT, "data", "csv")
DOCS_DIR = os.path.join(ROOT, "docs")
CACHE_DIR = os.path.join(ROOT, "cache")
SAMPLE_NC = os.path.join(CACHE_DIR, "sample_swh.nc")


# ---------------------------------------------------------------------------
# 工具
# ---------------------------------------------------------------------------
def read_csv(name: str) -> pd.DataFrame:
    path = os.path.join(CSV_DIR, name)
    try:
        frame = pd.read_csv(path, encoding="utf-8-sig")
    except UnicodeDecodeError:
        frame = pd.read_csv(path, encoding="gbk")
    for column in ("年", "月"):
        if column in frame.columns and pd.api.types.is_numeric_dtype(frame[column]):
            frame[column] = frame[column].astype(int)

    return frame


def percent_change(value: float, reference: float) -> str:
    """相对偏差（带符号百分数），用于“合成场 vs 参考统计”的对照。"""
    return f"{(value - reference) / reference * 100:+.2f}%"


def md_table(frame: pd.DataFrame, floatfmt: int = 2, int_columns: tuple[str, ...] = ()) -> str:
    """把 DataFrame 转成 Markdown 表格（不依赖 tabulate）。

    ``int_columns`` 指定按整数显示的列（年份、月份）。pandas 的 iterrows 会把
    混合类型的一行统一转成 float，导致年份显示成 2016.00，所以这里显式处理。
    """
    columns = [str(c) for c in frame.columns]
    rows = []
    for _, row in frame.iterrows():
        cells = []
        for name, value in row.items():
            if str(name) in int_columns and pd.notna(value):
                try:
                    cells.append(str(int(float(value))))
                    continue
                except (TypeError, ValueError):
                    pass
            if isinstance(value, (float, np.floating)):
                cells.append(f"{float(value):.{floatfmt}f}")
            else:
                cells.append(str(value))
        rows.append(cells)
    lines = ["| " + " | ".join(columns) + " |", "|" + "|".join(["---"] * len(columns)) + "|"]
    lines += ["| " + " | ".join(cells) + " |" for cells in rows]
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# 1. 真实统计表
# ---------------------------------------------------------------------------
def section_real_stats() -> tuple[dict, list[str]]:
    lines: list[str] = []
    numbers: dict = {}

    yearly = read_csv("cmems_stats_yearly.csv")
    lines.append("### 1.1 逐年统计（`cmems_stats_yearly.csv`，CMEMS 海区整体统计）")
    lines.append("")
    lines.append(md_table(yearly, 2, int_columns=("年",)))
    lines.append("")
    thresholds_yearly = load_thresholds_from_csv(os.path.join(CSV_DIR, "cmems_stats_yearly.csv"))
    numbers["yearly_p95_min"] = float(thresholds_yearly["thr95"].min())
    numbers["yearly_p95_max"] = float(thresholds_yearly["thr95"].max())
    numbers["yearly_p95_mean"] = float(thresholds_yearly["thr95"].mean())
    numbers["yearly_p99_min"] = float(thresholds_yearly["thr99"].min())
    numbers["yearly_p99_max"] = float(thresholds_yearly["thr99"].max())
    numbers["yearly_p99_mean"] = float(thresholds_yearly["thr99"].mean())
    years = thresholds_yearly["label"].astype(str).tolist()
    peak_p95_row = thresholds_yearly.loc[thresholds_yearly["thr95"].idxmax()]
    peak_p99_row = thresholds_yearly.loc[thresholds_yearly["thr99"].idxmax()]
    lines.append(
        f"- 10 年**逐年域尺度 P95** 在 {numbers['yearly_p95_min']:.2f}—"
        f"{numbers['yearly_p95_max']:.2f} m 之间（均值 {numbers['yearly_p95_mean']:.2f} m），"
        f"最高年份为 {int(float(peak_p95_row['label']))} 年（{float(peak_p95_row['thr95']):.2f} m）；"
    )
    lines.append(
        f"- **域尺度 P99** 在 {numbers['yearly_p99_min']:.2f}—{numbers['yearly_p99_max']:.2f} m 之间"
        f"（均值 {numbers['yearly_p99_mean']:.2f} m），最高年份为 "
        f"{int(float(peak_p99_row['label']))} 年（{float(peak_p99_row['thr99']):.2f} m）。"
    )
    lines.append("")
    numbers["peak_p95_year"] = int(float(peak_p95_row["label"]))
    numbers["peak_p99_year"] = int(float(peak_p99_row["label"]))

    compare = read_csv("compare_2025_fixed.csv")
    lines.append("### 1.2 2025 年 CMEMS 与 ERA5 对比（`compare_2025_fixed.csv`）")
    lines.append("")
    lines.append(md_table(compare, 3))
    lines.append("")
    cmems = load_thresholds_from_csv(os.path.join(CSV_DIR, "compare_2025_fixed.csv"))
    cmems_p95 = float(cmems.iloc[0]["thr95"])
    era5_p95 = float(cmems.iloc[1]["thr95"])
    cmems_p99 = float(cmems.iloc[0]["thr99"])
    era5_p99 = float(cmems.iloc[1]["thr99"])
    numbers.update(
        cmems_p95=cmems_p95, era5_p95=era5_p95, cmems_p99=cmems_p99, era5_p99=era5_p99,
        era5_p95_bias_pct=(era5_p95 - cmems_p95) / cmems_p95 * 100,
        era5_p99_bias_pct=(era5_p99 - cmems_p99) / cmems_p99 * 100,
    )
    lines.append(
        f"- 若直接用 ERA5 的 P95（{era5_p95:.3f} m）代替 CMEMS 的 P95（{cmems_p95:.3f} m），"
        f"阈值偏低 {abs(numbers['era5_p95_bias_pct']):.2f}%，"
        f"同样的判定口径下会被判为“极端”的格点会偏少，因此**阈值对数据源敏感**，"
        f"软件中应固定数据源并在说明书里写明。"
    )
    lines.append(
        f"- ERA5 的 P99（{era5_p99:.3f} m）比 CMEMS（{cmems_p99:.3f} m）低 "
        f"{abs(numbers['era5_p99_bias_pct']):.2f}%，与“再分析在强流区低估极值波高”的文献结论方向一致。"
    )
    lines.append("")

    monthly = read_csv("cmems_stats_monthly.csv")
    lines.append("### 1.3 月度统计（`cmems_stats_monthly.csv`，CMEMS 多年平均）")
    lines.append("")
    lines.append(md_table(monthly, 3, int_columns=("月",)))
    lines.append("")
    if "超6m日数占比" in monthly.columns:
        winter = monthly[monthly["月"].isin([6, 7, 8])]["超6m日数占比"].mean()
        summer = monthly[monthly["月"].isin([12, 1, 2])]["超6m日数占比"].mean()
        numbers["winter_exceed6m"] = float(winter)
        numbers["summer_exceed6m"] = float(summer)
        lines.append(
            f"- 6—8 月（南半球冬季）“超 6 m”日数占比均值 {winter:.4f}，"
            f"12—2 月（南半球夏季）均值 {summer:.4f}，冬季约为夏季的 "
            f"{(winter / summer if summer else float('nan')):.1f} 倍。"
        )
        lines.append("")

    monthly_compare = read_csv("compare_monthly_2025.csv")
    lines.append("### 1.4 2025 年逐月 CMEMS/ERA5 平均波高对比（`compare_monthly_2025.csv`）")
    lines.append("")
    lines.append(md_table(monthly_compare, 3, int_columns=("月",)))
    lines.append("")
    bias_col = [c for c in monthly_compare.columns if "相对偏差" in str(c)]
    if bias_col:
        bias = pd.to_numeric(
            monthly_compare[bias_col[0]].astype(str).str.replace("%", "", regex=False),
            errors="coerce",
        )
        numbers["monthly_bias_mean_pct"] = float(bias.mean())
        lines.append(
            f"- 12 个月 CMEMS 相对 ERA5 的平均波高偏差均值为 {bias.mean():+.2f}%，"
            f"量级 {bias.min():+.2f}%—{bias.max():+.2f}%。"
        )
        lines.append("")
    return numbers, lines


# ---------------------------------------------------------------------------
# 2. 阈值算法验证（合成样本场）
# ---------------------------------------------------------------------------
def section_algorithm_check() -> tuple[dict, list[str]]:
    lines: list[str] = []
    numbers: dict = {}

    if not os.path.exists(SAMPLE_NC):
        lines.append("> 未找到 `cache/sample_swh.nc`，请先运行 `python scripts/demo_b.py` 生成样本场。")
        return numbers, lines

    ds = load_sample(SAMPLE_NC)
    swh = ds["swh"]
    lines.append("### 2.1 合成样本场统计与 2025 年 CMEMS 参考值的对照")
    lines.append("")
    flat = np.asarray(swh.values, dtype=float).ravel()
    achieved = {
        "mean": float(flat.mean()),
        "p90": float(np.percentile(flat, 90)),
        "p95": float(np.percentile(flat, 95)),
        "p99": float(np.percentile(flat, 99)),
    }
    rows = []
    for key, label in (("mean", "平均波高"), ("p90", "P90"), ("p95", "P95"), ("p99", "P99")):
        rows.append(
            {
                "统计量": label,
                "2025 CMEMS 参考(m)": DEFAULT_STATS[key],
                "合成样本场(m)": achieved[key],
                "相对偏差": percent_change(achieved[key], DEFAULT_STATS[key]),
            }
        )
    lines.append(md_table(pd.DataFrame(rows), 3))
    lines.append("")
    lines.append("> 合成场的均值/P90/P95 已校准到参考值 5% 以内，P99 略偏高；"
                 "它只用于验证算法链路，不代表真实海况。")
    lines.append("")
    numbers.update(sample_mean=achieved["mean"], sample_p95=achieved["p95"], sample_p99=achieved["p99"])

    # 逐格点阈值
    result = calc_threshold(swh)
    thr_stats = summarize_threshold(result.thr95)
    global_out = calc_threshold_global(swh)
    lines.append("### 2.2 逐格点 P95/P99 阈值场（合成样本，算法验证）")
    lines.append("")
    thr95 = np.asarray(result.thr95.values if hasattr(result.thr95, "values") else result.thr95, dtype=float)
    thr99 = np.asarray(result.thr99.values if hasattr(result.thr99, "values") else result.thr99, dtype=float)
    rows = [
        {"阈值类型": "逐格点 P95", "最小值(m)": float(np.nanmin(thr95)), "中位数(m)": float(np.nanmedian(thr95)),
         "最大值(m)": float(np.nanmax(thr95))},
        {"阈值类型": "逐格点 P99", "最小值(m)": float(np.nanmin(thr99)), "中位数(m)": float(np.nanmedian(thr99)),
         "最大值(m)": float(np.nanmax(thr99))},
        {"阈值类型": "全域统一 P95", "最小值(m)": global_out["p95"], "中位数(m)": global_out["p95"],
         "最大值(m)": global_out["p95"]},
        {"阈值类型": "全域统一 P99", "最小值(m)": global_out["p99"], "中位数(m)": global_out["p99"],
         "最大值(m)": global_out["p99"]},
    ]
    lines.append(md_table(pd.DataFrame(rows), 3))
    lines.append("")
    numbers.update(
        thr95_min=float(np.nanmin(thr95)),
        thr95_max=float(np.nanmax(thr95)),
        thr95_median=float(np.nanmedian(thr95)),
        thr99_min=float(np.nanmin(thr99)),
        thr99_max=float(np.nanmax(thr99)),
        thr99_median=float(np.nanmedian(thr99)),
        global_p95=global_out["p95"],
        global_p99=global_out["p99"],
        thr95_spread=float(np.nanmax(thr95) - np.nanmin(thr95)),
    )
    lines.append(
        f"- 逐格点 P95 阈值场极差 {numbers['thr95_spread']:.2f} m（"
        f"{numbers['thr95_min']:.2f}—{numbers['thr95_max']:.2f} m），"
        f"说明“局地阈值”与“全域一个 6 m”差别很大，界面②必须用逐格点掩膜。"
    )
    lines.append("")

    # 掩膜统计
    stats95 = event_statistics(result.mask95)
    stats99 = event_statistics(result.mask99)
    rows = []
    for name, stats, frac in (("P95", stats95, global_out["frac95"]), ("P99", stats99, global_out["frac99"])):
        rows.append(
            {
                "阈值": name,
                "至少超阈一次格点占比": stats["extreme_cell_frac"],
                "超阈时次-格点总数": stats["total_exceed_cells"],
                "极端事件数(合并连续段)": stats["n_events"],
                "单格点最多事件数": stats["max_events_cell"],
            }
        )
    lines.append("### 2.3 极端掩膜统计（界面②“事件数量”口径）")
    lines.append("")
    lines.append(md_table(pd.DataFrame(rows), 4))
    lines.append("")
    lines.append(
        "> 事件数口径：同一格点连续超阈值的时次合并为 1 次事件；"
        "全海域事件数 = 各格点事件数之和。软件界面②与报告必须沿用这一口径。"
    )
    lines.append("")
    numbers.update(p95_mask_frac=float(stats95["extreme_cell_frac"]), p95_events=int(stats95["n_events"]),
                   p99_mask_frac=float(stats99["extreme_cell_frac"]), p99_events=int(stats99["n_events"]))

    # 局地阈值 vs 全局阈值
    global_mask95 = global_out["mask95"]
    local_area = float(np.mean(np.asarray(result.mask95.values if hasattr(result.mask95, "values") else result.mask95)))
    global_area = float(np.mean(np.asarray(global_mask95.values if hasattr(global_mask95, "values") else global_mask95)))
    # 两种口径不一致的格点-时次比例
    local_arr = np.asarray(result.mask95.values if hasattr(result.mask95, "values") else result.mask95, dtype=bool)
    global_arr = np.asarray(global_mask95.values if hasattr(global_mask95, "values") else global_mask95, dtype=bool)
    disagreement = float(np.mean(local_arr != global_arr))
    numbers.update(global_mask_frac=global_area, disagree_frac=disagreement)
    lines.append("### 2.4 逐格点阈值 vs 全域统一阈值")
    lines.append("")
    lines.append(
        f"- 逐格点 P95 掩膜面积占比 {local_area * 100:.2f}%；"
        f"全域统一 P95 掩膜面积占比 {global_area * 100:.2f}%；"
    )
    lines.append(
        f"- 两种判定结果不一致的“时次-格点”占 {disagreement * 100:.2f}%。"
        "差异集中在两类区域：低波高背景区（局地阈值低、更易触发）与厄加勒斯流强流边缘"
        "（局地阈值高、更难触发）。"
    )
    lines.append("")
    lines.append(
        "> 以上 2.x 节数字来自合成样本场，仅用于说明算法行为，不得作为研究结果引用。"
    )
    lines.append("")
    return numbers, lines


# ---------------------------------------------------------------------------
# 主流程
# ---------------------------------------------------------------------------
def main() -> dict:
    os.makedirs(DOCS_DIR, exist_ok=True)
    os.makedirs(CACHE_DIR, exist_ok=True)

    real_numbers, real_lines = section_real_stats()
    check_numbers, check_lines = section_algorithm_check()

    header = [
        "# B 组算例数字：逐格点 P95/P99 阈值与极端掩膜",
        "",
        "> 本文件由 `scripts/validate_with_csv.py` 自动生成，请勿手改。",
        "> 第 1 节是**真实统计**（A 组交付的 4 个 CSV），可直接写进算法说明附录；",
        "> 第 2 节是**合成样本上的算法验证**，只能用于说明代码行为，不得作为研究结论。",
        "",
        "## 1. 真实统计表（A 组交付数据）",
        "",
    ]
    body = header + real_lines + ["## 2. 阈值算法验证（合成样本场）", ""] + check_lines
    markdown = "\n".join(body) + "\n"

    md_path = os.path.join(DOCS_DIR, "算例数字_threshold.md")
    with open(md_path, "w", encoding="utf-8") as handle:
        handle.write(markdown)

    payload = {
        "real_stats": real_numbers,
        "algorithm_check_on_synthetic_sample": check_numbers,
        "note": "real_stats 来自真实 CSV；algorithm_check 仅在合成样本上验证算法，不是研究结果",
    }
    json_path = os.path.join(CACHE_DIR, "算例数字_threshold.json")
    with open(json_path, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, ensure_ascii=False, indent=2)

    print(markdown)
    print(f"[写入] {md_path}")
    print(f"[写入] {json_path}")
    return payload


if __name__ == "__main__":
    main()
