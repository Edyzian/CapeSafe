# -*- coding: utf-8 -*-
"""CapeSafe 算法接口层（供 Streamlit 界面直接调用，B 组提供）。

设计原则
--------
* 界面层（C 组）只调用本模块，不直接碰 `core` 内部实现与读盘细节；
* 所有函数返回**纯 Python 字典**（里面是 numpy 数组、列表、数值、字符串），
  可以直接喂给 Plotly / st.map / st.dataframe / st.metric，不返回 xarray 对象；
* 结果按 (年, 月, 船型, 统计方式) 缓存，界面反复拖动滑块不会重复读盘；
* 数据缺失、缓存缺失都给出中文可读的错误信息，方便答辩现场排查。

接口清单（与四个界面一一对应）
-----------------------------
=================  ============================================================
界面               接口
=================  ============================================================
启动/信息           :func:`meta`、:func:`data_status`
① 海况监测         :func:`month_field`
② 极端海况识别     :func:`month_extreme`、:func:`threshold_fields`
③ 航线风险         :func:`risk_map`、:func:`route_risk`
④ 船型对比         :func:`compare_ships`、:func:`ship_table`
船型/周期           :func:`encounter_table`
=================  ============================================================

典型 Streamlit 用法
-------------------
.. code-block:: python

    import streamlit as st
    from core import api

    st.sidebar.dataframe(api.ship_table(), hide_index=True)
    year, month = st.sidebar.select_slider("年月", options=api.available_months(), value=(2025, 7))

    field = api.month_field(year, month)
    st.plotly_chart(api.figure_month_field(field))       # 或直接用 field["values"]

    extreme = api.month_extreme(year, month, q=95)
    st.metric("极端事件数", extreme["n_events"])

    risk = api.risk_map(year, month, ship="container")
    profile = api.route_risk(17.0, -35.0, 24.5, -38.5, speed_kn=20, year=year, month=month,
                             ship="container")

数据口径提醒（必须在界面/说明书中标注）
---------------------------------------
* 当前数据包为 CMEMS WAVERYS 再分析，**非观测真值**；
* 数据包**不含风场**，风险指数按波高 + 波陡两项重归一化权重（见 core.risk）；
* 数据只有 Tm02 平均周期，遭遇周期计算用 Tp ≈ 1.2×Tm02 的经验近似（见 core.ships）；
* 逐格点 P95/P99 阈值来自 `scripts/precompute_real.py` 沿完整 14612 个时次的计算。
"""

from __future__ import annotations

import os
import warnings
from typing import Any

import numpy as np

from core import cache_store, cmems, ships
from core.risk import (
    HS_THRESHOLDS,
    RISK_LEVEL_NAMES,
    RISK_LEVEL_THRESHOLDS,
    STEEP_THRESHOLDS,
    WIND_THRESHOLDS,
    risk_index,
    risk_level,
    wave_steepness,
)
from core.route import route_profile, route_summary_text
from core.ships import SHIP_TYPES, encounter_period_from_tm02, get_ship, tm02_to_tp

__all__ = [
    "data_status",
    "meta",
    "available_months",
    "grid",
    "month_field",
    "month_extreme",
    "threshold_fields",
    "risk_map",
    "route_risk",
    "compare_ships",
    "ship_table",
    "encounter_table",
    "clear_cache",
    "RISK_STATS",
]

#: risk_map 支持的统计方式
RISK_STATS = {
    "mean": "该月逐时次风险的平均（默认，代表该月典型海况）",
    "p95": "该月逐时次风险的第 95 百分位（代表极端情景）",
    "max": "该月逐时次风险的最大值（最不利情景）",
}

#: 内部结果缓存（界面反复交互时避免重复读盘/重复计算）
_FIELD_CACHE: dict[tuple, Any] = {}
_RISK_CACHE: dict[tuple, Any] = {}


def clear_cache() -> None:
    """清空接口层缓存（换了数据包或改了阈值后调用）。"""
    _FIELD_CACHE.clear()
    _RISK_CACHE.clear()


# ---------------------------------------------------------------------------
# 状态与元信息
# ---------------------------------------------------------------------------
def data_status() -> dict[str, Any]:
    """数据与缓存状态（界面启动时先调用，用来提示用户）。"""
    status: dict[str, Any] = {
        "data_available": False,
        "data_root": None,
        "threshold_cache_available": False,
        "threshold_cache": None,
        "years": [],
        "error": None,
    }
    try:
        status["data_root"] = cmems.data_root()
        status["data_available"] = True
        status["years"] = cmems.available_years()
    except Exception as exc:  # noqa: BLE001 - 状态接口不应抛错
        status["error"] = str(exc)
        return status
    cache_path = os.path.join(cmems.cache_dir(), cmems.THRESHOLD_CACHE)
    status["threshold_cache"] = cache_path
    status["threshold_cache_available"] = os.path.exists(cache_path)
    return status


def meta() -> dict[str, Any]:
    """返回数据与模型元信息（界面侧边栏/关于页显示）。"""
    status = data_status()
    payload: dict[str, Any] = {
        "software": "CapeSafe 好望角海域极端海浪智能识别与航行风险预警系统",
        "algorithm_version": "B 组算法 v0.3（四参数风险版，2026-12-09）",
        "data_status": status,
        "ships": list(SHIP_TYPES),
        "risk_levels": list(RISK_LEVEL_NAMES),
        "risk_thresholds": list(RISK_LEVEL_THRESHOLDS),
        "indicator_thresholds": {
            "hs_m": list(HS_THRESHOLDS),
            "steep": list(STEEP_THRESHOLDS),
            "wind_ms": list(WIND_THRESHOLDS),
        },
        "caveats": [
            "数据为 CMEMS WAVERYS 再分析产品，不是观测真值",
            "风场来自 ERA5（十年清洁数据，已插值到 0.2° 海浪网格）；缺风时按波高+波陡两因素重归一化，不把缺测当 0",
            "数据仅有 Tm02 平均周期：遭遇周期用 Tp≈1.2×Tm02 经验近似",
            "逐格点阈值为完整时间轴 14612 个时次的 P95/P99（6 小时间隔）",
        ],
    }
    if status["data_available"]:
        try:
            grid = cmems.grid()
            info = cmems.load_cached_thresholds()
            payload.update(
                {
                    "region": {
                        "lat_min": float(grid["lat"].min()),
                        "lat_max": float(grid["lat"].max()),
                        "lon_min": float(grid["lon"].min()),
                        "lon_max": float(grid["lon"].max()),
                        "n_lat": int(grid["lat"].size),
                        "n_lon": int(grid["lon"].size),
                    },
                    "time": {
                        "start": str(np.asarray(info["time_start"])),
                        "end": str(np.asarray(info["time_end"])),
                        "n_time": int(np.asarray(info["n_time"])),
                        "step_hours": 6,
                    },
                    "threshold_summary": {
                        "p95_range_m": [float(np.nanmin(info["thr95"])), float(np.nanmax(info["thr95"]))],
                        "p99_range_m": [float(np.nanmin(info["thr99"])), float(np.nanmax(info["thr99"]))],
                    },
                }
            )
        except Exception as exc:  # noqa: BLE001
            payload["threshold_error"] = str(exc)
    return payload


def available_months(year: int | None = None) -> list[tuple[int, int]]:
    """界面下拉框用：可选的 (年, 月)，按时间升序。"""
    return cmems.available_months(year)


def grid() -> dict[str, Any]:
    """返回经纬度网格（界面画 pcolormesh / 热力图用）。"""
    info = cmems.grid()
    return {
        "lat": info["lat"].copy(),
        "lon": info["lon"].copy(),
        "shape": tuple(int(v) for v in info["shape"]),
    }


# ---------------------------------------------------------------------------
# 内部工具
# ---------------------------------------------------------------------------
def _month_data(year: int, month: int) -> dict[str, np.ndarray]:
    """读取某月 swh 与 mwp 的逐时次序列（带缓存）。"""
    key = ("month_data", int(year), int(month))
    if key in _FIELD_CACHE:
        return _FIELD_CACHE[key]
    hs, times = cmems.month_slice(year, month, var="swh")
    mwp, _ = cmems.month_slice(year, month, var="mwp")
    payload = {"hs": hs, "mwp": mwp, "times": times}
    _FIELD_CACHE[key] = payload
    return payload


def _thresholds() -> dict[str, Any]:
    key = ("thresholds",)
    if key not in _FIELD_CACHE:
        _FIELD_CACHE[key] = cmems.load_cached_thresholds()
    return _FIELD_CACHE[key]


def _clean(field: np.ndarray) -> np.ndarray:
    """把 inf 统一成 NaN，便于界面显示。"""
    values = np.asarray(field, dtype=np.float32).copy()
    values[~np.isfinite(values)] = np.nan
    return values


def _nan_reduce(func: Any, values: np.ndarray, axis: int | tuple[int, ...]) -> np.ndarray:
    """对含 NaN 的数组做 nan 归约，屏蔽陆地格点全 NaN 造成的 RuntimeWarning。"""
    with np.errstate(invalid="ignore"), warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        return np.asarray(func(values, axis=axis), dtype=float)


# ---------------------------------------------------------------------------
# 界面①：海况监测
# ---------------------------------------------------------------------------
def month_field(year: int, month: int, var: str = "swh") -> dict[str, Any]:
    """界面①：所选年月的月平均海况场。

    Returns
    -------
    dict
        ``values`` (lat, lon)、``lat``、``lon``、``label``、``unit``、
        ``meta``（年月、时次数、有效格点数）、``caveat``（月平均只用于地图）。
    """
    field, info = cmems.monthly_mean(year, month, var=var)
    ocean = cmems.ocean_mask()
    return {
        "values": _clean(field),
        "lat": cmems.grid()["lat"].copy(),
        "lon": cmems.grid()["lon"].copy(),
        "ocean": ocean.copy(),
        "label": info["label"],
        "unit": info["unit"],
        "var": var,
        "meta": info,
        "caveat": "月平均场仅用于地图展示，不用于 P95/P99 阈值计算",
    }


# ---------------------------------------------------------------------------
# 界面②：极端海况识别
# ---------------------------------------------------------------------------
def threshold_fields() -> dict[str, Any]:
    """界面②：逐格点 P95/P99 阈值场（来自预计算缓存）。"""
    info = _thresholds()
    return {
        "thr95": _clean(info["thr95"]),
        "thr99": _clean(info["thr99"]),
        "lat": np.asarray(info["lat"], dtype=float),
        "lon": np.asarray(info["lon"], dtype=float),
        "meta": {
            "source": str(np.asarray(info.get("source", "CMEMS WAVERYS"))),
            "n_time": int(np.asarray(info.get("n_time", 0))),
            "time_start": str(np.asarray(info.get("time_start", ""))),
            "time_end": str(np.asarray(info.get("time_end", ""))),
            "note": "逐格点沿完整时间轴计算，严格大于阈值记为超阈",
        },
    }


def month_extreme(year: int, month: int, q: int = 95) -> dict[str, Any]:
    """界面②：所选年月的极端海况识别结果。

    做法：用**预计算的全年逐格点阈值**判断该月每个时次、每个格点是否超阈，
    再把一个月内的结果汇总成界面需要的三样东西。

    Parameters
    ----------
    year, month : 年月
    q : 95 或 99，选择使用 P95 还是 P99 阈值

    Returns
    -------
    dict
        ``mask_any``    (lat, lon) bool：该月内任一时刻超过阈值的格点；
        ``mask_peak``   (lat, lon) bool：该月波高最大的那个时次的超阈掩膜；
        ``peak_time``   峰值时次时间字符串；
        ``exceed_count``(lat, lon) int：该月每个格点超阈次数；
        ``events``      (lat, lon) int：该月每个格点极端事件数（连续超阈合并）；
        ``n_events``    全海域事件总数；
        ``n_extreme_cells`` 至少超阈一次的格点数；
        ``extreme_frac`` 至少超阈一次的格点占海上格点比例；
        ``top_cells``   超阈次数最多的前 10 个格点（排名、经纬度、次数）；
        ``q``、``threshold_field``（本 q 对应的阈值场）、``month_mean``。
    """
    q = int(q)
    if q not in (95, 99):
        raise ValueError("q 只支持 95 或 99")
    key = ("month_extreme", int(year), int(month), q)
    if key in _FIELD_CACHE:
        return _FIELD_CACHE[key]

    data = _month_data(year, month)
    hs = data["hs"]
    times = data["times"]
    info = _thresholds()
    threshold = np.asarray(info["thr95"] if q == 95 else info["thr99"], dtype=float)

    with np.errstate(invalid="ignore"):
        mask = np.logical_and(hs > threshold[None, :, :], np.isfinite(hs))
    # 逐格点连续超阈合并为事件
    previous = np.concatenate([np.zeros_like(mask[:1]), mask[:-1]], axis=0)
    starts = np.logical_and(mask, np.logical_not(previous))
    events = starts.sum(axis=0).astype(np.int32)
    exceed = mask.sum(axis=0).astype(np.int32)

    # 该月峰值时次（全海域平均波高最大的时次）
    month_mean_hs = _nan_reduce(np.nanmean, hs, axis=(1, 2))
    peak_index = int(np.nanargmax(month_mean_hs))
    mask_peak = mask[peak_index]
    mask_any = exceed > 0

    ocean = cmems.ocean_mask()
    total_ocean = max(int(ocean.sum()), 1)
    order = np.argsort(exceed[ocean].ravel())[::-1][:10]
    flat_lat = np.repeat(np.arange(ocean.shape[0]), ocean.shape[1]).reshape(ocean.shape)[ocean]
    flat_lon = np.tile(np.arange(ocean.shape[1]), (ocean.shape[0], 1))[ocean]
    grid = cmems.grid()
    top_cells = [
        {
            "rank": rank + 1,
            "lat": float(grid["lat"][flat_lat[index]]),
            "lon": float(grid["lon"][flat_lon[index]]),
            "exceed_count": int(exceed[flat_lat[index], flat_lon[index]]),
        }
        for rank, index in enumerate(order)
    ]

    result = {
        "q": q,
        "year": int(year),
        "month": int(month),
        "lat": grid["lat"].copy(),
        "lon": grid["lon"].copy(),
        "ocean": ocean.copy(),
        "threshold_field": _clean(threshold),
        "month_mean": _clean(_nan_reduce(np.nanmean, hs, axis=0)),
        "mask_any": mask_any,
        "mask_peak": mask_peak,
        "peak_field": _clean(hs[peak_index]),
        "peak_time": str(times[peak_index])[:16],
        "exceed_count": exceed,
        "events": events,
        "n_events": int(events.sum()),
        "top_cells": top_cells,
        "n_extreme_cells": int(mask_peak.sum()),
        "extreme_frac": float(mask_peak.sum() / total_ocean),
        "n_extreme_cells_month": int(mask_any.sum()),
        "extreme_frac_month": float(mask_any.sum() / total_ocean),
        "n_time": int(times.size),
        "note": (
            f"阈值：逐格点 P{q}（完整 14612 时次计算，严格大于记为超阈）；"
            "mask_peak 为当月峰值时次的极端区（界面②标红用），"
            "mask_any 为当月任一时刻曾超阈的格点；事件数口径：同一格点连续超阈时次合并为 1 次"
        ),
    }
    _FIELD_CACHE[key] = result
    return result


# ---------------------------------------------------------------------------
# 风险场（界面③④共用）
# ---------------------------------------------------------------------------
def _risk_cube(year: int, month: int, ship: Any) -> dict[str, np.ndarray]:
    """逐时次风险立方体：把该月每个时次都算一遍风险，再供不同统计方式汇总。"""
    ship_type = get_ship(ship)
    key = ("risk_cube", int(year), int(month), ship_type.key)
    if key in _RISK_CACHE:
        return _RISK_CACHE[key]
    data = _month_data(year, month)
    hs = data["hs"]
    mwp = data["mwp"]
    # Tm02 -> Tp 经验近似（数据无 Tp；系数 1.2 为工程近似，报告须注明）
    tp = tm02_to_tp(mwp, factor=ships.TP_FROM_TM02_FACTOR)
    steep = wave_steepness(hs, tp)
    # 风场：优先用十年风浪清洁数据（ERA5 10 m 风，已对齐 0.2° 网格）；
    # 没有风或形状对不齐时按缺风处理（wind=None → 两因素重归一化），绝不填零。
    wind, _wind_times = cmems.wind_slice(year, month)
    if wind is not None and np.shape(wind) != np.shape(hs):
        wind = None
    risk = np.asarray(risk_index(hs, steep, wind, ship=ship_type), dtype=np.float32)
    payload = {
        "risk": risk,
        "hs": hs,
        "steep": steep,
        "tp": tp,
        "wind": wind,
        "times": data["times"],
    }
    _RISK_CACHE[key] = payload
    return payload


def risk_map(year: int, month: int, ship: Any = "container", stat: str = "mean") -> dict[str, Any]:
    """界面③④：所选年月、船型的风险指数场。

    Parameters
    ----------
    year, month : 年月
    ship : 船型（container / bulk / tanker，或中文名）
    stat : ``"mean"``（默认，该月逐时次风险的平均，代表典型海况）、
        ``"p95"``（该月逐时次风险的第 95 百分位，代表极端情景）、
        ``"max"``（最不利情景）之一；先逐时次算风险再汇总，保证波高、
        周期/波陡来自同一时刻。

    Returns
    -------
    dict
        ``values``（风险 0—1 场）、``level``（0—3 四级）、``level_names``、
        ``hs_field``（对应统计方式的波高汇总场）、``steep_field``、``stat``、
        ``ship``（船型参数）、``stats``（面平均/最大风险、各级面积占比）、
        ``note``（口径说明）。
    """
    if stat not in RISK_STATS:
        raise ValueError(f"stat 只支持 {list(RISK_STATS)}，收到 {stat!r}")
    ship_type = get_ship(ship)
    key = ("risk_map", int(year), int(month), ship_type.key, stat)
    if key in _RISK_CACHE:
        return _RISK_CACHE[key]

    # 磁盘缓存（预计算，仅 mean）：命中则直接组装返回，省掉整月逐时次计算
    cached_values = cache_store.risk_map(int(year), int(month), ship_type.key, stat)
    if cached_values is not None:
        level = np.asarray(risk_level(cached_values), dtype=np.int32)
        ocean = cmems.ocean_mask()
        total = max(int(ocean.sum()), 1)
        stats = {
            "mean_risk": float(np.nanmean(cached_values[ocean])),
            "max_risk": float(np.nanmax(cached_values[ocean])),
            "level_area_frac": [
                float(np.sum(level[ocean] == level_value) / total) for level_value in range(4)
            ],
            "level_area_frac_pct": [
                round(float(np.sum(level[ocean] == level_value) / total * 100.0), 2)
                for level_value in range(4)
            ],
        }
        result = {
            "values": _clean(cached_values),
            "level": level,
            "level_names": list(RISK_LEVEL_NAMES),
            "hs_field": None,
            "steep_field": None,
            "wind_field": None,
            "stat": stat,
            "stat_label": RISK_STATS[stat],
            "ship": ship_type,
            "ships": [ship_type.key],
            "lat": cmems.grid()["lat"].copy(),
            "lon": cmems.grid()["lon"].copy(),
            "ocean": ocean.copy(),
            "stats": stats,
            "note": (
                "风险指数 R = w_hs·Hs′ + w_steep·s′ + w_wind·U′（B 组 v0.3 四参数版）；"
                "本场来自预计算缓存（口径与实时计算一致）；"
                "船型通过指标权重体现，脆弱度仅作参数展示"
            ),
        }
        _RISK_CACHE[key] = result
        return result

    cube = _risk_cube(year, month, ship_type)
    risk = cube["risk"]
    if stat == "p95":
        values = _nan_reduce(lambda v, axis: np.nanpercentile(v, 95, axis=axis), risk, axis=0)
        hs_field = _nan_reduce(lambda v, axis: np.nanpercentile(v, 95, axis=axis), cube["hs"], axis=0)
        steep_field = _nan_reduce(lambda v, axis: np.nanpercentile(v, 95, axis=axis), cube["steep"], axis=0)
    elif stat == "max":
        values = _nan_reduce(np.nanmax, risk, axis=0)
        hs_field = _nan_reduce(np.nanmax, cube["hs"], axis=0)
        steep_field = _nan_reduce(np.nanmax, cube["steep"], axis=0)
    else:
        values = _nan_reduce(np.nanmean, risk, axis=0)
        hs_field = _nan_reduce(np.nanmean, cube["hs"], axis=0)
        steep_field = _nan_reduce(np.nanmean, cube["steep"], axis=0)

    # 风速场按同一统计方式汇总（缺风时保持 None，界面显示「无风场」而不是 0）
    wind = cube.get("wind")
    if wind is None:
        wind_field = None
    elif stat == "p95":
        wind_field = _nan_reduce(lambda v, axis: np.nanpercentile(v, 95, axis=axis), wind, axis=0)
    elif stat == "max":
        wind_field = _nan_reduce(np.nanmax, wind, axis=0)
    else:
        wind_field = _nan_reduce(np.nanmean, wind, axis=0)

    level = np.asarray(risk_level(values), dtype=np.int32)
    ocean = cmems.ocean_mask()
    total = max(int(ocean.sum()), 1)
    stats = {
        "mean_risk": float(np.nanmean(values[ocean])),
        "max_risk": float(np.nanmax(values[ocean])),
        "level_area_frac": [
            float(np.sum(level[ocean] == level_value) / total) for level_value in range(4)
        ],
        "level_area_frac_pct": [
            round(float(np.sum(level[ocean] == level_value) / total * 100.0), 2) for level_value in range(4)
        ],
    }
    result = {
        "values": _clean(values),
        "level": level,
        "level_names": list(RISK_LEVEL_NAMES),
        "hs_field": _clean(hs_field),
        "steep_field": _clean(steep_field),
        "wind_field": None if wind_field is None else _clean(wind_field),
        "stat": stat,
        "stat_label": RISK_STATS[stat],
        "ship": ships.get_ship(ship_type).__dict__.copy() if hasattr(ship_type, "__dict__") else ship_type,
        "ships": [ship_type.key],
        "lat": cmems.grid()["lat"].copy(),
        "lon": cmems.grid()["lon"].copy(),
        "ocean": ocean.copy(),
        "stats": stats,
        "note": (
            "风险指数 R = w_hs·Hs′ + w_steep·s′ + w_wind·U′（B 组 v0.3 四参数版）；"
            "风场来自 ERA5 十年清洁数据，已插值到 0.2° 海浪网格；"
            "缺风时按波高+波陡两因素重归一化；"
            "船型通过指标权重体现，脆弱度仅作参数展示；"
            f"周期由 Tm02×{ships.TP_FROM_TM02_FACTOR:.2f} 近似为 Tp"
        ),
    }
    _RISK_CACHE[key] = result
    return result


# ---------------------------------------------------------------------------
# 界面③：航线风险
# ---------------------------------------------------------------------------
def route_risk(
    lon1: float,
    lat1: float,
    lon2: float,
    lat2: float,
    speed_kn: float | None = None,
    year: int = 2025,
    month: int = 7,
    ship: Any = "container",
    n_nodes: int = 100,
    stat: str = "mean",
) -> dict[str, Any]:
    """界面③：起终点 → 航线离散 → 逐节点风险剖面。

    Parameters
    ----------
    lon1, lat1, lon2, lat2 : 起终点经纬度（度；南纬为负）
    speed_kn : 航速（节）；``None`` 时用该船型设计航速
    year, month : 用于取风险场的年月
    ship : 船型
    n_nodes : 航线离散节点数（默认 100）
    stat : 风险场统计方式，见 :data:`RISK_STATS`

    Returns
    -------
    dict
        在 :func:`core.route.route_profile` 的返回基础上，附加
        ``ship``（船型参数）、``risk_field``（所用风险场）、``text``（中文摘要）、
        ``level_names``、``route_summary`` 等界面字段。
    """
    ship_type = get_ship(ship)
    speed = float(ship_type.design_speed_kn if speed_kn is None else speed_kn)
    if speed <= 0:
        raise ValueError("航速必须为正数（单位：节）")
    risk = risk_map(year, month, ship=ship_type, stat=stat)
    profile = route_profile(
        lon1, lat1, lon2, lat2,
        speed=speed,
        risk_field=risk["values"],
        lons=risk["lon"],
        lats=risk["lat"],
        n=int(n_nodes),
    )
    profile.update(
        {
            "ship": {
                "key": ship_type.key,
                "name_cn": ship_type.name_cn,
                "fragility": ship_type.fragility,
                "design_speed_kn": ship_type.design_speed_kn,
            },
            "speed_kn": speed,
            "level_names": list(RISK_LEVEL_NAMES),
            "risk_stat": stat,
            "year": int(year),
            "month": int(month),
            "text": route_summary_text(profile),
            "note": f"沿程风险取自 {year} 年 {month} 月风险场（{RISK_STATS[stat]}）",
        }
    )
    return profile


# ---------------------------------------------------------------------------
# 界面④：船型对比
# ---------------------------------------------------------------------------
def ship_table() -> list[dict[str, Any]]:
    """界面④：三种船型参数表（可直接 st.dataframe）。"""
    rows = []
    for row in ships.ship_table():
        rows.append(
            {
                "船型": row["船型"],
                "总长_m": row["总长_m"],
                "型宽_m": row["型宽_m"],
                "吃水_m": row["吃水_m"],
                "设计航速_kn": row["设计航速_kn"],
                "脆弱度": row["脆弱度"],
                "波高权重": row["权重_波高"],
                "波陡权重": row["权重_波陡"],
                "风速权重": row["权重_风速"],
            }
        )
    return rows


def encounter_table(year: int = 2025, month: int = 7, beta_deg: float = 0.0) -> list[dict[str, Any]]:
    """三种船型的遭遇周期表（界面/说明书用）。

    Tp 由该月平均 Tm02 乘经验系数得到；β 为波向与航向夹角（度）。
    """
    data = _month_data(year, month)
    tm02_mean = float(np.nanmean(data["mwp"]))
    tp = float(tm02_to_tp(tm02_mean, factor=ships.TP_FROM_TM02_FACTOR))
    beta = np.deg2rad(float(beta_deg))
    rows = []
    for key, ship_type in SHIP_TYPES.items():
        speed_ms = ship_type.design_speed_kn * 0.5144444444
        te = float(np.asarray(encounter_period_from_tm02(tm02_mean, speed_ms, beta)))
        rows.append(
            {
                "船型": ship_type.name_cn,
                "设计航速_kn": ship_type.design_speed_kn,
                "船舶速度_m/s": round(speed_ms, 3),
                "Tm02_s": round(tm02_mean, 3),
                "Tp估计_s": round(tp, 3),
                "遭遇周期Te_s": round(te, 3),
                "说明": "Tp≈1.2×Tm02 经验近似；β=波向与航向夹角",
            }
        )
    return rows


def compare_ships(
    year: int,
    month: int,
    lon1: float | None = None,
    lat1: float | None = None,
    lon2: float | None = None,
    lat2: float | None = None,
    speed_kn: float | None = None,
    stat: str = "mean",
) -> dict[str, Any]:
    """界面④：同一时刻、同一航线三种船型的风险并列对比。

    不给起终点时只做面尺度对比（风险场统计）；给了起终点则额外给出
    各船型沿程风险剖面与危险航段。

    Returns
    -------
    dict
        ``rows``：每条船一行的对比表（面平均/最大风险、高及以上面积占比、
        沿程最大风险、危险里程、航行时间等）；``risk_maps``：各船型风险场；
        ``profiles``：各船型沿程剖面（未给起终点时为空）；``text``：中文小结。
    """
    ocean = cmems.ocean_mask()
    total = max(int(ocean.sum()), 1)
    rows: list[dict[str, Any]] = []
    risk_maps: dict[str, Any] = {}
    profiles: dict[str, Any] = {}

    for key in SHIP_TYPES:
        risk = risk_map(year, month, ship=key, stat=stat)
        risk_maps[key] = risk
        level = risk["level"]
        row = {
            "船型": SHIP_TYPES[key].name_cn,
            "脆弱度": SHIP_TYPES[key].fragility,
            "设计航速_kn": SHIP_TYPES[key].design_speed_kn,
            "面平均风险": round(risk["stats"]["mean_risk"], 4),
            "面最大风险": round(risk["stats"]["max_risk"], 4),
            "高风险以上面积占比%": round(
                float(np.sum(level[ocean] >= 2) / total * 100.0), 2
            ),
        }
        if all(value is not None for value in (lon1, lat1, lon2, lat2)):
            profile = route_risk(
                lon1, lat1, lon2, lat2,
                speed_kn=speed_kn, year=year, month=month, ship=key, stat=stat,
            )
            profiles[key] = profile
            summary = profile["summary"]
            row.update(
                {
                    "沿程最大风险": round(float(summary["max_risk"] or 0.0), 4),
                    "危险航段_km": round(float(summary["danger_km"]), 1),
                    "危险航段_h": round(float(summary["danger_hours"]), 2),
                    "总里程_km": round(float(summary["total_km"]), 1),
                    "航行时间_h": round(float(summary["total_hours"]), 2),
                }
            )
        rows.append(row)

    text = (
        f"{year} 年 {month} 月、风险统计方式 {stat}："
        + "；".join(
            f"{row['船型']} 面平均风险 {row['面平均风险']:.3f}、高风险以上面积 {row['高风险以上面积占比%']:.1f}%"
            for row in rows
        )
    )
    return {
        "rows": rows,
        "risk_maps": risk_maps,
        "profiles": profiles,
        "stat": stat,
        "text": text,
    }
