# -*- coding: utf-8 -*-
"""页面②：极端海况识别——月均场空间分位阈值、8 邻域连通事件与事件新闻台。

口径（与总览三板、事件新闻页一致，见 :mod:`ui.extreme_model`）：

* 阈值：当月**月平均有效波高场**在有效海域上的空间分位（P95 / P99）；
* 事件：极端格点按 8 邻域连通区编号；
* 说明：仅用于界面识别演示；逐格点完整时间轴 P95/P99 口径保留在
  ``core.api.month_extreme``，本页未启用。

交互：点击地图红区 / 编号、或右侧极端区列表切换事件；主按钮打开独立事件新闻子页。
"""

from __future__ import annotations

import html
import warnings
from pathlib import Path

import numpy as np
import plotly.graph_objects as go
import streamlit as st

from core import data as cdata
from ui.charts import wave_rose_figure, wave_rose_legend_html
from ui.common import (
    MAP_CONFIG,
    PLOT_CONFIG,
    apply_plotly_theme,
    card_head,
    empty_state,
    inject_page_css,
    kpi_row,
    page_header,
    render_footer,
    render_plotly,
)
from ui.extreme_model import (
    DATA_PRODUCT_URL,
    EXTREME_COLOR,
    QUANTILE_BY_LEVEL,
    ExtremeEvent,
    ExtremeField,
    NewsSelection,
    _label_events,
    _news_links,
    _summarize_events,
    detect_extremes,
    label_events,
    news_links,
    summarize_events,
)
from ui.mapbase import add_field_image, coastline_trace, style_map_figure
from ui.palette import VALUE_MAX
from ui.theme import get_theme, theme_keyed

# 兼容旧接口命名（旧版页面 / 外部脚本可能引用）
_detect_extremes = detect_extremes

DEFAULT_YEAR, DEFAULT_MONTH = 2025, 7
DEFAULT_LEVEL = "P95"
LEVEL_OPTIONS: tuple[str, ...] = tuple(QUANTILE_BY_LEVEL)
LEVEL_LABEL: dict[str, str] = {"P95": "P95 · 95% 分位", "P99": "P99 · 99% 分位"}
YEAR_START, YEAR_END = 2016, 2025

DIRECTION_NAMES: tuple[str, ...] = (
    "N", "NNE", "NE", "ENE", "E", "ESE", "SE", "SSE",
    "S", "SSW", "SW", "WSW", "W", "WNW", "NW", "NNW",
)

MAP_HEIGHT = 620
MAP_MARGIN = {"l": 36, "r": 10, "t": 10, "b": 26}
#: ② 图幅外扩约 0.7°：南缘红区与编号徽章不贴边、不被裁切（刻度仍为 15–25°E / 30–42°S 研究区）
MAP_LON_RANGE = (14.7, 25.3)
MAP_LAT_RANGE = (-42.75, -29.65)

_CSS_PATH = Path(__file__).resolve().parent / "_page12.css"


_SCROLL_TOP_HTML = """
<script>
(function () {
  function toTop() {
    try {
      [
        document.querySelector('[data-testid="stMain"]'),
        document.querySelector('[data-testid="stAppViewContainer"]'),
        document.querySelector('.stApp'),
        document.scrollingElement,
        document.documentElement,
        document.body
      ].forEach(function (el) { if (el) { el.scrollTop = 0; } });
      window.scrollTo(0, 0);
    } catch (err) { /* 滚动失败不影响内容 */ }
  }
  toTop();
  requestAnimationFrame(toTop);
  setTimeout(toTop, 80);
  setTimeout(toTop, 260);
  setTimeout(toTop, 520);
})();
</script>
"""


def _inject_css() -> None:
    try:
        inject_page_css(_CSS_PATH.read_text(encoding="utf-8"))
    except OSError:
        pass


def _emit_scroll_top() -> None:
    """从新闻子页返回 ② 时滚回顶部（仅返回时触发，不影响地图/列表交互）。"""
    try:
        st.html(_SCROLL_TOP_HTML, unsafe_allow_javascript=True)
    except TypeError:  # 兼容不支持该参数的旧版 Streamlit
        pass


# ---------------------------------------------------------------------------
# 数据读取与统计（缓存）
# ---------------------------------------------------------------------------
def _extreme_direction(mwd: np.ndarray, mask: np.ndarray) -> dict | None:
    """超阈格点的主导来向（仅用于客观描述，不参与识别算法）。"""
    valid = mask & np.isfinite(mwd)
    total = int(valid.sum())
    if total == 0:
        return None
    directions = np.mod(mwd[valid] + 11.25, 360.0)
    bins = np.floor(directions / 22.5).astype(int) % 16
    counts = np.bincount(bins, minlength=16)
    index = int(np.argmax(counts))
    return {
        "total": total,
        "top_name": DIRECTION_NAMES[index],
        "top_count": int(counts[index]),
        "top_pct": float(counts[index] / total * 100.0),
    }


@st.cache_data(show_spinner="正在识别极端海况…", max_entries=24)
def _cached_extreme(year: int, month: int, level: str) -> dict:
    """读取月均有效波高场 → 空间分位阈值 → 8 邻域连通事件；附带波向与均值统计。"""
    lat, lon, values = cdata.load_field(year, month, var="swh")
    lat = np.asarray(lat, dtype=float)
    lon = np.asarray(lon, dtype=float)
    values = np.asarray(values, dtype=float)
    extremes = detect_extremes(values, lat, lon, QUANTILE_BY_LEVEL[level])

    mwd: np.ndarray | None = None
    try:
        _, _, mwd_raw = cdata.load_field(year, month, var="mwd")
        mwd = np.asarray(mwd_raw, dtype=float)
    except (OSError, ValueError):
        mwd = None

    ext_dir = _extreme_direction(mwd, extremes.mask) if mwd is not None else None
    ext_mean = float("nan")
    if extremes.mask.any():
        ext_mean = float(np.nanmean(values[extremes.mask]))

    valid = np.isfinite(values)
    return {
        "year": int(year),
        "month": int(month),
        "level": level,
        "lat": lat,
        "lon": lon,
        "values": values,
        "extremes": extremes,
        "mwd": mwd,
        "ext_dir": ext_dir,
        "ext_mean": ext_mean,
        "valid": int(valid.sum()),
        "total": int(valid.size),
        "threshold": float(extremes.threshold),
        "cells": int(extremes.mask.sum()),
    }


@st.cache_data(show_spinner="正在统计 2016–2025 年同月极端区…", max_entries=16)
def _cached_year_comparison(month: int, level: str) -> list[dict]:
    """2016–2025 年同一月份的极端事件统计（月均场空间分位口径）。"""
    rows: list[dict] = []
    for year in range(YEAR_START, YEAR_END + 1):
        try:
            lat, lon, values = cdata.load_field(year, month, var="swh")
            extremes = detect_extremes(
                np.asarray(values, dtype=float),
                np.asarray(lat, dtype=float),
                np.asarray(lon, dtype=float),
                QUANTILE_BY_LEVEL[level],
            )
        except (OSError, ValueError):
            continue
        rows.append(
            {
                "year": int(year),
                "cells": int(extremes.mask.sum()),
                "events": int(extremes.event_count),
                "peak": float(max((event.peak_swh for event in extremes.events), default=0.0)),
                "threshold": float(extremes.threshold),
            }
        )
    return rows


@st.cache_data(show_spinner="正在统计月内逐 6 h 时次…", max_entries=16)
def _cached_worst_times(year: int, month: int, level: str) -> dict:
    """月内逐时次（6 h）的超阈格点数与最大波高，返回 Top 3、全月序列与全月峰值时次。"""
    values, times = cdata.month_slice(year, month, var="swh")
    values = np.asarray(values, dtype=float)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        monthly = np.nanmean(values, axis=0)
        valid = np.isfinite(monthly)
        threshold = float(
            np.nanpercentile(monthly[valid], QUANTILE_BY_LEVEL[level] * 100.0)
        )
    records: list[dict] = []
    for index in range(values.shape[0]):
        frame = values[index]
        cells = int(np.nansum(frame > threshold))
        finite = np.isfinite(frame)
        peak = float(np.nanmax(frame)) if finite.any() else float("nan")
        records.append(
            {"time": str(times[index])[:16].replace("T", " "), "cells": cells, "peak": peak}
        )
    worst = sorted(records, key=lambda item: (item["cells"], item["peak"]), reverse=True)[:3]
    peak_record = (
        max(records, key=lambda item: item["peak"] if np.isfinite(item["peak"]) else -1.0)
        if records
        else None
    )
    return {
        "threshold": threshold,
        "records": records,
        "worst": worst,
        "peak_record": peak_record,
        "n_time": int(times.size),
        "valid_cells": int(valid.sum()),
        "time_start": str(times[0])[:16].replace("T", " ") if times.size else "",
        "time_end": str(times[-1])[:16].replace("T", " ") if times.size else "",
    }


# ---------------------------------------------------------------------------
# 图：极端高值区地图 / 年际对比 / 极端波向—波高玫瑰
# ---------------------------------------------------------------------------
def _add_map_labels(figure: go.Figure, theme: dict) -> None:
    """研究区地理注记（与总览、① 页同一套语言）。"""
    ink = theme["map"]["ink"]
    hover_bg = theme["map"]["hover_bg"]
    hover_fg = theme["map"]["hover_fg"]
    # ② 图幅外扩且南缘有红区：海域注记略北移，避免压在红区/编号上
    for x, y, text, opacity in (
        (15.95, -39.35, "南 大 西 洋", 0.60),
        (23.4, -39.9, "印 度 洋", 0.60),
        (21.4, -31.15, "南 非", 0.55),
    ):
        figure.add_annotation(
            x=x, y=y, text=text, showarrow=False,
            font={"size": 9, "color": ink, "family": theme["fonts"]["sans"]},
            opacity=opacity, xanchor="center", yanchor="middle",
        )
    for x, y, text in ((18.42, -33.58, "开普敦"), (20.05, -34.52, "厄加勒斯角")):
        figure.add_annotation(
            x=x, y=y, text=text, showarrow=False,
            font={"size": 8.5, "color": hover_fg, "family": theme["fonts"]["sans"]},
            xanchor="center", yanchor="middle",
            bgcolor=hover_bg, bordercolor=hover_bg, borderwidth=1, borderpad=2, opacity=0.86,
        )


def _badge_position(event: ExtremeEvent) -> tuple[float, float]:
    """编号徽章位置：放在峰值点；仅当超出外扩图幅时向内收。"""
    lon = min(max(float(event.peak_lon), 14.95), 25.05)
    lat = min(max(float(event.peak_lat), -42.35), -30.05)
    return lon, lat


def _thin_rose_ticks(figure: go.Figure, swh: np.ndarray, mwd: np.ndarray) -> go.Figure:
    """把玫瑰径向刻度收敛为 4 档，避免仅超阈格点（如 98% 单方位）时 10 档刻度挤在一条射线上。"""
    swh = np.asarray(swh, dtype=float)
    mwd = np.asarray(mwd, dtype=float)
    valid = np.isfinite(swh) & np.isfinite(mwd)
    if not valid.any():
        return figure
    directions = np.mod(mwd[valid] + 11.25, 360.0)
    bins = np.floor(directions / 22.5).astype(int) % 16
    total = max(int(valid.sum()), 1)
    max_pct = float(np.bincount(bins, minlength=16).max() / total * 100.0)
    if max_pct <= 10.0:
        rmax = 10.0
    elif max_pct <= 20.0:
        rmax = 20.0
    elif max_pct <= 30.0:
        rmax = 30.0
    else:
        rmax = float(np.ceil(max_pct / 10.0) * 10.0)
    ticks = [round(rmax * index / 4.0, 1) for index in range(1, 5)]
    labels = [f"{value:.0f}%" if float(value).is_integer() else f"{value:.1f}%" for value in ticks]
    figure.update_polars(radialaxis={"tickvals": ticks, "ticktext": labels})
    return figure


@theme_keyed
@st.cache_data(show_spinner=False, max_entries=48)
def _cached_extreme_figure(theme_key: str, year: int, month: int, level: str, selected_id: int | None) -> go.Figure:
    """0–8 标准色底图 + 红区叠加 + 可点击红区/编号徽章（白底红圈，选中反色）。"""
    data = _cached_extreme(year, month, level)
    extremes: ExtremeField = data["extremes"]
    lat, lon, values = data["lat"], data["lon"], data["values"]
    events = extremes.events
    event_map = {int(event.event_id): event for event in events}
    event_count = int(extremes.event_count)
    threshold = float(extremes.threshold)
    theme = get_theme()
    figure = go.Figure()

    add_field_image(
        figure,
        lat,
        lon,
        values,
        colorscale="standard",
        vmin=0.0,
        vmax=VALUE_MAX,
        step=4,
        show_colorbar=False,
        hover_grid=True,
        hovertemplate=(
            "经度 %{x:.2f}°E<br>纬度 %{y:.2f}°<br>"
            "月均有效波高 Hs %{customdata[0]:.2f} m<br>"
            f"{level} 阈值 {threshold:.2f} m · 红区为 ≥ 阈值<extra></extra>"
        ),
        overlay_mask=extremes.mask if extremes.mask.any() else None,
        overlay_color=EXTREME_COLOR,
        overlay_alpha=0.88,
        name="月均有效波高",
    )
    figure.add_trace(coastline_trace(width=0.85))

    # 红区格点：透明可点击散点（悬停给事件信息与真实波高；点击红区即可切换事件）
    if extremes.mask.any() and events:
        rows, cols = np.where(extremes.mask)
        labels = extremes.labels[rows, cols]
        peaks = np.array([event_map[int(label)].peak_swh for label in labels], dtype=float)
        cells = np.array([event_map[int(label)].cells for label in labels], dtype=float)
        red_customdata = np.column_stack(
            [
                labels.astype(float),
                np.full(labels.size, float(event_count)),
                peaks,
                cells,
                np.full(labels.size, threshold),
                values[rows, cols],
            ]
        )
        figure.add_trace(
            go.Scatter(
                x=lon[cols],
                y=lat[rows],
                mode="markers",
                marker={"size": 10, "color": "rgba(216,58,46,0.012)", "line": {"width": 0}},
                customdata=red_customdata,
                hovertemplate=(
                    "极端区 %{customdata[0]:.0f} / %{customdata[1]:.0f}<br>"
                    "月均有效波高 Hs %{customdata[5]:.2f} m（≥ 阈值）<br>"
                    f"峰值 {peaks.max() if peaks.size else 0:.2f} m · {level} 阈值 {threshold:.2f} m<br>"
                    "点击查看该事件<extra></extra>"
                ),
                name="极端红区（点击）",
                showlegend=False,
            )
        )

    # 选中态光环
    if selected_id is not None and int(selected_id) in event_map:
        selected_lon, selected_lat = _badge_position(event_map[int(selected_id)])
        figure.add_trace(
            go.Scatter(
                x=[selected_lon],
                y=[selected_lat],
                mode="markers",
                marker={
                    "size": 43,
                    "color": "rgba(0,0,0,0)",
                    "line": {"color": theme["colors"]["ink"], "width": 1.8},
                },
                hoverinfo="skip",
                showlegend=False,
            )
        )

    # 编号徽章：白底红圈；选中事件反色（红底白字）+ 尺寸加大
    if events:
        xs: list[float] = []
        ys: list[float] = []
        texts: list[str] = []
        colors: list[str] = []
        line_colors: list[str] = []
        sizes: list[float] = []
        text_colors: list[str] = []
        customdata: list[list[float]] = []
        for event in events:
            badge_lon, badge_lat = _badge_position(event)
            is_selected = selected_id is not None and int(event.event_id) == int(selected_id)
            xs.append(badge_lon)
            ys.append(badge_lat)
            texts.append(str(event.event_id))
            customdata.append(
                [
                    float(event.event_id),
                    float(event_count),
                    float(event.peak_swh),
                    float(event.cells),
                    threshold,
                ]
            )
            if is_selected:
                colors.append(EXTREME_COLOR)
                line_colors.append("#FFFFFF")
                sizes.append(31.0)
                text_colors.append("#FFFFFF")
            else:
                colors.append("rgba(255,255,255,0.97)")
                line_colors.append(EXTREME_COLOR)
                sizes.append(26.0)
                text_colors.append("#8A1F18")
        figure.add_trace(
            go.Scatter(
                x=xs,
                y=ys,
                mode="markers+text",
                marker={
                    "size": sizes,
                    "color": colors,
                    "line": {"color": line_colors, "width": 2.4},
                },
                text=texts,
                textposition="middle center",
                textfont={
                    "size": 12,
                    "color": text_colors,
                    "family": theme["fonts"]["num"],
                },
                customdata=np.asarray(customdata, dtype=float),
                hovertemplate=(
                    "极端区 %{customdata[0]:.0f} / %{customdata[1]:.0f}<br>"
                    "峰值月均波高 %{customdata[2]:.2f} m<br>"
                    "%{customdata[3]:.0f} 个极端格点 · 判定阈值 %{customdata[4]:.2f} m<br>"
                    "点击切换该事件<extra></extra>"
                ),
                name="极端区编号（点击）",
                showlegend=False,
            )
        )

    _add_map_labels(figure, theme)
    style_map_figure(
        figure,
        height=MAP_HEIGHT,
        show_ticks=True,
        show_grid=False,
        lon_range=MAP_LON_RANGE,
        lat_range=MAP_LAT_RANGE,
        margin=MAP_MARGIN,
        dragmode="pan",
    )
    figure.update_layout(clickmode="event+select")
    return figure


@theme_keyed
@st.cache_data(show_spinner=False, max_entries=16)
def _cached_year_figure(theme_key: str, month: int, level: str, current_year: int) -> go.Figure:
    """同月年际对比：柱 = 峰值月均波高（m），线 = 8 邻域连通事件数（个）。"""
    rows = _cached_year_comparison(month, level)
    theme = get_theme()
    colors = theme["colors"]
    chart = theme["chart"]
    years = [str(row["year"]) for row in rows]
    peaks = [row["peak"] for row in rows]
    events = [row["events"] for row in rows]
    cells = [row["cells"] for row in rows]
    thresholds = [row["threshold"] for row in rows]
    bar_colors = [
        EXTREME_COLOR if row["year"] == current_year else f"{colors['muted']}66" for row in rows
    ]

    figure = go.Figure()
    figure.add_trace(
        go.Bar(
            x=years,
            y=peaks,
            name="峰值波高 (m)",
            marker={"color": bar_colors, "line": {"width": 0}},
            text=[f"{value:.2f}" for value in peaks],
            textposition="outside",
            textfont={"size": 9, "color": colors["muted"], "family": theme["fonts"]["num"]},
            cliponaxis=False,
            customdata=np.column_stack([thresholds, cells, events]),
            hovertemplate=(
                "峰值 %{y:.2f} m<br>阈值 %{customdata[0]:.2f} m<br>"
                "超阈格点 %{customdata[1]:.0f} 个 · 事件 %{customdata[2]:.0f} 个<extra></extra>"
            ),
        )
    )
    figure.add_trace(
        go.Scatter(
            x=years,
            y=events,
            mode="lines+markers",
            name="连通事件数（个）",
            yaxis="y2",
            line={"color": colors["ink"], "width": 1.8},
            marker={
                "size": 6,
                "color": colors["card"],
                "line": {"color": colors["ink"], "width": 1.8},
            },
            customdata=np.column_stack([peaks, thresholds, cells]),
            hovertemplate=(
                "连通事件 %{y:.0f} 个<br>峰值 %{customdata[0]:.2f} m · 阈值 %{customdata[1]:.2f} m<extra></extra>"
            ),
        )
    )

    apply_plotly_theme(figure, compact=True)
    max_peak = max(peaks) if peaks else 1.0
    max_events = max(events) if events else 1
    figure.update_layout(
        height=260,
        margin={"l": 44, "r": 42, "t": 32, "b": 28},
        hovermode="x unified",
        showlegend=True,
        legend={
            "orientation": "h",
            "yanchor": "bottom",
            "y": 1.02,
            "xanchor": "right",
            "x": 1.0,
            "font": {"size": 10, "color": colors["muted"]},
            "bgcolor": "rgba(0,0,0,0)",
        },
        barmode="overlay",
    )
    figure.update_xaxes(type="category", showgrid=False, tickangle=0)
    figure.update_yaxes(
        title={"text": "峰值月均波高 (m)", "font": {"size": 9.5, "color": colors["muted"]}},
        range=[0, float(np.ceil(max_peak * 1.24 * 2) / 2)],
        nticks=5,
    )
    figure.update_layout(
        yaxis2={
            "title": {"text": "连通事件数（个）", "font": {"size": 9.5, "color": colors["muted"]}},
            "overlaying": "y",
            "side": "right",
            "showgrid": False,
            "zeroline": False,
            "showline": False,
            "ticks": "",
            "tickfont": {"size": 10, "color": colors["muted"]},
            # 事件数轴留出上方空间，折线不与柱顶数值/柱体重叠
            "range": [0, max_events * 1.8 + 1.1],
            "tickvals": list(range(0, max_events + 1)),
            "tickformat": "d",
            "automargin": True,
        }
    )
    return figure


# ---------------------------------------------------------------------------
# HTML 片段
# ---------------------------------------------------------------------------
def _extreme_scale_html(threshold: float, level: str) -> str:
    """固定 0–8 标准色标 + 阈值打点（红区 ≥ 阈值）。"""
    position = min(max(threshold / VALUE_MAX * 100.0, 3.0), 97.0)
    ticks = "".join(f"<span>{tick}</span>" for tick in range(0, 9))
    return f"""
<div class="cs-scale cs-ext-scale" role="group" aria-label="有效波高 Hs 固定 0–8 标准色标；{level} 阈值 {threshold:.2f} m，红区为月均有效波高 ≥ 阈值">
  <div class="cs-scale-head"><span class="cs-scale-title">有效波高 Hs<span class="cs-scale-unit">m</span></span><span class="cs-scale-note">固定色标 0–8 · 标准色</span></div>
  <div class="cs-scale-strip" aria-hidden="true"></div>
  <div class="cs-scale-ticks" aria-hidden="true">{ticks}</div>
  <div class="cs-thr-axis"><span class="cs-thr-pin" style="left:{position:.2f}%"><i aria-hidden="true"></i>{level} 阈值 {threshold:.2f} m · 红区 ≥ 阈值</span></div>
</div>
"""


def _event_rank(events: tuple[ExtremeEvent, ...], event: ExtremeEvent) -> int:
    """按（峰值，格点数）降序的事件排名（1 起）。"""
    better = sum(
        1
        for item in events
        if (item.peak_swh > event.peak_swh)
        or (item.peak_swh == event.peak_swh and item.cells > event.cells)
    )
    return better + 1


def _event_brief_html(
    year: int,
    month: int,
    level: str,
    selection: NewsSelection,
    events: tuple[ExtremeEvent, ...],
    ext_dir: dict | None,
) -> str:
    """事件速览：真实数字 + 位置 + 概述 + 口径提示。"""
    if selection is None:
        return ""
    event = selection.event
    threshold = float(selection.threshold)
    event_count = int(selection.event_count)
    rank = _event_rank(events, event)
    lon_span = event.lon_max - event.lon_min
    lat_span = event.lat_max - event.lat_min

    dir_phrase = ""
    dir_value = "—"
    if ext_dir:
        dir_phrase = (
            f"，极端格点主导来向 {ext_dir['top_name']}"
            f"（{ext_dir['top_count']}/{ext_dir['total']}）"
        )
        dir_value = f"{ext_dir['top_name']}（{ext_dir['top_count']}/{ext_dir['total']} 极端格点）"

    edge_phrase = (
        "峰值点紧邻图幅南缘（42.0°S）" if event.peak_lat <= -41.5 else "峰值点位于研究区海域内"
    )

    return f"""
<div class="cs-event-brief">
  <div class="cs-event-brief-top">
    <span class="cs-event-id">极端区 {event.event_id}<small>/ {event_count}</small></span>
    <span class="cs-event-rank">{level} · 月均峰值排序第 {rank} / {event_count}</span>
  </div>
  <p class="cs-event-lead">{year} 年 {month} 月月均场 {level} 阈值为 <b>{threshold:.2f} m</b>；极端区 {event.event_id} 由 <b>{event.cells} 个</b> 8 邻域连通极端格点组成，峰值 <b>{event.peak_swh:.2f} m</b>、区域平均 <b>{event.mean_swh:.2f} m</b>。</p>
  <div class="cs-event-facts">
    <div class="cs-event-fact"><span>中心位置</span><b>{event.center_lon:.2f}°E · {abs(event.center_lat):.2f}°S</b></div>
    <div class="cs-event-fact"><span>峰值位置</span><b>{event.peak_lon:.2f}°E · {abs(event.peak_lat):.2f}°S</b></div>
    <div class="cs-event-fact"><span>覆盖范围</span><b>{lon_span:.1f}° 经度 × {lat_span:.1f}° 纬度</b></div>
    <div class="cs-event-fact"><span>主导来向</span><b>{html.escape(dir_value)}</b></div>
  </div>
  <p class="cs-event-overview"><b>概述</b>：该连通区由 {event.cells} 个 8 邻域极端格点组成，峰值月均有效波高 {event.peak_swh:.2f} m、区域平均 {event.mean_swh:.2f} m，达到当月 {level} 阈值（{threshold:.2f} m）{html.escape(dir_phrase)}；{edge_phrase}。好望角外海位于西风带，常年受长周期涌浪影响；月均场识别可定位高值区，但不能给出单次风暴的准确日期。</p>
</div>
"""


def _year_insight_html(rows: list[dict], year: int, month: int, level: str) -> str:
    if not rows:
        return ""
    current = next((row for row in rows if row["year"] == year), None)
    top = max(rows, key=lambda row: (row["peak"], row["events"]))
    low = min(rows, key=lambda row: (row["peak"], row["events"]))
    parts: list[str] = []
    if current is not None:
        parts.append(
            f"{year} 年 {month} 月 {level} 峰值 <b>{current['peak']:.2f} m</b>、<b>{current['events']}</b> 个事件"
            f"（超阈 {current['cells']} 格点）"
        )
    parts.append(
        f"同期峰值最高 {top['year']} 年 <b>{top['peak']:.2f} m</b>（{top['events']} 个事件），"
        f"最低 {low['year']} 年 {low['peak']:.2f} m（{low['events']} 个事件）；红色柱为当前年份"
    )
    return "；".join(parts) + "。"


def _worst_summary_html(worst_data: dict) -> str:
    """Top3 上方的三条摘要：全月单时次峰值、Top1 超阈占比、全月时次与阈值。"""
    worst = worst_data["worst"]
    if not worst:
        return ""
    top = worst[0]
    valid_cells = max(int(worst_data["valid_cells"]), 1)
    top_pct = top["cells"] / valid_cells * 100.0
    peak_record = worst_data["peak_record"]
    peak_html = (
        f'<div class="cs-worst-stat"><b>{peak_record["peak"]:.2f}<small>m</small></b>'
        f'<span>全月单时次峰值 · {html.escape(peak_record["time"][5:])}</span></div>'
        if peak_record
        else ""
    )
    return f"""
<div class="cs-worst-summary">
  {peak_html}
  <div class="cs-worst-stat"><b>{top["cells"]}<small>格点</small></b><span>Top1 超阈格点 · 占 {top_pct:.1f}%</span></div>
  <div class="cs-worst-stat"><b>{worst_data["n_time"]}<small>个</small></b><span>全月 6 h 时次 · 阈值 {worst_data["threshold"]:.2f} m</span></div>
</div>
"""


def _worst_html(worst: list[dict], valid_cells: int) -> str:
    rows: list[str] = []
    for rank, item in enumerate(worst, start=1):
        pct = item["cells"] / max(valid_cells, 1) * 100.0
        rows.append(
            f"""
<div class="cs-rank-row">
  <span class="cs-rank-no">{rank}</span>
  <div class="cs-rank-main">
    <div class="cs-rank-head"><b>{html.escape(item['time'])}</b><span>超阈 {item['cells']} / {valid_cells} 格点 · {pct:.1f}%</span></div>
    <div class="cs-rank-bar" role="img" aria-label="超阈格点占海上有效格点 {pct:.1f}%"><i style="width:{max(pct, 2.0):.1f}%"></i></div>
  </div>
  <div class="cs-rank-stat"><b>{item['cells']}</b><span>超阈格点</span></div>
  <div class="cs-rank-stat"><b>{item['peak']:.2f}</b><span>m 峰值</span></div>
</div>"""
        )
    return f'<div class="cs-rank-list">{"".join(rows)}</div>'


# ---------------------------------------------------------------------------
# 选择状态
# ---------------------------------------------------------------------------
def _make_selection(
    year: int,
    month: int,
    level: str,
    extremes: ExtremeField,
    event: ExtremeEvent,
) -> NewsSelection:
    return NewsSelection(
        year=int(year),
        month=int(month),
        level=level,
        threshold=float(extremes.threshold),
        event_count=int(extremes.event_count),
        event=event,
        links=news_links(int(year), int(month)),
    )


def _ensure_period_selection(year: int, month: int, level: str, extremes: ExtremeField) -> None:
    """年月/阈值档变化时重置事件选择（默认第 1 个事件），避免残留旧时期事件。"""
    period = (int(year), int(month), level)
    events = extremes.events
    if st.session_state.get("_extreme_panel_period") == period:
        return
    st.session_state["_extreme_panel_period"] = period
    st.session_state["_extreme_map_sel"] = None
    st.session_state["_extreme_map_nonce"] = int(st.session_state.get("_extreme_map_nonce", 0)) + 1
    if events:
        first = events[0]
        st.session_state["extreme_news_selection"] = _make_selection(year, month, level, extremes, first)
        st.session_state["extreme_event_pill"] = int(first.event_id)
    else:
        st.session_state.pop("extreme_news_selection", None)
        st.session_state.pop("extreme_event_pill", None)


def _current_selection(
    year: int, month: int, level: str, extremes: ExtremeField
) -> NewsSelection | None:
    selection = st.session_state.get("extreme_news_selection")
    event_ids = {int(event.event_id) for event in extremes.events}
    if not isinstance(selection, NewsSelection):
        return None
    if (selection.year, selection.month, selection.level) != (int(year), int(month), level):
        return None
    if int(selection.event.event_id) not in event_ids:
        return None
    return selection


def _selected_event_id(chart_state: object, valid_ids: set[int]) -> int | None:
    """从 Plotly on_select 状态解析被点击的事件编号。

    仅接受携带事件 customdata 的标记（编号徽章 5 项 / 红区格点 6 项）；
    add_field_image 的透明 hover 网格 customdata 只有 1 项（真实波高），会被忽略。
    """
    if chart_state is None:
        return None
    selection = getattr(chart_state, "selection", None)
    if selection is None and isinstance(chart_state, dict):
        selection = chart_state.get("selection")
    if selection is None:
        return None
    points = getattr(selection, "points", None)
    if points is None and isinstance(selection, dict):
        points = selection.get("points")
    if not points:
        return None
    for point in points:
        custom = (
            point.get("customdata")
            if isinstance(point, dict)
            else getattr(point, "customdata", None)
        )
        # Plotly 经 Streamlit 序列化后，numpy 行向量 customdata 会变成 {"0": ..., "1": ...} 字典；
        # 普通列表也可能出现，两种都兼容。
        if isinstance(custom, dict):
            ordered = [custom.get(str(index), custom.get(index)) for index in range(len(custom))]
        elif isinstance(custom, (list, tuple)):
            ordered = list(custom)
        else:
            continue
        if len(ordered) < 5:
            continue  # 透明 hover 网格只有 1 项（真实波高），忽略
        try:
            event_id = int(float(ordered[0]))
        except (TypeError, ValueError):
            continue
        if event_id in valid_ids:
            return event_id
    return None


# ---------------------------------------------------------------------------
# 页面
# ---------------------------------------------------------------------------
def _resolve_filters(years: list[int]) -> tuple[int, int, str]:
    default_year = DEFAULT_YEAR if DEFAULT_YEAR in years else years[-1]
    year = int(st.session_state.get("extreme_year", default_year))
    if year not in years:
        year = default_year
    month = int(st.session_state.get("extreme_month", DEFAULT_MONTH))
    if month < 1 or month > 12:
        month = DEFAULT_MONTH
    level = str(st.session_state.get("extreme_level", DEFAULT_LEVEL))
    if level not in LEVEL_OPTIONS:
        level = DEFAULT_LEVEL
    return year, month, level


def _filter_bar(years: list[int], year: int, month: int, level: str, data: dict | None) -> None:
    with st.container(key="filter_extreme"):
        columns = st.columns([1.0, 1.0, 2.05, 2.15], gap="small", vertical_alignment="bottom")
        with columns[0]:
            st.selectbox(
                "年份",
                years,
                index=years.index(year),
                key="extreme_year",
                help="2016–2025 年 CMEMS WAVERYS 数据；同月年际对比见页面下方。",
            )
        with columns[1]:
            st.selectbox(
                "月份",
                list(range(1, 13)),
                index=month - 1,
                format_func=lambda value: f"{int(value)} 月",
                key="extreme_month",
            )
        with columns[2]:
            st.segmented_control(
                "阈值等级",
                options=list(LEVEL_OPTIONS),
                default=level,
                format_func=lambda value: LEVEL_LABEL[value],
                required=True,
                key="extreme_level",
                help="P95 / P99 为当月月均有效波高场在有效海域上的空间分位；P99 更严格，红区更小。",
            )
        with columns[3]:
            if data is not None:
                direction = data["ext_dir"]
                dir_text = (
                    f"超阈格点主导来向 {direction['top_name']}（{direction['top_count']}/{direction['total']}）"
                    if direction
                    else "超阈格点波向统计不可用"
                )
                aside = (
                    '<div class="cs-filter-aside">'
                    '<span class="cs-filter-aside-kicker">CURRENT SLICE / 当前切片</span>'
                    f'<span class="cs-filter-aside-value">{year}.{month:02d} · {level} = {data["threshold"]:.2f} m</span>'
                    f'<span class="cs-filter-aside-note">月均场空间分位 · 8 邻域连通 · {html.escape(dir_text)}</span>'
                    "</div>"
                )
                st.html(aside)


def _kpi_items(year: int, month: int, level: str, data: dict) -> list[dict]:
    extremes: ExtremeField = data["extremes"]
    events = extremes.events
    cells = int(extremes.mask.sum())
    valid = int(data["valid"])
    event_count = int(extremes.event_count)
    peak_event = max(events, key=lambda event: (event.peak_swh, event.cells)) if events else None
    max_cells = max((event.cells for event in events), default=0)
    return [
        {
            "label": "极端区（8 邻域连通）",
            "value": f"{event_count}",
            "unit": "个",
            "hint": f"最大连通区 {max_cells} 格点 · 按月均峰值排序" if events else "该月未识别到连通极端区",
            "tone": "danger",
            "icon": "crisis_alert",
            "tag": level,
        },
        {
            "label": "超阈格点",
            "value": f"{cells}",
            "unit": "个",
            "hint": f"占海上有效格点 {cells / max(valid, 1) * 100:.1f}% · ≥ 阈值即计入",
            "tone": "accent2",
            "icon": "location_on",
            "tag": f"{level} 红区",
        },
        {
            "label": "判定阈值（月均场空间分位）",
            "value": f"{data['threshold']:.2f}",
            "unit": "m",
            "hint": f"{level} = {QUANTILE_BY_LEVEL[level] * 100:.0f}% 分位 · 固定 0–8 标度",
            "tone": "accent",
            "icon": "speed",
            "tag": level,
        },
        {
            "label": "峰值月均波高",
            "value": f"{peak_event.peak_swh:.2f}" if peak_event else "—",
            "unit": "m" if peak_event else "",
            "hint": (
                f"极端区 {peak_event.event_id} · {peak_event.peak_lon:.2f}°E / {abs(peak_event.peak_lat):.2f}°S"
                if peak_event
                else "—"
            ),
            "tone": "danger",
            "icon": "waves",
            "tag": "PEAK",
        },
    ]


def _headline(year: int, month: int, level: str, data: dict) -> str:
    extremes: ExtremeField = data["extremes"]
    cells = int(extremes.mask.sum())
    direction = data["ext_dir"]
    text = (
        f"{year} 年 {month} 月 · {level} = {data['threshold']:.2f} m："
        f"{cells} 个极端格点汇成 {extremes.event_count} 个极端区"
    )
    if direction:
        text += f"，{direction['top_count']}/{cells} 来自 {direction['top_name']}"
    return text + "。"


def render() -> None:
    """页面入口：极端海况识别。"""
    _inject_css()
    status = cdata.data_status()
    years = [int(value) for value in (status.get("years") or [])]

    if not status.get("available") or not years:
        page_header(
            page_no="02",
            kicker="EXTREME SEA DETECTION · P95 / P99",
            title="极端海况识别",
            subtitle="以月均有效波高场的空间分位阈值圈出极端高值区；当前未检测到 CMEMS WAVERYS 数据包。",
            tags=["P95 / P99 空间分位", "8 邻域连通事件", "红区可点击"],
        )
        with st.container(key="card_extreme_empty"):
            empty_state(
                "海况数据尚未就绪",
                "请确认 app/data/raw 下存在分年 NetCDF 数据文件；接入后本页将自动识别 P95/P99 极端区。",
                icon="cloud_off",
            )
        render_footer(
            note="阈值按当月有效海域空间分位计算，仅用于界面识别演示；逐格点完整时间轴 P95/P99 口径保留在 core.api.month_extreme，本页未启用。"
        )
        return

    year, month, level = _resolve_filters(years)

    data: dict | None = None
    load_error = ""
    try:
        data = _cached_extreme(year, month, level)
    except Exception as exc:  # noqa: BLE001 - 数据缺失时给出可读空态
        load_error = f"{type(exc).__name__}: {exc}"

    if data is None:
        page_header(
            page_no="02",
            kicker="EXTREME SEA DETECTION · P95 / P99",
            title="极端海况识别",
            subtitle=f"{year} 年 {month} 月的月均有效波高场暂不可用，请切换其他年月。",
            tags=["P95 / P99 空间分位", "8 邻域连通事件", "红区可点击"],
        )
        _filter_bar(years, year, month, level, None)
        with st.container(key="card_extreme_empty"):
            empty_state(
                f"{year} 年 {month} 月没有可用的海况数据",
                f"请切换年份或月份后重试；若持续为空，请检查分年数据文件是否完整。诊断：{load_error[:140]}",
                icon="cloud_off",
            )
        render_footer(
            note="阈值按当月有效海域空间分位计算，仅用于界面识别演示；逐格点完整时间轴 P95/P99 口径保留在 core.api.month_extreme，本页未启用。"
        )
        return

    extremes: ExtremeField = data["extremes"]
    events: tuple[ExtremeEvent, ...] = extremes.events
    event_map = {int(event.event_id): event for event in events}
    event_count = int(extremes.event_count)
    cells = int(extremes.mask.sum())
    valid = int(data["valid"])
    threshold = float(extremes.threshold)
    level_note = f"{level} = {threshold:.2f} m（月均场空间分位）"

    page_header(
        page_no="02",
        kicker="EXTREME SEA DETECTION · P95 / P99",
        title="极端海况识别",
        subtitle=_headline(year, month, level, data),
        tags=["P95 / P99 空间分位", "8 邻域连通事件", "红区可点击"],
    )

    _filter_bar(years, year, month, level, data)
    kpi_row(_kpi_items(year, month, level, data))

    _ensure_period_selection(year, month, level, extremes)
    selection = _current_selection(year, month, level, extremes)
    if selection is None and events:
        # 兜底：任何状态不一致（旧事件、旧年月）都回退到第 1 个事件，事件台绝不收到 None
        selection = _make_selection(year, month, level, extremes, events[0])
        st.session_state["extreme_news_selection"] = selection
    selected_id = int(selection.event.event_id) if selection is not None else None
    nonce = int(st.session_state.get("_extreme_map_nonce", 0))

    with st.container(key="extreme_main"):
        left, right = st.columns([1.38, 1], gap="medium")

        # ---------- 左：极端高值区地图 ----------
        with left:
            with st.container(key="card_extreme_map"):
                card_head(
                    "极端高值区分布",
                    f"{year} 年 {month} 月 · 月均有效波高 0–8 m + 红区（≥ {level} 阈值 {threshold:.2f} m，{cells} 格点）· 8 邻域连通事件 {event_count} 个",
                    eyebrow="EXTREME FIELD / 0–8 + RED MASK",
                    meta=f"{event_count} 个事件 · 0–8 m",
                    icon="crisis_alert",
                )
                figure = _cached_extreme_figure(year, month, level, selected_id)
                chart_state = render_plotly(
                    figure,
                    key=f"extreme_wave_chart_{year}_{month}_{level}_{nonce}",
                    alt=(
                        f"{year} 年 {month} 月研究区月均有效波高场（0–8 m 标准色标），红色为 ≥ {level} 阈值 "
                        f"{threshold:.2f} m 的 {cells} 个极端格点，白底红圈编号为 {event_count} 个 8 邻域连通极端区；"
                        f"当前选中极端区 {selected_id if selected_id is not None else '—'}。"
                    ),
                    config=MAP_CONFIG,
                    on_select="rerun",
                    selection_mode=("points",),
                )

                # 地图点击解析：仅处理事件标记/红区格点；忽略透明 hover 网格
                clicked_id = _selected_event_id(chart_state, set(event_map))
                stored_map_sel = st.session_state.get("_extreme_map_sel")
                if clicked_id is None:
                    if stored_map_sel is not None:
                        st.session_state["_extreme_map_sel"] = None
                elif clicked_id != stored_map_sel:
                    st.session_state["_extreme_map_sel"] = clicked_id
                    if clicked_id != selected_id:
                        picked = event_map[clicked_id]
                        st.session_state["extreme_news_selection"] = _make_selection(
                            year, month, level, extremes, picked
                        )
                        st.session_state["extreme_event_pill"] = int(clicked_id)
                        st.rerun()

                scale_html = _extreme_scale_html(threshold, level)
                st.html(
                    f"""
<div class="cs-map-foot">
  {scale_html}
  <div class="cs-map-foot-row">
    <span class="cs-map-caption">红区 = 月均有效波高 ≥ {level} 阈值（{threshold:.2f} m）· {event_count} 个 8 邻域连通事件 · {cells} 个超阈格点；图幅外扩约 0.7° 以完整显示南缘红区与编号；点击红区、编号或右侧列表切换事件；滚轮缩放、拖动平移。</span>
    <span class="cs-chip-row"><span class="cs-chip cs-chip--danger"><i></i>红区 ≥ 阈值</span><span class="cs-chip"><i></i>编号 = 连通事件</span></span>
  </div>
</div>
"""
                )

        # ---------- 右：事件新闻台 + 极端波向—波高玫瑰 ----------
        with right:
            with st.container(key="card_event_desk"):
                meta = (
                    f"{selection.event.event_id} / {event_count}"
                    if selection is not None
                    else f"0 / {event_count}"
                )
                card_head(
                    "事件新闻台",
                    f"{year} 年 {month} 月 · {level} · 点击红区 / 编号 / 列表切换事件",
                    eyebrow="EVENT DESK / EXTREME EVENT BRIEF",
                    meta=meta,
                    icon="newspaper",
                )
                if events:
                    # 从新闻页返回时（或任何状态缺失时）先恢复 pills 选中态；必须在 pills 实例化前写入
                    if selected_id is not None and "extreme_event_pill" not in st.session_state:
                        st.session_state["extreme_event_pill"] = int(selected_id)
                    picked_pill = st.pills(
                        "极端区列表",
                        options=[int(event.event_id) for event in events],
                        format_func=lambda value: f"极端区 {int(value)} · {event_map[int(value)].cells} 格点",
                        key="extreme_event_pill",
                        required=True,
                        width="stretch",
                        label_visibility="collapsed",
                    )
                    # 列表切换：以 picked_pill 为当前选择来源；st.pills 已实例化，
                    # 不能再回写 extreme_event_pill（否则 StreamlitWidgetAlreadyInstantiatedError）。
                    if picked_pill is not None and int(picked_pill) in event_map:
                        if selection is None or int(selection.event.event_id) != int(picked_pill):
                            st.session_state["extreme_news_selection"] = _make_selection(
                                year, month, level, extremes, event_map[int(picked_pill)]
                            )
                            st.session_state["_extreme_map_sel"] = None
                            st.session_state["_extreme_map_nonce"] = int(
                                st.session_state.get("_extreme_map_nonce", 0)
                            ) + 1
                            st.rerun()
                    if selection is None:
                        selection = _make_selection(year, month, level, extremes, events[0])
                        st.session_state["extreme_news_selection"] = selection

                    st.html(_event_brief_html(year, month, level, selection, events, data["ext_dir"]))
                    if st.button(
                        "打开事件新闻页",
                        key="extreme_open_news",
                        type="primary",
                        icon=":material/newspaper:",
                        width="stretch",
                        help="打开独立事件新闻子页：事件简报、外部检索链接与数据来源。",
                    ):
                        st.session_state["extreme_news_selection"] = selection
                        st.session_state["_page_override"] = "news"
                        st.rerun()
                    st.html(
                        '<div class="cs-event-cta-note"><span class="ms" aria-hidden="true">info</span>'
                        "<span>事件已保存；新闻页提供按年月生成的外部检索链接与数据来源，不伪造报道。阈值按当月月均场空间分位，仅用于识别演示。</span></div>"
                    )
                else:
                    empty_state(
                        "该月未识别到连通极端区",
                        "可切换年份、月份或阈值等级（P95 / P99）后重试。",
                        icon="crisis_alert",
                    )

            with st.container(key="card_extreme_rose"):
                card_head(
                    "极端波向—波高玫瑰",
                    "仅统计超阈格点 · 16 方位 · 色带对应 0–8 m 标准色",
                    eyebrow="EXTREME ROSE / MASKED GRID",
                    meta=f"{cells} 超阈格点",
                    icon="explore",
                )
                if extremes.mask.any() and data["mwd"] is not None:
                    mwd = data["mwd"]
                    rose = _thin_rose_ticks(
                        wave_rose_figure(
                            data["values"][extremes.mask],
                            mwd[extremes.mask],
                            height=200,
                            show_legend=False,
                        ),
                        data["values"][extremes.mask],
                        mwd[extremes.mask],
                    )
                    ext_dir = data["ext_dir"]
                    render_plotly(
                        rose,
                        key="extreme_rose_chart",
                        alt=(
                            f"{year} 年 {month} 月仅超阈格点的波向—波高玫瑰，共 {cells} 个极端格点"
                            + (
                                f"，主导来向 {ext_dir['top_name']}（{ext_dir['top_count']}/{ext_dir['total']}）。"
                                if ext_dir
                                else "。"
                            )
                        ),
                        config=PLOT_CONFIG,
                    )
                    ext_mean = data["ext_mean"]
                    dir_stat = (
                        f'<div class="cs-inline-stat"><b>{ext_dir["top_name"]}</b><span>主导来向 · 占 {ext_dir["top_pct"]:.1f}% 极端格点</span></div>'
                        if ext_dir
                        else ""
                    )
                    st.html(
                        f"""
<div class="cs-rose-foot">
  {wave_rose_legend_html()}
  <div class="cs-inline-stats">
    <div class="cs-inline-stat"><b>{cells}<small>格点</small></b><span>超阈极端格点（mask）</span></div>
    <div class="cs-inline-stat"><b>{ext_mean:.2f}<small>m</small></b><span>极端格点平均波高</span></div>
    {dir_stat}
  </div>
  <div class="cs-rose-note"><span class="ms" aria-hidden="true">info</span><span>径向 = 该来向极端格点占比；色带 = 波高 0–8 m；仅统计超阈格点，不改变地图识别口径。</span></div>
</div>
"""
                    )
                else:
                    empty_state(
                        "暂无极端格点波向数据",
                        "该月未识别到超阈格点，或波向数据不可用；玫瑰图将在有数据时自动显示。",
                        icon="explore",
                    )

    # ---------- 下方：同月年际对比 + 月内最恶劣时次 Top 3 ----------
    with st.container(key="extreme_row2"):
        compare_col, worst_col = st.columns([1.12, 1], gap="medium")

        with compare_col:
            with st.container(key="card_year_compare"):
                card_head(
                    "同月年际对比（2016–2025）",
                    f"{month} 月 · {level} 口径 · 柱 = 峰值月均波高，线 = 8 邻域连通事件数",
                    eyebrow="INTERANNUAL / SAME MONTH",
                    meta=f"当前 {year} 年",
                    icon="schedule",
                )
                try:
                    year_rows = _cached_year_comparison(month, level)
                except Exception as exc:  # noqa: BLE001
                    st.html(
                        f'<div class="cs-card-foot-note">年际对比数据暂不可用：{html.escape(str(exc)[:120])}</div>'
                    )
                    year_rows = []
                if year_rows:
                    render_plotly(
                        _cached_year_figure(month, level, year),
                        key=f"extreme_year_compare_{month}_{level}_{year}",
                        alt=(
                            f"2016–2025 年 {month} 月 {level} 口径的峰值月均波高柱状图与连通事件数折线，"
                            f"当前 {year} 年以红色柱标出。"
                        ),
                        config=PLOT_CONFIG,
                    )
                    st.html(
                        f'<div class="cs-card-foot"><span class="cs-card-foot-note">{_year_insight_html(year_rows, year, month, level)}'
                        f' 阈值按各年同月月均场空间分位（{level}）计算；柱 = 峰值月均波高，线 = 事件数。</span></div>'
                    )
                else:
                    st.html(
                        '<div class="cs-card-foot-note">该月份没有可用的历史对比数据；请切换月份或阈值等级。</div>'
                    )

        with worst_col:
            with st.container(key="card_worst_times"):
                worst_data: dict | None = None
                worst_error = ""
                try:
                    worst_data = _cached_worst_times(year, month, level)
                except Exception as exc:  # noqa: BLE001
                    worst_error = f"{type(exc).__name__}: {exc}"
                card_head(
                    "月内最恶劣时次 Top 3",
                    (
                        f"逐 6 h 统计超阈格点数 · 阈值 {worst_data['threshold']:.2f} m（月均场 {level}）· 全月 {worst_data['n_time']} 个时次"
                        if worst_data
                        else f"逐 6 h 统计超阈格点数 · {level} 口径"
                    ),
                    eyebrow="WORST TIMESTEPS / 6 H",
                    meta=f"全月 {worst_data['n_time']} 时次" if worst_data else "逐 6 h",
                    icon="warning",
                )
                if worst_data is None:
                    st.html(
                        f'<div class="cs-card-foot-note">逐时次数据暂不可用：{html.escape(worst_error[:120])}</div>'
                    )
                elif worst_data["worst"]:
                    st.html(_worst_summary_html(worst_data))
                    st.html(_worst_html(worst_data["worst"], worst_data["valid_cells"]))
                    st.html(
                        f'<div class="cs-card-foot"><span class="cs-card-foot-note">'
                        f"按超阈格点数排序（同格点数按峰值）；阈值 {worst_data['threshold']:.2f} m 取当月月均场 {level} 空间分位并外推到逐时次；"
                        "仅用于排序演示，不替代逐格点完整时间轴口径。</span></div>"
                    )
                else:
                    st.html(
                        '<div class="cs-card-foot-note">该月没有可用的逐时次数据。</div>'
                    )

    render_footer(
        note="阈值按当月有效海域空间分位计算，仅用于界面识别演示；逐格点完整时间轴 P95/P99 口径保留在 core.api.month_extreme，本页未启用。"
    )
    if st.session_state.pop("_scroll_top_once", False):
        _emit_scroll_top()
