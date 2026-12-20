# -*- coding: utf-8 -*-
"""CapeSafe 算法模块 B-1：逐格点极端波高阈值（P95 / P99）。

本模块对应软件界面②「极端海况识别」：给定一个 (time, lat, lon) 的海浪场，
先沿时间维**逐格点**计算分位阈值，再逐时次判断有效波高是否超过阈值，
得到布尔掩膜（True = 该时次该格点属于极端海况）。

对外接口（与《CapeSafe 软件研发计划书》3.2 节接口表一致）
----------------------------------------------------------
calc_threshold(da, p95=95.0, p99=99.0) -> ThresholdResult
    ThresholdResult 为具名元组，可直接解包：

    >>> mask95, mask99, thr95, thr99 = calc_threshold(da)

    * ``mask95 / mask99``：bool 数组，形状与输入 ``da`` 完全相同（含时间维）；
    * ``thr95 / thr99``：float 阈值场，形状为输入去掉时间维后的空间形状
      （(lat, lon)），即每个格点一个阈值，时间上不变。

输入兼容
--------
* ``xarray.DataArray``（推荐）：保留 dims / coords，输出仍是 DataArray，
  时间维由参数 ``time_dim`` 指定（默认 ``"time"``，也兼容 ``"valid_time"`` 等命名）。
* ``numpy.ndarray``：三维数组默认第 0 维为时间维（可用 ``time_axis`` 指定），
  输出为 numpy 数组；二维 (time, point) 数组同样支持。

单位约定
--------
* 有效波高 Hs 单位为米（m）；
* 时间维可以是逐小时、逐日或逐月，分位数沿时间轴取，与时间步长无关；
* 缺失值统一用 ``NaN`` 表示：逐格点分位数会忽略 NaN；
  某格点全为 NaN 时，该格点阈值记为 NaN、掩膜恒为 False，且不会抛警告。

阈值口径
--------
* 分位数使用线性插值（numpy 默认 ``method="linear"``），与 pandas 的
  ``quantile(interpolation="linear")`` 一致；
* 掩膜默认取**严格大于**阈值（``hs > thr``）；若需要 ``>=``，传 ``inclusive=True``。
  这一点在报告和软件说明书里必须写清楚，否则极端事件计数会差一截。
"""

from __future__ import annotations

import warnings
from typing import Any, NamedTuple

import numpy as np

try:  # xarray 为可选依赖：没装时模块仍可用于纯 numpy 数组
    import xarray as xr
except ImportError:  # pragma: no cover - 取决于运行环境
    xr = None


__all__ = [
    "ThresholdResult",
    "calc_threshold",
    "calc_mask",
    "calc_threshold_global",
    "exceed_count",
    "count_events",
    "load_thresholds_from_csv",
    "summarize_threshold",
    "event_statistics",
]


# ---------------------------------------------------------------------------
# 返回容器
# ---------------------------------------------------------------------------
class ThresholdResult(NamedTuple):
    """逐格点阈值计算结果。

    字段顺序固定为 ``mask95, mask99, thr95, thr99``，因此可以直接解包。
    """

    mask95: Any
    mask99: Any
    thr95: Any
    thr99: Any

    @property
    def mask(self) -> Any:
        """界面②默认使用的掩膜（P95）。"""
        return self.mask95


# ---------------------------------------------------------------------------
# 内部工具
# ---------------------------------------------------------------------------
def _is_dataarray(obj: Any) -> bool:
    return xr is not None and isinstance(obj, xr.DataArray)


def _unwrap(obj: Any, time_dim: str, time_axis: int) -> tuple[np.ndarray, int, Any]:
    """把输入统一成 (float 数组, 时间轴序号, 原始 DataArray 或 None)。"""
    if _is_dataarray(obj):
        if time_dim not in obj.dims:
            raise ValueError(
                f"输入 DataArray 的维度里没有时间维 {time_dim!r}，"
                f"实际维度为 {obj.dims}；请用 time_dim 参数指定正确的时间维名"
            )
        axis = obj.dims.index(time_dim)
        values = np.asarray(obj.values, dtype=float)
        return values, axis, obj

    values = np.asarray(obj, dtype=float)
    if values.ndim == 0:
        raise ValueError("输入不能是标量，需要至少一维（时间维）的数组")
    if not -values.ndim <= time_axis < values.ndim:
        raise ValueError(
            f"time_axis={time_axis} 超出范围：输入为 {values.ndim} 维数组"
        )
    return values, time_axis % values.ndim, None


def _nanpercentile_axis(values: np.ndarray, q: float, axis: int) -> np.ndarray:
    """沿指定轴求分位数，忽略 NaN；全 NaN 切片返回 NaN 且不产生警告。"""
    with warnings.catch_warnings():
        # numpy 对“全 NaN 切片”会发 RuntimeWarning，这里按设计静默处理
        warnings.simplefilter("ignore", RuntimeWarning)
        thr = np.nanpercentile(values, q, axis=axis, method="linear")
    return np.asarray(thr, dtype=float)


def _spatial_meta(da: Any, time_dim: str) -> tuple[tuple[str, ...], dict[str, Any]]:
    """DataArray 去掉时间维后的 dims 与 coords。"""
    dims = tuple(d for d in da.dims if d != time_dim)
    coords = {
        name: coord
        for name, coord in da.coords.items()
        if time_dim not in coord.dims
    }
    return dims, coords


def _wrap_threshold(da: Any, values: np.ndarray, time_dim: str, name: str) -> Any:
    """按 DataArray 原始标签包装阈值场；numpy 输入则原样返回。"""
    if da is None:
        return values
    dims, coords = _spatial_meta(da, time_dim)
    if np.ndim(values) != len(dims):
        # 理论上不会发生，防御性处理
        return values
    return xr.DataArray(values, dims=dims, coords=coords, name=name)


def _wrap_mask(da: Any, values: np.ndarray, name: str) -> Any:
    """按 DataArray 原始标签包装掩膜；numpy 输入则原样返回。"""
    if da is None:
        return values
    return xr.DataArray(values, dims=da.dims, coords=da.coords, name=name)


# ---------------------------------------------------------------------------
# 主函数：逐格点 P95 / P99
# ---------------------------------------------------------------------------
def calc_threshold(
    da: Any,
    p95: float = 95.0,
    p99: float = 99.0,
    time_dim: str = "time",
    time_axis: int = 0,
    inclusive: bool = False,
) -> ThresholdResult:
    """逐格点计算 P95 / P99 阈值场，并返回超阈值布尔掩膜。

    Parameters
    ----------
    da :
        待处理的海浪场。``xarray.DataArray``（推荐，形状 (time, lat, lon)）
        或 ``numpy.ndarray``（默认第 0 维为时间维）。
    p95, p99 :
        两个分位数，默认 95 与 99（百分数，不是 0—1 小数）。
    time_dim :
        DataArray 输入时为时间维名称；默认 ``"time"``。
    time_axis :
        numpy 输入时的时间轴序号（默认 0）；DataArray 输入时该参数被忽略。
    inclusive :
        False（默认）表示 ``hs > thr`` 记为超阈值；True 表示 ``hs >= thr``。

    Returns
    -------
    ThresholdResult
        具名元组 ``(mask95, mask99, thr95, thr99)``：
        mask 形状同输入，thr 形状为去掉时间维后的空间形状。

    Notes
    -----
    分位数沿时间轴逐格点独立计算，因此每个格点都有各自的阈值场，
    这正是“局地 P95/P99”与“全海域一个固定值”的区别所在。
    """
    for q in (p95, p99):
        if not 0.0 < float(q) < 100.0:
            raise ValueError(f"分位数必须在 (0, 100) 区间内，收到 {q!r}")

    values, axis, da_in = _unwrap(da, time_dim, time_axis)
    if values.size == 0:
        raise ValueError("输入数组为空，无法计算分位数阈值")

    thr95 = _nanpercentile_axis(values, float(p95), axis)
    thr99 = _nanpercentile_axis(values, float(p99), axis)

    # 全 NaN 格点：阈值设 NaN，掩膜记 False（保持布尔数组可安全求和）
    all_nan = np.all(np.isnan(values), axis=axis)
    thr95 = np.where(all_nan, np.nan, thr95)
    thr99 = np.where(all_nan, np.nan, thr99)

    # 让阈值场对齐到“去掉时间轴”的形状后与原场广播
    thr95_b = np.expand_dims(thr95, axis=axis)
    thr99_b = np.expand_dims(thr99, axis=axis)

    if inclusive:
        mask95 = values >= thr95_b
        mask99 = values >= thr99_b
    else:
        mask95 = values > thr95_b
        mask99 = values > thr99_b

    # NaN 与 NaN 比较结果为 False（numpy 默认行为）；全 NaN 格点再显式压成 False，
    # 保证掩膜可以直接求和、不会被 NaN 污染。
    all_nan_b = np.expand_dims(all_nan, axis=axis)
    mask95 = np.logical_and(np.asarray(mask95, dtype=bool), np.logical_not(all_nan_b))
    mask99 = np.logical_and(np.asarray(mask99, dtype=bool), np.logical_not(all_nan_b))

    mask95 = np.asarray(mask95, dtype=bool)
    mask99 = np.asarray(mask99, dtype=bool)

    return ThresholdResult(
        mask95=_wrap_mask(da_in, mask95, f"mask_p{p95:g}"),
        mask99=_wrap_mask(da_in, mask99, f"mask_p{p99:g}"),
        thr95=_wrap_threshold(da_in, thr95, time_dim, f"thr_p{p95:g}"),
        thr99=_wrap_threshold(da_in, thr99, time_dim, f"thr_p{p99:g}"),
    )


def calc_mask(
    da: Any,
    q: float = 95.0,
    time_dim: str = "time",
    time_axis: int = 0,
    inclusive: bool = False,
) -> Any:
    """只返回一个分位数的超阈值掩膜（界面② 最常用的便捷入口）。

    Examples
    --------
    >>> mask = calc_mask(swh, q=99)      # DataArray -> DataArray(bool)
    """
    result = calc_threshold(
        da, p95=q, p99=q, time_dim=time_dim, time_axis=time_axis, inclusive=inclusive
    )
    return result.mask95


def calc_threshold_global(
    da: Any,
    p95: float = 95.0,
    p99: float = 99.0,
    time_dim: str = "time",
    time_axis: int = 0,
    inclusive: bool = False,
) -> dict[str, Any]:
    """全海域统一下限阈值（降级方案 / 对比基线）。

    研发计划书第七条给出的降级做法是“阈值算不出 → 直接用全海域固定值
    （如 6 米）”。本函数把整个区域所有时次、所有格点放在一起取分位数，
    返回标量阈值，便于与逐格点阈值做对比，说明“局地阈值更严格”的效果。

    Returns
    -------
    dict
        键 ``p95``、``p99`` 为标量阈值；``mask95``、``mask99`` 为布尔数组
        （形状同输入）；``frac95``、``frac99`` 为超阈值面积占比。
    """
    values, axis, da_in = _unwrap(da, time_dim, time_axis)
    flat = values.reshape(-1)
    thr95 = float(_nanpercentile_axis(flat, float(p95), 0))
    thr99 = float(_nanpercentile_axis(flat, float(p99), 0))
    if inclusive:
        mask95 = values >= thr95
        mask99 = values >= thr99
    else:
        mask95 = values > thr95
        mask99 = values > thr99
    mask95 = np.logical_and(np.asarray(mask95, dtype=bool), ~np.isnan(values))
    mask99 = np.logical_and(np.asarray(mask99, dtype=bool), ~np.isnan(values))
    return {
        "p95": thr95,
        "p99": thr99,
        "mask95": _wrap_mask(da_in, mask95, f"mask_global_p{p95:g}"),
        "mask99": _wrap_mask(da_in, mask99, f"mask_global_p{p99:g}"),
        "frac95": float(np.mean(mask95)),
        "frac99": float(np.mean(mask99)),
    }


# ---------------------------------------------------------------------------
# 掩膜统计：界面②“列出事件数量”用
# ---------------------------------------------------------------------------
def exceed_count(mask: Any, time_dim: str = "time", time_axis: int = 0) -> Any:
    """每个格点**超阈值时次**的数量（形状：去掉时间维）。

    ``mask`` 可以是 calc_threshold 返回的 DataArray/ndarray。
    """
    values, axis, da_in = _unwrap(mask, time_dim, time_axis)
    counts = np.sum(np.asarray(values, dtype=bool), axis=axis)
    if da_in is None:
        return counts
    dims, coords = _spatial_meta(da_in, time_dim)
    return xr.DataArray(counts, dims=dims, coords=coords, name="exceed_count")


def count_events(mask: Any, time_dim: str = "time", time_axis: int = 0) -> Any:
    """每个格点**极端事件**的数量：把连续超阈值时次合并为一次事件。

    判定方法：某一时次超阈值、而上一时次没有超阈值，则记一次新事件
    （序列首个时次若超阈值也算一次）。形状：去掉时间维。

    Examples
    --------
    >>> mask = [0, 1, 1, 0, 1]        # 一个格点的时间序列
    >>> count_events(mask)           # 2 次事件
    """
    values, axis, da_in = _unwrap(mask, time_dim, time_axis)
    m = np.moveaxis(np.asarray(values, dtype=bool), axis, 0)
    if m.shape[0] == 0:
        counts = np.zeros(m.shape[1:], dtype=np.int64)
    else:
        previous = np.concatenate([np.zeros_like(m[:1]), m[:-1]], axis=0)
        starts = np.logical_and(m, np.logical_not(previous))
        counts = np.sum(starts, axis=0)
    counts = np.moveaxis(counts, 0, axis)
    if da_in is None:
        return counts
    dims, coords = _spatial_meta(da_in, time_dim)
    return xr.DataArray(counts, dims=dims, coords=coords, name="event_count")


def event_statistics(mask: Any, time_dim: str = "time", time_axis: int = 0) -> dict[str, Any]:
    """把掩膜汇总成界面②要显示的一组数字。

    Returns
    -------
    dict
        ``extreme_cells``  超阈值格点数（任一时刻）
        ``extreme_cell_frac`` 超阈值格点占有效格点的比例
        ``total_exceed_cells`` 所有时次累计的超阈值格点次数
        ``n_events`` 事件总数（连续超阈值合并为一次）
        ``max_events_cell`` 事件最多的格点数
    """
    counts = np.asarray(exceed_count(mask, time_dim=time_dim, time_axis=time_axis), dtype=np.int64)
    events = np.asarray(count_events(mask, time_dim=time_dim, time_axis=time_axis), dtype=np.int64)
    valid = counts.size
    return {
        "extreme_cells": int(np.count_nonzero(counts)),
        "extreme_cell_frac": float(np.count_nonzero(counts) / valid) if valid else 0.0,
        "total_exceed_cells": int(counts.sum()),
        "n_events": int(events.sum()),
        "max_events_cell": int(events.max()) if valid else 0,
    }


def summarize_threshold(thr: Any) -> dict[str, float]:
    """阈值场描述统计，写进报告“阈值场特征”表。

    返回 ``min / p05 / mean / median / p95 / max / nan_frac`` 七个数字。
    """
    values = np.asarray(thr.values if _is_dataarray(thr) else thr, dtype=float).reshape(-1)
    finite = values[np.isfinite(values)]
    if finite.size == 0:
        return {k: float("nan") for k in ("min", "p05", "mean", "median", "p95", "max", "nan_frac")}
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        p05, median, p95 = np.nanpercentile(finite, [5, 50, 95])
    return {
        "min": float(np.min(finite)),
        "p05": float(p05),
        "mean": float(np.mean(finite)),
        "median": float(median),
        "p95": float(p95),
        "max": float(np.max(finite)),
        "nan_frac": float(1.0 - finite.size / values.size) if values.size else float("nan"),
    }


# ---------------------------------------------------------------------------
# 读取 A 组交付的统计 CSV（无格点场时的兜底阈值 / 报告算例）
# ---------------------------------------------------------------------------
def load_thresholds_from_csv(path: str) -> Any:
    """从 A 组交付的统计 CSV 中读取 P95 / P99 阈值。

    适用文件
    --------
    * ``cmems_stats_yearly.csv``：逐年统计，含 P90/P95/P99 列；
    * ``compare_2025_fixed.csv``：CMEMS 与 ERA5 的 2025 年对比，含 P95/P99 列。

    这两张表都是**海区整体统计**（不是逐格点），所以读出来的阈值只能作为
    :func:`calc_threshold_global` 的对照 / 兜底常量，不能当逐格点阈值场使用。

    Returns
    -------
    pandas.DataFrame
        列 ``label, thr95, thr99``；``label`` 取原表第一列（年份或数据源名）。
        表中“相对偏差”一类的非数值行（如 ``+7.7%``）会被自动丢弃。

    Raises
    ------
    ValueError
        CSV 里找不到 P95 / P99 列时（例如 ``compare_monthly_2025.csv`` 只有
        平均波高列，没有分位数列）。
    """
    import pandas as pd

    try:
        # 兼容 UTF-8（带/不带 BOM）与 GBK 两种导出编码
        table = pd.read_csv(path, encoding="utf-8-sig")
    except UnicodeDecodeError:
        table = pd.read_csv(path, encoding="gbk")

    columns = {str(c): c for c in table.columns}

    def _find(token: str) -> Any | None:
        hit = [original for name, original in columns.items() if token in name.replace(" ", "")]
        return hit[0] if hit else None

    col95, col99 = _find("P95"), _find("P99")
    if col95 is None or col99 is None:
        raise ValueError(
            f"{path} 中没有找到 P95/P99 列，无法提取阈值；现有列为 {list(columns)}"
        )
    label_col = table.columns[0]
    frame = pd.DataFrame(
        {
            "label": table[label_col].astype(str).str.strip(),
            "thr95": pd.to_numeric(table[col95], errors="coerce"),
            "thr99": pd.to_numeric(table[col99], errors="coerce"),
        }
    )
    return frame.dropna(subset=["thr95", "thr99"]).reset_index(drop=True)
