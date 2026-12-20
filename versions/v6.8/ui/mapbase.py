# -*- coding: utf-8 -*-
"""公共底图与坐标轴：研究区视图 + 离线 Natural Earth 海岸线。

① 海况监测与 ③ 航线风险共用同一套底图参数，保证两页视觉一致：
研究区 14–26°E、44–28°S，2° 刻度，陆地浅灰填充 + 海岸线描边。
底图来自项目自带的 110m topojson（:mod:`core.geo`），完全离线。
"""

from __future__ import annotations

import numpy as np
from pathlib import Path

import streamlit as st

import plotly.graph_objects as go

from core.geo import world_coastlines, world_coastlines_precise, world_country_rings

# 视图范围：研究区 15–25°E、42–30°S 外扩一点，带上南非海岸线做参照。
LON_RANGE = (15.0, 25.0)
LAT_RANGE = (-42.0, -30.0)
TICK_STEP = 2.0
# 底图裁取范围比视图再大一点，避免边缘多边形被截断。
BASE_MARGIN = 3.0

LAND_COLOR = "#e7edf2"
COAST_COLOR = "#aab6c0"
OCEAN_COLOR = "#e9f3fa"

#: 图内统一字体（与页面保持一致）
FONT_FAMILY = "Microsoft YaHei, PingFang SC, Segoe UI, sans-serif"
GRID_COLOR = "#cfd8e0"


def _in_base_bounds(points: tuple[tuple[float, float], ...]) -> bool:
    """折线/环线是否与视图附近相交（用于筛掉无关的大陆轮廓）。"""
    lon_min = min(LON_RANGE) - BASE_MARGIN
    lon_max = max(LON_RANGE) + BASE_MARGIN
    lat_min = min(LAT_RANGE) - BASE_MARGIN
    lat_max = max(LAT_RANGE) + BASE_MARGIN
    return any(
        lon_min <= longitude <= lon_max and lat_min <= latitude <= lat_max
        for longitude, latitude in points
    )


def basemap_traces() -> list[go.Scatter]:
    """陆地填充 + 海岸线两层底图，只保留视图附近的轮廓。"""
    traces: list[go.Scatter] = []
    for ring in world_country_rings():
        if not _in_base_bounds(ring):
            continue
        longitudes = [point[0] for point in ring]
        if max(longitudes) - min(longitudes) > 180.0:
            continue  # 跨 ±180° 经线的环线填充会拉出横贯全图的色带
        traces.append(
            go.Scatter(
                x=longitudes,
                y=[point[1] for point in ring],
                mode="lines",
                fill="toself",
                fillcolor=LAND_COLOR,
                line={"width": 0},
                hoverinfo="skip",
                showlegend=False,
            )
        )

    coast_x: list[float | None] = []
    coast_y: list[float | None] = []
    for line in world_coastlines_precise():
        if not _in_base_bounds(line):
            continue
        for longitude, latitude in line:
            coast_x.append(longitude)
            coast_y.append(latitude)
        coast_x.append(None)
        coast_y.append(None)
    traces.append(
        go.Scatter(
            x=coast_x,
            y=coast_y,
            mode="lines",
            line={"color": COAST_COLOR, "width": 0.9},
            hoverinfo="skip",
            showlegend=False,
        )
    )
    return traces


def region_axes() -> dict:
    """研究区视图的 xaxis/yaxis 配置（刻度用 14°E / 30°S 表示）。"""
    lon_ticks = [value for value in range(15, 26, 2)]
    lat_ticks = [value for value in range(-42, -29, 2)]
    return {
        "xaxis": {
            "range": list(LON_RANGE),
            "tickvals": lon_ticks,
            "ticktext": [f"{value}°E" for value in lon_ticks],
            "showgrid": True,
            "gridcolor": GRID_COLOR,
            "zeroline": False,
        },
        "yaxis": {
            "range": list(LAT_RANGE),
            "tickvals": lat_ticks,
            "ticktext": [f"{abs(value)}°S" for value in lat_ticks],
            "showgrid": True,
            "gridcolor": GRID_COLOR,
            "zeroline": False,
        },
    }


#: 预计算的研究区陆海掩膜（Natural Earth 国家多边形判定，随包分发）：
#: 优先 0.005°（≈500 m，足够贴合任何显示像素），回退 0.02°
_GEO = Path(__file__).resolve().parents[1] / "data" / "geo"
#: 按精度从高到低尝试（0.0025° ≈ 250 m 最细）
LAND_MASK_FILES = (
    _GEO / "land_mask_0.0025.npz",
    _GEO / "land_mask_0.005.npz",
    _GEO / "land_mask_0.02.npz",
)


@st.cache_data(show_spinner=False)
def _load_land_mask() -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """读取最细的陆海掩膜；全部缺失时返回空数组，调用方回退到原网格。"""
    for path in LAND_MASK_FILES:
        try:
            data = np.load(path)
            return (
                np.asarray(data["lat"], dtype=float),
                np.asarray(data["lon"], dtype=float),
                np.asarray(data["land"], dtype=bool),
            )
        except (OSError, KeyError, ValueError):
            continue
    return np.array([]), np.array([]), np.array([], dtype=bool)


def _fill_nearest(values: np.ndarray, max_iter: int = 40) -> np.ndarray:
    """用邻域均值迭代填充 NaN（近岸缺测格点用最近海点近似，只用于显示）。"""
    filled = np.asarray(values, dtype=float).copy()
    if not np.isnan(filled).any():
        return filled
    for _ in range(max_iter):
        nan_mask = np.isnan(filled)
        if not nan_mask.any():
            break
        padded = np.pad(filled, 1, mode="constant", constant_values=np.nan)
        neighbors = np.stack(
            [
                padded[0:-2, 1:-1],
                padded[2:, 1:-1],
                padded[1:-1, 0:-2],
                padded[1:-1, 2:],
                padded[0:-2, 0:-2],
                padded[0:-2, 2:],
                padded[2:, 0:-2],
                padded[2:, 2:],
            ]
        )
        import warnings

        with warnings.catch_warnings():
            warnings.simplefilter("ignore", RuntimeWarning)  # 全 NaN 邻域是正常情况
            with np.errstate(invalid="ignore"):
                neighbor_mean = np.nanmean(neighbors, axis=0)
        fillable = nan_mask & ~np.isnan(neighbor_mean)
        if not fillable.any():
            break
        filled[fillable] = neighbor_mean[fillable]
    return filled






def _upsample_nearest(
    mask: np.ndarray,
    lat: np.ndarray,
    lon: np.ndarray,
    fine_lat: np.ndarray,
    fine_lon: np.ndarray,
) -> np.ndarray:
    """把粗网格布尔掩膜按最近邻放大到细网格（用于红区叠加）。"""
    lat = np.asarray(lat, dtype=float)
    lon = np.asarray(lon, dtype=float)
    order = np.argsort(lat)
    lat_sorted = lat[order]
    mask_sorted = np.asarray(mask, dtype=bool)[order]
    iy = np.clip(np.searchsorted(lat_sorted, fine_lat) - 1, 0, lat_sorted.size - 1)
    ix = np.clip(np.searchsorted(lon, fine_lon) - 1, 0, lon.size - 1)
    return mask_sorted[np.ix_(iy, ix)]

def _dilate(mask: np.ndarray, iterations: int = 1) -> np.ndarray:
    """二值掩膜膨胀（十字邻域），用于让色块越过岸线一点。"""
    result = np.asarray(mask, dtype=bool).copy()
    for _ in range(max(int(iterations), 0)):
        padded = np.pad(result, 1, mode="constant", constant_values=False)
        result = (
            result
            | padded[0:-2, 1:-1]
            | padded[2:, 1:-1]
            | padded[1:-1, 0:-2]
            | padded[1:-1, 2:]
        )
    return result

def refine_field(
    lat: np.ndarray,
    lon: np.ndarray,
    values: np.ndarray,
    step: int = 2,
    fill: bool = True,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """把 0.2° 网格场双线性插值到 0.02° 绘图网格，并用高分辨率掩膜遮掉陆地。

    这是**显示层细化**：数据仍是 0.2° 再分析产品，插值只让色块边缘贴合海岸线，
    不增加真实分辨率。掩膜文件缺失时返回原网格（行为与旧版一致）。

    ``step`` > 1 时对掩膜按步长抽样（0.005° 掩膜 step=2 得 0.01°），
    供 Plotly Heatmap 使用——网格过大会触发 Plotly 的自动降采样。

    ``fill=True`` 时先用最近邻迭代填充数据的 NaN（近岸缺测），
    使色块能一直铺到海岸线，不留白色空隙（填充值仅用于显示）。
    """
    fine_lat, fine_lon, land = _load_land_mask()
    if step > 1 and fine_lat.size:
        fine_lat = fine_lat[::step]
        fine_lon = fine_lon[::step]
        land = land[::step, ::step]
    lat = np.asarray(lat, dtype=float)
    lon = np.asarray(lon, dtype=float)
    values = np.asarray(values, dtype=float)
    if fine_lat.size == 0 or values.ndim != 2:
        return lat, lon, values
    if fill:
        values = _fill_nearest(values)
    order = np.argsort(lat)
    lat_sorted = lat[order]
    values_sorted = values[order]

    # 先沿经度逐行插值，再沿纬度逐列插值（纯 numpy，不依赖 scipy）
    rows = np.empty((lat_sorted.size, fine_lon.size), dtype=float)
    for index in range(lat_sorted.size):
        rows[index] = np.interp(fine_lon, lon, values_sorted[index])
    fine = np.empty((fine_lat.size, fine_lon.size), dtype=float)
    for column in range(fine_lon.size):
        fine[:, column] = np.interp(fine_lat, lat_sorted, rows[:, column])
    # 陆地掩膜向外膨胀一格：色块稍微越过岸线，避免与矢量描边之间露白缝
    land = _dilate(land, iterations=1)
    fine[land] = np.nan
    return fine_lat, fine_lon, fine


def _parse_color(color: str) -> tuple[int, int, int]:
    """把 '#rrggbb' 或 'rgb(r,g,b)' 统一解析成 0—255 三元组。"""
    if color.startswith("#"):
        value = color[1:]
        return (int(value[0:2], 16), int(value[2:4], 16), int(value[4:6], 16))
    inner = color[color.index("(") + 1 : color.index(")")].split(",")
    return tuple(int(float(part)) for part in inner[:3])


def _palette(colorscale: str, levels: int = 256) -> np.ndarray:
    """把 Plotly 色表名解析成 (levels, 3) 的 uint8 调色板。"""
    from plotly.colors import get_colorscale

    stops = get_colorscale(colorscale)
    positions = np.array([stop[0] for stop in stops], dtype=float)
    colors = np.array([_parse_color(stop[1]) for stop in stops], dtype=float)
    target = np.linspace(0.0, 1.0, levels)
    return np.stack(
        [np.interp(target, positions, colors[:, channel]) for channel in range(3)],
        axis=1,
    ).astype(np.uint8)


def add_field_image(
    figure,
    lat,
    lon,
    values,
    colorscale: str = "Viridis",
    colorbar_title: str = "",
    vmin: float | None = None,
    vmax: float | None = None,
    hovertemplate: str | None = None,
    step: int = 4,
    overlay_mask=None,
    overlay_color: str = "#dc2626",
    overlay_alpha: float = 0.72,
    opacity: float = 1.0,
) -> None:
    """把 0.2° 场细化到 0.02° 并用 go.Image 绘制（陆地白色），再补一个色标。

    这样色块边缘贴合海岸线（0.02°），且绕过 Plotly heatmap 对超大网格的自动降采样。
    数据本身仍是 0.2° 再分析产品，插值只作用于显示。
    """
    lat = np.asarray(lat, dtype=float)
    lon = np.asarray(lon, dtype=float)
    values = np.asarray(values, dtype=float)
    fine_lat, fine_lon, fine = refine_field(lat, lon, values, step=step, fill=True)

    finite = np.isfinite(values)
    if vmin is None:
        vmin = float(np.nanmin(values)) if finite.any() else 0.0
    if vmax is None:
        vmax = float(np.nanmax(values)) if finite.any() else 1.0
    if not np.isfinite(vmin) or not np.isfinite(vmax) or vmax <= vmin:
        vmin, vmax = 0.0, max(float(vmax), 1.0)

    palette = _palette(colorscale)
    land = ~np.isfinite(fine)
    normalized = np.clip((fine - vmin) / (vmax - vmin), 0.0, 1.0)
    index = np.nan_to_num(normalized * (len(palette) - 1)).astype(np.int16)
    rgba = np.zeros((*fine.shape, 4), dtype=np.uint8)
    # 陆地不透明、涂成与底图一致的颜色（v4.6 状态）
    land_rgb = np.array(_parse_color(LAND_COLOR), dtype=np.uint8)
    rgba[..., :3] = np.where(land[..., None], land_rgb, palette[index])
    rgba[..., 3] = 255

    # 红区叠加直接画进 PNG：避免 Plotly 为每个格点生成 SVG 矩形（放大卡顿主因）
    if overlay_mask is not None:
        mask_fine = _upsample_nearest(overlay_mask, lat, lon, fine_lat, fine_lon)
        color_rgb = np.array(_parse_color(overlay_color), dtype=float)
        alpha = float(min(max(overlay_alpha, 0.0), 1.0))
        target = mask_fine & ~land
        if target.any():
            base = rgba[..., :3].astype(float)
            blended = base[target] * (1.0 - alpha) + color_rgb * alpha
            rgba[..., :3][target] = np.clip(blended, 0, 255).astype(np.uint8)

    rows, cols = rgba.shape[0], rgba.shape[1]
    # 用 PNG（base64）作 Image 的 source：比裸 RGBA 数组小两个数量级，
    # 使 0.005° 显示网格（约 480 万像素）也能快速传输和渲染
    import base64
    import io

    from PIL import Image as _PILImage

    buffer = io.BytesIO()
    # 注意：PNG 第一行对应 y0（南边界），不要翻转，否则整幅图上下颠倒
    _PILImage.fromarray(rgba, mode="RGBA").save(
        buffer, format="PNG", optimize=True
    )
    data_uri = "data:image/png;base64," + base64.b64encode(buffer.getvalue()).decode("ascii")
    figure.add_trace(
        go.Image(
            source=data_uri,
            x0=float(fine_lon[0]),
            dx=float(fine_lon[-1] - fine_lon[0]) / max(cols - 1, 1),
            y0=float(fine_lat[0]),
            dy=float(fine_lat[-1] - fine_lat[0]) / max(rows - 1, 1),
            hovertemplate=hovertemplate or "经度 %{x:.2f}°E<br>纬度 %{y:.2f}°<extra></extra>",
            name=colorbar_title or "场",
            opacity=opacity,
        )
    )
    figure.add_trace(
        go.Scatter(
            x=[None],
            y=[None],
            mode="markers",
            marker={
                "colorscale": colorscale,
                "cmin": vmin,
                "cmax": vmax,
                "colorbar": {"title": {"text": colorbar_title}, "thickness": 14, "len": 0.9},
            },
            showlegend=False,
            hoverinfo="skip",
        )
    )


def coastline_trace(width: float = 0.9, color: str = "#546e7a") -> go.Scatter:
    """只画海岸线（不填充陆地），叠在像素背景上勾出海岸轮廓。"""
    xs: list[float | None] = []
    ys: list[float | None] = []
    for line in world_coastlines_precise():
        if not _in_base_bounds(line):
            continue
        for longitude, latitude in line:
            xs.append(longitude)
            ys.append(latitude)
        xs.append(None)
        ys.append(None)
    return go.Scatter(
        x=xs,
        y=ys,
        mode="lines",
        line={"color": color, "width": width},
        hoverinfo="skip",
        showlegend=False,
        name="海岸线",
    )
