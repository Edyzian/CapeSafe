"""航线风险页：把起终点航线叠加到海况热力图上，并绘制沿程距离-风险曲线。

页面参数
--------
侧边栏选择船型与航速，主区域填写起点和终点的经纬度；点击“计算”后调用
``core.route.route_profile(...)``，取回沿程距离数组和风险数组。

绘制分上下两部分：

1. 上层：海况背景热力图（``core.data.load_field`` 的月均有效波高）叠加航线；
2. 下层：沿程距离-风险折线，y 轴固定为 0—1。

所有可预期的输入/数据问题都用页面提示处理，不向用户抛出 traceback。
"""

from __future__ import annotations

import inspect
from dataclasses import dataclass
from typing import Any

import numpy as np
import plotly.graph_objects as go
import streamlit as st

SHIP_TYPES = ("集装箱船", "散货船", "油轮")
SPEED_MIN_KNOTS = 10
SPEED_MAX_KNOTS = 25
SPEED_DEFAULT_KNOTS = 15

DEFAULT_SEA_STATE_YEAR = 2025
DEFAULT_SEA_STATE_MONTH = 1
SEA_STATE_YEAR_MIN = 2016
SEA_STATE_YEAR_MAX = 2025
STUDY_LON_RANGE = (15.0, 25.0)
STUDY_LAT_RANGE = (-42.0, -30.0)

# number_input 允许的全球经纬度范围；海况底图本身仍只覆盖研究海域。
LON_MIN, LON_MAX = -180.0, 180.0
LAT_MIN, LAT_MAX = -90.0, 90.0

RESULT_KEY = "route_page_result"
GRID_COLOR = "rgba(120, 120, 120, 0.18)"
ROUTE_COLOR = "#f97316"


@dataclass(frozen=True)
class SeaState:
    """页面绘制背景所需的一片月均海况场。"""

    year: int
    month: int
    lat: np.ndarray
    lon: np.ndarray
    swh: np.ndarray


@dataclass(frozen=True)
class RouteRequest:
    """一次航线计算使用的全部输入。"""

    start_lon: float
    start_lat: float
    end_lon: float
    end_lat: float
    ship_type: str
    speed_knots: int


@dataclass(frozen=True)
class RouteResult:
    """core.route.route_profile 返回并整理后的沿程剖面。"""

    request: RouteRequest
    distances: np.ndarray
    risks: np.ndarray


def _background_period() -> tuple[int, int]:
    """读取海况监测页当前年月；没有该页时回退到预置年月。"""
    try:
        year = int(st.session_state.get("map_year", DEFAULT_SEA_STATE_YEAR))
        month = int(st.session_state.get("map_month", DEFAULT_SEA_STATE_MONTH))
    except (TypeError, ValueError):
        year, month = DEFAULT_SEA_STATE_YEAR, DEFAULT_SEA_STATE_MONTH

    if not SEA_STATE_YEAR_MIN <= year <= SEA_STATE_YEAR_MAX:
        year = DEFAULT_SEA_STATE_YEAR
    if not 1 <= month <= 12:
        month = DEFAULT_SEA_STATE_MONTH
    return year, month


@st.cache_data(show_spinner=False)
def _load_sea_state(year: int, month: int) -> SeaState:
    """读取一个月的有效波高场；同时兼容 (lat, lon, values) 与 DataArray。"""
    from core.data import load_field

    loaded = load_field(year, month, var="swh")
    if isinstance(loaded, (tuple, list)) and len(loaded) == 3:
        lat, lon, values = loaded
    else:
        # 兼容项目计划书里写的 DataArray 返回值。
        lat = loaded["latitude"].values
        lon = loaded["longitude"].values
        values = loaded.values

    lat = np.asarray(lat, dtype=float).reshape(-1)
    lon = np.asarray(lon, dtype=float).reshape(-1)
    swh = np.asarray(values, dtype=float)
    if swh.ndim != 2 or swh.shape != (lat.size, lon.size):
        raise ValueError(
            f"海况场形状 {swh.shape} 与经纬度轴 {(lat.size, lon.size)} 不一致"
        )
    if lat.size < 2 or lon.size < 2:
        raise ValueError("海况经纬度轴至少需要两个格点")
    if not np.isfinite(lat).all() or not np.isfinite(lon).all():
        raise ValueError("海况经纬度轴包含无效值")
    return SeaState(year=year, month=month, lat=lat, lon=lon, swh=swh)


def _try_load_sea_state(year: int, month: int) -> tuple[SeaState | None, str | None]:
    """加载海况背景；失败时返回可展示的说明，而不是中断页面。"""
    try:
        return _load_sea_state(year, month), None
    except ModuleNotFoundError:
        return None, "未找到 core.data 数据模块，暂不显示海况背景。"
    except Exception as exc:  # 数据缺失、路径含中文等都属于可降级问题
        return None, f"海况背景未加载：{exc}"


def _ship_parameter_name(profile: Any) -> str | None:
    """找出 route_profile 接收船型的参数名，兼容只接收五个位置参数的旧接口。"""
    try:
        parameters = inspect.signature(profile).parameters
    except (TypeError, ValueError):
        return None

    for name in ("ship_type", "ship", "vessel_type"):
        if name in parameters:
            return name
    if any(
        parameter.kind is inspect.Parameter.VAR_KEYWORD
        for parameter in parameters.values()
    ):
        return "ship_type"
    return None


def _normalise_profile(raw: Any) -> tuple[np.ndarray, np.ndarray]:
    """校验 route_profile 返回值，并整理成同长度的两个一维数组。"""
    try:
        distances_raw, risks_raw = raw
    except (TypeError, ValueError):
        raise ValueError("route_profile 应返回（沿程距离数组, 风险数组）") from None

    distances = np.ma.filled(
        np.ma.asarray(distances_raw, dtype=float), np.nan
    ).reshape(-1)
    risks = np.ma.filled(np.ma.asarray(risks_raw, dtype=float), np.nan).reshape(-1)

    if distances.size != risks.size:
        raise ValueError(
            f"距离数组长度 {distances.size} 与风险数组长度 {risks.size} 不一致"
        )

    finite_distances = np.isfinite(distances)
    distances = distances[finite_distances]
    risks = risks[finite_distances]
    risks = np.where(np.isfinite(risks), risks, np.nan)
    if distances.size < 2:
        raise ValueError("航线至少需要两个有效距离节点")
    if not np.isfinite(risks).any():
        raise ValueError("风险数组没有可用于绘图的数值")

    # 沿程距离理论上单调递增；万一核心模块返回乱序，按距离稳定排序后绘图。
    order = np.argsort(distances, kind="stable")
    return distances[order], risks[order]


def _call_route_profile(request: RouteRequest) -> tuple[np.ndarray, np.ndarray]:
    """按项目的 route_profile 接口计算剖面，并在核心支持时传入船型。"""
    from core.route import route_profile

    ship_parameter = _ship_parameter_name(route_profile)
    if ship_parameter is None:
        raw = route_profile(
            request.start_lon,
            request.start_lat,
            request.end_lon,
            request.end_lat,
            request.speed_knots,
        )
    else:
        raw = route_profile(
            request.start_lon,
            request.start_lat,
            request.end_lon,
            request.end_lat,
            request.speed_knots,
            **{ship_parameter: request.ship_type},
        )
    return _normalise_profile(raw)


def _plot_ranges(
    sea_state: SeaState | None,
    request: RouteRequest,
) -> tuple[list[float], list[float]]:
    """让地图范围同时包住海况场和航线起终点。"""
    longitudes = [request.start_lon, request.end_lon]
    latitudes = [request.start_lat, request.end_lat]
    if sea_state is not None:
        longitudes.extend(
            [float(np.nanmin(sea_state.lon)), float(np.nanmax(sea_state.lon))]
        )
        latitudes.extend(
            [float(np.nanmin(sea_state.lat)), float(np.nanmax(sea_state.lat))]
        )

    lon_span = max(longitudes) - min(longitudes)
    lat_span = max(latitudes) - min(latitudes)
    lon_pad = max(0.35, lon_span * 0.08)
    lat_pad = max(0.35, lat_span * 0.08)
    return (
        [min(longitudes) - lon_pad, max(longitudes) + lon_pad],
        [min(latitudes) - lat_pad, max(latitudes) + lat_pad],
    )


def _make_route_figure(
    sea_state: SeaState | None,
    result: RouteResult,
    background_year: int,
    background_month: int,
) -> go.Figure:
    """构建海况热力图 + 两点航线的上层图。"""
    request = result.request
    figure = go.Figure()

    if sea_state is not None:
        figure.add_trace(
            go.Heatmap(
                z=sea_state.swh,
                x=sea_state.lon,
                y=sea_state.lat,
                colorscale="Viridis",
                colorbar={
                    "title": {"text": "有效波高 (m)"},
                    "thickness": 14,
                    "len": 0.9,
                },
                hovertemplate=(
                    "经度 %{x:.2f}°E<br>"
                    "纬度 %{y:.2f}°<br>"
                    "月均有效波高 %{z:.2f} m<extra></extra>"
                ),
                connectgaps=False,
                hoverongaps=False,
                zsmooth=False,
                name="海况背景",
                showlegend=False,
            )
        )

    route_longitudes = [request.start_lon, request.end_lon]
    route_latitudes = [request.start_lat, request.end_lat]
    figure.add_trace(
        go.Scatter(
            x=route_longitudes,
            y=route_latitudes,
            mode="lines",
            line={"color": ROUTE_COLOR, "width": 4},
            name="航线",
            hovertemplate=(
                "航线<br>经度 %{x:.2f}°E<br>纬度 %{y:.2f}°<extra></extra>"
            ),
        )
    )
    figure.add_trace(
        go.Scatter(
            x=route_longitudes,
            y=route_latitudes,
            mode="markers+text",
            marker={
                "size": [12, 13],
                "symbol": ["circle", "diamond"],
                "color": ["#16a34a", "#dc2626"],
                "line": {"color": "#ffffff", "width": 1.5},
            },
            text=["起点", "终点"],
            textposition="top center",
            textfont={"size": 12},
            hovertemplate=(
                "<b>%{text}</b><br>经度 %{x:.2f}°E<br>"
                "纬度 %{y:.2f}°<extra></extra>"
            ),
            name="起终点",
            showlegend=False,
        )
    )

    x_range, y_range = _plot_ranges(sea_state, request)
    figure.update_layout(
        title={
            "text": (
                f"{request.ship_type} · {request.speed_knots} 节 · 航线与海况"
                f"（{background_year} 年 {background_month} 月）"
            ),
            "x": 0.01,
            "xanchor": "left",
            "font": {"size": 16},
        },
        height=520,
        margin={
            "l": 64,
            "r": 92 if sea_state is not None else 32,
            "t": 64,
            "b": 56,
        },
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        hovermode="closest",
        legend={
            "orientation": "h",
            "yanchor": "bottom",
            "y": 1.02,
            "xanchor": "right",
            "x": 1.0,
        },
        xaxis={
            "title": "经度 (°E)",
            "range": x_range,
            "showgrid": True,
            "gridcolor": GRID_COLOR,
            "zeroline": False,
        },
        yaxis={
            "title": "纬度 (°)",
            "range": y_range,
            "showgrid": True,
            "gridcolor": GRID_COLOR,
            "zeroline": False,
        },
    )
    return figure


def _make_risk_figure(result: RouteResult) -> go.Figure:
    """构建沿程距离-风险折线，y 轴严格固定为 0—1。"""
    request = result.request
    finite_risks = result.risks[np.isfinite(result.risks)]
    peak_index = int(np.nanargmax(result.risks))

    figure = go.Figure()
    figure.add_trace(
        go.Scatter(
            x=result.distances,
            y=result.risks,
            mode="lines",
            name="沿程风险",
            line={"color": "#2563eb", "width": 2.6},
            fill="tozeroy",
            fillcolor="rgba(37, 99, 235, 0.12)",
            connectgaps=False,
            hovertemplate=(
                "沿程距离 %{x:.2f}<br>风险指数 %{y:.3f}<extra></extra>"
            ),
        )
    )
    figure.add_trace(
        go.Scatter(
            x=[result.distances[peak_index]],
            y=[result.risks[peak_index]],
            mode="markers",
            marker={
                "size": 10,
                "color": "#dc2626",
                "line": {"color": "#ffffff", "width": 1.5},
            },
            name="峰值风险",
            hovertemplate=(
                "峰值风险 %{y:.3f}<br>沿程距离 %{x:.2f}<extra></extra>"
            ),
        )
    )

    figure.update_layout(
        title={
            "text": (
                f"{request.ship_type} · {request.speed_knots} 节 · "
                f"距离-风险折线（峰值 {float(finite_risks.max()):.2f}）"
            ),
            "x": 0.01,
            "xanchor": "left",
            "font": {"size": 16},
        },
        height=360,
        margin={"l": 64, "r": 24, "t": 64, "b": 56},
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        hovermode="closest",
        legend={
            "orientation": "h",
            "yanchor": "bottom",
            "y": 1.02,
            "xanchor": "right",
            "x": 1.0,
        },
        xaxis={
            "title": "沿程距离",
            "rangemode": "tozero",
            "showgrid": True,
            "gridcolor": GRID_COLOR,
            "zeroline": False,
        },
        yaxis={
            "title": "风险指数（0—1）",
            "range": [0.0, 1.0],
            "tick0": 0.0,
            "dtick": 0.2,
            "tickformat": ".1f",
            "showgrid": True,
            "gridcolor": GRID_COLOR,
            "zeroline": False,
        },
    )
    return figure


def _result_is_current(
    result: RouteResult,
    start_lon: float | None,
    start_lat: float | None,
    end_lon: float | None,
    end_lat: float | None,
    ship_type: str,
    speed_knots: int,
) -> bool:
    """判断当前表单是否仍与上次计算结果一致。"""
    values = (start_lon, start_lat, end_lon, end_lat)
    if any(value is None for value in values):
        return False
    request = result.request
    coordinates = (
        (float(start_lon), request.start_lon),
        (float(start_lat), request.start_lat),
        (float(end_lon), request.end_lon),
        (float(end_lat), request.end_lat),
    )
    return (
        all(np.isclose(left, right, atol=1e-9) for left, right in coordinates)
        and ship_type == request.ship_type
        and speed_knots == request.speed_knots
    )


def render() -> None:
    """页面入口：收集航线输入，调用核心模块并绘制两张图。"""
    st.title("航线风险")
    st.caption(
        "选择船型和航速，输入起点与终点的经纬度，点击“计算”生成"
        "航线与沿程风险曲线。研究海域约为 15—25°E、30—42°S。"
    )

    with st.sidebar:
        st.subheader("航行参数")
        ship_type = st.selectbox(
            "船型",
            SHIP_TYPES,
            index=0,
            key="route_ship_type",
            help="船型会传入支持该参数的核心风险模型。",
        )
        speed_knots = st.slider(
            "航速（节）",
            SPEED_MIN_KNOTS,
            SPEED_MAX_KNOTS,
            SPEED_DEFAULT_KNOTS,
            step=1,
            key="route_speed_knots",
            help="航速范围 10—25 节。",
        )
        st.divider()
        st.caption("研究海域：好望角外海，15—25°E、30—42°S。")

    with st.container(border=True):
        st.subheader("起终点")
        input_columns = st.columns(4)
        with input_columns[0]:
            start_lon = st.number_input(
                "起点经度（°E）",
                min_value=LON_MIN,
                max_value=LON_MAX,
                value=None,
                step=0.1,
                format="%.2f",
                placeholder="如 18.50",
                help="研究海域约为 15—25°E。",
                key="route_start_lon",
            )
        with input_columns[1]:
            start_lat = st.number_input(
                "起点纬度（°）",
                min_value=LAT_MIN,
                max_value=LAT_MAX,
                value=None,
                step=0.1,
                format="%.2f",
                placeholder="如 -34.80",
                help="南纬为负值，研究海域约为 -42—-30°。",
                key="route_start_lat",
            )
        with input_columns[2]:
            end_lon = st.number_input(
                "终点经度（°E）",
                min_value=LON_MIN,
                max_value=LON_MAX,
                value=None,
                step=0.1,
                format="%.2f",
                placeholder="如 20.00",
                help="研究海域约为 15—25°E。",
                key="route_end_lon",
            )
        with input_columns[3]:
            end_lat = st.number_input(
                "终点纬度（°）",
                min_value=LAT_MIN,
                max_value=LAT_MAX,
                value=None,
                step=0.1,
                format="%.2f",
                placeholder="如 -32.50",
                help="南纬为负值，研究海域约为 -42—-30°。",
                key="route_end_lat",
            )
        clicked = st.button(
            "计算",
            type="primary",
            icon=":material/route:",
            width="stretch",
            key="route_calculate",
        )

    if clicked:
        missing_labels = [
            label
            for label, value in (
                ("起点经度", start_lon),
                ("起点纬度", start_lat),
                ("终点经度", end_lon),
                ("终点纬度", end_lat),
            )
            if value is None
        ]
        if missing_labels:
            st.warning(
                f"请先填写：{'、'.join(missing_labels)}。",
                title="缺少坐标",
                icon=":material/edit_location:",
            )
        elif np.isclose(float(start_lon), float(end_lon), atol=1e-9) and np.isclose(
            float(start_lat), float(end_lat), atol=1e-9
        ):
            st.warning(
                "起点和终点不能是同一个位置，请修改坐标。",
                title="坐标无效",
                icon=":material/wrong_location:",
            )
        else:
            request = RouteRequest(
                start_lon=float(start_lon),
                start_lat=float(start_lat),
                end_lon=float(end_lon),
                end_lat=float(end_lat),
                ship_type=ship_type,
                speed_knots=int(speed_knots),
            )
            st.session_state.pop(RESULT_KEY, None)
            try:
                with st.spinner("正在计算沿程风险…"):
                    distances, risks = _call_route_profile(request)
            except ModuleNotFoundError:
                st.error(
                    "未找到 core.route 模块，暂时无法计算航线。"
                    "请确认核心算法模块已接入项目。",
                    title="核心模块未就绪",
                    icon=":material/extension_off:",
                )
            except Exception as exc:
                st.error(
                    f"航线计算失败：{exc}",
                    title="无法计算结果",
                    icon=":material/error:",
                )
            else:
                st.session_state[RESULT_KEY] = RouteResult(
                    request=request,
                    distances=distances,
                    risks=risks,
                )

    result = st.session_state.get(RESULT_KEY)
    if not isinstance(result, RouteResult):
        if not clicked:
            st.info(
                "填写起点和终点坐标后，点击“计算”生成航线与沿程风险曲线。",
                title="等待输入",
                icon=":material/edit_location:",
            )
        return

    background_year, background_month = _background_period()
    sea_state, sea_state_note = _try_load_sea_state(
        background_year, background_month
    )

    if not _result_is_current(
        result,
        start_lon,
        start_lat,
        end_lon,
        end_lat,
        ship_type,
        int(speed_knots),
    ):
        st.info(
            "输入或航行参数已修改；下方仍显示上一次计算的结果，"
            "请重新点击“计算”更新。",
            title="参数已变更",
            icon=":material/update:",
        )

    st.divider()
    st.subheader("航线与海况")
    if sea_state_note is not None:
        st.caption(sea_state_note)

    st.plotly_chart(
        _make_route_figure(
            sea_state,
            result,
            background_year,
            background_month,
        ),
        key="route_map_chart",
        alt=(
            f"{result.request.ship_type}以 {result.request.speed_knots} 节从"
            f"（{result.request.start_lon:.2f}°E，{result.request.start_lat:.2f}°）"
            f"到（{result.request.end_lon:.2f}°E，{result.request.end_lat:.2f}°）"
            "的航线"
            + ("，叠加在海况热力背景上" if sea_state is not None else "，当前无海况背景")
        ),
    )
    if sea_state is not None:
        st.caption(
            f"背景为 {background_year} 年 {background_month} 月月均有效波高"
            "（core.data.load_field），橙线为航线；"
            f"起终点所在区域约为 {STUDY_LON_RANGE[0]:g}—{STUDY_LON_RANGE[1]:g}°E、"
            f"{abs(STUDY_LAT_RANGE[0]):g}—{abs(STUDY_LAT_RANGE[1]):g}°S。"
        )
    else:
        st.caption(
            "当前只有航线叠加层；接入 core.data 的数据读取模块后，"
            "上方会自动出现海况热力背景。"
        )

    st.subheader("距离-风险折线")
    peak_risk = float(np.nanmax(result.risks))
    mean_risk = float(np.nanmean(result.risks))
    st.plotly_chart(
        _make_risk_figure(result),
        key="route_risk_chart",
        alt=(
            f"{result.request.ship_type}以 {result.request.speed_knots} 节航行时的"
            f"沿程风险曲线，峰值风险 {peak_risk:.2f}，平均风险 {mean_risk:.2f}"
        ),
    )
    st.caption(
        f"y 轴固定为 0—1；共 {int(np.isfinite(result.risks).sum())} 个有效风险节点，"
        f"峰值风险 {peak_risk:.2f}，平均风险 {mean_risk:.2f}。"
    )
    if peak_risk > 1.0 or float(np.nanmin(result.risks)) < 0.0:
        st.caption(
            "注意：核心模块返回的风险值有超出 0—1 的部分，"
            "超出坐标轴范围的部分会被裁掉。"
        )
