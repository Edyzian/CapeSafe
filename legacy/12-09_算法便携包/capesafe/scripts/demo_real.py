# -*- coding: utf-8 -*-
"""真实 CMEMS 数据上的端到端演示：阈值 → 极端识别 → 风险场 → 航线剖面。

运行（先运行过 precompute_real.py 生成阈值缓存）：
    python scripts/demo_real.py

产物（figs/real/）：
    fig_real01_wave_field.png     界面①素材：冬/夏季月平均波高、P95 阈值场、峰值快照
    fig_real02_extreme_mask.png   界面②素材：P95/P99 极端区标红、超阈次数、事件数
    fig_real03_risk_map.png       界面③④素材：风险场、四级分级、船型差异、三船型柱状
    fig_real04_route_profile.png  界面③素材：航线 + 沿程风险曲线（三船型）
    fig_real05_validation.png     算法核验：与 A 组辅助场逐格点对比

产物（cache/）：
    算例数字_真实数据_demo.json   演示中引用的数字，供报告核对
"""

from __future__ import annotations

import json
import os
import sys

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "scripts"))

import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.colors import BoundaryNorm, ListedColormap  # noqa: E402

from core import api, cmems  # noqa: E402
from core.risk import RISK_LEVEL_THRESHOLDS  # noqa: E402
from core.ships import SHIP_TYPES  # noqa: E402
from plot_utils import RISK_COLORS, SWH_CMAP, savefig, setup_chinese_font  # noqa: E402

FIGS_DIR = os.path.join(ROOT, "figs", "real")
CACHE_DIR = os.path.join(ROOT, "cache")

#: 演示用年月与航线（真实数据）
WINTER = (2025, 7)
SUMMER = (2025, 2)
ROUTE_START = (17.0, -35.0)   # 开普敦西南外海（lon, lat）
ROUTE_END = (24.5, -38.5)     # 厄加勒斯流下游
SCHOOL_SHIP = "container"
TEXT_COLOR = "#7a0019"


# ---------------------------------------------------------------------------
# 图 1：真实波高场与阈值场
# ---------------------------------------------------------------------------
def fig01_wave_field(field_winter, field_summer, thresholds, extreme):
    lat, lon = field_winter["lat"], field_winter["lon"]
    fig, axes = plt.subplots(2, 2, figsize=(13.5, 10.0), constrained_layout=True)

    panels = [
        (axes[0, 0], field_winter["values"], f"{WINTER[0]} 年 {WINTER[1]} 月平均有效波高（冬季）", "Hs (m)"),
        (axes[0, 1], field_summer["values"], f"{SUMMER[0]} 年 {SUMMER[1]} 月平均有效波高（夏季）", "Hs (m)"),
        (axes[1, 0], thresholds["thr95"], "逐格点 P95 阈值场（2016—2025 全时段）", "P95 (m)"),
        (axes[1, 1], extreme["peak_field"],
         f"{extreme['peak_time']} 峰值时次有效波高", "Hs (m)"),
    ]
    for ax, values, title, label in panels:
        mesh = ax.pcolormesh(lon, lat, values, cmap=SWH_CMAP, shading="auto")
        ax.set_title(title, fontsize=11)
        ax.set_xlabel("经度 (°E)")
        ax.set_ylabel("纬度 (°N)")
        ax.set_aspect("equal")
        fig.colorbar(mesh, ax=ax, shrink=0.85, label=label)

    fig.suptitle("CapeSafe 海况监测：CMEMS WAVERYS 真实数据（2016—2025）", fontsize=15)
    return savefig(fig, os.path.join(FIGS_DIR, "fig_real01_wave_field.png"))


# ---------------------------------------------------------------------------
# 图 2：极端海况识别（界面②）
# ---------------------------------------------------------------------------
def fig02_extreme_mask(extreme95, extreme99):
    lat, lon = extreme95["lat"], extreme95["lon"]
    fig, axes = plt.subplots(2, 2, figsize=(13.5, 10.0), constrained_layout=True)
    lon2d, lat2d = np.meshgrid(lon, lat)

    ax = axes[0, 0]
    mesh = ax.pcolormesh(lon, lat, extreme95["peak_field"], cmap=SWH_CMAP, shading="auto")
    ax.scatter(lon2d[extreme95["mask_peak"]], lat2d[extreme95["mask_peak"]],
               s=12, c="#e31a1c", marker="s", linewidths=0,
               label=f"Hs > 局地 P95：{int(extreme95['mask_peak'].sum())} 格点")
    ax.set_title(f"P95 极端区（{extreme95['peak_time']}）")
    ax.legend(loc="lower left", fontsize=9)
    fig.colorbar(mesh, ax=ax, shrink=0.85, label="Hs (m)")

    ax = axes[0, 1]
    mesh = ax.pcolormesh(lon, lat, extreme99["peak_field"], cmap=SWH_CMAP, shading="auto")
    ax.scatter(lon2d[extreme99["mask_peak"]], lat2d[extreme99["mask_peak"]],
               s=12, c="#800026", marker="s", linewidths=0,
               label=f"Hs > 局地 P99：{int(extreme99['mask_peak'].sum())} 格点")
    ax.set_title(f"P99 极端区（{extreme99['peak_time']}）")
    ax.legend(loc="lower left", fontsize=9)
    fig.colorbar(mesh, ax=ax, shrink=0.85, label="Hs (m)")

    ax = axes[1, 0]
    mesh = ax.pcolormesh(lon, lat, extreme95["exceed_count"], cmap="YlOrRd", shading="auto")
    ax.set_title(f"{WINTER[0]} 年 {WINTER[1]} 月 P95 超阈次数（每月约 124 个时次）")
    fig.colorbar(mesh, ax=ax, shrink=0.85, label="超阈次数")

    ax = axes[1, 1]
    mesh = ax.pcolormesh(lon, lat, extreme95["events"], cmap="YlOrRd", shading="auto")
    ax.set_title("P95 极端事件数（连续超阈合并为一次）")
    fig.colorbar(mesh, ax=ax, shrink=0.85, label="事件数")

    for ax in axes.ravel():
        ax.set_xlabel("经度 (°E)")
        ax.set_ylabel("纬度 (°N)")
        ax.set_aspect("equal")
    fig.suptitle("CapeSafe 极端海况识别：真实的逐格点局地阈值", fontsize=15)
    return savefig(fig, os.path.join(FIGS_DIR, "fig_real02_extreme_mask.png"))


# ---------------------------------------------------------------------------
# 图 3：风险场与船型差异（界面③④）
# ---------------------------------------------------------------------------
def fig03_risk_map(risk_maps):
    container = risk_maps["container"]
    bulk = risk_maps["bulk"]
    lat, lon = container["lat"], container["lon"]
    level_names = container["level_names"]
    level = container["level"]

    fig, axes = plt.subplots(2, 2, figsize=(13.5, 10.0), constrained_layout=True)

    ax = axes[0, 0]
    mesh = ax.pcolormesh(lon, lat, container["values"], cmap="RdYlGn_r", vmin=0, vmax=1, shading="auto")
    ax.set_title(f"集装箱船风险指数（{WINTER[0]}-{WINTER[1]:02d} 月平均情景）")
    fig.colorbar(mesh, ax=ax, shrink=0.85, label="风险指数 R")

    ax = axes[0, 1]
    cmap_levels = ListedColormap(RISK_COLORS)
    norm_levels = BoundaryNorm([-0.5, 0.5, 1.5, 2.5, 3.5], cmap_levels.N)
    mesh = ax.pcolormesh(lon, lat, level, cmap=cmap_levels, norm=norm_levels, shading="auto")
    ax.set_title("四级风险分级")
    cbar = fig.colorbar(mesh, ax=ax, shrink=0.85, ticks=[0, 1, 2, 3])
    cbar.ax.set_yticklabels(level_names)

    ax = axes[1, 0]
    diff = container["values"] - bulk["values"]
    bound = float(np.nanmax(np.abs(diff)))
    mesh = ax.pcolormesh(lon, lat, diff, cmap="RdBu_r", vmin=-bound, vmax=bound, shading="auto")
    ax.set_title("船型差异：集装箱船 − 散货船 风险指数")
    fig.colorbar(mesh, ax=ax, shrink=0.85, label="风险指数差值")

    ax = axes[1, 1]
    keys = list(SHIP_TYPES)
    means = [risk_maps[key]["stats"]["mean_risk"] for key in keys]
    maxima = [risk_maps[key]["stats"]["max_risk"] for key in keys]
    high_frac = [risk_maps[key]["stats"]["level_area_frac_pct"][2] + risk_maps[key]["stats"]["level_area_frac_pct"][3]
                 for key in keys]
    x = np.arange(len(keys))
    ax.bar(x - 0.22, means, width=0.4, label="面平均风险", color="#4c78a8")
    ax.bar(x + 0.22, maxima, width=0.4, label="面最大风险", color="#e45756")
    for index, value in enumerate(high_frac):
        height = max(means[index], maxima[index]) + 0.02
        ax.text(index, height, f"高风险以上面积\n{value:.1f}%", ha="center", va="bottom", fontsize=8)
    ax.set_xticks(x)
    ax.set_xticklabels([f"{SHIP_TYPES[k].name_cn}\n(脆弱度 {SHIP_TYPES[k].fragility:.2f})" for k in keys])
    ax.set_ylabel("风险指数 R")
    ax.set_ylim(0, 1.22)
    ax.set_xlim(-0.6, len(keys) - 0.4)
    ax.set_title("三船型风险对比（界面④）")
    ax.legend(loc="lower right", fontsize=8)

    for ax in axes.ravel()[:3]:
        ax.set_xlabel("经度 (°E)")
        ax.set_ylabel("纬度 (°N)")
        ax.set_aspect("equal")
    fig.suptitle("CapeSafe 航线风险指数与船型对比（真实数据，无风场：hs+波陡重归一化）", fontsize=14)
    return savefig(fig, os.path.join(FIGS_DIR, "fig_real03_risk_map.png"))


# ---------------------------------------------------------------------------
# 图 4：航线沿程风险（界面③）
# ---------------------------------------------------------------------------
def fig04_route_profile(risk_maps, profiles):
    container = risk_maps["container"]
    lat, lon = container["lat"], container["lon"]
    colors = {"container": "#e45756", "bulk": "#4c78a8", "tanker": "#54a24b"}

    fig, axes = plt.subplots(1, 2, figsize=(15.0, 6.2), constrained_layout=True,
                             gridspec_kw={"width_ratios": [1.15, 1.0]})

    ax = axes[0]
    mesh = ax.pcolormesh(lon, lat, container["values"], cmap="RdYlGn_r", vmin=0, vmax=1,
                         shading="auto", alpha=0.75)
    fig.colorbar(mesh, ax=ax, shrink=0.85, label="风险指数 R")
    for key, profile in profiles.items():
        ax.plot(profile["lon"], profile["lat"], color=colors[key], linewidth=2.2,
                label=f"{SHIP_TYPES[key].name_cn}（{SHIP_TYPES[key].design_speed_kn:.0f} kn）")
    ax.scatter([ROUTE_START[0]], [ROUTE_START[1]], marker="o", s=90, c="black", zorder=5, label="起点")
    ax.scatter([ROUTE_END[0]], [ROUTE_END[1]], marker="*", s=180, c="black", zorder=5, label="终点")
    ax.set_title(f"航线与风险场（{WINTER[0]}-{WINTER[1]:02d} 平均情景）")
    ax.set_xlabel("经度 (°E)")
    ax.set_ylabel("纬度 (°N)")
    ax.set_aspect("equal")
    ax.legend(fontsize=9, loc="lower left")

    ax = axes[1]
    for key, profile in profiles.items():
        ax.plot(profile["dist_km"], profile["risk"], color=colors[key], linewidth=2.0,
                label=SHIP_TYPES[key].name_cn)
    for threshold in RISK_LEVEL_THRESHOLDS:
        ax.axhline(threshold, color="gray", linestyle="--", linewidth=0.8, alpha=0.7)
    container_profile = profiles["container"]
    ax.fill_between(container_profile["dist_km"],
                    RISK_LEVEL_THRESHOLDS[1], 1.0,
                    where=(container_profile["level"] >= 2),
                    color="#e45756", alpha=0.15, label="集装箱船 高风险以上航段")
    ax.set_ylim(0, 1.02)
    ax.set_xlabel("沿航程距离 (km)")
    ax.set_ylabel("风险指数 R")
    ax.set_title("沿程风险曲线（虚线：0.25/0.5/0.75 分级线）")
    ax.legend(fontsize=9, loc="upper left")
    ax.grid(alpha=0.3)

    fig.suptitle("CapeSafe 航线风险剖面（真实数据）", fontsize=15)
    return savefig(fig, os.path.join(FIGS_DIR, "fig_real04_route_profile.png"))


# ---------------------------------------------------------------------------
# 图 5：与 A 组辅助场的独立核验
# ---------------------------------------------------------------------------
def fig05_validation(thresholds):
    aux = cmems.aux_stats()
    ocean = cmems.ocean_mask()
    if "hs_p95" not in aux or "hs_p99" not in aux:
        print("[核验] 缺少 A 组辅助场，跳过 fig_real05")
        return None
    ours95 = thresholds["thr95"][ocean]
    ours99 = thresholds["thr99"][ocean]
    ref95 = np.asarray(aux["hs_p95"])[ocean]
    ref99 = np.asarray(aux["hs_p99"])[ocean]

    fig, axes = plt.subplots(1, 3, figsize=(16.0, 5.2), constrained_layout=True)

    for ax, ours, ref, label, color in (
        (axes[0], ours95, ref95, "P95", "#1f77b4"),
        (axes[1], ours99, ref99, "P99", "#d62728"),
    ):
        ax.scatter(ref, ours, s=8, alpha=0.5, color=color, linewidths=0)
        low = float(min(np.nanmin(ref), np.nanmin(ours)))
        high = float(max(np.nanmax(ref), np.nanmax(ours)))
        ax.plot([low, high], [low, high], "k--", linewidth=1, label="1:1 线")
        ax.set_xlabel(f"A 组辅助场 hs_p{label[1:]} (m)")
        ax.set_ylabel(f"B 组独立计算 P{label[1:]} (m)")
        diff = ours - ref
        ax.set_title(f"{label}：相关 {np.corrcoef(ours, ref)[0, 1]:.6f}，"
                     f"最大绝对差 {np.max(np.abs(diff)):.3f} m")
        ax.legend(fontsize=9)
        ax.grid(alpha=0.3)

    ax = axes[2]
    diff = ours95 - ref95
    ax.hist(diff[np.isfinite(diff)], bins=40, color="#1f77b4", alpha=0.75)
    ax.set_xlabel("P95 差值（B 组 − A 组辅助场，m）")
    ax.set_ylabel("海面格点数")
    ax.set_title("逐格点差值分布")
    ax.grid(alpha=0.3)

    fig.suptitle("Python 独立计算 vs A 组预计算辅助场（逐格点核验）", fontsize=15)
    return savefig(fig, os.path.join(FIGS_DIR, "fig_real05_validation.png"))


# ---------------------------------------------------------------------------
# 主流程
# ---------------------------------------------------------------------------
def main() -> dict:
    setup_chinese_font(verbose=True)
    os.makedirs(FIGS_DIR, exist_ok=True)

    status = api.data_status()
    if not status["data_available"]:
        print("[错误] 未找到数据包：", status["error"])
        return {}
    if not status["threshold_cache_available"]:
        print("[错误] 缺少阈值缓存，请先运行：python scripts/precompute_real.py")
        return {}

    print(f"[数据] {status['data_root']}")

    # 界面①：冬、夏季月平均场与阈值场
    field_winter = api.month_field(*WINTER)
    field_summer = api.month_field(*SUMMER)
    thresholds = api.threshold_fields()
    extreme95 = api.month_extreme(*WINTER, q=95)
    extreme99 = api.month_extreme(*WINTER, q=99)
    print(f"[界面②] {WINTER} P95 事件 {extreme95['n_events']} 次，"
          f"峰值时次极端格点 {extreme95['n_extreme_cells']} 个（{extreme95['extreme_frac']:.1%}）；"
          f"P99 极端格点 {extreme99['n_extreme_cells']} 个（{extreme99['extreme_frac']:.1%}）")

    # 界面③④：三船型风险场与航线
    risk_maps = {key: api.risk_map(*WINTER, ship=key, stat="mean") for key in SHIP_TYPES}
    for key, risk in risk_maps.items():
        stats = risk["stats"]
        print(f"[界面③] {SHIP_TYPES[key].name_cn}: 面平均风险 {stats['mean_risk']:.3f}，"
              f"面最大 {stats['max_risk']:.3f}，高风险以上面积 {stats['level_area_frac_pct'][2] + stats['level_area_frac_pct'][3]:.1f}%")

    profiles = {
        key: api.route_risk(*ROUTE_START, *ROUTE_END, speed_kn=None, year=WINTER[0],
                            month=WINTER[1], ship=key, stat="mean")
        for key in SHIP_TYPES
    }
    for key, profile in profiles.items():
        print(f"[航线] {profile['text']}")
    comparison = api.compare_ships(*WINTER, *ROUTE_START, *ROUTE_END)
    encounter = api.encounter_table(*WINTER)

    figures = [
        fig01_wave_field(field_winter, field_summer, thresholds, extreme95),
        fig02_extreme_mask(extreme95, extreme99),
        fig03_risk_map(risk_maps),
        fig04_route_profile(risk_maps, profiles),
        fig05_validation(thresholds),
    ]
    for path in figures:
        if path:
            print(f"[出图] {path}")

    payload = {
        "data_note": "CMEMS WAVERYS 真实数据（2016—2025），非观测真值；无风场，风险按 hs+波陡重归一化",
        "winter_month": list(WINTER),
        "summer_month": list(SUMMER),
        "threshold_summary": {
            "p95_range_m": [float(np.nanmin(thresholds["thr95"])), float(np.nanmax(thresholds["thr95"]))],
            "p99_range_m": [float(np.nanmin(thresholds["thr99"])), float(np.nanmax(thresholds["thr99"]))],
            "meta": thresholds["meta"],
        },
        "extreme": {
            "q95": {
                "peak_time": extreme95["peak_time"],
                "n_events": extreme95["n_events"],
                "n_extreme_cells": extreme95["n_extreme_cells"],
                "extreme_frac": extreme95["extreme_frac"],
                "n_extreme_cells_month": extreme95["n_extreme_cells_month"],
                "top_cells": extreme95["top_cells"][:5],
            },
            "q99": {
                "peak_time": extreme99["peak_time"],
                "n_events": extreme99["n_events"],
                "n_extreme_cells": extreme99["n_extreme_cells"],
                "extreme_frac": extreme99["extreme_frac"],
            },
        },
        "risk": {
            key: {
                "ship": SHIP_TYPES[key].name_cn,
                "stats": risk_maps[key]["stats"],
                "note": risk_maps[key]["note"],
            }
            for key in SHIP_TYPES
        },
        "route": {
            "start": list(ROUTE_START),
            "end": list(ROUTE_END),
            "profiles": {key: profiles[key]["summary"] for key in SHIP_TYPES},
            "texts": {key: profiles[key]["text"] for key in SHIP_TYPES},
        },
        "comparison_rows": comparison["rows"],
        "encounter": encounter,
    }
    json_path = os.path.join(CACHE_DIR, "算例数字_真实数据_demo.json")
    with open(json_path, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, ensure_ascii=False, indent=2, default=str)
    print(f"[写入] {json_path}")
    return payload


if __name__ == "__main__":
    main()
