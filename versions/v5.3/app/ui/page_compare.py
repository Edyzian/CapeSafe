# -*- coding: utf-8 -*-
"""页面④：船型对比——同一海况下集装箱船 / 散货船 / 油轮的风险对比。

算法来自 B 组 ``api.compare_ships``：风险指数
``R = w_hs·Hs′ + w_steep·s′ + w_wind·U′``（v0.3 四参数版），
船型通过**指标权重**区分（集装箱 0.50/0.30/0.20、散货 0.55/0.25/0.20、
油轮 0.45/0.30/0.25），脆弱度仅作参数展示、不乘入 R。
"""

from __future__ import annotations

import numpy as np
import plotly.graph_objects as go
import streamlit as st

from core import api
from ui.common import PLOT_CONFIG, page_header, pan_figure
from ui.mapbase import OCEAN_COLOR, add_field_image, coastline_trace, region_axes

DEFAULT_YEAR, DEFAULT_MONTH = 2025, 7

STAT_CHOICES: dict[str, str] = {
    "该月平均（典型海况）": "mean",
    "该月第 95 百分位（极端情景）": "p95",
    "该月最大（最不利情景）": "max",
}

#: 预设航线给「沿程对比」用
ROUTE_PRESETS: dict[str, tuple[float, float, float, float] | None] = {
    "只看海域面尺度（不给航线）": None,
    "好望角外海穿越（西 → 东，B 组算例）": (17.0, -35.0, 24.5, -38.5),
    "开普敦 → 伊丽莎白港（近岸）": (18.42, -33.93, 25.60, -33.96),
    "自定义起终点": (-1.0, -1.0, -1.0, -1.0),  # 占位，实际用下方输入
}

SHIP_ORDER = ("container", "bulk", "tanker")


@st.cache_data(show_spinner="正在比较三种船型…", max_entries=24)
def _load_compare(
    year: int,
    month: int,
    stat: str,
    lon1: float | None,
    lat1: float | None,
    lon2: float | None,
    lat2: float | None,
) -> tuple[dict, list[dict]]:
    """调 api.compare_ships 取对比表与三船型风险场。"""
    result = api.compare_ships(
        year,
        month,
        lon1=lon1,
        lat1=lat1,
        lon2=lon2,
        lat2=lat2,
        speed_kn=None,
        stat=stat,
    )
    return result, api.ship_table()


@st.cache_data(show_spinner=False, max_entries=24)
def _field_figure(risk: dict, title: str) -> go.Figure:
    """单船型风险场小图。"""
    figure = go.Figure()
    add_field_image(
        figure,
        np.asarray(risk["lat"], dtype=float),
        np.asarray(risk["lon"], dtype=float),
        np.asarray(risk["values"], dtype=float),
        colorscale="RdYlGn_r",
        vmin=0.0,
        vmax=1.0,
        hovertemplate="经度 %{x:.2f}°E<br>纬度 %{y:.2f}°<extra></extra>",
    )
    # 色标单独由一张小图提供，这里隐藏 Image 自带的空色标
    if figure.data and figure.data[-1].type == "scatter":
        figure.data[-1].marker.showscale = False
    # 与 ② 页一致：不做 110m 陆地填充（避免与 PNG 边界错位），只叠海岸线描边
    figure.add_trace(coastline_trace())
    figure.update_layout(
        title={"text": title, "font": {"size": 13}},
        height=320,
        margin={"l": 48, "r": 6, "t": 44, "b": 40},
        plot_bgcolor=OCEAN_COLOR,
        showlegend=False,
        **region_axes(),
    )
    # 小图不要刻度文字太密
    figure.update_xaxes(dtick=4, showticklabels=True, title=None)
    figure.update_yaxes(dtick=4, showticklabels=True, title=None)
    return figure


@st.cache_data(show_spinner=False, max_entries=24)
def _bar_figure(result: dict) -> go.Figure:
    """三种船型的风险指标柱状对比。"""
    rows = result["rows"]
    names = [row["船型"] for row in rows]
    mean_risk = [row["面平均风险"] for row in rows]
    max_risk = [row["面最大风险"] for row in rows]
    high_frac = [row["高风险以上面积占比%"] / 100.0 for row in rows]

    figure = go.Figure()
    figure.add_trace(
        go.Bar(name="面平均风险", x=names, y=mean_risk, marker_color="#0b6e99")
    )
    figure.add_trace(
        go.Bar(name="面最大风险", x=names, y=max_risk, marker_color="#f9a825")
    )
    figure.add_trace(
        go.Bar(name="高风险以上面积占比", x=names, y=high_frac, marker_color="#c62828")
    )
    figure.update_layout(
        barmode="group",
        title={"text": "三船型风险指标对比", "font": {"size": 14}},
        height=320,
        margin={"l": 48, "r": 10, "t": 44, "b": 40},
        yaxis={"range": [0.0, 1.0], "title": "风险 / 面积占比"},
        legend={"orientation": "h", "y": -0.18},
    )
    return figure


def _controls(years: list[int]) -> dict:
    """控件：年月、统计方式、可选航线。"""
    with st.container(horizontal=True):
        year = st.selectbox(
            "年份",
            years,
            index=years.index(DEFAULT_YEAR) if DEFAULT_YEAR in years else len(years) - 1,
            key="compare_year",
        )
        month = st.selectbox(
            "月份",
            list(range(1, 13)),
            index=DEFAULT_MONTH - 1,
            format_func=lambda value: f"{value} 月",
            key="compare_month",
        )
        stat_label = st.selectbox(
            "风险统计方式", list(STAT_CHOICES), index=0, key="compare_stat"
        )
        route_label = st.selectbox(
            "航线（可选）", list(ROUTE_PRESETS), index=0, key="compare_route"
        )

    lon1 = lat1 = lon2 = lat2 = None
    preset = ROUTE_PRESETS[route_label]
    if preset is not None:
        if preset == (-1.0, -1.0, -1.0, -1.0):
            coordinate_columns = st.columns(4)
            lon1 = coordinate_columns[0].number_input(
                "起点经度 (°E)", min_value=14.0, max_value=26.0, value=17.0, step=0.1, key="compare_lon1"
            )
            lat1 = coordinate_columns[1].number_input(
                "起点纬度 (°)", min_value=-44.0, max_value=-28.0, value=-35.0, step=0.1, key="compare_lat1"
            )
            lon2 = coordinate_columns[2].number_input(
                "终点经度 (°E)", min_value=14.0, max_value=26.0, value=24.5, step=0.1, key="compare_lon2"
            )
            lat2 = coordinate_columns[3].number_input(
                "终点纬度 (°)", min_value=-44.0, max_value=-28.0, value=-38.5, step=0.1, key="compare_lat2"
            )
        else:
            lon1, lat1, lon2, lat2 = preset
            st.caption(
                f"起终点 {lon1:.2f}°E,{abs(lat1):.2f}°S → {lon2:.2f}°E,{abs(lat2):.2f}°S"
            )

    return {
        "year": int(year),
        "month": int(month),
        "stat": STAT_CHOICES[stat_label],
        "lon1": lon1,
        "lat1": lat1,
        "lon2": lon2,
        "lat2": lat2,
    }


def render() -> None:
    """页面入口：三船型风险并列对比。"""
    page_header(
        "船型对比",
        "同一时刻、同一海域（或同一航线）下集装箱船 / 散货船 / 油轮的风险对比；船型通过指标权重区分。",
        badge="④",
    )

    status = api.data_status()
    if not status["data_available"]:
        st.error("未找到海浪数据或阈值缓存，页面暂不可用。", icon="🗂️")
        return

    options = _controls(status["years"])

    try:
        result, ship_rows = _load_compare(**options)
    except (ValueError, FileNotFoundError, OSError, KeyError) as exc:
        st.error(f"{type(exc).__name__}: {exc}", title="船型对比失败", icon="⚠️")
        return

    rows = result["rows"]
    st.success(result["text"], icon="🚢")

    # 对比表
    st.dataframe(rows, hide_index=True, width="stretch")

    # 三船型风险场并排（rows 与 SHIP_ORDER 同序，均由 compare_ships 生成）
    field_columns = st.columns(3)
    for column, key, row in zip(field_columns, SHIP_ORDER, rows):
        risk = result["risk_maps"][key]
        with column:
            st.plotly_chart(
                pan_figure(
                    _field_figure(
                        risk,
                        f"{row['船型']} · 面平均 {row['面平均风险']:.2f}",
                    )
                ),
                width="stretch",
                key=f"compare_field_{key}",
                config=PLOT_CONFIG,
                alt=f"{row['船型']}风险场",
            )

    # 柱状对比（全宽，避免分组柱子挤在窄栏里）
    st.plotly_chart(
        pan_figure(_bar_figure(result)),
        width="stretch",
        key="compare_bar_chart",
        config=PLOT_CONFIG,
        alt="三船型风险指标柱状对比",
    )

    # 船型参数表（列多，占满整行）
    st.markdown("#### 船型参数与指标权重")
    st.dataframe(ship_rows, hide_index=True, width="stretch")

    if result["profiles"]:
        st.markdown("#### 沿程对比（同一航线）")
        profile_rows = []
        for key in SHIP_ORDER:
            profile = result["profiles"][key]
            summary = profile["summary"]
            profile_rows.append(
                {
                    "船型": profile["ship"]["name_cn"],
                    "沿程最大风险": None
                    if summary["max_risk"] is None
                    else round(float(summary["max_risk"]), 3),
                    "危险航段 (km)": None
                    if summary["danger_km"] is None
                    else round(float(summary["danger_km"]), 1),
                    "危险航段 (h)": None
                    if summary["danger_hours"] is None
                    else round(float(summary["danger_hours"]), 2),
                    "总里程 (km)": round(float(summary["total_km"]), 1),
                    "航行时间 (h)": round(float(summary["total_hours"]), 2),
                }
            )
        st.dataframe(profile_rows, hide_index=True, width="stretch")

    st.caption(
        "口径：R = w_hs·Hs′ + w_steep·s′ + w_wind·U′（B 组 v0.3 四参数版）；"
        "风场来自 ERA5 十年清洁数据，已插值到 0.2° 海浪网格；"
        "船型通过指标权重区分，脆弱度仅作参数展示、不乘入 R；"
        "面积占比的分母是海上有效格点（2337 个），不是全部 61×51 格点。"
    )
