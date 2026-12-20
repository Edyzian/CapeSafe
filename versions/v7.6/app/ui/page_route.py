# -*- coding: utf-8 -*-
"""页面③：航线风险——起终点 → 大圆航线 → 逐节点风险剖面。

算法来自 ``api.route_risk``（内部 ``core.route.route_profile``）与 ``api.risk_map``：
* 分段大圆每段 100 点，平滑和遭遇修正全线 320 点（6371.0088 km）、1 kn = 1.852 km/h；
* 逐节点风险取自当月风险场（波高 + 波陡 + 风速三指标加权），支持
  mean / p95 / max 三种统计方式；
* 危险航段按「两端任一节点等级 ≥ 2（R ≥ 0.50）」计入；
* 风险指数 R∈[0,1] 统一乘 8 映射到全站固定 0–8 标准色标（界面标注 R×8）。

界面支持 ``?page=route&stat=p95`` 深链：总览 Hero 的 P95 情景可直接
带入本页；用户切回 mean 后 KPI、剖面与摘要同步回典型海况（最大 R 0.474、0 km）。
"""

from __future__ import annotations

import html
import json
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from core import api, voyage, wave_spectrum
from core.route_modes import MODES, DEFAULT_MODE, evaluate
from ui.mapbase import wave_arrows
from ui.common import (
    MAP_CONFIG,
    PLOT_CONFIG,
    apply_plotly_theme,
    card_head,
    colorbar_legend,
    empty_state,
    inject_page_css,
    kpi_row,
    kv_list,
    level_legend,
    note_box,
    page_header,
    render_footer,
    render_plotly,
    show_table,
)
from ui.mapbase import add_field_image, coastline_trace, style_map_figure
from ui.palette import RISK_LEVEL_COLORS, VALUE_MAX, risk_to_scale
from ui.theme import get_theme, theme_keyed

DEFAULT_YEAR, DEFAULT_MONTH = 2025, 7
ROUTE_MAP_KEY = "route_map_chart"

#: 预设航线 (lon1, lat1, lon2, lat2, waypoints)
#: 「开普敦 → 伊丽莎白港」按实际海路：开普敦港外 → 绕厄加勒斯角以南 → 伊丽莎白港外海。
PRESET_ROUTES: dict[str, tuple[float, float, float, float, tuple] | None] = {
    "好望角外海穿越（西 → 东，B 组算例）": (17.0, -35.0, 24.5, -38.5, ()),
    "开普敦 → 伊丽莎白港（绕厄加勒斯角）": (
        18.45,
        -34.10,
        25.60,
        -34.15,
        (
            (18.50, -34.38),
            (19.10, -34.95),
            (20.00, -35.30),
            (21.50, -35.25),
            (23.20, -34.80),
            (24.60, -34.40),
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

#: 风险统计方式：key → (短标签, 完整说明, 结论标签)
STAT_META: dict[str, tuple[str, str, str]] = {
    "mean": ("月平均", "该月逐时次风险的平均（典型海况）", "月平均 · 典型海况"),
    "p95": ("P95 极端", "该月逐时次风险的第 95 百分位（极端情景）", "P95 极端情景"),
    "max": ("月最大", "该月逐时次风险的最大值（最不利情景）", "月最大 · 最不利情景"),
}
STAT_KEYS: tuple[str, ...] = ("mean", "p95", "max")

ROUTE_FOOTER_NOTE = (
    "分段大圆每段 100 点，平滑和遭遇修正全线 320 点；风险标度 = R×8；"
    "危险航段按两端任一节点等级 ≥2 计入；风险场为波高+波陡+风速三指标加权。"
)

_PAGE_CSS_PATH = Path(__file__).resolve().parent / "_page34.css"
ACCIDENTS_FILE = Path(__file__).resolve().parents[1] / "data" / "accidents.json"


# ---------------------------------------------------------------------------
# 小工具
# ---------------------------------------------------------------------------
def _inject_css() -> None:
    try:
        inject_page_css(_PAGE_CSS_PATH.read_text(encoding="utf-8"))
    except OSError:
        pass


def _rgba(color: str, alpha: float) -> str:
    value = color.lstrip("#")
    if len(value) == 3:
        value = "".join(ch * 2 for ch in value)
    try:
        red, green, blue = (int(value[i : i + 2], 16) for i in (0, 2, 4))
    except ValueError:
        return color
    return f"rgba({red},{green},{blue},{alpha:.3f})"


def _fmt_risk3(value: float) -> str:
    """风险 R 统一展示 3 位小数（不二次四舍五入）：0.7146 → 0.715、0.4744 → 0.474、0.7781 → 0.778。"""
    return format(Decimal(str(float(value))).quantize(Decimal("0.001"), rounding=ROUND_HALF_UP), "f")


def _short_route(name: str) -> str:
    text = name.split("（")[0].strip()
    return text or "自定义航线"


def _query_stat() -> str:
    """读取 URL 中的 ``stat``（mean / p95 / max）；缺省或非法返回空串。"""
    raw = st.query_params.get("stat", "")
    if isinstance(raw, (list, tuple)):
        raw = raw[0] if raw else ""
    value = str(raw).strip().lower()
    return value if value in STAT_META else ""


def _apply_query_stat(state_key: str, marker_key: str) -> None:
    """把深链 ``?stat=`` 作为该页统计方式的初始值；用户手动切换后不再覆盖。"""
    qp_stat = _query_stat()
    if st.session_state.get(marker_key) != qp_stat:
        st.session_state[marker_key] = qp_stat
        if qp_stat:
            st.session_state[state_key] = qp_stat
    if st.session_state.get(state_key) not in STAT_META:
        st.session_state[state_key] = "mean"


# ---------------------------------------------------------------------------
# 数据：航线剖面 + 风险场（含途径点分段合并）
# ---------------------------------------------------------------------------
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
    mode: str = DEFAULT_MODE,
) -> tuple[dict, dict]:
    return evaluate(lon1, lat1, lon2, lat2, waypoints, speed_kn, year, month, ship, stat, mode)


# ---------------------------------------------------------------------------
# 地图：风险场（R×8 → 0–8）+ 航线 + 节点 + 起终点 + 最大风险点
# ---------------------------------------------------------------------------
def _add_map_labels(figure: go.Figure) -> None:
    """研究区地理注记（不遮挡航线与最大风险标记）。"""
    theme = get_theme()
    ink = theme["map"]["ink"]
    hover_bg = theme["map"]["hover_bg"]
    hover_fg = theme["map"]["hover_fg"]
    for x, y, text, size, opacity in (
        (16.3, -40.9, "南 大 西 洋", 9, 0.62),
        (23.0, -40.9, "印 度 洋", 9, 0.62),
        (21.4, -31.1, "南 非", 9, 0.55),
    ):
        figure.add_annotation(
            x=x,
            y=y,
            text=text,
            showarrow=False,
            font={"size": size, "color": ink, "family": theme["fonts"]["sans"]},
            opacity=opacity,
            xanchor="center",
            yanchor="middle",
        )
    for x, y, text in ((18.42, -33.58, "开普敦"), (20.05, -34.52, "厄加勒斯角")):
        figure.add_annotation(
            x=x,
            y=y,
            text=text,
            showarrow=False,
            font={"size": 8.5, "color": hover_fg, "family": theme["fonts"]["sans"]},
            xanchor="center",
            yanchor="middle",
            bgcolor=hover_bg,
            bordercolor=hover_bg,
            borderwidth=1,
            borderpad=2,
            opacity=0.86,
        )


@theme_keyed
@st.cache_data(show_spinner=False, max_entries=24)
def _risk_map_figure(theme_key: str, profile: dict, risk: dict, box_mode: bool, waves: bool = False) -> go.Figure:
    """风险场（0–8 标准色）+ 航线 + 节点（四级着色）+ 起终点 + 最大风险点。"""
    theme = get_theme()
    route = theme["route"]
    colors = theme["colors"]
    figure = go.Figure()

    if waves:
        env = voyage.month_environment(profile["year"], profile["month"])
        add_field_image(figure, env["lat"], env["lon"], env["hs"], step=4,
                        hovertemplate="月均有效波高 %{z:.2f} m<extra></extra>", name="有效波高")
        for trace in wave_arrows(env["lon"], env["lat"], env["mwd"], hs=env["hs"], step=5):
            figure.add_trace(trace)
    else:
        risk_values = np.asarray(risk["values"], dtype=float)
        scaled = risk_to_scale(risk_values)
        add_field_image(
            figure,
            np.asarray(risk["lat"], dtype=float),
            np.asarray(risk["lon"], dtype=float),
            scaled,
            colorscale="standard",
            vmin=0.0,
            vmax=VALUE_MAX,
            step=4,
            show_colorbar=False,
            hover_grid=True,
            hover_field=risk_values,
            hovertemplate=(
                "经度 %{x:.2f}°E · 纬度 %{y:.2f}°<br>"
                "风险 R %{customdata[0]:.3f}（标度 %{z:.2f} / 8）<extra></extra>"
            ),
            name="风险场（R×8）",
        )
    figure.add_trace(coastline_trace(width=0.9))

    lon = np.asarray(profile["lon"], dtype=float)
    lat = np.asarray(profile["lat"], dtype=float)
    dist = np.asarray(profile["dist_km"], dtype=float)
    time_h = np.asarray(profile["time_h"], dtype=float)
    risk_path = np.asarray(profile["risk"], dtype=float)
    level = np.asarray(profile["level"], dtype=int)
    scaled_path = risk_path * VALUE_MAX
    names = list(profile.get("level_names") or ("安全", "注意", "危险", "极端"))
    if lon.size < 2:
        style_map_figure(figure, height=580, show_ticks=True, show_grid=False, dragmode="pan")
        return figure

    # 航线双描边：主题外壳 + 主题航线色，保证在任意风险底色上清晰
    figure.add_trace(
        go.Scatter(
            x=lon,
            y=lat,
            mode="lines",
            line={"color": route["casing"], "width": 5.4},
            hoverinfo="skip",
            showlegend=False,
        )
    )
    figure.add_trace(
        go.Scatter(
            x=lon,
            y=lat,
            mode="lines",
            line={"color": route["line"], "width": 2.5},
            hoverinfo="skip",
            showlegend=False,
        )
    )

    # 沿程节点：按四级风险着色（抽样展示，最大风险点必含）
    finite = np.isfinite(risk_path)
    max_index = int(profile["summary"].get("max_risk_index", -1))
    if finite.any():
        valid_index = np.flatnonzero(finite)
        count = min(28, valid_index.size)
        pick = valid_index[np.unique(np.linspace(0, valid_index.size - 1, count).astype(int))]
        if 0 <= max_index < risk_path.size and max_index not in pick:
            pick = np.append(pick, max_index)
        pick.sort()
        node_colors = [
            RISK_LEVEL_COLORS[int(level[i])] if 0 <= int(level[i]) <= 3 else colors["muted"]
            for i in pick
        ]
        customdata = [
            [
                float(dist[i]),
                float(time_h[i]),
                float(risk_path[i]),
                float(scaled_path[i]),
                names[int(level[i])] if 0 <= int(level[i]) < len(names) else "无风险数据",
            ]
            for i in pick
        ]
        figure.add_trace(
            go.Scatter(
                x=lon[pick],
                y=lat[pick],
                mode="markers",
                marker={
                    "size": 7.6,
                    "color": node_colors,
                    "line": {"color": route["casing"], "width": 1.2},
                },
                customdata=customdata,
                hovertemplate=(
                    "经度 %{x:.2f}°E · 纬度 %{y:.2f}°<br>"
                    "里程 %{customdata[0]:.1f} km · 航时 %{customdata[1]:.1f} h<br>"
                    "风险 R %{customdata[2]:.3f}（标度 %{customdata[3]:.2f} / 8）<br>"
                    "等级 %{customdata[4]}<extra></extra>"
                ),
                showlegend=False,
            )
        )

    # 起点 / 终点
    figure.add_trace(
        go.Scatter(
            x=[lon[0]],
            y=[lat[0]],
            mode="markers",
            marker={
                "size": 12,
                "color": route["start"],
                "line": {"color": route["casing"], "width": 2.4},
                "symbol": "triangle-up",
            },
            hovertemplate="起点<br>经度 %{x:.2f}°E · 纬度 %{y:.2f}°<extra></extra>",
            showlegend=False,
        )
    )
    figure.add_trace(
        go.Scatter(
            x=[lon[-1]],
            y=[lat[-1]],
            mode="markers",
            marker={
                "size": 12,
                "color": route["end"],
                "line": {"color": route["casing"], "width": 2.4},
                "symbol": "square",
            },
            hovertemplate="终点<br>经度 %{x:.2f}°E · 纬度 %{y:.2f}°<extra></extra>",
            showlegend=False,
        )
    )
    start_lon, start_lat = float(lon[0]), float(lat[0])
    end_lon, end_lat = float(lon[-1]), float(lat[-1])
    label_style = {
        "showarrow": True,
        "arrowhead": 2,
        "arrowsize": 0.7,
        "arrowwidth": 1.1,
        "arrowcolor": route["label"],
        "font": {"size": 9.5, "color": route["label"], "family": theme["fonts"]["sans"]},
        "bgcolor": route["label_bg"],
        "bordercolor": colors["line_strong"],
        "borderwidth": 1,
        "borderpad": 3,
    }
    figure.add_annotation(x=start_lon, y=start_lat, ax=-16, ay=-26, text="起点", **label_style)
    figure.add_annotation(x=end_lon, y=end_lat, ax=16, ay=-26, text="终点", **label_style)

    # 最大风险点：圆环 + 标注
    max_risk = profile["summary"].get("max_risk")
    max_lon = profile["summary"].get("max_risk_lon")
    max_lat = profile["summary"].get("max_risk_lat")
    if max_risk is not None and max_lon is not None and max_lat is not None:
        figure.add_trace(
            go.Scatter(
                x=[float(max_lon)],
                y=[float(max_lat)],
                mode="markers",
                marker={
                    "size": 14,
                    "color": "rgba(0,0,0,0)",
                    "line": {"color": colors["danger"], "width": 2.2},
                },
                customdata=[[float(max_risk), float(max_risk) * VALUE_MAX, float(dist[max_index]) if 0 <= max_index < dist.size else 0.0]],
                hovertemplate=(
                    "沿程最大风险<br>R %{customdata[0]:.3f}（标度 %{customdata[1]:.2f} / 8）<br>"
                    "里程 %{customdata[2]:.1f} km<extra></extra>"
                ),
                showlegend=False,
            )
        )
        figure.add_annotation(
            x=float(max_lon),
            y=float(max_lat),
            ax=-22,
            ay=40,
            text=f"最大风险 R {_fmt_risk3(float(max_risk))}",
            showarrow=True,
            arrowhead=2,
            arrowsize=0.8,
            arrowwidth=1.2,
            arrowcolor=colors["danger"],
            font={"size": 9.5, "color": route["label"], "family": theme["fonts"]["sans"]},
            bgcolor=route["label_bg"],
            bordercolor=colors["danger"],
            borderwidth=1,
            borderpad=3,
        )

    _add_map_labels(figure)
    style_map_figure(
        figure,
        height=580,
        show_ticks=True,
        show_grid=False,
        margin={"l": 34, "r": 8, "t": 8, "b": 24},
        dragmode="select" if box_mode else "pan",
    )
    return figure


# ---------------------------------------------------------------------------
# 沿程风险剖面（0–8 标度 + 虚线 2/4/6 + 最大点 + 危险区间）
# ---------------------------------------------------------------------------
@theme_keyed
@st.cache_data(show_spinner=False, max_entries=24)
def _profile_figure(theme_key: str, profile: dict) -> go.Figure:
    """沿程风险剖面：统一 0–8 标度，虚线 2/4/6 对应 R 0.25/0.50/0.75。"""
    theme = get_theme()
    chart = theme["chart"]
    colors = theme["colors"]
    dist = np.asarray(profile["dist_km"], dtype=float)
    risk = np.asarray(profile["risk"], dtype=float)
    level = np.asarray(profile["level"], dtype=int)
    scaled = risk * VALUE_MAX

    figure = go.Figure()
    line_color = chart["palette"][0]
    figure.add_trace(
        go.Scatter(
            x=dist,
            y=scaled,
            mode="lines",
            line={"color": line_color, "width": 2.4},
            fill="tozeroy",
            fillcolor=_rgba(line_color, 0.12),
            name="沿程风险标度",
            customdata=risk,
            hovertemplate=(
                "沿航线 %{x:.1f} km<br>"
                "风险标度 %{y:.2f} / 8<br>"
                "风险指数 R %{customdata:.3f}<extra></extra>"
            ),
        )
    )

    # 危险航段（R ≥ 0.50）：连续危险节点区间以浅红底带标出
    danger = level >= 2
    if danger.any():
        index = np.flatnonzero(danger)
        starts = index[np.r_[True, np.diff(index) > 1]]
        ends = index[np.r_[np.diff(index) > 1, True]]
        for start, end in zip(starts, ends):
            x0 = float(dist[start])
            x1 = float(dist[min(end + 1, dist.size - 1)])
            if x1 > x0:
                figure.add_vrect(
                    x0=x0,
                    x1=x1,
                    fillcolor=colors["danger"],
                    opacity=0.08,
                    line_width=0,
                    layer="below",
                )
        sample_count = min(16, index.size)
        pick = index[np.unique(np.linspace(0, index.size - 1, sample_count).astype(int))]
        figure.add_trace(
            go.Scatter(
                x=dist[pick],
                y=scaled[pick],
                mode="markers",
                marker={"size": 5.2, "color": colors["danger"], "line": {"color": colors["card"], "width": 1.1}},
                name="危险节点（R ≥ 0.50）",
                customdata=risk[pick],
                hovertemplate=(
                    "危险节点<br>里程 %{x:.1f} km<br>"
                    "标度 %{y:.2f} / 8 · R %{customdata:.3f}<extra></extra>"
                ),
                showlegend=False,
            )
        )

    # 分级参考线：标度 2 / 4 / 6（R 0.25 / 0.50 / 0.75）
    for value, label in ((2.0, "注意"), (4.0, "危险"), (6.0, "极端")):
        figure.add_hline(
            y=value,
            line={"color": colors["line_strong"], "width": 0.9, "dash": "dot"},
            annotation_text=f"{value:.0f} {label}",
            annotation_position="top left",
            annotation_font={"size": 8, "color": colors["muted"]},
        )

    finite = np.isfinite(scaled)
    if finite.any():
        index = int(np.nanargmax(scaled))
        peak_color = colors["danger"] if risk[index] >= 0.5 else chart["palette"][1]
        figure.add_trace(
            go.Scatter(
                x=[dist[index]],
                y=[scaled[index]],
                mode="markers",
                marker={"size": 9, "color": peak_color, "line": {"color": colors["card"], "width": 1.8}},
                name="最大风险",
                customdata=[risk[index]],
                hovertemplate="最大风险 R %{customdata:.3f}<br>标度 %{y:.2f} / 8<extra></extra>",
                showlegend=False,
            )
        )
        figure.add_annotation(
            x=float(dist[index]),
            y=float(scaled[index]),
            ax=38 if index < 0.13*len(dist) else -38 if index>0.87*len(dist) else 0,
            ay=28 if scaled[index]>6.6 else -28,
            text=f"最大 R {_fmt_risk3(risk[index])}",
            showarrow=True,
            arrowhead=2,
            arrowsize=0.7,
            arrowwidth=1.1,
            arrowcolor=peak_color,
            font={"size": 9.5, "color": colors["ink"], "family": theme["fonts"]["sans"]},
            bgcolor=colors["card"],
            bordercolor=peak_color,
            borderwidth=1,
            borderpad=3,
        )

    apply_plotly_theme(figure, compact=True)
    figure.update_layout(
        height=292,
        margin={"l": 38, "r": 30, "t": 12, "b": 34},
        showlegend=False,
        hovermode="x unified",
    )
    figure.update_xaxes(
        title={"text": "沿航线里程 (km)", "font": {"size": 9.5, "color": colors["muted"]}},
        range=[0, float(dist[-1]) if dist.size else 1.0],
        nticks=5,
    )
    figure.update_yaxes(
        title={"text": "风险标度（0–8）", "font": {"size": 9.5, "color": colors["muted"]}},
        range=[0, 8],
        tickvals=[0, 2, 4, 6, 8],
        ticktext=["0", "2", "4", "6", "8"],
    )
    figure.add_trace(go.Scatter(x=dist, y=profile["encounter"]["sampled"]["hs"],
        name="月均波高", mode="lines", line=dict(color=colors["warning"], dash="dash", width=1.7),
        yaxis="y2", hovertemplate="Hs %{y:.2f} m<extra></extra>"))
    figure.update_layout(margin_r=48, yaxis2=dict(overlaying="y", side="right", showgrid=False,
        title=dict(text="Hs (m)", font=dict(size=10)), color=colors["warning"], rangemode="tozero"))
    return figure


# ---------------------------------------------------------------------------
# HTML 片段
# ---------------------------------------------------------------------------
def _finding_html(text: str, stat_key: str) -> str:
    tag = STAT_META[stat_key][2]
    return (
        '<div class="cs-p34-finding">'
        '<span class="cs-p34-finding-icon ms" aria-hidden="true">auto_awesome</span>'
        f'<p>{html.escape(text)}</p>'
        f'<span class="cs-p34-finding-tag">{html.escape(tag)}</span>'
        "</div>"
    )


def _map_foot_html(
    profile: dict,
    box_mode: bool,
    extra_count: int,
    notice: str,
    waves: bool,
) -> str:
    scale = colorbar_legend("月均有效波高", "m") if waves else colorbar_legend("风险标度（R×8）", "", note="固定色标 0–8 · 标准色")
    levels = level_legend()
    chips: list[str] = []
    if box_mode:
        chips.append('<span class="cs-chip cs-chip--warn"><i></i>框选取点模式已开启 · 拖框 = 加途径点</span>')
    else:
        chips.append('<span class="cs-chip"><i></i>拖动平移 · 滚轮缩放</span>')
    if extra_count:
        chips.append(f'<span class="cs-chip cs-chip--ok"><i></i>框选途径点 {extra_count} 个</span>')
    if notice:
        chips.append(f'<span class="cs-chip cs-chip--ok"><i></i>{html.escape(notice)}</span>')
    note = (
        "风险标度 = R × 8；节点按四级风险着色；框选中心自动加入途径点"
        "（可在「自定义起终点与途径点」中排序 / 删除）。"
    )
    return f"""
<div class="cs-p34-map-foot">
  {scale}
  <div class="cs-p34-map-legend-row">
    {levels}
    <div class="cs-chip-row">{''.join(chips)}</div>
  </div>
  <div class="cs-card-foot-note">{note}</div>
</div>
"""


def _level_distribution_html(risk: dict) -> str:
    pcts = [float(v) for v in risk["stats"]["level_area_frac_pct"]]
    names = list(risk.get("level_names") or ("安全", "注意", "危险", "极端"))
    ocean = int(np.asarray(risk.get("ocean")).sum()) if risk.get("ocean") is not None else 0
    segments = []
    legend = []
    for index, (name, pct) in enumerate(zip(names[:4], pcts[:4])):
        color = RISK_LEVEL_COLORS[index]
        segments.append(
            f'<span class="cs-p34-ld-seg" style="width:{max(pct, 0.0):.2f}%;background:{color}" '
            f'title="{html.escape(name)} {pct:.2f}%"></span>'
        )
        legend.append(
            f'<div class="cs-p34-ld-item"><i style="background:{color}" aria-hidden="true"></i>'
            f'<span>{html.escape(name)}</span><b>{pct:.2f}%</b></div>'
        )
    label = "，".join(f"{name} {pct:.2f}%" for name, pct in zip(names[:4], pcts[:4]))
    return f"""
<div class="cs-p34-leveldist">
  <div class="cs-p34-ld-head">
    <span>当月风险场等级面积占比</span>
    <em>全海域 {ocean} 个有效格点 · 非沿程统计</em>
  </div>
  <div class="cs-p34-ld-bar" role="img" aria-label="风险等级面积占比：{html.escape(label)}">{''.join(segments)}</div>
  <div class="cs-p34-ld-legend">{''.join(legend)}</div>
</div>
"""


# ---------------------------------------------------------------------------
# 历史航运事故档案
# ---------------------------------------------------------------------------
@st.cache_data(show_spinner=False)
def _load_accidents() -> list[dict]:
    """读取事故记录；文件不存在时返回空列表（不影响航线页）。"""
    try:
        return json.loads(ACCIDENTS_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []


def _multiline(text: object) -> str:
    return html.escape(str(text or "")).replace("\n", "<br>")


def _accident_details_html(records: list[dict]) -> str:
    items: list[str] = []
    for item in records:
        links = list(item.get("links") or [])
        source_names = [part.strip() for part in str(item.get("source") or "").split("\n") if part.strip()]
        link_html = "".join(
            f'<a class="cs-p34-acc-link" href="{html.escape(str(url), quote=True)}" target="_blank" '
            f'rel="noopener noreferrer">{html.escape(source_names[i] if i < len(source_names) else f"来源 {i + 1}")}'
            '<span class="ms" aria-hidden="true">open_in_new</span></a>'
            for i, url in enumerate(links)
        )
        route = item.get("route") or "—"
        status = item.get("status") or "—"
        weather = item.get("weather")
        other = item.get("other")
        items.append(
            f"""
<div class="cs-p34-acc-item">
  <div class="cs-p34-acc-head">
    <span class="cs-p34-acc-date">{html.escape(str(item.get("date") or "—"))}</span>
    <b class="cs-p34-acc-ship">{html.escape(str(item.get("ship") or "—"))}</b>
    <span class="cs-p34-acc-type">{html.escape(str(item.get("ship_type") or "船型未注"))}</span>
    <span class="cs-p34-acc-status">{html.escape(str(status))}</span>
  </div>
  <div class="cs-p34-acc-meta">
    <span><span class="ms" aria-hidden="true">location_on</span>{html.escape(str(item.get("location") or "位置未披露"))}</span>
    <span>航线：{html.escape(str(route))}</span>
    {f'<span>时刻：{html.escape(str(item.get("time_text")))}</span>' if item.get("time_text") else ""}
  </div>
  <div class="cs-p34-acc-grid">
    <div><em>天气与海况</em><p>{_multiline(weather) if weather else "—"}</p></div>
    <div><em>损害与经过</em><p>{_multiline(other) if other else "—"}</p></div>
  </div>
  <div class="cs-p34-acc-src"><span>来源</span>{link_html or '<em>未提供链接</em>'}</div>
</div>
"""
        )
    return f'<div class="cs-p34-acc-list">{"".join(items)}</div>'


def _render_accidents() -> None:
    """历史事故板块：档案摘要 + 主题表格 + 详情与来源链接。"""
    records = _load_accidents()
    with st.container(key="card_accidents"):
        if not records:
            card_head(
                "历史航运事故档案",
                "2016 年以来好望角海域及南非航线相关航运事故；来源为 SAMSA 通报、船公司公告、法院与旗国调查报告。",
                eyebrow="ARCHIVE / INCIDENT RECORDS",
                icon="newspaper",
            )
            empty_state(
                "暂无事故记录",
                "未读取到 data/accidents.json；不影响航线风险场与沿程剖面的计算。",
                icon="newspaper",
            )
            return

        dates = sorted(str(item.get("date")) for item in records if item.get("date"))
        year_span = f"{dates[0][:4]}–{dates[-1][:4]}" if dates else "—"
        lost_total = sum(int(item["lost"]) for item in records if item.get("lost") is not None)
        damaged_total = sum(int(item["damaged"]) for item in records if item.get("damaged") is not None)
        lost_count = sum(1 for item in records if item.get("lost") is not None)
        damaged_count = sum(1 for item in records if item.get("damaged") is not None)
        by_year: dict[str, int] = {}
        for item in records:
            year = str(item.get("date") or "")[:4]
            if year:
                by_year[year] = by_year.get(year, 0) + 1
        busiest_year, busiest_count = max(by_year.items(), key=lambda pair: pair[1]) if by_year else ("—", 0)

        card_head(
            "历史航运事故档案",
            "2016 年以来好望角海域及南非航线相关航运事故；来源为 SAMSA 通报、船公司公告、法院与旗国调查报告。"
            "表格用于航线风险背景参考，非本系统预测结果。",
            eyebrow="ARCHIVE / INCIDENT RECORDS",
            meta=f"{len(records)} 起 · {year_span}",
            icon="newspaper",
        )
        st.html(
            f"""
<div class="cs-p34-acc-summary">
  <div class="cs-chip-row">
    <span class="cs-chip"><i></i>{len(records)} 起记录</span>
    <span class="cs-chip cs-chip--danger"><i></i>丢失箱 {lost_total} 箱 · {lost_count} 起</span>
    <span class="cs-chip cs-chip--warn"><i></i>受损箱 {damaged_total} 箱 · {damaged_count} 起</span>
    <span class="cs-chip cs-chip--ok"><i></i>{busiest_year} 年 {busiest_count} 起 · 最集中</span>
  </div>
  <div class="cs-p34-acc-note">事故记录与来源链接均来自公开通报与调查报告；外部链接在新窗口打开，内容以原始来源为准。</div>
</div>
"""
        )

        headers = ["日期", "船名", "位置", "丢失箱", "受损箱", "航线", "状态", "来源"]
        rows: list[list] = []
        for item in records:
            links = list(item.get("links") or [])
            source_cell: object = (
                {"text": "打开来源", "href": str(links[0])} if links else "—"
            )
            rows.append(
                [
                    str(item.get("date") or "—"),
                    str(item.get("ship") or "—"),
                    str(item.get("location") or "—"),
                    {"text": str(item["lost"]), "tone": "danger"} if item.get("lost") is not None else "—",
                    str(item["damaged"]) if item.get("damaged") is not None else "—",
                    str(item.get("route") or "—"),
                    str(item.get("status") or "—"),
                    source_cell,
                ]
            )
        show_table(headers, rows, numeric_cols=(3, 4), caption="")
        st.html(
            '<div class="cs-card-foot-note cs-p34-acc-foot">丢失 / 受损箱数仅在有公开记录时列出；'
            "部分事故的船位、箱数或天气尚未核实，已在详情中标注。完整经过与全部来源见下方折叠面板。</div>"
        )
        with st.expander(f"事故详情与来源链接（{len(records)} 起）", expanded=False):
            st.html(_accident_details_html(records))


# ---------------------------------------------------------------------------
# 控件区
# ---------------------------------------------------------------------------
def _controls(years: list[int]) -> dict:
    """筛选栏 + 自定义起终点 / 途径点 / 框选途径点（expander 内）。"""
    _apply_query_stat("route_stat", "_route_qp_stat")
    with st.container(key="filter_route"):
        row1 = st.columns([2.2, 1.0, 0.72, 0.72], gap="small", vertical_alignment="bottom")
        with row1[0]:
            preset = st.selectbox("预设航线", list(PRESET_ROUTES), index=0, key="route_preset")
        with row1[1]:
            ship_label = st.selectbox("船型", list(SHIP_CHOICES), index=0, key="route_ship")
        with row1[2]:
            year = st.selectbox(
                "年份",
                years,
                index=years.index(DEFAULT_YEAR) if DEFAULT_YEAR in years else len(years) - 1,
                key="route_year",
            )
        with row1[3]:
            month = st.selectbox(
                "月份",
                list(range(1, 13)),
                index=DEFAULT_MONTH - 1,
                format_func=lambda value: f"{value} 月",
                key="route_month",
            )

        row2 = st.columns([1.55, 1.25, 1.0, 0.85], gap="small", vertical_alignment="bottom")
        with row2[0]:
            speed = st.slider(
                "航速 (kn)",
                min_value=5.0,
                max_value=35.0,
                value=20.0,
                step=0.5,
                key="route_speed",
                help="1 kn = 1.852 km/h；默认 20 kn（集装箱船设计航速），散货船 / 油轮设计航速为 14 / 15 kn。",
            )
        with row2[1]:
            stat_key = st.segmented_control(
                "风险统计方式",
                list(STAT_KEYS),
                key="route_stat",
                format_func=lambda key: STAT_META[key][0],
                selection_mode="single",
                help="月平均 = 典型海况（默认）；P95 = 极端情景（该月逐时次第 95 百分位）；月最大 = 最不利情景。",
            )
        with row2[2]:
            box_mode = st.checkbox(
                "框选取点模式",
                value=False,
                key="route_box_mode",
                help="勾选后在地图上拖框，框中心自动加入途径点；不勾选时左键拖动平移、滚轮缩放。",
            )
        with row2[3]:
            st.html(
                '<div class="cs-p34-filter-hint"><span class="ms" aria-hidden="true">info</span>'
                "框选点与途径点表在下方「自定义起终点与途径点」中管理</div>"
            )

    preset_coords = PRESET_ROUTES[preset]
    preset_waypoints: tuple = ()
    with st.expander("自定义起终点与途径点", expanded=(preset_coords is None)):
        st.html(
            '<div class="cs-p34-exp-note">坐标范围：经度 15—25°E、纬度 30—42°S（南纬填负值，如 34.5°S 填 -34.5）。'
            "航线按「起点 → 途径点 → 终点」分段连接；不填途径点即走两点大圆航线。</div>"
        )
        if preset_coords is None:
            coordinate_columns = st.columns(4, gap="small")
            lon1 = coordinate_columns[0].number_input(
                "起点经度 (°E，15—25)", min_value=15.0, max_value=25.0, value=17.0, step=0.1, key="route_lon1"
            )
            lat1 = coordinate_columns[1].number_input(
                "起点纬度 (°，30—42°S)", min_value=-42.0, max_value=-30.0, value=-35.0, step=0.1, key="route_lat1"
            )
            lon2 = coordinate_columns[2].number_input(
                "终点经度 (°E，15—25)", min_value=15.0, max_value=25.0, value=24.5, step=0.1, key="route_lon2"
            )
            lat2 = coordinate_columns[3].number_input(
                "终点纬度 (°，30—42°S)", min_value=-42.0, max_value=-30.0, value=-38.5, step=0.1, key="route_lat2"
            )
        else:
            lon1, lat1, lon2, lat2, preset_waypoints = preset_coords
            waypoint_text = (
                "、".join(f"{lon:.2f}°E/{abs(lat):.2f}°S" for lon, lat in preset_waypoints)
                if preset_waypoints
                else "无"
            )
            st.html(
                f'<div class="cs-p34-exp-preset"><b>当前预设起终点</b>'
                f"{lon1:.2f}°E / {abs(lat1):.2f}°S → {lon2:.2f}°E / {abs(lat2):.2f}°S"
                f"<span>内置途径点：{html.escape(waypoint_text)}</span>"
                '<em>如需自定义坐标，请在「预设航线」中选择「自定义起终点」。</em></div>'
            )

        st.html(
            '<div class="cs-p34-exp-sub"><span class="ms" aria-hidden="true">route</span>'
            "<b>途径点表</b><span>可选，最多 5 个；按表内顺序接在内置途径点之后</span></div>"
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
                # 不在列配置里设 min/max：Streamlit 对空表的列配置会串位；范围在说明里提示。
                "经度 (°E)": st.column_config.NumberColumn(step=0.1, format="%.2f"),
                "纬度 (°)": st.column_config.NumberColumn(step=0.1, format="%.2f"),
            },
        )
        user_waypoints = tuple(
            (float(row["经度 (°E)"]), float(row["纬度 (°)"]))
            for _, row in waypoint_table.iterrows()
            if pd.notna(row["经度 (°E)"]) and pd.notna(row["纬度 (°)"])
        )[:5]

        # 框选途径点（按序号连接在预设 / 表内途径点之后）
        extra_points = list(st.session_state.get("route_extra_waypoints") or [])
        st.html(
            '<div class="cs-p34-exp-sub"><span class="ms" aria-hidden="true">explore</span>'
            f"<b>框选途径点</b><span>当前 {len(extra_points)} 个；勾选「框选取点模式」后在地图上拖框，框中心自动加入</span></div>"
        )
        if extra_points:
            for index, (extra_lon, extra_lat) in enumerate(extra_points):
                box_columns = st.columns([0.3, 1.6, 0.52, 0.52, 0.52], gap="small", vertical_alignment="center")
                box_columns[0].html(f'<span class="cs-p34-box-no">{index + 1}</span>')
                box_columns[1].html(
                    f'<span class="cs-p34-box-coord">{extra_lon:.2f}°E / {abs(extra_lat):.2f}°S</span>'
                )
                if box_columns[2].button(
                    "上移", key=f"box_up_{index}", disabled=index == 0, width="stretch", help="上移（提前经过）"
                ):
                    extra_points[index - 1], extra_points[index] = extra_points[index], extra_points[index - 1]
                    st.session_state["route_extra_waypoints"] = extra_points
                    st.rerun()
                if box_columns[3].button(
                    "下移",
                    key=f"box_down_{index}",
                    disabled=index == len(extra_points) - 1,
                    width="stretch",
                    help="下移（推后经过）",
                ):
                    extra_points[index + 1], extra_points[index] = extra_points[index], extra_points[index + 1]
                    st.session_state["route_extra_waypoints"] = extra_points
                    st.rerun()
                if box_columns[4].button(
                    "删除", key=f"box_del_{index}", width="stretch", help="删除这个框选途径点"
                ):
                    extra_points.pop(index)
                    st.session_state["route_extra_waypoints"] = extra_points
                    st.session_state.pop("_route_box_notice", None)
                    st.rerun()
            undo_columns = st.columns([1.0, 1.0, 2.4], gap="small")
            if undo_columns[0].button(
                "撤回上一个", key="route_undo_box", width="stretch", icon=":material/undo:"
            ):
                extra_points.pop()
                st.session_state["route_extra_waypoints"] = extra_points
                st.session_state.pop("_route_box_notice", None)
                st.rerun()
            if undo_columns[1].button(
                "清空全部", key="route_clear_box_points", width="stretch", icon=":material/delete:"
            ):
                st.session_state.pop("route_extra_waypoints", None)
                st.session_state.pop("_route_box_notice", None)
                st.rerun()
        else:
            st.html(
                '<div class="cs-p34-exp-empty">尚未通过框选添加途径点；勾选上方「框选取点模式」后，'
                "在风险场地图上拖一个框即可把框中心加入航线。</div>"
            )

    extra_points = tuple(st.session_state.get("route_extra_waypoints") or [])
    waypoints = tuple(preset_waypoints) + user_waypoints + extra_points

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
        "stat": str(stat_key or st.session_state.get("route_stat") or "mean"),
        "preset": preset,
        "preset_waypoints": tuple(preset_waypoints),
        "user_waypoints": user_waypoints,
        "extra_waypoints": extra_points,
        "box_mode": bool(box_mode),
    }


# ---------------------------------------------------------------------------
# 框选交互
# ---------------------------------------------------------------------------
def _box_center(chart_state) -> tuple[float, float] | None:
    """从 Plotly 框选状态中取框中心（经度、纬度）；无框选返回 None。"""
    selection = getattr(chart_state, "selection", None)
    if selection is None and isinstance(chart_state, dict):
        selection = chart_state.get("selection")
    boxes = None
    if selection is not None:
        boxes = getattr(selection, "box", None)
        if boxes is None and isinstance(selection, dict):
            boxes = selection.get("box")
    if not boxes:
        return None
    box = boxes[0]
    x_range = box.get("x") if isinstance(box, dict) else getattr(box, "x", None)
    y_range = box.get("y") if isinstance(box, dict) else getattr(box, "y", None)
    if not x_range or not y_range or len(x_range) != 2 or len(y_range) != 2:
        return None
    center_lon = round((float(x_range[0]) + float(x_range[1])) / 2.0, 2)
    center_lat = round((float(y_range[0]) + float(y_range[1])) / 2.0, 2)
    center_lon = round(min(max(center_lon, 15.0), 25.0), 2)
    center_lat = round(min(max(center_lat, -42.0), -30.0), 2)
    return center_lon, center_lat


def _consume_box_selection() -> None:
    """在渲染地图前消费图表保存的框选状态，把框中心加入框选途径点。

    v7.3 修复“同一框要拖两次才添加”：Streamlit 在框选触发 rerun 时，选择状态已经
    保存在 ``session_state[ROUTE_MAP_KEY]`` 中；但图表重绘会立即清空它，旧逻辑在
    重绘后才读取 ``plotly_chart`` 的返回值并再次 ``st.rerun()``，导致下一次拖框被
    空选择吞掉。现在改在每次 rerun 开头（渲染前）读取状态，当场追加途径点，让
    本次渲染直接使用新航线；不再额外触发 rerun。
    """
    box_mode = bool(st.session_state.get("route_box_mode"))
    prev_box_mode = bool(st.session_state.get("_route_box_mode_prev"))
    st.session_state["_route_box_mode_prev"] = box_mode
    if not box_mode:
        st.session_state.pop("_route_last_box", None)
        return
    if not prev_box_mode:
        # 刚勾选“框选取点模式”：忽略切换前遗留在图表里的选择状态
        st.session_state.pop("_route_last_box", None)
        return
    center = _box_center(st.session_state.get(ROUTE_MAP_KEY))
    if center is None:
        # 选择已清空：之后可再次框选同一个中心点
        st.session_state.pop("_route_last_box", None)
        return
    if st.session_state.get("_route_last_box") == center:
        return
    st.session_state["_route_last_box"] = center
    extra = list(st.session_state.get("route_extra_waypoints") or [])
    if center in extra:
        return
    extra.append(center)
    st.session_state["route_extra_waypoints"] = extra
    st.session_state["_route_box_notice"] = (
        f"已加入框选途径点 {center[0]:.2f}°E / {abs(center[1]):.2f}°S"
    )


# ---------------------------------------------------------------------------
# 页面入口
# ---------------------------------------------------------------------------
def _route_details(profile, options):
    """All outputs reference the currently selected profile, including missing cells."""
    from ui.spectrum_charts import spectrum_figure
    enc = profile["encounter"]
    env = enc["sampled"]
    i = profile["summary"]["max_risk_index"]
    with st.container(key="card_route_details"):
        card_head("关注点与方向谱", "选取当前算法最大风险首次出现的位置。方向谱由月均海况重构，非实测二维谱。",
                  eyebrow="ENCOUNTER / SPECTRUM", meta=MODES[profile["mode"]], icon="explore")
        if i >= 0:
            left, right = st.columns([1.32, 1], gap="medium")
            hs, tm, mwd = (float(env[key][i]) for key in ("hs", "tm02", "mwd"))
            with left:
                if np.all(np.isfinite([hs, tm, mwd])) and min(hs, tm) > 0:
                    spec = wave_spectrum.directional_spectrum(hs, tm, mwd)
                    st.plotly_chart(spectrum_figure(spec, height=350), key="route_spectrum",
                                    config=PLOT_CONFIG, width="stretch")
                else:
                    st.info("该节点缺少有效的波高、周期或波向，无法重构方向谱。")
            with right:
                def fmt(value, unit=""):
                    return f"{value:.2f}{unit}" if np.isfinite(value) else "—"
                st.html(kv_list([
                    ("关注点", f"#{i} · {profile['lon'][i]:.3f}°E / {-profile['lat'][i]:.3f}°S"),
                    ("有效波高 Hs", fmt(hs, " m")),
                    ("平均周期 Tm02 / 估计峰值周期 Tp", fmt(tm, " s") + " / " + fmt(1.2*tm, " s")),
                    ("波浪来向 / 航向", fmt(mwd, "°") + " / " + fmt(enc["heading_deg"][i], "°")),
                    ("相对波向 / 遭遇周期", fmt(enc["beta_deg"][i], "°") + " / " + fmt(enc["te_s"][i], " s")),
                    ("基础风险 / 当前算法风险", f"{profile['risk_base'][i]:.3f} / {profile['risk'][i]:.3f}"),
                ]))
                st.caption("遭遇修正只作用于航线节点。基础场仍使用所选月份、船型和统计方式。")
        else:
            st.info("没有有效的沿程风险值，无法选取关注点。")
        frame = pd.DataFrame({key: profile[key] for key in ("lon","lat","dist_km","time_h","risk","level")})
        frame = frame.assign(algorithm=profile["mode"], year=options["year"], month=options["month"],
                             ship=options["ship"], stat=options["stat"], speed_kn=options["speed_kn"],
                             risk_base=profile["risk_base"], hs_m=env["hs"], tm02_s=env["tm02"],
                             mwd_deg=env["mwd"], heading_deg=enc["heading_deg"], te_s=enc["te_s"],
                             beta_deg=enc["beta_deg"], applied_factor=enc["enc_factor"] if profile["mode"]=="encounter" else 1.)
        st.download_button("下载当前沿程剖面 · CSV", frame.to_csv(index=False).encode("utf-8-sig"),
                           file_name=f"route_{options['year']}{options['month']:02d}_{options['ship']}_{options['stat']}_{profile['mode']}.csv",
                           mime="text/csv", key="route_csv", on_click="ignore")



def render() -> None:
    """页面入口：航线风险总览（地图 + 沿程剖面 + 航次摘要 + 事故档案）。"""
    _inject_css()
    theme = get_theme()
    page_header(
        page_no="03",
        kicker="VOYAGE RISK · PASSAGE MONITOR",
        title="航线风险",
        subtitle=(
            "可切换三种沿程计算方式。基础风险场由波高、波陡与风速加权，"
            "风险标度 = R × 8。"
        ),
        tags=["三种航线算法", "风险标度 R×8", "危险航段 ≥ R 0.50"],
    )

    status = api.data_status()
    if not status.get("data_available"):
        st.html(
            note_box(
                "海况数据尚未就绪",
                "未找到海浪数据或阈值缓存，航线风险暂不可用；请检查 app/data/raw 下的分年数据文件。",
                icon="cloud_off",
                tone="danger",
            )
        )
        render_footer(note=ROUTE_FOOTER_NOTE)
        return

    years = list(status.get("years") or [DEFAULT_YEAR])
    _consume_box_selection()
    options = _controls(years)
    with st.container(key="card_route_method"):
        cols = st.columns([1.5, 1])
        mode = cols[0].segmented_control("航线风险算法", list(MODES), default=DEFAULT_MODE,
                                         format_func=MODES.get, key="route_method",
                                         required=True, width="stretch")
        waves = cols[1].segmented_control("地图底图", ["基础风险", "波高与波向"],
                                          default="基础风险", required=True, key="route_layer",
                                          width="stretch") == "波高与波向"
        st.caption({
            "great_circle": "分段大圆  /  每段采样 100 点，共用的途径点只计一次。航速影响航时。",
            "smooth": "平滑航线  /  v6.8 样条平滑，全程重采样 320 点，按最近格点读取风险。航速影响航时。",
            "encounter": "遭遇修正  /  在平滑航线上按航向、航速和月均波况修正风险。节点采用 R_eff，底图仍为基础场。"
        }[mode])

    if options["lon1"] == options["lon2"] and options["lat1"] == options["lat2"]:
        st.html(
            note_box(
                "起点与终点重合",
                "起终点坐标相同，无法生成航线；请调整起点 / 终点坐标，或改选其他预设航线。",
                icon="warning",
                tone="danger",
            )
        )
        render_footer(note=ROUTE_FOOTER_NOTE)
        return

    try:
        profile, risk = _load_route(
            options["lon1"],
            options["lat1"],
            options["lon2"],
            options["lat2"],
            tuple(options["waypoints"]),
            options["speed_kn"],
            options["year"],
            options["month"],
            options["ship"],
            options["stat"], mode,
        )

    except (ValueError, FileNotFoundError, OSError, KeyError) as exc:
        st.html(
            note_box(
                "航线计算失败",
                html.escape(f"{type(exc).__name__}: {exc}"),
                icon="warning",
                tone="danger",
            )
        )
        render_footer(note=ROUTE_FOOTER_NOTE)
        return

    stat_key = options["stat"]
    stat_short = STAT_META[stat_key][0]
    stat_tag = STAT_META[stat_key][2]
    speed_kn = float(profile.get("speed_kn", options["speed_kn"]))
    ship_name = profile["ship"]["name_cn"]
    preset_name = options["preset"]
    route_short = _short_route(preset_name)
    waypoints = options["waypoints"]
    extra_count = len(options["extra_waypoints"])
    box_mode = options["box_mode"]

    summary = profile["summary"]
    total_km = float(summary.get("total_km", 0.0) or 0.0)
    total_hours = float(summary.get("total_hours", 0.0) or 0.0)
    max_risk = summary.get("max_risk")
    max_risk = None if max_risk is None else float(max_risk)
    danger_km = float(summary.get("danger_km", 0.0) or 0.0)
    danger_hours = float(summary.get("danger_hours", 0.0) or 0.0)
    max_scale = None if max_risk is None else max_risk * VALUE_MAX
    max_index = int(summary.get("max_risk_index", -1))
    max_lon = summary.get("max_risk_lon")
    max_lat = summary.get("max_risk_lat")
    dist_array = np.asarray(profile["dist_km"], dtype=float)
    max_dist = float(dist_array[max_index]) if 0 <= max_index < dist_array.size else None
    level_names = list(profile.get("level_names") or ("安全", "注意", "危险", "极端"))
    if max_risk is None:
        level_name = "—"
    else:
        level_idx = 3 if max_risk >= 0.75 else 2 if max_risk >= 0.50 else 1 if max_risk >= 0.25 else 0
        level_name = level_names[level_idx]
    node_count = int(dist_array.size)

    # ---------- 结论句 ----------
    if max_risk is None:
        finding = (
            f"{route_short}：航线未经过有效海域（可能贴着海岸、穿过陆地或位于研究区外），"
            "无法给出沿程风险；请调整起终点 / 途径点或换一条预设航线。"
        )
    elif danger_km > 0:
        finding = (
            f"{stat_tag}：{route_short} 全长 {total_km:.1f} km / 预计 {total_hours:.1f} h；"
            f"沿程最大风险 R {_fmt_risk3(max_risk)}（标度 {max_scale:.1f}），"
            f"危险航段 {danger_km:.0f} km / {danger_hours:.1f} h。"
        )
    else:
        margin = 0.50 - max_risk
        finding = (
            f"{stat_tag}：{route_short} 全长 {total_km:.1f} km / 预计 {total_hours:.1f} h；"
            f"沿程最大风险 R {_fmt_risk3(max_risk)}（标度 {max_scale:.1f}），距 0.50 危险阈值 {max(margin, 0.0):.2f}，"
            "全程无危险航段。"
        )
    missing = int(np.sum(np.asarray(profile["level"]) < 0))
    if missing:
        finding = finding.replace("全程无危险航段", "有效节点未见危险航段")
        st.warning(f"{missing} / {node_count} 个节点无有效风险值。缺测区不能视为安全，危险里程仅按有数据的端点统计。")
    st.html(_finding_html(MODES[mode] + " · " + finding, stat_key))

    # ---------- KPI ----------
    max_hint = "航线未经过有效海域"
    if max_risk is not None:
        max_hint = f"节点 {max_index} · {float(max_lon):.2f}°E / {abs(float(max_lat)):.2f}°S · 等级「{level_name}」"
    if danger_km > 0 and total_km > 0:
        danger_hint = f"{danger_km:.1f} km / {danger_hours:.1f} h · 占全程 {danger_km / total_km * 100.0:.0f}%"
    else:
        danger_hint = (
            "无有效数据"
            if max_risk is None
            else f"有效节点未达危险阈值 · 最大 R {_fmt_risk3(max_risk)} 距 0.50 差 {max(0.50 - max_risk, 0.0):.2f}"
        )
    kpi_row(
        [
            {
                "label": "航线全长",
                "value": f"{total_km:.1f}",
                "unit": "km",
                "hint": f"{MODES[mode]} · {node_count} 点 · 共 {len(waypoints) + 1} 段",
                "tone": "accent",
                "icon": "route",
            },
            {
                "label": "预计航时",
                "value": f"{total_hours:.1f}",
                "unit": "h",
                "hint": f"航速 {speed_kn:.1f} kn · 1 kn = 1.852 km/h",
                "tone": "accent",
                "icon": "schedule",
            },
            {
                "label": "沿程最大风险",
                "value": "—" if max_risk is None else _fmt_risk3(max_risk),
                "unit": "",
                "tag": "R×8" if max_risk is None else f"标度 {max_scale:.1f} / 8",
                "hint": max_hint,
                "tone": "danger" if (max_risk is not None and max_risk >= 0.50) else "warning",
                "icon": "warning",
            },
            {
                "label": "危险航段",
                "value": "—" if max_risk is None else f"{danger_km:.0f}",
                "unit": "km",
                "tag": "≥ 0.50",
                "hint": danger_hint,
                "tone": "danger" if danger_km > 0 else "success",
                "icon": "crisis_alert",
            },
        ]
    )

    # ---------- 主区：地图 + 沿程剖面 / 航次摘要 ----------
    left, right = st.columns([1.32, 1], gap="medium")
    with left:
        with st.container(key="card_route_map"):
            card_head(
                "月均波高与传播方向" if waves else "基础风险场与航线",
                f"{options['year']} 年 {options['month']} 月 · {ship_name} · {stat_short} · {speed_kn:.1f} kn"
                + (f" · 含 {len(waypoints)} 个途径点" if waypoints else ""),
                eyebrow="WAVE / Hs · m" if waves else "FIELD / ROUTE · R×8 → 0–8",
                meta="固定色标 0–8",
                icon="explore",
            )
            map_alt = (
                f"{options['year']} 年 {options['month']} 月 {ship_name} 风险场（风险指数 R×8 映射到 0–8 标准色标）"
                f"与{route_short}航线；节点按四级风险着色，起点、终点与最大风险点已标注"
            )
            figure = _risk_map_figure(profile, risk, box_mode, waves)
            if waves:
                map_alt = "月均有效波高（米）与传播方向，节点按所选算法风险着色"
                st.caption("底色为月均波高（0–8 m），箭头指向传播方向，航线节点按风险着色。")
            render_plotly(
                figure,
                key=ROUTE_MAP_KEY,
                alt=map_alt,
                config=MAP_CONFIG,
                on_select="rerun",
                selection_mode=("box",),
            )
            notice = str(st.session_state.get("_route_box_notice") or "")
            st.html(_map_foot_html(profile, box_mode, extra_count, notice, waves))

    with right:
        with st.container(key="card_route_profile"):
            card_head(
                "沿程风险剖面",
                "左轴风险 ×8，右轴虚线为月均波高（m）。浅红区间为危险航段。",
                eyebrow="ALONG-TRACK PROFILE",
                meta=f"R×8 · {stat_short}",
                icon="route",
            )
            if max_risk is None:
                empty_state(
                    "该航线无有效风险剖面",
                    "起终点 / 途径点可能位于陆地或研究区外；请调整坐标，或改选一条预设航线。",
                    icon="sailing",
                )
            else:
                alt = (
                    f"{route_short}沿程风险剖面（{stat_short}）：纵轴为 0–8 统一风险标度，虚线 2 / 4 / 6 对应 "
                    f"R 0.25 / 0.50 / 0.75；最大风险 R {_fmt_risk3(max_risk)}，危险航段 {danger_km:.1f} km"
                )
                render_plotly(
                    _profile_figure(profile),
                    key="route_profile_chart",
                    alt=alt,
                    config=PLOT_CONFIG,
                )
                if danger_km > 0:
                    foot = (
                        f"浅红区间为危险航段（R ≥ 0.50），合计 {danger_km:.1f} km / {danger_hours:.1f} h；"
                        f"最大风险 R {_fmt_risk3(max_risk)}（标度 {max_scale:.1f}）出现在 "
                        f"{'—' if max_dist is None else f'{max_dist:.0f} km'} 处（节点 {max_index}）。"
                    )
                else:
                    foot = (
                        f"有效节点未达 0.50 危险阈值；最大风险 R {_fmt_risk3(max_risk)}（标度 {max_scale:.1f}）出现在 "
                        f"{'—' if max_dist is None else f'{max_dist:.0f} km'} 处（节点 {max_index}），"
                        f"距阈值 {max(0.50 - max_risk, 0.0):.2f}。"
                    )
                st.html(f'<div class="cs-p34-profile-foot">{html.escape(foot)}</div>')

        with st.container(key="card_route_summary"):
            card_head(
                "航次摘要与等级分布",
                f"节点 {node_count} · 危险航段按两端任一节点等级 ≥ 2 计入",
                eyebrow="PASSAGE DETAILS",
                meta=f"{node_count} 节点",
                icon="sailing",
            )
            waypoint_text = (
                "无"
                if not waypoints
                else f"{len(waypoints)} 个" + (f"（其中框选 {extra_count} 个）" if extra_count else "")
            )
            coord_text = (
                f"{options['lon1']:.2f}°E / {abs(options['lat1']):.2f}°S → "
                f"{options['lon2']:.2f}°E / {abs(options['lat2']):.2f}°S"
            )
            if max_risk is None:
                max_text = "—"
            else:
                max_text = f"<b>R {_fmt_risk3(max_risk)}</b>（标度 {max_scale:.1f} / 8 · {html.escape(level_name)}）"
                if max_index >= 0 and max_lon is not None and max_lat is not None:
                    max_text += (
                        f'<br><span class="cs-p34-kv-sub">节点 {max_index} · {float(max_lon):.2f}°E / '
                        f"{abs(float(max_lat)):.2f}°S · 里程 {'—' if max_dist is None else f'{max_dist:.0f} km'}</span>"
                    )
            if max_risk is None:
                danger_text = "—"
            elif danger_km > 0:
                pct = danger_km / total_km * 100.0 if total_km > 0 else 0.0
                danger_text = f"<b>{danger_km:.1f} km</b> / {danger_hours:.1f} h（占全程 {pct:.0f}%）"
            else:
                danger_text = "<b>0.0 km</b>（有效节点无危险航段）"
            st.html(
                kv_list(
                    [
                        ("航线", html.escape(_short_route(preset_name))),
                        ("起终点", html.escape(coord_text)),
                        ("途径点", html.escape(waypoint_text)),
                        ("船型 / 航速", f"{html.escape(ship_name)} · {speed_kn:.1f} kn"),
                        ("年月 / 统计方式", html.escape(f"{options['year']} 年 {options['month']} 月 · {stat_tag}")),
                        ("沿程最大风险", max_text),
                        ("危险航段", danger_text),
                    ]
                )
            )
            st.caption("下方分布统计全海域基础风险场，未加入航向航速修正。")
            st.html(_level_distribution_html(risk))
            st.html(
                '<div class="cs-card-foot-note cs-p34-summary-note">口径：'
                + html.escape(str(risk.get("note") or ""))
                + "。"
                + html.escape(str(profile.get("note") or ""))
                + "。</div>"
            )

    _route_details(profile, options)
    _render_accidents()

    render_footer(note=ROUTE_FOOTER_NOTE)
