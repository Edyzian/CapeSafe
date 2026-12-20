# -*- coding: utf-8 -*-
"""方向谱重构（纯 NumPy，无 scipy / matplotlib 依赖）。

数据产品只提供 Hs、Tm02 与主波向，没有二维方向谱。本模块按 JONSWAP 频率
谱 + cos^{2s} 方向扩展函数，**重构**一张用于界面展示的方向谱：

* Tp = 1.20 × Tm02（与项目既有口径一致，仅作工程近似）；
* 频率谱积分能量归一到 Hs²/16；
* 方向扩展以主波向（来向）为中心；
* 返回笛卡尔网格上的 log10 归一化能量，供 Plotly 圆形热图绘制。

该谱是“由积分参数重构的示意谱”，不是实测二维谱，界面必须明确标注。
"""

from __future__ import annotations

from typing import Any

import numpy as np

G = 9.81
TP_FROM_TM02 = 1.2


def _jonswap_raw(frequency: np.ndarray, fp: float, gamma: float = 3.3) -> np.ndarray:
    """未归一化的 JONSWAP 频率谱（返回 S(f) 的任意比例）。"""
    f = np.asarray(frequency, dtype=float)
    with np.errstate(divide="ignore", invalid="ignore", over="ignore"):
        sigma = np.where(f <= fp, 0.07, 0.09)
        exponent = np.exp(-0.5 * ((f - fp) / (sigma * fp)) ** 2)
        peak = gamma**exponent
        spectrum = (fp / f) ** 5 * np.exp(-1.25 * (fp / f) ** 4) * peak
    return np.where(f > 0, spectrum, 0.0)


def jonswap_spectrum(
    frequency: np.ndarray,
    hs: float,
    tp: float,
    *,
    gamma: float = 3.3,
) -> np.ndarray:
    """JONSWAP 频率谱，积分能量满足 m0 = Hs²/16。"""
    hs = float(hs)
    tp = float(tp)
    if not np.isfinite(hs) or hs < 0 or not np.isfinite(tp) or tp <= 0:
        return np.zeros_like(np.asarray(frequency, dtype=float))
    # 用独立细网格归一化，避免与目标网格端点相关
    grid = np.linspace(0.005, 1.0, 2000)
    raw = _jonswap_raw(grid, 1.0 / tp, gamma)
    m0_raw = float(np.sum(raw) * (grid[1] - grid[0]))
    scale = (hs * hs / 16.0) / m0_raw if m0_raw > 0 else 0.0
    spectrum = scale * _jonswap_raw(np.asarray(frequency, dtype=float), 1.0 / tp, gamma)
    return np.where(np.asarray(frequency) > 0, spectrum, 0.0)


def directional_spread(
    theta_deg: np.ndarray,
    peak_dir_deg: float,
    *,
    spreading: float = 6.0,
) -> np.ndarray:
    """cos^{2s} 方向扩展（未归一化，峰值 1）；角度为来向（°）。"""
    theta = np.asarray(theta_deg, dtype=float)
    delta = (theta - float(peak_dir_deg) + 180.0) % 360.0 - 180.0
    half = np.deg2rad(np.abs(delta)) * 0.5
    arg = np.clip(np.cos(half), 0.0, 1.0)
    return arg ** (2.0 * float(spreading))


def directional_spectrum(
    hs: float,
    tm02: float,
    mwd_deg: float,
    *,
    tp_factor: float = TP_FROM_TM02,
    t_min: float = 3.0,
    t_max: float = 25.0,
    n: int = 141,
    spreading: float = 6.0,
    gamma: float = 3.3,
) -> dict[str, Any]:
    """由 Hs / Tm02 / 主波向重构方向谱，返回笛卡尔网格上的 log10 能量。

    Returns
    -------
    dict
        ``x``、``y``（1D，范围 -1..1）、``z``（2D，log10 归一化能量，圆外为 NaN）、
        ``hs``、``tm02``、``tp``、``mwd``、``t_min``、``t_max``、``peak``。
    """
    hs = float(hs)
    tm02 = float(tm02)
    mwd = float(mwd_deg) % 360.0
    tp = float(tp_factor) * tm02
    axis = np.linspace(-1.0, 1.0, int(n))
    grid_x, grid_y = np.meshgrid(axis, axis)
    radius = np.hypot(grid_x, grid_y)
    theta = (np.degrees(np.arctan2(grid_x, grid_y)) + 360.0) % 360.0  # 0°=N, 顺时针
    period = radius * float(t_max)
    valid = (radius <= 1.0) & (period >= float(t_min)) & (period <= float(t_max))

    energy = np.full_like(radius, np.nan, dtype=float)
    if np.isfinite(hs) and np.isfinite(tm02) and hs > 0 and tm02 > 0:
        safe_period = np.where(valid, period, np.nan)
        frequency = 1.0 / safe_period
        spectrum = jonswap_spectrum(
            np.nan_to_num(frequency, nan=1.0), hs, tp, gamma=gamma
        )
        # S(f) df -> S(T) dT，其中 |df/dT| = 1/T²（2π 常数不影响归一化）
        spectrum_t = spectrum / np.where(valid, safe_period**2, 1.0)
        spread = directional_spread(theta, mwd, spreading=spreading)
        energy = np.where(valid, spectrum_t * spread, np.nan)
        finite = np.isfinite(energy)
        if finite.any():
            peak = float(np.nanmax(energy))
            if peak > 0:
                normalized = np.clip(energy / peak, 1e-4, 1.0)
                energy = np.where(finite, np.log10(normalized), np.nan)
            else:
                energy = np.full_like(energy, np.nan)
    peak = float(np.nanmax(energy)) if np.isfinite(energy).any() else 0.0
    return {
        "x": axis,
        "y": axis,
        "z": energy,
        "hs": hs,
        "tm02": tm02,
        "tp": tp,
        "mwd": mwd,
        "t_min": float(t_min),
        "t_max": float(t_max),
        "peak": peak,
    }
