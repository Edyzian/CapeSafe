# -*- coding: utf-8 -*-
"""页面②：极端海况识别。

口径（与 B 组算法一致，答辩必须照此说）：**逐格点 P95/P99 阈值**沿 2016—2025
完整 14612 个时次计算；某年月某时次某格点波高超过该格点阈值即记为超阈；
同一格点连续超阈时次合并为 1 次事件。页面展示的是**当月峰值时次**的超阈区
（``mask_peak``），并把相互连通的超阈格点编成一个可点击的极端区。

交互（融合 C 组 12-09 版）：点击图上白底红圈编号，弹出该极端区的摘要与
外部新闻检索入口；不伪造具体报道，只按年月生成检索链接。
"""

from __future__ import annotations

import numpy as np
import plotly.graph_objects as go
import streamlit as st

from core import api
from ui.common import page_header

DEFAULT_YEAR, DEFAULT_MONTH = 2025, 7
DEFAULT_LEVEL = "P95"
QUANTILE_BY_LEVEL = {"P95": 95, "P99": 99}

EXTREME_COLOR = "#dc2626"
GRID_COLOR = "rgba(120,120,120,0.18)"
OCEAN_COLOR = "#e9f3fa"
LAND_COLOR = "#e7edf2"
COAST_COLOR = "#aab6c0"

LON_RANGE = (14.0, 26.0)
LAT_RANGE = (-44.0, -28.0)
DATA_PRODUCT_URL = (
    "https://data.marine.copernicus.eu/product/GLOBAL_MULTIYEAR_WAV_001_032/description"
)


# ---------------------------------------------------------------------------
# 数据
# ---------------------------------------------------------------------------
@st.cache_data(show_spinner="正在识别极端海况…", max_entries=24)
def _load_extreme(year: int, month: int, q: int) -> dict:
    """调 B 组接口取极端识别结果（阈值、峰值掩膜、事件数、重灾格点）。"""
    return api.month_extreme(year, month, q=q)


# ---------------------------------------------------------------------------
# 连通区（把相邻超阈格点编成一个极端区，便于点击查看）
# ---------------------------------------------------------------------------
def _label_components(mask: np.ndarray) -> tuple[np.ndarray, list[dict]]:
    """8 邻域连通区标记，返回 (labels, 每个连通区的摘要)。"""
    height, width = mask.shape
    labels = np.zeros(mask.shape, dtype=np.int32)
    components: list[dict] = []
    for start_row, start_col in np.argwhere(mask):
        row, col = int(start_row), int(start_col)
        if labels[row, col] != 0:
            continue
        region_id = len(components) + 1
        labels[row, col] = region_id
        stack = [(row, col)]
        cells: list[tuple[int, int]] = []
        while stack:
            current_row, current_col = stack.pop()
            cells.append((current_row, current_col))
            for delta_row in (-1, 0, 1):
                for delta_col in (-1, 0, 1):
                    if delta_row == 0 and delta_col == 0:
                        continue
                    next_row, next_col = current_row + delta_row, current_col + delta_col
                    if (
                        0 <= next_row < height
                        and 0 <= next_col < width
                        and mask[next_row, next_col]
                        and labels[next_row, next_col] == 0
                    ):
                        labels[next_row, next_col] = region_id
                        stack.append((next_row, next_col))
        rows = np.array([cell[0] for cell in cells])
        cols = np.array([cell[1] for cell in cells])
        components.append(
            {
                "id": region_id,
                "cells": len(cells),
                "rows": rows,
                "cols": cols,
                "center_row": float(np.mean(rows)),
                "center_col": float(np.mean(cols)),
            }
        )
    return labels, components


# ---------------------------------------------------------------------------
# 图
# ---------------------------------------------------------------------------
def _make_figure(
    year: int,
    month: int,
    level: str,
    lat: np.ndarray,
    lon: np.ndarray,
    extremes: dict,
    components: list[dict],
    labels: np.ndarray,
) -> go.Figure:
    """峰值时次波高热力图 + 超阈红区 + 可点击的极端区编号。"""
    peak_field = extremes["peak_field"]
    threshold_field = extremes["threshold_field"]
    event_count = len(components)

    figure = go.Figure()
    figure.add_trace(
        go.Heatmap(
            z=peak_field,
            x=lon,
            y=lat,
            colorscale="Viridis",
            colorbar={"title": {"text": "峰值时次波高 (m)"}, "thickness": 14},
            hovertemplate=(
                "经度 %{x:.2f}°E<br>纬度 %{y:.2f}°<br>"
                "峰值时次波高 %{z:.2f} m<extra></extra>"
            ),
            connectgaps=False,
            hoverongaps=False,
        )
    )

    mask = np.asarray(extremes["mask_peak"], dtype=bool)
    if mask.any():
        # 半透明红填充（很淡，保留波高场的颜色层次）
        figure.add_trace(
            go.Heatmap(
                z=np.where(mask, 1.0, np.nan),
                x=lon,
                y=lat,
                colorscale=[[0.0, EXTREME_COLOR], [1.0, EXTREME_COLOR]],
                zmin=0.0,
                zmax=1.0,
                opacity=0.25,
                showscale=False,
                hovertemplate=(
                    "经度 %{x:.2f}°E<br>纬度 %{y:.2f}°<br>"
                    "该格点超阈（阈值 %{customdata:.2f} m）<extra></extra>"
                ),
                customdata=threshold_field,
                connectgaps=False,
                hoverongaps=False,
            )
        )
        # 红区边界线：让「极端区」有明确轮廓，而不是一片红色盖住波高场
        figure.add_trace(
            go.Contour(
                z=mask.astype(float),
                x=lon,
                y=lat,
                contours={"type": "constraint", "operation": ">=", "value": 0.5},
                line={"color": EXTREME_COLOR, "width": 2.2},
                showscale=False,
                hoverinfo="skip",
                name="超阈区边界",
            )
        )

        # 每个连通区取峰值格点做编号点，customdata[0] 是区号，点击后用它查摘要
        peak_lon: list[float] = []
        peak_lat: list[float] = []
        peak_ids: list[int] = []
        peak_hs: list[float] = []
        peak_cells: list[int] = []
        peak_thr: list[float] = []
        for component in components:
            rows = component["rows"]
            cols = component["cols"]
            values = peak_field[rows, cols]
            best = int(np.argmax(values))
            row, col = int(rows[best]), int(cols[best])
            peak_ids.append(component["id"])
            peak_lon.append(float(lon[col]))
            peak_lat.append(float(lat[row]))
            peak_hs.append(float(values[best]))
            peak_cells.append(component["cells"])
            peak_thr.append(float(np.nanmax(threshold_field[rows, cols])))

        figure.add_trace(
            go.Scatter(
                x=peak_lon,
                y=peak_lat,
                mode="markers+text",
                marker={
                    "size": 24,
                    "color": "rgba(255,255,255,0.95)",
                    "line": {"color": "#991b1b", "width": 2.4},
                },
                text=[str(item) for item in peak_ids],
                textposition="middle center",
                textfont={"size": 11, "color": "#7f1d1d"},
                customdata=np.column_stack(
                    [
                        np.array(peak_ids, dtype=float),
                        np.array(peak_hs, dtype=float),
                        np.array(peak_cells, dtype=float),
                        np.array(peak_thr, dtype=float),
                    ]
                ),
                hovertemplate=(
                    "极端区 %{customdata[0]:.0f} / " + str(event_count) + "<br>"
                    "峰值波高 %{customdata[1]:.2f} m<br>"
                    "连通格点 %{customdata[2]:.0f} 个<br>"
                    "该区阈值 %{customdata[3]:.2f} m<br>"
                    "<b>点击查看详情</b><extra></extra>"
                ),
                name="极端区（可点击）",
                showlegend=False,
            )
        )

    figure.update_layout(
        title={
            "text": (
                f"{year} 年 {month} 月 · {level} 极端区 {event_count} 个"
                f"（峰值时次 {extremes['peak_time']}）"
            ),
            "x": 0.5,
            "xanchor": "center",
            "font": {"size": 15},
        },
        height=600,
        margin={"l": 64, "r": 12, "t": 64, "b": 56},
        plot_bgcolor=OCEAN_COLOR,
        hovermode="closest",
        clickmode="event+select",
        showlegend=False,
        xaxis={
            "title": "经度 (°E)",
            "range": list(LON_RANGE),
            "dtick": 2,
            "showgrid": True,
            "gridcolor": GRID_COLOR,
            "zeroline": False,
        },
        yaxis={
            "title": "纬度 (°)",
            "range": list(LAT_RANGE),
            "dtick": 2,
            "showgrid": True,
            "gridcolor": GRID_COLOR,
            "zeroline": False,
        },
    )
    return figure


def _selected_id(chart_state: object) -> int | None:
    """从 st.plotly_chart 的 on_select 状态里取出被点击的极端区编号。"""
    selection = getattr(chart_state, "selection", None)
    if selection is None:
        return None
    points = getattr(selection, "points", None)
    if points is None and isinstance(selection, dict):
        points = selection.get("points")
    if not points:
        return None
    for point in points:
        custom = point.get("customdata") if isinstance(point, dict) else None
        if isinstance(custom, (list, tuple)) and custom:
            try:
                return int(custom[0])
            except (TypeError, ValueError):
                continue
    return None


def _news_links(year: int, month: int) -> tuple[tuple[str, str], ...]:
    """按年月生成外部检索链接（不伪造具体报道）。"""
    from urllib.parse import quote_plus

    return (
        (
            f"搜狗检索：好望角 极端海浪 {year} 年 {month} 月",
            "https://www.sogou.com/web?query="
            + quote_plus(f"好望角 极端海浪 {year}年{month}月"),
        ),
        (
            f"Bing 检索：Cape of Good Hope extreme waves {year}-{month:02d}",
            "https://www.bing.com/search?q="
            + quote_plus(f"Cape of Good Hope extreme waves {year}-{month:02d}"),
        ),
    )


@st.dialog("极端区详情", width="large", icon="🌊")
def _show_detail(
    year: int,
    month: int,
    level: str,
    component: dict,
    lat: np.ndarray,
    lon: np.ndarray,
    extremes: dict,
) -> None:
    """点击编号后弹出的极端区摘要。"""
    rows = component["rows"]
    cols = component["cols"]
    values = np.asarray(extremes["peak_field"])[rows, cols]
    thresholds = np.asarray(extremes["threshold_field"])[rows, cols]
    peak = int(np.argmax(values))

    st.markdown(
        f"**{year} 年 {month} 月 · {level} 极端区 {component['id']}**"
    )
    columns = st.columns(3)
    columns[0].metric("连通格点", f"{component['cells']} 个")
    columns[1].metric("峰值波高", f"{np.max(values):.2f} m")
    columns[2].metric("该区阈值", f"{np.median(thresholds):.2f} m")

    st.markdown(
        f"**位置**：中心约 {np.mean(lon[cols]):.2f}°E、南纬 {abs(np.mean(lat[rows])):.2f}°；"
        f"峰值点 {lon[cols[peak]]:.2f}°E、南纬 {abs(lat[rows[peak]]):.2f}°。"
        f"覆盖约 {np.ptp(lon[cols]):.1f}° 经度 × {np.ptp(lat[rows]):.1f}° 纬度。"
    )
    st.markdown(
        "**判定依据**：该格点峰值时次波高超过其**逐格点 P"
        f"{level[1:]} 阈值**（阈值沿 2016—2025 完整 14612 个时次计算）。"
        f"当月全海域共 {extremes['n_events']} 个极端事件（连续超阈时次合并口径），"
        f"峰值时次为 {extremes['peak_time']}。"
    )

    st.divider()
    st.caption("页面没有内置新闻数据库；以下链接按年月自动生成检索页，请以权威来源为准。")
    for label, url in _news_links(year, month):
        st.link_button(label, url, icon=":material/open_in_new:", width="stretch")
    st.markdown(f"[CMEMS WAVERYS 海浪产品说明（数据来源）]({DATA_PRODUCT_URL})")


# ---------------------------------------------------------------------------
# 页面
# ---------------------------------------------------------------------------
def render() -> None:
    """页面入口：选年月与阈值等级，标出极端区并统计事件。"""
    page_header(
        "极端海况识别",
        "逐格点 P95/P99 阈值（2016—2025 完整 14612 时次）判定超阈，标出当月峰值时次的极端区。",
        badge="②",
    )

    status = api.data_status()
    if not status["data_available"]:
        st.error(
            "未找到海浪数据或阈值缓存，页面暂不可用。\n\n"
            "请确认 `data/raw/cmems_wave_YYYY.nc` 与 `cache/thresholds_cmems_2016_2025.npz` 都在。",
            icon="🗂️",
        )
        if status.get("error"):
            st.caption(f"诊断信息：{status['error']}")
        return

    years = status["years"]
    with st.container(horizontal=True):
        year = st.selectbox(
            "年份",
            years,
            index=years.index(DEFAULT_YEAR) if DEFAULT_YEAR in years else len(years) - 1,
            key="extreme_year",
        )
        month = st.selectbox(
            "月份",
            list(range(1, 13)),
            index=DEFAULT_MONTH - 1,
            format_func=lambda value: f"{value} 月",
            key="extreme_month",
        )
        level = (
            st.segmented_control(
                "阈值等级",
                options=tuple(QUANTILE_BY_LEVEL),
                default=DEFAULT_LEVEL,
                required=True,
                key="extreme_level",
                help="P99 更严格，标出的极端格点更少。",
            )
            or DEFAULT_LEVEL
        )

    try:
        extremes = _load_extreme(int(year), int(month), QUANTILE_BY_LEVEL[level])
    except FileNotFoundError as exc:
        st.error(str(exc), title="缺少数据文件", icon="🗂️")
        return
    except (ValueError, OSError, KeyError) as exc:
        st.error(f"{type(exc).__name__}: {exc}", title="极端识别失败", icon="⚠️")
        return

    lat = np.asarray(extremes["lat"], dtype=float)
    lon = np.asarray(extremes["lon"], dtype=float)
    mask = np.asarray(extremes["mask_peak"], dtype=bool)
    labels, components = _label_components(mask)

    ocean = np.asarray(extremes["ocean"], dtype=bool)
    threshold = np.asarray(extremes["threshold_field"], dtype=float)
    metrics = st.columns(4)
    metrics[0].metric("当月逐格点超阈事件", f"{int(extremes['n_events'])} 个")
    metrics[1].metric("峰值时次超阈格点", f"{int(mask.sum())} / {int(ocean.sum())}")
    metrics[2].metric("峰值时次连通区", f"{len(components)} 个")
    metrics[3].metric("峰值时次", extremes["peak_time"].replace("T", " "))

    chart_state = st.plotly_chart(
        _make_figure(int(year), int(month), level, lat, lon, extremes, components, labels),
        width="stretch",
        height=600,
        key="extreme_chart",
        on_select="rerun",
        selection_mode="points",
        alt=(
            f"{year} 年 {month} 月峰值时次波高场，红色为超过 {level} 阈值的极端区，"
            f"共 {len(components)} 个连通区，编号可点击"
        ),
    )

    st.caption(
        f"口径：红色区域为**峰值时次（{extremes['peak_time']}）波高超过其逐格点 {level} 阈值**的格点，"
        f"共 {int(mask.sum())} 个、{len(components)} 个 8 邻域连通区，占海上格点 "
        f"{mask.sum() / max(int(ocean.sum()), 1) * 100:.1f}%；"
        f"当月全海域逐格点累计 {int(extremes['n_events'])} 次超阈事件（同一格点连续超阈时次合并为 1 次）。"
        f"逐格点阈值范围 {np.nanmin(threshold):.2f}—{np.nanmax(threshold):.2f} m。"
        "峰值时次超阈格点占比高，说明该时次整体海况强于十年 P95 水平（冬季强海况月常见），"
        "不代表算法失效。点击白底红圈编号可查看该极端区详情。"
    )

    # 重灾格点表（B 组按超阈次数排序的前 10 个格点）
    with st.expander("当月超阈次数最多的 10 个格点", expanded=False):
        rows = [
            {
                "排名": int(cell["rank"]),
                "经度 (°E)": round(float(cell["lon"]), 2),
                "纬度 (°)": round(float(cell["lat"]), 2),
                "超阈次数": int(cell["exceed_count"]),
            }
            for cell in extremes["top_cells"]
        ]
        st.dataframe(rows, hide_index=True, width="stretch")

    selected = _selected_id(chart_state)
    if selected is not None:
        component = next(
            (item for item in components if item["id"] == selected), None
        )
        if component is not None:
            _show_detail(int(year), int(month), level, component, lat, lon, extremes)
