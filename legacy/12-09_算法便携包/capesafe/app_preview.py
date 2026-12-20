# -*- coding: utf-8 -*-
"""CapeSafe Streamlit 预览版（B 组算法演示界面）。

定位
----
这是 B 组为了让算法能“点开看”而写的**预览界面**，直接调用 `core/api.py` 的算法
接口，覆盖计划书里的四个界面：

    ① 海况监测      —— 拖时间滑块（选年月）看月平均波高场
    ② 极端海况识别  —— 点识别看超过局地 P95/P99 的极端区、事件数与 Top 格点
    ③ 航线风险      —— 输入起终点/选船型航速，画航线与沿程风险曲线、危险航段
    ④ 船型对比      —— 集装箱船/散货船/油轮的风险并列对比

C 组正式版界面可以基于本文件替换图表样式，算法调用方式保持不变。

运行
----
    cd E:\\大创\\capesafe
    python -m streamlit run app_preview.py --server.port 8501

前置条件：已运行 `python scripts/precompute_real.py` 生成阈值缓存。
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from core import api
from core.ships import SHIP_TYPES

# ---------------------------------------------------------------------------
# 页面设置
# ---------------------------------------------------------------------------
st.set_page_config(
    page_title="CapeSafe 好望角海浪风险预警",
    page_icon="🌊",
    layout="wide",
    initial_sidebar_state="expanded",
)

SWH_COLORSCALE = "Turbo"
RISK_COLORSCALE = "RdYlGn"
RISK_COLORS = ["#2ca25f", "#ffe08a", "#f58518", "#c0392b"]
RISK_LEVEL_NAMES = ["低风险", "中风险", "高风险", "极高风险"]


# ---------------------------------------------------------------------------
# 数据接口（带 Streamlit 缓存，界面反复交互不重复读盘）
# ---------------------------------------------------------------------------
@st.cache_data(show_spinner=False)
def cached_status() -> dict:
    return api.data_status()


@st.cache_data(show_spinner=False)
def cached_meta() -> dict:
    return api.meta()


@st.cache_data(show_spinner=False)
def cached_field(year: int, month: int) -> dict:
    return api.month_field(year, month)


@st.cache_data(show_spinner=False)
def cached_thresholds() -> dict:
    return api.threshold_fields()


@st.cache_data(show_spinner=False)
def cached_extreme(year: int, month: int, q: int) -> dict:
    return api.month_extreme(year, month, q=q)


@st.cache_data(show_spinner=False)
def cached_risk(year: int, month: int, ship: str, stat: str) -> dict:
    return api.risk_map(year, month, ship=ship, stat=stat)


@st.cache_data(show_spinner=False)
def cached_route(year: int, month: int, ship: str, stat: str,
                 lon1: float, lat1: float, lon2: float, lat2: float, speed: float) -> dict:
    return api.route_risk(lon1, lat1, lon2, lat2, speed_kn=speed,
                          year=year, month=month, ship=ship, stat=stat)


@st.cache_data(show_spinner=False)
def cached_compare(year: int, month: int, stat: str,
                   lon1: float, lat1: float, lon2: float, lat2: float) -> dict:
    return api.compare_ships(year, month, lon1, lat1, lon2, lat2, stat=stat)


@st.cache_data(show_spinner=False)
def cached_ships() -> list:
    return api.ship_table()


@st.cache_data(show_spinner=False)
def cached_encounter(year: int, month: int) -> list:
    return api.encounter_table(year, month)


# ---------------------------------------------------------------------------
# 绘图小工具
# ---------------------------------------------------------------------------
def field_figure(values: np.ndarray, lat: np.ndarray, lon: np.ndarray,
                 title: str, cbar_title: str = "", zmin: float | None = None,
                 zmax: float | None = None, colorscale: str = SWH_COLORSCALE,
                 height: int = 520) -> go.Figure:
    """经纬度热力图（研究区固定比例，避免画在地图底图上）。"""
    fig = go.Figure(go.Heatmap(
        z=values, x=lon, y=lat, colorscale=colorscale,
        zmin=zmin, zmax=zmax,
        colorbar=dict(title=cbar_title, thickness=14, len=0.85),
        hovertemplate="经度 %{x:.1f}°E<br>纬度 %{y:.1f}°N<br>数值 %{z:.2f}<extra></extra>",
    ))
    fig.update_yaxes(title="纬度 (°N)", scaleanchor="x", scaleratio=1.0)
    fig.update_xaxes(title="经度 (°E)")
    fig.update_layout(title=title, height=height, margin=dict(l=10, r=10, t=48, b=10))
    return fig


def add_mask(fig: go.Figure, mask: np.ndarray, lat: np.ndarray, lon: np.ndarray,
             color: str = "#e31a1c", name: str = "极端区") -> go.Figure:
    """把布尔掩膜以红色方块叠加到热力图上。"""
    lon2d, lat2d = np.meshgrid(lon, lat)
    fig.add_trace(go.Scatter(
        x=lon2d[mask], y=lat2d[mask], mode="markers", name=name,
        marker=dict(symbol="square", size=6, color=color, line=dict(width=0)),
        hovertemplate="经度 %{x:.1f}°E<br>纬度 %{y:.1f}°N<extra>极端区</extra>",
    ))
    return fig


def metric_row(items: list[tuple[str, str]]) -> None:
    columns = st.columns(len(items))
    for column, (label, value) in zip(columns, items):
        column.metric(label, value)


def data_unavailable(status: dict) -> bool:
    if not status["data_available"]:
        st.error("没有找到 CMEMS 海浪数据包。请把数据包放到默认位置，或设置环境变量 `CAPESAFE_CMEMS_DIR`。")
        st.code(status.get("error") or "", language="text")
        return True
    if not status["threshold_cache_available"]:
        st.warning("还没有逐格点阈值缓存。请先在项目根目录运行：")
        st.code("python scripts/precompute_real.py", language="bash")
        return True
    return False


# ---------------------------------------------------------------------------
# 侧边栏
# ---------------------------------------------------------------------------
status = cached_status()
st.sidebar.title("🌊 CapeSafe")
st.sidebar.caption("好望角海域极端海浪智能识别与航行风险预警系统 · B 组算法预览")

if status["data_available"]:
    st.sidebar.success(f"数据已连接（{len(status['years'])} 年）")
else:
    st.sidebar.error("数据未连接")

meta = cached_meta() if status["data_available"] else {}

years = status.get("years") or [2025]
current_year = years[-1]
year = st.sidebar.selectbox("年份", options=years, index=years.index(current_year))
month = st.sidebar.select_slider("月份", options=list(range(1, 13)), value=7)

ship_labels = {key: f"{SHIP_TYPES[key].name_cn}（{SHIP_TYPES[key].design_speed_kn:.0f} kn）" for key in SHIP_TYPES}
ship_key = st.sidebar.selectbox("船型", options=list(SHIP_TYPES), format_func=lambda k: ship_labels[k])

stat_options = {
    "mean": "mean · 该月典型海况",
    "p95": "p95 · 极端情景",
    "max": "max · 最不利情景",
}
stat = st.sidebar.selectbox("风险统计方式", options=list(stat_options), format_func=lambda k: stat_options[k])

with st.sidebar.expander("航线设置", expanded=True):
    col_a, col_b = st.columns(2)
    start_lon = col_a.number_input("起点经度", value=17.0, min_value=15.0, max_value=25.0, step=0.5)
    start_lat = col_b.number_input("起点纬度", value=-35.0, min_value=-42.0, max_value=-30.0, step=0.5)
    end_lon = col_a.number_input("终点经度", value=24.5, min_value=15.0, max_value=25.0, step=0.5)
    end_lat = col_b.number_input("终点纬度", value=-38.5, min_value=-42.0, max_value=-30.0, step=0.5)
    speed = st.slider("航速 (kn)", min_value=6.0, max_value=30.0,
                      value=float(SHIP_TYPES[ship_key].design_speed_kn), step=0.5)

st.sidebar.divider()
if st.sidebar.button("重新计算（清空缓存）", width="stretch"):
    api.clear_cache()
    st.cache_data.clear()
    st.rerun()

with st.sidebar.expander("数据口径与已知限制", expanded=False):
    for caveat in meta.get("caveats", ["数据未连接"]):
        st.markdown(f"- {caveat}")
    st.markdown("- 风险分级阈值 0.25/0.5/0.75 为规格经验值，需用 AIS/事故样本校准")

# ---------------------------------------------------------------------------
# 主页面
# ---------------------------------------------------------------------------
st.title("CapeSafe 好望角海域极端海浪风险预警")
st.caption(
    "数据：CMEMS WAVERYS 再分析（2016—2025，0.2°，6 小时）｜"
    "算法：B 组逐格点阈值 + 多因子风险指数 + 航线剖面"
)

if data_unavailable(status):
    st.stop()

region = meta.get("region", {})
time_info = meta.get("time", {})
threshold_summary = meta.get("threshold_summary", {})
metric_row([
    ("研究区", f"{region.get('lat_min', 0):.0f}°S—{region.get('lat_max', 0):.0f}°S / {region.get('lon_min', 0):.0f}°E—{region.get('lon_max', 0):.0f}°E"),
    ("网格", f"{region.get('n_lat', 0)} × {region.get('n_lon', 0)}"),
    ("时次", f"{time_info.get('n_time', 0):,}"),
    ("P95 阈值范围", f"{threshold_summary.get('p95_range_m', [0, 0])[0]:.2f}—{threshold_summary.get('p95_range_m', [0, 0])[1]:.2f} m"),
    ("P99 阈值范围", f"{threshold_summary.get('p99_range_m', [0, 0])[0]:.2f}—{threshold_summary.get('p99_range_m', [0, 0])[1]:.2f} m"),
])

tab_monitor, tab_extreme, tab_route, tab_compare = st.tabs(
    ["① 海况监测", "② 极端海况识别", "③ 航线风险", "④ 船型对比"]
)

# ============================== ① 海况监测 ==============================
with tab_monitor:
    field = cached_field(year, month)
    st.subheader(f"{year} 年 {month} 月平均{field['label']}场")
    left, right = st.columns([1.6, 1.0])
    with left:
        fig = field_figure(field["values"], field["lat"], field["lon"],
                           f"{year}-{month:02d} 月平均 {field['label']} ({field['unit']})",
                           cbar_title=f"{field['label']} ({field['unit']})")
        st.plotly_chart(fig, width="stretch")
    with right:
        values = field["values"]
        metric_row([
            ("月内时次数", f"{field['meta']['n_time']}"),
            ("有效海面格点", f"{field['meta']['n_valid_cells']}"),
        ])
        st.metric("月平均波高范围", f"{np.nanmin(values):.2f}—{np.nanmax(values):.2f} m")
        st.metric("海区平均", f"{np.nanmean(values):.2f} m")
        st.info(field["caveat"])
        st.caption("提示：拖动左侧滑块的年份/月份，地图会立即切换（数据已缓存，切换很快）。")

# ============================== ② 极端海况识别 ==============================
with tab_extreme:
    st.subheader("极端海况识别（逐格点局地阈值）")
    q = st.radio("阈值分位数", options=[95, 99], horizontal=True,
                 format_func=lambda v: f"P{v}", index=0)
    extreme = cached_extreme(year, month, q)
    thresholds = cached_thresholds()

    metric_row([
        ("峰值时次", extreme["peak_time"]),
        ("峰值时次极端格点", f"{extreme['n_extreme_cells']}"),
        ("占海面比例", f"{extreme['extreme_frac'] * 100:.1f}%"),
        ("当月事件总数", f"{extreme['n_events']:,}"),
        ("当月曾超阈格点", f"{extreme['n_extreme_cells_month']}"),
    ])

    left, right = st.columns([1.6, 1.0])
    with left:
        fig = field_figure(extreme["peak_field"], extreme["lat"], extreme["lon"],
                           f"{extreme['peak_time']} 有效波高与 P{q} 极端区",
                           cbar_title="Hs (m)")
        add_mask(fig, extreme["mask_peak"], extreme["lat"], extreme["lon"],
                 name=f"Hs > 局地 P{q}")
        st.plotly_chart(fig, width="stretch")
    with right:
        threshold_field = thresholds["thr95"] if q == 95 else thresholds["thr99"]
        fig2 = field_figure(threshold_field, extreme["lat"], extreme["lon"],
                            f"逐格点 P{q} 阈值场", cbar_title=f"P{q} (m)", height=380)
        st.plotly_chart(fig2, width="stretch")
        st.caption(extreme["note"])

    st.markdown(f"**{year}-{month:02d} 超阈次数 Top 10 格点**")
    st.dataframe(pd.DataFrame(extreme["top_cells"]), width="stretch", hide_index=True)

# ============================== ③ 航线风险 ==============================
with tab_route:
    st.subheader("航线风险剖面")
    risk = cached_risk(year, month, ship_key, stat)
    profile = cached_route(year, month, ship_key, stat,
                           start_lon, start_lat, end_lon, end_lat, speed)
    summary = profile["summary"]

    metric_row([
        ("航线全长", f"{summary['total_km']:.1f} km"),
        ("预计航行", f"{summary['total_hours']:.1f} h"),
        ("最大风险", f"{summary['max_risk']:.3f}"),
        ("危险航段", f"{summary['danger_km']:.1f} km"),
        ("危险时长", f"{summary['danger_hours']:.1f} h"),
    ])

    left, right = st.columns([1.15, 1.0])
    with left:
        fig = field_figure(risk["values"], risk["lat"], risk["lon"],
                           f"{SHIP_TYPES[ship_key].name_cn} 风险场（{stat_options[stat]}）",
                           cbar_title="风险指数 R", zmin=0, zmax=1,
                           colorscale=RISK_COLORSCALE, height=560)
        fig.data[0].reversescale = True
        fig.add_trace(go.Scatter(
            x=profile["lon"], y=profile["lat"], mode="lines+markers",
            name="航线", line=dict(color="#111111", width=2),
            marker=dict(size=3, color="#111111"),
            hovertemplate="经度 %{x:.2f}°E<br>纬度 %{y:.2f}°N<extra>航线</extra>",
        ))
        fig.add_trace(go.Scatter(x=[start_lon], y=[start_lat], mode="markers", name="起点",
                                 marker=dict(symbol="circle", size=13, color="#222222")))
        fig.add_trace(go.Scatter(x=[end_lon], y=[end_lat], mode="markers", name="终点",
                                 marker=dict(symbol="star", size=17, color="#222222")))
        st.plotly_chart(fig, width="stretch")
    with right:
        curve = go.Figure()
        curve.add_trace(go.Scatter(
            x=profile["dist_km"], y=profile["risk"], mode="lines", name="沿程风险",
            line=dict(color="#e45756", width=2.4),
            hovertemplate="距离 %{x:.1f} km<br>风险 %{y:.3f}<extra></extra>",
        ))
        for level_value, name in zip([0.25, 0.5, 0.75], RISK_LEVEL_NAMES[1:]):
            curve.add_hline(y=level_value, line_dash="dash", line_color="gray", opacity=0.7,
                            annotation_text=name, annotation_position="right")
        curve.update_layout(title="沿程风险曲线", height=380,
                            xaxis_title="沿航程距离 (km)", yaxis_title="风险指数 R",
                            yaxis_range=[0, 1.02], margin=dict(l=10, r=10, t=48, b=10))
        st.plotly_chart(curve, width="stretch")
        st.info(profile["text"])
        st.caption(profile["note"])

    st.markdown("**沿程节点明细（前 20 个）**")
    st.dataframe(pd.DataFrame({
        "节点": np.arange(profile["lon"].size),
        "经度": np.round(profile["lon"], 2),
        "纬度": np.round(profile["lat"], 2),
        "累计距离_km": np.round(profile["dist_km"], 1),
        "累计时间_h": np.round(profile["time_h"], 2),
        "风险": np.round(profile["risk"], 3),
        "等级": [RISK_LEVEL_NAMES[level] if level >= 0 else "未知" for level in profile["level"]],
    }).head(20), width="stretch", hide_index=True)

# ============================== ④ 船型对比 ==============================
with tab_compare:
    st.subheader("三种船型风险并列对比")
    comparison = cached_compare(year, month, stat, start_lon, start_lat, end_lon, end_lat)
    rows = comparison["rows"]
    name_key = "船型"
    bar = go.Figure()
    bar.add_trace(go.Bar(x=[row[name_key] for row in rows],
                         y=[row["面平均风险"] for row in rows], name="面平均风险",
                         marker_color="#4c78a8"))
    bar.add_trace(go.Bar(x=[row[name_key] for row in rows],
                         y=[row["面最大风险"] for row in rows], name="面最大风险",
                         marker_color="#e45756"))
    bar.update_layout(title=f"{year}-{month:02d} 三船型风险对比（{stat_options[stat]}）",
                      barmode="group", height=380,
                      yaxis_title="风险指数 R", yaxis_range=[0, 1.05],
                      margin=dict(l=10, r=10, t=48, b=10))
    st.plotly_chart(bar, width="stretch")

    st.markdown("**对比明细**")
    st.dataframe(pd.DataFrame(rows), width="stretch", hide_index=True)

    if comparison["profiles"]:
        st.markdown("**同一航线三船型沿程风险曲线**")
        line = go.Figure()
        colors = {"container": "#e45756", "bulk": "#4c78a8", "tanker": "#54a24b"}
        for key, profile in comparison["profiles"].items():
            line.add_trace(go.Scatter(
                x=profile["dist_km"], y=profile["risk"], mode="lines",
                name=SHIP_TYPES[key].name_cn,
                line=dict(color=colors[key], width=2.2),
            ))
        for level_value in (0.25, 0.5, 0.75):
            line.add_hline(y=level_value, line_dash="dash", line_color="gray", opacity=0.6)
        line.update_layout(height=360, xaxis_title="沿航程距离 (km)", yaxis_title="风险指数 R",
                           yaxis_range=[0, 1.02], margin=dict(l=10, r=10, t=30, b=10))
        st.plotly_chart(line, width="stretch")

    st.markdown("**船型参数表**")
    st.dataframe(pd.DataFrame(cached_ships()), width="stretch", hide_index=True)

    st.markdown(f"**{year}-{month:02d} 各船型遭遇周期（Tm02 → Tp≈1.20×Tm02 近似）**")
    st.dataframe(pd.DataFrame(cached_encounter(year, month)), width="stretch", hide_index=True)

# ---------------------------------------------------------------------------
# 页脚
# ---------------------------------------------------------------------------
st.divider()
st.caption(
    "CapeSafe B 组算法预览版 · 算法接口：core/api.py · "
    "数据为 CMEMS WAVERYS 再分析产品，非观测真值；无风场，风险指数按波高+波陡重归一化；"
    "周期仅 Tm02，遭遇周期用 Tp≈1.20×Tm02 经验近似。"
)
