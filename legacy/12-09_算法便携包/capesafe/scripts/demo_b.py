# -*- coding: utf-8 -*-
"""B 组端到端演示：合成样本场 → 逐格点阈值掩膜 → 风险场 → 航线剖面。

运行：
    python scripts/demo_b.py

产物（figs/）：
    fig01_swh_field.png          界面①素材：波高场 + 阈值场 + 极端区标注
    fig02_threshold_diagnostics.png  界面②素材：超阈次数、事件数、P99 掩膜、阈值分布
    fig03_risk_map.png           界面③素材：三船型风险场与四级分级
    fig04_route_profile.png      界面③④素材：航线沿程风险曲线 + 三船型对比

产物（cache/）：
    算例数字_demo.json           演示用数字，供报告/说明书引用

★ 数据说明：本脚本默认读取 cache/sample_swh.nc（**合成样本场**）。
它只用于把算法链路跑通、给界面提供占位图；所有图与数字都必须标注为
“合成样本”，不得当作研究结果写进申报书/论文/答辩材料。真实格点场到位后，
把 load_field 换成 A 组的 `core.data.load_field` 即可复用本脚本。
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

from core.risk import (  # noqa: E402
    RISK_LEVEL_NAMES,
    RISK_LEVEL_THRESHOLDS,
    risk_index,
    risk_level,
    wave_steepness,
)
from core.route import route_profile, route_summary_text  # noqa: E402
from core.sample import load_sample  # noqa: E402
from core.ships import SHIP_TYPES, encounter_period, get_ship  # noqa: E402
from core.threshold import (  # noqa: E402
    calc_threshold,
    count_events,
    event_statistics,
    exceed_count,
    summarize_threshold,
)
from plot_utils import RISK_COLORS, SWH_CMAP, savefig, setup_chinese_font  # noqa: E402

FIGS_DIR = os.path.join(ROOT, "figs")
CACHE_DIR = os.path.join(ROOT, "cache")
SAMPLE_NC = os.path.join(CACHE_DIR, "sample_swh.nc")
EVENT_TIME_HINT = "2025-07-15"   # 演示事件时刻（取最接近该日、且域平均波高最大的时次）
ROUTE_START = (17.5, -33.5)      # 好望角西侧（lon, lat）
ROUTE_END = (29.5, -41.5)        # 厄加勒斯流下游（lon, lat）
WATERMARK = "合成样本场（仅算法演示，非真实海况）"


# ---------------------------------------------------------------------------
# 准备数据
# ---------------------------------------------------------------------------
def prepare():
    ds = load_sample(SAMPLE_NC)
    swh = ds["swh"]
    times = np.asarray(ds["time"].values)
    lats = np.asarray(ds["lat"].values)
    lons = np.asarray(ds["lon"].values)

    # 选一个“冬季强过程”时刻：先锁定 2025 年 7 月附近，取域平均波高最大的时次
    hint = np.datetime64(EVENT_TIME_HINT)
    candidates = np.where(np.abs(times - hint) <= np.timedelta64(45, "D"))[0]
    domain_mean = np.asarray(swh.mean(dim=("lat", "lon")).values)
    t_idx = int(candidates[np.argmax(domain_mean[candidates])]) if candidates.size else int(np.argmax(domain_mean))

    # 航线演示另选一个“典型冬季时刻”（该窗口内域平均波高的中位数），
    # 让沿程风险曲线真正穿过分级阈值，而不是整条航线都落在同一等级
    route_window = np.where(np.abs(times - hint) <= np.timedelta64(45, "D"))[0]
    if route_window.size:
        median_level = float(np.median(domain_mean[route_window]))
        t_route = int(route_window[np.argmin(np.abs(domain_mean[route_window] - median_level))])
    else:
        t_route = t_idx

    hs_event = np.asarray(swh.isel(time=t_idx).values, dtype=float)
    tp_event = np.asarray(ds["tp"].isel(time=t_idx).values, dtype=float)
    wind_event = np.asarray(ds["wind"].isel(time=t_idx).values, dtype=float)
    return {
        "ds": ds,
        "swh": swh,
        "times": times,
        "lats": lats,
        "lons": lons,
        "t_idx": t_idx,
        "t_route_idx": t_route,
        "event_time": str(times[t_idx])[:10],
        "route_time": str(times[t_route])[:10],
        "hs_event": hs_event,
        "tp_event": tp_event,
        "wind_event": wind_event,
        "hs_route": np.asarray(swh.isel(time=t_route).values, dtype=float),
        "tp_route": np.asarray(ds["tp"].isel(time=t_route).values, dtype=float),
        "wind_route": np.asarray(ds["wind"].isel(time=t_route).values, dtype=float),
    }


# ---------------------------------------------------------------------------
# 图 1：波高场 + 阈值场 + 极端区（界面①/②素材）
# ---------------------------------------------------------------------------
def fig01_field_and_threshold(data, masks, thresholds):
    lats, lons = data["lats"], data["lons"]
    hs = data["hs_event"]
    clim = np.asarray(data["swh"].mean(dim="time").values, dtype=float)
    thr95 = thresholds["thr95"]
    mask95 = masks["mask95_event"]

    fig, axes = plt.subplots(2, 2, figsize=(14.5, 9.5), constrained_layout=True)

    panels = [
        (axes[0, 0], hs, f"{data['event_time']} 有效波高（事件时刻）", "有效波高 Hs (m)"),
        (axes[0, 1], clim, "2016—2025 多年平均有效波高", "有效波高 Hs (m)"),
        (axes[1, 0], thr95, "逐格点 P95 阈值场", "P95 阈值 (m)"),
    ]
    last = None
    for ax, field, title, cbar_label in panels:
        mesh = ax.pcolormesh(lons, lats, field, cmap=SWH_CMAP, shading="auto")
        ax.set_title(title, fontsize=12)
        ax.set_xlabel("经度 (°E)")
        ax.set_ylabel("纬度 (°N)")
        ax.set_aspect("equal")
        last = mesh
        cbar = fig.colorbar(mesh, ax=ax, shrink=0.85)
        cbar.set_label(cbar_label)

    # 右下：极端区标注（超过局地 P95 的格点用红点叠在波高场上）
    ax = axes[1, 1]
    mesh = ax.pcolormesh(lons, lats, hs, cmap=SWH_CMAP, shading="auto", alpha=0.85)
    lon2d, lat2d = np.meshgrid(lons, lats)
    ax.scatter(lon2d[mask95], lat2d[mask95], s=14, c="#e31a1c", marker="s", linewidths=0,
               label=f"Hs > 局地 P95（{int(mask95.sum())} 个格点）")
    ax.set_title("极端海况识别（界面②：超 P95 格点标红）", fontsize=12)
    ax.set_xlabel("经度 (°E)")
    ax.set_ylabel("纬度 (°N)")
    ax.set_aspect("equal")
    ax.legend(loc="lower left", fontsize=9)
    cbar = fig.colorbar(mesh, ax=ax, shrink=0.85)
    cbar.set_label("有效波高 Hs (m)")

    fig.suptitle("CapeSafe 海况监测与极端识别（数据：合成样本场）", fontsize=15)
    fig.text(0.5, -0.01, WATERMARK, ha="center", fontsize=10, color="#b2182b")
    return savefig(fig, os.path.join(FIGS_DIR, "fig01_swh_field.png"))


# ---------------------------------------------------------------------------
# 图 2：阈值诊断（界面②素材）
# ---------------------------------------------------------------------------
def fig02_threshold_diagnostics(data, masks, thresholds):
    lats, lons = data["lats"], data["lons"]
    mask95_all = masks["mask95_all"]
    mask99_all = masks["mask99_all"]
    hs = data["hs_event"]
    mask99 = masks["mask99_event"]
    thr95 = thresholds["thr95"].ravel()
    thr99 = thresholds["thr99"].ravel()

    fig, axes = plt.subplots(2, 2, figsize=(14.5, 9.5), constrained_layout=True)

    # 左上：全海域超阈面积占比的时间序列（直观看出冬季极端事件集中）
    ax = axes[0, 0]
    times = data["times"].astype("datetime64[D]")
    frac95 = mask95_all.mean(axis=(1, 2)) * 100.0
    frac99 = mask99_all.mean(axis=(1, 2)) * 100.0
    ax.plot(times, frac95, color="#1f77b4", linewidth=1.0, label="超 P95 面积占比")
    ax.plot(times, frac99, color="#d62728", linewidth=1.0, label="超 P99 面积占比")
    ax.set_ylabel("占全海域面积 (%)")
    ax.set_title("极端海况面积占比的时间演变（冬季高、夏季低）")
    ax.legend(fontsize=9, loc="upper left")
    ax.grid(alpha=0.3)

    # 右上：2025 年超阈次数空间分布（一年尺度上空间差异才显现）
    ax = axes[0, 1]
    years = data["times"].astype("datetime64[Y]").astype(int) + 1970
    in_2025 = years == 2025
    counts_2025 = mask95_all[in_2025].sum(axis=0) if in_2025.any() else masks["exceed95"]
    mesh = ax.pcolormesh(lons, lats, counts_2025, cmap="YlOrRd", shading="auto")
    ax.set_title("2025 年 P95 超阈时次数（1 年尺度）")
    fig.colorbar(mesh, ax=ax, shrink=0.85, label="超阈时次数")

    ax = axes[1, 0]
    mesh = ax.pcolormesh(lons, lats, hs, cmap="Blues", shading="auto", alpha=0.75)
    lon2d, lat2d = np.meshgrid(lons, lats)
    ax.scatter(lon2d[mask99], lat2d[mask99], s=16, c="#800026", marker="s", linewidths=0,
               label=f"Hs > 局地 P99（{int(mask99.sum())} 个格点）")
    ax.set_title("P99 极端区（更严格的阈值）")
    ax.legend(loc="lower left", fontsize=9)
    fig.colorbar(mesh, ax=ax, shrink=0.85, label="有效波高 Hs (m)")

    ax = axes[1, 1]
    ax.hist(thr95[np.isfinite(thr95)], bins=30, alpha=0.65, color="#1f77b4", label="逐格点 P95 阈值")
    ax.hist(thr99[np.isfinite(thr99)], bins=30, alpha=0.65, color="#d62728", label="逐格点 P99 阈值")
    ax.set_xlabel("阈值 (m)")
    ax.set_ylabel("格点数")
    ax.set_title("逐格点阈值分布（阈值随空间变化）")
    ax.legend()

    for ax in axes.ravel()[1:3]:
        ax.set_xlabel("经度 (°E)")
        ax.set_ylabel("纬度 (°N)")
        ax.set_aspect("equal")
    fig.suptitle("CapeSafe 极端海况识别诊断（数据：合成样本场）", fontsize=15)
    fig.text(0.5, -0.01, WATERMARK, ha="center", fontsize=10, color="#b2182b")
    return savefig(fig, os.path.join(FIGS_DIR, "fig02_threshold_diagnostics.png"))


# ---------------------------------------------------------------------------
# 图 3：风险场与船型差异（界面③④素材）
# ---------------------------------------------------------------------------
def fig03_risk_map(data, risk_maps):
    lats, lons = data["lats"], data["lons"]
    container = risk_maps["container"]
    bulk = risk_maps["bulk"]

    level = np.asarray(risk_level(container))
    cmap_levels = ListedColormap(RISK_COLORS)
    norm_levels = BoundaryNorm([-0.5, 0.5, 1.5, 2.5, 3.5], cmap_levels.N)

    fig, axes = plt.subplots(2, 2, figsize=(14.5, 10.0), constrained_layout=True)

    ax = axes[0, 0]
    mesh = ax.pcolormesh(lons, lats, container, cmap="RdYlGn_r", vmin=0, vmax=1, shading="auto")
    ax.set_title("集装箱船 风险指数（0—1 连续值）")
    fig.colorbar(mesh, ax=ax, shrink=0.85, label="风险指数 R")

    ax = axes[0, 1]
    mesh = ax.pcolormesh(lons, lats, level, cmap=cmap_levels, norm=norm_levels, shading="auto")
    ax.set_title("四级风险分级")
    cbar = fig.colorbar(mesh, ax=ax, shrink=0.85, ticks=[0, 1, 2, 3])
    cbar.ax.set_yticklabels(RISK_LEVEL_NAMES)

    ax = axes[1, 0]
    diff = container - bulk
    bound = float(np.nanmax(np.abs(diff)))
    mesh = ax.pcolormesh(lons, lats, diff, cmap="RdBu_r", vmin=-bound, vmax=bound, shading="auto")
    ax.set_title("船型差异：集装箱船 − 散货船 风险指数")
    fig.colorbar(mesh, ax=ax, shrink=0.85, label="风险指数差值")

    ax = axes[1, 1]
    keys = list(SHIP_TYPES)
    means = [float(np.nanmean(risk_maps[key])) for key in keys]
    maxima = [float(np.nanmax(risk_maps[key])) for key in keys]
    x = np.arange(len(keys))
    ax.bar(x - 0.2, means, width=0.38, label="面平均风险", color="#4c78a8")
    ax.bar(x + 0.2, maxima, width=0.38, label="面最大风险", color="#e45756")
    ax.set_xticks(x)
    ax.set_xticklabels([f"{SHIP_TYPES[k].name_cn}\n(脆弱度 {SHIP_TYPES[k].fragility:.2f})" for k in keys])
    ax.set_ylabel("风险指数 R")
    ax.set_ylim(0, 1.05)
    ax.set_title("三船型风险对比（界面④）")
    ax.legend()

    for ax in axes.ravel()[:3]:
        ax.set_xlabel("经度 (°E)")
        ax.set_ylabel("纬度 (°N)")
        ax.set_aspect("equal")
    fig.suptitle(f"CapeSafe 航线风险指数与船型对比（{data['route_time']} 典型冬季时刻，数据：合成样本场）", fontsize=15)
    fig.text(0.5, -0.01, WATERMARK, ha="center", fontsize=10, color="#b2182b")
    return savefig(fig, os.path.join(FIGS_DIR, "fig03_risk_map.png"))


# ---------------------------------------------------------------------------
# 图 4：航线沿程风险（界面③④素材）
# ---------------------------------------------------------------------------
def fig04_route_profile(data, risk_maps, profiles):
    lats, lons = data["lats"], data["lons"]
    container = risk_maps["container"]

    fig, axes = plt.subplots(1, 2, figsize=(15.0, 6.2), constrained_layout=True,
                             gridspec_kw={"width_ratios": [1.15, 1.0]})

    ax = axes[0]
    mesh = ax.pcolormesh(lons, lats, container, cmap="RdYlGn_r", vmin=0, vmax=1, shading="auto", alpha=0.75)
    fig.colorbar(mesh, ax=ax, shrink=0.85, label="风险指数 R")
    colors = {"container": "#e45756", "bulk": "#4c78a8", "tanker": "#54a24b"}
    for key, profile in profiles.items():
        ax.plot(profile["lon"], profile["lat"], color=colors[key], linewidth=2.2,
                label=f"{SHIP_TYPES[key].name_cn}（{SHIP_TYPES[key].design_speed_kn:.0f} kn）")
    ax.scatter([ROUTE_START[0]], [ROUTE_START[1]], marker="o", s=90, c="black", zorder=5, label="起点")
    ax.scatter([ROUTE_END[0]], [ROUTE_END[1]], marker="*", s=180, c="black", zorder=5, label="终点")
    ax.set_title(f"航线与风险场（{data['route_time']} 典型冬季时刻）")
    ax.set_xlabel("经度 (°E)")
    ax.set_ylabel("纬度 (°N)")
    ax.set_aspect("equal")
    ax.legend(fontsize=9, loc="lower left")

    ax = axes[1]
    for key, profile in profiles.items():
        ax.plot(profile["dist_km"], profile["risk"], color=colors[key], linewidth=2.0,
                label=f"{SHIP_TYPES[key].name_cn}")
    for level_value in RISK_LEVEL_THRESHOLDS:
        ax.axhline(level_value, color="gray", linestyle="--", linewidth=0.8, alpha=0.7)
    ax.fill_between(profiles["container"]["dist_km"],
                    RISK_LEVEL_THRESHOLDS[1], 1.0,
                    where=(profiles["container"]["level"] >= 2),
                    color="#e45756", alpha=0.15, label="集装箱船 高风险以上航段")
    ax.set_ylim(0, 1.02)
    ax.set_xlabel("沿航程距离 (km)")
    ax.set_ylabel("风险指数 R")
    ax.set_title("沿程风险曲线（虚线：0.25/0.5/0.75 分级线）")
    ax.legend(fontsize=9, loc="upper left")
    ax.grid(alpha=0.3)

    fig.suptitle(f"CapeSafe 航线风险剖面（{data['route_time']} 典型冬季时刻，数据：合成样本场）", fontsize=15)
    fig.text(0.5, -0.02, WATERMARK, ha="center", fontsize=10, color="#b2182b")
    return savefig(fig, os.path.join(FIGS_DIR, "fig04_route_profile.png"))


# ---------------------------------------------------------------------------
# 主流程
# ---------------------------------------------------------------------------
def main():
    setup_chinese_font(verbose=True)
    os.makedirs(FIGS_DIR, exist_ok=True)
    os.makedirs(CACHE_DIR, exist_ok=True)

    data = prepare()
    swh = data["swh"]
    t_idx = data["t_idx"]
    print(f"[数据] 样本场时次 {len(data['times'])}，演示事件时刻 {data['event_time']}")

    # 1) 逐格点阈值与掩膜
    result = calc_threshold(swh)
    thr95_arr = np.asarray(result.thr95.values if hasattr(result.thr95, "values") else result.thr95)
    thr99_arr = np.asarray(result.thr99.values if hasattr(result.thr99, "values") else result.thr99)
    mask95_all = np.asarray(result.mask95.values if hasattr(result.mask95, "values") else result.mask95)
    mask99_all = np.asarray(result.mask99.values if hasattr(result.mask99, "values") else result.mask99)
    statistic95 = event_statistics(result.mask95)
    statistic99 = event_statistics(result.mask99)

    masks = {
        "mask95_event": mask95_all[t_idx],
        "mask99_event": mask99_all[t_idx],
        "mask95_all": mask95_all,
        "mask99_all": mask99_all,
        "exceed95": np.asarray(exceed_count(result.mask95)),
        "events95": np.asarray(count_events(result.mask95)),
    }
    thresholds = {"thr95": thr95_arr, "thr99": thr99_arr}

    print(f"[阈值] P95 阈值场 {thr95_arr.min():.2f}—{thr95_arr.max():.2f} m；"
          f"P99 阈值场 {thr99_arr.min():.2f}—{thr99_arr.max():.2f} m")
    print(f"[掩膜] P95 事件 {statistic95['n_events']} 次（单格点最多 {statistic95['max_events_cell']} 次）；"
          f"P99 事件 {statistic99['n_events']} 次")

    # 2) 风险场（三船型）：界面③④统一用“典型冬季时刻”，与航线剖面保持同一时刻
    steep_route = np.asarray(wave_steepness(data["hs_route"], data["tp_route"]))
    risk_maps = {
        key: np.asarray(risk_index(data["hs_route"], steep_route, data["wind_route"], ship=key))
        for key in SHIP_TYPES
    }
    for key, ship in SHIP_TYPES.items():
        level = np.asarray(risk_level(risk_maps[key]))
        print(f"[风险 {data['route_time']}] {ship.name_cn}: 面平均 {np.nanmean(risk_maps[key]):.3f}，"
              f"最大 {np.nanmax(risk_maps[key]):.3f}，高风险以上面积占比 {np.mean(level >= 2) * 100:.1f}%")

    # 3) 航线剖面（起终点固定，三船型各算一遍）
    profiles = {}
    for key, ship in SHIP_TYPES.items():
        profiles[key] = route_profile(
            ROUTE_START[0], ROUTE_START[1], ROUTE_END[0], ROUTE_END[1],
            speed=ship.design_speed_kn,
            risk_field=risk_maps[key],
            lons=data["lons"], lats=data["lats"],
            ship=key,
        )
    for key in SHIP_TYPES:
        print(f"[航线] {route_summary_text(profiles[key])}")

    # 4) 遭遇周期示例
    tp_mean = float(np.nanmean(data["tp_event"]))
    encounter = {}
    for key, ship in SHIP_TYPES.items():
        te = float(np.asarray(encounter_period(tp_mean, ship.design_speed_kn * 0.5144444444, 0.0)))
        encounter[key] = te
        print(f"[遭遇周期] {ship.name_cn}: Tp={tp_mean:.1f}s，航速 {ship.design_speed_kn:.0f}kn，"
              f"顺浪 beta=0 -> Te={te:.2f}s")

    # 5) 出图
    figures = [
        fig01_field_and_threshold(data, masks, thresholds),
        fig02_threshold_diagnostics(data, masks, thresholds),
        fig03_risk_map(data, risk_maps),
        fig04_route_profile(data, risk_maps, profiles),
    ]
    for path in figures:
        print(f"[出图] {path}")

    # 6) 演示数字存档（供报告引用时核对）
    payload = {
        "data_note": "合成样本场（core/sample.py 生成），仅算法演示，非真实海况",
        "event_time": data["event_time"],
        "route_time": data["route_time"],
        "risk_time": data["route_time"],
        "grid": {"n_time": int(len(data["times"])), "n_lat": int(len(data["lats"])), "n_lon": int(len(data["lons"]))},
        "threshold": {
            "p95": summarize_threshold(thr95_arr),
            "p99": summarize_threshold(thr99_arr),
        },
        "mask": {"p95": statistic95, "p99": statistic99},
        "risk": {
            key: {
                "ship": SHIP_TYPES[key].name_cn,
                "fragility": SHIP_TYPES[key].fragility,
                "mean": float(np.nanmean(risk_maps[key])),
                "max": float(np.nanmax(risk_maps[key])),
                "area_frac_high": float(np.mean(np.asarray(risk_level(risk_maps[key])) >= 2)),
                "encounter_period_s": encounter[key],
            }
            for key in SHIP_TYPES
        },
        "route": {
            key: {
                "ship": SHIP_TYPES[key].name_cn,
                "summary": profiles[key]["summary"],
                "text": route_summary_text(profiles[key]),
            }
            for key in SHIP_TYPES
        },
        "route_endpoints": {"start_lonlat": ROUTE_START, "end_lonlat": ROUTE_END},
    }
    json_path = os.path.join(CACHE_DIR, "算例数字_demo.json")
    with open(json_path, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, ensure_ascii=False, indent=2)
    print(f"[写入] {json_path}")
    return payload


if __name__ == "__main__":
    main()
