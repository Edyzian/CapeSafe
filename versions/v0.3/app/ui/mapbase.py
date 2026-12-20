# -*- coding: utf-8 -*-
"""公共底图与坐标轴：研究区视图 + 离线 Natural Earth 海岸线。

① 海况监测与 ③ 航线风险共用同一套底图参数，保证两页视觉一致：
研究区 14–26°E、44–28°S，2° 刻度，陆地浅灰填充 + 海岸线描边。
底图来自项目自带的 110m topojson（:mod:`core.geo`），完全离线。
"""

from __future__ import annotations

import plotly.graph_objects as go

from core.geo import world_coastlines, world_country_rings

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


def region_axes() -> dict:
    """研究区视图的 xaxis/yaxis 配置。"""
    return {
        "xaxis": {
            "title": "经度 (°E)",
            "range": list(LON_RANGE),
            "dtick": TICK_STEP,
            "showgrid": True,
            "gridcolor": GRID_COLOR,
            "zeroline": False,
        },
        "yaxis": {
            "title": "纬度 (°)",
            "range": list(LAT_RANGE),
            "dtick": TICK_STEP,
            "showgrid": True,
            "gridcolor": GRID_COLOR,
            "zeroline": False,
            "constrain": "domain",
        },
    }
