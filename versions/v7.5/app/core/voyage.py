# -*- coding: utf-8 -*-
"""航次规划与航向航速优化（纯计算内核，不依赖 Streamlit）。

v7.0 新增：
* 把航线逐段拼接、Catmull-Rom 平滑与最近格点采样抽成公共函数；
* 依据 ``core.ships`` 的遭遇周期公式，叠加“遭遇修正系数”：
  横浪（|sin β| 大）与接近典型横摇周期时风险放大——这是**工程近似**，
  未用实船数据校准，界面会明确标注；
* 在候选航速 × 航线横向偏移的网格上做最小化多目标搜索：
  J = w_risk·风险 + w_time·航时 + w_fuel·燃油指数 + w_dev·偏离。
"""

from __future__ import annotations

from functools import lru_cache
from typing import Any

import numpy as np

from core import api, cmems
from core.ships import TP_FROM_TM02_FACTOR, encounter_period_from_tm02, get_ship

#: 遭遇修正参数（工程近似，未做实船标定）
BEAM_PENALTY = 0.12          # 横浪（|sinβ|）额外风险系数上限
RESONANCE_PENALTY = 0.06     # 接近典型横摇周期时的额外风险系数上限
ROLL_REFERENCE_PERIOD = 12.0  # 典型横摇周期参考值 (s)
RESONANCE_SIGMA = 4.0        # 共振窗宽度 (s)

#: 候选航线允许的研究区范围
LON_BOUNDS = (15.15, 24.85)
LAT_BOUNDS = (-41.85, -30.15)


# ---------------------------------------------------------------------------
# 航线剖面拼接 / 平滑（与页面 ③ 共用）
# ---------------------------------------------------------------------------
def merge_profiles(profiles: list[dict], speed_kn: float) -> dict:
    """把多段航线拼成一条：节点拼接、里程累计、摘要重新汇总。"""
    if len(profiles) == 1:
        return profiles[0]

    lons, lats, dists, risks, levels = [], [], [], [], []
    offset = 0.0
    for index, profile in enumerate(profiles):
        keep = slice(None) if index == 0 else slice(1, None)
        lons.append(np.asarray(profile["lon"], dtype=float)[keep])
        lats.append(np.asarray(profile["lat"], dtype=float)[keep])
        dists.append(np.asarray(profile["dist_km"], dtype=float)[keep] + offset)
        risks.append(np.asarray(profile["risk"], dtype=float)[keep])
        levels.append(np.asarray(profile["level"], dtype=int)[keep])
        offset += float(profile["summary"]["total_km"])

    dist_array = np.concatenate(dists)
    risk_array = np.concatenate(risks)
    level_array = np.concatenate(levels)
    finite = np.isfinite(risk_array)
    total_km = float(dist_array[-1]) if dist_array.size else 0.0
    speed_kmh = float(speed_kn) * 1.852
    if dist_array.size >= 2:
        segment_km = np.diff(dist_array)
        danger_mask = (level_array[1:] >= 2) | (level_array[:-1] >= 2)
        danger_km = float(segment_km[danger_mask].sum())
    else:
        danger_km = 0.0
    max_risk = float(risk_array[finite].max()) if finite.any() else None

    summary = dict(profiles[0]["summary"])
    summary.update(
        {
            "total_km": total_km,
            "total_hours": total_km / speed_kmh if speed_kmh > 0 else 0.0,
            "max_risk": max_risk,
            "danger_km": danger_km,
            "danger_hours": danger_km / speed_kmh if speed_kmh > 0 else 0.0,
        }
    )
    merged = dict(profiles[0])
    merged.update(
        {
            "lon": np.concatenate(lons),
            "lat": np.concatenate(lats),
            "dist_km": dist_array,
            "risk": risk_array,
            "level": level_array,
            "time_h": dist_array / speed_kmh if speed_kmh > 0 else np.zeros_like(dist_array),
            "summary": summary,
            "text": (
                f"航线共 {len(profiles)} 段、全长 {total_km:.1f} km，"
                f"预计 {total_km / speed_kmh:.1f} h；"
                + (
                    f"沿程最大风险 {max_risk:.2f}，危险航段合计 {danger_km:.1f} km。"
                    if max_risk is not None
                    else "该航线不在有效海域内，无法给出沿程风险。"
                )
            ),
        }
    )
    return merged


def catmull_rom(values: np.ndarray, t: np.ndarray) -> np.ndarray:
    """一维 Catmull-Rom 样条插值（首尾自然延拓）。"""
    n = len(values)
    result = np.empty(len(t), dtype=float)
    for index, position in enumerate(t):
        k = min(max(int(np.floor(position)), 0), n - 2)
        local = position - k
        p0 = values[max(k - 1, 0)]
        p1 = values[k]
        p2 = values[min(k + 1, n - 1)]
        p3 = values[min(k + 2, n - 1)]
        result[index] = 0.5 * (
            2.0 * p1
            + (-p0 + p2) * local
            + (2.0 * p0 - 5.0 * p1 + 4.0 * p2 - p3) * local**2
            + (-p0 + 3.0 * p1 - 3.0 * p2 + p3) * local**3
        )
    return result


def nearest_sample(
    lon: np.ndarray,
    lat: np.ndarray,
    grid_lon: np.ndarray,
    grid_lat: np.ndarray,
    values: np.ndarray,
    *,
    margin: float = 0.1,
) -> np.ndarray:
    """按最近格点采样二维场；越界或陆地返回 NaN（不填零）。"""
    gx = np.asarray(grid_lon, dtype=float)
    gy = np.asarray(grid_lat, dtype=float)
    grid = np.asarray(values, dtype=float)
    lon = np.asarray(lon, dtype=float)
    lat = np.asarray(lat, dtype=float)
    ix = np.abs(gx[None, :] - lon[:, None]).argmin(axis=1)
    iy = np.abs(gy[None, :] - lat[:, None]).argmin(axis=1)
    sampled = grid[iy, ix].astype(float)
    outside = (
        (lon < gx.min() - margin)
        | (lon > gx.max() + margin)
        | (lat < gy.min() - margin)
        | (lat > gy.max() + margin)
    )
    sampled[outside] = np.nan
    return sampled


def smooth_profile(profile: dict, risk: dict, speed_kn: float, samples: int = 320) -> dict:
    """用 Catmull-Rom 样条把航线加密成平滑曲线，并重新计算里程/风险/等级。"""
    lon_path = np.asarray(profile["lon"], dtype=float)
    lat_path = np.asarray(profile["lat"], dtype=float)
    if lon_path.size < 3:
        return profile

    t = np.linspace(0.0, lon_path.size - 1.0, samples)
    smooth_lon = catmull_rom(lon_path, t)
    smooth_lat = catmull_rom(lat_path, t)

    radius = 6371.0088
    phi1 = np.radians(smooth_lat[:-1])
    phi2 = np.radians(smooth_lat[1:])
    dphi = phi2 - phi1
    dlam = np.radians(smooth_lon[1:] - smooth_lon[:-1])
    a = np.sin(dphi / 2.0) ** 2 + np.cos(phi1) * np.cos(phi2) * np.sin(dlam / 2.0) ** 2
    seg_km = 2.0 * radius * np.arcsin(np.sqrt(np.clip(a, 0.0, 1.0)))
    dist = np.concatenate([[0.0], np.cumsum(seg_km)])

    sampled = nearest_sample(smooth_lon, smooth_lat, risk["lon"], risk["lat"], risk["values"])
    level = np.full(sampled.shape, -1, dtype=int)
    finite = np.isfinite(sampled)
    level[finite] = np.digitize(sampled[finite], (0.25, 0.5, 0.75))

    speed_kmh = float(speed_kn) * 1.852
    total_km = float(dist[-1])
    danger_mask = (level[1:] >= 2) | (level[:-1] >= 2)
    danger_km = float(np.diff(dist)[danger_mask].sum()) if dist.size > 1 else 0.0
    max_risk = float(sampled[finite].max()) if finite.any() else None

    summary = dict(profile["summary"])
    summary.update(
        {
            "total_km": total_km,
            "total_hours": total_km / speed_kmh if speed_kmh > 0 else 0.0,
            "max_risk": max_risk,
            "danger_km": danger_km,
            "danger_hours": danger_km / speed_kmh if speed_kmh > 0 else 0.0,
        }
    )
    smoothed = dict(profile)
    smoothed.update(
        {
            "lon": smooth_lon,
            "lat": smooth_lat,
            "dist_km": dist,
            "risk": sampled,
            "level": level,
            "time_h": dist / speed_kmh if speed_kmh > 0 else np.zeros_like(dist),
            "summary": summary,
            "text": (
                f"航线全长 {total_km:.1f} km，预计 {total_km / speed_kmh:.1f} h；"
                + (
                    f"沿程最大风险 {max_risk:.2f}，危险航段合计 {danger_km:.1f} km。"
                    if max_risk is not None
                    else "该航线不在有效海域内，无法给出沿程风险。"
                )
            ),
        }
    )
    return smoothed


# ---------------------------------------------------------------------------
# 月平均环境场
# ---------------------------------------------------------------------------
@lru_cache(maxsize=6)
def month_environment(year: int, month: int) -> dict[str, Any]:
    """读取月平均 Hs / Tm02 / 主波向场（优先磁盘缓存），附网格坐标。"""
    hs, _ = cmems.monthly_mean(year, month, var="swh")
    tm02, _ = cmems.monthly_mean(year, month, var="mwp")
    mwd, _ = cmems.monthly_mean(year, month, var="mwd")
    grid = cmems.grid()
    return {
        "lat": np.asarray(grid["lat"], dtype=float),
        "lon": np.asarray(grid["lon"], dtype=float),
        "hs": np.asarray(hs, dtype=float),
        "tm02": np.asarray(tm02, dtype=float),
        "mwd": np.asarray(mwd, dtype=float),
    }


def sample_environment(env: dict[str, Any], lat: np.ndarray, lon: np.ndarray) -> dict[str, np.ndarray]:
    """在给定节点上取 Hs / Tm02 / 主波向（最近格点，越界 NaN）。"""
    return {
        "hs": nearest_sample(lon, lat, env["lon"], env["lat"], env["hs"]),
        "tm02": nearest_sample(lon, lat, env["lon"], env["lat"], env["tm02"]),
        "mwd": nearest_sample(lon, lat, env["lon"], env["lat"], env["mwd"]),
    }


# ---------------------------------------------------------------------------
# 航向 / 遭遇计算
# ---------------------------------------------------------------------------
def _node_bearings(lon: np.ndarray, lat: np.ndarray) -> np.ndarray:
    """沿航线逐节点的航向（°），用相邻线段方位的矢量平均。"""
    lon = np.asarray(lon, dtype=float)
    lat = np.asarray(lat, dtype=float)
    if lon.size < 2:
        return np.zeros_like(lon)
    lat1 = np.radians(lat[:-1])
    lat2 = np.radians(lat[1:])
    dlon = np.radians(lon[1:] - lon[:-1])
    y = np.sin(dlon) * np.cos(lat2)
    x = np.cos(lat1) * np.sin(lat2) - np.sin(lat1) * np.cos(lat2) * np.cos(dlon)
    segment = np.degrees(np.arctan2(y, x)) % 360.0
    # 线段方位 → 节点方位（矢量平均，避免 359°/0° 跳变）
    rad = np.radians(segment)
    vec = np.exp(1j * rad)
    nodes = np.empty(lon.size, dtype=complex)
    nodes[0] = vec[0]
    nodes[-1] = vec[-1]
    if lon.size > 2:
        nodes[1:-1] = (vec[:-1] + vec[1:]) / 2.0
    return np.degrees(np.angle(nodes)) % 360.0


def _angle_diff_deg(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    return (np.asarray(a) - np.asarray(b) + 180.0) % 360.0 - 180.0


def encounter_meta(
    tm02: np.ndarray,
    mwd_deg: np.ndarray,
    heading_deg: np.ndarray,
    speed_kn: float,
    *,
    roll_period: float = ROLL_REFERENCE_PERIOD,
    beam_weight: float = BEAM_PENALTY,
    resonance_weight: float = RESONANCE_PENALTY,
    resonance_sigma: float = RESONANCE_SIGMA,
) -> dict[str, np.ndarray]:
    """逐节点遭遇修正：相对波向 β、遭遇周期 Te、修正系数。

    mwd 是来向（°），传播方向 = mwd + 180°；β = 传播方向 − 航向。
    修正系数 = 1 + beam_weight·|sinβ| + resonance_weight·exp(-((Te-12)/4)²)。
    缺失或计算失败的节点系数取 1（不加成）。
    """
    tm02 = np.asarray(tm02, dtype=float)
    mwd = np.asarray(mwd_deg, dtype=float)
    heading = np.asarray(heading_deg, dtype=float)
    propagation = (mwd + 180.0) % 360.0
    beta_deg = _angle_diff_deg(propagation, heading)
    beta = np.radians(beta_deg)
    beam = np.abs(np.abs(np.sin(beta)))
    safe_tm02 = np.where(np.isfinite(tm02) & (tm02 > 0), tm02, np.nan)
    te = encounter_period_from_tm02(
        safe_tm02, float(speed_kn) * 0.5144444444, beta, factor=TP_FROM_TM02_FACTOR
    )
    te = np.asarray(te, dtype=float)
    with np.errstate(invalid="ignore", over="ignore"):
        resonance = np.exp(-0.5 * ((te - roll_period) / resonance_sigma) ** 2)
    resonance = np.where(np.isfinite(resonance), resonance, 0.0)
    beam_clean = np.where(np.isfinite(beam), beam, 0.0)
    enc_factor = 1.0 + beam_weight * beam_clean + resonance_weight * resonance
    enc_factor = np.where(np.isfinite(tm02) & np.isfinite(mwd), enc_factor, 1.0)
    return {
        "beta_deg": beta_deg,
        "te_s": te,
        "beam": beam_clean,
        "resonance": resonance,
        "enc_factor": enc_factor,
    }


def encounter_headings(
    tm02: float,
    mwd_deg: float,
    speed_kn: float,
    headings_deg: np.ndarray | None = None,
) -> dict[str, np.ndarray]:
    """给定海况，计算 0—360° 各航向的遭遇修正系数（用于方位玫瑰图）。"""
    headings = (
        np.arange(0.0, 360.0, 10.0)
        if headings_deg is None
        else np.asarray(headings_deg, dtype=float)
    )
    tm02_arr = np.full_like(headings, float(tm02), dtype=float)
    mwd_arr = np.full_like(headings, float(mwd_deg), dtype=float)
    meta = encounter_meta(tm02_arr, mwd_arr, headings, speed_kn)
    extra = meta["enc_factor"] - 1.0
    return {
        "headings": headings,
        "extra": extra,
        "te_s": meta["te_s"],
        "beta_deg": meta["beta_deg"],
    }


def lateral_waypoint(
    lon1: float, lat1: float, lon2: float, lat2: float, offset_deg: float
) -> tuple[float, float] | None:
    """把起终点连线中点沿垂直方向平移 offset_deg（纬度度数），返回途径点。

    角度以“度”计，经度方向按研究区中纬度做了 cos 缩放；越出研究区返回 None。
    """
    if abs(float(offset_deg)) < 1e-9:
        return None
    mid_lon = (float(lon1) + float(lon2)) / 2.0
    mid_lat = (float(lat1) + float(lat2)) / 2.0
    coslat = max(float(np.cos(np.radians(mid_lat))), 0.2)
    dx = (float(lon2) - float(lon1)) * coslat
    dy = float(lat2) - float(lat1)
    norm = float(np.hypot(dx, dy))
    if norm < 1e-9:
        return None
    # 垂直于起终点连线：(-dy, dx)/norm
    wp_lat = mid_lat + float(offset_deg) * (dx / norm)
    wp_lon = mid_lon + float(offset_deg) * (-dy / norm) / coslat
    if not (LON_BOUNDS[0] <= wp_lon <= LON_BOUNDS[1]):
        return None
    if not (LAT_BOUNDS[0] <= wp_lat <= LAT_BOUNDS[1]):
        return None
    return float(wp_lon), float(wp_lat)


def build_route_profile(
    lon1: float,
    lat1: float,
    lon2: float,
    lat2: float,
    offset_deg: float,
    year: int,
    month: int,
    ship: str,
    speed_kn: float,
    stat: str,
    *,
    smooth_samples: int = 320,
) -> tuple[dict, dict]:
    """按横向偏移构造候选航线剖面（0 偏移即直达大圆航线）。"""
    risk = api.risk_map(year, month, ship=ship, stat=stat)
    waypoint = lateral_waypoint(lon1, lat1, lon2, lat2, offset_deg)
    if waypoint is None:
        profile = api.route_risk(
            lon1, lat1, lon2, lat2,
            speed_kn=speed_kn, year=year, month=month, ship=ship,
            n_nodes=100, stat=stat,
        )
    else:
        wp_lon, wp_lat = waypoint
        profiles = [
            api.route_risk(
                lon1, lat1, wp_lon, wp_lat,
                speed_kn=speed_kn, year=year, month=month, ship=ship,
                n_nodes=100, stat=stat,
            ),
            api.route_risk(
                wp_lon, wp_lat, lon2, lat2,
                speed_kn=speed_kn, year=year, month=month, ship=ship,
                n_nodes=100, stat=stat,
            ),
        ]
        profile = merge_profiles(profiles, speed_kn)
    profile = smooth_profile(profile, risk, speed_kn, samples=smooth_samples)
    return profile, risk


# ---------------------------------------------------------------------------
# 候选方案评估
# ---------------------------------------------------------------------------
def _encounter_along_profile(
    profile: dict, env: dict[str, Any], speed_kn: float
) -> dict[str, Any]:
    """沿平滑航线计算遭遇修正后的风险与统计量。"""
    lon = np.asarray(profile["lon"], dtype=float)
    lat = np.asarray(profile["lat"], dtype=float)
    dist = np.asarray(profile["dist_km"], dtype=float)
    risk_nodes = np.asarray(profile["risk"], dtype=float)
    heading = _node_bearings(lon, lat)
    sampled = sample_environment(env, lat, lon)
    meta = encounter_meta(sampled["tm02"], sampled["mwd"], heading, speed_kn)
    enc_factor = meta["enc_factor"]
    base_valid = np.isfinite(risk_nodes)
    risk_eff = np.clip(risk_nodes * enc_factor, 0.0, 1.0)
    risk_eff = np.where(base_valid, risk_eff, np.nan)
    level_eff = np.full(risk_eff.shape, -1, dtype=int)
    finite_eff = np.isfinite(risk_eff)
    level_eff[finite_eff] = np.digitize(risk_eff[finite_eff], (0.25, 0.5, 0.75))
    if dist.size >= 2:
        danger_mask = (level_eff[1:] >= 2) | (level_eff[:-1] >= 2)
        danger_km = float(np.diff(dist)[danger_mask].sum())
    else:
        danger_km = 0.0
    max_risk = float(np.nanmax(risk_eff)) if finite_eff.any() else float("nan")
    mean_risk = float(np.nanmean(risk_eff)) if finite_eff.any() else float("nan")
    max_raw = float(np.nanmax(risk_nodes)) if base_valid.any() else float("nan")
    mean_raw = float(np.nanmean(risk_nodes)) if base_valid.any() else float("nan")
    te_finite = meta["te_s"][np.isfinite(meta["te_s"])]
    mean_te = float(np.mean(te_finite)) if te_finite.size else float("nan")
    return {
        "risk": risk_eff,
        "level": level_eff,
        "danger_km": danger_km,
        "max_risk": max_risk,
        "mean_risk": mean_risk,
        "max_risk_raw": max_raw,
        "mean_risk_raw": mean_raw,
        "mean_te": mean_te,
        "enc_factor": enc_factor,
        "heading_deg": heading,
        "sampled": sampled,
        "beta_deg": meta["beta_deg"],
        "te_s": meta["te_s"],
        "beam": meta["beam"],
        "resonance": meta["resonance"],
    }


def _fuel_index(speed_kn: float, hours: float) -> float:
    """相对燃油指数：∝ V³·h（以 10 kn 为参考，仅用于比较，不是实船油耗）。"""
    return float((float(speed_kn) / 10.0) ** 3 * float(hours))


def _candidate_row(
    profile: dict,
    env: dict[str, Any],
    offset: float,
    speed_kn: float,
) -> dict[str, Any]:
    enc = _encounter_along_profile(profile, env, speed_kn)
    summary = profile["summary"]
    total_km = float(summary["total_km"])
    hours = float(summary["total_hours"])
    lon = np.asarray(profile["lon"], dtype=float)
    lat = np.asarray(profile["lat"], dtype=float)
    heading = enc["heading_deg"]
    # 航向/坐标（用于页面展示与重绘）
    mean_heading = float(np.degrees(np.angle(np.mean(np.exp(1j * np.radians(heading)))))) % 360.0
    return {
        "offset_deg": float(offset),
        "speed_kn": float(speed_kn),
        "total_km": total_km,
        "hours": hours,
        "fuel_index": _fuel_index(speed_kn, hours),
        "max_risk": enc["max_risk"],
        "mean_risk": enc["mean_risk"],
        "max_risk_raw": enc["max_risk_raw"],
        "mean_risk_raw": enc["mean_risk_raw"],
        "danger_km": enc["danger_km"],
        "mean_te_s": enc["mean_te"],
        "enc_factor_mean": float(np.nanmean(enc["enc_factor"]))
        if np.isfinite(enc["enc_factor"]).any()
        else float("nan"),
        "mean_heading_deg": mean_heading,
        "lon": lon,
        "lat": lat,
        "profile": profile,
        "encounter": enc,
    }


def sweep_candidates(
    year: int,
    month: int,
    ship: str,
    stat: str,
    lon1: float,
    lat1: float,
    lon2: float,
    lat2: float,
    speeds: list[float],
    offsets: list[float],
    baseline_speed_kn: float | None = None,
) -> dict[str, Any]:
    """评估 航速 × 横向偏移 网格，并计算原计划基准。"""
    env = month_environment(year, month)
    ship_type = get_ship(ship)
    base_speed = (
        float(ship_type.design_speed_kn)
        if baseline_speed_kn is None
        else float(baseline_speed_kn)
    )
    rows: list[dict[str, Any]] = []
    for offset in offsets:
        waypoint = lateral_waypoint(lon1, lat1, lon2, lat2, offset)
        if waypoint is None and abs(offset) > 1e-9:
            # 平移后越出研究区：该偏移无可行方案
            for speed in speeds:
                rows.append(
                    {
                        "offset_deg": float(offset),
                        "speed_kn": float(speed),
                        "valid": False,
                        "total_km": float("nan"),
                        "hours": float("nan"),
                        "fuel_index": float("nan"),
                        "max_risk": float("nan"),
                        "mean_risk": float("nan"),
                        "max_risk_raw": float("nan"),
                        "mean_risk_raw": float("nan"),
                        "danger_km": float("nan"),
                        "mean_te_s": float("nan"),
                        "enc_factor_mean": float("nan"),
                        "mean_heading_deg": float("nan"),
                    }
                )
            continue
        for speed in speeds:
            try:
                profile, _risk = build_route_profile(
                    lon1, lat1, lon2, lat2, float(offset),
                    int(year), int(month), ship, float(speed), stat,
                    smooth_samples=240,
                )
                row = _candidate_row(profile, env, float(offset), float(speed))
                row["valid"] = bool(np.isfinite(row["max_risk"]))
            except (ValueError, KeyError, OSError) as exc:  # noqa: PERF203
                row = {
                    "offset_deg": float(offset),
                    "speed_kn": float(speed),
                    "valid": False,
                    "error": f"{type(exc).__name__}: {exc}",
                    "total_km": float("nan"),
                    "hours": float("nan"),
                    "fuel_index": float("nan"),
                    "max_risk": float("nan"),
                    "mean_risk": float("nan"),
                    "max_risk_raw": float("nan"),
                    "mean_risk_raw": float("nan"),
                    "danger_km": float("nan"),
                    "mean_te_s": float("nan"),
                    "enc_factor_mean": float("nan"),
                    "mean_heading_deg": float("nan"),
                }
            rows.append(row)

    # 原计划基准：直达航线 + 设计航速
    try:
        base_profile, _ = build_route_profile(
            lon1, lat1, lon2, lat2, 0.0,
            int(year), int(month), ship, base_speed, stat, smooth_samples=320,
        )
        baseline = _candidate_row(base_profile, env, 0.0, base_speed)
        baseline["valid"] = bool(np.isfinite(baseline["max_risk"]))
        baseline["label"] = "原计划（直达 · 设计航速）"
    except (ValueError, KeyError, OSError) as exc:  # noqa: BLE001
        baseline = {
            "offset_deg": 0.0,
            "speed_kn": base_speed,
            "valid": False,
            "label": "原计划（直达 · 设计航速）",
            "error": f"{type(exc).__name__}: {exc}",
            "total_km": float("nan"),
            "hours": float("nan"),
            "fuel_index": float("nan"),
            "max_risk": float("nan"),
            "mean_risk": float("nan"),
            "danger_km": float("nan"),
            "mean_heading_deg": float("nan"),
        }
    return {
        "year": int(year),
        "month": int(month),
        "ship": ship_type,
        "stat": stat,
        "speeds": [float(value) for value in speeds],
        "offsets": [float(value) for value in offsets],
        "rows": rows,
        "baseline": baseline,
        "environment": env,
        "design_speed_kn": base_speed,
    }


# ---------------------------------------------------------------------------
# 多目标选择
# ---------------------------------------------------------------------------
def _normalize(values: np.ndarray) -> np.ndarray:
    """min-max 归一化到 0—1；全相同则全 0。"""
    finite = np.isfinite(values)
    if not finite.any():
        return np.zeros_like(values)
    low = float(np.nanmin(values))
    high = float(np.nanmax(values))
    if high <= low:
        return np.zeros_like(values)
    return (values - low) / (high - low)


def rank_candidates(
    result: dict[str, Any],
    weights: tuple[float, float, float, float] = (0.45, 0.20, 0.20, 0.15),
    r_max: float = 0.55,
    dev_max: float = 1.0,
) -> dict[str, Any]:
    """按加权归一化目标 J 对候选排序，并施加安全约束 max(R) ≤ R_max。"""
    rows = result["rows"]
    valid_indices = [i for i, row in enumerate(rows) if row.get("valid") and np.isfinite(row.get("mean_risk", np.nan))]
    if not valid_indices:
        return {
            "best": None,
            "ranked": [],
            "feasible_count": 0,
            "total_valid": 0,
            "r_max": float(r_max),
        }
    w = np.asarray(weights, dtype=float)
    if not np.isfinite(w).all() or w.sum() <= 0:
        w = np.asarray((0.45, 0.20, 0.20, 0.15), dtype=float)
    w = w / w.sum()
    valid_rows = [rows[i] for i in valid_indices]
    risk = np.array([float(row["mean_risk"]) for row in valid_rows], dtype=float)
    time = np.array([float(row["hours"]) for row in valid_rows], dtype=float)
    fuel = np.array([float(row["fuel_index"]) for row in valid_rows], dtype=float)
    dev = np.array([abs(float(row["offset_deg"])) / max(float(dev_max), 1e-9) for row in valid_rows], dtype=float)
    risk_n = _normalize(risk)
    time_n = _normalize(time)
    fuel_n = _normalize(fuel)
    dev_n = _normalize(dev)
    score = w[0] * risk_n + w[1] * time_n + w[2] * fuel_n + w[3] * dev_n
    for local_index, row in enumerate(valid_rows):
        row["objective"] = float(score[local_index])
        row["score_parts"] = {
            "risk": float(risk_n[local_index]),
            "time": float(time_n[local_index]),
            "fuel": float(fuel_n[local_index]),
            "deviation": float(dev_n[local_index]),
        }
    feasible = [
        row for row in rows
        if row.get("valid")
        and np.isfinite(row.get("max_risk", np.nan))
        and float(row["max_risk"]) <= float(r_max)
        and "objective" in row
    ]
    pool = feasible if feasible else [row for row in rows if "objective" in row]
    pool_sorted = sorted(pool, key=lambda row: float(row.get("objective", 99.0)))
    best = pool_sorted[0] if pool_sorted else None
    return {
        "best": best,
        "ranked": pool_sorted,
        "feasible_count": len(feasible),
        "total_valid": len(valid_rows),
        "r_max": float(r_max),
        "weights": [float(v) for v in w],
        "no_feasible": not bool(feasible),
    }


def objective_matrix(result: dict[str, Any]) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """返回 (speeds, offsets, J 矩阵)，缺失位置为 NaN。"""
    speeds = list(result.get("speeds") or [])
    offsets = list(result.get("offsets") or [])
    matrix = np.full((len(offsets), len(speeds)), np.nan, dtype=float)
    for row in result.get("rows", []):
        if "objective" not in row:
            continue
        try:
            i = offsets.index(float(row["offset_deg"]))
            j = speeds.index(float(row["speed_kn"]))
        except ValueError:
            continue
        matrix[i, j] = float(row["objective"])
    return np.asarray(speeds), np.asarray(offsets), matrix
