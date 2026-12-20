# -*- coding: utf-8 -*-
"""v7.3 航线与优化图表：方向谱圆形图与遭遇风险方位玫瑰（随主题动态取色）。"""

from __future__ import annotations

import numpy as np
import plotly.graph_objects as go

from ui.theme import get_theme

SPECTRUM_SCALE = [
    [0.00, "#071d30"],
    [0.18, "#0d3d50"],
    [0.36, "#0e7490"],
    [0.52, "#2dd4bf"],
    [0.66, "#84cc16"],
    [0.80, "#facc15"],
    [0.92, "#fb923c"],
    [1.00, "#ef4444"],
]

ROSE_SCALE = [
    [0.00, "#10b981"],
    [0.35, "#facc15"],
    [0.65, "#fb923c"],
    [1.00, "#ef4444"],
]

PERIOD_RINGS = (5.0, 10.0, 15.0, 20.0, 25.0)


def spectrum_figure(spec: dict, *, height: int = 440, title_annotations: bool = True) -> go.Figure:
    """把方向谱画在笛卡尔圆盘上：圆形热图 + 极坐标网格 + 对数色标。"""
    colors = get_theme()["colors"]
    font_family = get_theme()["fonts"]["sans"]
    axis = np.asarray(spec["x"], dtype=float)
    t_max = float(spec["t_max"])
    figure = go.Figure()
    figure.add_trace(
        go.Heatmap(
            x=axis,
            y=axis,
            z=np.asarray(spec["z"], dtype=float),
            colorscale=SPECTRUM_SCALE,
            zmin=-3.0,
            zmax=0.0,
            zsmooth="best",
            connectgaps=False,
            showscale=True,
            colorbar={
                "title": {"text": "相对能量", "font": {"size": 10.5, "color": colors["ink_soft"]}},
                "tickvals": [-3, -2, -1, 0],
                "ticktext": ["0.001", "0.01", "0.1", "1"],
                "thickness": 11,
                "len": 0.82,
                "outlinewidth": 0,
                "bgcolor": "rgba(0,0,0,0)",
                "tickfont": {"size": 9.5, "color": colors["ink_soft"]},
            },
            hovertemplate="x %{x:.2f} / y %{y:.2f}<br>log₁₀ 相对能量 %{z:.2f}<extra></extra>",
        )
    )

    # 等周期圆环
    circle = np.linspace(0.0, 2.0 * np.pi, 181)
    ring_x, ring_y = np.cos(circle), np.sin(circle)
    for period in PERIOD_RINGS:
        radius = float(period) / t_max
        if radius <= 0 or radius > 1.0:
            continue
        figure.add_trace(
            go.Scatter(
                x=ring_x * radius,
                y=ring_y * radius,
                mode="lines",
                line={"color": "rgba(150, 205, 235, 0.30)", "width": 1, "dash": "dot"},
                hoverinfo="skip",
                showlegend=False,
            )
        )
    # 外圈
    figure.add_trace(
        go.Scatter(
            x=ring_x,
            y=ring_y,
            mode="lines",
            line={"color": "rgba(150, 215, 240, 0.55)", "width": 1.4},
            hoverinfo="skip",
            showlegend=False,
        )
    )
    # 方位辐条
    for angle in range(0, 360, 30):
        rad = np.radians(angle)
        figure.add_trace(
            go.Scatter(
                x=[-np.sin(rad), np.sin(rad)],
                y=[-np.cos(rad), np.cos(rad)],
                mode="lines",
                line={"color": "rgba(150, 205, 235, 0.22)", "width": 1},
                hoverinfo="skip",
                showlegend=False,
            )
        )

    # 外圈角度文字（N / E / S / W 与 30° 间隔）
    for angle in range(0, 360, 30):
        rad = np.radians(angle)
        label = {0: "N", 90: "E", 180: "S", 270: "W"}.get(angle, f"{angle}°")
        figure.add_annotation(
            x=float(np.sin(rad)) * 1.14,
            y=float(np.cos(rad)) * 1.14,
            text=label,
            showarrow=False,
            font={"size": 10, "color": colors["ink_soft"], "family": font_family},
        )
    # 周期刻度文字（沿 322.5° 方向）
    label_rad = np.radians(322.0)
    for period in PERIOD_RINGS:
        radius = float(period) / t_max
        if radius > 1.02:
            continue
        figure.add_annotation(
            x=float(np.sin(label_rad)) * radius * 0.88,
            y=float(np.cos(label_rad)) * radius * 0.88,
            text=f"{period:.0f}s",
            showarrow=False,
            font={"size": 9.5, "color": colors["ink_soft"], "family": font_family},
        )

    if title_annotations:
        text = (
            f"Hs {spec['hs']:.2f} m<br>"
            f"Tm02 {spec['tm02']:.2f} s<br>"
            f"Tp {spec['tp']:.2f} s<br>"
            f"Dtp {spec['mwd']:.0f}°"
        )
        figure.add_annotation(
            x=0.012,
            y=0.985,
            xref="paper",
            yref="paper",
            xanchor="left",
            yanchor="top",
            text=text,
            showarrow=False,
            align="left",
            font={"size": 11, "color": colors["ink"], "family": font_family},
        )

    figure.update_layout(
        height=int(height),
        margin={"l": 6, "r": 6, "t": 6, "b": 6},
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font={"family": font_family, "size": 11, "color": colors["ink_soft"]},
        xaxis={"visible": False, "range": [-1.36, 1.36], "fixedrange": True},
        yaxis={
            "visible": False,
            "range": [-1.36, 1.36],
            "fixedrange": True,
            "scaleanchor": "x",
            "scaleratio": 1.0,
        },
        showlegend=False,
    )
    return figure


def encounter_rose_figure(
    headings: np.ndarray,
    extra: np.ndarray,
    recommended_heading: float | None = None,
    *,
    height: int = 420,
) -> go.Figure:
    """遭遇修正系数方位玫瑰：角度=航向，半径=修正增量（0—0.2）。"""
    colors = get_theme()["colors"]
    font_family = get_theme()["fonts"]["sans"]
    headings = np.asarray(headings, dtype=float)
    extra = np.asarray(extra, dtype=float)
    vmax = float(np.nanmax(extra)) if np.isfinite(extra).any() else 0.2
    vmax = max(vmax, 0.05)
    figure = go.Figure()
    figure.add_trace(
        go.Barpolar(
            r=np.nan_to_num(extra, nan=0.0),
            theta=headings,
            width=np.full(headings.shape, 10.0),
            marker={
                "color": np.nan_to_num(extra, nan=0.0),
                "colorscale": ROSE_SCALE,
                "cmin": 0.0,
                "cmax": vmax,
                "line": {"width": 0.3, "color": "rgba(255,255,255,0.15)"},
            },
            hovertemplate="航向 %{theta:.0f}°<br>修正增量 %{r:.3f}<extra></extra>",
            name="遭遇修正增量",
            showlegend=False,
        )
    )
    if recommended_heading is not None:
        rec = float(recommended_heading) % 360.0
        figure.add_trace(
            go.Scatterpolar(
                r=[0.0, vmax * 1.18],
                theta=[rec, rec],
                mode="lines+markers+text",
                line={"color": colors["accent"], "width": 2},
                marker={"size": 7, "color": colors["accent"]},
                text=["", f"航向 {rec:.0f}°"],
                textposition="top center",
                textfont={"size": 10.5, "color": colors["ink"]},
                hoverinfo="skip",
                showlegend=False,
            )
        )
    figure.update_layout(
        showlegend=False,
        margin={"l": 6, "r": 6, "t": 10, "b": 6},
    )
    figure.update_layout(height=int(height), paper_bgcolor="rgba(0,0,0,0)",
                         polar_bgcolor=colors["card_alt"], showlegend=False,
                         font=dict(family=font_family, color=colors["ink"]),
                         margin=dict(l=48,r=48,t=45,b=45))
    figure.update_polars(
        angularaxis={
            "tickvals": [0, 45, 90, 135, 180, 225, 270, 315],
            "ticktext": ["N", "NE", "E", "SE", "S", "SW", "W", "NW"],
            "showgrid": True,
            "gridcolor": "rgba(96, 170, 214, 0.22)",
            "linecolor": "rgba(96, 170, 214, 0.45)",
            "tickfont": {"size": 10.5, "color": colors["ink_soft"]},
            "direction": "clockwise",
            "rotation": 90,
        },
        radialaxis={
            "range": [0.0, vmax * 1.22],
            "tickvals": [0.0, vmax * 0.5, vmax],
            "ticktext": ["0", f"{vmax * 0.5:.2f}", f"{vmax:.2f}"],
            "showgrid": True,
            "gridcolor": "rgba(96, 170, 214, 0.16)",
            "linecolor": "rgba(96, 170, 214, 0.32)",
            "tickfont": {"size": 9, "color": colors["ink_soft"]},
            "angle": 45,
        },
    )
    return figure
