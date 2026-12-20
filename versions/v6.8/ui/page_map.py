# -*- coding: utf-8 -*-
"""页面①：海况监测——把海浪月平均场画到离线底图上。

数据来自 :func:`core.data.load_field`（A 组数据包），底图为项目自带的
Natural Earth 10m 轮廓（:mod:`ui.mapbase`），完全离线：不需要 cartopy、
不需要瓦片服务、也不需要联网，答辩现场断网也能出图。
"""

from __future__ import annotations

import numpy as np
import plotly.graph_objects as go
import streamlit as st

from core import data as cdata
from ui.common import PLOT_CONFIG, page_header, pan_figure

#: 固定色标范围（跨月份/跨年份可比）：变量 → (vmin, vmax)
FIXED_RANGES: dict[str, tuple[float, float]] = {
    "swh": (0.0, 8.0),    # 有效波高 m（收窄让颜色更亮，仍跨月可比）
    "mwp": (0.0, 20.0),   # 平均周期 s
    "mwd": (0.0, 360.0),  # 波向 °
}

from ui.mapbase import OCEAN_COLOR, add_field_image, coastline_trace, region_axes

DEFAULT_YEAR, DEFAULT_MONTH = 2025, 7

#: 下拉框显示名 → 数据变量名
VAR_CHOICES: dict[str, str] = {
    "有效波高 Hs（m）": "swh",
    "平均周期 Tm02（s）": "mwp",
    "平均波向（°）": "mwd",
}


@st.cache_data(show_spinner="正在读取海浪场…", max_entries=16)
def _load_month(
    year: int, month: int, var: str
) -> tuple[np.ndarray, np.ndarray, np.ndarray, dict]:
    """带缓存的月平均场读取；换年月/换变量时自动失效。

    返回 ``(lat, lon, values, meta)``，meta 里是时次数等说明文字要用的数字，
    与场一起缓存，避免每次重绘都重新扫一遍文件。
    """
    lat, lon, values = cdata.load_field(year, month, var=var)
    meta = cdata.month_meta(year, month, var=var)
    return (
        np.asarray(lat, dtype=float),
        np.asarray(lon, dtype=float),
        np.asarray(values, dtype=float),
        meta,
    )


def _wave_arrows(
    lon: np.ndarray,
    lat: np.ndarray,
    mwd: np.ndarray,
    hs: np.ndarray | None = None,
    step: int = 5,
) -> list:
    """波向矢量场：实心三角箭头（主线 + 填充箭头头），颜色与长度按波高加权。"""
    import numpy as np
    from plotly.colors import get_colorscale

    if hs is not None and np.isfinite(hs).any():
        hs_values = np.asarray(hs, dtype=float)
        hs_min = float(np.nanmin(hs_values))
        hs_max = float(np.nanmax(hs_values))
        if hs_max <= hs_min:
            hs_max = hs_min + 1.0
    else:
        hs_values = None
        hs_min, hs_max = 0.0, 1.0

    scale = get_colorscale("Viridis")
    positions = np.array([stop[0] for stop in scale])
    channels = []
    for stop in scale:
        color = stop[1]
        if color.startswith("#"):
            channels.append([int(color[1:3], 16), int(color[3:5], 16), int(color[5:7], 16)])
        else:
            parts = color[color.index("(") + 1 : color.index(")")].split(",")
            channels.append([int(float(part)) for part in parts[:3]])
    channels = np.array(channels)

    def color_of(ratio: float) -> str:
        rgb = [int(round(float(np.interp(ratio, positions, channels[:, i])))) for i in range(3)]
        return f"rgb({rgb[0]},{rgb[1]},{rgb[2]})"

    # 每档收集：尾巴线（lines）+ 三角形（fill toself）
    buckets: dict[int, dict[str, list]] = {}
    lat_count, lon_count = mwd.shape
    for j in range(0, lat_count, step):
        for i in range(0, lon_count, step):
            value = mwd[j, i]
            if not np.isfinite(value):
                continue
            ratio = 0.5
            if hs_values is not None and np.isfinite(hs_values[j, i]):
                ratio = (float(hs_values[j, i]) - hs_min) / (hs_max - hs_min)
                ratio = min(max(ratio, 0.0), 1.0)
            level = int(round(ratio * 9))
            angle = np.deg2rad((float(value) + 180.0) % 360.0)
            ux, uy = float(np.sin(angle)), float(np.cos(angle))
            length = 0.36 + 0.42 * ratio
            head_len = length * 0.30
            head_half = length * 0.15
            x0, y0 = float(lon[i]), float(lat[j])
            tip_x, tip_y = x0 + ux * length, y0 + uy * length
            base_x, base_y = tip_x - ux * head_len, tip_y - uy * head_len
            perp_x, perp_y = -uy, ux
            store = buckets.setdefault(level, {"tail_x": [], "tail_y": [], "tri_x": [], "tri_y": []})
            store["tail_x"].extend([x0, base_x, None])
            store["tail_y"].extend([y0, base_y, None])
            store["tri_x"].extend(
                [
                    tip_x,
                    base_x + perp_x * head_half,
                    base_x - perp_x * head_half,
                    tip_x,
                    None,
                ]
            )
            store["tri_y"].extend(
                [
                    tip_y,
                    base_y + perp_y * head_half,
                    base_y - perp_y * head_half,
                    tip_y,
                    None,
                ]
            )

    traces: list = []
    for level in sorted(buckets):
        store = buckets[level]
        color = color_of(level / 9.0)
        traces.append(
            go.Scatter(
                x=store["tail_x"],
                y=store["tail_y"],
                mode="lines",
                line={"color": color, "width": 1.6},
                hoverinfo="skip",
                showlegend=False,
            )
        )
        traces.append(
            go.Scatter(
                x=store["tri_x"],
                y=store["tri_y"],
                mode="none",
                fill="toself",
                fillcolor=color,
                line={"width": 0, "color": color},
                hoverinfo="skip",
                showlegend=False,
            )
        )
    if traces:
        traces[-1].name = "波向（箭头指向传播方向，颜色/长度≈波高）"
    return traces


def _make_figure(
    year: int,
    month: int,
    var: str,
    lat: np.ndarray,
    lon: np.ndarray,
    values: np.ndarray,
) -> go.Figure:
    """区域底图 + 海浪月平均场（0.02° 像素渲染，海岸线叠在数据上）。"""
    info = cdata.VARIABLES[var]
    figure = go.Figure()

    if var == "mwd":
        hover = (
            "经度 %{x:.2f}°E<br>纬度 %{y:.2f}°<br>平均波向 %{z:.0f}°"
            "<extra></extra>"
        )
    else:
        hover = (
            "经度 %{x:.2f}°E<br>纬度 %{y:.2f}°<br>"
            f"{info['label']} %{{z:.{info['decimals']}f}} {info['unit']}<extra></extra>"
        )

    if var == "mwd":
        # 波向参考 Windy 风场：浅色波高背景 + 颜色按波高编码的箭头
        try:
            hs_lat, hs_lon, hs_field = cdata.load_field(year, month, var="swh")
        except (OSError, ValueError):
            hs_field = None
        if hs_field is not None:
            add_field_image(
                figure,
                hs_lat,
                hs_lon,
                hs_field,
                colorscale="Viridis",
                colorbar_title="有效波高 Hs (m)",
                vmin=0.0,
                vmax=8.0,
                hovertemplate="经度 %{x:.2f}°E<br>纬度 %{y:.2f}°<extra></extra>",
                step=4,
                opacity=0.35,
            )
        for trace in _wave_arrows(lon, lat, values, hs=hs_field, step=5):
            figure.add_trace(trace)
        figure.add_trace(coastline_trace())
        figure.update_layout(
            title={"text": f"{year} 年 {month} 月平均波向（箭头指向传播方向，颜色/长度按有效波高）"},
            height=600,
            margin={"l": 34, "r": 4, "t": 20, "b": 10},
            plot_bgcolor="rgba(0,0,0,0)",
            showlegend=False,
            **region_axes(),
        )
        return figure

    # 背景场：最近邻填充近岸缺测 → 插值到 0.01° → 用 0.005° 海岸线掩膜裁剪，
    # 再用 go.Image 像素渲染（陆地白色），色块一直铺到海岸线，不留空隙
    fixed_min, fixed_max = FIXED_RANGES.get(var, (None, None))
    add_field_image(
        figure,
        lat,
        lon,
        values,
        colorscale="Viridis",
        colorbar_title=("有效波高 Hs (m)" if var == "swh" else f"{info['label']} ({info['unit']})"),
        vmin=fixed_min,
        vmax=fixed_max,
        hovertemplate="经度 %{x:.2f}°E<br>纬度 %{y:.2f}°<extra></extra>",
        step=2,
    )
    # 与 ② 页一致：不做 110m 矢量陆地填充（避免与 PNG 边界错位），只叠海岸线描边
    figure.add_trace(coastline_trace())

    figure.update_layout(
        title={"text": f"{year} 年 {month} 月 {info['label']}月平均"},
        height=600,
        margin={"l": 34, "r": 4, "t": 20, "b": 10},
        plot_bgcolor=OCEAN_COLOR,
        showlegend=False,
        **region_axes(),
    )
    return figure


def _controls(years: list[int]) -> tuple[int, int, str]:
    """页面上方的三个控件：年份、月份、变量。"""
    with st.container(horizontal=True):
        year = st.selectbox(
            "年份",
            years,
            index=years.index(DEFAULT_YEAR) if DEFAULT_YEAR in years else len(years) - 1,
            key="map_year",
        )
        month = st.selectbox(
            "月份",
            list(range(1, 13)),
            index=DEFAULT_MONTH - 1,
            format_func=lambda value: f"{value} 月",
            key="map_month",
        )
        label = st.selectbox(
            "变量",
            list(VAR_CHOICES),
            index=0,
            key="map_var",
            help="有效波高用于海况总体判断；平均周期与波向用于波陡、遭遇周期分析。",
        )

    return int(year), int(month), VAR_CHOICES[label]


@st.cache_data(show_spinner=False, max_entries=32)
def _cached_map_figure(year: int, month: int, var: str) -> go.Figure:
    """缓存整张图：省掉底图构建 + 0.005° 插值 + PNG 编码（约 0.3 s）。"""
    lat, lon, values = cdata.load_field(year, month, var=var)
    return _make_figure(year, month, var, lat, lon, values)


def render() -> None:
    """页面入口：选年月与变量，把海浪场画到区域底图上。"""
    page_header(
        "海况监测",
        "研究区 15–25°E、42–30°S，CMEMS WAVERYS 再分析月平均场；底图为离线 Natural Earth 10m 轮廓。",
        badge="①",
    )

    status = cdata.data_status()
    if not status["available"]:
        st.error(
            "未找到海浪数据文件，页面暂不可用。\n\n"
            "请把 A 组数据包解压到项目 `data/` 目录下，"
            "或设置环境变量 `CAPESAFE_DATA_DIR` 指向数据包根目录。",
            icon="🗂️",
        )
        if status.get("error"):
            st.caption(f"诊断信息：{status['error']}")
        return

    years = status["years"]
    year, month, var = _controls(years)

    try:
        lat, lon, values, meta = _load_month(year, month, var)
    except FileNotFoundError as exc:
        st.error(str(exc), title="找不到分年数据文件", icon="🗂️")
        return
    except (ValueError, OSError) as exc:
        st.error(f"{type(exc).__name__}: {exc}", title="数据读取失败", icon="⚠️")
        return

    if not np.isfinite(values).any():
        st.warning("该年月没有可用的数据，请换一个年月。", icon="📭")
        return

    info = cdata.VARIABLES[var]
    valid = np.isfinite(values)
    metric_columns = st.columns(4)
    metric_columns[0].metric(
        f"{info['label']}月均值",
        f"{np.nanmean(values):.{info['decimals']}f} {info['unit']}",
    )
    metric_columns[1].metric(
        f"{info['label']}最大值",
        f"{np.nanmax(values):.{info['decimals']}f} {info['unit']}",
    )
    metric_columns[2].metric("海上有效格点", f"{int(valid.sum())} / {valid.size}")
    metric_columns[3].metric("月内时次", f"{meta['n_time']} 个")

    st.plotly_chart(
        pan_figure(_cached_map_figure(year, month, var)),
        width="stretch",
        key="map_field_chart",
        config=PLOT_CONFIG,
        alt=f"{year} 年 {month} 月区域{info['label']}月平均分布（含海岸线底图）",
    )

