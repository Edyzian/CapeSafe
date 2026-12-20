"""CMEMS WAVERYS 海浪数据读取（2016–2025 分年文件）。

data/raw/cmems_wave_{year}.nc 每个文件为一年，时间轴为每日 UTC 00/06/12/18 时，
经纬度网格 61×51、间隔约 0.2 度（纬度 −42→−30，经度 15→25），变量：

- ``swh``：有效波高 Hm0，m（原变量 VHM0）
- ``mwp``：Tm02 平均周期，s（原变量 VTM02，不是峰值周期 Tp）
- ``mwd``：平均波向，度，0° 为北、顺时针增加

缺测格点在文件中是 NaN，读取后保持 NaN，不填零。
"""

from __future__ import annotations

import functools
import os
import shutil
import tempfile
from collections.abc import Generator
from contextlib import contextmanager
from pathlib import Path

import numpy as np
import xarray as xr

DATA_DIR = Path(__file__).resolve().parent.parent / "data" / "raw"
YEARS = tuple(range(2016, 2026))
VARIABLES = {
    "swh": "有效波高",
    "mwp": "Tm02 平均周期",
    "mwd": "平均波向",
}


def field_path(year: int) -> Path:
    """返回某年的分年文件路径，并校验年份与文件是否存在。"""
    if year not in YEARS:
        raise ValueError(f"年份需在 {YEARS[0]}–{YEARS[-1]} 之间，收到 {year}")
    path = DATA_DIR / f"cmems_wave_{year}.nc"
    if not path.is_file():
        raise FileNotFoundError(f"找不到分年文件：{path}")
    return path


def _is_ascii_path(path: Path) -> bool:
    """路径是否全为 ASCII：netCDF4 的 C 库按 ANSI 编码传路径，非 ASCII 会打不开。"""
    try:
        str(path).encode("ascii")
    except UnicodeEncodeError:
        return False
    return True


def _is_writable_dir(path: Path) -> bool:
    """目录能否创建并写入文件（顺带把目录建出来）。"""
    try:
        path.mkdir(parents=True, exist_ok=True)
        probe = path / f".write-probe-{os.getpid()}"
        probe.write_bytes(b"")
        probe.unlink()
    except OSError:
        return False
    return True


@functools.lru_cache(maxsize=1)
def _staging_root() -> Path:
    """挑一个可写、且路径为纯 ASCII 的临时目录。

    系统 TEMP 在中文用户名下形如 ``C:\\Users\\张三\\AppData\\Local\\Temp``，
    这种路径 netCDF4 打不开；此时退到 ``C:\\Windows\\Temp``、``C:\\Users\\Public``
    下的专用目录。临时目录被安全软件锁住时，再退到项目内的 ``.staging``。
    """
    project = Path(__file__).resolve().parent.parent
    env_dirs: list[Path] = []
    for name in ("TEMP", "TMP", "TMPDIR"):
        value = os.environ.get(name)
        if value:
            env_dirs.append(Path(value))

    ascii_candidates = [
        *env_dirs,
        Path(os.environ.get("SystemRoot", r"C:\Windows")) / "Temp",
        Path(r"C:\Users\Public") / "CapeSafe-tmp",
    ]
    fallback_candidates = [*env_dirs, project / ".staging"]

    for candidate in ascii_candidates:
        if _is_ascii_path(candidate) and _is_writable_dir(candidate):
            return candidate
    for candidate in fallback_candidates:
        if _is_writable_dir(candidate):
            return candidate
    raise OSError("找不到可写的临时目录，无法暂存 NetCDF 文件")


@contextmanager
def open_year(year: int) -> Generator[xr.Dataset, None, None]:
    """打开某年的数据集。

    netCDF4 在 Windows 上无法打开含中文的路径，所以先把文件复制到一个纯英文的
    临时目录再打开；离开上下文时关闭数据集并删除临时文件。
    """
    source = field_path(year)
    with tempfile.TemporaryDirectory(
        prefix=f"cmems_wave_{year}_", dir=_staging_root()
    ) as directory:
        staged = Path(directory) / "dataset.nc"
        shutil.copyfile(source, staged)
        dataset = xr.open_dataset(staged)
        try:
            yield dataset
        finally:
            dataset.close()


def _circular_mean(angles: np.ndarray) -> np.ndarray:
    """按时间轴（第 0 轴）对角度（度）做圆平均，全缺测格点返回 NaN。"""
    radians = np.deg2rad(angles)
    valid = np.isfinite(radians)
    count = valid.sum(axis=0)
    sum_sin = np.where(valid, np.sin(radians), 0.0).sum(axis=0)
    sum_cos = np.where(valid, np.cos(radians), 0.0).sum(axis=0)
    with np.errstate(invalid="ignore", divide="ignore"):
        mean_angle = np.rad2deg(np.arctan2(sum_sin / count, sum_cos / count)) % 360.0
    return np.where(count > 0, mean_angle, np.nan)


def load_field(year: int, month: int, var: str = "swh") -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """读取某年某月的月平均二维场，返回 ``(lat, lon, values)``。

    - ``lat`` 自南向北升序（−42 → −30），``lon`` 自西向东升序（15 → 25）。
    - ``values`` 形状 ``(lat.size, lon.size)``，缺测格点保持 NaN。
    - ``var="mwd"`` 用圆平均（sin/cos 合成）计算，而不是算术平均。

    该月平均场用于地图浏览；P95/P99 分位数须沿完整时间轴逐格点计算，
    不能用月平均二维场代替。
    """
    if var not in VARIABLES:
        raise ValueError(f"var 需为 {sorted(VARIABLES)} 之一，收到 {var!r}")
    if not 1 <= month <= 12:
        raise ValueError(f"月份需在 1–12 之间，收到 {month}")

    with open_year(year) as dataset:
        selected = dataset[var].sel(time=f"{year:04d}-{month:02d}")
        if selected.sizes["time"] == 0:
            raise ValueError(f"{year} 年 {month} 月没有数据")
        if var == "mwd":
            values = _circular_mean(selected.transpose("time", "latitude", "longitude").values)
        else:
            values = np.asarray(selected.mean("time", skipna=True).values, dtype=float)
        lat_axis = np.asarray(selected.latitude.values, dtype=float)
        lon_axis = np.asarray(selected.longitude.values, dtype=float)

    # 坐标轴统一升序，二维场随之重排，便于直接当热力图的行列顺序。
    lat_order = np.argsort(lat_axis)
    lon_order = np.argsort(lon_axis)
    return lat_axis[lat_order], lon_axis[lon_order], values[np.ix_(lat_order, lon_order)]
