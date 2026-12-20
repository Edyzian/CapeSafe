# -*- coding: utf-8 -*-
"""CMEMS WAVERYS 真实海浪数据访问层（B 组适配层）。

数据包：``CapeSafe_CMEMS海浪_2016-2025``（A 组 2026-12-08 交付）
------------------------------------------------------------------
* ``data/raw/cmems_wave_YYYY.nc``：2016—2025 十个分年文件，每文件 1464 个时次；
* 维度：``time``（UTC 00/06/12/18，共 14612 时次）、``latitude``（61）、``longitude``（51）；
* 区域：30°S—42°S、15°E—25°E，0.2° 网格；海上格点 2337，陆地格点 774（陆地全 NaN）；
* 变量：``swh`` 有效波高（m）、``mwp`` 平均周期 Tm02（s）、``mwd`` 平均波向（来向，
  0°=北、顺时针）。

为什么需要这一层
----------------
1. A 组尚未交付 ``core/data.py``；本模块先提供**只读**访问，A 组接口到位后可整体替换；
2. Windows 中文路径下 netCDF4 库会报 “No such file or directory”，本模块固定使用
   ``h5netcdf``（底层 h5py）引擎，可正常读取中文路径；
3. 统一做变量映射、float32 转换、月份切片与内存缓存，避免界面层重复读盘。

读取约定（与 A 组交接说明一致）
------------------------------
* 缺测保留 NaN，**不填 0**；陆地格点恒为 NaN；
* 分位数必须沿**完整时间轴**逐格点计算，不能用月平均场或全域汇总分位数代替；
* ``mwp`` 是 Tm02，**不能当峰值周期 Tp** 或 ERA5 的 Tm-1 使用；
* ``mwd`` 是来向，做平均/插值必须先转成 sin/cos 分量（圆统计）。

典型用法
--------
>>> from core import cmems
>>> cmems.data_root()
>>> cmems.available_years()
>>> field, meta = cmems.monthly_mean(2025, 7)      # 界面①用
>>> values, times = cmems.month_slice(2025, 7)     # 界面②逐时次用
"""

from __future__ import annotations

import glob
import os
from typing import Any

import numpy as np
import xarray as xr

__all__ = [
    "data_root",
    "raw_dir",
    "aux_dir",
    "available_years",
    "available_months",
    "grid",
    "ocean_mask",
    "aux_stats",
    "month_slice",
    "monthly_mean",
    "load_series",
    "load_cached_thresholds",
    "cache_dir",
    "VARIABLE_INFO",
]

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

#: 数据包位置：优先环境变量 ``CAPESAFE_CMEMS_DIR``，其次常见路径
#: 数据包位置查找顺序：环境变量 > 项目内置数据（便携版）> 开发机历史路径。
#: 便携版把数据包放在 ``capesafe/data/CapeSafe_CMEMS海浪_2016-2025``，
#: 因此项目内置路径优先，保证换电脑后不会误用其它机器上的同名路径。
DEFAULT_ROOTS = (
    os.path.join(PROJECT_ROOT, "data", "CapeSafe_CMEMS海浪_2016-2025"),
    os.path.join(PROJECT_ROOT, "data", "cmems_wave"),
    os.path.join(PROJECT_ROOT, "data", "raw"),
    r"C:\Users\军婷\Desktop\CapeSafe_CMEMS海浪_2016-2025",
    r"E:\大创\data\CapeSafe_CMEMS海浪_2016-2025",
)
ENV_VAR = "CAPESAFE_CMEMS_DIR"

#: 变量含义（报告/界面标签用）
VARIABLE_INFO = {
    "swh": {"label": "有效波高", "unit": "m", "name_cn": "有效波高 Hs", "long_name": "Spectral significant wave height (Hm0)"},
    "mwp": {"label": "平均周期(Tm02)", "unit": "s", "name_cn": "平均周期 Tm02", "long_name": "Spectral moments (0,2) wave period (Tm02)"},
    "mwd": {"label": "平均波向", "unit": "°", "name_cn": "平均波向（来向）", "long_name": "Mean wave direction from (Mdir)"},
}

_CACHE: dict[str, Any] = {}


# ---------------------------------------------------------------------------
# 路径与文件
# ---------------------------------------------------------------------------
def data_root(refresh: bool = False) -> str:
    """返回数据包根目录（含 ``data/raw`` 的那一层）。

    Raises
    ------
    FileNotFoundError
        所有候选路径都不存在时，提示用环境变量 ``CAPESAFE_CMEMS_DIR`` 指定。
    """
    if not refresh and "root" in _CACHE:
        return _CACHE["root"]
    candidates = []
    env = os.environ.get(ENV_VAR)
    if env:
        candidates.append(env)
    candidates.extend(DEFAULT_ROOTS)
    for candidate in candidates:
        if candidate and os.path.isdir(os.path.join(candidate, "data", "raw")):
            _CACHE["root"] = candidate
            return candidate
    raise FileNotFoundError(
        "找不到 CMEMS 海浪数据包（需要包含 data/raw/cmems_wave_YYYY.nc）。"
        f"请把数据包放到 {os.path.join(PROJECT_ROOT, 'data')} 下，"
        f"或设置环境变量 {ENV_VAR} 指向数据包根目录。"
    )


def raw_dir() -> str:
    return os.path.join(data_root(), "data", "raw")


def aux_dir() -> str:
    return os.path.join(data_root(), "data", "out")


def cache_dir() -> str:
    """项目缓存目录（保存阈值 npz），不存在则创建。"""
    directory = os.path.join(PROJECT_ROOT, "cache")
    os.makedirs(directory, exist_ok=True)
    return directory


def available_years() -> list[int]:
    """数据包里实际存在的年份（由文件名解析，升序）。"""
    pattern = os.path.join(raw_dir(), "cmems_wave_*.nc")
    years = []
    for path in glob.glob(pattern):
        stem = os.path.splitext(os.path.basename(path))[0]
        try:
            years.append(int(stem.rsplit("_", 1)[-1]))
        except ValueError:
            continue
    return sorted(set(years))


def available_months(year: int | None = None) -> list[tuple[int, int]]:
    """可选的 (年, 月) 组合；``year`` 为空时返回全部年份的 12 个月。"""
    years = [year] if year is not None else available_years()
    return [(y, m) for y in years for m in range(1, 13)]


def year_file(year: int) -> str:
    """某年的原始文件路径；不存在时抛 FileNotFoundError。"""
    path = os.path.join(raw_dir(), f"cmems_wave_{int(year)}.nc")
    if not os.path.exists(path):
        raise FileNotFoundError(
            f"没有 {year} 年的数据文件：{path}；可用年份：{available_years()}"
        )
    return path


# ---------------------------------------------------------------------------
# 打开与读取
# ---------------------------------------------------------------------------
def _open_dataset(path: str) -> xr.Dataset:
    """打开 NetCDF 文件，优先 h5netcdf（支持中文路径），netCDF4 作后备。"""
    errors = []
    for engine in ("h5netcdf", "netcdf4", None):
        try:
            return xr.open_dataset(path, engine=engine)
        except Exception as exc:  # noqa: BLE001 - 逐个引擎尝试，最后统一报错
            errors.append(f"{engine}: {type(exc).__name__}: {exc}")
    raise OSError(
        "无法读取 NetCDF 文件（中文路径下 netCDF4 常报 FileNotFoundError）。"
        "请安装 h5py/h5netcdf：pip install h5py h5netcdf。\n"
        f"文件：{path}\n尝试记录：\n" + "\n".join(errors)
    )


def grid() -> dict[str, np.ndarray]:
    """返回经纬度坐标（升序），形状约定为 (latitude, longitude)。"""
    if "grid" in _CACHE:
        return _CACHE["grid"]
    path = year_file(available_years()[0])
    with _open_dataset(path) as ds:
        lat = np.asarray(ds["latitude"].values, dtype=float)
        lon = np.asarray(ds["longitude"].values, dtype=float)
    order_lat = np.argsort(lat)
    order_lon = np.argsort(lon)
    result = {
        "lat": lat[order_lat],
        "lon": lon[order_lon],
        "lat_order": order_lat,
        "lon_order": order_lon,
        "shape": (lat.size, lon.size),
    }
    _CACHE["grid"] = result
    return result


def _read_variable(year: int, var: str) -> tuple[np.ndarray, np.ndarray]:
    """读某年某变量的完整序列，返回 (values float32 (time, lat, lon), times)。"""
    if var not in VARIABLE_INFO:
        raise KeyError(f"不支持的变量 {var!r}，可用：{list(VARIABLE_INFO)}")
    path = year_file(year)
    with _open_dataset(path) as ds:
        if var not in ds:
            raise KeyError(f"{path} 中没有变量 {var!r}，实际有 {list(ds.data_vars)}")
        values = np.asarray(ds[var].values, dtype=np.float32)
        times = np.asarray(ds["time"].values).astype("datetime64[ns]")
    return values, times


def month_slice(year: int, month: int, var: str = "swh") -> tuple[np.ndarray, np.ndarray]:
    """取某年某月的完整时间序列（不压缩时间维）。

    Returns
    -------
    (values, times)
        values 形状 (nt, lat, lon)，float32，缺测为 NaN；
        times 为该月的 np.datetime64[ns] 数组。
    """
    month = int(month)
    if not 1 <= month <= 12:
        raise ValueError(f"month 必须在 1—12 之间，收到 {month}")
    key = ("month_slice", int(year), month, var)
    if key in _CACHE:
        values, times = _CACHE[key]
        return values.copy(), times.copy()

    values, times = _read_variable(int(year), var)
    lat_order = grid()["lat_order"]
    lon_order = grid()["lon_order"]
    values = values[:, lat_order, :][:, :, lon_order]

    months = times.astype("datetime64[M]").astype(int) % 12 + 1
    selection = np.where(months == month)[0]
    if selection.size == 0:
        raise ValueError(f"{year} 年 {month} 月没有数据时次")
    selected_values = values[selection]
    selected_times = times[selection]
    _CACHE[key] = (selected_values, selected_times)
    return selected_values.copy(), selected_times.copy()


def monthly_mean(year: int, month: int, var: str = "swh") -> tuple[np.ndarray, dict[str, Any]]:
    """某年某月的月平均二维场（界面①时间滑块用）。

    Returns
    -------
    (field, meta)
        field 形状 (lat, lon)，缺测保持 NaN；
        meta 含 label/unit/年月/时次数/有效格点数。
    """
    values, times = month_slice(year, month, var=var)
    with np.errstate(invalid="ignore"):
        import warnings

        with warnings.catch_warnings():
            warnings.simplefilter("ignore", RuntimeWarning)  # 陆地格点全 NaN 属正常
            field = np.nanmean(values, axis=0)
    meta = {
        "year": int(year),
        "month": int(month),
        "var": var,
        "label": VARIABLE_INFO[var]["label"],
        "unit": VARIABLE_INFO[var]["unit"],
        "n_time": int(times.size),
        "time_start": str(times[0])[:16],
        "time_end": str(times[-1])[:16],
        "n_valid_cells": int(np.isfinite(field).sum()),
        "note": "月平均仅用于地图，不得用于 P95/P99 计算",
    }
    return field, meta


def load_series(years: Any = None, var: str = "swh", dtype: Any = np.float32) -> tuple[np.ndarray, np.ndarray]:
    """按年份顺序拼接多年序列，形状 (time, lat, lon)。

    注意：2016—2025 全量 swh 为 14612×61×51 ≈ 182 MB（float32），
    这是计算逐格点分位数的必需内存，界面层不要每次调用。
    """
    selected = available_years() if years is None else sorted(int(y) for y in years)
    chunks: list[np.ndarray] = []
    times: list[np.ndarray] = []
    for year in selected:
        values, year_times = _read_variable(year, var)
        lat_order = grid()["lat_order"]
        lon_order = grid()["lon_order"]
        values = values[:, lat_order, :][:, :, lon_order]
        chunks.append(values.astype(dtype, copy=False))
        times.append(year_times)
    return np.concatenate(chunks, axis=0), np.concatenate(times, axis=0)


# ---------------------------------------------------------------------------
# 辅助统计场（A 组预计算，只用于校验，不代替独立计算）
# ---------------------------------------------------------------------------
def aux_stats() -> dict[str, np.ndarray]:
    """读取 ``data/out/cmems_stats_grids.nc`` 的逐格点辅助场。

    Returns
    -------
    dict
        键：``hs_mean``、``hs_p90``、``hs_p95``、``hs_p99``、``exceed_frac``、
        ``ocean``；值为 (lat, lon) 数组。文件不存在时返回空 dict。
    """
    if "aux" in _CACHE:
        return _CACHE["aux"]
    path = os.path.join(aux_dir(), "cmems_stats_grids.nc")
    if not os.path.exists(path):
        _CACHE["aux"] = {}
        return {}
    with _open_dataset(path) as ds:
        result = {}
        lat = np.asarray(ds["latitude"].values, dtype=float)
        lon = np.asarray(ds["longitude"].values, dtype=float)
        lat_order = np.argsort(lat)
        lon_order = np.argsort(lon)
        for name in ds.data_vars:
            values = np.asarray(ds[name].values)
            result[name] = values[np.ix_(lat_order, lon_order)]
    _CACHE["aux"] = result
    return result


def ocean_mask() -> np.ndarray:
    """海面有效格点掩膜 (lat, lon)，bool。

    优先用 A 组辅助场的 ``ocean`` 变量；没有时用 2016 年 swh 是否有有效值推断。
    """
    if "ocean" in _CACHE:
        return _CACHE["ocean"]
    aux = aux_stats()
    if "ocean" in aux:
        mask = np.asarray(aux["ocean"]) > 0.5
    else:
        values, _ = _read_variable(available_years()[0], "swh")
        lat_order = grid()["lat_order"]
        lon_order = grid()["lon_order"]
        mask = np.isfinite(values[0][np.ix_(lat_order, lon_order)])
    _CACHE["ocean"] = mask
    return mask


def land_fraction() -> float:
    """陆地格点占比（该数据包约 24.88%）。"""
    return float(1.0 - np.mean(ocean_mask()))


# ---------------------------------------------------------------------------
# 预计算阈值缓存
# ---------------------------------------------------------------------------
THRESHOLD_CACHE = "thresholds_cmems_2016_2025.npz"


def load_cached_thresholds(path: str | None = None) -> dict[str, Any]:
    """读取 ``scripts/precompute_real.py`` 生成的逐格点阈值缓存。

    Returns
    -------
    dict
        键：``lat``、``lon``、``thr95``、``thr99``、``exceed95``、``events95``、
        ``exceed99``、``events99``、``years`` 等；文件不存在时抛 FileNotFoundError
        并提示先运行 ``python scripts/precompute_real.py``。
    """
    target = path or os.path.join(cache_dir(), THRESHOLD_CACHE)
    if not os.path.exists(target):
        raise FileNotFoundError(
            f"缺少阈值缓存 {target}；请先运行：python scripts/precompute_real.py"
        )
    with np.load(target, allow_pickle=True) as data:
        result = {key: data[key] for key in data.files}
    for key in ("lat", "lon", "thr95", "thr99", "exceed95", "events95", "exceed99", "events99"):
        if key not in result:
            raise KeyError(f"阈值缓存 {target} 缺少字段 {key}")
    return result
