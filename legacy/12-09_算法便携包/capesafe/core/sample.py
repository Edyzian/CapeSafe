# -*- coding: utf-8 -*-
"""CapeSafe 开发用**合成样本场**生成器（不是真实数据，禁止写入研究报告/论文）。

为什么需要它
------------
A 组交付的 4 个 CSV 是**海区整体统计**（多年平均、P90/P95/P99 等），
没有经纬度维度，无法直接支撑界面①的地图与界面②的逐格点掩膜演示。
真实格点场（ERA5/CMEMS 的 .nc 或 parquet 缓存）到位前，用本模块生成一个
“统计特征与真实统计表一致”的合成场，让 B/C 两组今天就能联调界面。

统计口径
--------
合成场按 ``cmems_stats_yearly.csv`` / ``compare_2025_fixed.csv`` 的域统计
标定：域平均波高、P90/P95/P99 与 2025 年 CMEMS 实测统计接近（校准函数
:func:`calibrate_to_stats` 会打印实际达到的分位数，供核对）。

★ 使用边界
-----------
* 允许：开发联调、界面截图占位、算法单元测试、演示视频里的临时图（须标注“合成样本”）；
* 禁止：作为研究结果写进申报书/论文/答辩 PPT 的数据图表。
这是《挑战杯项目执行手册》第九条“不可以用于生成数据、生成结果”的硬性要求。

对外接口
--------
* :func:`make_sample_field` —— 返回 ``xarray.Dataset``，含 ``swh``、``tp``、``wind``；
* :func:`save_sample` —— 存成 NetCDF（xarray 的 scipy 引擎，无需 netCDF4 库）；
* :func:`load_sample` —— 读回；文件不存在时自动生成。
"""

from __future__ import annotations

import os
from typing import Any, Iterable

import numpy as np
import xarray as xr

__all__ = ["make_sample_field", "save_sample", "load_sample", "DEFAULT_REGION", "DEFAULT_STATS"]

# 研究区：好望角—厄加勒斯海区 20°S–50°S、10°E–35°E
DEFAULT_REGION = {
    "lat_min": -50.0,
    "lat_max": -20.0,
    "lon_min": 10.0,
    "lon_max": 35.0,
    "dlat": 0.5,
    "dlon": 0.5,
}

# 2025 年 CMEMS 域统计（来自 data/csv/compare_2025_fixed.csv，真实值）
DEFAULT_STATS = {
    "mean": 3.297,   # 平均波高 m
    "p90": 4.971,    # 90 分位 m
    "p95": 5.717,    # 95 分位 m
    "p99": 7.139,    # 99 分位 m
}

_G = 9.81


# ---------------------------------------------------------------------------
# 内部工具
# ---------------------------------------------------------------------------
def _smooth3(field: np.ndarray) -> np.ndarray:
    """对 (lat, lon) 二维场做一次 3x3 盒式平滑（边界用镜像填充）。"""
    padded = np.pad(field, 1, mode="reflect")
    out = np.zeros_like(field)
    for di in (-1, 0, 1):
        for dj in (-1, 0, 1):
            out += padded[1 + di : 1 + di + field.shape[0], 1 + dj : 1 + dj + field.shape[1]]
    return out / 9.0


def _bilinear_upsample(coarse: np.ndarray, n_lat: int, n_lon: int) -> np.ndarray:
    """把 (..., n_coarse_lat, n_coarse_lon) 的场双线性放大到 (n_lat, n_lon)。"""
    nt_lat, nt_lon = coarse.shape[-2:]
    xi = np.linspace(0.0, nt_lat - 1.0, n_lat)
    yi = np.linspace(0.0, nt_lon - 1.0, n_lon)
    i0 = np.clip(np.floor(xi).astype(int), 0, nt_lat - 2)
    wx = xi - i0
    j0 = np.clip(np.floor(yi).astype(int), 0, nt_lon - 2)
    wy = yi - j0
    rows = coarse[..., i0, :] * (1.0 - wx)[:, None] + coarse[..., i0 + 1, :] * wx[:, None]
    return rows[..., j0] * (1.0 - wy)[None, :] + rows[..., j0 + 1] * wy[None, :]


def _ar1_noise(rng: np.random.Generator, n_time: int, shape: tuple[int, int], phi: float = 0.75) -> np.ndarray:
    """时间上 AR(1)、空间上大尺度平滑的标准正态噪声，形状 (n_time, lat, lon)。

    天气系统（冷锋、气旋）的空间尺度约 1000 km，在 0.5° 网格上相当于十几到
    几十个格点。因此这里先在约 4° 的粗网格上生成随机场，再双线性放大到目标
    网格，使合成场呈现成片的天气尺度结构，而不是逐格点独立的噪点。
    """
    n_lat, n_lon = shape
    coarse_shape = (max(4, n_lat // 8), max(4, n_lon // 8))  # 约 4° 一个点
    n_tlat, n_tlon = coarse_shape

    series = np.empty((n_time, n_tlat, n_tlon), dtype=np.float64)
    prev = rng.normal(size=coarse_shape)
    series[0] = prev
    for t in range(1, n_time):
        eps = rng.normal(size=coarse_shape)
        prev = phi * prev + np.sqrt(1.0 - phi**2) * eps
        series[t] = prev

    smooth = _bilinear_upsample(series, n_lat, n_lon)
    # 叠加少量小尺度纹理（占 15% 方差），避免地图过于“糊”
    texture = rng.normal(size=(n_time, n_lat, n_lon))
    smooth = 0.85 * smooth / (smooth.std() + 1e-12) + 0.15 * texture / (texture.std() + 1e-12)
    smooth -= smooth.mean()
    smooth /= smooth.std() + 1e-12
    return smooth.astype(np.float32)


def _climatology(lat: np.ndarray, lon: np.ndarray) -> np.ndarray:
    """多年平均波高的空间型：南高北低 + 厄加勒斯流区增幅。"""
    lat2d, lon2d = np.meshgrid(lat, lon, indexing="ij")
    base = 2.35 + 0.030 * (np.abs(lat2d) - 35.0)          # 纬度越高（越靠南）浪越大
    agulhas = 0.55 * np.exp(-(((lon2d - 22.0) / 5.0) ** 2 + ((lat2d + 38.0) / 4.0) ** 2))
    east = 0.15 * np.exp(-((lon2d - 32.0) / 6.0) ** 2)
    return base + agulhas + east


def _storm_enhancement(rng: np.random.Generator, n_time: int, lat: np.ndarray, lon: np.ndarray, n_storm: int = 45) -> np.ndarray:
    """叠加若干“风暴过程”：时空高斯型增幅，制造连贯的极端海况区。

    真实海区的极端浪多由少数强天气过程造成，掩膜上应表现为成片、成段的
    极端区而非随机噪点，所以样本场也必须带这种事件结构。
    """
    n_lat, n_lon = lat.size, lon.size
    enh = np.ones((n_time, n_lat, n_lon), dtype=np.float32)
    lat_idx = np.arange(n_lat)
    lon_idx = np.arange(n_lon)
    for _ in range(n_storm):
        t0 = rng.integers(0, n_time)
        t_sigma = rng.uniform(2.0, 6.0)          # 过程持续 4—12 个时次
        i0 = rng.uniform(-0.2, 1.2); j0 = rng.uniform(-0.2, 1.2)
        i_sigma = rng.uniform(0.08, 0.25)         # 空间尺度（按格点比例）
        j_sigma = rng.uniform(0.12, 0.35)
        amp = rng.uniform(0.6, 1.8)
        t_idx = np.arange(n_time)
        w_t = amp * np.exp(-((t_idx - t0) ** 2) / (2.0 * t_sigma**2))
        w_s = np.exp(
            -((lat_idx[:, None] - i0 * n_lat) ** 2) / (2.0 * (i_sigma * n_lat) ** 2)
            -((lon_idx[None, :] - j0 * n_lon) ** 2) / (2.0 * (j_sigma * n_lon) ** 2)
        ).astype(np.float32)
        enh += w_t[:, None, None] * w_s[None, :, :]
    return enh


def calibrate_to_stats(
    field: np.ndarray,
    target_mean: float = DEFAULT_STATS["mean"],
    target_p95: float = DEFAULT_STATS["p95"],
    b_grid: Iterable[float] = tuple(np.arange(0.60, 1.601, 0.05)),
) -> tuple[np.ndarray, dict[str, float]]:
    """用单调幂变换 x -> c·x^b 把合成场校准到目标“均值 + P95”统计。

    同时匹配均值和 P95 两个目标，避免出现“均值对了但极端值太弱”的假场
    （那会让掩膜面积小得离谱，联调时看不出问题）。
    """
    values = np.asarray(field, dtype=np.float64).reshape(-1)
    values = values[np.isfinite(values) & (values > 0)]
    mean0 = float(values.mean())
    p95_0 = float(np.percentile(values, 95))
    ratio_target = target_p95 / target_mean

    best_b, best_err = 1.0, np.inf
    for b in b_grid:
        powered = values**b
        ratio = float(np.percentile(powered, 95)) / float(powered.mean())
        err = abs(ratio - ratio_target)
        if err < best_err:
            best_b, best_err = float(b), err
    powered_all = np.asarray(field, dtype=np.float64) ** best_b
    c = target_mean / float(np.nanmean(powered_all))
    calibrated = (c * powered_all).astype(np.float32)

    flat = calibrated[np.isfinite(calibrated)]
    achieved = {
        "b": best_b,
        "c": float(c),
        "mean": float(flat.mean()),
        "p90": float(np.percentile(flat, 90)),
        "p95": float(np.percentile(flat, 95)),
        "p99": float(np.percentile(flat, 99)),
        "max": float(flat.max()),
    }
    _ = (mean0, p95_0)  # 仅用于调试时可打印
    return calibrated, achieved


# ---------------------------------------------------------------------------
# 主生成函数
# ---------------------------------------------------------------------------
def make_sample_field(
    years: tuple[int, int] = (2016, 2025),
    region: dict[str, float] | None = None,
    step_days: int = 2,
    seed: int = 20261208,
    calibrate: bool = True,
) -> xr.Dataset:
    """生成统计特征与真实统计表一致的合成三维场。

    Parameters
    ----------
    years : (int, int)
        起止年份（含两端），默认 2016—2025（与 ``cmems_stats_yearly.csv`` 一致）。
    region : dict, optional
        研究区范围与网格间距，默认 :data:`DEFAULT_REGION`（0.5°）。
    step_days : int
        时间步长（天）。2 天一步可在 1827 个时次下把内存控制在约 70 MB。
    seed : int
        随机种子，保证可复现。
    calibrate : bool
        是否把波高场校准到 2025 年 CMEMS 的域统计。

    Returns
    -------
    xarray.Dataset
        变量：``swh`` 有效波高 (m)、``tp`` 谱峰周期 (s)、``wind`` 10 m 风速 (m/s)；
        维度：(time, lat, lon)。``attrs`` 中带 ``data_kind="synthetic_sample"`` 标记。
    """
    reg = {**DEFAULT_REGION, **(region or {})}
    lat = np.arange(reg["lat_min"], reg["lat_max"] + reg["dlat"] / 2, reg["dlat"], dtype=float)
    lon = np.arange(reg["lon_min"], reg["lon_max"] + reg["dlon"] / 2, reg["dlon"], dtype=float)
    time = np.arange(
        np.datetime64(f"{years[0]}-01-01"),
        np.datetime64(f"{years[1] + 1}-01-01"),
        np.timedelta64(step_days, "D"),
    )
    n_time = time.size
    rng = np.random.default_rng(seed)

    clim = _climatology(lat, lon).astype(np.float32)                     # (lat, lon)
    # 南半球冬季（6—8 月）浪大：峰值放在第 200 天左右
    doy = (time - time.astype("datetime64[Y]")).astype("timedelta64[D]").astype(float)
    seasonal = (1.0 + 0.20 * np.cos(2 * np.pi * (doy - 200.0) / 365.25)).astype(np.float32)

    # 天气尺度过程：对数正态倍乘，标准差 0.30 使尾部分位与参考统计表接近
    synoptic = np.exp(0.30 * _ar1_noise(rng, n_time, clim.shape, phi=0.75) - 0.30**2 / 2.0).astype(np.float32)
    storm = _storm_enhancement(rng, n_time, lat, lon)

    swh = clim[None, :, :] * seasonal[:, None, None] * synoptic * storm
    swh = np.clip(swh, 0.3, None).astype(np.float32)

    if calibrate:
        swh, achieved = calibrate_to_stats(swh)
    else:
        achieved = {}

    # 谱峰周期：与波高正相关（浪越大周期越长），并保留一定离散度
    tp_noise = _ar1_noise(rng, n_time, clim.shape, phi=0.6)
    tp = 7.2 + 0.62 * swh + 0.9 * tp_noise
    tp = np.clip(tp, 4.5, 18.0).astype(np.float32)

    # 10 m 风速：与波高强相关（充分成长海况）
    wind_noise = _ar1_noise(rng, n_time, clim.shape, phi=0.7)
    wind = 6.5 + 2.4 * swh + 1.5 * wind_noise
    wind = np.clip(wind, 0.0, 40.0).astype(np.float32)

    ds = xr.Dataset(
        data_vars={
            "swh": (("time", "lat", "lon"), swh,
                    {"long_name": "significant wave height", "units": "m"}),
            "tp": (("time", "lat", "lon"), tp,
                   {"long_name": "peak wave period", "units": "s"}),
            "wind": (("time", "lat", "lon"), wind,
                     {"long_name": "10m wind speed", "units": "m s-1"}),
        },
        coords={"time": time.astype("datetime64[ns]"), "lat": lat, "lon": lon},
        attrs={
            "data_kind": "synthetic_sample",
            "warning": "合成样本场，仅用于软件联调与演示，禁止用于论文/申报书结果",
            "region": f"{reg['lat_min']}~{reg['lat_max']}N, {reg['lon_min']}~{reg['lon_max']}E",
            "calibration_stats": str(achieved),
        },
    )
    return ds


def save_sample(ds: xr.Dataset, path: str) -> str:
    """把样本场存成 NetCDF（用 scipy 引擎，避免额外依赖 netCDF4）。"""
    directory = os.path.dirname(os.path.abspath(path))
    if directory:
        os.makedirs(directory, exist_ok=True)
    encoding = {name: {"dtype": "float32", "zlib": False} for name in ("swh", "tp", "wind") if name in ds}
    try:
        ds.to_netcdf(path, engine="scipy", encoding=encoding)
    except Exception:
        ds.to_netcdf(path, engine="scipy")
    return path


def load_sample(path: str, **kwargs: Any) -> xr.Dataset:
    """读取样本场；文件不存在时自动用 :func:`make_sample_field` 生成并保存。"""
    if os.path.exists(path):
        return xr.open_dataset(path)
    ds = make_sample_field(**kwargs)
    save_sample(ds, path)
    return ds
