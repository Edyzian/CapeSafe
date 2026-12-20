# -*- coding: utf-8 -*-
"""CMEMS 海浪/风场数据适配层（B 组算法接口 → 项目 core.data 读盘层）。

为什么要有这一层
----------------
B 组 ``core/api.py`` 原本依赖 B 组自带的 ``core/cmems.py`` 直接读
``data/raw/cmems_wave_YYYY.nc``；队长整合时要求「全站只保留一处读盘」，
因此本模块不再自己读分年文件，而是把 B 组接口转接到 :mod:`core.data`。

对外接口与 B 组原版保持一致（api.py 无需改动即可工作）：

======================  ====================================================
函数                     说明
======================  ====================================================
data_root / raw_dir     数据位置
available_years/months  可选年月
month_slice             某年月逐时次海浪序列
monthly_mean            某年月月平均场
grid                    经纬度网格
ocean_mask / aux_stats  海陆掩膜、A 组辅助场
load_cached_thresholds  逐格点 P95/P99 阈值缓存（npz）
======================  ====================================================

新增（12-09 整合十年风浪清洁数据后）：

- :func:`wind_slice`：某年月逐时次 10 m 风速，来自
  ``data/clean/capesafe_clean_2016_2025.nc``；文件不存在时返回 ``None``，
  由调用方按「缺风」处理（**严禁把缺风当 0 m/s**）。

口径
----
* 海浪：CMEMS WAVERYS，``swh`` (m)、``mwp`` (Tm02, s)、``mwd`` (°，来向)；
* 风场：ERA5 10 m 风，已双线性插值到 0.2° 海浪网格，``wind_speed`` = √(u10²+v10²)；
* 缺测保持 NaN，不填零；陆地格点恒为 NaN。
"""

from __future__ import annotations

import os
from typing import Any

import numpy as np
import xarray as xr

from core import data as _data

__all__ = [
    "data_root",
    "raw_dir",
    "aux_dir",
    "cache_dir",
    "available_years",
    "available_months",
    "year_file",
    "grid",
    "ocean_mask",
    "aux_stats",
    "month_slice",
    "monthly_mean",
    "load_series",
    "wind_available",
    "wind_slice",
    "clean_path",
    "load_cached_thresholds",
    "VARIABLE_INFO",
    "THRESHOLD_CACHE",
    "CLEAN_FILENAME",
]

PROJECT_ROOT = str(_data.PROJECT_ROOT)

#: 变量含义（报告/界面标签用）
VARIABLE_INFO = {
    "swh": {
        "label": "有效波高",
        "unit": "m",
        "name_cn": "有效波高 Hs",
        "long_name": "Spectral significant wave height (Hm0)",
    },
    "mwp": {
        "label": "平均周期(Tm02)",
        "unit": "s",
        "name_cn": "平均周期 Tm02",
        "long_name": "Spectral moments (0,2) wave period (Tm02)",
    },
    "mwd": {
        "label": "平均波向",
        "unit": "°",
        "name_cn": "平均波向（来向）",
        "long_name": "Mean wave direction from (Mdir)",
    },
}

#: 预计算阈值缓存文件名（B 组 precompute_real.py 生成）
THRESHOLD_CACHE = "thresholds_cmems_2016_2025.npz"

#: 十年风浪清洁数据（A 组 12-09 交付）
CLEAN_FILENAME = "capesafe_clean_2016_2025.nc"


# ---------------------------------------------------------------------------
# 路径
# ---------------------------------------------------------------------------
def data_root(refresh: bool = False) -> str:
    """数据包根目录（含 ``cmems_wave_YYYY.nc`` 的那一层）。"""
    if refresh:
        _data.refresh()
    return str(_data.data_root())


def raw_dir() -> str:
    """分年海浪文件目录。"""
    return str(_data.PROJECT_ROOT / "data" / "raw")


def aux_dir() -> str:
    """A 组预计算统计目录。"""
    return str(_data.PROJECT_ROOT / "data" / "out")


def cache_dir() -> str:
    """项目缓存目录（阈值 npz 放这里），不存在则创建。"""
    directory = _data.PROJECT_ROOT / "cache"
    directory.mkdir(parents=True, exist_ok=True)
    return str(directory)


def clean_path() -> str | None:
    """十年风浪清洁数据路径；不存在返回 None。"""
    base = _data.PROJECT_ROOT / "data" / "clean"
    candidate = base / CLEAN_FILENAME
    if candidate.is_file():
        return str(candidate)
    if base.is_dir():
        for path in sorted(base.glob("*.nc")):
            return str(path)
    return None


# ---------------------------------------------------------------------------
# 年月与文件
# ---------------------------------------------------------------------------
def available_years() -> list[int]:
    """数据包里实际存在的年份（升序）。"""
    return _data.available_years()


def available_months(year: int | None = None) -> list[tuple[int, int]]:
    """可选的 (年, 月) 组合；``year`` 为空时返回全部年份的 12 个月。"""
    years = [int(year)] if year is not None else available_years()
    return [(y, m) for y in years for m in range(1, 13)]


def year_file(year: int) -> str:
    """某年的分年文件路径；不存在时抛 FileNotFoundError。"""
    return str(_data.field_path(year))


# ---------------------------------------------------------------------------
# 网格与场
# ---------------------------------------------------------------------------
def grid() -> dict[str, np.ndarray]:
    """返回经纬度坐标（升序，均已排序，因此 order 为恒等映射）。"""
    info = _data.grid()
    lat = np.asarray(info["lat"], dtype=float)
    lon = np.asarray(info["lon"], dtype=float)
    return {
        "lat": lat,
        "lon": lon,
        "lat_order": np.arange(lat.size),
        "lon_order": np.arange(lon.size),
        "shape": (lat.size, lon.size),
    }


def _circular_mean(angles: np.ndarray) -> np.ndarray:
    """沿时间轴对角度（度）做圆平均；全缺测格点返回 NaN。"""
    radians = np.deg2rad(np.asarray(angles, dtype=float))
    valid = np.isfinite(radians)
    count = valid.sum(axis=0)
    sum_sin = np.where(valid, np.sin(radians), 0.0).sum(axis=0)
    sum_cos = np.where(valid, np.cos(radians), 0.0).sum(axis=0)
    with np.errstate(invalid="ignore", divide="ignore"):
        mean_angle = np.rad2deg(np.arctan2(sum_sin / count, sum_cos / count)) % 360.0
    return np.where(count > 0, mean_angle, np.nan)


def month_slice(year: int, month: int, var: str = "swh") -> tuple[np.ndarray, np.ndarray]:
    """某年某月的逐时次序列 ``(values (nt, lat, lon) float32, times)``。"""
    values, times = _data.month_slice(year, month, var=var)
    return np.asarray(values, dtype=np.float32), np.asarray(times)


def monthly_mean(year: int, month: int, var: str = "swh") -> tuple[np.ndarray, dict[str, Any]]:
    """某年某月的月平均二维场 ``(field (lat, lon), meta)``。

    优先读预计算缓存（``cache/monthly_fields.npz``），没有则现算。
    """
    import calendar

    from core import cache_store

    cached = cache_store.monthly_field(int(year), int(month), var)
    if cached is not None:
        info = VARIABLE_INFO[var]
        days = calendar.monthrange(int(year), int(month))[1]
        meta = {
            "year": int(year),
            "month": int(month),
            "var": var,
            "label": info["label"],
            "unit": info["unit"],
            "n_time": 4 * days,
            "time_start": f"{int(year):04d}-{int(month):02d}-01 00:00",
            "time_end": f"{int(year):04d}-{int(month):02d}-{days:02d} 18:00",
            "n_valid_cells": int(np.isfinite(cached).sum()),
            "note": "月平均仅用于地图，不得用于 P95/P99 计算（缓存）",
        }
        return np.asarray(cached, dtype=float), meta

    values, times = month_slice(year, month, var)
    with np.errstate(invalid="ignore"):
        import warnings

        with warnings.catch_warnings():
            warnings.simplefilter("ignore", RuntimeWarning)
            field = _circular_mean(values) if var == "mwd" else np.nanmean(values, axis=0)
    info = VARIABLE_INFO[var]
    meta = {
        "year": int(year),
        "month": int(month),
        "var": var,
        "label": info["label"],
        "unit": info["unit"],
        "n_time": int(times.size),
        "time_start": str(times[0])[:16],
        "time_end": str(times[-1])[:16],
        "n_valid_cells": int(np.isfinite(field).sum()),
        "note": "月平均仅用于地图，不得用于 P95/P99 计算",
    }
    return np.asarray(field, dtype=float), meta


def load_series(
    years: Any = None, var: str = "swh", dtype: Any = np.float32
) -> tuple[np.ndarray, np.ndarray]:
    """按年份顺序拼接多年序列，形状 ``(time, lat, lon)``。

    注意：2016—2025 全量 swh 约 182 MB（float32），这是逐格点分位数的必需内存；
    阈值已预计算在 :func:`load_cached_thresholds`，界面层不要每次调用。
    """
    selected = available_years() if years is None else sorted(int(y) for y in years)
    chunks: list[np.ndarray] = []
    times: list[np.ndarray] = []
    for year in selected:
        with _data.open_year(year) as dataset:
            data = dataset[var]
            dims = ("time", "latitude", "longitude")
            if all(dim in data.dims for dim in dims):
                data = data.transpose(*dims)
            chunks.append(np.asarray(data.values, dtype=dtype))
            times.append(np.asarray(dataset["time"].values).astype("datetime64[ns]"))
    if not chunks:
        raise FileNotFoundError("数据包为空，无法拼接多年序列。")
    return np.concatenate(chunks, axis=0), np.concatenate(times, axis=0)


# ---------------------------------------------------------------------------
# 风场（十年清洁数据）
# ---------------------------------------------------------------------------
def wind_available() -> bool:
    """是否找到十年风浪清洁数据（有风场）。"""
    return clean_path() is not None


def _clean_coords(dataset: xr.Dataset) -> tuple[str, str, str]:
    """返回 clean 文件里的 (时间, 纬度, 经度) 坐标名。"""
    time_dim = "time"
    lat_name = "latitude" if "latitude" in dataset.coords else "lat"
    lon_name = "longitude" if "longitude" in dataset.coords else "lon"
    return time_dim, lat_name, lon_name


def wind_slice(year: int, month: int) -> tuple[np.ndarray | None, np.ndarray | None]:
    """某年某月的逐时次 10 m 风速 ``(values (nt, lat, lon), times)``。

    风速 = √(u10² + v10²)。清洁数据里已存 ``wind_speed`` 时直接取；
    文件不存在时返回 ``(None, None)``，调用方按缺风处理（不做零填充）。
    """
    path = clean_path()
    if path is None:
        return None, None

    with _data._open_dataset(path) as dataset:  # noqa: SLF001 - 同项目内部复用
        time_dim, lat_name, lon_name = _clean_coords(dataset)
        if "wind_speed" in dataset:
            wind = dataset["wind_speed"]
        elif {"u10", "v10"} <= set(dataset.data_vars):
            wind = np.sqrt(dataset["u10"] ** 2 + dataset["v10"] ** 2)
        else:
            return None, None

        selection = wind.sel(time=f"{int(year):04d}-{int(month):02d}")
        if selection.sizes.get(time_dim, 0) == 0:
            return None, None
        cube = np.asarray(
            selection.transpose(time_dim, lat_name, lon_name).values, dtype=np.float32
        )
        times = np.asarray(selection[time_dim].values).astype("datetime64[ns]")
        lat_axis = np.asarray(selection[lat_name].values, dtype=float)
        lon_axis = np.asarray(selection[lon_name].values, dtype=float)

    lat_order = np.argsort(lat_axis)
    lon_order = np.argsort(lon_axis)
    cube = cube[:, lat_order, :][:, :, lon_order]
    return cube, times


# ---------------------------------------------------------------------------
# 海陆掩膜、辅助场与阈值缓存
# ---------------------------------------------------------------------------
def aux_stats() -> dict[str, np.ndarray]:
    """A 组逐格点辅助场：``hs_mean``/``hs_p90``/``hs_p95``/``hs_p99``/``exceed_frac``/``ocean``。"""
    return _data.stats_fields()


def ocean_mask() -> np.ndarray:
    """海上有效格点掩膜 ``(lat, lon)`` bool。"""
    return _data.ocean_mask()


def land_fraction() -> float:
    """陆地格点占比（本数据包约 24.88%）。"""
    return float(1.0 - np.mean(ocean_mask()))


def load_cached_thresholds(path: str | None = None) -> dict[str, Any]:
    """读取逐格点 P95/P99 阈值缓存（``scripts/precompute_real.py`` 生成）。"""
    target = path or os.path.join(cache_dir(), THRESHOLD_CACHE)
    if not os.path.exists(target):
        raise FileNotFoundError(
            f"缺少阈值缓存 {target}；请确认 cache/{THRESHOLD_CACHE} 已随项目提供。"
        )
    with np.load(target, allow_pickle=True) as data:
        result = {key: data[key] for key in data.files}
    for key in ("lat", "lon", "thr95", "thr99", "exceed95", "events95", "exceed99", "events99"):
        if key not in result:
            raise KeyError(f"阈值缓存 {target} 缺少字段 {key}")
    return result
