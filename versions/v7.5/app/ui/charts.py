# -*- coding: utf-8 -*-
"""CapeSafe 通用图表：波向—波高玫瑰（参照 PDF 图3 的方向谱/极坐标语言）。

数据全部来自真实月平均场：
* 方向取 ``mwd``（来向，0°=北、顺时针）；
* 波高取 ``swh``；按 16 个方位与 5 档波高（对应 0–8 标准色阶）统计海面格点占比。
"""

from __future__ import annotations

import numpy as np
import plotly.graph_objects as go

from ui.palette import HS_BINS
from ui.theme import get_theme

#: 16 方位中心角（度，0=北，顺时针）
DIRECTION_CENTERS = tuple(i * 22.5 for i in range(16))
DIRECTION_TICKS = (0, 45, 90, 135, 180, 225, 270, 315)
DIRECTION_LABELS = ("0°", "45°", "90°", "135°", "180°", "225°", "270°", "315°")


def wave_rose_legend_html() -> str:
    """波高色带图例（与地图 0–8 标准色对应），供玫瑰图下方使用。"""
    items = []
    for low, high, color in HS_BINS:
        label = f"≥{low:.0f} m" if high >= 16.0 else f"{low:.0f}–{high:.0f} m"
        items.append(
            f'<span class="cs-rose-key"><i style="background:{color}" aria-hidden="true"></i>{label}</span>'
        )
    return f'<div class="cs-rose-legend" role="group" aria-label="波高色带图例">{"".join(items)}</div>'


def wave_rose_figure(
    swh: np.ndarray,
    mwd: np.ndarray,
    *,
    height: int = 360,
    show_legend: bool = False,
    compact: bool = False,
) -> go.Figure:
    """把月平均有效波高与波向合成一张“波向—波高玫瑰”。

    径向为该方向海面格点占全部有效海面格点的百分比；颜色分箱与 0–8 标准色阶
    一致，便于与地图上的波高颜色对应阅读。
    """
    th = get_theme()
    chart = th["chart"]
    swh = np.asarray(swh, dtype=float)
    mwd = np.asarray(mwd, dtype=float)
    valid = np.isfinite(swh) & np.isfinite(mwd)
    total = int(valid.sum())

    figure = go.Figure()
    if total == 0:
        figure.add_annotation(
            text="该月无有效波向数据",
            xref="paper",
            yref="paper",
            x=0.5,
            y=0.5,
            showarrow=False,
            font={"size": 12, "color": th["colors"]["muted"]},
        )
        figure.update_layout(
            height=height,
            margin={"l": 8, "r": 8, "t": 8, "b": 8},
            paper_bgcolor="rgba(0,0,0,0)",
            plot_bgcolor="rgba(0,0,0,0)",
            polar={"bgcolor": "rgba(0,0,0,0)"},
        )
        return figure

    directions = np.mod(mwd[valid] + 11.25, 360.0)
    bin_index = np.floor(directions / 22.5).astype(int) % 16
    hs_values = swh[valid]

    max_pct = 0.0
    band_traces: list[go.Barpolar] = []
    for low, high, color in HS_BINS:
        if high >= 16.0:
            in_band = hs_values >= low
            label = f"≥{low:.0f} m"
        else:
            in_band = (hs_values >= low) & (hs_values < high)
            label = f"{low:.0f}–{high:.0f} m"
        counts = np.bincount(bin_index[in_band], minlength=16).astype(float)
        percentages = counts / total * 100.0
        max_pct = max(max_pct, float(percentages.max()))
        band_traces.append(
            go.Barpolar(
                r=percentages,
                theta=list(DIRECTION_CENTERS),
                name=label,
                marker={
                    "color": color,
                    "line": {"color": th["colors"]["card"], "width": 0.4},
                },
                opacity=0.96,
                hovertemplate=(
                    "来向 %{theta:.1f}°<br>"
                    f"波高 {label}<br>"
                    "占海面格点 %{r:.1f}%<extra></extra>"
                ),
            )
        )

    # 径向刻度：取整到 5%/10%，至少 10%
    if max_pct <= 10:
        rmax, step = 10.0, 2.5
    elif max_pct <= 20:
        rmax, step = 20.0, 5.0
    elif max_pct <= 30:
        rmax, step = 30.0, 10.0
    else:
        step = 10.0
        rmax = float(np.ceil(max_pct / step) * step)
    radial_ticks = [round(v, 1) for v in np.arange(step, rmax + 1e-6, step)]

    for trace in band_traces:
        figure.add_trace(trace)

    figure.update_layout(
        height=height,
        margin={"l": 10, "r": 10, "t": 18, "b": 34 if show_legend else 16},
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font={"family": th["fonts"]["sans"], "size": 10, "color": th["colors"]["muted"]},
        showlegend=show_legend,
        legend={
            "orientation": "h",
            "yanchor": "top",
            "y": -0.02,
            "xanchor": "center",
            "x": 0.5,
            "font": {"size": 10, "color": th["colors"]["muted"]},
            "itemwidth": 34,
            "itemsizing": "constant",
            "bgcolor": "rgba(0,0,0,0)",
            "traceorder": "normal",
        },
        polar={
            "bgcolor": "rgba(0,0,0,0)",
            "barmode": "stack",
            "bargap": 0.08,
            "angularaxis": {
                "direction": "clockwise",
                "rotation": 90,
                "tickvals": list(DIRECTION_TICKS),
                "ticktext": list(DIRECTION_LABELS),
                "gridcolor": chart["grid"],
                "linecolor": chart["grid"],
                "tickfont": {"size": 10, "color": th["colors"]["muted"]},
                "showline": False,
            },
            "radialaxis": {
                "range": [0, rmax],
                "tickvals": radial_ticks,
                "ticktext": [f"{v:.0f}%" if float(v).is_integer() else f"{v:.1f}%" for v in radial_ticks],
                "gridcolor": chart["grid"],
                "linecolor": "rgba(0,0,0,0)",
                "angle": 40,
                "tickangle": 0,
                "tickfont": {"size": 9, "color": th["colors"]["muted"]},
                "showline": False,
                "ticks": "",
            },
        },
        hoverlabel={
            "bgcolor": th["map"]["hover_bg"],
            "bordercolor": th["map"]["hover_bg"],
            "font": {"family": th["fonts"]["sans"], "size": 12, "color": th["map"]["hover_fg"]},
            "align": "left",
        },
    )
    return figure
