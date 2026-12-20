# -*- coding: utf-8 -*-
"""页面③：航线风险——起终点 → 大圆航线 → 逐节点风险剖面。

算法来自 B 组 ``api.route_risk``（内部 ``core.route.route_profile``）：
大圆航线 slerp 100 节点、haversine 距离（6371.0088 km）、双线性取风险场、
1 kn = 1.852 km/h；危险航段按两端任一节点等级 ≥2 计入。

沿程风险取自当月风险场（``api.risk_map``，波高 + 波陡 + 风速三指标加权）。
"""

from __future__ import annotations

import numpy as np
import plotly.graph_objects as go
import streamlit as st

from core import api
from ui.common import page_header
from ui.mapbase import OCEAN_COLOR, basemap_traces, region_axes

DEFAULT_YEAR, DEFAULT_MONTH = 2025, 7

#: 预设航线（lon1, lat1, lon2, lat2）
PRESET_ROUTES: dict[str, tuple[float, float, float, float] | None] = {
    "好望角外海穿越（西 → 东，B 组算例）": (17.0, -35.0, 24.5, -38.5),
    "开普敦 → 伊丽莎白港（近岸）": (18.42, -33.93, 25.60, -33.96),
    "开普敦 → 萨尔达尼亚（沿南非西岸）": (18.42, -33.93, 17.95, -33.00),
    "自定义起终点": None,
}

#: 船型显示名 → api 船型键
SHIP_CHOICES: dict[str, str] = {
    "集装箱船": "container",
    "散货船": "bulk",
    "油轮": "tanker",
}

#: 风险统计方式
STAT_CHOICES: dict[str, str] = {
    "该月平均（典型海况）": "mean",
    "该月第 95 百分位（极端情景）": "p95",
    "该月最大（最不利情景）": "max",
}

#: 四级风险配色（安全 / 注意 / 危险 / 极端）
LEVEL_COLORS = ("#2e7d32", "#f9a825", "#ef6c00", "#c62828")


@st.cache_data(show_spinner="正在计算航线风险…", max_entries=24)
def _load_route(
    lon1: float,
    lat1: float,
    lon2: float,
    lat2: float,
    speed_kn: float,
    year: int,
    month: int,
    ship: str,
    stat: str,
) -> tuple[dict, dict]:
    """取航线剖面与底部风险场。"""
    profile = api.route_risk(
        lon1,
        lat1,
        lon2,
        lat2,
        speed_kn=speed_kn,
        year=year,
        month=month,
        ship=ship,
        stat=stat,
        n_nodes=100,
    )
    risk = api.risk_map(year, month, ship=ship, stat=stat)
    return profile, risk


def _risk_map_figure(profile: dict, risk: dict) -> go.Figure:
    """风险场底图 + 航线 + 逐节点风险着色。"""
    figure = go.Figure()
    for trace in basemap_traces():
        figure.add_trace(trace)

    figure.add_trace(
        go.Heatmap(
            z=np.asarray(risk["values"], dtype=float),
            x=np.asarray(risk["lon"], dtype=float),
            y=np.asarray(risk["lat"], dtype=float),
            colorscale="RdYlGn_r",
            zmin=0.0,
            zmax=1.0,
            colorbar={"title": {"text": "风险指数 R"}, "thickness": 14},
            hovertemplate=(
                "经度 %{x:.2f}°E<br>纬度 %{y:.2f}°<br>风险指数 %{z:.3f}"
                "<extra></extra>"
            ),
            connectgaps=False,
        )
    )

    lon = np.asarray(profile["lon"], dtype=float)
    lat = np.asarray(profile["lat"], dtype=float)
    level = np.asarray(profile["level"], dtype=int)
    risk_values = np.asarray(profile["risk"], dtype=float)

    figure.add_trace(
        go.Scatter(
            x=lon,
            y=lat,
            mode="lines",
            line={"color": "#1c2833", "width": 2.4},
            name="航线",
            hoverinfo="skip",
        )
    )
    figure.add_trace(
        go.Scatter(
            x=lon,
            y=lat,
            mode="markers",
            marker={
                "size": 7,
                "color": [LEVEL_COLORS[min(max(int(value), 0), 3)] for value in level],
                "line": {"color": "#ffffff", "width": 0.6},
            },
            customdata=np.column_stack(
                [
                    np.asarray(profile["dist_km"], dtype=float),
                    risk_values,
                    level.astype(float),
                ]
            ),
            hovertemplate=(
                "经度 %{x:.2f}°E<br>纬度 %{y:.2f}°<br>"
                "里程 %{customdata[0]:.1f} km<br>"
                "风险 %{customdata[1]:.3f}（等级 %{customdata[2]:.0f}）"
                "<extra></extra>"
            ),
            name="沿程节点",
            showlegend=False,
        )
    )

    # 起终点：三角形 / 星形
    figure.add_trace(
        go.Scatter(
            x=[lon[0]],
            y=[lat[0]],
            mode="markers+text",
            marker={"size": 14, "color": "#0b6e99", "symbol": "triangle-up"},
            text=["起点"],
            textposition="top center",
            name="起点",
            showlegend=False,
        )
    )
    figure.add_trace(
        go.Scatter(
            x=[lon[-1]],
            y=[lat[-1]],
            mode="markers+text",
            marker={"size": 15, "color": "#6a1b9a", "symbol": "star"},
            text=["终点"],
            textposition="top center",
            name="终点",
            showlegend=False,
        )
    )

    figure.update_layout(
        title={
            "text": (
                f"{profile['year']} 年 {profile['month']} 月 风险场"
                f"（{profile['ship']['name_cn']}，{risk['stat_label']}）与航线"
            ),
            "font": {"size": 15},
        },
        height=560,
        margin={"l": 64, "r": 10, "t": 56, "b": 56},
        plot_bgcolor=OCEAN_COLOR,
        showlegend=False,
        **region_axes(),
    )
    return figure


def _profile_figure(profile: dict) -> go.Figure:
    """沿程风险剖面：距离—风险曲线 + 危险航段标红 + 三级阈值参考线。"""
    dist = np.asarray(profile["dist_km"], dtype=float)
    risk = np.asarray(profile["risk"], dtype=float)
    level = np.asarray(profile["level"], dtype=int)

    figure = go.Figure()
    figure.add_trace(
        go.Scatter(
            x=dist,
            y=risk,
            mode="lines",
            line={"color": "#0b6e99", "width": 2},
            name="沿程风险",
            hovertemplate=(
                "里程 %{x:.1f} km<br>风险 %{y:.3f}<extra></extra>"
            ),
        )
    )

    danger = level >= 2
    if danger.any():
        figure.add_trace(
            go.Scatter(
                x=dist[danger],
                y=risk[danger],
                mode="markers",
                marker={"size": 6, "color": LEVEL_COLORS[2]},
                name="危险航段",
                hovertemplate=(
                    "危险节点<br>里程 %{x:.1f} km<br>风险 %{y:.3f}<extra></extra>"
                ),
            )
        )

    max_index = int(np.nanargmax(risk))
    figure.add_trace(
        go.Scatter(
            x=[dist[max_index]],
            y=[risk[max_index]],
            mode="markers+text",
            marker={"size": 12, "color": LEVEL_COLORS[3], "symbol": "x"},
            text=[f"最大 {risk[max_index]:.2f}"],
            textposition="top center",
            name="最大风险",
            showlegend=False,
        )
    )

    for value in (0.25, 0.5, 0.75):
        figure.add_hline(
            y=value,
            line={"color": "#b0bec5", "width": 0.8, "dash": "dot"},
        )

    figure.update_layout(
        title={"text": "沿程风险剖面（虚线：0.25 / 0.50 / 0.75 分级线）", "font": {"size": 14}},
        height=300,
        margin={"l": 60, "r": 12, "t": 44, "b": 44},
        xaxis={"title": "沿航线里程 (km)", "showgrid": True, "gridcolor": "rgba(120,120,120,0.15)"},
        yaxis={
            "title": "风险指数 R",
            "range": [0.0, 1.0],
            "showgrid": True,
            "gridcolor": "rgba(120,120,120,0.15)",
        },
        showlegend=False,
    )
    return figure


def _controls(years: list[int]) -> dict:
    """页面上方的航线与场景控件。"""
    with st.container(horizontal=True):
        preset = st.selectbox(
            "预设航线", list(PRESET_ROUTES), index=0, key="route_preset"
        )
        ship_label = st.selectbox("船型", list(SHIP_CHOICES), index=0, key="route_ship")
        year = st.selectbox(
            "年份",
            years,
            index=years.index(DEFAULT_YEAR) if DEFAULT_YEAR in years else len(years) - 1,
            key="route_year",
        )
        month = st.selectbox(
            "月份",
            list(range(1, 13)),
            index=DEFAULT_MONTH - 1,
            format_func=lambda value: f"{value} 月",
            key="route_month",
        )

    preset_coords = PRESET_ROUTES[preset]
    if preset_coords is None:
        coordinate_columns = st.columns(4)
        lon1 = coordinate_columns[0].number_input(
            "起点经度 (°E)", min_value=14.0, max_value=26.0, value=17.0, step=0.1, key="route_lon1"
        )
        lat1 = coordinate_columns[1].number_input(
            "起点纬度 (°)", min_value=-44.0, max_value=-28.0, value=-35.0, step=0.1, key="route_lat1"
        )
        lon2 = coordinate_columns[2].number_input(
            "终点经度 (°E)", min_value=14.0, max_value=26.0, value=24.5, step=0.1, key="route_lon2"
        )
        lat2 = coordinate_columns[3].number_input(
            "终点纬度 (°)", min_value=-44.0, max_value=-28.0, value=-38.5, step=0.1, key="route_lat2"
        )
    else:
        lon1, lat1, lon2, lat2 = preset_coords
        st.caption(
            f"起点 {lon1:.2f}°E、{abs(lat1):.2f}°S → 终点 {lon2:.2f}°E、{abs(lat2):.2f}°S"
        )

    with st.container(horizontal=True):
        speed = st.number_input(
            "航速 (kn)",
            min_value=5.0,
            max_value=35.0,
            value=20.0,
            step=0.5,
            key="route_speed",
            help="不填按船型设计航速；集装箱 20 kn、散货 14 kn、油轮 15 kn。",
        )
        stat_label = st.selectbox(
            "风险统计方式", list(STAT_CHOICES), index=0, key="route_stat"
        )

    return {
        "lon1": float(lon1),
        "lat1": float(lat1),
        "lon2": float(lon2),
        "lat2": float(lat2),
        "speed_kn": float(speed),
        "year": int(year),
        "month": int(month),
        "ship": SHIP_CHOICES[ship_label],
        "stat": STAT_CHOICES[stat_label],
    }


def render() -> None:
    """页面入口：起终点 + 船型 + 年月 → 航线风险剖面。"""
    page_header(
        "航线风险",
        "起终点 → 大圆航线 100 节点 → 逐节点风险剖面；风险场为波高 + 波陡 + 风速三指标加权。",
        badge="③",
    )

    status = api.data_status()
    if not status["data_available"]:
        st.error("未找到海浪数据或阈值缓存，页面暂不可用。", icon="🗂️")
        return

    options = _controls(status["years"])
    if options["lon1"] == options["lon2"] and options["lat1"] == options["lat2"]:
        st.warning("起点与终点重合，请重新选择。", icon="📍")
        return

    try:
        profile, risk = _load_route(**options)
    except (ValueError, FileNotFoundError, OSError, KeyError) as exc:
        st.error(f"{type(exc).__name__}: {exc}", title="航线计算失败", icon="⚠️")
        return

    summary = profile["summary"]
    metrics = st.columns(4)
    metrics[0].metric("航线全长", f"{summary['total_km']:.1f} km")
    metrics[1].metric("预计航时", f"{summary['total_hours']:.1f} h")
    metrics[2].metric("沿程最大风险", f"{summary['max_risk']:.2f}")
    metrics[3].metric(
        "危险航段（≥ 危险级）",
        f"{summary['danger_km']:.1f} km / {summary['danger_hours']:.1f} h",
    )

    left, right = st.columns([1.25, 1], gap="medium")
    with left:
        st.plotly_chart(
            _risk_map_figure(profile, risk),
            width="stretch",
            key="route_map_chart",
            alt="风险场与航线，节点按四级风险着色",
        )
    with right:
        st.plotly_chart(
            _profile_figure(profile),
            width="stretch",
            key="route_profile_chart",
            alt="沿程风险剖面对比距离与风险指数",
        )
        st.success(profile["text"], icon="🚢")

    st.caption(
        "口径：大圆航线 slerp 100 节点、haversine 距离（6371.0088 km）、1 kn = 1.852 km/h；"
        "危险航段按两端任一节点风险等级 ≥2（危险 / 极端）计入。"
        f"沿程风险取自 {profile['year']} 年 {profile['month']} 月风险场"
        f"（{risk['stat_label']}）；{risk['note']}。"
    )
