# -*- coding: utf-8 -*-
"""页面⑤：航向航速优化——安全约束下的候选方案网格寻优。

界面布局参照“船舶遭遇海浪分析 + 航向航速优化结果”仪表盘：
* 顶部：优化参数条与 6 个结果数字卡；
* 中部：遭遇风险方位玫瑰 + 候选方案矩阵；
* 下部：优化前后航线对比图 + 方向谱（由 Hs / Tm02 / 主波向重构）；
* 末尾：沿程遭遇风险带 + 原计划 / 优化方案对比表。

数值口径提醒
------------
* 风险指数来自 B 组 v0.3（波高 + 波陡 + 风速）；航向/航速通过“遭遇修正系数”
  影响沿程风险——横浪（|sinβ|）与接近 12 s 典型横摇周期时风险放大，
  这是工程近似，未用实船数据校准；
* 燃油指数 ∝ V³·h，仅用于方案比较，不是实船油耗；
* 方向谱由 Hs / Tm02 / 主波向重构（JONSWAP + cos^{2s}），不是实测二维谱。
"""

from __future__ import annotations

import numpy as np
import plotly.graph_objects as go
import streamlit as st
from plotly.subplots import make_subplots

from core import api, voyage, wave_spectrum
from html import escape
from ui.common import (
    PLOT_CONFIG, render_footer, html_table, page_header, card_head as section,
    kpi_row, apply_plotly_theme, show_colorbar
)
from ui.mapbase import add_field_image, coastline_trace, style_map_figure, wave_arrows
from ui.theme import get_theme
from ui.spectrum_charts import encounter_rose_figure, spectrum_figure


def ticker(items):
    cells = "".join(f"<span>{escape(k)}<b>{escape(v)}</b></span>" for k, v in items)
    st.html(f'<div class="cs-voyage-facts">{cells}</div>')


DEFAULT_YEAR, DEFAULT_MONTH = 2025, 7

SHIP_CHOICES: dict[str, str] = {
    "集装箱船": "container",
    "散货船": "bulk",
    "油轮": "tanker",
}
STAT_CHOICES: dict[str, str] = {
    "该月平均（典型海况）": "mean",
    "该月第 95 百分位（极端情景）": "p95",
    "该月最大（最不利情景）": "max",
}
ROUTE_PRESETS: dict[str, tuple[float, float, float, float] | None] = {
    "好望角外海穿越（西 → 东，B 组算例）": (17.0, -35.0, 24.5, -38.5),
    "开普敦 → 伊丽莎白港（近岸）": (18.42, -33.93, 25.60, -33.96),
    "自定义起终点": None,
}

FACTOR_SCALE = [
    [0.00, "#10b981"],
    [0.35, "#facc15"],
    [0.70, "#fb923c"],
    [1.00, "#ef4444"],
]
OBJECTIVE_SCALE = [
    [0.0, "#10b981"],
    [0.35, "#84cc16"],
    [0.55, "#facc15"],
    [0.75, "#fb923c"],
    [1.0, "#ef4444"],
]


# ---------------------------------------------------------------------------
# 缓存计算
# ---------------------------------------------------------------------------
@st.cache_data(show_spinner=False, max_entries=12)
def _sweep(
    year: int,
    month: int,
    ship: str,
    stat: str,
    lon1: float,
    lat1: float,
    lon2: float,
    lat2: float,
    speeds: tuple,
    offsets: tuple,
) -> dict:
    return voyage.sweep_candidates(
        year,
        month,
        ship,
        stat,
        lon1,
        lat1,
        lon2,
        lat2,
        list(speeds),
        list(offsets),
    )


# ---------------------------------------------------------------------------
# 图
# ---------------------------------------------------------------------------
def _candidate_heatmap_figure(result: dict, best: dict | None, r_max: float) -> go.Figure:
    colors = get_theme()["colors"]
    speeds, offsets, matrix = voyage.objective_matrix(result)
    figure = go.Figure(
        go.Heatmap(
            x=speeds,
            y=offsets,
            z=matrix,
            colorscale=OBJECTIVE_SCALE,
            zmin=0.0,
            zmax=1.0,
            zsmooth=False,
            colorbar={
                "title": {"text": "综合代价 J", "font": {"size": 10.5, "color": colors["ink_soft"]}},
                "thickness": 11,
                "len": 0.82,
                "outlinewidth": 0,
                "tickfont": {"size": 9.5, "color": colors["ink_soft"]},
            },
            hovertemplate="航速 %{x:.1f} kn<br>偏移 %{y:+.2f}°<br>综合代价 J %{z:.3f}<extra></extra>",
            hoverongaps=False,
        )
    )
    # 不可行候选打叉
    bad_x, bad_y, bad_text = [], [], []
    for row in result.get("rows", []):
        if not row.get("valid") or "objective" not in row:
            continue
        if np.isfinite(row.get("max_risk", np.nan)) and float(row["max_risk"]) > float(r_max):
            bad_x.append(float(row["speed_kn"]))
            bad_y.append(float(row["offset_deg"]))
            bad_text.append(f"Rmax {row['max_risk']:.2f}")
    if bad_x:
        figure.add_trace(
            go.Scatter(
                x=bad_x,
                y=bad_y,
                mode="markers",
                marker={"symbol": "x-thin", "size": 9, "color": "rgba(255,255,255,0.42)"},
                hoverinfo="skip",
                showlegend=False,
            )
        )
    if best is not None:
        figure.add_trace(
            go.Scatter(
                x=[float(best["speed_kn"])],
                y=[float(best["offset_deg"])],
                mode="markers+text",
                marker={
                    "symbol": "star",
                    "size": 16,
                    "color": colors["accent"],
                    "line": {"color": colors["card"], "width": 1.2},
                },
                text=["选中"],
                textposition="top center",
                textfont={"size": 10.5, "color": colors["ink"]},
                hoverinfo="skip",
                showlegend=False,
            )
        )
    figure.update_layout(
        height=420,
        margin={"l": 44, "r": 8, "t": 8, "b": 34},
        showlegend=False,
        xaxis={
            "title": "候选航速 (kn)",
            "tickvals": speeds,
            "ticktext": [f"{v:.0f}" for v in speeds],
        },
        yaxis={
            "title": "航线横向偏移 (°)",
            "tickvals": offsets,
            "ticktext": [f"{v:+.2f}" for v in offsets],
        },
    )
    figure.update_layout(height=420)
    return apply_plotly_theme(figure)


def _optimized_map_figure(
    baseline: dict,
    best: dict,
    env: dict,
    *,
    height: int = 520,
) -> go.Figure:
    """优化航线对比：有效波高底图 + 波向箭头 + 双航线 + 黄色航路点。"""
    colors = get_theme()["colors"]
    figure = go.Figure()
    add_field_image(
        figure,
        env["lat"],
        env["lon"],
        env["hs"],
        colorscale="standard",
        colorbar_title="有效波高 Hs (m)",
        vmin=0.0,
        vmax=8.0,
        step=3,
        hovertemplate="经度 %{x:.2f}°E<br>纬度 %{y:.2f}°<extra></extra>",
    )
    for trace in wave_arrows(
        env["lon"], env["lat"], env["mwd"], hs=env["hs"], step=5, scale_min=0.0, scale_max=8.0
    ):
        figure.add_trace(trace)
    figure.add_trace(coastline_trace())

    base_profile = baseline.get("profile") or {}
    best_profile = best.get("profile") or {}
    base_lon = np.asarray(base_profile.get("lon", []), dtype=float)
    base_lat = np.asarray(base_profile.get("lat", []), dtype=float)
    best_lon = np.asarray(best_profile.get("lon", []), dtype=float)
    best_lat = np.asarray(best_profile.get("lat", []), dtype=float)

    if base_lon.size:
        figure.add_trace(
            go.Scatter(
                x=base_lon,
                y=base_lat,
                mode="lines",
                line={"color": colors["danger"], "width": 2.0, "dash": "dash"},
                name="原计划航线",
                hoverinfo="skip",
            )
        )
    if best_lon.size:
        figure.add_trace(
            go.Scatter(
                x=best_lon,
                y=best_lat,
                mode="lines",
                line={"color": colors["accent"], "width": 2.8},
                name="优化航线",
                hoverinfo="skip",
            )
        )
        # 黄色六边形航路点（每 20 个节点取一个，视觉上贴近参考图）
        step = max(best_lon.size // 14, 1)
        figure.add_trace(
            go.Scatter(
                x=best_lon[::step],
                y=best_lat[::step],
                mode="markers",
                marker={
                    "symbol": "hexagon",
                    "size": 7,
                    "color": colors["warning"],
                    "line": {"color": "rgba(4,18,31,0.9)", "width": 0.8},
                },
                name="优化航路点",
                hoverinfo="skip",
            )
        )
        figure.add_trace(
            go.Scatter(
                x=[best_lon[0]],
                y=[best_lat[0]],
                mode="markers+text",
                marker={"size": 13, "color": colors["success"], "symbol": "triangle-up"},
                text=["起点"],
                textposition="top center",
                textfont={"size": 10.5, "color": colors["ink"]},
                hoverinfo="skip",
                showlegend=False,
            )
        )
        figure.add_trace(
            go.Scatter(
                x=[best_lon[-1]],
                y=[best_lat[-1]],
                mode="markers+text",
                marker={"size": 13, "color": "#f472b6", "symbol": "square"},
                text=["终点"],
                textposition="bottom center",
                textfont={"size": 10.5, "color": colors["ink"]},
                hoverinfo="skip",
                showlegend=False,
            )
        )
    # 横向偏移途径点
    waypoint = voyage.lateral_waypoint(
        best.get("lon1", float(best_lon[0]) if best_lon.size else 0.0),
        best.get("lat1", float(best_lat[0]) if best_lat.size else 0.0),
        best.get("lon2", float(best_lon[-1]) if best_lon.size else 0.0),
        best.get("lat2", float(best_lat[-1]) if best_lat.size else 0.0),
        float(best.get("offset_deg", 0.0)),
    )
    if waypoint is not None:
        figure.add_trace(
            go.Scatter(
                x=[waypoint[0]],
                y=[waypoint[1]],
                mode="markers",
                marker={"symbol": "diamond", "size": 11, "color": colors["warning"]},
                name="偏移途径点",
                hoverinfo="skip",
                showlegend=False,
            )
        )
    # 关注点：优化航线遭遇风险最大处
    enc = best.get("encounter") or {}
    risk_eff = np.asarray(enc.get("risk", []), dtype=float)
    if risk_eff.size and np.isfinite(risk_eff).any() and best_lon.size == risk_eff.size:
        focus = int(np.nanargmax(risk_eff))
        figure.add_trace(
            go.Scatter(
                x=[best_lon[focus]],
                y=[best_lat[focus]],
                mode="markers+text",
                marker={
                    "symbol": "diamond",
                    "size": 11,
                    "color": colors["danger"],
                    "line": {"color": colors["card"], "width": 1.0},
                },
                text=["关注点"],
                textposition="top center",
                textfont={"size": 10, "color": colors["ink"]},
                hoverinfo="skip",
                showlegend=False,
            )
        )
    figure.update_layout(
        height=int(height),
        margin={"l": 26, "r": 12, "t": 34, "b": 8},
        plot_bgcolor=get_theme()["map"]["ocean"],
        showlegend=True,
    )
    style_map_figure(figure, height=int(height), margin=dict(l=40,b=70,t=15,r=15))
    figure.update_layout(showlegend=True, legend=dict(orientation="h", y=-.14, x=0, font_size=10))
    return figure


def _timeline_figure(best: dict) -> go.Figure:
    """沿程遭遇风险带 + 风险/Hs 双曲线。"""
    colors = get_theme()["colors"]
    enc = best.get("encounter") or {}
    profile = best.get("profile") or {}
    dist = np.asarray(profile.get("dist_km", []), dtype=float)
    risk_eff = np.asarray(enc.get("risk", []), dtype=float)
    enc_factor = np.asarray(enc.get("enc_factor", []), dtype=float)
    hs_nodes = np.asarray((enc.get("sampled") or {}).get("hs", []), dtype=float)
    figure = make_subplots(
        rows=2,
        cols=1,
        shared_xaxes=True,
        row_heights=[0.20, 0.80],
        vertical_spacing=0.07,
        specs=[[{}], [{"secondary_y": True}]],
    )
    band = enc_factor if enc_factor.size == dist.size else risk_eff
    band_low = 1.0 if enc_factor.size == dist.size else 0.0
    band_high = (
        max(1.18, float(np.nanmax(enc_factor))) if enc_factor.size == dist.size else 1.0
    )
    figure.add_trace(
        go.Heatmap(
            x=dist,
            y=["遭遇修正系数"],
            z=[band],
            colorscale=FACTOR_SCALE,
            zmin=band_low,
            zmax=band_high,
            showscale=False,
            zsmooth=False,
            hovertemplate="里程 %{x:.0f} km<br>遭遇修正 %{z:.3f}<extra></extra>",
        ),
        row=1,
        col=1,
    )
    figure.add_trace(
        go.Scatter(
            x=dist,
            y=risk_eff,
            mode="lines",
            line={"color": colors["accent"], "width": 1.8},
            fill="tozeroy",
            fillcolor="rgba(34, 211, 238, 0.07)",
            name="遭遇修正风险 R_eff",
            hovertemplate="里程 %{x:.1f} km<br>R_eff %{y:.3f}<extra></extra>",
        ),
        row=2,
        col=1,
        secondary_y=False,
    )
    if hs_nodes.size == dist.size:
        figure.add_trace(
            go.Scatter(
                x=dist,
                y=hs_nodes,
                mode="lines",
                line={"color": colors["warning"], "width": 1.8},
                name="有效波高 Hs (m)",
                hovertemplate="里程 %{x:.1f} km<br>Hs %{y:.2f} m<extra></extra>",
            ),
            row=2,
            col=1,
            secondary_y=True,
        )
    danger = np.isfinite(risk_eff) & (risk_eff >= 0.5)
    if danger.any():
        figure.add_trace(
            go.Scatter(
                x=dist[danger],
                y=risk_eff[danger],
                mode="markers",
                marker={"size": 4, "color": colors["danger"]},
                name="危险节点",
                hovertemplate="危险节点<br>里程 %{x:.1f} km<br>R_eff %{y:.3f}<extra></extra>",
            ),
            row=2,
            col=1,
            secondary_y=False,
        )
    hs_max = float(np.nanmax(hs_nodes)) if hs_nodes.size and np.isfinite(hs_nodes).any() else 4.0
    figure.update_layout(
        height=310,
        margin={"l": 44, "r": 44, "t": 38, "b": 18},
        showlegend=True,
    )
    apply_plotly_theme(figure)
    figure.update_layout(height=340, legend=dict(orientation="h", y=1.18, x=0))
    figure.update_xaxes(title_text="沿航线里程 (km)", row=2, col=1)
    figure.update_yaxes(title_text="遭遇风险 R_eff", range=[0.0, 1.0], row=2, col=1, secondary_y=False)
    figure.update_yaxes(
        title_text="有效波高 (m)",
        range=[0.0, max(hs_max * 1.25, 2.0)],
        showgrid=False,
        row=2,
        col=1,
        secondary_y=True,
    )
    figure.update_yaxes(showticklabels=False, ticks="", title_text="", row=1, col=1)
    return figure


# ---------------------------------------------------------------------------
# 页面入口
# ---------------------------------------------------------------------------
def render() -> None:
    page_header(page_no="05", kicker="HEADING & SPEED", title="航向航速优化",
                subtitle="比较不同航速和横向偏移下的遭遇风险、航时、燃油指数与偏航代价。先核对风险约束，再查看方案差异。",
                tags=["候选矩阵", "遭遇修正", "四目标权重"])

    status = api.data_status()
    if not status["data_available"]:
        st.error("未找到海浪数据或阈值缓存，页面暂不可用。", icon="🗂️")
        return
    years = status["years"]
    if not years:
        st.error("数据包没有可用年份。", icon="🗂️")
        return

    with st.container(key="card_opt_controls"):
        section("优化参数", "航速 × 横向偏移 · 安全约束 · 四目标权重（自动归一化）")
        row_one = st.columns([1.6, 1.0, 0.8, 0.8, 1.2])
        with row_one[0]:
            preset = st.selectbox("优化航线", list(ROUTE_PRESETS), index=0, key="cs9_opt_route")
        with row_one[1]:
            ship_label = st.selectbox("船型", list(SHIP_CHOICES), index=0, key="cs9_opt_ship")
        with row_one[2]:
            year = st.selectbox(
                "年份",
                years,
                index=years.index(DEFAULT_YEAR) if DEFAULT_YEAR in years else len(years) - 1,
                key="cs9_opt_year",
            )
        with row_one[3]:
            month = st.selectbox(
                "月份",
                list(range(1, 13)),
                index=DEFAULT_MONTH - 1,
                format_func=lambda value: f"{value} 月",
                key="cs9_opt_month",
            )
        with row_one[4]:
            stat_label = st.selectbox("风险统计方式", list(STAT_CHOICES), index=0, key="cs9_opt_stat")

        preset_coords = ROUTE_PRESETS[preset]
        if preset_coords is None:
            coord_cols = st.columns(4)
            lon1 = coord_cols[0].number_input(
                "起点经度 (°E)", min_value=14.0, max_value=26.0, value=17.0, step=0.1, key="cs9_opt_lon1"
            )
            lat1 = coord_cols[1].number_input(
                "起点纬度 (°)", min_value=-44.0, max_value=-28.0, value=-35.0, step=0.1, key="cs9_opt_lat1"
            )
            lon2 = coord_cols[2].number_input(
                "终点经度 (°E)", min_value=14.0, max_value=26.0, value=24.5, step=0.1, key="cs9_opt_lon2"
            )
            lat2 = coord_cols[3].number_input(
                "终点纬度 (°)", min_value=-44.0, max_value=-28.0, value=-38.5, step=0.1, key="cs9_opt_lat2"
            )
        else:
            lon1, lat1, lon2, lat2 = preset_coords

        row_two = st.columns([1.25, 1.1, 1.1, 0.9])
        with row_two[0]:
            speed_range = st.slider(
                "候选航速范围 (kn)",
                min_value=8.0,
                max_value=26.0,
                value=(10.0, 22.0),
                step=1.0,
                key="cs9_opt_speed_range",
            )
        with row_two[1]:
            dev_max = st.slider(
                "横向偏移上限 (°)",
                min_value=0.25,
                max_value=1.5,
                value=1.0,
                step=0.25,
                key="cs9_opt_dev_max",
            )
        with row_two[2]:
            r_max = st.slider(
                "安全约束 R_max",
                min_value=0.30,
                max_value=0.90,
                value=0.60,
                step=0.01,
                key="cs9_opt_r_max",
                help="筛选候选方案时要求沿程最大遭遇修正风险不超过该值。",
            )
        with row_two[3]:
            st.markdown("<div style='height: 26px'></div>", unsafe_allow_html=True)
            if st.button("▶ 重新求解", type="primary", key="cs9_opt_run", width="stretch"):
                _sweep.clear()
                st.rerun()

        with st.expander("目标权重（防风险 / 省时 / 省油 / 少偏离）", expanded=False):
            weight_cols = st.columns(4)
            with weight_cols[0]:
                w_risk = st.slider("风险权重", 0.0, 1.0, 0.45, 0.05, key="cs9_opt_w_risk")
            with weight_cols[1]:
                w_time = st.slider("航时权重", 0.0, 1.0, 0.20, 0.05, key="cs9_opt_w_time")
            with weight_cols[2]:
                w_fuel = st.slider("燃油权重", 0.0, 1.0, 0.20, 0.05, key="cs9_opt_w_fuel")
            with weight_cols[3]:
                w_dev = st.slider("偏离权重", 0.0, 1.0, 0.15, 0.05, key="cs9_opt_w_dev")
            st.caption(
                "四项代价按候选集合做 0—1 归一化后加权求和；权重会自动归一化。"
                "偏航代价用于抑制大幅绕行。"
            )

        st.caption(
            "网格：每 2 kn × 0.5°；约束：max R_eff ≤ R_max。参数变化后自动重算（结果缓存），"
            "点击“重新求解”可强制清空缓存重算。数值口径：风险指数沿用 B 组 v0.3；"
            "遭遇修正 = 1 + 0.12·|sinβ| + 0.06·exp(−((Te−12)/4)²)，β 为波浪传播方向与航向的夹角，"
            "Te 为遭遇周期；该修正为工程近似，未做实船响应校准。燃油指数 ∝ V³·h，仅用于方案比较。"
        )

    # 候选网格
    v_low, v_high = float(speed_range[0]), float(speed_range[1])
    speeds: list[float] = []
    current = v_low
    while current <= v_high + 1e-9:
        speeds.append(round(current, 1))
        current += 2.0
    if not speeds:
        speeds = [v_low]
    if speeds[-1] < v_high - 1e-6:
        speeds.append(round(v_high, 1))
    offsets = sorted(
        {round(v, 2) for v in np.arange(-float(dev_max), float(dev_max) + 1e-9, 0.5)} | {0.0}
    )

    ship_key = SHIP_CHOICES[ship_label]
    stat_key = STAT_CHOICES[stat_label]
    if abs(float(lon2) - float(lon1)) < 1e-6 and abs(float(lat2) - float(lat1)) < 1e-6:
        st.warning("起点与终点重合，请重新选择。", icon="📍")
        return

    try:
        with st.spinner("正在求解候选方案（航速 × 横向偏移）…"):
            result = _sweep(
                int(year), int(month), ship_key, stat_key,
                float(lon1), float(lat1), float(lon2), float(lat2),
                tuple(speeds), tuple(offsets),
            )
    except (ValueError, FileNotFoundError, OSError, KeyError) as exc:
        st.error(f"{type(exc).__name__}: {exc}", icon="⚠️")
        return

    weights = (float(w_risk), float(w_time), float(w_fuel), float(w_dev))
    rank = voyage.rank_candidates(result, weights=weights, r_max=float(r_max), dev_max=float(dev_max))
    best = rank.get("best")
    if best is None:
        st.warning("候选方案中没有有效风险值（航线可能全部落在陆地或有效海域外），请调整起终点。")
        return

    baseline = result["baseline"]
    # 将起终点写入 best，供横向途径点定位
    best = dict(best)
    best.update({"lon1": float(lon1), "lat1": float(lat1), "lon2": float(lon2), "lat2": float(lat2)})
    profile = best.get("profile") or {}
    enc = best.get("encounter") or {}
    sampled = enc.get("sampled") or {}
    risk_eff = np.asarray(enc.get("risk", []), dtype=float)
    best_lon = np.asarray(profile.get("lon", []), dtype=float)
    best_lat = np.asarray(profile.get("lat", []), dtype=float)
    focus_index = None
    if risk_eff.size and np.isfinite(risk_eff).any():
        focus_index = int(np.nanargmax(risk_eff))

    # 关键数字
    base_max = float(baseline.get("max_risk", float("nan")))
    base_hours = float(baseline.get("hours", float("nan")))
    base_fuel = float(baseline.get("fuel_index", float("nan")))
    risk_delta = (
        (base_max - float(best["max_risk"])) / base_max * 100.0
        if np.isfinite(base_max) and base_max > 0
        else float("nan")
    )
    hours_delta = float(best["hours"]) - base_hours
    fuel_delta_pct = (
        (float(best["fuel_index"]) - base_fuel) / base_fuel * 100.0
        if np.isfinite(base_fuel) and base_fuel > 0
        else float("nan")
    )
    incomplete = int(np.sum(~np.isfinite(risk_eff)))
    if incomplete:
        st.warning(f"当前方案有 {incomplete} 个节点缺少风险值，约束仅对有效部分计算，无法判断全航程。")
    risk_tone = "success" if float(best["max_risk"]) <= float(r_max) else "danger"
    kpi_row(
        [
            {
                "label": "对照航速" if rank.get("no_feasible") else "候选航速",
                "value": f"{float(best['speed_kn']):.1f}",
                "unit": "kn",
                "hint": f"设计航速 {result['design_speed_kn']:.0f} kn · 候选 {len(speeds)} 档",
                "tone": "accent",
            },
            {
                "label": "航线横向偏移",
                "value": f"{float(best['offset_deg']):+.2f}",
                "unit": "°",
                "hint": f"相对起终点连线 · 上限 ±{dev_max:.2f}°",
                "tone": "accent2",
            },
            {
                "label": "预计航时",
                "value": f"{float(best['hours']):.1f}",
                "unit": "h",
                "hint": f"较原计划 {hours_delta:+.1f} h",
                "tone": "warning",
            },
            {
                "label": "沿程最大风险",
                "value": f"{float(best['max_risk']):.2f}",
                "hint": f"约束 ≤ {r_max:.2f} · 原计划 {base_max:.2f}",
                "tone": risk_tone,
            },
            {
                "label": "危险航段",
                "value": f"{float(best['danger_km']):.1f}",
                "unit": "km",
                "hint": f"原计划 {float(baseline.get('danger_km', float('nan'))):.1f} km",
                "tone": "danger",
            },
            {
                "label": "风险降幅",
                "value": f"{risk_delta:+.1f}" if np.isfinite(risk_delta) else "—",
                "unit": "%",
                "hint": f"按沿程最大风险比较 · 燃油指数 {fuel_delta_pct:+.1f}%",
                "tone": "success" if np.isfinite(risk_delta) and risk_delta >= 0 else "danger",
            },
        ],
    )
    if rank.get("no_feasible"):
        st.warning(
            f"在严格安全约束 R_max = {r_max:.2f} 下没有可行候选，当前展示的是全部候选中的最小代价方案；"
            "该方案仍超出约束，仅供对照。",
            icon="⚠️",
        )

    ticker(
        [
            ("候选", f"{rank.get('total_valid', 0)} 个有效方案"),
            ("可行", f"{rank.get('feasible_count', 0)} 个满足安全约束"),
            ("目标权重", " / ".join(f"{value:.2f}" for value in rank.get("weights", weights))),
            ("安全约束", f"R_eff,max ≤ {r_max:.2f}"),
            ("优化航向", f"{float(best.get('mean_heading_deg', float('nan'))):.0f}°"),
        ]
    )

    # 遭遇方位 + 候选矩阵
    hs_point = tm02_point = mwd_point = heading_point = te_point = float("nan")
    beta_point = float("nan")
    if focus_index is not None:
        hs_point = float(sampled.get("hs", [np.nan])[focus_index]) if sampled.get("hs") is not None else float("nan")
        tm02_point = float(sampled.get("tm02", [np.nan])[focus_index]) if sampled.get("tm02") is not None else float("nan")
        mwd_point = float(sampled.get("mwd", [np.nan])[focus_index]) if sampled.get("mwd") is not None else float("nan")
        heading_point = float(enc.get("heading_deg", [np.nan])[focus_index])
        te_point = float(enc.get("te_s", [np.nan])[focus_index])
        beta_point = float(enc.get("beta_deg", [np.nan])[focus_index])

    left, right = st.columns([1.05, 1.25], gap="medium")
    with left:
        with st.container(key="card_opt_rose"):
            section("遭遇风险方位", "来自真实数据的逐航向遭遇修正")
            if np.isfinite(tm02_point) and np.isfinite(mwd_point) and tm02_point > 0:
                heading_data = voyage.encounter_headings(
                    tm02_point, mwd_point, float(best["speed_kn"])
                )
                rose = encounter_rose_figure(
                    heading_data["headings"],
                    heading_data["extra"],
                    recommended_heading=float(best.get("mean_heading_deg", 0.0)),
                    height=410,
                )
                st.plotly_chart(
                    rose,
                    width="stretch",
                    key="cs9_opt_rose",
                    config=PLOT_CONFIG,
                    alt="各航向遭遇修正系数方位玫瑰",
                )
                st.caption(
                    f"驻点 Hs {hs_point:.2f} m · Tm02 {tm02_point:.2f} s · 主波向 {mwd_point:.0f}°；"
                    "半径越大表示横浪/横摇共振修正越强；强调线为当前方案平均航向。"
                )
            else:
                st.info("关注点缺少周期或波向数据，无法计算遭遇方位。")
    with right:
        with st.container(key="card_opt_matrix"):
            section("候选方案矩阵", "综合代价 J（越低越优）· × 为超安全约束")
            st.plotly_chart(
                _candidate_heatmap_figure(result, best, float(r_max)),
                width="stretch",
                key="cs9_opt_matrix",
                config=PLOT_CONFIG,
                alt="航速 × 横向偏移的候选方案综合代价矩阵",
            )
            st.caption(
                "J = w_risk·风险 + w_time·航时 + w_fuel·燃油指数 + w_dev·偏离（各项先做 0—1 归一化）；"
                "星标为当前展示方案，是否满足风险上限以可行性提示为准。"
            )

    # 航线对比 + 方向谱
    left2, right2 = st.columns([1.25, 1.0], gap="medium")
    with left2:
        with st.container(key="card_opt_map"):
            section("航线对比", "有效波高场 + 波向箭头 · 原计划 vs 优化")
            st.plotly_chart(
                _optimized_map_figure(baseline, best, result["environment"], height=520),
                width="stretch",
                key="cs9_opt_map",
                config=PLOT_CONFIG,
                alt="优化前后航线与有效波高场对比",
            )
            show_colorbar()
            st.caption(
                "优化航线按横向偏移候选生成，采用 Catmull-Rom 平滑显示；"
                "底图为月平均有效波高（显示层细化），黄色六边形为优化航路点。"
            )
    with right2:
        with st.container(key="card_opt_spectrum"):
            section("方向谱 · 重构", "Hs / Tm02 / 主波向 → JONSWAP + cos^{2s}")
            if np.isfinite(hs_point) and np.isfinite(tm02_point) and np.isfinite(mwd_point) and tm02_point > 0:
                spec = wave_spectrum.directional_spectrum(hs_point, tm02_point, mwd_point)
                if np.isfinite(spec["z"]).any():
                    st.plotly_chart(
                        spectrum_figure(spec, height=420),
                        width="stretch",
                        key="cs9_opt_spectrum",
                        config=PLOT_CONFIG,
                        alt="由 Hs、Tm02、主波向重构的方向谱",
                    )
                    st.caption(
                        "方向谱由月平均积分参数重构，不是实测二维谱；Tp = 1.20 × Tm02 为工程近似。"
                        f"关注点航向 {heading_point:.0f}°、遭遇周期 {te_point:.1f} s、相对波向 {beta_point:+.0f}°。"
                    )
                else:
                    st.info("关注点海况参数无法生成有效方向谱。")
            else:
                st.info("关注点缺少 Hs / Tm02 / 波向数据，无法重构方向谱。")

    # 关注点条件
    with st.container(key="card_opt_conditions"):
        section("关注点条件", "优化航线上遭遇修正风险最大的位置")
        ticker(
            [
                ("位置", f"{float(best_lon[focus_index]):.2f}°E / {abs(float(best_lat[focus_index])):.2f}°S" if focus_index is not None else "—"),
                ("Hs", f"{hs_point:.2f} m" if np.isfinite(hs_point) else "—"),
                ("Tm02", f"{tm02_point:.2f} s" if np.isfinite(tm02_point) else "—"),
                ("Tp 估计", f"{tm02_point * 1.2:.2f} s" if np.isfinite(tm02_point) else "—"),
                ("主波向", f"{mwd_point:.0f}°" if np.isfinite(mwd_point) else "—"),
                ("遭遇周期 Te", f"{te_point:.1f} s" if np.isfinite(te_point) else "—"),
                ("相对波向 β", f"{beta_point:+.0f}°" if np.isfinite(beta_point) else "—"),
            ]
        )

    # 沿程风险带
    with st.container(key="card_opt_timeline"):
        section("沿程风险带", "遭遇修正系数 · 修正风险 R_eff · 有效波高 Hs")
        st.plotly_chart(
            _timeline_figure(best),
            width="stretch",
            key="cs9_opt_timeline",
            config=PLOT_CONFIG,
            alt="优化航线沿程遭遇修正系数带、遭遇风险与有效波高曲线",
        )
        st.caption("上带为沿程遭遇修正系数（1.00—1.18），下方曲线为修正后风险 R_eff 与有效波高 Hs；红点为危险节点（R_eff ≥ 0.5）。")

    # 方案对比表
    with st.container(key="card_opt_compare"):
        section("优化前后对比", "原计划 = 直达航线 + 设计航速")
        def _fmt(value: float, digits: int = 2, unit: str = "") -> str:
            if not np.isfinite(value):
                return "—"
            return f"{value:.{digits}f}{unit}"

        def _delta(new: float, old: float, digits: int = 2, unit: str = "") -> str:
            if not (np.isfinite(new) and np.isfinite(old)):
                return "—"
            return f"{new - old:+.{digits}f}{unit}"

        def _tone_change(new: float, old: float, lower_better: bool = True) -> str:
            if not (np.isfinite(new) and np.isfinite(old)):
                return "dim"
            delta = new - old
            if abs(delta) < 1e-9:
                return "cyan"
            better = delta < 0 if lower_better else delta > 0
            return "green" if better else "red"

        base_speed = float(baseline.get("speed_kn", float("nan")))
        base_danger = float(baseline.get("danger_km", float("nan")))
        base_te = float(baseline.get("mean_te_s", float("nan")))
        best_speed = float(best["speed_kn"])
        best_danger = float(best["danger_km"])
        best_te = float(best.get("mean_te_s", float("nan")))
        best_fuel = float(best["fuel_index"])
        rows = [
            ["航速 (kn)", _fmt(base_speed, 2), _fmt(best_speed, 2), (_delta(best_speed, base_speed, 2), "cyan")],
            ["横向偏移 (°)", _fmt(0.0, 2), _fmt(float(best["offset_deg"]), 2, ""), (_delta(float(best["offset_deg"]), 0.0, 2), "dim")],
            ["航程 (km)", _fmt(float(baseline.get("total_km", float("nan"))), 1), _fmt(float(best["total_km"]), 1), (_delta(float(best["total_km"]), float(baseline.get("total_km", float("nan"))), 1), _tone_change(float(best["total_km"]), float(baseline.get("total_km", float("nan"))), True))],
            ["预计航时 (h)", _fmt(base_hours, 2), _fmt(float(best["hours"]), 2), (_delta(float(best["hours"]), base_hours, 2), _tone_change(float(best["hours"]), base_hours, True))],
            ["沿程最大遭遇风险", _fmt(base_max, 3), _fmt(float(best["max_risk"]), 3), (_delta(float(best["max_risk"]), base_max, 3), _tone_change(float(best["max_risk"]), base_max, True))],
            ["危险航段 (km)", _fmt(base_danger, 1), _fmt(best_danger, 1), (_delta(best_danger, base_danger, 1), _tone_change(best_danger, base_danger, True))],
            ["平均遭遇周期 (s)", _fmt(base_te, 2), _fmt(best_te, 2), (_delta(best_te, base_te, 2), "dim")],
            ["燃油指数 (相对)", _fmt(base_fuel, 1), _fmt(best_fuel, 1), (_delta(best_fuel, base_fuel, 1), _tone_change(best_fuel, base_fuel, True))],
            ["综合目标 J", "—", _fmt(float(best.get("objective", float("nan"))), 3), ("—", "dim")],
        ]
        tones = {"cyan":"accent","red":"danger", "green":"success", "dim":"muted"}
        for row in rows:
            delta, tone = row[-1]
            # html_table 会对普通字符串做 HTML 转义；改用原生 tone 单元格避免把
            # "<b style=...>" 当成文本显示出来（原版 v7.1 的旧问题）。
            row[-1] = {"text": delta, "tone": tones[tone]}
        st.html(html_table(["指标", "原计划（设计航速）", "优化方案", "变化"], rows, numeric_cols=(1,2,3)))
        st.caption(
            "安全约束只筛选候选，不改变排序目标；若在 R_max 下没有可行方案，页面会告警并回退为最小代价候选。"
            "对比表中的“变化”绿色表示改善（风险/航时/燃油更低），红色表示变差。"
        )

    render_footer(note="航向航速优化采用历史月度场与工程近似，未验证实际航道和避障条件。燃油指数仅供方案比较，不用于实船导航。")
