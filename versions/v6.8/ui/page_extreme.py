"""极端海浪识别页：在月平均有效波高场上标红 P95/P99 极端区并统计事件数。

数据从 ``core.data.load_field`` 读取，不依赖 cartopy、地图瓦片或在线底图。
红区阈值取当前月有效海域的空间分位（P95/P99），事件数按 8 邻域连通区统计；
正式业务的 P95/P99 应按完整时间轴逐格点计算（见项目 README 的数据口径）。

红区上叠加透明可点击散点，保留原有 Heatmap 悬停信息；点击后弹出事件详情，
其中给出事件概述、位置与阈值等信息。
"""

from __future__ import annotations

from dataclasses import dataclass
from urllib.parse import quote_plus

import numpy as np
import plotly.graph_objects as go
import streamlit as st

from plotly.colors import hex_to_rgb, sequential as _plotly_sequential

from ui.mapbase import add_field_image, coastline_trace, refine_field

#: Plotly 官方 Viridis 色表（256 级，用于 go.Image 背景渲染）
VIRIDIS_COLORS = _plotly_sequential.Viridis

from core.data import load_field

YEAR_MIN, YEAR_MAX = 2016, 2025
DEFAULT_YEAR, DEFAULT_MONTH = 2025, 1
DEFAULT_LEVEL = "P95"
QUANTILE_BY_LEVEL = {"P95": 0.95, "P99": 0.99}

EXTREME_COLOR = "#dc2626"
GRID_COLOR = "rgba(120, 120, 120, 0.18)"
DATA_PRODUCT_URL = (
    "https://data.marine.copernicus.eu/product/"
    "GLOBAL_MULTIYEAR_WAV_001_032/description"
)


@dataclass(frozen=True)
class ExtremeEvent:
    """一个连通极端事件的地理和波高摘要。"""

    event_id: int
    cells: int
    peak_swh: float
    mean_swh: float
    center_lon: float
    center_lat: float
    peak_lon: float
    peak_lat: float
    lon_min: float
    lon_max: float
    lat_min: float
    lat_max: float


@dataclass(frozen=True)
class ExtremeField:
    """一次极端识别结果：阈值、掩膜、事件编号和事件摘要。"""

    threshold: float
    mask: np.ndarray
    labels: np.ndarray
    sizes: tuple[int, ...]
    events: tuple[ExtremeEvent, ...]

    @property
    def event_count(self) -> int:
        """连通极端区的数量，即页面展示的事件计数。"""
        return len(self.sizes)


@dataclass(frozen=True)
class NewsSelection:
    """从红区点击选中的事件，用于弹窗和独立新闻页面。"""

    year: int
    month: int
    level: str
    threshold: float
    event_count: int
    event: ExtremeEvent
    links: tuple[tuple[str, str], ...]


@st.cache_data(show_spinner="正在读取月平均有效波高…")
def _load_month(year: int, month: int) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """读取某年某月的有效波高月平均场，返回 (lat, lon, values)。"""
    lat, lon, values = load_field(year, month, var="swh")
    return (
        np.asarray(lat, dtype=float),
        np.asarray(lon, dtype=float),
        np.asarray(values, dtype=float),
    )


def _label_events(mask: np.ndarray) -> tuple[np.ndarray, tuple[int, ...]]:
    """用 8 邻域把极端格点标成连通事件，返回编号图和每个事件的格点数。"""
    height, width = mask.shape
    labels = np.zeros((height, width), dtype=np.int32)
    sizes: list[int] = []

    for start_row, start_col in np.argwhere(mask):
        row, col = int(start_row), int(start_col)
        if labels[row, col] != 0:
            continue

        event_id = len(sizes) + 1
        labels[row, col] = event_id
        pending = [(row, col)]
        size = 0
        while pending:
            current_row, current_col = pending.pop()
            size += 1
            for delta_row in (-1, 0, 1):
                for delta_col in (-1, 0, 1):
                    if delta_row == 0 and delta_col == 0:
                        continue
                    next_row = current_row + delta_row
                    next_col = current_col + delta_col
                    if (
                        0 <= next_row < height
                        and 0 <= next_col < width
                        and mask[next_row, next_col]
                        and labels[next_row, next_col] == 0
                    ):
                        labels[next_row, next_col] = event_id
                        pending.append((next_row, next_col))
        sizes.append(size)

    return labels, tuple(sizes)


def _summarize_events(
    labels: np.ndarray,
    sizes: tuple[int, ...],
    lat: np.ndarray,
    lon: np.ndarray,
    values: np.ndarray,
) -> tuple[ExtremeEvent, ...]:
    """把每个连通事件压缩成可展示、可点击的摘要。"""
    events: list[ExtremeEvent] = []
    for event_id, size in enumerate(sizes, start=1):
        rows, cols = np.where(labels == event_id)
        event_values = values[rows, cols]
        peak_index = int(np.argmax(event_values))
        events.append(
            ExtremeEvent(
                event_id=event_id,
                cells=size,
                peak_swh=float(event_values[peak_index]),
                mean_swh=float(np.mean(event_values)),
                center_lon=float(np.mean(lon[cols])),
                center_lat=float(np.mean(lat[rows])),
                peak_lon=float(lon[cols[peak_index]]),
                peak_lat=float(lat[rows[peak_index]]),
                lon_min=float(np.min(lon[cols])),
                lon_max=float(np.max(lon[cols])),
                lat_min=float(np.min(lat[rows])),
                lat_max=float(np.max(lat[rows])),
            )
        )
    return tuple(events)


def _detect_extremes(
    values: np.ndarray,
    lat: np.ndarray,
    lon: np.ndarray,
    quantile: float,
) -> ExtremeField:
    """按有效海域的空间分位阈值识别极端格点，并做连通事件标记。"""
    finite = np.isfinite(values)
    if not finite.any():
        raise ValueError("该年月没有可用的有效波高数据")

    threshold = float(np.nanquantile(values, quantile))
    mask = finite & (values >= threshold)
    labels, sizes = _label_events(mask)
    events = _summarize_events(labels, sizes, lat, lon, values)
    return ExtremeField(
        threshold=threshold,
        mask=mask,
        labels=labels,
        sizes=sizes,
        events=events,
    )


def _make_figure(
    year: int,
    month: int,
    level: str,
    lat: np.ndarray,
    lon: np.ndarray,
    values: np.ndarray,
    extremes: ExtremeField,
) -> go.Figure:
    """画 Viridis 波高热力图和红色极端区，并叠加可点击事件点。"""
    event_count = extremes.event_count
    count_grid = np.full(values.shape, float(event_count), dtype=float)
    base_customdata = count_grid[..., np.newaxis]

    figure = go.Figure()
    # 背景场：0.02° 网格 + PNG 渲染，红区直接画进 PNG（避免 3000+ 个 SVG 矩形）
    add_field_image(
        figure,
        lat,
        lon,
        values,
        colorscale="Viridis",
        colorbar_title="有效波高 Hs (m)",
        hovertemplate="经度 %{x:.2f}°E<br>纬度 %{y:.2f}°<extra></extra>",
        step=8,
        vmin=0.0,
        vmax=8.0,
        overlay_mask=extremes.mask if extremes.mask.any() else None,
        overlay_color=EXTREME_COLOR,
        overlay_alpha=0.72,
    )
    # 海岸线描边（叠在像素背景上，勾出海岸轮廓）
    figure.add_trace(coastline_trace())

    if extremes.events:
        peak_customdata = np.column_stack(
            [
                np.array([event.event_id for event in extremes.events], dtype=float),
                np.full(event_count, float(event_count)),
                np.array([event.peak_swh for event in extremes.events], dtype=float),
                np.array([event.cells for event in extremes.events], dtype=float),
                np.full(event_count, extremes.threshold),
            ]
        )
        # 可见的白底红圈编号：提示红区可以点，也方便直接点中事件。
        figure.add_trace(
            go.Scatter(
                x=[event.peak_lon for event in extremes.events],
                y=[event.peak_lat for event in extremes.events],
                mode="markers+text",
                marker={
                    "size": 19,
                    "color": "rgba(255, 255, 255, 0.92)",
                    "line": {"color": "#991b1b", "width": 2},
                },
                text=[str(event.event_id) for event in extremes.events],
                textposition="middle center",
                textfont={"size": 10, "color": "#7f1d1d"},
                customdata=peak_customdata,
                hovertemplate=(
                    "极端事件 %{customdata[0]:.0f} / %{customdata[1]:.0f}<br>"
                    "峰值月均波高 %{customdata[2]:.2f} m<br>"
                    "点击查看事件详情"
                    "<extra></extra>"
                ),
                name="极端事件（点击查看详情）",
                showlegend=False,
            )
        )

    lon_pad = 0.2
    lat_pad = 0.2
    figure.update_layout(
        title={
            "text": f"{year} 年 {month} 月 · {level} 极端事件 {event_count} 个",
            "x": 0.5,
            "xanchor": "center",
            "font": {"size": 16},
        },
        height=600,
        margin={"l": 34, "r": 64, "t": 20, "b": 10},
        plot_bgcolor="rgba(0,0,0,0)",
        paper_bgcolor="rgba(0,0,0,0)",
        hovermode="closest",
        clickmode="event+select",
        showlegend=False,
        xaxis={
            "title": "经度 (°E)",
            "range": [float(np.min(lon)) - lon_pad, float(np.max(lon)) + lon_pad],
            "dtick": 2,
            "showgrid": True,
            "gridcolor": GRID_COLOR,
            "zeroline": False,
        },
        yaxis={
            "title": "纬度 (°)",
            "range": [float(np.min(lat)) - lat_pad, float(np.max(lat)) + lat_pad],
            "dtick": 2,
            "showgrid": True,
            "gridcolor": GRID_COLOR,
            "zeroline": False,
            "constrain": "domain",
        },
    )
    return figure


def _ensure_panel_selection(year: int, month: int, level: str, extremes: object) -> None:
    """右侧面板默认显示第一个极端区；年月或阈值变化时自动切换，避免残留旧事件。"""
    period = (int(year), int(month), level, int(extremes.event_count))
    if st.session_state.get("_extreme_panel_period") == period:
        return
    st.session_state["_extreme_panel_period"] = period
    if getattr(extremes, "events", None):
        first = extremes.events[0]
        st.session_state["extreme_news_selection"] = NewsSelection(
            year=int(year),
            month=int(month),
            level=level,
            threshold=extremes.threshold,
            event_count=extremes.event_count,
            event=first,
            links=_news_links(int(year), int(month)),
        )
    else:
        st.session_state.pop("extreme_news_selection", None)


def _render_news_panel(selection: "NewsSelection | None") -> None:
    """右侧新闻面板：显示当前选中极端区的事件新闻；未选中时给提示。"""
    if not isinstance(selection, NewsSelection):
        st.markdown("#### 事件新闻")
        st.info(
            "点击左侧图上的红区编号，或点图下方的极端区按钮，新闻会从右侧显示。",
            icon="📰",
        )
        return

    event = selection.event
    st.markdown(f"#### 事件新闻 · 极端区 {event.event_id}")
    st.caption(
        f"{selection.year} 年 {selection.month} 月 · {selection.level} · "
        f"{event.event_id} / {selection.event_count}"
    )

    metric_columns = st.columns(2)
    metric_columns[0].metric("峰值月均波高", f"{event.peak_swh:.2f} m")
    metric_columns[1].metric("极端格点数", f"{event.cells} 个")
    st.metric("判定阈值", f"{selection.threshold:.2f} m")

    st.markdown(
        f"**位置**：中心约 {event.center_lon:.2f}°E、南纬 {abs(event.center_lat):.2f}°；"
        f"峰值点 {event.peak_lon:.2f}°E、南纬 {abs(event.peak_lat):.2f}°；"
        f"覆盖约 {event.lon_max - event.lon_min:.1f}° 经度 × "
        f"{event.lat_max - event.lat_min:.1f}° 纬度。"
    )
    st.markdown(
        f"**概述**：该连通区由 {event.cells} 个 8 邻域极端格点组成，"
        f"峰值月均有效波高 {event.peak_swh:.2f} m、区域平均 {event.mean_swh:.2f} m，"
        f"达到当月 {selection.level} 阈值（{selection.threshold:.2f} m）。"
        "好望角外海位于西风带，常年受长周期涌浪影响。"
    )

    st.divider()
    if st.button("收起新闻", icon=":material/keyboard_arrow_up:", width="stretch", key="extreme_close_news"):
        st.session_state.pop("extreme_news_selection", None)
        st.rerun()


def _selected_event_id(chart_state: object) -> int | None:
    """从 st.plotly_chart 的 on_select 状态里取出被点击的事件编号。"""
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
        if isinstance(custom, (int, float)):
            return int(custom)
    return None


# 说明：界面已不再展示外部检索链接；此函数仅为 NewsSelection.links
# 保留数据结构，便于以后按需恢复（当前 UI 不渲染）。
def _news_links(year: int, month: int) -> tuple[tuple[str, str], ...]:
    """生成按年月检索的外部新闻链接（不伪造具体报道）。"""
    chinese_query = quote_plus(f"好望角 极端海浪 {year}年{month}月")
    shipping_query = quote_plus(f"好望角 大浪 航运 {year}年{month}月")
    english_query = quote_plus(f"Cape of Good Hope extreme waves {year}-{month:02d}")
    return (
        (
            f"Bing 新闻检索：好望角极端海浪 {year} 年 {month} 月",
            f"https://www.bing.com/news/search?q={chinese_query}",
        ),
        (
            f"Bing 网页检索：Cape of Good Hope extreme waves {year}-{month:02d}",
            f"https://www.bing.com/search?q={english_query}",
        ),
        (
            f"百度检索：好望角大浪与航运 {year} 年 {month} 月",
            f"https://www.baidu.com/s?wd={shipping_query}",
        ),
    )


@st.dialog("极端事件详情", width="large", icon=":material/waves:")
def _show_event_dialog(selection: NewsSelection) -> None:
    """点击红区后弹出的事件概述与新闻页入口（不再提供外部检索链接）。"""
    event = selection.event
    year = selection.year
    month = selection.month
    level = selection.level
    threshold = selection.threshold
    event_count = selection.event_count

    st.markdown(
        f"**{year} 年 {month} 月 · {level} 极端事件 "
        f"{event.event_id} / {event_count}**"
    )

    metric_columns = st.columns(3)
    metric_columns[0].metric("峰值月均波高", f"{event.peak_swh:.2f} m")
    metric_columns[1].metric("极端格点数", f"{event.cells} 个")
    metric_columns[2].metric("判定阈值", f"{threshold:.2f} m")

    st.markdown(
        f"**位置**：事件中心约在 {event.center_lon:.2f}°E、"
        f"南纬 {abs(event.center_lat):.2f}°；峰值点位于 "
        f"{event.peak_lon:.2f}°E、南纬 {abs(event.peak_lat):.2f}°。"
        f"事件覆盖约 {event.lon_max - event.lon_min:.1f}° 经度 × "
        f"{event.lat_max - event.lat_min:.1f}° 纬度。"
    )
    st.markdown(
        "**事件概述**："
        f"该连通区由 {event.cells} 个 8 邻域极端格点组成，峰值月均有效波高 "
        f"{event.peak_swh:.2f} m，区域平均 {event.mean_swh:.2f} m，"
        f"达到当前 {level} 阈值（{threshold:.2f} m）。好望角外海位于西风带，"
        "常年受长周期涌浪影响；厄加勒斯暖流与冷空气前锋叠加时，海况可能快速转差。"
        "本页使用月平均场识别高值区，不能给出单次风暴的准确日期。"
    )

    st.divider()
    if st.button(
        "打开事件新闻页",
        icon=":material/newspaper:",
        width="stretch",
        key="extreme_open_news",
    ):
        st.session_state["_page_override"] = "news"
        st.session_state["extreme_news_selection"] = selection
        st.rerun()
    st.caption("事件已保存；点击上方按钮打开完整新闻页，可在新闻页返回。")

    st.markdown(
        f"[CMEMS WAVERYS 海浪产品说明（数据来源）]({DATA_PRODUCT_URL})"
    )


@st.cache_data(show_spinner=False, max_entries=48)
def _cached_extreme(year: int, month: int, level: str):
    """缓存极端识别 + 整张图（含 PNG 编码），按 (年, 月, 阈值档) 命中。"""
    lat, lon, values = _load_month(year, month)
    extremes = _detect_extremes(values, lat, lon, QUANTILE_BY_LEVEL[level])
    figure = _make_figure(year, month, level, lat, lon, values, extremes)
    return figure, extremes, values, lat, lon


@st.cache_data(show_spinner=False, max_entries=24)
def _cached_year_comparison(month: int, level: str) -> list[dict]:
    """2016—2025 年同一月份的极端事件统计（空间分位口径）。"""
    rows: list[dict] = []
    for year in range(2016, 2026):
        try:
            lat, lon, values = _load_month(year, month)
            extremes = _detect_extremes(values, lat, lon, QUANTILE_BY_LEVEL[level])
        except (OSError, ValueError):
            continue
        rows.append(
            {
                "year": year,
                "cells": int(extremes.mask.sum()),
                "events": int(extremes.event_count),
                "peak": float(np.nanmax(values[extremes.mask])) if extremes.mask.any() else 0.0,
            }
        )
    return rows


@st.cache_data(show_spinner=False, max_entries=24)
def _cached_worst_times(year: int, month: int, level: str):
    """月内逐时次（6 小时间隔）的超阈格点数与最大波高，返回 Top 3 与全月序列。"""
    from core import cmems

    values, times = cmems.month_slice(year, month, var="swh")
    with np.errstate(invalid="ignore"):
        monthly = np.nanmean(values, axis=0)
        valid = np.isfinite(monthly)
        threshold = float(np.nanpercentile(monthly[valid], QUANTILE_BY_LEVEL[level] * 100.0))
    records: list[dict] = []
    for index in range(values.shape[0]):
        frame = values[index]
        total = int(np.nansum(frame > threshold))
        peak = float(np.nanmax(frame)) if np.isfinite(frame).any() else float("nan")
        records.append({"time": str(times[index])[:16], "cells": total, "peak": peak})
    worst = sorted(records, key=lambda item: (item["cells"], item["peak"]), reverse=True)[:3]
    return threshold, records, worst


def render() -> None:
    """页面入口：选年月和阈值等级，标出极端海浪区并给出事件计数。"""
    from ui.common import PLOT_CONFIG, pan_figure, page_header

    page_header(
        "极端海况识别",
        "月平均有效波高场 + 空间分位阈值（P95/P99）；红区按 8 邻域编号，点击查看事件并可跳转新闻页。",
        badge="②",
    )
    from ui.date_wheel import year_month_wheel

    left_column, right_column = st.columns([1.55, 1], gap="medium")

    with left_column:
        wheel_year, wheel_month = year_month_wheel(
            st.session_state.get("extreme_year", DEFAULT_YEAR),
            st.session_state.get("extreme_month", DEFAULT_MONTH),
            year_min=YEAR_MIN,
            year_max=YEAR_MAX,
        )
        st.session_state["extreme_year"] = wheel_year
        st.session_state["extreme_month"] = wheel_month
        level = st.segmented_control(
            "极端阈值",
            options=tuple(QUANTILE_BY_LEVEL),
            default=DEFAULT_LEVEL,
            required=True,
            key="extreme_level",
            help="P99 比 P95 更严格，标出的极端格点更少。",
        ) or DEFAULT_LEVEL

    try:
        figure, extremes, values, lat, lon = _cached_extreme(
            int(wheel_year), int(wheel_month), level
        )
    except FileNotFoundError as exc:
        st.error(str(exc), title="找不到分年数据文件")
        st.caption("请确认 core.data 指向的 data/raw 目录里有对应年份的 NetCDF 文件。")
        return
    except ValueError as exc:
        st.error(str(exc), title="数据读取失败")
        return

    if not np.isfinite(values).any():
        st.warning("该年月没有可用的有效波高数据，请换一个年月。", title="无数据")
        return

    with right_column:
        _ensure_panel_selection(int(wheel_year), int(wheel_month), level, extremes)
        _render_news_panel(st.session_state.get("extreme_news_selection"))

    with left_column:
        chart_alt = (
            f"{wheel_year} 年 {wheel_month} 月区域月均有效波高分布，"
            f"红色标出 {level} 极端区，共 {extremes.event_count} 个连通事件"
        )
        chart_state = st.plotly_chart(
            pan_figure(figure),
            height=600,
            key="extreme_wave_chart",
            on_select="rerun",
            selection_mode="points",
            config=PLOT_CONFIG,
            alt=chart_alt,
        )
        st.caption(
            f"红色格点为月均有效波高 ≥ {level} 阈值（{extremes.threshold:.2f} m）的区域，"
            f"共 {int(extremes.mask.sum())} 个格点、{extremes.event_count} 个 8 邻域连通事件。"
            "阈值按当前月有效海域的空间分位计算，仅用于界面识别演示。"
        )

        # 图上点选（若浏览器触发）→ 右侧面板更新
        selected_id = _selected_event_id(chart_state)
        if selected_id is not None:
            picked_event = next(
                (event for event in extremes.events if event.event_id == selected_id),
                None,
            )
            if picked_event is not None:
                st.session_state["extreme_news_selection"] = NewsSelection(
                    year=int(wheel_year),
                    month=int(wheel_month),
                    level=level,
                    threshold=extremes.threshold,
                    event_count=extremes.event_count,
                    event=picked_event,
                    links=_news_links(int(wheel_year), int(wheel_month)),
                )

    with right_column:
        # 极端区切换按钮（新闻面板在顶部右侧，与滚轮同一行）
        if extremes.events:
            st.markdown("**极端区（点击切换新闻）**")
            for event in extremes.events:
                if st.button(
                    f"极端区 {event.event_id} · {event.cells} 格点 · "
                    f"{event.peak_swh:.2f} m",
                    key=f"extreme_news_btn_{event.event_id}",
                    width="stretch",
                    icon=":material/newspaper:",
                    help=(
                        f"中心 {event.center_lon:.1f}°E / {abs(event.center_lat):.1f}°S，"
                        f"峰值 {event.peak_swh:.2f} m，{event.cells} 个极端格点"
                    ),
                ):
                    st.session_state["extreme_news_selection"] = NewsSelection(
                        year=int(wheel_year),
                        month=int(wheel_month),
                        level=level,
                        threshold=extremes.threshold,
                        event_count=extremes.event_count,
                        event=event,
                        links=_news_links(int(wheel_year), int(wheel_month)),
                    )
                    st.rerun()

    # ---------- 附加模块：同月年际对比 + 月内最恶劣时次 ----------
    st.divider()
    compare_column, worst_column = st.columns(2, gap="medium")

    with compare_column:
        st.markdown("**同月年际对比（2016—2025）**")
        year_rows = _cached_year_comparison(int(wheel_month), level)
        if year_rows:
            years = [row["year"] for row in year_rows]
            cells = [row["cells"] for row in year_rows]
            peaks = [row["peak"] for row in year_rows]
            colors = [
                "#dc2626" if row["year"] == int(wheel_year) else "#8ab4d8"
                for row in year_rows
            ]
            bar_figure = go.Figure()
            bar_figure.add_trace(
                go.Bar(
                    x=years,
                    y=cells,
                    marker_color=colors,
                    name="超阈格点数",
                    hovertemplate="%{x} 年<br>超阈格点 %{y} 个<extra></extra>",
                )
            )
            bar_figure.add_trace(
                go.Scatter(
                    x=years,
                    y=peaks,
                    mode="lines+markers",
                    yaxis="y2",
                    line={"color": "#b3261e", "width": 2},
                    marker={"size": 6},
                    name="峰值波高 (m)",
                    hovertemplate="%{x} 年<br>峰值 %{y:.2f} m<extra></extra>",
                )
            )
            bar_figure.update_layout(
                height=300,
                margin={"l": 44, "r": 12, "t": 10, "b": 22},
                showlegend=True,
                legend={"orientation": "h", "y": -0.25, "x": 0, "font": {"size": 10}},
                yaxis={"title": "超阈格点数", "range": [0, max(cells) * 1.15 if cells else 1]},
                yaxis2={
                    "title": "峰值波高 (m)",
                    "overlaying": "y",
                    "side": "right",
                    "showgrid": False,
                    "range": [0, max(peaks) * 1.25 if peaks else 1],
                },
            )
            st.plotly_chart(
                pan_figure(bar_figure),
                use_container_width=True,
                config=PLOT_CONFIG,
                key="extreme_year_compare",
            )
            st.caption(
                f"{int(wheel_month)} 月各年极端事件（{level} 口径）："
                f"超阈格点最多 {max(cells)} 个、峰值波高最大 {max(peaks):.2f} m。"
                "红色柱为当前所选年份。"
            )
        else:
            st.info("该月份没有可用的历史对比数据。")

    with worst_column:
        st.markdown("**月内最恶劣时次（逐 6 小时）**")
        try:
            threshold_worst, records, worst = _cached_worst_times(
                int(wheel_year), int(wheel_month), level
            )
        except (OSError, ValueError) as exc:
            st.info(f"逐时次数据不可用：{exc}")
        else:
            if worst:
                table_rows = []
                for item in worst:
                    table_rows.append(
                        {
                            "时次": item["time"],
                            "超阈格点数": item["cells"],
                            "最大波高 (m)": round(item["peak"], 2) if np.isfinite(item["peak"]) else None,
                        }
                    )
                st.dataframe(table_rows, use_container_width=True, hide_index=True)
                st.caption(
                    f"按当月空间分位阈值 {threshold_worst:.2f} m 统计；"
                    f"全月共 {len(records)} 个时次。"
                )
            else:
                st.info("该月没有可用的逐时次数据。")

