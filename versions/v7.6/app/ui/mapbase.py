# -*- coding: utf-8 -*-
"""公共底图、地图主题与标准 0–8 色标渲染。

* 研究区：15–25°E、42–30°S；离线 Natural Earth 10m 海岸线；
* 地图陆海色、坐标轴、hover 配色跟随当前主题（晴海 / 夜航 / 图志）；
* 数据色阶统一引用 :mod:`ui.palette` 的固定 0–8 标准色；
* 默认关闭比例锁定（``scaleanchor=False``），地图可铺满卡片宽度，不再出现
  旧版“窄图 + 大片留白”的问题。
"""

from __future__ import annotations

import base64
import io
from pathlib import Path

import numpy as np
import plotly.graph_objects as go
import streamlit as st

from core.geo import world_coastlines, world_coastlines_precise, world_country_rings
from ui.palette import (
    STANDARD_STOPS,
    VALUE_MAX,
    VALUE_MIN,
    plotly_colorscale,
)
from ui.theme import get_theme

# 视图范围：研究区 15–25°E、42–30°S。
LON_RANGE = (15.0, 25.0)
LAT_RANGE = (-42.0, -30.0)
TICK_STEP = 2.0
#: 底图裁取范围比视图再大一点，避免边缘多边形被截断。
BASE_MARGIN = 3.0

#: 兼容旧引用（动态取主题色请用 :func:`land_color` 等函数）
LAND_COLOR = "#E7E2D5"
COAST_COLOR = "#9BA9A6"
OCEAN_COLOR = "#DCEBF0"

FONT_FAMILY = '"CapeSafe Sans", "Noto Sans SC", "Microsoft YaHei UI", "Microsoft YaHei", "PingFang SC", "Segoe UI", sans-serif'
GRID_COLOR = "rgba(63,92,100,0.16)"


def _theme_map() -> dict:
    return get_theme()["map"]


def land_color() -> str:
    return _theme_map()["land"]


def coast_color() -> str:
    return _theme_map()["coast"]


def ocean_color() -> str:
    return _theme_map()["ocean"]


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
                fillcolor=land_color(),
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
            line={"color": coast_color(), "width": 0.9},
            hoverinfo="skip",
            showlegend=False,
        )
    )
    return traces


def region_axes(
    *,
    lon_range: tuple[float, float] | None = None,
    lat_range: tuple[float, float] | None = None,
    tick_step: float = TICK_STEP,
    show_ticklabels: bool = True,
    show_grid: bool = True,
    show_axis_titles: bool = False,
) -> dict:
    """研究区视图的 xaxis/yaxis 配置。

    Parameters
    ----------
    lon_range, lat_range : 视图范围；默认研究区 15–25°E、42–30°S。
    show_ticklabels : 是否显示经纬度刻度文字。
    show_grid : 是否显示经纬网。
    show_axis_titles : 是否显示“经度/纬度”轴标题（新界面默认隐藏，刻度自带 °E/°S）。
    """
    th = _theme_map()
    lon_min, lon_max = lon_range or LON_RANGE
    lat_min, lat_max = lat_range or LAT_RANGE
    tick_step = float(tick_step)
    lon_ticks = [i for i in np.arange(np.ceil(lon_min), np.floor(lon_max) + 1e-6, tick_step)]
    lat_ticks = [i for i in np.arange(np.ceil(lat_min), np.floor(lat_max) + 1e-6, tick_step)]
    grid = th["grid"] if show_grid else "rgba(0,0,0,0)"
    axis_line = th["axis"] if show_ticklabels else "rgba(0,0,0,0)"
    axis_style = {
        "range": [float(lon_min), float(lon_max)],
        "showgrid": show_grid,
        "gridcolor": grid,
        "gridwidth": 1,
        "zeroline": False,
        "showline": show_ticklabels,
        "linecolor": axis_line,
        "linewidth": 1,
        "ticks": "outside" if show_ticklabels else "",
        "ticklen": 3,
        "tickwidth": 1,
        "tickcolor": axis_line,
        "showticklabels": show_ticklabels,
        "tickfont": {"size": 10, "color": th["ink"]},
        "automargin": True,
        "fixedrange": False,
    }
    y_style = {
        **axis_style,
        "range": [float(lat_min), float(lat_max)],
        # 关闭比例锁定，让地图铺满卡片；旧版被锁成 400px 窄图、两侧大片留白
        "scaleanchor": False,
        "constrain": "domain",
    }
    lon_style = dict(axis_style)
    lon_style["tickvals"] = lon_ticks
    lon_style["ticktext"] = [f"{int(round(v))}°E" for v in lon_ticks]
    y_style["tickvals"] = lat_ticks
    y_style["ticktext"] = [f"{abs(int(round(v)))}°S" for v in lat_ticks]
    if show_axis_titles:
        lon_style["title"] = {"text": "经度", "font": {"size": 10, "color": th["ink"]}}
        y_style["title"] = {"text": "纬度", "font": {"size": 10, "color": th["ink"]}}
    return {"xaxis": lon_style, "yaxis": y_style}


def style_map_figure(
    figure: go.Figure,
    *,
    height: int = 560,
    show_ticks: bool = True,
    show_grid: bool = False,
    show_axis_titles: bool = False,
    lon_range: tuple[float, float] | None = None,
    lat_range: tuple[float, float] | None = None,
    margin: dict | None = None,
    dragmode: str = "pan",
    hovermode: str = "closest",
):
    """给地图套上统一主题、尺寸、坐标与交互配置；返回 figure。

    同时把本图的初始视图范围写入 ``layout.meta.capesafe_map``，前端脚本据此把
    缩放/平移限制在初始范围内（初始视图即最小视图，不允许继续缩小）。
    """
    th = get_theme()
    mp = th["map"]
    base_lon = tuple(lon_range) if lon_range is not None else tuple(LON_RANGE)
    base_lat = tuple(lat_range) if lat_range is not None else tuple(LAT_RANGE)
    if margin is None:
        margin = {
            "l": 34 if show_ticks else 4,
            "r": 10 if show_ticks else 4,
            "t": 10 if show_ticks else 4,
            "b": 26 if show_ticks else 4,
        }
    figure.update_layout(
        height=height,
        margin=margin,
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor=mp["ocean"],
        font={"family": th["fonts"]["sans"], "size": 11, "color": mp["ink"]},
        showlegend=False,
        dragmode=dragmode,
        hovermode=hovermode,
        hoverlabel={
            "bgcolor": mp["hover_bg"],
            "bordercolor": mp["hover_bg"],
            "font": {"family": th["fonts"]["sans"], "size": 12, "color": mp["hover_fg"]},
            "align": "left",
        },
        meta={
            "capesafe_map": {
                "x": [float(base_lon[0]), float(base_lon[1])],
                "y": [float(base_lat[0]), float(base_lat[1])],
            }
        },
        **region_axes(
            lon_range=lon_range,
            lat_range=lat_range,
            show_ticklabels=show_ticks,
            show_grid=show_grid,
            show_axis_titles=show_axis_titles,
        ),
    )
    return figure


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
    """把 0.2° 网格场双线性插值到 0.02° 绘图网格，并用高分辨率掩膜遮掉陆地。"""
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

    rows = np.empty((lat_sorted.size, fine_lon.size), dtype=float)
    for index in range(lat_sorted.size):
        rows[index] = np.interp(fine_lon, lon, values_sorted[index])
    fine = np.empty((fine_lat.size, fine_lon.size), dtype=float)
    for column in range(fine_lon.size):
        fine[:, column] = np.interp(fine_lat, lat_sorted, rows[:, column])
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


def _palette(colorscale: str | list, levels: int = 256) -> np.ndarray:
    """解析色表：``standard`` 用固定 0–8 标准色，其余支持 Plotly 色表名或停靠点。"""
    if isinstance(colorscale, str) and colorscale.lower() in {"standard", "capesafe", "capesafe_standard"}:
        stops = STANDARD_STOPS
    elif isinstance(colorscale, str):
        from plotly.colors import get_colorscale

        stops = get_colorscale(colorscale)
    else:
        stops = colorscale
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
    colorscale: str | list = "standard",
    colorbar_title: str = "",
    vmin: float | None = VALUE_MIN,
    vmax: float | None = VALUE_MAX,
    hovertemplate: str | None = None,
    step: int = 4,
    overlay_mask=None,
    overlay_color: str = "#D83A2E",
    overlay_alpha: float = 0.72,
    opacity: float = 1.0,
    show_colorbar: bool = False,
    hover_grid: bool = True,
    hover_field=None,
    hover_label: str = "数值",
    hover_unit: str = "",
    hover_decimals: int = 2,
    name: str = "",
) -> None:
    """把 0.2° 场细化到 0.02° 并用 go.Image 绘制，再叠加透明 hover 网格。

    ``colorscale="standard"`` 时固定 0–8 标准色阶；色标默认不画（由界面统一的
    HTML 0–8 标准色标承载），需要时 ``show_colorbar=True``。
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
    vmin, vmax = float(vmin), float(vmax)

    palette = _palette(colorscale)
    land = ~np.isfinite(fine)
    normalized = np.clip((fine - vmin) / (vmax - vmin), 0.0, 1.0)
    index = np.nan_to_num(normalized * (len(palette) - 1)).astype(np.int16)
    rgba = np.zeros((*fine.shape, 4), dtype=np.uint8)
    land_rgb = np.array(_parse_color(land_color()), dtype=np.uint8)
    rgba[..., :3] = np.where(land[..., None], land_rgb, palette[index])
    rgba[..., 3] = 255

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
    from PIL import Image as _PILImage

    buffer = io.BytesIO()
    _PILImage.fromarray(rgba, mode="RGBA").save(buffer, format="PNG", optimize=True)
    data_uri = "data:image/png;base64," + base64.b64encode(buffer.getvalue()).decode("ascii")
    figure.add_trace(
        go.Image(
            source=data_uri,
            x0=float(fine_lon[0]),
            dx=float(fine_lon[-1] - fine_lon[0]) / max(cols - 1, 1),
            y0=float(fine_lat[0]),
            dy=float(fine_lat[-1] - fine_lat[0]) / max(rows - 1, 1),
            hovertemplate=hovertemplate or "经度 %{x:.2f}°E<br>纬度 %{y:.2f}°<extra></extra>",
            name=name or colorbar_title or "场",
            opacity=opacity,
        )
    )

    # 透明 hover 网格：data URI 的 Image 不带 z 值，叠一层 61×51 的透明 Heatmap，
    # 让鼠标悬停时能读到真实数值（不参与视觉呈现）。
    if hover_grid:
        hover_values = np.asarray(values if hover_field is None else hover_field, dtype=float)
        if hovertemplate is None:
            unit = f" {hover_unit}" if hover_unit else ""
            grid_template = (
                "经度 %{x:.2f}°E<br>纬度 %{y:.2f}°<br>"
                f"{hover_label} %{{customdata[0]:.{hover_decimals}f}}{unit}<extra></extra>"
            )
        else:
            grid_template = hovertemplate
        figure.add_trace(
            go.Heatmap(
                x=lon,
                y=lat,
                z=np.nan_to_num(values, nan=float(vmin)),
                customdata=hover_values[..., np.newaxis],
                colorscale=[[0.0, "rgba(0,0,0,0)"], [1.0, "rgba(0,0,0,0)"]],
                opacity=0.0,
                showscale=False,
                hovertemplate=grid_template,
                hoverongaps=False,
                name="hover-grid",
                showlegend=False,
                zmin=vmin,
                zmax=vmax,
            )
        )

    if show_colorbar:
        th = get_theme()
        figure.add_trace(
            go.Scatter(
                x=[None],
                y=[None],
                mode="markers",
                marker={
                    "colorscale": plotly_colorscale() if colorscale == "standard" else colorscale,
                    "cmin": vmin,
                    "cmax": vmax,
                    "colorbar": {
                        "title": {"text": colorbar_title, "font": {"size": 11, "color": th["map"]["ink"]}},
                        "thickness": 12,
                        "len": 0.86,
                        "tickvals": list(range(0, 9)),
                        "ticktext": [str(i) for i in range(0, 9)],
                        "tickfont": {"size": 10, "color": th["map"]["ink"]},
                        "outlinewidth": 0,
                        "bgcolor": "rgba(0,0,0,0)",
                    },
                },
                showlegend=False,
                hoverinfo="skip",
            )
        )


def coastline_trace(width: float = 1.0, color: str | None = None) -> go.Scatter:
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
        line={"color": color or coast_color(), "width": width},
        hoverinfo="skip",
        showlegend=False,
        name="海岸线",
    )


def wave_arrows(
    lon: np.ndarray,
    lat: np.ndarray,
    mwd: np.ndarray,
    hs: np.ndarray | None = None,
    step: int = 5,
    *,
    scale_min: float = 0.0,
    scale_max: float = 8.0,
    colorscale = None,
    opacity: float = 0.92,
    hover_template: str | None = None,
) -> list[go.Scatter]:
    """波向矢量场：三角箭头指向传播方向，颜色/长度按有效波高分级。

    ``mwd`` 是来向（°），箭头方向为 ``mwd + 180°``（传播方向）。
    ``hover_template`` 为空时箭头不参与悬停（航线页既有行为）；传入 Plotly
    hovertemplate 后每条箭头携带 ``(来向, 传播方向, 局地有效波高)`` 自定义数据，
    供海况监测页的波向箭头显示方向悬停信息。
    """
    from plotly.colors import get_colorscale
    from ui.palette import plotly_colorscale
    if colorscale is None:
        colorscale = plotly_colorscale()

    if hs is not None and np.isfinite(hs).any():
        hs_values = np.asarray(hs, dtype=float)
        hs_min = float(np.nanmin(hs_values))
        hs_max = float(np.nanmax(hs_values))
        if hs_max <= hs_min:
            hs_max = hs_min + 1.0
    else:
        hs_values = None
        hs_min, hs_max = scale_min, scale_max

    stops = get_colorscale(colorscale) if isinstance(colorscale, str) else list(colorscale)
    positions = np.array([stop[0] for stop in stops])
    channels = []
    for _, color in stops:
        if color.startswith("#"):
            channels.append([int(color[1:3], 16), int(color[3:5], 16), int(color[5:7], 16)])
        else:
            parts = color[color.index("(") + 1 : color.index(")")].split(",")
            channels.append([int(float(part)) for part in parts[:3]])
    channels = np.array(channels)

    def color_of(ratio: float) -> str:
        rgb = [
            int(round(float(np.interp(ratio, positions, channels[:, i]))))
            for i in range(3)
        ]
        return f"rgba({rgb[0]},{rgb[1]},{rgb[2]},{opacity})"

    buckets: dict[int, dict[str, list]] = {}
    lat_count, lon_count = mwd.shape
    for j in range(0, lat_count, step):
        for i in range(0, lon_count, step):
            value = mwd[j, i]
            if not np.isfinite(value):
                continue
            ratio = 0.5
            if hs_values is not None and np.isfinite(hs_values[j, i]):
                ratio = (float(hs_values[j, i]) - hs_min) / (hs_max - hs_min)
                ratio = min(max(ratio, 0.0), 1.0)
            level = int(round(ratio * 9))
            angle = np.deg2rad((float(value) + 180.0) % 360.0)
            ux, uy = float(np.sin(angle)), float(np.cos(angle))
            length = 0.32 + 0.38 * ratio
            head_len = length * 0.30
            head_half = length * 0.15
            x0, y0 = float(lon[i]), float(lat[j])
            tip_x, tip_y = x0 + ux * length, y0 + uy * length
            base_x, base_y = tip_x - ux * head_len, tip_y - uy * head_len
            perp_x, perp_y = -uy, ux
            store = buckets.setdefault(
                level,
                {"tail_x": [], "tail_y": [], "tri_x": [], "tri_y": [], "tail_cd": [], "tri_cd": []},
            )
            record = (
                float(value),
                (float(value) + 180.0) % 360.0,
                float(hs_values[j, i]) if hs_values is not None and np.isfinite(hs_values[j, i]) else float("nan"),
            )
            store["tail_x"].extend([x0, base_x, None])
            store["tail_y"].extend([y0, base_y, None])
            store["tail_cd"].extend([record, record, None])
            store["tri_x"].extend(
                [tip_x, base_x + perp_x * head_half, base_x - perp_x * head_half, tip_x, None]
            )
            store["tri_y"].extend(
                [tip_y, base_y + perp_y * head_half, base_y - perp_y * head_half, tip_y, None]
            )
            store["tri_cd"].extend([record, record, record, record, None])

    traces: list[go.Scatter] = []
    for level in sorted(buckets):
        store = buckets[level]
        color = color_of(level / 9.0)
        tail_trace = go.Scatter(
            x=store["tail_x"],
            y=store["tail_y"],
            mode="lines",
            line={"color": color, "width": 1.4},
            name="波向箭头",
            showlegend=False,
        )
        tri_trace = go.Scatter(
            x=store["tri_x"],
            y=store["tri_y"],
            mode="none",
            fill="toself",
            fillcolor=color,
            line={"width": 0, "color": color},
            name="波向箭头",
            showlegend=False,
        )
        if hover_template:
            tail_trace.update(customdata=store["tail_cd"], hovertemplate=hover_template)
            tri_trace.update(customdata=store["tri_cd"], hovertemplate=hover_template, hoveron="points+fills")
        else:
            tail_trace.update(hoverinfo="skip")
            tri_trace.update(hoverinfo="skip")
        traces.append(tail_trace)
        traces.append(tri_trace)
    return traces
