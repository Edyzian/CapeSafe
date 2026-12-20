# -*- coding: utf-8 -*-
"""CapeSafe 数据访问层：好望角海域海浪再分析（A 组数据 → 界面层）。

数据来源
--------
CMEMS WAVERYS 全球海浪再分析（``GLOBAL_MULTIYEAR_WAV_001_032``），
2016—2025 年每年一个 nc 文件，覆盖 30°S—42°S、15°E—25°E：

- ``swh``：有效波高 Hm0，m；
- ``mwp``：平均周期 Tm02，s（**不是**峰值周期 Tp，也不是 ERA5 的 Tm-1）；
- ``mwd``：平均波向（来向），度，0° 为正北、顺时针增加。

网格 61×51、约 0.2°，时间步长 6 h（每日 00/06/12/18 UTC）。陆地格点为 NaN，
约 25%，**不填零**。

兼容的数据包布局
----------------
本模块自动探测下列任一布局，A 组 12-08 群共享包与 12-09 好望角数据包都能直接用：

1. ``<root>/cmems_wave_YYYY.nc``（C 组便携版 ``data/raw``）；
2. ``<root>/data/raw/cmems_wave_YYYY.nc``（A 组 12-08 包）；
3. ``<root>/01_海浪_CMEMS/YYYY/cmems_wave_YYYY.nc``（A 组 12-09 数据包）。

``<root>`` 按以下顺序查找：环境变量 ``CAPESAFE_DATA_DIR`` → 项目的 ``data/`` →
项目根目录（整包解压进项目时）。

对外接口
--------
=======================  ====================================================
函数                     用途
=======================  ====================================================
:func:`load_field`       某年某月的月平均二维场 ``(lat, lon, values)``（页面①）
:func:`month_slice`      某年某月的逐时次序列 ``(values, times)``（页面②）
:func:`ocean_mask`       海面有效格点掩膜（页面②③④统计分母）
:func:`stats_fields`     A 组预计算辅助场（hs_p95 等，用于校验）
:func:`data_status`      数据状态，供侧边栏显示
:func:`available_years`  数据包实际存在的年份
=======================  ====================================================

注意事项
--------
* Windows 下 netCDF4 打不开含中文的路径（报 FileNotFoundError）。本模块检测到
  非 ASCII 路径时，会把文件暂存到纯英文目录再读：优先系统临时目录；不可写时
  退到项目最近的纯英文上级目录（如 ``D:/work/Gao/.capesafe_staging``）。暂存
  副本按源路径哈希命名并在多次运行间复用，不每次读盘都复制；
* 月平均场只用于地图浏览；P95/P99 必须沿完整时间轴逐格点计算
  （见 :func:`month_slice`），不能用月平均场代替。
"""

from __future__ import annotations

import calendar
import hashlib
import os
import shutil
import tempfile
import warnings
from collections.abc import Generator
from contextlib import contextmanager
from functools import lru_cache
from pathlib import Path
from typing import Any

import numpy as np
import xarray as xr

#: 项目根目录（app.py 所在目录）
PROJECT_ROOT = Path(__file__).resolve().parent.parent

#: 用环境变量指定数据包位置（换电脑/数据不在项目内时使用）
ENV_VAR = "CAPESAFE_DATA_DIR"

#: 数据年份范围
YEARS = tuple(range(2016, 2026))

#: 时间间隔（小时），数据包已重采样为每日 4 个时次
TIME_STEP_HOURS = 6

#: 变量元信息（界面标签、单位、色标、小数位）
VARIABLES: dict[str, dict[str, Any]] = {
    "swh": {
        "label": "有效波高",
        "unit": "m",
        "name_cn": "有效波高 Hs",
        "colorscale": "Viridis",
        "decimals": 2,
    },
    "mwp": {
        "label": "平均周期",
        "unit": "s",
        "name_cn": "平均周期 Tm02",
        "colorscale": "Plasma",
        "decimals": 2,
    },
    "mwd": {
        "label": "波向",
        "unit": "°",
        "name_cn": "平均波向（来向）",
        "colorscale": "Twilight",
        "decimals": 0,
    },
}


# ---------------------------------------------------------------------------
# 数据包定位
# ---------------------------------------------------------------------------
def _collect(root: Path) -> dict[int, Path]:
    """在 ``root`` 下按几种常见布局找分年文件，返回 ``{year: path}``。"""
    patterns = (
        "cmems_wave_*.nc",
        "data/raw/cmems_wave_*.nc",
        "01_海浪_CMEMS/*/cmems_wave_*.nc",
        "*/*/cmems_wave_*.nc",
    )
    found: dict[int, Path] = {}
    for pattern in patterns:
        for path in sorted(root.glob(pattern)):
            try:
                year = int(path.stem.rsplit("_", 1)[-1])
            except ValueError:
                continue
            # 先命中的布局优先（不受更宽松的 pattern 覆盖）
            found.setdefault(year, path)
    return found


@lru_cache(maxsize=1)
def _scan() -> tuple[Path | None, dict[int, Path], tuple[str, ...]]:
    """扫描候选目录，返回 ``(数据根, {年: 文件}, 尝试过的目录)``。"""
    candidates: list[Path] = []
    env = os.environ.get(ENV_VAR)
    if env:
        candidates.append(Path(env))
    candidates.extend(
        [
            PROJECT_ROOT / "data",
            PROJECT_ROOT / "data" / "raw",
            PROJECT_ROOT / "好望角数据包_2016-2025",
            PROJECT_ROOT,
        ]
    )

    tried: list[str] = []
    for candidate in candidates:
        if not candidate.is_dir():
            continue
        tried.append(str(candidate))
        files = _collect(candidate)
        if files:
            return candidate, files, tuple(tried)
    return None, {}, tuple(tried)


def refresh() -> None:
    """清空探测缓存（换了数据包位置后调用）。"""
    _scan.cache_clear()
    _grid.cache_clear()
    _ocean_mask_cached.cache_clear()
    _stats_fields_cached.cache_clear()


def data_root() -> Path:
    """返回数据包根目录；找不到时抛 :class:`FileNotFoundError`（中文提示）。"""
    root, files, tried = _scan()
    if root is None or not files:
        paths = "\n".join(f"  - {item}" for item in tried) or "  （无可用目录）"
        raise FileNotFoundError(
            "找不到海浪数据文件（需要 cmems_wave_YYYY.nc）。\n"
            f"已查找过的目录：\n{paths}\n"
            "请把 A 组数据包解压到项目的 data/ 下，或设置环境变量 "
            f"{ENV_VAR} 指向数据包根目录。"
        )
    return root


def available_years() -> list[int]:
    """数据包实际存在的年份（升序）。"""
    return sorted(_scan()[1])


def field_path(year: int) -> Path:
    """返回某年的 nc 文件路径；不存在时抛 :class:`FileNotFoundError`。"""
    files = _scan()[1]
    target = int(year)
    if target in files:
        return files[target]
    raise FileNotFoundError(
        f"没有 {target} 年的海浪数据文件；数据包现有年份：{sorted(files) or '无'}。"
        "请检查数据包是否完整解压。"
    )


def grid() -> dict[str, np.ndarray]:
    """返回经纬度坐标（升序）与网格形状。"""
    return _grid()


@lru_cache(maxsize=1)
def _grid() -> dict[str, np.ndarray]:
    years = available_years()
    if not years:
        raise FileNotFoundError("数据包为空，无法读取经纬度网格。")
    with open_year(years[0]) as dataset:
        lat = np.asarray(dataset["latitude"].values, dtype=float)
        lon = np.asarray(dataset["longitude"].values, dtype=float)
    return {
        "lat": lat[np.argsort(lat)],
        "lon": lon[np.argsort(lon)],
        "shape": (lat.size, lon.size),
    }


# ---------------------------------------------------------------------------
# 打开文件（含中文路径兼容）
# ---------------------------------------------------------------------------
def _is_ascii_path(path: Path) -> bool:
    try:
        str(path).encode("ascii")
    except UnicodeEncodeError:
        return False
    return True


def _is_writable_dir(path: Path) -> bool:
    try:
        path.mkdir(parents=True, exist_ok=True)
        probe = path / f".capesafe-probe-{os.getpid()}"
        probe.write_bytes(b"")
        probe.unlink()
    except OSError:
        return False
    return True


@lru_cache(maxsize=1)
def _staging_root() -> Path:
    """挑一个可写且路径为纯 ASCII 的暂存目录（netCDF4 打不开中文路径）。

    顺序：系统临时目录 → Windows / ProgramData / Public 下的临时子目录 →
    项目自身或最近的纯英文上级目录下的 ``.capesafe_staging``。
    若程序位于中文路径且系统临时目录不可写（如受安全策略限制），就使用
    最近的纯英文上级目录；**绝不**退回仍含中文的 ``app/.staging``。
    """
    env_dirs: list[Path] = []
    for name in ("TEMP", "TMP", "TMPDIR"):
        value = os.environ.get(name)
        if value:
            env_dirs.append(Path(value))

    candidates: list[Path] = [
        *env_dirs,
        Path(tempfile.gettempdir()),
        Path(os.environ.get("SystemRoot", r"C:\Windows")) / "Temp",
        Path(os.environ.get("ProgramData", r"C:\ProgramData")) / "CapeSafe-tmp",
        Path(r"C:\Users\Public") / "CapeSafe-tmp",
    ]
    if _is_ascii_path(PROJECT_ROOT):
        candidates.append(PROJECT_ROOT / ".staging")
    # 中文路径无法交给 netCDF4：把暂存目录放到最近的纯英文上级目录
    # （例如 D:\work\Gao\交付\CapeSafe...\app → D:\work\Gao\.capesafe_staging）
    for parent in PROJECT_ROOT.parents:
        if _is_ascii_path(parent):
            candidates.append(parent / ".capesafe_staging")

    seen: set[str] = set()
    for candidate in candidates:
        key = str(candidate)
        if key in seen:
            continue
        seen.add(key)
        if _is_ascii_path(candidate) and _is_writable_dir(candidate):
            return candidate
    raise OSError(
        "无法创建纯英文暂存目录：当前程序位于含中文的路径，且系统临时目录不可写。"
        "请把整个文件夹解压到纯英文路径（如 D:\\CapeSafe）后重试；"
        f"或设置环境变量 {ENV_VAR} 指向纯英文路径的数据目录。"
    )


def _staging_target(source: Path) -> Path:
    """暂存副本的确定性路径（按源路径哈希），跨进程复用避免重复复制大文件。"""
    digest = hashlib.sha1(str(source).encode("utf-8")).hexdigest()[:12]
    return _staging_root() / f"capesafe_{digest}.nc"


_STAGED: dict = {"key": None, "path": None}


def _staged_path(path: Path) -> Path:
    """非 ASCII 路径先复制到纯英文临时目录，并缓存复用（netCDF4 打不开中文路径）。

    按 (路径, mtime, 大小) 判断缓存是否有效；同一文件只在首次复制一次，
    之后直接复用英文副本，避免每次读盘都复制大文件。
    """
    source = Path(path)
    if _is_ascii_path(source):
        return source
    try:
        stat = source.stat()
    except OSError:
        return source
    key = (str(source), stat.st_mtime_ns, stat.st_size)
    if _STAGED.get("key") == key and _STAGED.get("path") is not None:
        cached = Path(_STAGED["path"])
        if cached.exists() and cached.stat().st_size == stat.st_size:
            return cached
    target = _staging_target(source)
    if not target.exists() or target.stat().st_size != stat.st_size:
        temp = target.with_name(f"{target.name}.{os.getpid()}.tmp")
        try:
            shutil.copyfile(source, temp)
            os.replace(temp, target)
        except Exception:
            try:
                temp.unlink()
            except OSError:
                pass
            raise
    _STAGED["key"] = key
    _STAGED["path"] = target
    return target


def _open_dataset(path: Path) -> xr.Dataset:
    """打开 nc：中文路径先转存英文副本（缓存），再依次尝试 netCDF4 / h5netcdf。"""
    path = _staged_path(Path(path))
    if not _is_ascii_path(path):
        raise OSError(
            f"数据文件路径仍含中文，且未能暂存到纯英文目录：{path}。"
            "请把数据包移到纯英文路径，或设置环境变量 CAPESAFE_DATA_DIR。"
        )
    errors: list[str] = []
    for engine in (None, "netcdf4", "h5netcdf"):
        try:
            return xr.open_dataset(path, engine=engine)
        except Exception as exc:  # noqa: BLE001 - 逐个引擎尝试
            errors.append(f"{engine or 'auto'}: {type(exc).__name__}: {exc}")
    raise OSError(
        f"无法读取 NetCDF 文件：{path}\n尝试记录：\n" + "\n".join(errors)
    )


@contextmanager
def open_year(year: int) -> Generator[xr.Dataset, None, None]:
    """打开某年的数据集（含中文路径兼容），离开上下文自动关闭。

    非 ASCII 路径由 ``_open_dataset`` 统一暂存并复用英文副本，不再每次读盘
    都复制一份；这样中文路径下反复切月/切页也不会重复拷贝 26 MB 年度文件。
    """
    dataset = _open_dataset(field_path(year))
    try:
        yield dataset
    finally:
        dataset.close()


# ---------------------------------------------------------------------------
# 读取与统计
# ---------------------------------------------------------------------------
def _check_month(month: int) -> int:
    month = int(month)
    if not 1 <= month <= 12:
        raise ValueError(f"月份需在 1—12 之间，收到 {month}")
    return month


def _check_var(var: str) -> str:
    if var not in VARIABLES:
        raise ValueError(f"变量需为 {sorted(VARIABLES)} 之一，收到 {var!r}")
    return var


def _circular_mean(angles: np.ndarray) -> np.ndarray:
    """沿时间轴对角度（度）做圆平均；全缺测格点返回 NaN。"""
    radians = np.deg2rad(np.asarray(angles, dtype=float))
    valid = np.isfinite(radians)
    count = valid.sum(axis=0)
    sum_sin = np.where(valid, np.sin(radians), 0.0).sum(axis=0)
    sum_cos = np.where(valid, np.cos(radians), 0.0).sum(axis=0)
    with np.errstate(invalid="ignore", divide="ignore"):
        angles_mean = np.rad2deg(np.arctan2(sum_sin / count, sum_cos / count)) % 360.0
    return np.where(count > 0, angles_mean, np.nan)


def _month_selection(dataset: xr.Dataset, year: int, month: int, var: str) -> xr.DataArray:
    """取某年某月、某变量的全部时次（按坐标选择，不靠行号猜）。"""
    selection = dataset[var].sel(time=f"{int(year):04d}-{int(month):02d}")
    if selection.sizes.get("time", 0) == 0:
        raise ValueError(f"{int(year)} 年 {int(month)} 月没有数据时次。")
    return selection


def load_field(year: int, month: int, var: str = "swh") -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """读取某年某月的月平均二维场，返回 ``(lat, lon, values)``。

    - ``lat`` 自南向北升序（−42 → −30），``lon`` 自西向东升序（15 → 25）；
    - ``values`` 形状 ``(lat.size, lon.size)``，缺测格点保持 NaN；
    - ``var="mwd"`` 用圆平均（sin/cos 合成），不是算术平均。

    月平均场只用于地图浏览；P95/P99 必须沿完整时间轴逐格点计算。
    """
    year = int(year)
    month = _check_month(month)
    var = _check_var(var)

    with open_year(year) as dataset:
        selected = _month_selection(dataset, year, month, var)
        cube = np.asarray(
            selected.transpose("time", "latitude", "longitude").values, dtype=float
        )
        lat_axis = np.asarray(selected["latitude"].values, dtype=float)
        lon_axis = np.asarray(selected["longitude"].values, dtype=float)

    if var == "mwd":
        values = _circular_mean(cube)
    else:
        # 陆地格点整列 NaN，nanmean 会告警，这里屏蔽（属预期，不填零）
        with np.errstate(invalid="ignore"), warnings.catch_warnings():
            warnings.simplefilter("ignore", RuntimeWarning)
            values = np.nanmean(cube, axis=0)

    lat_order = np.argsort(lat_axis)
    lon_order = np.argsort(lon_axis)
    return (
        lat_axis[lat_order],
        lon_axis[lon_order],
        values[np.ix_(lat_order, lon_order)],
    )


def month_slice(
    year: int, month: int, var: str = "swh"
) -> tuple[np.ndarray, np.ndarray]:
    """读取某年某月的逐时次序列，返回 ``(values, times)``。

    ``values`` 形状 ``(nt, lat, lon)``、float32、缺测为 NaN；``times`` 为
    ``datetime64[ns]``。页面②（极端识别）用它沿时间轴判断超阈。

    注意：全量 2016—2025 的 swh 约 182 MB（float32），界面层不要每个交互都读。
    """
    year = int(year)
    month = _check_month(month)
    var = _check_var(var)

    with open_year(year) as dataset:
        selected = _month_selection(dataset, year, month, var)
        cube = np.asarray(
            selected.transpose("time", "latitude", "longitude").values, dtype=np.float32
        )
        times = np.asarray(selected["time"].values).astype("datetime64[ns]")
        lat_axis = np.asarray(selected["latitude"].values, dtype=float)
        lon_axis = np.asarray(selected["longitude"].values, dtype=float)

    lat_order = np.argsort(lat_axis)
    lon_order = np.argsort(lon_axis)
    cube = cube[:, lat_order, :][:, :, lon_order]
    return cube, times


def month_meta(year: int, month: int, var: str = "swh") -> dict[str, Any]:
    """某年某月的元信息（时次数、起止时间、有效格点数），供页面说明文字用。"""
    values, times = month_slice(year, month, var=var)
    with np.errstate(invalid="ignore"), warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        month_mean = np.nanmean(values, axis=0)
    return {
        "year": int(year),
        "month": int(month),
        "var": var,
        "n_time": int(times.size),
        "time_start": str(times[0])[:16],
        "time_end": str(times[-1])[:16],
        "n_valid_cells": int(np.isfinite(month_mean).sum()),
        "mean_value": float(np.nanmean(month_mean)),
        "max_value": float(np.nanmax(month_mean)),
    }


def stats_fields() -> dict[str, np.ndarray]:
    """读取 A 组预计算辅助场（``data/out/cmems_stats_grids.nc``）。

    返回 ``hs_mean``、``hs_p90``、``hs_p95``、``hs_p99``、``exceed_frac``、``ocean``
    等 (lat, lon) 数组（已按升序重排）；文件不存在时返回空字典，不抛错。
    """
    return dict(_stats_fields_cached())


@lru_cache(maxsize=1)
def _stats_fields_cached() -> dict[str, np.ndarray]:
    root, files, _ = _scan()
    if root is None:
        return {}
    candidates = [
        root / "data" / "out" / "cmems_stats_grids.nc",
        root / "04_统计表" / "cmems_stats_grids.nc",
        PROJECT_ROOT / "data" / "out" / "cmems_stats_grids.nc",
    ]
    path = next((item for item in candidates if item.is_file()), None)
    if path is None:
        return {}

    try:
        with _open_dataset(path) as dataset:
            lat = np.asarray(dataset["latitude"].values, dtype=float)
            lon = np.asarray(dataset["longitude"].values, dtype=float)
            lat_order = np.argsort(lat)
            lon_order = np.argsort(lon)
            return {
                name: np.asarray(dataset[name].values)[np.ix_(lat_order, lon_order)]
                for name in dataset.data_vars
            }
    except Exception:  # noqa: BLE001 - 辅助场缺失不应阻断主流程
        return {}


def ocean_mask() -> np.ndarray:
    """海面有效格点掩膜 ``(lat, lon)`` bool。

    优先用 A 组辅助场的 ``ocean``；没有时用首年首个时次 swh 是否有有效值推断。
    统计占比时分母用海上有效格点数，而不是全部 61×51。
    """
    valid = _ocean_mask_cached()
    return valid.copy()


@lru_cache(maxsize=1)
def _ocean_mask_cached() -> np.ndarray:
    aux = stats_fields()
    lat_axis = grid()["lat"]
    lon_axis = grid()["lon"]
    if "ocean" in aux:
        return np.asarray(aux["ocean"]) > 0.5

    years = available_years()
    if not years:
        raise FileNotFoundError("数据包为空，无法推断海陆掩膜。")
    with open_year(years[0]) as dataset:
        swh = dataset["swh"].isel(time=0).values
        lat = np.asarray(dataset["latitude"].values, dtype=float)
        lon = np.asarray(dataset["longitude"].values, dtype=float)
    swh = swh[np.ix_(np.argsort(lat), np.argsort(lon))]
    return np.isfinite(swh) & (np.shape(swh) == (lat_axis.size, lon_axis.size))


def data_status() -> dict[str, Any]:
    """数据状态概览（侧边栏/启动自检用，任何情况下都不抛错）。"""
    status: dict[str, Any] = {
        "available": False,
        "data_root": None,
        "years": [],
        "missing_years": [],
        "n_files": 0,
        "time_step_hours": TIME_STEP_HOURS,
        "n_lat": None,
        "n_lon": None,
        "error": None,
    }
    try:
        root, files, tried = _scan()
        if root is None or not files:
            status["error"] = "未找到数据文件，已查找：" + "；".join(tried)
            return status
        status["data_root"] = str(root)
        status["years"] = sorted(files)
        status["missing_years"] = [year for year in YEARS if year not in files]
        status["n_files"] = len(files)
        shape = grid()["shape"]
        status["n_lat"], status["n_lon"] = int(shape[0]), int(shape[1])
        status["available"] = True
    except Exception as exc:  # noqa: BLE001
        status["error"] = f"{type(exc).__name__}: {exc}"
    return status


def time_span() -> dict[str, Any]:
    """数据包时间覆盖范围（读首末文件，供页面说明用）。"""
    years = available_years()
    if not years:
        raise FileNotFoundError("数据包为空。")
    with open_year(years[0]) as dataset:
        first = str(np.asarray(dataset["time"].values[0]))[:16]
    with open_year(years[-1]) as dataset:
        last = str(np.asarray(dataset["time"].values[-1]))[:16]
    # 每日 4 个时次（00/06/12/18 UTC）；闰年多一天
    n_time = sum((366 if calendar.isleap(year) else 365) * 4 for year in years)
    return {
        "start": first,
        "end": last,
        "n_time": n_time,
        "n_years": len(years),
    }
