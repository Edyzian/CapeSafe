# -*- coding: utf-8 -*-
"""页面①：海况监测——月平均海况场、波向—波高玫瑰与月内有效波高过程。

数据来自 :func:`core.data.load_field` 与 :func:`core.data.month_slice`（A 组数据包），
底图为项目自带离线 Natural Earth 轮廓（:mod:`ui.mapbase`）。

设计约定
--------
* 固定 0–8 标准色标（:mod:`ui.palette`）：有效波高直接映射 0–8 m；平均周期显示为
  “周期指数（0–8，8 ≙ 20 s）”，悬停与 KPI 仍给真实秒值；波向以有效波高 0–8 m
  为底图并叠加传播方向箭头；不出现 0–20 / 0–360 色标。
* 左侧满宽海图卡 + 右侧波向—波高玫瑰与本月速读；下方全宽月内逐 6 h 过程。
* 月均场仅用于海况展示与相对比较，不用于 P95/P99 逐时次阈值计算。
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
    colorbar_legend,
    empty_state,
    inject_page_css,
    kpi_row,
    page_header,
    render_footer,
    render_plotly,
)
from ui.mapbase import add_field_image, coastline_trace, style_map_figure
from ui.palette import HS_BINS, VALUE_MAX
from ui.theme import get_theme, theme_keyed

DEFAULT_YEAR, DEFAULT_MONTH = 2025, 7
DEFAULT_VAR = "swh"
VAR_OPTIONS: tuple[str, ...] = ("swh", "mwp", "mwd")
VAR_SHORT: dict[str, str] = {"swh": "有效波高 Hs", "mwp": "平均周期 Tm02", "mwd": "波向"}
VAR_LABEL: dict[str, str] = {"swh": "有效波高", "mwp": "平均周期", "mwd": "波向"}
VAR_UNIT: dict[str, str] = {"swh": "m", "mwp": "s", "mwd": "°"}
VAR_ICON: dict[str, str] = {"swh": "waves", "mwp": "schedule", "mwd": "explore"}

MAP_HEIGHT = 600
MAP_MARGIN = {"l": 36, "r": 10, "t": 10, "b": 26}

DIRECTION_NAMES: tuple[str, ...] = (
    "N", "NNE", "NE", "ENE", "E", "ESE", "SE", "SSE",
    "S", "SSW", "SW", "WSW", "W", "WNW", "NW", "NNW",
)

_CSS_PATH = Path(__file__).resolve().parent / "_page12.css"


def _inject_css() -> None:
    try:
        inject_page_css(_CSS_PATH.read_text(encoding="utf-8"))
    except OSError:
        pass


# ---------------------------------------------------------------------------
# 数据读取（缓存）
# ---------------------------------------------------------------------------
def _direction_stats(swh: np.ndarray, mwd: np.ndarray) -> dict:
    """16 方位统计：格点占比、主来向、相邻两方位合并占比、圆平均来向。"""
    valid = np.isfinite(swh) & np.isfinite(mwd)
    total = int(valid.sum())
    counts = np.zeros(16, dtype=float)
    hs_by_dir = np.full(16, np.nan, dtype=float)
    mean_angle = float("nan")
    if total:
        directions = np.mod(mwd[valid] + 11.25, 360.0)
        bins = np.floor(directions / 22.5).astype(int) % 16
        counts = np.bincount(bins, minlength=16).astype(float)
        hs_valid = np.asarray(swh[valid], dtype=float)
        for index in range(16):
            mask = bins == index
            if mask.any():
                hs_by_dir[index] = float(np.nanmean(hs_valid[mask]))
        # 圆平均：对原始来向角度做 sin/cos 合成（不是对 16 方位中点加权）
        radians = np.deg2rad(mwd[valid])
        mean_angle = float(
            np.rad2deg(
                np.arctan2(float(np.mean(np.sin(radians))), float(np.mean(np.cos(radians))))
            )
            % 360.0
        )
    pct = counts / total * 100.0 if total else counts
    # 相邻两方位合并占比最大的一对（如 SW + WSW）
    pair_sums = counts + np.roll(counts, -1)
    pair_i = int(np.argmax(pair_sums)) if total else 0
    pair_j = (pair_i + 1) % 16
    top_i = int(np.argmax(counts)) if total else 0
    return {
        "total": total,
        "counts": [float(v) for v in counts],
        "pct": [float(v) for v in pct],
        "hs_by_dir": [float(v) for v in hs_by_dir],
        "pair_label": f"{DIRECTION_NAMES[pair_i]}–{DIRECTION_NAMES[pair_j]}",
        "pair_pct": float(pct[pair_i] + pct[pair_j]),
        "pair_hs": float(np.nanmean([hs_by_dir[pair_i], hs_by_dir[pair_j]])),
        "top_name": DIRECTION_NAMES[top_i],
        "top_pct": float(pct[top_i]),
        "top_hs": float(hs_by_dir[top_i]) if np.isfinite(hs_by_dir[top_i]) else float("nan"),
        "mean_angle": mean_angle,
    }


def _bin_distribution(swh: np.ndarray) -> list[dict]:
    """0–8 m 标准分箱的格点占比（用于“本月速读”迷你分布条）。"""
    values = swh[np.isfinite(swh)]
    total = max(int(values.size), 1)
    rows: list[dict] = []
    for low, high, color in HS_BINS:
        if high >= 16.0:
            selected = values >= low
            label = f"≥{low:.0f} m"
        else:
            selected = (values >= low) & (values < high)
            label = f"{low:.0f}–{high:.0f} m"
        rows.append(
            {
                "label": label,
                "pct": float(selected.sum() / total * 100.0),
                "count": int(selected.sum()),
                "color": color,
            }
        )
    return rows


@st.cache_data(show_spinner=False, max_entries=16)
def _load_month(year: int, month: int) -> dict:
    """一次读取 swh / mwp / mwd 三个月均场，并算好玫瑰与速读所需的真实统计。"""
    lat, lon, swh = cdata.load_field(year, month, var="swh")
    _, _, mwp = cdata.load_field(year, month, var="mwp")
    _, _, mwd = cdata.load_field(year, month, var="mwd")
    lat = np.asarray(lat, dtype=float)
    lon = np.asarray(lon, dtype=float)
    swh = np.asarray(swh, dtype=float)
    mwp = np.asarray(mwp, dtype=float)
    mwd = np.asarray(mwd, dtype=float)

    valid = np.isfinite(swh)
    valid_count = int(valid.sum())
    peak_row, peak_col = np.unravel_index(int(np.nanargmax(swh)), swh.shape)

    high_mask = np.isfinite(swh) & (swh >= 4.5)
    high_count = int(high_mask.sum())
    high_rows, _ = np.where(high_mask)
    high_south_share = (
        float(np.mean(lat[high_rows] <= -41.0) * 100.0) if high_count else float("nan")
    )

    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        direction = _direction_stats(swh, mwd)

    return {
        "year": int(year),
        "month": int(month),
        "lat": lat,
        "lon": lon,
        "swh": swh,
        "mwp": mwp,
        "mwd": mwd,
        "valid": valid_count,
        "total": int(valid.size),
        "mean_swh": float(np.nanmean(swh)),
        "max_swh": float(np.nanmax(swh)),
        "min_swh": float(np.nanmin(swh)),
        "mean_mwp": float(np.nanmean(mwp)),
        "max_mwp": float(np.nanmax(mwp)),
        "min_mwp": float(np.nanmin(mwp)),
        "peak_lon": float(lon[peak_col]),
        "peak_lat": float(lat[peak_row]),
        "high_count": high_count,
        "high_south_share": high_south_share,
        "direction": direction,
        "dist": _bin_distribution(swh),
    }


@st.cache_data(show_spinner=False, max_entries=16)
def _load_timeline(year: int, month: int) -> dict:
    """逐 6 h 有效波高过程：全海域平均与单时次最大（忽略 NaN）。"""
    values, times = cdata.month_slice(year, month, var="swh")
    values = np.asarray(values, dtype=float)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        mean_series = np.nanmean(values, axis=(1, 2))
        max_series = np.nanmax(values, axis=(1, 2))
    mean_series = np.asarray(mean_series, dtype=float)
    max_series = np.asarray(max_series, dtype=float)
    mean_peak_index = int(np.nanargmax(mean_series))
    max_peak_index = int(np.nanargmax(max_series))

    def _stamp(value) -> str:
        return str(value)[:16].replace("T", " ")

    return {
        "times": times,
        "mean": mean_series,
        "max": max_series,
        "n_time": int(times.size),
        "time_start": _stamp(times[0]) if times.size else "",
        "time_end": _stamp(times[-1]) if times.size else "",
        "max_mean": float(mean_series[mean_peak_index]),
        "max_mean_time": _stamp(times[mean_peak_index]) if times.size else "",
        "peak_max": float(max_series[max_peak_index]),
        "peak_max_time": _stamp(times[max_peak_index]) if times.size else "",
    }


# ---------------------------------------------------------------------------
# 地图
# ---------------------------------------------------------------------------
def _add_map_labels(figure: go.Figure, theme: dict) -> None:
    """研究区地理注记（与总览海图同一套语言，不遮挡数据）。"""
    ink = theme["map"]["ink"]
    hover_bg = theme["map"]["hover_bg"]
    hover_fg = theme["map"]["hover_fg"]
    for x, y, text, opacity in (
        (16.3, -40.9, "南 大 西 洋", 0.60),
        (23.0, -40.9, "印 度 洋", 0.60),
        (21.4, -31.1, "南 非", 0.55),
    ):
        figure.add_annotation(
            x=x,
            y=y,
            text=text,
            showarrow=False,
            font={"size": 9, "color": ink, "family": theme["fonts"]["sans"]},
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


def _wave_arrows(
    lon: np.ndarray,
    lat: np.ndarray,
    mwd: np.ndarray,
    hs: np.ndarray,
    step: int = 5,
) -> list:
    """波向矢量箭头：指向传播方向（来向 + 180°），长度随有效波高加权。

    箭头用主题航线色（深色/琥珀/朱红）并加一圈对比描边，叠在 0–8 波高底图上仍然清晰；
    悬停给出真实来向、传播方向与局地波高。不另设 colorbar。
    """
    theme = get_theme()
    ink = theme["route"]["line"]
    casing = theme["route"]["casing"]

    finite = hs[np.isfinite(hs)]
    if finite.size:
        hs_lo, hs_hi = float(np.nanmin(finite)), float(np.nanmax(finite))
    else:
        hs_lo, hs_hi = 0.0, 8.0
    span = max(hs_hi - hs_lo, 1e-6)

    tails_x: list = []
    tails_y: list = []
    tails_cd: list = []
    heads_x: list = []
    heads_y: list = []
    heads_cd: list = []
    rows, cols = mwd.shape
    for j in range(0, rows, step):
        for i in range(0, cols, step):
            direction = float(mwd[j, i])
            if not np.isfinite(direction):
                continue
            wave = float(hs[j, i])
            ratio = 0.5 if not np.isfinite(wave) else min(max((wave - hs_lo) / span, 0.0), 1.0)
            travel = (direction + 180.0) % 360.0
            angle = np.deg2rad(travel)
            ux, uy = float(np.sin(angle)), float(np.cos(angle))
            x0, y0 = float(lon[i]), float(lat[j])
            length = 0.46 + 0.34 * ratio
            head_len = length * 0.34
            head_half = length * 0.17
            tip_x, tip_y = x0 + ux * length, y0 + uy * length
            base_x, base_y = tip_x - ux * head_len, tip_y - uy * head_len
            perp_x, perp_y = -uy, ux
            record = (direction, travel, wave)
            tails_x.extend([x0, base_x, None])
            tails_y.extend([y0, base_y, None])
            tails_cd.extend([record, record, None])
            heads_x.extend(
                [tip_x, base_x + perp_x * head_half, base_x - perp_x * head_half, tip_x, None]
            )
            heads_y.extend(
                [tip_y, base_y + perp_y * head_half, base_y - perp_y * head_half, tip_y, None]
            )
            heads_cd.extend([record, record, record, record, None])

    hover = (
        "来向 %{customdata[0]:.0f}°（0°=北、顺时针）<br>"
        "传播方向 %{customdata[1]:.0f}°<br>"
        "局地有效波高 %{customdata[2]:.2f} m<extra></extra>"
    )
    traces: list = []
    if not tails_x:
        return traces
    # 对比描边（先画，略宽）
    traces.append(
        go.Scatter(
            x=tails_x, y=tails_y, mode="lines",
            line={"color": casing, "width": 3.8},
            hoverinfo="skip", showlegend=False,
        )
    )
    traces.append(
        go.Scatter(
            x=heads_x, y=heads_y, mode="lines", fill="toself", fillcolor=casing,
            line={"color": casing, "width": 2.6},
            hoverinfo="skip", showlegend=False,
        )
    )
    # 主体箭头
    traces.append(
        go.Scatter(
            x=tails_x, y=tails_y, mode="lines",
            line={"color": ink, "width": 1.5},
            customdata=tails_cd, hovertemplate=hover,
            name="波向箭头", showlegend=False,
        )
    )
    traces.append(
        go.Scatter(
            x=heads_x, y=heads_y, mode="lines", fill="toself", fillcolor=ink,
            line={"color": ink, "width": 0.8},
            customdata=heads_cd, hovertemplate=hover,
            name="波向箭头", showlegend=False,
        )
    )
    return traces


def _thin_rose_ticks(figure: go.Figure, swh: np.ndarray, mwd: np.ndarray) -> go.Figure:
    """把玫瑰径向刻度收敛为 4 档，避免 40° 射线上刻度文字拥挤（不改径向取值口径）。"""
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
@st.cache_data(show_spinner=False, max_entries=24)
def _cached_map_figure(theme_key: str, year: int, month: int, var: str) -> go.Figure:
    """缓存整张海况图（含 0.02° 插值、PNG 编码与箭头）。"""
    data = _load_month(year, month)
    theme = get_theme()
    lat, lon = data["lat"], data["lon"]
    figure = go.Figure()

    if var == "mwp":
        # 周期指数 0–8（8 ≙ 20 s）；悬停给真实秒值
        mwp = data["mwp"]
        scaled = np.clip(mwp / 20.0 * VALUE_MAX, 0.0, VALUE_MAX)
        add_field_image(
            figure,
            lat,
            lon,
            scaled,
            colorscale="standard",
            vmin=0.0,
            vmax=VALUE_MAX,
            step=4,
            show_colorbar=False,
            hover_grid=True,
            hover_field=mwp,
            hovertemplate=(
                "经度 %{x:.2f}°E<br>纬度 %{y:.2f}°<br>"
                "平均周期 Tm02 %{customdata[0]:.2f} s<br>"
                "周期指数 %{z:.2f} / 8（8 ≙ 20 s）<extra></extra>"
            ),
            name="平均周期",
        )
        figure.add_trace(coastline_trace(width=0.85))
        _add_map_labels(figure, theme)
    elif var == "mwd":
        # 底图 = 有效波高 0–8 m；叠传播方向箭头
        add_field_image(
            figure,
            lat,
            lon,
            data["swh"],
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
        figure.add_trace(coastline_trace(width=0.85))
        for trace in _wave_arrows(lon, lat, data["mwd"], data["swh"], step=5):
            figure.add_trace(trace)
        _add_map_labels(figure, theme)
    else:
        add_field_image(
            figure,
            lat,
            lon,
            data["swh"],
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
        figure.add_trace(coastline_trace(width=0.85))
        _add_map_labels(figure, theme)

    style_map_figure(
        figure,
        height=MAP_HEIGHT,
        show_ticks=True,
        show_grid=False,
        margin=MAP_MARGIN,
        dragmode="pan",
    )
    return figure


@theme_keyed
@st.cache_data(show_spinner=False, max_entries=16)
def _cached_timeline_figure(theme_key: str, year: int, month: int) -> go.Figure:
    """月内逐 6 h 有效波高过程：全海域平均 + 单时次最大。"""
    timeline = _load_timeline(year, month)
    data = _load_month(year, month)
    theme = get_theme()
    chart = theme["chart"]
    colors = theme["colors"]
    times = timeline["times"]
    mean_series = timeline["mean"]
    max_series = timeline["max"]

    figure = go.Figure()
    figure.add_trace(
        go.Scatter(
            x=times,
            y=max_series,
            mode="lines",
            line={"color": chart["palette"][1], "width": 1.8},
            name="单时次最大（全海域）",
            hovertemplate="单时次最大 %{y:.2f} m<extra></extra>",
        )
    )
    figure.add_trace(
        go.Scatter(
            x=times,
            y=mean_series,
            mode="lines",
            line={"color": chart["palette"][0], "width": 2.2},
            fill="tozeroy",
            fillcolor=f"{chart['palette'][0]}1F",
            name="全海域平均",
            hovertemplate="全海域平均 %{y:.2f} m<extra></extra>",
        )
    )

    # 月均线
    figure.add_hline(
        y=data["mean_swh"],
        line={"color": colors["line_strong"], "width": 1.0, "dash": "dot"},
        annotation_text=f"月均 {data['mean_swh']:.2f} m",
        annotation_position="top left",
        annotation_font={"size": 9, "color": colors["muted"]},
    )

    # 单时次峰值标注（x 用 ISO 字符串，避免 numpy.datetime64 在 annotation 中变成 ns 数值导致 NaN）
    peak_index = int(np.nanargmax(max_series))
    peak_x = str(times[peak_index])[:19]
    peak_y = float(max_series[peak_index])
    # 峰值点直接用 markers+text 标注：date 轴上的箭头 annotation 会被 Plotly 算成 NaN，
    # 因此不使用 showarrow 注释（marker 文本始终稳定渲染）。
    figure.add_trace(
        go.Scatter(
            x=[peak_x],
            y=[peak_y],
            mode="markers+text",
            marker={
                "size": 7.5,
                "color": chart["palette"][1],
                "line": {"color": colors["card"], "width": 1.6},
            },
            text=[f"峰值 {peak_y:.2f} m · {timeline['peak_max_time'][5:]}"],
            textposition="top center",
            textfont={"size": 9.5, "color": colors["ink"], "family": theme["fonts"]["sans"]},
            cliponaxis=False,
            hovertemplate=(
                f"单时次峰值 {peak_y:.2f} m<br>{timeline['peak_max_time']}<extra></extra>"
            ),
            showlegend=False,
        )
    )

    apply_plotly_theme(figure, compact=True)
    y_top = 11.0 if timeline["peak_max"] <= 10.0 else float(np.ceil(timeline["peak_max"] * 1.12))
    figure.update_layout(
        height=286,
        margin={"l": 40, "r": 16, "t": 34, "b": 30},
        hovermode="x unified",
        legend={
            "orientation": "h",
            "yanchor": "bottom",
            "y": 1.02,
            "xanchor": "right",
            "x": 1.0,
            "font": {"size": 10, "color": colors["muted"]},
            "bgcolor": "rgba(0,0,0,0)",
        },
        showlegend=True,
    )
    figure.update_xaxes(
        title={"text": f"日期（{year} 年 {month} 月）", "font": {"size": 9.5, "color": colors["muted"]}},
        tickformat="%m-%d",
        nticks=8,
        range=[str(times[0])[:19], str(times[-1])[:19]] if times.size else None,
        showgrid=False,
    )
    figure.update_yaxes(
        title={"text": "有效波高 Hs (m)", "font": {"size": 9.5, "color": colors["muted"]}},
        range=[0, y_top],
        tickvals=[0, 2, 4, 6, 8, 10] if y_top <= 11.0 else None,
        nticks=6,
    )
    return figure


# ---------------------------------------------------------------------------
# 页面
# ---------------------------------------------------------------------------
def _resolve_filters(years: list[int]) -> tuple[int, int, str]:
    default_year = DEFAULT_YEAR if DEFAULT_YEAR in years else years[-1]
    year = int(st.session_state.get("map_year", default_year))
    if year not in years:
        year = default_year
    month = int(st.session_state.get("map_month", DEFAULT_MONTH))
    if month < 1 or month > 12:
        month = DEFAULT_MONTH
    var = str(st.session_state.get("map_var", DEFAULT_VAR))
    if var not in VAR_OPTIONS:
        var = DEFAULT_VAR
    return year, month, var


def _filter_bar(years: list[int], year: int, month: int, var: str, data: dict | None, n_time: int) -> None:
    with st.container(key="filter_map"):
        columns = st.columns([1.0, 1.0, 2.35, 1.85], gap="small", vertical_alignment="bottom")
        with columns[0]:
            st.selectbox(
                "年份",
                years,
                index=years.index(year),
                key="map_year",
                help="2016–2025 年 CMEMS WAVERYS 再分析数据。",
            )
        with columns[1]:
            st.selectbox(
                "月份",
                list(range(1, 13)),
                index=month - 1,
                format_func=lambda value: f"{int(value)} 月",
                key="map_month",
            )
        with columns[2]:
            st.segmented_control(
                "变量",
                options=list(VAR_OPTIONS),
                default=var,
                format_func=lambda value: VAR_SHORT[value],
                required=True,
                key="map_var",
                help="有效波高用于海况总体判断；平均周期以周期指数映射 0–8（8 ≙ 20 s）；波向以有效波高为底图叠加箭头。",
            )
        with columns[3]:
            if data is not None:
                aside = (
                    '<div class="cs-filter-aside">'
                    '<span class="cs-filter-aside-kicker">CURRENT SLICE / 当前切片</span>'
                    f'<span class="cs-filter-aside-value">{year}.{month:02d} · {html.escape(VAR_SHORT[var])}</span>'
                    f'<span class="cs-filter-aside-note">月平均场 · {data["valid"]}/{data["total"]} 海上格点 · {n_time} 个 6 h 时次</span>'
                    "</div>"
                )
                st.html(aside)


def _kpi_items(year: int, month: int, var: str, data: dict, timeline: dict) -> list[dict]:
    direction = data["direction"]
    n_time = timeline["n_time"]
    time_hint = f"6 h 间隔 · {str(timeline['time_start'])[5:]} → {str(timeline['time_end'])[5:]}"
    grid_hint = f"占 0.2° 网格 {data['valid'] / max(data['total'], 1) * 100:.1f}% · 有效海域"
    if var == "mwp":
        index_mean = data["mean_mwp"] / 20.0 * VALUE_MAX
        index_max = data["max_mwp"] / 20.0 * VALUE_MAX
        return [
            {
                "label": "月均平均周期 Tm02", "value": f"{data['mean_mwp']:.2f}", "unit": "s",
                "hint": f"周期指数 {index_mean:.2f} / 8（8 ≙ 20 s）", "tone": "accent", "icon": "schedule", "tag": "0–8 指数",
            },
            {
                "label": "月均场周期峰值", "value": f"{data['max_mwp']:.2f}", "unit": "s",
                "hint": f"周期指数 {index_max:.2f} / 8 · 位于 {data['peak_lon']:.1f}°E / {abs(data['peak_lat']):.1f}°S",
                "tone": "accent2", "icon": "speed", "tag": "PEAK",
            },
            {
                "label": "海上有效格点", "value": f"{data['valid']}", "unit": f"/ {data['total']}",
                "hint": grid_hint, "tone": "ink", "icon": "location_on", "tag": "GRID",
            },
            {
                "label": "月内时次", "value": f"{n_time}", "unit": "个",
                "hint": time_hint, "tone": "ink", "icon": "schedule", "tag": "6 h",
            },
        ]
    if var == "mwd":
        mean_angle = direction["mean_angle"]
        return [
            {
                "label": "圆平均来向", "value": f"{mean_angle:.1f}", "unit": "°",
                "hint": "0°=北、顺时针；来向（圆平均，非算术平均）", "tone": "accent", "icon": "explore", "tag": "CIRCULAR",
            },
            {
                "label": "主导来向", "value": direction["pair_label"], "unit": f"{direction['pair_pct']:.1f}%",
                "hint": f"相邻两方位合计 · 单方位 {direction['top_name']} {direction['top_pct']:.1f}%",
                "tone": "accent2", "icon": "sailing", "tag": "16 方位",
            },
            {
                "label": "海上有效格点", "value": f"{data['valid']}", "unit": f"/ {data['total']}",
                "hint": grid_hint, "tone": "ink", "icon": "location_on", "tag": "GRID",
            },
            {
                "label": "月内时次", "value": f"{n_time}", "unit": "个",
                "hint": time_hint, "tone": "ink", "icon": "schedule", "tag": "6 h",
            },
        ]
    return [
        {
            "label": "月均有效波高 Hs", "value": f"{data['mean_swh']:.2f}", "unit": "m",
            "hint": f"固定 0–8 色标 · 标度 {data['mean_swh']:.2f}", "tone": "accent", "icon": "waves", "tag": "0–8 标度",
        },
        {
            "label": "月均场峰值", "value": f"{data['max_swh']:.2f}", "unit": "m",
            "hint": f"位于 {data['peak_lon']:.1f}°E / {abs(data['peak_lat']):.1f}°S（图幅南缘）",
            "tone": "accent2", "icon": "speed", "tag": "PEAK",
        },
        {
            "label": "海上有效格点", "value": f"{data['valid']}", "unit": f"/ {data['total']}",
            "hint": grid_hint, "tone": "ink", "icon": "location_on", "tag": "GRID",
        },
        {
            "label": "月内时次", "value": f"{n_time}", "unit": "个",
            "hint": time_hint, "tone": "ink", "icon": "schedule", "tag": "6 h",
        },
    ]


def _map_copy(year: int, month: int, var: str, data: dict, n_time: int) -> dict:
    """地图卡片的标题 / 色标 / 注记文案（变量守 0–8 口径）。"""
    direction = data["direction"]
    if var == "mwp":
        return {
            "title": "月均平均周期场（周期指数）",
            "subtitle": f"{year} 年 {month} 月 · 平均周期 Tm02 以周期指数映射到 0–8（8 ≙ 20 s）；悬停与 KPI 显示真实秒值",
            "scale_title": "周期指数（0–8）",
            "scale_unit": "",
            "scale_note": "固定 0–8 · 8 ≙ 20 s",
            "caption": f"周期指数 = Tm02 ÷ 20 × 8 · 数据：CMEMS WAVERYS 再分析 · {year}-{month:02d} · {n_time} 个 6 h 时次平均",
            "chips": ("8 ≙ 20 s", "悬停 = 真实秒值"),
            "alt": (
                f"{year} 年 {month} 月研究区平均周期月均场，以周期指数 0–8 显示（8 对应 20 s）："
                f"月均 {data['mean_mwp']:.2f} s，峰值 {data['max_mwp']:.2f} s。"
            ),
        }
    if var == "mwd":
        return {
            "title": "平均波向（来向）",
            "subtitle": (
                f"{year} 年 {month} 月 · 平均波向为来向（0°=北、顺时针）；底图仍为有效波高 0–8 m，"
                "箭头指向传播方向（来向 + 180°），长度随波高加权"
            ),
            "scale_title": "有效波高 Hs",
            "scale_unit": "m",
            "scale_note": "固定色标 0–8 · 标准色",
            "caption": (
                f"箭头 = 传播方向（来向 + 180°），颜色取自当前主题、长度按波高加权 · "
                f"底图：有效波高 0–8 m · {year}-{month:02d} · {n_time} 时次平均"
            ),
            "chips": ("来向 0°=北", "箭头 = 传播方向"),
            "alt": (
                f"{year} 年 {month} 月研究区平均波向（来向）箭头图，底图为有效波高 0–8 m 标准色标："
                f"主要来向 {direction['pair_label']}，占 {direction['pair_pct']:.1f}%。"
            ),
        }
    return {
        "title": "月均有效波高场",
        "subtitle": f"{year} 年 {month} 月 · 月均有效波高（固定 0–8 m 标准色标）· {n_time} 个 6 h 时次平均",
        "scale_title": "有效波高 Hs",
        "scale_unit": "m",
        "scale_note": "固定色标 0–8 · 标准色",
        "caption": f"底图：离线 Natural Earth 10m 海岸线 · 数据：CMEMS WAVERYS 再分析 · {year}-{month:02d} · {n_time} 个 6 h 时次平均",
        "chips": ("0–8 m 固定色标", "月均场 · 非极值"),
        "alt": (
            f"{year} 年 {month} 月研究区月均有效波高场，0–8 m 标准色标：月均 {data['mean_swh']:.2f} m，"
            f"峰值 {data['max_swh']:.2f} m 位于 {data['peak_lon']:.1f}°E、{abs(data['peak_lat']):.1f}°S。"
        ),
    }


def _insight_html(year: int, month: int, var: str, data: dict) -> str:
    """右侧“本月速读”：全部由真实统计生成，不虚构结论。"""
    direction = data["direction"]
    dist = data["dist"]
    dominant = max(dist, key=lambda row: row["pct"])
    bars = "".join(
        f'<i style="width:{row["pct"]:.2f}%;background:{row["color"]}" title="{row["label"]} {row["pct"]:.1f}%"></i>'
        for row in dist
        if row["pct"] > 0.005
    )
    keys = "".join(
        f'<span class="cs-dist-key"><i style="background:{row["color"]}"></i>{row["label"]}'
        f'<b>{row["pct"]:.1f}%</b></span>'
        for row in dist
    )
    lead = (
        f"{year} 年 {month} 月，研究区月均有效波高 <b>{data['mean_swh']:.2f} m</b>，"
        f"月均场峰值 <b>{data['max_swh']:.2f} m</b>；来向高度集中，"
        f"<b>{direction['pair_label']}</b> 向浪占 <b>{direction['pair_pct']:.1f}%</b>，"
        f"平均周期 <b>{data['mean_mwp']:.2f} s</b>。"
    )
    points = [
        (
            "waves",
            f"按固定 0–8 色标，月均场主要落在 <b>{dominant['label']}</b>（{dominant['pct']:.1f}%）；"
            f"峰值 {data['max_swh']:.2f} m 位于 <b>{data['peak_lon']:.1f}°E、{abs(data['peak_lat']):.1f}°S</b>。",
        )
    ]
    if data["high_count"] >= 20 and np.isfinite(data["high_south_share"]):
        points.append(
            (
                "sailing",
                f"≥4.5 m 的 {data['high_count']} 个格点中，<b>{data['high_south_share']:.0f}%</b> 位于 41°S 以南，"
                "高值带贴近图幅南缘。",
            )
        )
    if var == "mwp":
        var_note = (
            "平均周期 Tm02 的色标为周期指数 = Tm02 ÷ 20 × 8（8 ≙ 20 s）；KPI 与悬停均给真实秒值。"
        )
    elif var == "mwd":
        var_note = (
            "波向为来向（0°=北、顺时针）；底图仍为有效波高 0–8 m，箭头指向传播方向（来向 + 180°），"
            "颜色取自主题、长度随波高加权，不另设色标。"
        )
    else:
        var_note = "有效波高 Hs 为谱有效波高；本页为月平均场，仅用于海况展示与相对比较。"

    points_html = "".join(
        f'<li><span class="ms" aria-hidden="true">{icon}</span><span>{text}</span></li>'
        for icon, text in points
    )
    return f"""
<div class="cs-insight">
  <p class="cs-insight-lead">{lead}</p>
  <div class="cs-dist">
    <div class="cs-dist-head"><span>波高分布（0–8 m 标准分箱）</span><span>{data['valid']} 个海上格点</span></div>
    <div class="cs-dist-bar" role="img" aria-label="月均有效波高在 0–8 m 标准分箱中的格点占比，主要为 {dominant['label']} 占 {dominant['pct']:.1f}%">{bars}</div>
    <div class="cs-dist-keys">{keys}</div>
  </div>
  <ul class="cs-insight-points">{points_html}</ul>
  <div class="cs-var-note"><span class="ms" aria-hidden="true">info</span><span>{var_note}</span></div>
</div>
"""


def _timeline_copy(year: int, month: int, var: str, timeline: dict, data: dict) -> str:
    current = f"当前上方变量为 <b>{VAR_LABEL[var]}</b>；本图固定展示有效波高过程，便于对照海况。" if var != "swh" else ""
    return (
        f"逐 6 h 全海域平均（忽略 NaN）与单时次最大值；月均 {data['mean_swh']:.2f} m，"
        f"月内单时次峰值 <b>{timeline['peak_max']:.2f} m</b>（{timeline['peak_max_time']}），"
        f"全海域平均峰值 {timeline['max_mean']:.2f} m（{timeline['max_mean_time']}）；"
        f"共 {timeline['n_time']} 个时次。{current}"
    )


def render() -> None:
    """页面入口：海况监测。"""
    _inject_css()
    status = cdata.data_status()
    years = [int(value) for value in (status.get("years") or [])]

    if not status.get("available") or not years:
        page_header(
            page_no="01",
            kicker="MARINE MONITORING · SEA STATE",
            title="海况监测",
            subtitle="月平均有效波高、平均周期与波向场；当前未检测到 CMEMS WAVERYS 数据包。",
            tags=["CMEMS WAVERYS · 2016–2025", "0.2° · 61×51 网格"],
        )
        with st.container(key="card_map_empty"):
            empty_state(
                "海况数据尚未就绪",
                "请确认 app/data/raw 下存在分年 NetCDF 数据文件；接入后本页将自动展示 2016–2025 年月平均海况场。",
                icon="cloud_off",
            )
        render_footer(note="月平均场仅用于海况展示与相对比较；不用于 P95/P99 逐时次阈值计算。")
        return

    year, month, var = _resolve_filters(years)

    data: dict | None = None
    timeline: dict | None = None
    load_error = ""
    try:
        data = _load_month(year, month)
        timeline = _load_timeline(year, month)
    except Exception as exc:  # noqa: BLE001 - 数据缺失时给出可读空态，不抛裸异常
        load_error = f"{type(exc).__name__}: {exc}"

    if data is None or timeline is None:
        page_header(
            page_no="01",
            kicker="MARINE MONITORING · SEA STATE",
            title="海况监测",
            subtitle=f"{year} 年 {month} 月的月平均海况场暂不可用，请切换其他年月。",
            tags=["CMEMS WAVERYS · 2016–2025", "0.2° · 61×51 网格"],
        )
        _filter_bar(years, year, month, var, None, 0)
        with st.container(key="card_map_empty"):
            empty_state(
                f"{year} 年 {month} 月没有可用的海况数据",
                f"请切换年份或月份后重试；若持续为空，请检查分年数据文件是否完整。诊断：{load_error[:140]}",
                icon="cloud_off",
            )
        render_footer(note="月平均场仅用于海况展示与相对比较；不用于 P95/P99 逐时次阈值计算。")
        return

    direction = data["direction"]
    page_header(
        page_no="01",
        kicker="MARINE MONITORING · SEA STATE",
        title="海况监测",
        subtitle=(
            f"{year} 年 {month} 月 · 月均 {data['mean_swh']:.2f} m，峰值 {data['max_swh']:.2f} m；"
            f"{direction['pair_label']} 向浪占 {direction['pair_pct']:.1f}%，平均周期 {data['mean_mwp']:.2f} s。"
        ),
        tags=["CMEMS WAVERYS · 2016–2025", "0.2° · 61×51 网格", "离线 Natural Earth 海岸线"],
    )

    _filter_bar(years, year, month, var, data, timeline["n_time"])
    kpi_row(_kpi_items(year, month, var, data, timeline))

    map_copy = _map_copy(year, month, var, data, timeline["n_time"])

    with st.container(key="map_main"):
        left, right = st.columns([1.34, 1], gap="medium")

        # ---------- 左：满宽海图卡 ----------
        with left:
            with st.container(key="card_map"):
                card_head(
                    map_copy["title"],
                    map_copy["subtitle"],
                    eyebrow="FIELD / 0–8 STANDARD SCALE",
                    meta="固定色标 0–8",
                    icon=VAR_ICON[var],
                )
                figure = _cached_map_figure(year, month, var)
                render_plotly(
                    figure,
                    key="map_field_chart",
                    alt=map_copy["alt"],
                    config=MAP_CONFIG,
                )
                scale_html = colorbar_legend(
                    map_copy["scale_title"],
                    map_copy["scale_unit"],
                    note=map_copy["scale_note"],
                )
                chips = "".join(
                    f'<span class="cs-chip"><i></i>{html.escape(chip)}</span>' for chip in map_copy["chips"]
                )
                st.html(
                    f"""
<div class="cs-map-foot">
  {scale_html}
  <div class="cs-map-foot-row">
    <span class="cs-map-caption">{html.escape(map_copy['caption'])}</span>
    <span class="cs-chip-row">{chips}</span>
  </div>
</div>
"""
                )

        # ---------- 右：玫瑰 + 本月速读 ----------
        with right:
            with st.container(key="card_rose"):
                card_head(
                    "波向—波高玫瑰",
                    "16 方位 · 按海面格点占比 · 色带对应 0–8 m 标准色（图3 极坐标语言）",
                    eyebrow="DIRECTION × HEIGHT / 16 SECTORS",
                    meta=f"{direction['total']} 有效格点",
                    icon="explore",
                )
                rose = _thin_rose_ticks(
                    wave_rose_figure(data["swh"], data["mwd"], height=262, show_legend=False),
                    data["swh"],
                    data["mwd"],
                )
                render_plotly(
                    rose,
                    key="map_rose_chart",
                    alt=(
                        f"{year} 年 {month} 月波向—波高玫瑰：{direction['pair_label']} 向浪占 "
                        f"{direction['pair_pct']:.1f}%，月均波高 {data['mean_swh']:.2f} m；"
                        "径向为海面格点占比，色带对应 0–8 m 标准色阶。"
                    ),
                    config=PLOT_CONFIG,
                )
                top_hs = direction["top_hs"]
                top_hs_html = f"{top_hs:.2f}<small>m</small>" if np.isfinite(top_hs) else "—"
                st.html(
                    f"""
<div class="cs-rose-foot">
  {wave_rose_legend_html()}
  <div class="cs-inline-stats">
    <div class="cs-inline-stat"><b>{html.escape(direction['pair_label'])}</b><span>主导来向 · 占 {direction['pair_pct']:.1f}%</span></div>
    <div class="cs-inline-stat"><b>{top_hs_html}</b><span>{html.escape(direction['top_name'])} 向平均波高 · 占 {direction['top_pct']:.1f}%</span></div>
    <div class="cs-inline-stat"><b>{direction['total']}<small>格点</small></b><span>海面有效格点 · 16 方位统计</span></div>
  </div>
  <div class="cs-rose-note"><span class="ms" aria-hidden="true">info</span><span>径向 = 该来向格点占全部海面格点的比例；色带 = 波高 0–8 m，与地图同色同域。</span></div>
</div>
"""
                )

            with st.container(key="card_insight"):
                card_head(
                    "本月速读",
                    f"{year} 年 {month} 月 · 由真实月均场自动生成，不虚构结论",
                    eyebrow="READOUT / AUTO SUMMARY",
                    meta="真实数据",
                    icon="auto_awesome",
                )
                st.html(_insight_html(year, month, var, data))

    # ---------- 下方：月内有效波高过程 ----------
    with st.container(key="card_timeline"):
        card_head(
            "月内有效波高过程（逐 6 h）",
            "全海域平均与单时次最大 · 月均线对照 · 真实 cdata.month_slice 逐时次序列",
            eyebrow="TIMELINE / 6-HOURLY",
            meta=f"{timeline['n_time']} 时次 · {timeline['time_start']} → {timeline['time_end']}",
            icon="schedule",
        )
        render_plotly(
            _cached_timeline_figure(year, month),
            key="map_timeline_chart",
            alt=(
                f"{year} 年 {month} 月逐 6 h 有效波高过程：全海域平均峰值 {timeline['max_mean']:.2f} m，"
                f"单时次最大 {timeline['peak_max']:.2f} m（{timeline['peak_max_time']}），月均 {data['mean_swh']:.2f} m。"
            ),
            config=PLOT_CONFIG,
        )
        st.html(
            f'<div class="cs-card-foot"><span class="cs-card-foot-note">{_timeline_copy(year, month, var, timeline, data)}</span></div>'
        )

    render_footer(
        note="月平均场仅用于海况展示与相对比较；不用于 P95/P99 逐时次阈值计算。周期指数 = Tm02 ÷ 20 × 8；波向为来向，箭头指向传播方向。"
    )
