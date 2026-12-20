# -*- coding: utf-8 -*-
"""页面①：海况监测——把海浪月平均场画到离线底图上。

数据来自 :func:`core.data.load_field`（A 组数据包），底图为项目自带的
Natural Earth 110m 轮廓（:mod:`ui.mapbase`），完全离线：不需要 cartopy、
不需要瓦片服务、也不需要联网，答辩现场断网也能出图。
"""

from __future__ import annotations

import numpy as np
import plotly.graph_objects as go
import streamlit as st

from core import data as cdata
from ui.common import PLOT_CONFIG, page_header, pan_figure
from ui.mapbase import OCEAN_COLOR, basemap_traces, region_axes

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


def _make_figure(
    year: int,
    month: int,
    var: str,
    lat: np.ndarray,
    lon: np.ndarray,
    values: np.ndarray,
) -> go.Figure:
    """区域底图 + 海浪月平均场热力图（陆地、海岸线在下，数据在上）。"""
    info = cdata.VARIABLES[var]
    figure = go.Figure()
    for trace in basemap_traces():
        figure.add_trace(trace)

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

    figure.add_trace(
        go.Heatmap(
            z=values,
            x=lon,
            y=lat,
            colorscale=info["colorscale"],
            zmin=0.0 if var == "mwd" else None,
            zmax=360.0 if var == "mwd" else None,
            colorbar={
                "title": {"text": f"{info['label']} ({info['unit']})"},
                "thickness": 14,
            },
            hovertemplate=hover,
            connectgaps=False,  # 缺测格点留空，露出底图
        )
    )

    figure.update_layout(
        title={"text": f"{year} 年 {month} 月 {info['label']}月平均"},
        height=600,
        margin={"l": 64, "r": 10, "t": 56, "b": 56},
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


def render() -> None:
    """页面入口：选年月与变量，把海浪场画到区域底图上。"""
    page_header(
        "海况监测",
        "研究区 15–25°E、42–30°S，CMEMS WAVERYS 再分析月平均场；底图为离线 Natural Earth 110m 轮廓。",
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
        pan_figure(_make_figure(year, month, var, lat, lon, values)),
        width="stretch",
        key="map_field_chart",
        config=PLOT_CONFIG,
        alt=f"{year} 年 {month} 月区域{info['label']}月平均分布（含海岸线底图）",
    )

    st.caption(
        "底图为项目自带的 Natural Earth 110m 陆地与海岸线（离线绘制，无瓦片服务）；"
        f"色标为{info['label']}的月平均值（{info['unit']}），陆地与缺测格点留空；"
        "月平均场只用于地图浏览，P95/P99 阈值必须沿完整时间轴逐格点计算。"
    )
