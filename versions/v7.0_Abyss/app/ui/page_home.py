# -*- coding: utf-8 -*-
"""总览介绍页：品牌 Hero + 三块态势板 + 四个主界面入口。

设计参照 PDF 图1–图4 的“海况—风险—航线”指挥台语言：
* Hero 右侧是一张真实 2025 年 7 月海况 + 好望角外海穿越航线（P95 情景）地图；
* “态势三板”分别对应海况（波向—波高玫瑰）、极端识别（P95 空间分位与连通事件）、
  航线风险（P95 沿程剖面，R×8 映射到统一 0–8 标度）；
* 下方四个入口整卡可点，分别进入四个主界面。
"""

from __future__ import annotations

import html
from pathlib import Path

import numpy as np
import plotly.graph_objects as go
import streamlit as st

from core import api
from core import data as cdata
from ui.charts import wave_rose_figure, wave_rose_legend_html
from ui.common import (
    APP_NAME,
    MAP_CONFIG,
    NAV_URLS,
    PLOT_CONFIG,
    PORTALS,
    apply_plotly_theme,
    card_head,
    colorbar_legend,
    empty_state,
    inject_page_css,
    level_legend,
    render_footer,
    render_plotly,
    section_heading,
)
from ui.extreme_model import EXTREME_COLOR, QUANTILE_BY_LEVEL, detect_extremes
from ui.mapbase import add_field_image, coastline_trace, style_map_figure
from ui.palette import VALUE_MAX, color_at, gradient_css
from ui.theme import get_theme

#: 总览演示所用参考年月（与四页默认口径一致）
REFERENCE_YEAR = 2025
REFERENCE_MONTH = 7
REFERENCE_LEVEL = "P95"
REFERENCE_ROUTE = (17.0, -35.0, 24.5, -38.5)
REFERENCE_SHIP = "container"
REFERENCE_STAT = "p95"

HOME_CSS = """
.cs-home-board .cs-card-head { margin-bottom: 0; }
.cs-board-stack { display: flex; flex-direction: column; gap: 9px; }
.cs-portal-board { margin-top: 2px; }
.cs-home-section-gap { height: 6px; }
.cs-event-mini b { font-variant-numeric: tabular-nums; }
.cs-hero-map-foot .cs-scale { margin-top: 1px; }
"""


def _portal_accent(theme_key: str, key: str) -> str:
    """入口卡 UI 强调色：保证在各自主题底色上的可读性；数据色仍用标准 0–8。"""
    accents = {
        "aegean": {"map": "#0B7A93", "extreme": "#C63D2D", "route": "#B86A1E", "compare": "#227A5E"},
        "abyss": {"map": "#4FE0CD", "extreme": "#FF6B5E", "route": "#FFB454", "compare": "#8FD46B"},
        "atlas": {"map": "#1E6B63", "extreme": "#B5432C", "route": "#94641C", "compare": "#4F6B3A"},
    }
    return accents.get(theme_key, accents["aegean"]).get(key, "#0B7A93")


# ---------------------------------------------------------------------------
# 数据读取（一次读取，三板与 Hero 复用）
# ---------------------------------------------------------------------------
def _reference_period() -> tuple[int, int]:
    """返回参考年月：取数据中最新年份的 7 月；无数据时回退 2025-07。"""
    try:
        status = cdata.data_status()
        years = status.get("years") or []
        if years:
            year = int(years[-1])
            if year != REFERENCE_YEAR:
                try:
                    cdata.load_field(year, REFERENCE_MONTH, "swh")
                except Exception:  # noqa: BLE001
                    year = REFERENCE_YEAR
            return year, REFERENCE_MONTH
    except Exception:  # noqa: BLE001
        pass
    return REFERENCE_YEAR, REFERENCE_MONTH


@st.cache_data(show_spinner=False, max_entries=4)
def _load_home_data(year: int, month: int) -> dict:
    """读取总览所需真实数据：海况场、波向、P95 极端区、P95 航线剖面。"""
    lat, lon, hs = cdata.load_field(year, month, var="swh")
    _, _, mwd = cdata.load_field(year, month, var="mwd")
    lat = np.asarray(lat, dtype=float)
    lon = np.asarray(lon, dtype=float)
    hs = np.asarray(hs, dtype=float)
    mwd = np.asarray(mwd, dtype=float)
    extremes = detect_extremes(hs, lat, lon, QUANTILE_BY_LEVEL[REFERENCE_LEVEL])
    profile = api.route_risk(
        *REFERENCE_ROUTE,
        speed_kn=20.0,
        year=int(year),
        month=int(month),
        ship=REFERENCE_SHIP,
        stat=REFERENCE_STAT,
    )
    valid = np.isfinite(hs)
    direction_valid = valid & np.isfinite(mwd)
    direction = np.mod(mwd[direction_valid] + 11.25, 360.0)
    direction_bins = np.floor(direction / 22.5).astype(int) % 16
    direction_counts = np.bincount(direction_bins, minlength=16).astype(float)
    direction_total = max(float(direction_counts.sum()), 1.0)
    # 16 方位：202.5°=SSW，225°=SW，247.5°=WSW；SW + WSW 两档合计
    sw_wsw_pct = float((direction_counts[10] + direction_counts[11]) / direction_total * 100.0)
    return {
        "year": int(year),
        "month": int(month),
        "lat": lat,
        "lon": lon,
        "hs": hs,
        "mwd": mwd,
        "extremes": extremes,
        "profile": profile,
        "mean_hs": float(np.nanmean(hs)),
        "max_hs": float(np.nanmax(hs)),
        "valid_cells": int(valid.sum()),
        "total_cells": int(valid.size),
        "sw_wsw_pct": sw_wsw_pct,
    }


# ---------------------------------------------------------------------------
# 图：Hero 地图 / 极端识别小图 / 沿程风险剖面
# ---------------------------------------------------------------------------
def _add_map_labels(figure: go.Figure, theme: dict) -> None:
    """研究区地理注记（不遮挡航线与高值区）。"""
    ink = theme["map"]["ink"]
    route = theme["route"]
    hover_bg = theme["map"]["hover_bg"]
    hover_fg = theme["map"]["hover_fg"]
    ocean_labels = (
        (16.3, -40.9, "南 大 西 洋", ink, 9, 0.62),
        (23.0, -40.9, "印 度 洋", ink, 9, 0.62),
        (21.4, -31.1, "南 非", ink, 9, 0.55),
    )
    for x, y, text, color, size, opacity in ocean_labels:
        figure.add_annotation(
            x=x,
            y=y,
            text=text,
            showarrow=False,
            font={"size": size, "color": color, "family": theme["fonts"]["sans"]},
            opacity=opacity,
            xanchor="center",
            yanchor="middle",
        )
    place_labels = (
        (18.42, -33.58, "开普敦"),
        (20.05, -34.52, "厄加勒斯角"),
    )
    for x, y, text in place_labels:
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
    figure.add_annotation(
        x=19.65,
        y=-39.55,
        text="好望角外海穿越 · 西 → 东",
        showarrow=False,
        font={"size": 9, "color": route["label"], "family": theme["fonts"]["sans"]},
        bgcolor=route["label_bg"],
        bordercolor=theme["colors"]["line"],
        borderwidth=1,
        borderpad=4,
        opacity=0.95,
    )


def _hero_map_figure(year: int, month: int, data: dict) -> go.Figure:
    """Hero 主图：2025-07 有效波高场 + P95 航线（0–8 标准色）。"""
    theme = get_theme()
    lat, lon, hs = data["lat"], data["lon"], data["hs"]
    profile = data["profile"]
    figure = go.Figure()

    add_field_image(
        figure,
        lat,
        lon,
        hs,
        colorscale="standard",
        vmin=0.0,
        vmax=VALUE_MAX,
        step=4,
        show_colorbar=False,
        hover_grid=True,
        hover_label="有效波高 Hs",
        hover_unit="m",
        hover_decimals=2,
        name="有效波高",
    )
    figure.add_trace(coastline_trace(width=0.9))

    route_lon = np.asarray(profile["lon"], dtype=float)
    route_lat = np.asarray(profile["lat"], dtype=float)
    route_risk = np.asarray(profile["risk"], dtype=float)
    route_level = np.asarray(profile["level"], dtype=int)
    route = theme["route"]

    # 航线双描边：深色/浅色外壳 + 主题航线色，保证在任意海况底色上清晰
    figure.add_trace(
        go.Scatter(
            x=route_lon,
            y=route_lat,
            mode="lines",
            line={"color": route["casing"], "width": 5.2},
            hoverinfo="skip",
            showlegend=False,
        )
    )
    figure.add_trace(
        go.Scatter(
            x=route_lon,
            y=route_lat,
            mode="lines",
            line={"color": route["line"], "width": 2.4},
            name="好望角外海穿越",
            hoverinfo="skip",
            showlegend=False,
        )
    )

    # 航线中段采样点：用标准 0–8 风险色标记风险等级
    pick = np.linspace(0, len(route_lon) - 1, 22).astype(int)
    pick = np.unique(pick)
    node_colors = [color_at(float(route_risk[i]) * VALUE_MAX) if np.isfinite(route_risk[i]) else theme["colors"]["muted"] for i in pick]
    figure.add_trace(
        go.Scatter(
            x=route_lon[pick],
            y=route_lat[pick],
            mode="markers",
            marker={
                "size": 5.4,
                "color": node_colors,
                "line": {"color": route["casing"], "width": 1.2},
            },
            customdata=np.column_stack(
                [
                    np.asarray(profile["dist_km"], dtype=float)[pick],
                    route_risk[pick],
                    route_level[pick].astype(float),
                ]
            ),
            hovertemplate=(
                "里程 %{customdata[0]:.1f} km<br>"
                "风险 R %{customdata[1]:.3f}（标度 %{customdata[1]:.2f}×8）<br>"
                "等级 %{customdata[2]:.0f}<extra></extra>"
            ),
            showlegend=False,
        )
    )

    # 起终点
    figure.add_trace(
        go.Scatter(
            x=[route_lon[0]],
            y=[route_lat[0]],
            mode="markers",
            marker={"size": 11, "color": route["start"], "line": {"color": route["casing"], "width": 2.2}},
            hovertemplate="起点 · 好望角外海<br>经度 %{x:.2f}°E<br>纬度 %{y:.2f}°<extra></extra>",
            showlegend=False,
        )
    )
    figure.add_trace(
        go.Scatter(
            x=[route_lon[-1]],
            y=[route_lat[-1]],
            mode="markers",
            marker={"size": 11, "color": route["end"], "line": {"color": route["casing"], "width": 2.2}},
            hovertemplate="终点 · 好望角外海<br>经度 %{x:.2f}°E<br>纬度 %{y:.2f}°<extra></extra>",
            showlegend=False,
        )
    )

    finite = np.isfinite(route_risk)
    if finite.any():
        max_index = int(np.nanargmax(route_risk))
        figure.add_trace(
            go.Scatter(
                x=[route_lon[max_index]],
                y=[route_lat[max_index]],
                mode="markers",
                marker={"size": 11, "color": route["casing"], "symbol": "circle", "line": {"color": route["end"], "width": 2.6}},
                hovertemplate=(
                    "沿程最大风险<br>R %{customdata[0]:.3f}（标度 %{customdata[0]:.2f}×8）<br>"
                    "里程 %{customdata[1]:.1f} km<extra></extra>"
                ),
                customdata=np.array([[route_risk[max_index], profile["dist_km"][max_index]]]),
                showlegend=False,
            )
        )
        figure.add_annotation(
            x=float(route_lon[max_index]),
            y=float(route_lat[max_index]),
            ax=20,
            ay=40,
            text=f"最大风险 R {route_risk[max_index]:.3f}",
            showarrow=True,
            arrowhead=2,
            arrowsize=0.8,
            arrowwidth=1.2,
            arrowcolor=route["end"],
            font={"size": 9, "color": route["label"], "family": theme["fonts"]["sans"]},
            bgcolor=route["label_bg"],
            bordercolor=route["end"],
            borderwidth=1,
            borderpad=3,
        )

    _add_map_labels(figure, theme)
    style_map_figure(
        figure,
        height=330,
        show_ticks=False,
        show_grid=False,
        margin={"l": 2, "r": 2, "t": 2, "b": 2},
        dragmode="pan",
    )
    # 注记带底色的标记（开普敦/厄加勒斯角）在暗色主题下需更高对比
    return figure


def _extreme_board_figure(data: dict) -> go.Figure:
    """三板之二：P95 极端区小地图（红区 + 连通事件编号）。"""
    theme = get_theme()
    lat, lon, hs = data["lat"], data["lon"], data["hs"]
    extremes = data["extremes"]
    figure = go.Figure()
    add_field_image(
        figure,
        lat,
        lon,
        hs,
        colorscale="standard",
        vmin=0.0,
        vmax=VALUE_MAX,
        step=8,
        show_colorbar=False,
        hover_grid=False,
        overlay_mask=extremes.mask if extremes.mask.any() else None,
        overlay_color=EXTREME_COLOR,
        overlay_alpha=0.72,
        name="有效波高",
    )
    figure.add_trace(coastline_trace(width=0.7))
    if extremes.events:
        figure.add_trace(
            go.Scatter(
                x=[event.peak_lon for event in extremes.events],
                y=[event.peak_lat for event in extremes.events],
                mode="markers+text",
                marker={
                    "size": 16,
                    "color": theme["colors"]["card"],
                    "line": {"color": EXTREME_COLOR, "width": 1.8},
                },
                text=[str(event.event_id) for event in extremes.events],
                textposition="middle center",
                textfont={"size": 8.5, "color": theme["colors"]["ink"], "family": theme["fonts"]["num"]},
                customdata=np.column_stack(
                    [
                        np.array([event.event_id for event in extremes.events], dtype=float),
                        np.array([event.cells for event in extremes.events], dtype=float),
                        np.array([event.peak_swh for event in extremes.events], dtype=float),
                    ]
                ),
                hovertemplate=(
                    "极端区 %{customdata[0]:.0f}<br>格点 %{customdata[1]:.0f} 个<br>"
                    "峰值波高 %{customdata[2]:.2f} m<extra></extra>"
                ),
                showlegend=False,
            )
        )
    style_map_figure(
        figure,
        height=204,
        show_ticks=False,
        show_grid=False,
        lon_range=(14.55, 25.45),
        lat_range=(-42.75, -29.65),
        margin={"l": 2, "r": 2, "t": 2, "b": 2},
        dragmode="pan",
    )
    return figure


def _profile_board_figure(data: dict) -> go.Figure:
    """三板之三：P95 沿程风险剖面（统一 0–8 标度，虚线 2/4/6 对应 0.25/0.50/0.75）。"""
    theme = get_theme()
    chart = theme["chart"]
    colors = theme["colors"]
    profile = data["profile"]
    dist = np.asarray(profile["dist_km"], dtype=float)
    risk = np.asarray(profile["risk"], dtype=float)
    scaled = risk * VALUE_MAX

    figure = go.Figure()
    figure.add_trace(
        go.Scatter(
            x=dist,
            y=scaled,
            mode="lines",
            line={"color": chart["palette"][0], "width": 2.4},
            fill="tozeroy",
            fillcolor=f"{chart['palette'][0]}1F",
            name="沿程风险标度",
            customdata=risk,
            hovertemplate=(
                "沿航线 %{x:.1f} km<br>"
                "风险标度 %{y:.2f} / 8<br>"
                "风险指数 R %{customdata:.3f}<extra></extra>"
            ),
        )
    )
    for value, label in ((2.0, "注意"), (4.0, "危险"), (6.0, "极端")):
        figure.add_hline(
            y=value,
            line={"color": colors["line_strong"], "width": 0.9, "dash": "dot"},
            annotation_text=f"{value:.0f}",
            annotation_position="right",
            annotation_font={"size": 8, "color": colors["muted"]},
        )
    finite = np.isfinite(scaled)
    if finite.any():
        index = int(np.nanargmax(scaled))
        figure.add_trace(
            go.Scatter(
                x=[dist[index]],
                y=[scaled[index]],
                mode="markers",
                marker={"size": 7, "color": chart["palette"][1], "line": {"color": colors["card"], "width": 1.4}},
                hovertemplate="最大风险 R %{customdata:.3f}<br>标度 %{y:.2f} / 8<extra></extra>",
                customdata=[risk[index]],
                showlegend=False,
            )
        )
    apply_plotly_theme(figure, compact=True)
    figure.update_layout(
        height=292,
        margin={"l": 32, "r": 22, "t": 10, "b": 30},
        showlegend=False,
        hovermode="x unified",
    )
    figure.update_xaxes(
        title={"text": "沿航线里程 (km)", "font": {"size": 9.5, "color": colors["muted"]}},
        range=[0, float(dist[-1]) if dist.size else 1.0],
        nticks=4,
    )
    figure.update_yaxes(
        title={"text": "风险标度", "font": {"size": 9.5, "color": colors["muted"]}},
        range=[0, 8],
        tickvals=[0, 2, 4, 6, 8],
        ticktext=["0", "2", "4", "6", "8"],
    )
    return figure


# ---------------------------------------------------------------------------
# HTML 片段
# ---------------------------------------------------------------------------
def _hero_copy(theme: dict, year: int, month: int) -> str:
    facts = (
        ("2016–2025", "十年再分析时序"),
        ("14,612", "6 h 时次"),
        ("61×51", "0.2° 网格"),
        ("0–8", "固定标准色标"),
    )
    facts_html = "".join(
        f'<div class="cs-fact"><b>{html.escape(value)}</b><span>{html.escape(label)}</span></div>'
        for value, label in facts
    )
    seal = (
        f'<div class="cs-hero-seal" aria-hidden="true">CAPESAFE<br>2026<br>图志</div>'
        if theme["key"] == "atlas"
        else ""
    )
    # Aegean 晴海 / Abyss 夜航按用户反馈：移除 Hero 顶部眉题/赛事落款与导语段落，保留系统名、主标题、CTA 与事实条。
    clean_hero = theme["key"] in {"aegean", "abyss"}
    eyebrow_html = ""
    lead_html = ""
    if not clean_hero:
        eyebrow_html = f"""
  <div class="cs-hero-eyebrow">
    <span class="cs-hero-live" aria-hidden="true"></span>
    <span>{html.escape(theme["hero_eyebrow"])}</span>
    <span class="cs-hero-pill">{html.escape(theme["hero_note"])}</span>
  </div>"""
        lead_html = f'\n  <p class="cs-hero-lead">{html.escape(theme["hero_lead"])}</p>'
    return f"""
{seal}
<div class="cs-hero-copy{' cs-hero-copy--clean' if clean_hero else ''}">{eyebrow_html}
  <div class="cs-hero-system">{html.escape(APP_NAME)}</div>
  <h1 class="cs-hero-title">{theme["hero_title"]}</h1>{lead_html}
  <div class="cs-hero-actions">
    <a class="cs-btn cs-btn--primary" href="#boards">查看态势三板 <span class="arrow">↓</span></a>
    <a class="cs-btn" href="?page=route&amp;stat=p95">进入航线风险 <span class="arrow">→</span></a>
  </div>
  <div class="cs-hero-facts">{facts_html}</div>
</div>
"""


def _hero_map_head(year: int, month: int) -> str:
    return f"""
<div class="cs-hero-map-head">
  <div class="cs-hero-map-title">
    <b>{year} 年 {month} 月 · 海况与航线</b>
    <span>P95 Extreme Scenario · Container 20 kn</span>
  </div>
  <span class="cs-hero-map-date">{year}.{month:02d}</span>
</div>
"""


def _hero_map_foot(data: dict) -> str:
    profile = data["profile"]
    summary = profile["summary"]
    max_risk = summary.get("max_risk")
    danger_km = summary.get("danger_km")
    scale_html = colorbar_legend(
        "有效波高 Hs",
        "m",
        note="固定色标 0–8 · 标准色",
        compact=True,
    )
    stats = (
        f'<div class="cs-hero-map-stat"><b>{data["mean_hs"]:.2f}<small>m</small></b><span>月均波高</span></div>'
        f'<div class="cs-hero-map-stat"><b>{"—" if max_risk is None else f"{max_risk:.3f}"}</b><span>P95 沿程最大风险 R</span></div>'
        f'<div class="cs-hero-map-stat"><b>{"—" if danger_km is None else f"{danger_km:.0f}"}<small>km</small></b><span>危险航段（P95 情景）</span></div>'
    )
    return f"""
<div class="cs-hero-map-foot">
  {scale_html}
  <div class="cs-hero-map-foot-row">
    <div class="cs-hero-map-stats">{stats}</div>
    <div class="cs-chip-row">
      <span class="cs-chip cs-chip--warn"><i></i>P95 极端情景 · 20 kn</span>
      <span class="cs-chip"><i></i>航线节点 = R×8 标准色</span>
    </div>
  </div>
  <div class="cs-hero-map-caption">
    <span>底图：离线 Natural Earth 10m 海岸线 · 数据：CMEMS WAVERYS 再分析</span>
    <span>{data["year"]}-{data["month"]:02d} · 20 kn · 集装箱船</span>
  </div>
</div>
"""


def _board_one(data: dict) -> None:
    theme = get_theme()
    year, month = data["year"], data["month"]
    with st.container(key="card_board1"):
        card_head(
            "海况态势",
            f"{year} 年 {month} 月 · 有效波高月均与波向（来向）",
            eyebrow="BOARD 01 / SEA STATE",
            meta="0–8 标准色标",
            icon="waves",
        )
        figure = wave_rose_figure(data["hs"], data["mwd"], height=296, show_legend=False)
        render_plotly(
            figure,
            key="home_rose_chart",
            alt=f"{year} 年 {month} 月波向—波高玫瑰，按 16 方位统计海面格点占比，色带对应 0–8 m 标准色阶",
            config=PLOT_CONFIG,
        )
        st.html(
            f"""
<div class="cs-board-stack">
  {wave_rose_legend_html()}
  <div class="cs-board-metric-row">
    <div class="cs-board-metric"><b>{data["mean_hs"]:.2f}<small>m</small></b><span>月均有效波高</span></div>
    <div class="cs-board-metric"><b>{data["max_hs"]:.2f}<small>m</small></b><span>月均场峰值</span></div>
    <div class="cs-board-metric"><b>{data["valid_cells"]}<small>/ {data["total_cells"]}</small></b><span>海上有效格点</span></div>
  </div>
  <p class="cs-board-finding">SW–WSW 向浪占 <b>{data["sw_wsw_pct"]:.1f}%</b>；月均 {data["mean_hs"]:.2f} m，峰值 {data["max_hs"]:.2f} m。</p>
  <div class="cs-board-note"><span>径向 = 该来向格点占比；色带 = 波高 0–8 m</span><a class="cs-text-link" href="?page=map">进入海况监测 <span class="arrow">→</span></a></div>
</div>
"""
        )


def _board_two(data: dict) -> None:
    extremes = data["extremes"]
    events = sorted(extremes.events, key=lambda event: (-event.peak_swh, -event.cells))[:3]
    events_html = "".join(
        f'<div class="cs-event-mini"><i>{event.event_id}</i><span>极端区 {event.event_id} · {event.cells} 格点</span><b>{event.peak_swh:.2f} m</b><span>峰值</span></div>'
        for event in events
    )
    with st.container(key="card_board2"):
        card_head(
            "极端识别",
            f"月均场 P95 空间分位（{extremes.threshold:.2f} m）· 8 邻域连通事件",
            eyebrow="BOARD 02 / EXTREME",
            meta=f"{extremes.event_count} 个事件",
            icon="crisis_alert",
        )
        figure = _extreme_board_figure(data)
        render_plotly(
            figure,
            key="home_extreme_chart",
            alt=f"{data['year']} 年 {data['month']} 月 P95 极端区小地图，红区为超阈格点，白底红圈为连通事件编号",
            config=MAP_CONFIG,
        )
        st.html(
            f"""
<div class="cs-board-stack">
  <div class="cs-board-metric-row">
    <div class="cs-board-metric"><b>{int(extremes.mask.sum())}</b><span>超阈格点</span></div>
    <div class="cs-board-metric"><b>{extremes.threshold:.2f}<small>m</small></b><span>P95 阈值</span></div>
    <div class="cs-board-metric"><b>{extremes.event_count}</b><span>8 邻域事件</span></div>
  </div>
  <div class="cs-event-mini-list">{events_html}</div>
  <p class="cs-board-finding">P95 = <b>{extremes.threshold:.2f} m</b> 以上 {int(extremes.mask.sum())} 个格点汇成 {extremes.event_count} 个极端区，峰值 {max((e.peak_swh for e in extremes.events), default=0):.2f} m。</p>
  <div class="cs-board-note"><span>红区按 8 邻域连通编号；阈值仅用于界面识别演示</span><a class="cs-text-link" href="?page=extreme">进入极端识别 <span class="arrow">→</span></a></div>
</div>
"""
        )


def _board_three(data: dict) -> None:
    profile = data["profile"]
    summary = profile["summary"]
    max_risk = summary.get("max_risk")
    danger_km = summary.get("danger_km")
    total_km = summary.get("total_km", 0.0)
    total_hours = summary.get("total_hours", 0.0)
    with st.container(key="card_board3"):
        card_head(
            "航线风险",
            "好望角外海穿越 · 20 kn · 集装箱船 · P95 极端情景",
            eyebrow="BOARD 03 / VOYAGE",
            meta="R×8 → 0–8",
            icon="explore",
        )
        figure = _profile_board_figure(data)
        render_plotly(
            figure,
            key="home_profile_chart",
            alt="好望角外海穿越航线 P95 沿程风险剖面，纵轴为 0–8 统一风险标度，虚线对应 0.25、0.50、0.75 风险等级",
            config=PLOT_CONFIG,
        )
        st.html(
            f"""
<div class="cs-board-stack">
  <div class="cs-board-metric-row">
    <div class="cs-board-metric"><b>{"—" if max_risk is None else f"{max_risk:.3f}"}</b><span>沿程最大风险 R</span></div>
    <div class="cs-board-metric"><b>{"—" if danger_km is None else f"{danger_km:.0f}"}<small>km</small></b><span>危险航段（≥0.50）</span></div>
    <div class="cs-board-metric"><b>{total_hours:.1f}<small>h</small></b><span>预计航时 · {total_km:.0f} km</span></div>
  </div>
  {level_legend()}
  <p class="cs-board-finding">P95 情景下全程 {total_km:.1f} km / {total_hours:.1f} h 均处危险级，最大 R <b>{"—" if max_risk is None else f"{max_risk:.3f}"}</b>。</p>
  <div class="cs-board-note"><span>风险标度 = R × 8；虚线 2 / 4 / 6 对应 0.25 / 0.50 / 0.75</span><a class="cs-text-link" href="?page=route&amp;stat=p95">进入航线风险 <span class="arrow">→</span></a></div>
</div>
"""
        )


def _portals_html() -> str:
    theme = get_theme()
    cards = []
    for portal in PORTALS:
        color = _portal_accent(theme["key"], portal["key"])
        cards.append(
            f'<a class="cs-portal" href="{NAV_URLS[portal["key"]]}" style="--portal-accent:{color};--portal-soft:{color}1F" '
            f'aria-label="进入{html.escape(portal["title"])}">'
            f'<div class="cs-portal-top"><span class="cs-portal-no">{portal["no"]} / 04</span>'
            f'<span class="cs-portal-icon ms" aria-hidden="true">{portal["icon"]}</span></div>'
            f'<div><div class="cs-portal-title">{html.escape(portal["title"])}</div>'
            f'<div class="cs-portal-en">{html.escape(portal["en"])}</div></div>'
            f'<div class="cs-portal-desc">{html.escape(portal["desc"])}</div>'
            f'<div class="cs-portal-foot"><div class="cs-portal-stat"><b>{html.escape(portal["stat"])}</b>'
            f'<span>{html.escape(portal["stat_note"])}</span></div>'
            f'<span class="cs-portal-cta">{html.escape(portal["cta"])} <span class="arrow">→</span></span></div>'
            f"</a>"
        )
    return f'<div class="cs-portals">{"".join(cards)}</div>'


def _versions_html() -> str:
    """三种设计版本的说明带：当前版本高亮，其余版本注明随交付包提供。"""
    current = get_theme()["key"]
    versions = (
        {
            "key": "aegean",
            "label": "晴海版",
            "en": "AEGEAN",
            "tagline": "明亮、克制的海洋数据工作台",
            "desc": "浅色海图、青蓝主色与清晰留白；推荐默认，适合答辩投影与日常演示。",
            "swatch": ("#F2F6F8", "#0B7A93", "#E8613C", "#0B2239"),
            "note": "推荐默认 · 投影友好",
        },
        {
            "key": "abyss",
            "label": "夜航版",
            "en": "ABYSS",
            "tagline": "深色航海指挥台，为夜航与风暴值班而生",
            "desc": "深海军蓝、青绿与琥珀状态色、细线面板与雷达环；适合夜航值班场景。",
            "swatch": ("#06131D", "#4FE0CD", "#FFB454", "#EAF6F8"),
            "note": "深色值守 · 高密度读数",
        },
        {
            "key": "atlas",
            "label": "图志版",
            "en": "ATLAS",
            "tagline": "暖纸、衬线与朱红，让海况像一部可查的图志",
            "desc": "暖纸底、Noto Serif SC 标题、朱印与图版框；适合申报图版与图志式阅读。",
            "swatch": ("#F2EEE3", "#162B34", "#B5432C", "#1E6B63"),
            "note": "图版质感 · 衬线叙事",
        },
    )
    cards = []
    for item in versions:
        is_current = item["key"] == current
        swatch = "".join(f'<i style="background:{color}"></i>' for color in item["swatch"])
        badge = "当前版本" if is_current else "独立便携包"
        current_attr = ' aria-current="true"' if is_current else ""
        cls = "cs-edition is-current" if is_current else "cs-edition"
        cards.append(
            f'<div class="{cls}"{current_attr}>'
            f'<div class="cs-edition-top"><span class="cs-edition-swatch" aria-hidden="true">{swatch}</span>'
            f'<span class="cs-edition-badge">{badge}</span></div>'
            f'<div class="cs-edition-name">{item["label"]} <span>{item["en"]}</span></div>'
            f'<div class="cs-edition-tagline">{html.escape(item["tagline"])}</div>'
            f'<p class="cs-edition-desc">{html.escape(item["desc"])}</p>'
            f'<div class="cs-edition-note">{html.escape(item["note"])}</div>'
            f"</div>"
        )
    return f'<div class="cs-editions">{"".join(cards)}</div>'


def _method_strip() -> str:
    return """
<div class="cs-method-strip">
  <div class="cs-method-cell is-lead">
    <em>DATA → DECISION</em>
    <b>从十年再分析，到一条可执行的航行判断</b>
    <span>海况场、极端识别与风险模型共用同一套 2016–2025 再分析数据；地图、剖面与表格使用同一口径，避免“各页各说”。</span>
  </div>
  <div class="cs-method-cell">
    <em>01 / SEA STATE</em>
    <b>0.2° · 6 h 再分析场</b>
    <span>有效波高、平均周期与波向；月平均场作为研究区海况底图，陆地缺测保持 NaN。</span>
  </div>
  <div class="cs-method-cell">
    <em>02 / EXTREME</em>
    <b>P95 / P99 空间分位</b>
    <span>在当月有效海域内取分位阈值，以 8 邻域连通区编号；用于快速定位高值区，不替代逐时次极值统计。</span>
  </div>
  <div class="cs-method-cell">
    <em>03 / RISK</em>
    <b>R×8 → 0–8 标准标度</b>
    <span>风险指数 R = w<sub>hs</sub>·Hs′ + w<sub>steep</sub>·s′ + w<sub>wind</sub>·U′；船型通过权重区分，色标统一到 0–8。</span>
  </div>
</div>
"""


# ---------------------------------------------------------------------------
# 页面入口
# ---------------------------------------------------------------------------
def render() -> None:
    """总览页：Hero → 态势三板 → 四个入口 → 方法带 → 页脚。"""
    inject_page_css(HOME_CSS)
    theme = get_theme()
    year, month = _reference_period()

    data: dict | None = None
    load_error = ""
    try:
        data = _load_home_data(year, month)
    except Exception as exc:  # noqa: BLE001 - 总览无数据时仍展示入口与介绍
        load_error = f"{type(exc).__name__}: {exc}"

    # ---------- Hero ----------
    with st.container(key="hero"):
        left, right = st.columns([1.02, 0.98], gap="large", vertical_alignment="center")
        with left:
            st.html(_hero_copy(theme, year, month))
        with right:
            with st.container(key="hero_map"):
                st.html(_hero_map_head(year, month))
                if data is not None:
                    render_plotly(
                        _hero_map_figure(year, month, data),
                        key="home_hero_map",
                        alt=(
                            f"{year} 年 {month} 月研究区有效波高月均场（0–8 标准色标）、"
                            "好望角外海穿越航线与 P95 风险节点"
                        ),
                        config=MAP_CONFIG,
                    )
                    st.html(_hero_map_foot(data))
                else:
                    st.html(
                        '<div class="cs-empty"><span class="cs-empty-icon ms" aria-hidden="true">cloud_off</span>'
                        '<div class="cs-empty-title">海况数据尚未就绪</div>'
                        f'<div class="cs-empty-body">总览仍可浏览；请检查 app/data/raw 下的分年数据文件。<br>{html.escape(load_error[:160])}</div></div>'
                    )

    # ---------- 态势三板 ----------
    # Aegean 晴海 / Abyss 夜航按用户反馈：移除「THREE BOARDS / 态势三板」标题区；保留 #boards 锚点供 Hero 主 CTA 跳转。
    if theme["key"] in {"aegean", "abyss"}:
        st.html('<div id="boards" class="cs-anchor" aria-hidden="true"></div>')
    else:
        section_heading(
            "态势三板",
            f"以 {year} 年 {month} 月好望角海域为例：从海况底图、P95 极端区到 P95 情景航线，三块态势板先给出整体判断。",
            eyebrow="THREE BOARDS · SITUATION SNAPSHOT",
            right=f'<a href="{NAV_URLS["map"]}">进入完整分析 <span>→</span></a>',
            anchor="boards",
        )
    board_columns = st.columns([1, 1, 1], gap="medium")
    if data is not None:
        with board_columns[0]:
            _board_one(data)
        with board_columns[1]:
            _board_two(data)
        with board_columns[2]:
            _board_three(data)
    else:
        for column in board_columns:
            with column:
                with st.container(key="card_board_empty"):
                    empty_state(
                        "态势板待数据接入",
                        "当前未读到 CMEMS 海浪数据；四个主界面入口仍可访问，接入数据后将自动展示实时态势。",
                        icon="cloud_off",
                    )

    # ---------- 四入口 ----------
    section_heading(
        "四个主界面",
        "每一块入口都通向可交互的分析工作台：海况监测、极端识别、航线风险与船型对比；四页共用固定 0–8 标准色标。",
        eyebrow="EXPLORE THE SYSTEM",
        right='<span>固定色标 0–8 · 标准色贯穿四页</span>',
    )
    st.html(_portals_html())

    # ---------- 三版说明 ----------
    section_heading(
        "三种读海的方式",
        "同一套真实数据、算法与 0–8 标准色；三版只在界面气质上不同。每个版本各打成一个独立完整便携包，可分别下载、解压运行。",
        eyebrow="THREE EDITIONS · ONE TRUTH",
        right='<span>数据 / 功能 / 色标完全一致</span>',
    )
    st.html(_versions_html())

    # ---------- 数据与方法 ----------
    section_heading(
        "数据与方法",
        "所有图表均由随包数据离线计算与渲染，不依赖在线瓦片或外部服务；口径与限制在页面与说明文档中同步标注。",
        eyebrow="DATA & METHOD",
    )
    st.html(_method_strip())

    render_footer(
        note="月平均场用于海况展示与相对比较；P95/P99 为当月空间分位，仅用于界面识别演示；风险指数与沿程风险由随包算法计算。"
    )
