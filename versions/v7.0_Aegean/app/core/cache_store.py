"""磁盘缓存：预计算的月平均场与风险场（加速页面切换）。

缓存文件由 ``scripts/precompute_cache.py`` 生成：
- ``cache/monthly_fields.npz``：键 ``YYYYMM_var``，值 (lat, lon)
- ``cache/risk_maps_mean.npz``：键 ``YYYYMM_ship``，值 (lat, lon)

文件缺失或键不存在时返回 None，调用方回退到现算，行为不变。
"""

from __future__ import annotations

import functools
from pathlib import Path

import numpy as np

CACHE_DIR = Path(__file__).resolve().parents[1] / "cache"
FIELD_FILE = CACHE_DIR / "monthly_fields.npz"
RISK_FILE = CACHE_DIR / "risk_maps_mean.npz"


@functools.lru_cache(maxsize=4)
def _load(path_string: str):
    """加载 npz（进程内缓存一份，避免反复解压）。"""
    try:
        return np.load(path_string)
    except (OSError, ValueError):
        return None


def monthly_field(year: int, month: int, var: str) -> np.ndarray | None:
    """读预计算月平均场；没有缓存返回 None。"""
    data = _load(str(FIELD_FILE))
    if data is None:
        return None
    key = f"{int(year)}{int(month):02d}_{var}"
    if key not in data.files:
        return None
    return np.asarray(data[key], dtype=float)


def risk_map(year: int, month: int, ship: str, stat: str = "mean") -> np.ndarray | None:
    """读预计算风险场（仅 mean 统计）；没有缓存返回 None。"""
    if stat != "mean":
        return None
    data = _load(str(RISK_FILE))
    if data is None:
        return None
    key = f"{int(year)}{int(month):02d}_{ship}"
    if key not in data.files:
        return None
    return np.asarray(data[key], dtype=float)
