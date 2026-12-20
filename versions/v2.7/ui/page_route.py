# -*- coding: utf-8 -*-
"""页面③：航线风险——起终点 → 大圆航线 → 逐节点风险剖面。

算法来自 B 组 ``api.route_risk``（内部 ``core.route.route_profile``）：
大圆航线 slerp 100 节点、haversine 距离（6371.0088 km）、双线性取风险场、
1 kn = 1.852 km/h；危险航段按两端任一节点等级 ≥2 计入。

沿程风险取自当月风险场（``api.risk_map``，波高 + 波陡 + 风速三指标加权）。
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from core import api
from ui.common import PLOT_CONFIG, page_header
from ui.mapbase import OCEAN_COLOR, basemap_traces, region_axes

DEFAULT_YEAR, DEFAULT_MONTH = 2025, 7

#: 预设航线 (lon1, lat1, lon2, lat2, waypoints)
#: 「开普敦 → 伊丽莎白港」按实际海路：开普敦港外 → 绕厄加勒斯角以南 → 伊丽莎白港外海，
#: 参考 Cape Town 18°27.3′E/33°52.98′S、Cape Agulhas 20°00′E/34°48′S、
#: Port Elizabeth（Cape Recife）25°42′E/34°01′S，全程约 405 nm。
PRESET_ROUTES: dict[str, tuple[float, float, float, float, tuple] | None] = {
    "好望角外海穿越（西 → 东，B 组算例）": (17.0, -35.0, 24.5, -38.5, ()),
    "开普敦 → 伊丽莎白港（绕厄加勒斯角）": (
        18.45,
        -34.10,
        25.60,
        -34.15,
        (
            (18.50, -34.38),  # 绕开 Cape Point 外海
            (19.10, -34.95),  # 向东南
            (20.00, -35.30),  # 厄加勒斯角以南（非洲最南端让出约 25 nm）
            (21.50, -35.25),  # 沿南岸外海东行
            (23.20, -34.80),  # 转向东北
            (24.60, -34.40),  # 接近伊丽莎白港
        ),
    ),
    "开普敦 → 萨尔达尼亚（沿南非西岸）": (18.45, -34.30, 17.95, -33.30, ((18.10, -33.80),)),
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
    waypoints: tuple,
    speed_kn: float,
    year: int,
    month: int,
    ship: str,
    stat: str,
) -> tuple[dict, dict]:
    """取航线剖面（支持途径点分段）与底部风险场。"""
    points = [(lon1, lat1), *[(float(a), float(b)) for a, b in waypoints], (lon2, lat2)]
    profiles = [
        api.route_risk(
            a_lon,
            a_lat,
            b_lon,
            b_lat,
            speed_kn=speed_kn,
            year=year,
            month=month,
            ship=ship,
            stat=stat,
            n_nodes=100,
        )
        for (a_lon, a_lat), (b_lon, b_lat) in zip(points, points[1:])
    ]
    profile = _merge_profiles(profiles, speed_kn)
    risk = api.risk_map(year, month, ship=ship, stat=stat)
    profile = _smooth_profile(profile, risk, speed_kn)
    return profile, risk


def _merge_profiles(profiles: list[dict], speed_kn: float) -> dict:
    """把多段航线拼成一条：节点拼接、里程累计、摘要重新汇总。"""
    if len(profiles) == 1:
        return profiles[0]

    lons, lats, dists, risks, levels = [], [], [], [], []
    offset = 0.0
    for index, profile in enumerate(profiles):
        keep = slice(None) if index == 0 else slice(1, None)  # 去掉与上一段重复的衔接点
        lons.append(np.asarray(profile["lon"], dtype=float)[keep])
        lats.append(np.asarray(profile["lat"], dtype=float)[keep])
        dists.append(np.asarray(profile["dist_km"], dtype=float)[keep] + offset)
        risks.append(np.asarray(profile["risk"], dtype=float)[keep])
        levels.append(np.asarray(profile["level"], dtype=int)[keep])
        offset += float(profile["summary"]["total_km"])

    dist_array = np.concatenate(dists)
    risk_array = np.concatenate(risks)
    level_array = np.concatenate(levels)
    finite = np.isfinite(risk_array)
    total_km = float(dist_array[-1]) if dist_array.size else 0.0
    speed_kmh = float(speed_kn) * 1.852
    if dist_array.size >= 2:
        segment_km = np.diff(dist_array)
        danger_mask = (level_array[1:] >= 2) | (level_array[:-1] >= 2)
        danger_km = float(segment_km[danger_mask].sum())
    else:
        danger_km = 0.0
    max_risk = float(risk_array[finite].max()) if finite.any() else None

    summary = dict(profiles[0]["summary"])
    summary.update(
        {
            "total_km": total_km,
            "total_hours": total_km / speed_kmh if speed_kmh > 0 else 0.0,
            "max_risk": max_risk,
            "danger_km": danger_km,
            "danger_hours": danger_km / speed_kmh if speed_kmh > 0 else 0.0,
        }
    )

    merged = dict(profiles[0])
    merged.update(
        {
            "lon": np.concatenate(lons),
            "lat": np.concatenate(lats),
            "dist_km": dist_array,
            "risk": risk_array,
            "level": level_array,
            "time_h": dist_array / speed_kmh if speed_kmh > 0 else np.zeros_like(dist_array),
            "summary": summary,
            "text": (
                f"航线共 {len(profiles)} 段、全长 {total_km:.1f} km，"
                f"预计 {total_km / speed_kmh:.1f} h；"
                + (
                    f"沿程最大风险 {max_risk:.2f}，危险航段合计 {danger_km:.1f} km。"
                    if max_risk is not None
                    else "该航线不在有效海域内，无法给出沿程风险。"
                )
            ),
        }
    )
    return merged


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

    # 航线全在陆地/有效海域外时 risk 全为 NaN，nanargmax 会抛 ValueError
    if np.isfinite(risk).any():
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
    else:
        figure.add_annotation(
            text="该航线不在有效海域内，无风险剖面",
            xref="paper", yref="paper", x=0.5, y=0.9,
            showarrow=False,
            font={"size": 13, "color": "#b71c1c"},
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


#: 历史航运事故数据（2016 年以来，由 List_Shipping_Accident.xlsx 筛选而来）
ACCIDENTS_FILE = Path(__file__).resolve().parents[1] / "data" / "accidents.json"


@st.cache_data(show_spinner=False)
def _load_accidents() -> list[dict]:
    """读取事故记录；文件不存在时返回空列表（不影响航线页）。"""
    try:
        return json.loads(ACCIDENTS_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []


def _render_accidents() -> None:
    """历史事故板块：表格 + 详情链接（2016 年以来）。"""
    records = _load_accidents()
    if not records:
        return
    st.markdown("#### 历史航运事故（2016 年以来）")
    st.caption(
        "来源：SAMSA 通报、船公司公告、法院与旗国调查报告；共 "
        f"{len(records)} 起。表格用于航线风险参考，非本系统预测结果。"
    )
    rows = [
        {
            "日期": item["date"],
            "船名": item["ship"],
            "位置": item["location"],
            "丢失箱": str(item["lost"]) if item["lost"] is not None else "—",
            "受损箱": str(item["damaged"]) if item["damaged"] is not None else "—",
            "航线": item["route"] or "—",
            "状态": item["status"] or "—",
            # 首个来源链接直接放进表格，点击“打开”即可跳转
            "来源链接": item["links"][0] if item["links"] else "",
        }
        for item in records
    ]
    st.dataframe(
        rows,
        hide_index=True,
        width="stretch",
        column_config={
            "来源链接": st.column_config.LinkColumn(
                "来源链接",
                display_text="打开",
                help="点击打开原始来源（SAMSA / 船公司 / 法院或旗国报告）",
            ),
        },
    )
    with st.expander("事故详情与来源链接", expanded=False):
        for item in records:
            st.markdown(
                f"**{item['date']} · {item['ship']}**（{item['ship_type'] or '船型未注'}）"
            )
            if item["weather"]:
                st.markdown(f"- 天气与海况：{item['weather']}")
            if item["other"]:
                st.markdown(f"- 损害：{item['other']}")
            for link in item["links"]:
                st.markdown(f"- 来源：[{link}]({link})")
            st.divider()


def _catmull_rom(values: np.ndarray, t: np.ndarray) -> np.ndarray:
    """一维 Catmull-Rom 样条插值（首尾自然延拓），用于把航线节点加密成平滑曲线。"""
    n = len(values)
    result = np.empty(len(t), dtype=float)
    for index, position in enumerate(t):
        k = min(max(int(np.floor(position)), 0), n - 2)
        local = position - k
        p0 = values[max(k - 1, 0)]
        p1 = values[k]
        p2 = values[min(k + 1, n - 1)]
        p3 = values[min(k + 2, n - 1)]
        result[index] = 0.5 * (
            2.0 * p1
            + (-p0 + p2) * local
            + (2.0 * p0 - 5.0 * p1 + 4.0 * p2 - p3) * local ** 2
            + (-p0 + 3.0 * p1 - 3.0 * p2 + p3) * local ** 3
        )
    return result


def _nearest_sample(lon: np.ndarray, lat: np.ndarray, grid_lon, grid_lat, values) -> np.ndarray:
    """按最近格点采样风险场；越界返回 NaN（不填零）。"""
    gx = np.asarray(grid_lon, dtype=float)
    gy = np.asarray(grid_lat, dtype=float)
    grid = np.asarray(values, dtype=float)
    lon = np.asarray(lon, dtype=float)
    lat = np.asarray(lat, dtype=float)
    ix = np.abs(gx[None, :] - lon[:, None]).argmin(axis=1)
    iy = np.abs(gy[None, :] - lat[:, None]).argmin(axis=1)
    sampled = grid[iy, ix].astype(float)
    # 超出研究区半格范围的点记为 NaN
    outside = (
        (lon < gx.min() - 0.1) | (lon > gx.max() + 0.1)
        | (lat < gy.min() - 0.1) | (lat > gy.max() + 0.1)
    )
    sampled[outside] = np.nan
    return sampled


def _smooth_profile(profile: dict, risk: dict, speed_kn: float, samples: int = 320) -> dict:
    """用 Catmull-Rom 样条把航线加密成平滑曲线，并重新计算里程/风险/等级。"""
    lon_path = np.asarray(profile["lon"], dtype=float)
    lat_path = np.asarray(profile["lat"], dtype=float)
    if lon_path.size < 3:
        return profile

    t = np.linspace(0.0, lon_path.size - 1.0, samples)
    smooth_lon = _catmull_rom(lon_path, t)
    smooth_lat = _catmull_rom(lat_path, t)

    radius = 6371.0088
    phi1 = np.radians(smooth_lat[:-1])
    phi2 = np.radians(smooth_lat[1:])
    dphi = phi2 - phi1
    dlam = np.radians(smooth_lon[1:] - smooth_lon[:-1])
    a = np.sin(dphi / 2.0) ** 2 + np.cos(phi1) * np.cos(phi2) * np.sin(dlam / 2.0) ** 2
    seg_km = 2.0 * radius * np.arcsin(np.sqrt(np.clip(a, 0.0, 1.0)))
    dist = np.concatenate([[0.0], np.cumsum(seg_km)])

    sampled = _nearest_sample(smooth_lon, smooth_lat, risk["lon"], risk["lat"], risk["values"])
    level = np.full(sampled.shape, -1, dtype=int)
    finite = np.isfinite(sampled)
    level[finite] = np.digitize(sampled[finite], (0.25, 0.5, 0.75))

    speed_kmh = float(speed_kn) * 1.852
    total_km = float(dist[-1])
    danger_mask = (level[1:] >= 2) | (level[:-1] >= 2)
    danger_km = float(np.diff(dist)[danger_mask].sum()) if dist.size > 1 else 0.0
    max_risk = float(sampled[finite].max()) if finite.any() else None

    summary = dict(profile["summary"])
    summary.update(
        {
            "total_km": total_km,
            "total_hours": total_km / speed_kmh if speed_kmh > 0 else 0.0,
            "max_risk": max_risk,
            "danger_km": danger_km,
            "danger_hours": danger_km / speed_kmh if speed_kmh > 0 else 0.0,
        }
    )

    smoothed = dict(profile)
    smoothed.update(
        {
            "lon": smooth_lon,
            "lat": smooth_lat,
            "dist_km": dist,
            "risk": sampled,
            "level": level,
            "time_h": dist / speed_kmh if speed_kmh > 0 else np.zeros_like(dist),
            "summary": summary,
            "text": (
                f"航线全长 {total_km:.1f} km，预计 {total_km / speed_kmh:.1f} h；"
                + (
                    f"沿程最大风险 {max_risk:.2f}，危险航段合计 {danger_km:.1f} km。"
                    if max_risk is not None
                    else "该航线不在有效海域内，无法给出沿程风险。"
                )
            ),
        }
    )
    return smoothed


def _handle_box_selection(chart_state) -> None:
    """地图框选 → 取框中心作为途径点候选。

    Streamlit 的 Plotly 只把框选（box）传回后端，单击任意位置传不回；
    所以“点图取点”用框选实现：拖一个框，取框中心，再填入下方表格细化。
    """
    selection = getattr(chart_state, "selection", None)
    if selection is None and isinstance(chart_state, dict):
        selection = chart_state.get("selection")
    boxes = None
    if selection is not None:
        boxes = getattr(selection, "box", None)
        if boxes is None and isinstance(selection, dict):
            boxes = selection.get("box")
    if boxes:
        box = boxes[0]
        x_range = box.get("x") if isinstance(box, dict) else getattr(box, "x", None)
        y_range = box.get("y") if isinstance(box, dict) else getattr(box, "y", None)
        if x_range and y_range and len(x_range) == 2 and len(y_range) == 2:
            center_lon = round((float(x_range[0]) + float(x_range[1])) / 2.0, 2)
            center_lat = round((float(y_range[0]) + float(y_range[1])) / 2.0, 2)
            # 框选后自动追加为途径点（同一位置不重复追加）
            if st.session_state.get("_route_last_box") != (center_lon, center_lat):
                st.session_state["_route_last_box"] = (center_lon, center_lat)
                st.session_state.setdefault("route_extra_waypoints", []).append(
                    (center_lon, center_lat)
                )
                st.rerun()
            st.info(
                f"已自动加入途径点：{center_lon:.2f}°E、{abs(center_lat):.2f}°S"
                "（可在上方表格里改成精确坐标）"
            )

    extra = list(st.session_state.get("route_extra_waypoints") or [])
    if extra:
        st.markdown("**框选途径点（按序号连接）**")
        header = st.columns([0.35, 1.7, 0.5, 0.5, 0.5])
        header[0].caption("#")
        header[1].caption("坐标（°E / °S）")
        for index, (lon, lat) in enumerate(extra):
            row = st.columns([0.35, 1.7, 0.5, 0.5, 0.5])
            row[0].write(f"{index + 1}")
            row[1].write(f"{lon:.2f} / {abs(lat):.2f}")
            if row[2].button("↑", key=f"box_up_{index}", disabled=index == 0, help="上移（提前经过）"):
                extra[index - 1], extra[index] = extra[index], extra[index - 1]
                st.session_state["route_extra_waypoints"] = extra
                st.rerun()
            if row[3].button("↓", key=f"box_down_{index}", disabled=index == len(extra) - 1, help="下移（推后经过）"):
                extra[index + 1], extra[index] = extra[index], extra[index + 1]
                st.session_state["route_extra_waypoints"] = extra
                st.rerun()
            if row[4].button("✕", key=f"box_del_{index}", help="删除这个点"):
                extra.pop(index)
                st.session_state["route_extra_waypoints"] = extra
                st.rerun()
        undo_columns = st.columns([1.4, 1.4])
        if undo_columns[0].button("撤回上一个", icon="↩️", key="route_undo_box", width="stretch"):
            extra.pop()
            st.session_state["route_extra_waypoints"] = extra
            st.rerun()
        if undo_columns[1].button("清空全部", icon="🗑️", key="route_clear_box_points", width="stretch"):
            st.session_state.pop("route_extra_waypoints", None)
            st.rerun()


def _controls(years: list[int]) -> dict:
    """页面上方的航线与场景控件。"""
    st.caption(
        "坐标范围：经度 14—26°E、纬度 -44—-28°（南纬填负值，如 34.5°S 填 -34.5）。"
    )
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
            "起点经度 (°E，14—26)", min_value=14.0, max_value=26.0, value=17.0, step=0.1, key="route_lon1"
        )
        lat1 = coordinate_columns[1].number_input(
            "起点纬度 (°，-44—-28)", min_value=-44.0, max_value=-28.0, value=-35.0, step=0.1, key="route_lat1"
        )
        lon2 = coordinate_columns[2].number_input(
            "终点经度 (°E，14—26)", min_value=14.0, max_value=26.0, value=24.5, step=0.1, key="route_lon2"
        )
        lat2 = coordinate_columns[3].number_input(
            "终点纬度 (°，-44—-28)", min_value=-44.0, max_value=-28.0, value=-38.5, step=0.1, key="route_lat2"
        )
        preset_waypoints: tuple = ()
    else:
        lon1, lat1, lon2, lat2, preset_waypoints = preset_coords
        waypoint_text = (
            "、".join(f"{lon:.2f}°E/{abs(lat):.2f}°S" for lon, lat in preset_waypoints)
            if preset_waypoints
            else "无"
        )
        st.caption(
            f"起点 {lon1:.2f}°E、{abs(lat1):.2f}°S → 终点 {lon2:.2f}°E、{abs(lat2):.2f}°S；"
            f"内置途径点：{waypoint_text}"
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

    with st.expander("航线途径点（可选，最多 5 个）", expanded=False):
        st.caption(
            "填 1—5 个中间点，航线按「起点 → 途径点 → 终点」分段连接，图上呈折线/曲线；"
            "不填则走两点大圆航线。表中加行即增加一个途径点。经度范围 14—26°E、纬度 -44—-28°。"
        )
        waypoint_table = st.data_editor(
            pd.DataFrame(
                {
                    "经度 (°E)": pd.Series(dtype="float64"),
                    "纬度 (°)": pd.Series(dtype="float64"),
                }
            ),
            num_rows="dynamic",
            width="stretch",
            key="route_waypoint_table",
            column_config={
                # 不在列配置里设 min/max：Streamlit 对空表的列配置会串位，
                # 曾出现经度被钳到 -28（纬度的上界）的问题；范围改在说明里提示。
                "经度 (°E)": st.column_config.NumberColumn(step=0.1, format="%.2f"),
                "纬度 (°)": st.column_config.NumberColumn(step=0.1, format="%.2f"),
            },
        )
    user_waypoints = tuple(
        (float(row["经度 (°E)"]), float(row["纬度 (°)"]))
        for _, row in waypoint_table.iterrows()
        if pd.notna(row["经度 (°E)"]) and pd.notna(row["纬度 (°)"])
    )[:5]
    waypoints = tuple(preset_waypoints) + user_waypoints

    return {
        "lon1": float(lon1),
        "lat1": float(lat1),
        "lon2": float(lon2),
        "lat2": float(lat2),
        "waypoints": waypoints,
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
    extra_points = tuple(st.session_state.get("route_extra_waypoints") or [])
    if extra_points:
        options["waypoints"] = tuple(options["waypoints"]) + extra_points
    if options["lon1"] == options["lon2"] and options["lat1"] == options["lat2"]:
        st.warning("起点与终点重合，请重新选择。", icon="📍")
        return
    if options["waypoints"]:
        st.caption(
            f"含 {len(options['waypoints'])} 个途径点，航线共 "
            f"{len(options['waypoints']) + 1} 段（图上按段连接，呈折线/曲线）。"
        )

    try:
        profile, risk = _load_route(**options)
    except (ValueError, FileNotFoundError, OSError, KeyError) as exc:
        st.error(f"{type(exc).__name__}: {exc}", title="航线计算失败", icon="⚠️")
        return

    summary = profile["summary"]
    max_risk = summary.get("max_risk")
    danger_km = summary.get("danger_km")
    danger_hours = summary.get("danger_hours")
    metrics = st.columns(4)
    metrics[0].metric("航线全长", f"{summary['total_km']:.1f} km")
    metrics[1].metric("预计航时", f"{summary['total_hours']:.1f} h")
    # 航线若全部落在陆地/有效海域外，风险采样为 NaN，summary 里对应字段为 None
    metrics[2].metric(
        "沿程最大风险",
        "—" if max_risk is None else f"{float(max_risk):.2f}",
        help="航线不经过有效海域（或全在陆地上）时显示“—”。",
    )
    metrics[3].metric(
        "危险航段（≥ 危险级）",
        "—"
        if danger_km is None or danger_hours is None
        else f"{float(danger_km):.1f} km / {float(danger_hours):.1f} h",
    )
    if max_risk is None:
        st.warning(
            "该航线没有落在有效海域内的节点（可能贴着海岸或穿过陆地），"
            "因此无法给出沿程风险；请调整起终点或换一条预设航线。",
            icon="⚠️",
        )

    box_mode = st.checkbox(
        "框选取点模式（勾选后拖框 = 加途径点；不勾选时左键拖动平移、滚轮缩放）",
        value=False,
        key="route_box_mode",
    )
    left, right = st.columns([1.25, 1], gap="medium")
    with left:
        route_figure = _risk_map_figure(profile, risk)
        # dragmode 是 layout 属性：默认拖动平移；勾选“框选取点模式”时改为拖框
        route_figure.update_layout(dragmode="select" if box_mode else "pan")
        chart_state = st.plotly_chart(
            route_figure,
            width="stretch",
            key="route_map_chart",
            on_select="rerun",
            selection_mode=("box",),
            config=PLOT_CONFIG,
            alt="风险场与航线；不勾选时左键拖动平移、滚轮缩放，勾选后可拖框加途径点",
        )
        _handle_box_selection(chart_state)
    with right:
        profile_figure = _profile_figure(profile)
        profile_figure.update_layout(dragmode="pan")
        st.plotly_chart(
            profile_figure,
            width="stretch",
            key="route_profile_chart",
            config=PLOT_CONFIG,
            alt="沿程风险剖面对比距离与风险指数",
        )
        st.success(profile["text"], icon="🚢")

    st.caption(
        "口径：大圆航线 slerp 100 节点、haversine 距离（6371.0088 km）、1 kn = 1.852 km/h；"
        "危险航段按两端任一节点风险等级 ≥2（危险 / 极端）计入。"
        f"沿程风险取自 {profile['year']} 年 {profile['month']} 月风险场"
        f"（{risk['stat_label']}）；{risk['note']}。"
    )

    st.divider()
    _render_accidents()
