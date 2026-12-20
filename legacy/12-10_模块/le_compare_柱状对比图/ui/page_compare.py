"""船型风险对比页。

在同一航线、同一海况下，只切换船型，比较集装箱船、散货船和油轮的风险指数。
船型与船型敏感度来自 :mod:`core.ships`，场景、风险模型和等级阈值来自
:mod:`core.risk`，本页只负责选择场景、调用模型和绘图。

柱子颜色由 :data:`core.risk.RISK_GRADES` 中的风险等级颜色决定：
绿 = 低风险、黄 = 中风险、橙 = 较高风险、红 = 高风险。
y 轴固定为 0—1，柱顶显示两位小数的风险指数。
"""

from __future__ import annotations

from dataclasses import dataclass

import plotly.graph_objects as go
import streamlit as st

from core.risk import (
    DEFAULT_ROUTE,
    DEFAULT_SEA_STATE,
    RISK_GRADES,
    ROUTE_BY_CODE,
    SEA_STATE_BY_CODE,
    RiskGrade,
    Route,
    SeaState,
    evaluate_risk,
    grade_for,
)
from core.ships import SHIP_TYPES, ShipType

CHART_KEY = "compare_ship_risk_chart"
GRID_COLOR = "rgba(120, 120, 120, 0.18)"
PLOT_HEIGHT = 430


@dataclass(frozen=True, slots=True)
class _ShipRisk:
    """一种船型在当前场景下的风险结果。"""

    ship: ShipType
    index: float
    grade: RiskGrade


def _collect_risks(route: Route, sea_state: SeaState) -> tuple[_ShipRisk, ...]:
    """固定航线与海况，逐一计算三种船型的风险指数。"""
    risks: list[_ShipRisk] = []
    for ship in SHIP_TYPES:
        index = evaluate_risk(ship, route, sea_state)
        risks.append(_ShipRisk(ship=ship, index=index, grade=grade_for(index)))
    return tuple(risks)


def _make_compare_figure(risks: tuple[_ShipRisk, ...]) -> go.Figure:
    """构建三船型并列柱状图，柱色按风险等级、柱顶标注指数。"""
    ship_names = [item.ship.name for item in risks]
    values = [item.index for item in risks]
    colors = [item.grade.color for item in risks]

    figure = go.Figure(
        go.Bar(
            x=ship_names,
            y=values,
            marker={"color": colors, "line": {"width": 0}},
            width=0.54,
            text=[f"{value:.2f}" for value in values],
            textposition="outside",
            cliponaxis=False,
            customdata=[
                [item.grade.label, item.grade.range_label, item.ship.description]
                for item in risks
            ],
            hovertemplate=(
                "<b>%{x}</b><br>"
                "风险指数 %{y:.3f}<br>"
                "风险等级 %{customdata[0]}（%{customdata[1]}）<br>"
                "%{customdata[2]}"
                "<extra></extra>"
            ),
            showlegend=False,
        )
    )

    # 用不可见的图例项解释柱子颜色；悬停信息只保留在柱子上。
    for grade in RISK_GRADES:
        figure.add_trace(
            go.Scatter(
                x=[None],
                y=[None],
                mode="markers",
                marker={"symbol": "square", "size": 11, "color": grade.color},
                name=grade.label,
                hoverinfo="skip",
                showlegend=True,
            )
        )

    figure.update_layout(
        height=PLOT_HEIGHT,
        margin={"l": 64, "r": 28, "t": 84, "b": 56},
        bargap=0.42,
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        hovermode="closest",
        showlegend=True,
        legend={
            "orientation": "h",
            "yanchor": "bottom",
            "y": 1.02,
            "xanchor": "left",
            "x": 0.0,
            "itemclick": False,
            "itemdoubleclick": False,
            "font": {"size": 12},
        },
        xaxis={
            "title": {"text": "船型"},
            "showgrid": False,
            "zeroline": False,
            "tickfont": {"size": 13},
        },
        yaxis={
            "title": {"text": "风险指数（0—1）"},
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


def render() -> None:
    """页面入口：选择航线与海况，绘制三种船型的风险指数柱状图。"""
    st.title("船型风险对比")
    st.caption(
        "固定同一条航线与同一海况，只改变船型，比较三种船型的风险指数。"
        "风险指数越高，表示该船型在当前场景下的相对风险越大。"
    )

    if not SHIP_TYPES:
        st.warning("core.ships 中没有可用的船型数据。", title="没有船型")
        return

    with st.container(horizontal=True, vertical_alignment="bottom"):
        route_code = (
            st.segmented_control(
                "航线",
                options=tuple(ROUTE_BY_CODE),
                default=DEFAULT_ROUTE.code,
                format_func=lambda code: ROUTE_BY_CODE[code].name,
                required=True,
                key="compare_route",
                width="stretch",
                help="三种船型固定使用同一条航线。",
            )
            or DEFAULT_ROUTE.code
        )
        sea_state_code = (
            st.segmented_control(
                "海况",
                options=tuple(SEA_STATE_BY_CODE),
                default=DEFAULT_SEA_STATE.code,
                format_func=lambda code: SEA_STATE_BY_CODE[code].name,
                required=True,
                key="compare_sea_state",
                width="stretch",
                help="三种船型固定使用同一种海况。",
            )
            or DEFAULT_SEA_STATE.code
        )

    route = ROUTE_BY_CODE[route_code]
    sea_state = SEA_STATE_BY_CODE[sea_state_code]

    st.caption(
        f"当前场景：{route.name}（暴露航段占比 {route.exposure:.0%}）；"
        f"{sea_state.name}海况（有效波高 {sea_state.wave_height_m:.1f} m，"
        f"风速 {sea_state.wind_speed_kn:.0f} kn）。"
    )

    try:
        risks = _collect_risks(route, sea_state)
    except (TypeError, ValueError) as exc:
        st.error(f"风险指数计算失败：{exc}", title="无法计算结果")
        return

    highest = max(risks, key=lambda item: item.index)
    readings = "，".join(
        f"{item.ship.name} {item.index:.2f}（{item.grade.label}）" for item in risks
    )

    with st.container(border=True):
        st.subheader("风险指数对比")
        st.caption(
            f"{route.name} · {sea_state.name}海况 · 仅船型不同；"
            "柱顶数字为风险指数，颜色表示风险等级。"
        )
        st.plotly_chart(
            _make_compare_figure(risks),
            key=CHART_KEY,
            alt=(
                f"{route.name}、{sea_state.name}海况下三种船型的风险指数对比："
                f"{readings}；{highest.ship.name}最高。"
            ),
        )
        st.caption(
            "当前场景下 "
            f"{highest.ship.name} 风险最高（{highest.index:.2f}，"
            f"{highest.grade.label}）。"
        )

    st.caption(
        "颜色口径："
        + "；".join(
            f"{grade.label} {grade.range_label}" for grade in RISK_GRADES
        )
        + "。"
    )

    with st.expander("计算口径与数据来源"):
        st.markdown(
            "**风险指数** = 海况压力 × 航线暴露修正 × 船型敏感度。"
            "海况压力按有效波高和风速分别归一化后加权；航线暴露修正随暴露航段"
            "占比上升；船型敏感度由船型定义给出。"
        )
        st.markdown(
            "**等级阈值**："
            + "；".join(
                f"{grade.label} {grade.range_label}" for grade in RISK_GRADES
            )
            + "（最后一档含 1.0）。"
        )
        st.markdown(
            "- 船型、船型说明与敏感度：`core.ships`\n"
            "- 航线/海况场景、风险模型与等级阈值：`core.risk`"
        )
        st.caption(
            "当前使用可解释的演示权重；正式业务可将 core.risk 中的模型替换为"
            "标定后的业务模型，页面与绘图逻辑无需改动。"
        )
