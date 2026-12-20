# -*- coding: utf-8 -*-
"""页面④：船型对比——同一海况下集装箱船 / 散货船 / 油轮的风险对照台。

算法来自 ``api.compare_ships``：风险指数
``R = w_hs·Hs′ + w_steep·s′ + w_wind·U′``（B 组 v0.3 四参数版），
船型通过**指标权重**区分（集装箱 0.50/0.30/0.20、散货 0.55/0.25/0.20、
油轮 0.45/0.30/0.25）；脆弱度仅作参数展示、不乘入 R。

版式：顶部三张等高「船型画像」卡 → 三张风险场并排（共用一条固定 0–8 色标，
R×8）→ 风险指纹雷达 + 指标对比 → 船型参数权重表 → 有航线时的沿程对比。
"""

from __future__ import annotations

import html
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

import numpy as np
import plotly.graph_objects as go
import streamlit as st

from core import api
from ui.common import (
    MAP_CONFIG,
    PLOT_CONFIG,
    apply_plotly_theme,
    card_head,
    colorbar_legend,
    empty_state,
    inject_page_css,
    level_legend,
    note_box,
    page_header,
    render_footer,
    render_plotly,
    show_table,
)
from ui.mapbase import add_field_image, coastline_trace, style_map_figure
from ui.palette import VALUE_MAX, risk_to_scale
from ui.theme import get_theme, theme_keyed

DEFAULT_YEAR, DEFAULT_MONTH = 2025, 7

#: 预设航线给「沿程对比」用；首项为不看航线（仅全海域面尺度对比）
ROUTE_PRESETS: dict[str, tuple[float, float, float, float] | None] = {
    "只看海域面尺度（不给航线）": None,
    "好望角外海穿越（西 → 东，B 组算例）": (17.0, -35.0, 24.5, -38.5),
    "开普敦 → 伊丽莎白港（近岸）": (18.42, -33.93, 25.60, -33.96),
    "自定义起终点": (-1.0, -1.0, -1.0, -1.0),  # 占位，实际用下方输入
}
CUSTOM_ROUTE = (-1.0, -1.0, -1.0, -1.0)

SHIP_ORDER: tuple[str, ...] = ("container", "bulk", "tanker")
SHIP_META: dict[str, dict[str, str]] = {
    "container": {"name": "集装箱船", "en": "CONTAINER SHIP"},
    "bulk": {"name": "散货船", "en": "BULK CARRIER"},
    "tanker": {"name": "油轮", "en": "OIL TANKER"},
}

STAT_META: dict[str, tuple[str, str, str]] = {
    "mean": ("月平均", "该月逐时次风险的平均（典型海况）", "月平均 · 典型海况"),
    "p95": ("P95 极端", "该月逐时次风险的第 95 百分位（极端情景）", "P95 极端情景"),
    "max": ("月最大", "该月逐时次风险的最大值（最不利情景）", "月最大 · 最不利情景"),
}
STAT_KEYS: tuple[str, ...] = ("mean", "p95", "max")

COMPARE_FOOTER_NOTE = (
    "风险指数 R = w_hs·Hs′ + w_steep·s′ + w_wind·U′；船型通过指标权重区分；"
    "固定 0–8 标准色标中，风险标度 = R×8；高风险面积占比分母为海上有效格点。"
)

_PAGE_CSS_PATH = Path(__file__).resolve().parent / "_page34.css"


# ---------------------------------------------------------------------------
# 小工具
# ---------------------------------------------------------------------------
def _inject_css() -> None:
    theme = get_theme()
    palette = list(theme["chart"]["palette"]) + ["#0B7A93", "#E8613C", "#2FA48F"]
    try:
        base = _PAGE_CSS_PATH.read_text(encoding="utf-8")
    except OSError:
        base = ""
    inject_page_css(
        ":root {"
        f"--cs-ship-0: {palette[0]}; --cs-ship-1: {palette[1]}; --cs-ship-2: {palette[2]};"
        f"--cs-w-0: {palette[3]}; --cs-w-1: {palette[4]}; --cs-w-2: {palette[5]};"
        "}\n" + base
    )


def _rgba(color: str, alpha: float) -> str:
    value = color.lstrip("#")
    if len(value) == 3:
        value = "".join(ch * 2 for ch in value)
    try:
        red, green, blue = (int(value[i : i + 2], 16) for i in (0, 2, 4))
    except ValueError:
        return color
    return f"rgba({red},{green},{blue},{alpha:.3f})"


def _fmt_risk3(value: float) -> str:
    """风险 R 保留 3 位（按 4 位 API 值四舍五入，0.4055 → 0.406）。"""
    base = Decimal(str(round(float(value), 4)))
    return format(base.quantize(Decimal("0.001"), rounding=ROUND_HALF_UP), "f")


def _query_stat() -> str:
    raw = st.query_params.get("stat", "")
    if isinstance(raw, (list, tuple)):
        raw = raw[0] if raw else ""
    value = str(raw).strip().lower()
    return value if value in STAT_META else ""


def _apply_query_stat(state_key: str, marker_key: str) -> None:
    qp_stat = _query_stat()
    if st.session_state.get(marker_key) != qp_stat:
        st.session_state[marker_key] = qp_stat
        if qp_stat:
            st.session_state[state_key] = qp_stat
    if st.session_state.get(state_key) not in STAT_META:
        st.session_state[state_key] = "mean"


def _short_route(name: str) -> str:
    if name == "只看海域面尺度（不给航线）":
        return "未选航线"
    text = name.split("（")[0].strip()
    return text or "自定义航线"


# ---------------------------------------------------------------------------
# 数据
# ---------------------------------------------------------------------------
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
    """调 api.compare_ships 取对比表与三船型风险场（可选沿程剖面）。"""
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


# ---------------------------------------------------------------------------
# 图：风险场 / 雷达 / 指标对比 / 沿程对比
# ---------------------------------------------------------------------------
def _add_map_labels(figure: go.Figure) -> None:
    theme = get_theme()
    ink = theme["map"]["ink"]
    hover_bg = theme["map"]["hover_bg"]
    hover_fg = theme["map"]["hover_fg"]
    for x, y, text, size, opacity in (
        (16.3, -40.9, "南 大 西 洋", 8, 0.58),
        (23.0, -40.9, "印 度 洋", 8, 0.58),
        (21.4, -31.1, "南 非", 8, 0.52),
    ):
        figure.add_annotation(
            x=x,
            y=y,
            text=text,
            showarrow=False,
            font={"size": size, "color": ink, "family": theme["fonts"]["sans"]},
            opacity=opacity,
            xanchor="center",
            yanchor="middle",
        )
    for x, y, text in ((18.42, -33.58, "开普敦"), (20.05, -34.52, "厄加勒斯角")):
        figure.add_annotation(
            x=x,
            y=y,
            text=text,
            showarrow=False,
            font={"size": 7.5, "color": hover_fg, "family": theme["fonts"]["sans"]},
            xanchor="center",
            yanchor="middle",
            bgcolor=hover_bg,
            bordercolor=hover_bg,
            borderwidth=1,
            borderpad=1.5,
            opacity=0.84,
        )


@theme_keyed
@st.cache_data(show_spinner=False, max_entries=24)
def _field_figure(theme_key: str, risk: dict, ship_key: str) -> go.Figure:
    """单船型风险场（R×8 → 0–8 标准色）；三图同范围、同色阶、同 hover 口径。"""
    theme = get_theme()
    figure = go.Figure()
    risk_values = np.asarray(risk["values"], dtype=float)
    scaled = risk_to_scale(risk_values)
    add_field_image(
        figure,
        np.asarray(risk["lat"], dtype=float),
        np.asarray(risk["lon"], dtype=float),
        scaled,
        colorscale="standard",
        vmin=0.0,
        vmax=VALUE_MAX,
        step=8,
        show_colorbar=False,
        hover_grid=True,
        hover_field=risk_values,
        hovertemplate=(
            "经度 %{x:.2f}°E · 纬度 %{y:.2f}°<br>"
            "风险 R %{customdata[0]:.3f}（标度 %{z:.2f} / 8）<extra></extra>"
        ),
        name=f"{SHIP_META[ship_key]['name']}风险场",
    )
    figure.add_trace(coastline_trace(width=0.8))
    _add_map_labels(figure)
    style_map_figure(
        figure,
        height=304,
        show_ticks=True,
        show_grid=False,
        margin={"l": 28, "r": 6, "t": 8, "b": 20},
        dragmode="pan",
    )
    # 小图简化刻度（4° 间隔），避免 3 张图刻度拥挤
    figure.update_xaxes(tickvals=[16, 20, 24], ticktext=["16°E", "20°E", "24°E"])
    figure.update_yaxes(tickvals=[-40, -36, -32], ticktext=["40°S", "36°S", "32°S"])
    # 图上注明 R×8 口径（hover 同时给 R 与标度）
    figure.add_annotation(
        x=24.75,
        y=-41.55,
        text="风险标度 = R × 8",
        showarrow=False,
        xanchor="right",
        yanchor="bottom",
        font={"size": 8, "color": theme["route"]["label"], "family": theme["fonts"]["sans"]},
        bgcolor=theme["route"]["label_bg"],
        bordercolor=theme["colors"]["line"],
        borderwidth=1,
        borderpad=2.5,
        opacity=0.94,
    )
    return figure


def _metrics_payload(rows: list[dict]) -> tuple:
    """把对比表整理为可缓存的轻量元组：(船名, 面均 R, 面最大 R, 高风险面积占比 %)。"""
    return tuple(
        (
            SHIP_META[key]["name"],
            float(row["面平均风险"]),
            float(row["面最大风险"]),
            float(row["高风险以上面积占比%"]),
        )
        for key, row in zip(SHIP_ORDER, rows)
    )


@theme_keyed
@st.cache_data(show_spinner=False, max_entries=24)
def _radar_figure(theme_key: str, metrics: tuple) -> go.Figure:
    """风险指纹雷达（0–8 统一标度）：面均 R×8、面最大 R×8、高风险面积 ×8。"""
    theme = get_theme()
    palette = list(theme["chart"]["palette"])
    colors = theme["colors"]
    theta = ["面均 R×8", "面最大 R×8", "高风险面积 ×8"]
    figure = go.Figure()
    for index, (name, mean, peak, high_pct) in enumerate(metrics):
        color = palette[index % len(palette)]
        scaled = [mean * VALUE_MAX, peak * VALUE_MAX, high_pct / 100.0 * VALUE_MAX]
        real = [f"R {_fmt_risk3(mean)}", f"R {_fmt_risk3(peak)}", f"{high_pct:.2f}%"]
        figure.add_trace(
            go.Scatterpolar(
                r=scaled,
                theta=theta,
                name=name,
                mode="lines+markers",
                line={"color": color, "width": 2.1},
                marker={"size": 5.5, "color": color, "line": {"color": colors["card"], "width": 1.2}},
                fill="toself",
                fillcolor=_rgba(color, 0.14),
                customdata=real,
                hovertemplate=(
                    "<b>%{fullData.name}</b><br>%{theta}<br>"
                    "标度 %{r:.2f} / 8 · 真实值 %{customdata}<extra></extra>"
                ),
            )
        )
    apply_plotly_theme(figure, compact=True)
    figure.update_layout(
        height=336,
        margin={"l": 42, "r": 42, "t": 18, "b": 52},
        showlegend=True,
        legend={
            "orientation": "h",
            "yanchor": "top",
            "y": -0.13,
            "xanchor": "center",
            "x": 0.5,
            "font": {"size": 10, "color": colors["muted"]},
            "bgcolor": "rgba(0,0,0,0)",
            "itemsizing": "constant",
            "itemwidth": 34,
        },
        polar={
            "bgcolor": "rgba(0,0,0,0)",
            "domain": {"x": [0.1, 0.9], "y": [0.04, 0.98]},
            "angularaxis": {
                "rotation": 90,
                "direction": "clockwise",
                "gridcolor": theme["chart"]["grid"],
                "linecolor": theme["chart"]["grid"],
                "tickfont": {"size": 9.5, "color": colors["ink_soft"]},
                "ticks": "",
                "showline": False,
            },
            "radialaxis": {
                "range": [0, VALUE_MAX],
                "tickvals": [0, 2, 4, 6, 8],
                "ticktext": ["0", "2", "4", "6", "8"],
                "gridcolor": theme["chart"]["grid"],
                "linecolor": "rgba(0,0,0,0)",
                "angle": 90,
                "tickangle": 0,
                "tickfont": {"size": 8.5, "color": colors["muted"]},
                "ticks": "",
                "showline": False,
            },
        },
    )
    return figure


@theme_keyed
@st.cache_data(show_spinner=False, max_entries=24)
def _bar_figure(theme_key: str, metrics: tuple) -> go.Figure:
    """三船型指标对比（横向分组柱；柱长统一 0–8 标度，标签为真实值）。"""
    theme = get_theme()
    palette = list(theme["chart"]["palette"])
    colors = theme["colors"]
    labels = ["面均风险（R×8）", "面最大风险（R×8）", "高风险面积（%×8）"]
    figure = go.Figure()
    for index, (name, mean, peak, high_pct) in enumerate(metrics):
        color = palette[index % len(palette)]
        scaled = [mean * VALUE_MAX, peak * VALUE_MAX, high_pct / 100.0 * VALUE_MAX]
        text = [_fmt_risk3(mean), _fmt_risk3(peak), f"{high_pct:.1f}%"]
        custom = [f"R {_fmt_risk3(mean)}", f"R {_fmt_risk3(peak)}", f"{high_pct:.2f}%"]
        figure.add_trace(
            go.Bar(
                y=labels,
                x=scaled,
                orientation="h",
                name=name,
                marker={"color": color, "line": {"width": 0}},
                text=text,
                textposition="outside",
                cliponaxis=False,
                textfont={"size": 9, "color": colors["ink_soft"], "family": theme["fonts"]["num"]},
                customdata=custom,
                hovertemplate=(
                    "<b>%{fullData.name}</b> · %{y}<br>"
                    "真实值 %{customdata}<br>标度 %{x:.2f} / 8<extra></extra>"
                ),
            )
        )
    apply_plotly_theme(figure, compact=True)
    figure.update_layout(
        height=336,
        barmode="group",
        bargap=0.36,
        bargroupgap=0.1,
        margin={"l": 118, "r": 30, "t": 14, "b": 56},
        showlegend=True,
        legend={
            "orientation": "h",
            "yanchor": "top",
            "y": -0.2,
            "xanchor": "left",
            "x": 0,
            "font": {"size": 10, "color": colors["muted"]},
            "bgcolor": "rgba(0,0,0,0)",
            "itemsizing": "constant",
        },
        xaxis={
            "range": [0, 8],
            "tickvals": [0, 2, 4, 6, 8],
            "ticktext": ["0", "2", "4", "6", "8"],
            "title": {"text": "0–8 统一标度", "font": {"size": 9.5, "color": colors["muted"]}},
            "showgrid": True,
            "gridcolor": theme["chart"]["grid"],
            "zeroline": False,
        },
        yaxis={
            "categoryorder": "array",
            "categoryarray": ["高风险面积（%×8）", "面最大风险（R×8）", "面均风险（R×8）"],
            "showgrid": False,
            "tickfont": {"size": 10, "color": colors["ink_soft"]},
            "automargin": True,
        },
    )
    return figure


@theme_keyed
@st.cache_data(show_spinner=False, max_entries=24)
def _compare_profile_figure(theme_key: str, profiles: dict) -> go.Figure:
    """三船型沿程风险曲线（同一航线，0–8 统一标度）。"""
    theme = get_theme()
    palette = list(theme["chart"]["palette"])
    colors = theme["colors"]
    figure = go.Figure()
    max_distance = 0.0
    for index, key in enumerate(SHIP_ORDER):
        profile = profiles.get(key)
        if not profile:
            continue
        dist = np.asarray(profile["dist_km"], dtype=float)
        risk = np.asarray(profile["risk"], dtype=float)
        finite = np.isfinite(risk)
        if not finite.any():
            continue
        max_distance = max(max_distance, float(dist[-1]) if dist.size else 0.0)
        color = palette[index % len(palette)]
        name = SHIP_META[key]["name"]
        figure.add_trace(
            go.Scatter(
                x=dist,
                y=risk * VALUE_MAX,
                mode="lines",
                name=name,
                line={"color": color, "width": 2.2},
                customdata=risk,
                hovertemplate=(
                    f"<b>{name}</b> · 里程 %{{x:.1f}} km<br>"
                    "风险标度 %{y:.2f} / 8 · R %{customdata:.3f}<extra></extra>"
                ),
            )
        )
    for value, label in ((2.0, "注意"), (4.0, "危险"), (6.0, "极端")):
        figure.add_hline(
            y=value,
            line={"color": colors["line_strong"], "width": 0.9, "dash": "dot"},
            annotation_text=f"{value:.0f} {label}",
            annotation_position="right",
            annotation_font={"size": 8, "color": colors["muted"]},
        )
    apply_plotly_theme(figure, compact=True)
    figure.update_layout(
        height=330,
        margin={"l": 38, "r": 32, "t": 12, "b": 50},
        showlegend=True,
        hovermode="x unified",
        legend={
            "orientation": "h",
            "yanchor": "top",
            "y": -0.22,
            "xanchor": "left",
            "x": 0,
            "font": {"size": 10, "color": colors["muted"]},
            "bgcolor": "rgba(0,0,0,0)",
        },
    )
    figure.update_xaxes(
        title={"text": "沿航线里程 (km)", "font": {"size": 9.5, "color": colors["muted"]}},
        range=[0, max(max_distance, 1.0)],
        nticks=5,
    )
    figure.update_yaxes(
        title={"text": "风险标度（0–8）", "font": {"size": 9.5, "color": colors["muted"]}},
        range=[0, 8],
        tickvals=[0, 2, 4, 6, 8],
        ticktext=["0", "2", "4", "6", "8"],
    )
    return figure


# ---------------------------------------------------------------------------
# HTML 片段
# ---------------------------------------------------------------------------
def _finding_html(text: str, stat_key: str) -> str:
    tag = STAT_META[stat_key][2]
    return (
        '<div class="cs-p34-finding">'
        '<span class="cs-p34-finding-icon ms" aria-hidden="true">auto_awesome</span>'
        f"<p>{html.escape(text)}</p>"
        f'<span class="cs-p34-finding-tag">{html.escape(tag)}</span>'
        "</div>"
    )


def _ship_card_html(
    key: str,
    row: dict,
    params: dict,
    *,
    best_key: str,
    worst_key: str,
    best_mean: float,
) -> str:
    """单张船型画像卡：船名、面均/面最大 R、高风险面积、相对最低差与权重。"""
    meta = SHIP_META[key]
    mean = float(row["面平均风险"])
    peak = float(row["面最大风险"])
    high_pct = float(row["高风险以上面积占比%"])
    relative = (mean - best_mean) / best_mean * 100.0 if best_mean > 0 else 0.0
    if key == best_key:
        badge, badge_cls, rel_text = "风险最低", "is-best", "基准（最低）"
    elif key == worst_key:
        badge, badge_cls, rel_text = "风险最高", "is-worst", f"较风险最低 +{relative:.1f}%"
    else:
        badge, badge_cls, rel_text = "风险居中", "is-mid", f"较风险最低 +{relative:.1f}%"
    return f"""
<div class="cs-p34-ship">
  <div class="cs-p34-ship-head">
    <div class="cs-p34-ship-id">
      <span class="cs-p34-ship-en"><i></i>{html.escape(meta["en"])} · {float(params["设计航速_kn"]):.0f} kn</span>
      <h3>{html.escape(meta["name"])}</h3>
      <p>总长 {float(params["总长_m"]):.0f} m · 型宽 {float(params["型宽_m"]):.0f} m · 吃水 {float(params["吃水_m"]):.1f} m · 脆弱度 {float(params["脆弱度"]):.2f}</p>
    </div>
    <span class="cs-p34-badge {badge_cls}">{badge}</span>
  </div>
  <div class="cs-p34-ship-metrics">
    <div><span>面平均风险 R</span><b>{_fmt_risk3(mean)}</b><em>标度 {mean * VALUE_MAX:.2f} / 8</em></div>
    <div><span>面最大风险 R</span><b>{_fmt_risk3(peak)}</b><em>标度 {peak * VALUE_MAX:.2f} / 8</em></div>
    <div><span>高风险面积占比</span><b>{high_pct:.2f}<small>%</small></b><em>R ≥ 0.50 · 占海域</em></div>
  </div>
  <div class="cs-p34-ship-foot">
    <span>{rel_text}</span>
    <span class="cs-p34-ship-weights">波高 {float(params["波高权重"]):.2f} · 波陡 {float(params["波陡权重"]):.2f} · 风速 {float(params["风速权重"]):.2f}</span>
  </div>
</div>
"""


def _fleet_scale_html(ocean_total: int) -> str:
    scale = colorbar_legend("风险标度（R×8）", "", note="固定色标 0–8 · 三图共用 · 标准色")
    return f"""
<div class="cs-p34-fleet-scale">
  <div class="cs-p34-fleet-scale-main">{scale}</div>
  <div class="cs-p34-fleet-scale-side">
    {level_legend()}
    <div class="cs-p34-fleet-scale-note">三图同范围、同色阶、同口径（R×8 → 0–8）；高风险面积占比 = R ≥ 0.50 的格点 / 海上有效格点（{ocean_total}）。</div>
  </div>
</div>
"""


def _weight_bars_html(params_rows: list[dict]) -> str:
    """船型权重结构条：直观解释「同浪不同险」。"""
    legend = (
        '<div class="cs-p34-wlegend">'
        '<span><i style="background:var(--cs-w-0)"></i>波高 w<sub>hs</sub></span>'
        '<span><i style="background:var(--cs-w-1)"></i>波陡 w<sub>steep</sub></span>'
        '<span><i style="background:var(--cs-w-2)"></i>风速 w<sub>wind</sub></span>'
        "</div>"
    )
    rows_html: list[str] = []
    for index, key in enumerate(SHIP_ORDER):
        params = params_rows[index]
        weights = [
            float(params["波高权重"]),
            float(params["波陡权重"]),
            float(params["风速权重"]),
        ]
        name = SHIP_META[key]["name"]
        segments = "".join(
            f'<span class="cs-p34-wseg" style="width:{weight * 100.0:.1f}%;background:var(--cs-w-{i})">{weight:.2f}</span>'
            for i, weight in enumerate(weights)
        )
        rows_html.append(
            f'<div class="cs-p34-wrow"><span class="cs-p34-wname">'
            f'<i style="background:var(--cs-ship-{index})"></i>{name}</span>'
            f'<div class="cs-p34-wbar" role="img" aria-label="{name}权重：波高 {weights[0]:.2f}，波陡 {weights[1]:.2f}，风速 {weights[2]:.2f}">{segments}</div></div>'
        )
    return (
        '<div class="cs-p34-weights">'
        f'<div class="cs-p34-weights-head"><span>指标权重结构（三者之和 = 1.00）</span>{legend}</div>'
        f"{''.join(rows_html)}</div>"
    )


# ---------------------------------------------------------------------------
# 控件区
# ---------------------------------------------------------------------------
def _controls(years: list[int]) -> dict:
    """筛选：年份 / 月份 / 统计方式 / 可选航线；自定义起终点在 expander 中。"""
    _apply_query_stat("compare_stat", "_compare_qp_stat")
    with st.container(key="filter_compare"):
        row = st.columns([0.72, 0.72, 1.35, 2.0], gap="small", vertical_alignment="bottom")
        with row[0]:
            year = st.selectbox(
                "年份",
                years,
                index=years.index(DEFAULT_YEAR) if DEFAULT_YEAR in years else len(years) - 1,
                key="compare_year",
            )
        with row[1]:
            month = st.selectbox(
                "月份",
                list(range(1, 13)),
                index=DEFAULT_MONTH - 1,
                format_func=lambda value: f"{value} 月",
                key="compare_month",
            )
        with row[2]:
            stat_key = st.segmented_control(
                "风险统计方式",
                list(STAT_KEYS),
                key="compare_stat",
                format_func=lambda key: STAT_META[key][0],
                selection_mode="single",
                help="三种船型共用同一统计方式与同一风险场口径；默认月平均（典型海况）。",
            )
        with row[3]:
            route_label = st.selectbox("航线（可选）", list(ROUTE_PRESETS), index=0, key="compare_route")

    lon1 = lat1 = lon2 = lat2 = None
    preset = ROUTE_PRESETS[route_label]
    if preset == CUSTOM_ROUTE:
        with st.expander("自定义起终点（航线选「自定义起终点」时生效）", expanded=True):
            st.html(
                '<div class="cs-p34-exp-note">坐标范围：经度 14—26°E、纬度 28—44°S（南纬填负值）。'
                "沿程对比按各船型设计航速（集装箱 20 / 散货 14 / 油轮 15 kn）计算航时。</div>"
            )
            coordinate_columns = st.columns(4, gap="small")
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
    elif preset is not None:
        lon1, lat1, lon2, lat2 = preset

    return {
        "year": int(year),
        "month": int(month),
        "stat": str(stat_key or st.session_state.get("compare_stat") or "mean"),
        "lon1": None if lon1 is None else float(lon1),
        "lat1": None if lat1 is None else float(lat1),
        "lon2": None if lon2 is None else float(lon2),
        "lat2": None if lat2 is None else float(lat2),
        "route_label": route_label,
    }


# ---------------------------------------------------------------------------
# 沿程对比
# ---------------------------------------------------------------------------
def _route_compare_section(
    profiles: dict,
    route_label: str,
    options: dict,
    stat_short: str,
) -> None:
    """同一航线下的三船型沿程风险对比（曲线 + 摘要表 + 结论）。"""
    with st.container(key="card_route_compare"):
        card_head(
            "沿程风险对比",
            f"同一航线 · {_short_route(route_label)} · {options['year']} 年 {options['month']} 月 · {stat_short} · 0–8 统一标度",
            eyebrow="ALONG-TRACK COMPARISON",
            meta="3 船型",
            icon="route",
        )
        finite_by_key = {
            key: bool(np.isfinite(np.asarray(profiles[key]["risk"], dtype=float)).any())
            for key in SHIP_ORDER
            if key in profiles
        }
        if not any(finite_by_key.values()):
            empty_state(
                "该航线未经过有效海域",
                "当前起终点（或途径点）位于陆地 / 研究区外，三船型均无有效沿程风险；"
                "请改选「好望角外海穿越」等预设航线，或调整自定义起终点坐标。",
                icon="sailing",
            )
            return

        summaries: dict[str, dict] = {}
        for key in SHIP_ORDER:
            profile = profiles.get(key)
            if not profile:
                continue
            summary = profile["summary"]
            summaries[key] = {
                "max_risk": None if summary.get("max_risk") is None else float(summary["max_risk"]),
                "danger_km": float(summary.get("danger_km", 0.0) or 0.0),
                "danger_h": float(summary.get("danger_hours", 0.0) or 0.0),
                "total_km": float(summary.get("total_km", 0.0) or 0.0),
                "total_h": float(summary.get("total_hours", 0.0) or 0.0),
            }
        valid_max = {key: info["max_risk"] for key, info in summaries.items() if info["max_risk"] is not None}
        worst_key = max(valid_max, key=valid_max.get) if valid_max else None
        best_key = min(valid_max, key=valid_max.get) if valid_max else None

        left, right = st.columns([1.5, 1], gap="medium")
        with left:
            alt = (
                f"三船型在同一航线上的沿程风险曲线（{stat_short}），纵轴为 0–8 统一风险标度，"
                "虚线 2 / 4 / 6 对应 R 0.25 / 0.50 / 0.75；"
                + (
                    f"散货船沿程最大 R {_fmt_risk3(valid_max.get('bulk', 0.0))} 最高"
                    if "bulk" in valid_max
                    else "部分船型无有效沿程风险"
                )
            )
            render_plotly(
                _compare_profile_figure(profiles),
                key="compare_profile_chart",
                alt=alt,
                config=PLOT_CONFIG,
            )
            st.html(
                '<div class="cs-p34-route-note">横轴为沿航线里程（km）；三船型各按自身设计航速计算航时'
                "（集装箱 20 kn → 20.9 h、散货 14 kn → 29.8 h、油轮 15 kn → 27.8 h 量级，随航线长度等比变化）。"
                "虚线 2 / 4 / 6 对应 R 0.25 / 0.50 / 0.75。</div>"
            )
        with right:
            headers = ["船型", "沿程最大 R", "危险航段 (km)", "危险航段 (h)", "总里程 (km)", "航行时间 (h)"]
            table_rows: list[list] = []
            danger_values = [info["danger_km"] for info in summaries.values()]
            danger_worst = max(danger_values) if danger_values else 0.0
            for key in SHIP_ORDER:
                info = summaries.get(key)
                if info is None:
                    table_rows.append([SHIP_META[key]["name"], "—", "—", "—", "—", "—"])
                    continue
                max_cell: object
                if info["max_risk"] is None:
                    max_cell = "—"
                else:
                    tone = None
                    if key == worst_key and len(valid_max) > 1:
                        tone = "danger"
                    elif key == best_key and len(valid_max) > 1:
                        tone = "good"
                    max_cell = {"text": _fmt_risk3(info["max_risk"]), "tone": tone} if tone else _fmt_risk3(info["max_risk"])
                danger_cell: object = f"{info['danger_km']:.1f}"
                if danger_worst > 0 and info["danger_km"] == danger_worst:
                    danger_cell = {"text": f"{info['danger_km']:.1f}", "tone": "danger"}
                table_rows.append(
                    [
                        SHIP_META[key]["name"],
                        max_cell,
                        danger_cell,
                        f"{info['danger_h']:.2f}",
                        f"{info['total_km']:.1f}",
                        f"{info['total_h']:.2f}",
                    ]
                )
            show_table(headers, table_rows, compact=True, numeric_cols=(1, 2, 3, 4, 5))

            parts: list[str] = []
            if valid_max:
                names = "、".join(f"{SHIP_META[k]['name']} {_fmt_risk3(valid_max[k])}" for k in SHIP_ORDER if k in valid_max)
                parts.append(f"沿程最大风险：{names}")
            if danger_worst > 0:
                danger_text = "、".join(
                    f"{SHIP_META[key]['name']} {info['danger_km']:.1f} km / {info['danger_h']:.1f} h"
                    for key, info in summaries.items()
                    if info["danger_km"] > 0
                )
                parts.append(f"危险航段：{danger_text}")
            else:
                parts.append("三船型全程均未达 0.50 危险阈值")
            finding = "；".join(parts) + "。航时差异来自设计航速（20 / 14 / 15 kn），非风险差异。"
            st.html(f'<div class="cs-p34-route-finding">{html.escape(finding)}</div>')


# ---------------------------------------------------------------------------
# 页面入口
# ---------------------------------------------------------------------------
def render() -> None:
    """页面入口：三船型风险对照台。"""
    _inject_css()
    page_header(
        page_no="04",
        kicker="FLEET COMPARISON · BENCHMARK DESK",
        title="船型对比",
        subtitle=(
            "同一海况下集装箱船 / 散货船 / 油轮的并列画像；船型通过指标权重区分，"
            "风险标度 = R × 8，高风险面积按 R ≥ 0.50 统计。"
        ),
        tags=["3 船型", "权重差异 · 同浪不同险", "固定 0–8 风险标度"],
    )

    status = api.data_status()
    if not status.get("data_available"):
        st.html(
            note_box(
                "海况数据尚未就绪",
                "未找到海浪数据或阈值缓存，船型对比暂不可用；请检查 app/data/raw 下的分年数据文件。",
                icon="cloud_off",
                tone="danger",
            )
        )
        render_footer(note=COMPARE_FOOTER_NOTE)
        return

    years = list(status.get("years") or [DEFAULT_YEAR])
    options = _controls(years)
    route_active = all(options[key] is not None for key in ("lon1", "lat1", "lon2", "lat2"))
    if (
        route_active
        and options["lon1"] == options["lon2"]
        and options["lat1"] == options["lat2"]
    ):
        st.html(
            note_box(
                "起点与终点重合",
                "起终点坐标相同，已跳过沿程对比；全海域面尺度对比仍可正常查看。请调整自定义起终点坐标。",
                icon="warning",
                tone="danger",
            )
        )
        options.update({"lon1": None, "lat1": None, "lon2": None, "lat2": None})
        route_active = False

    try:
        result, ship_rows = _load_compare(
            options["year"],
            options["month"],
            options["stat"],
            options["lon1"],
            options["lat1"],
            options["lon2"],
            options["lat2"],
        )
    except (ValueError, FileNotFoundError, OSError, KeyError) as exc:
        st.html(
            note_box(
                "船型对比失败",
                html.escape(f"{type(exc).__name__}: {exc}"),
                icon="warning",
                tone="danger",
            )
        )
        render_footer(note=COMPARE_FOOTER_NOTE)
        return

    rows = list(result["rows"])
    by_key = dict(zip(SHIP_ORDER, rows))
    params_by_key = {key: ship_rows[index] for index, key in enumerate(SHIP_ORDER)}
    params_rows = [params_by_key[key] for key in SHIP_ORDER]
    risk_maps = result["risk_maps"]
    ocean_total = int(np.asarray(risk_maps[SHIP_ORDER[0]]["ocean"]).sum())
    stat_key = options["stat"]
    stat_short = STAT_META[stat_key][0]
    stat_tag = STAT_META[stat_key][2]

    means = {key: float(by_key[key]["面平均风险"]) for key in SHIP_ORDER}
    peaks = {key: float(by_key[key]["面最大风险"]) for key in SHIP_ORDER}
    high_pcts = {key: float(by_key[key]["高风险以上面积占比%"]) for key in SHIP_ORDER}
    best_key = min(SHIP_ORDER, key=lambda key: means[key])
    worst_key = max(SHIP_ORDER, key=lambda key: means[key])
    best_mean = means[best_key]
    low_high_key = min(SHIP_ORDER, key=lambda key: high_pcts[key])
    high_high_key = max(SHIP_ORDER, key=lambda key: high_pcts[key])
    spread_pct = (means[worst_key] - means[best_key]) / best_mean * 100.0 if best_mean > 0 else 0.0
    high_ratio = high_pcts[high_high_key] / high_pcts[low_high_key] if high_pcts[low_high_key] > 0 else 0.0

    # ---------- 结论句 ----------
    if spread_pct < 8.0 and high_ratio >= 1.5:
        finding = (
            f"{options['year']} 年 {options['month']} 月 · {stat_tag}：{SHIP_META[best_key]['name']}面均风险最低 "
            f"{_fmt_risk3(means[best_key])}、{SHIP_META[worst_key]['name']}最高 {_fmt_risk3(means[worst_key])}"
            f"（相差 {spread_pct:.1f}%）；但高风险面积{SHIP_META[low_high_key]['name']} {high_pcts[low_high_key]:.2f}% vs "
            f"{SHIP_META[high_high_key]['name']} {high_pcts[high_high_key]:.2f}%（{high_ratio:.1f} 倍）——"
            "“同浪不同险”主要来自权重差异。"
        )
    else:
        finding = (
            f"{options['year']} 年 {options['month']} 月 · {stat_tag}：{SHIP_META[best_key]['name']}面均风险最低 "
            f"{_fmt_risk3(means[best_key])}，{SHIP_META[worst_key]['name']}最高 {_fmt_risk3(means[worst_key])}；"
            f"高风险面积{SHIP_META[low_high_key]['name']} {high_pcts[low_high_key]:.2f}% 最低、"
            f"{SHIP_META[high_high_key]['name']} {high_pcts[high_high_key]:.2f}% 最高。"
            + (
                "该情景下三船型趋同，权重差异在典型海况（月平均）下更明显。"
                if high_ratio < 1.5
                else ""
            )
        )
    st.html(_finding_html(finding, stat_key))

    # ---------- 三张船型画像卡（等高） ----------
    ship_columns = st.columns(3, gap="medium")
    for column, key in zip(ship_columns, SHIP_ORDER):
        with column:
            with st.container(key=f"card_ship_{key}"):
                st.html(
                    _ship_card_html(
                        key,
                        by_key[key],
                        params_by_key[key],
                        best_key=best_key,
                        worst_key=worst_key,
                        best_mean=best_mean,
                    )
                )

    # ---------- 三张风险场并排 + 共享一条 0–8 色标 ----------
    st.html(_fleet_scale_html(ocean_total))
    field_columns = st.columns(3, gap="medium")
    for column, key in zip(field_columns, SHIP_ORDER):
        row = by_key[key]
        with column:
            with st.container(key=f"card_field_{key}"):
                card_head(
                    f"{SHIP_META[key]['name']} · 面均 R {_fmt_risk3(float(row['面平均风险']))}",
                    f"面最大 R {_fmt_risk3(float(row['面最大风险']))} · 高风险面积 {float(row['高风险以上面积占比%']):.2f}% · 设计航速 {float(params_by_key[key]['设计航速_kn']):.0f} kn",
                    eyebrow=f"{SHIP_META[key]['en']} / RISK FIELD",
                    meta="R×8 → 0–8",
                    icon="directions_boat",
                )
                render_plotly(
                    _field_figure(risk_maps[key], key),
                    key=f"compare_field_{key}",
                    alt=(
                        f"{SHIP_META[key]['name']}风险场：风险指数 R×8 映射到 0–8 标准色标，"
                        f"面均 R {_fmt_risk3(float(row['面平均风险']))}、面最大 R {_fmt_risk3(float(row['面最大风险']))}、"
                        f"高风险面积占比 {float(row['高风险以上面积占比%']):.2f}%"
                    ),
                    config=MAP_CONFIG,
                )

    # ---------- 风险指纹雷达 + 指标对比 ----------
    metrics = _metrics_payload(rows)
    compare_columns = st.columns([1.0, 1.22], gap="medium")
    with compare_columns[0]:
        with st.container(key="card_radar"):
            card_head(
                "风险指纹",
                "三轴统一 0–8：面均 R×8、面最大 R×8、高风险面积占比 ×8（100% ≙ 8）",
                eyebrow="RISK FINGERPRINT / POLAR",
                meta="0–8 统一标度",
                icon="radar",
            )
            render_plotly(
                _radar_figure(metrics),
                key="compare_radar_chart",
                alt=(
                    f"三船型风险指纹雷达（0–8 统一标度）：{SHIP_META[high_high_key]['name']}高风险面积轴最高 "
                    f"（{high_pcts[high_high_key]:.2f}%），{SHIP_META[low_high_key]['name']}最低"
                    f"（{high_pcts[low_high_key]:.2f}%）；三船型面均与面最大风险接近"
                ),
                config=PLOT_CONFIG,
            )
            if high_ratio >= 1.5:
                radar_note = (
                    "高风险面积 = R ≥ 0.50 的格点占海上有效格点的比例；"
                    f"三船型面均风险相差 {spread_pct:.1f}%，高风险面积相差 {high_ratio:.1f} 倍——雷达上最明显的是高风险面积轴。"
                )
            else:
                radar_note = (
                    "高风险面积 = R ≥ 0.50 的格点占海上有效格点的比例；"
                    f"该情景下三船型趋同（面均相差 {spread_pct:.1f}%，高风险面积 "
                    f"{high_pcts[low_high_key]:.2f}%–{high_pcts[high_high_key]:.2f}%），权重差异在典型海况（月平均）下更明显。"
                )
            st.html(f'<div class="cs-card-foot-note">{html.escape(radar_note)}</div>')
    with compare_columns[1]:
        with st.container(key="card_compare"):
            card_head(
                "指标对比",
                "三组指标统一换算到 0–8 标度；柱端标签为真实值（R / R / 面积占比），悬停同时给标度与真实值",
                eyebrow="METRIC COMPARISON / 0–8",
                meta="3 指标 × 3 船型",
                icon="bar_chart",
            )
            render_plotly(
                _bar_figure(metrics),
                key="compare_bar_chart",
                alt=(
                    f"三船型指标横向对比：面均风险{SHIP_META[best_key]['name']}最低 {_fmt_risk3(means[best_key])}、"
                    f"{SHIP_META[worst_key]['name']}最高 {_fmt_risk3(means[worst_key])}；"
                    f"高风险面积{SHIP_META[low_high_key]['name']} {high_pcts[low_high_key]:.2f}% 最低、"
                    f"{SHIP_META[high_high_key]['name']} {high_pcts[high_high_key]:.2f}% 最高"
                ),
                config=PLOT_CONFIG,
            )
            st.html(
                '<div class="cs-card-foot-note">柱长按 0–8 统一标度：面均 R×8、面最大 R×8、高风险面积占比×8；'
                "柱端标签为真实值。三船型同场同口径，差异仅来自指标权重。</div>"
            )

    # ---------- 船型参数与指标权重 ----------
    with st.container(key="card_params"):
        card_head(
            "船型参数与指标权重",
            "船型通过指标权重区分；脆弱度仅作参数展示、不乘入 R；三船型权重之和均为 1.00。",
            eyebrow="PARAMETERS & WEIGHTS",
            meta="3 船型",
            icon="directions_boat",
        )
        headers = ["船型", "总长 (m)", "型宽 (m)", "吃水 (m)", "设计航速 (kn)", "脆弱度", "波高权重", "波陡权重", "风速权重"]
        param_table_rows: list[list] = []
        for key in SHIP_ORDER:
            params = params_by_key[key]
            param_table_rows.append(
                [
                    SHIP_META[key]["name"],
                    f"{float(params['总长_m']):.0f}",
                    f"{float(params['型宽_m']):.0f}",
                    f"{float(params['吃水_m']):.1f}",
                    f"{float(params['设计航速_kn']):.0f}",
                    f"{float(params['脆弱度']):.2f}",
                    f"{float(params['波高权重']):.2f}",
                    f"{float(params['波陡权重']):.2f}",
                    f"{float(params['风速权重']):.2f}",
                ]
            )
        show_table(headers, param_table_rows, numeric_cols=tuple(range(1, 9)))
        st.html(_weight_bars_html(params_rows))
        note = str(risk_maps[SHIP_ORDER[0]].get("note") or "")
        if note:
            st.html(f'<div class="cs-card-foot-note cs-p34-summary-note">口径：{html.escape(note)}。</div>')

    # ---------- 沿程对比（有航线时） ----------
    profiles = result.get("profiles") or {}
    if route_active and profiles:
        _route_compare_section(profiles, options["route_label"], options, stat_short)
    else:
        st.html(
            '<div class="cs-p34-hint"><span class="ms" aria-hidden="true">route</span>'
            "<p>当前为<b>全海域面尺度对比</b>（未给航线）。在筛选栏把「航线（可选）」切换为"
            "「好望角外海穿越（西 → 东，B 组算例）」或自定义起终点，即可查看三船型沿程风险曲线、"
            "危险航段与航时摘要。</p></div>"
        )

    render_footer(note=COMPARE_FOOTER_NOTE)
