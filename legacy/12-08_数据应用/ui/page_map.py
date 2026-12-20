"""波高地图页：把有效波高月平均场画到区域底图（陆地 + 海岸线）上。

底图来自项目自带的 Natural Earth 110m 轮廓（core.geo 解码），在经纬度笛卡尔坐标上
绘制，完全离线：不需要 cartopy、不需要瓦片服务、也不需要联网。
"""

from __future__ import annotations

import numpy as np
import plotly.graph_objects as go
import streamlit as st

from core.data import load_field
from core.geo import world_coastlines, world_country_rings

YEAR_MIN, YEAR_MAX = 2016, 2025
DEFAULT_YEAR, DEFAULT_MONTH = 2025, 1

# 视图范围：研究区 15–25°E、42–30°S 外扩一点，带上南非海岸线做参照。
LON_RANGE = (14.0, 26.0)
LAT_RANGE = (-44.0, -28.0)
TICK_STEP = 2.0
# 底图裁取范围比视图再大一点，避免边缘多边形被截断。
BASE_MARGIN = 3.0

LAND_COLOR = "#e7edf2"
COAST_COLOR = "#aab6c0"
OCEAN_COLOR = "#e9f3fa"
GRID_COLOR = "#cfd8e0"


@st.cache_data(show_spinner="正在读取波高场…")
def _load_month(year: int, month: int) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """读取某年某月的有效波高月平均场，返回 (lat, lon, values)。"""
    lat, lon, values = load_field(year, month, var="swh")
    return (
        np.asarray(lat, dtype=float),
        np.asarray(lon, dtype=float),
        np.asarray(values, dtype=float),
    )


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


def _basemap_traces() -> list[go.Scatter]:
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
    for line in world_coastlines():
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


def _make_figure(
    year: int,
    month: int,
    lat: np.ndarray,
    lon: np.ndarray,
    values: np.ndarray,
) -> go.Figure:
    """在区域底图上画有效波高：陆地、海岸线在下，热力图在上。"""
    figure = go.Figure()
    for trace in _basemap_traces():
        figure.add_trace(trace)

    figure.add_trace(
        go.Heatmap(
            z=values,
            x=lon,
            y=lat,
            colorscale="Viridis",
            colorbar={"title": {"text": "有效波高 (m)"}, "thickness": 14},
            hovertemplate="经度 %{x:.2f}°E<br>纬度 %{y:.2f}°<br>有效波高 %{z:.2f} m<extra></extra>",
            connectgaps=False,  # 缺测格点留空，露出底图
        )
    )

    figure.update_layout(
        title={"text": f"{year} 年 {month} 月 有效波高"},
        height=600,
        margin={"l": 64, "r": 10, "t": 56, "b": 56},
        plot_bgcolor=OCEAN_COLOR,
        showlegend=False,
        xaxis={
            "title": "经度 (°E)",
            "range": list(LON_RANGE),
            "dtick": TICK_STEP,
            "showgrid": True,
            "gridcolor": GRID_COLOR,
            "zeroline": False,
        },
        yaxis={
            "title": "纬度 (°)",
            "range": list(LAT_RANGE),
            "dtick": TICK_STEP,
            "showgrid": True,
            "gridcolor": GRID_COLOR,
            "zeroline": False,
            "scaleanchor": "x",
            "scaleratio": 1,
            "constrain": "domain",
        },
    )
    return figure


def render() -> None:
    """页面入口：选年月，把有效波高画到区域地图上。"""
    with st.container(horizontal=True):
        year = st.slider("年份", YEAR_MIN, YEAR_MAX, DEFAULT_YEAR, step=1, key="map_year")
        month = st.slider("月份", 1, 12, DEFAULT_MONTH, step=1, format="%d 月", key="map_month")

    try:
        lat, lon, values = _load_month(int(year), int(month))
    except FileNotFoundError as exc:
        st.error(str(exc), title="找不到分年数据文件")
        st.caption("请把 cmems_wave_2016.nc … cmems_wave_2025.nc 放进项目的 data/raw/ 目录。")
        return
    except ValueError as exc:
        st.error(str(exc), title="数据读取失败")
        return

    if not np.isfinite(values).any():
        st.warning("该年月没有可用的有效波高数据，请换一个年月。", title="无数据")
        return

    st.plotly_chart(
        _make_figure(int(year), int(month), lat, lon, values),
        height=600,
        key="map_swh_chart",
        alt=f"{year} 年 {month} 月区域有效波高月平均分布（含海岸线底图）",
    )
    st.caption(
        "底图为项目自带的 Natural Earth 110m 陆地与海岸线（离线绘制，无瓦片服务）；"
        "色标为月平均有效波高（m），缺测格点露出底图；月平均场不用于 P95/P99 计算。"
    )
