# -*- coding: utf-8 -*-
"""CapeSafe 界面公共部件：统一页头、未联调页面的占位卡片。

四页共用一套排版，保证答辩现场翻页时标题层级、字号、间距一致。
"""

from __future__ import annotations

import streamlit as st


def page_header(title: str, subtitle: str = "", badge: str = "") -> None:
    """页头：品牌色渐变条 + 标题 + 副标题 + 序号徽章。"""
    badge_html = ""  # 序号徽章已按反馈去掉
    st.markdown(
        f'<div class="cs-hero">{badge_html}'
        f'<div class="cs-hero-title">{title}</div>'
        f'<div class="cs-hero-sub">{subtitle}</div></div>',
        unsafe_allow_html=True,
    )


def pending_page(
    *,
    badge: str,
    title: str,
    subtitle: str,
    due: str,
    planned: list[str],
    interfaces: list[tuple[str, str, str]],
    contract: str,
    tip: str,
) -> None:
    """未联调页面的统一占位版式。

    Parameters
    ----------
    badge, title, subtitle : 页号、页名、一句话说明
    due : 计划联调日期
    planned : 本页要做的功能点
    interfaces : (函数名, 调用签名, 说明) 列表
    contract : 给算法组看的调用示例代码
    tip : 底部口径提示
    """
    page_header(title, subtitle, badge=badge)

    st.warning(
        f"本页界面壳已就位，算法尚未接入；按排期于 **{due}** 联调。"
        "当前页面不会报错，可正常切换。",
        icon="🚧",
    )

    left, right = st.columns([1, 1], gap="large")
    with left:
        st.markdown("#### 本页要呈现的内容")
        for item in planned:
            st.markdown(f"- {item}")

    with right:
        st.markdown("#### 计划调用的接口")
        for name, signature, desc in interfaces:
            st.markdown(f"- **{name}** — {desc}")
            st.code(signature, language="python", wrap_lines=True)

    st.divider()
    st.markdown("#### 联调约定（12-08 接口清单冻结）")
    st.code(contract, language="python", wrap_lines=True)
    st.caption(tip)


def data_source_note(path_hint: str) -> None:
    """页脚数据来源提示。"""
    st.caption(path_hint)


#: Plotly 统一交互配置：去掉工具栏、滚轮缩放、双击复位
PLOT_CONFIG = {
    "displayModeBar": False,
    "displaylogo": False,
    "scrollZoom": True,
    "doubleClick": "reset",
    "showTips": False,
}


def apply_plotly_theme(figure):
    """统一 Plotly 图表样式：字体、浅网格、细边框、坐标轴标题、图例。"""
    axis_style = {
        "showgrid": True,
        "gridcolor": "rgba(120, 140, 160, 0.18)",
        "gridwidth": 1,
        "zeroline": False,
        "showline": True,
        "linecolor": "#9AA7B4",
        "linewidth": 1,
        "ticks": "outside",
        "ticklen": 4,
        "tickwidth": 1,
        "tickcolor": "#9AA7B4",
        "title": {"font": {"size": 13, "color": "#33475b"}},
        "tickfont": {"size": 11, "color": "#33475b"},
    }
    figure.update_layout(
        font={
            "family": "Microsoft YaHei, PingFang SC, Segoe UI, sans-serif",
            "size": 12,
            "color": "#12324a",
        },
        title={"font": {"size": 14, "color": "#0b3d63"}, "x": 0.01, "xanchor": "left"},
        margin={"l": 46, "r": 8, "t": 22, "b": 24},
        legend={
            "font": {"size": 11},
            "bgcolor": "rgba(255,255,255,0.92)",
            "bordercolor": "#dbe7f3",
            "borderwidth": 1,
        },
        paper_bgcolor="rgba(0,0,0,0)",
        xaxis=axis_style,
        yaxis=dict(axis_style),
    )
    return figure


def pan_figure(figure):
    """统一图表交互与样式：拖动平移、滚轮缩放，并套用全站图表主题。"""
    apply_plotly_theme(figure)
    figure.update_layout(dragmode="pan")
    return figure



#: 全站配色（任务书要求：深蓝 + 橙）
NAVY = "#0b3d63"
ORANGE = "#f59e0b"

_CSS = """
<style>
/* ============ 设计令牌 ============ */
:root {
  --cs-navy: #0b3d63;
  --cs-navy-600: #145a8a;
  --cs-navy-500: #1b6ea8;
  --cs-orange: #f59e0b;
  --cs-bg: #f6f9fc;
  --cs-surface: rgba(255, 255, 255, 0.82);
  --cs-line: #dbe7f3;
  --cs-line-strong: #c3d8e9;
  --cs-text: #12324a;
  --cs-muted: #5b7a99;
  --cs-radius-sm: 10px;
  --cs-radius-md: 14px;
  --cs-radius-lg: 16px;
  --cs-shadow-1: 0 1px 2px rgba(11, 61, 99, 0.04), 0 6px 18px rgba(11, 61, 99, 0.07);
  --cs-shadow-2: 0 2px 4px rgba(11, 61, 99, 0.06), 0 14px 34px rgba(11, 61, 99, 0.12);
}
html, body, [class*="st-"] {
  font-family: "Microsoft YaHei UI", "Microsoft YaHei", "PingFang SC", "Segoe UI", sans-serif;
  color: var(--cs-text);
}

/* 背景：柔和双色光晕 */
.stApp {
  background:
    radial-gradient(1200px 600px at 8% -10%, rgba(20, 90, 138, 0.10), transparent 60%),
    radial-gradient(900px 500px at 100% 0%, rgba(245, 158, 11, 0.07), transparent 55%),
    linear-gradient(180deg, #f6f9fc 0%, #f2f7fb 100%);
}

/* ============ 页头：干净深蓝渐变 ============ */
.cs-hero {
  background: linear-gradient(135deg, #0b3d63 0%, #145a8a 58%, #1b6ea8 100%);
  border-radius: var(--cs-radius-lg);
  padding: 20px 26px 18px 26px;
  margin: 4px 0 16px 0;
  box-shadow: 0 10px 28px rgba(11, 61, 99, 0.22);
  border: 1px solid rgba(255, 255, 255, 0.12);
}
.cs-hero-title {
  color: #ffffff;
  margin: 8px 0 0 0;
  font-size: 1.85rem;
  font-weight: 700;
  letter-spacing: 1px;
  text-shadow: 0 1px 2px rgba(0, 0, 0, 0.15);
}
.cs-hero-sub {
  color: rgba(255, 255, 255, 0.84);
  margin: 8px 0 0 0;
  font-size: 0.9rem;
}
.cs-badge {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 30px;
  height: 30px;
  background: rgba(255, 255, 255, 0.16);
  color: #ffffff;
  border: 1px solid rgba(255, 255, 255, 0.32);
  border-radius: 8px;
  font-size: 0.82rem;
  font-weight: 600;
}

/* ============ 侧边栏 ============ */
[data-testid="stSidebar"] {
  background: linear-gradient(180deg, #eef5fb 0%, #e2edf7 100%);
  border-right: 1px solid var(--cs-line);
}
[data-testid="stSidebar"] h1 { color: var(--cs-navy); font-size: 1.45rem; }
[data-testid="stSidebar"] [role="radiogroup"] label {
  border-radius: var(--cs-radius-sm);
  padding: 7px 10px;
  margin: 2px 0;
  border: 1px solid transparent;
  transition: all 120ms ease;
}
[data-testid="stSidebar"] [role="radiogroup"] label:hover {
  background: rgba(11, 61, 99, 0.06);
}
[data-testid="stSidebar"] [role="radiogroup"] label:has(input:checked) {
  background: #ffffff;
  border-color: var(--cs-line-strong);
  box-shadow: 0 2px 8px rgba(11, 61, 99, 0.08);
}

/* ============ 指标卡片：玻璃拟态 ============ */
[data-testid="stMetric"] {
  background: var(--cs-surface);
  backdrop-filter: blur(10px);
  -webkit-backdrop-filter: blur(10px);
  border: 1px solid rgba(255, 255, 255, 0.9);
  border-radius: var(--cs-radius-md);
  padding: 14px 18px;
  box-shadow: var(--cs-shadow-1);
  transition: transform 140ms ease, box-shadow 140ms ease;
}
[data-testid="stMetric"]:hover { transform: translateY(-2px); box-shadow: var(--cs-shadow-2); }
[data-testid="stMetricLabel"] { color: var(--cs-muted); font-size: 0.82rem; letter-spacing: 0.3px; }
[data-testid="stMetricValue"] {
  color: var(--cs-navy);
  font-weight: 700;
  font-variant-numeric: tabular-nums;
  letter-spacing: 0.4px;
}

/* ============ 输入框 / 数字输入 ============ */
[data-baseweb="input"], .stTextInput input, .stNumberInput input {
  border-radius: var(--cs-radius-sm) !important;
  border: 1px solid var(--cs-line-strong) !important;
  background: #ffffff !important;
  transition: border-color 120ms ease, box-shadow 120ms ease;
}
[data-baseweb="input"]:focus-within, .stTextInput input:focus, .stNumberInput input:focus {
  border-color: var(--cs-navy) !important;
  box-shadow: 0 0 0 3px rgba(11, 61, 99, 0.12) !important;
}
.stNumberInput button {
  border-radius: 8px !important;
  border: 1px solid var(--cs-line) !important;
  background: #ffffff !important;
  color: var(--cs-navy) !important;
}
.stNumberInput button:hover { border-color: var(--cs-orange) !important; color: var(--cs-orange) !important; }

/* ============ 下拉框 ============ */
[data-baseweb="select"] > div:first-child {
  border-radius: var(--cs-radius-sm) !important;
  border: 1px solid var(--cs-line-strong) !important;
  background: #ffffff !important;
  transition: border-color 120ms ease, box-shadow 120ms ease;
}
[data-baseweb="select"] > div:first-child:hover { border-color: var(--cs-navy-500) !important; }
[data-baseweb="popover"] [role="listbox"] {
  border-radius: var(--cs-radius-sm) !important;
  border: 1px solid var(--cs-line) !important;
  box-shadow: var(--cs-shadow-2) !important;
  overflow: hidden;
}
[data-baseweb="popover"] [role="option"]:hover { background: rgba(11, 61, 99, 0.07) !important; }

/* ============ 滑块 ============ */
[data-testid="stSlider"] [role="slider"] {
  background: #ffffff !important;
  border: 3px solid var(--cs-navy) !important;
  box-shadow: 0 2px 6px rgba(11, 61, 99, 0.25) !important;
}
[data-testid="stSlider"] [data-testid="stTickBar"] { color: var(--cs-muted); }
[data-testid="stSlider"] [role="slider"]:hover { border-color: var(--cs-orange) !important; }

/* ============ 单选 / 复选框 ============ */
[role="radiogroup"] label:hover { color: var(--cs-navy); }
[data-testid="stCheckbox"] label:hover { color: var(--cs-navy); }
[data-testid="stCheckbox"] [data-testid="stCheckbox"] span[aria-checked="true"] { background: var(--cs-navy) !important; }

/* ============ 按钮 ============ */
.stButton > button, .stDownloadButton > button, [data-testid="stFormSubmitButton"] button {
  border-radius: var(--cs-radius-sm) !important;
  border: 1px solid var(--cs-line-strong) !important;
  background: #ffffff !important;
  color: var(--cs-navy) !important;
  font-weight: 500;
  padding: 0.42rem 1rem;
  transition: all 130ms ease;
}
.stButton > button:hover, .stDownloadButton > button:hover, [data-testid="stFormSubmitButton"] button:hover {
  border-color: var(--cs-orange) !important;
  color: var(--cs-orange) !important;
  background: #fffaf1 !important;
  transform: translateY(-1px);
}
.stButton > button[kind="primary"], .stButton > button[data-testid="stBaseButton-primary"] {
  background: linear-gradient(135deg, #0b3d63 0%, #145a8a 100%) !important;
  border-color: transparent !important;
  color: #ffffff !important;
  box-shadow: 0 4px 12px rgba(11, 61, 99, 0.28) !important;
}
.stButton > button[kind="primary"]:hover { background: linear-gradient(135deg, #145a8a 0%, #1b6ea8 100%) !important; }

/* ============ 折叠面板 / 标签页 / 表格 / 提示 ============ */
[data-testid="stExpander"] {
  border: 1px solid var(--cs-line) !important;
  border-radius: var(--cs-radius-md) !important;
  background: #ffffff !important;
  box-shadow: var(--cs-shadow-1);
  overflow: hidden;
}
[data-testid="stExpander"] summary:hover { background: rgba(11, 61, 99, 0.03); }
[data-testid="stTabs"] [data-baseweb="tab-list"] {
  background: rgba(255, 255, 255, 0.6);
  border-radius: var(--cs-radius-sm);
  padding: 4px;
  gap: 4px;
}
[data-testid="stTabs"] [data-baseweb="tab"] {
  border-radius: 8px;
  padding: 6px 14px;
}
[data-testid="stTabs"] [aria-selected="true"] {
  background: #ffffff !important;
  color: var(--cs-navy) !important;
  box-shadow: 0 2px 6px rgba(11, 61, 99, 0.10);
}
[data-testid="stDataFrame"], [data-testid="stTable"] {
  border: 1px solid var(--cs-line) !important;
  border-radius: var(--cs-radius-md) !important;
  overflow: hidden;
  box-shadow: var(--cs-shadow-1);
}
[data-testid="stAlert"] {
  border-radius: var(--cs-radius-md) !important;
  border: 1px solid var(--cs-line) !important;
}

/* ============ 图表 / 其他 ============ */
[data-testid="stPlotlyChart"] {
  background: transparent;
  border: none;
  padding: 0;
  box-shadow: none;
}
hr { border-color: #e2ebf3; }
[data-testid="stCaptionContainer"], .stCaption { color: var(--cs-muted); }

/* 隐藏 Streamlit 的开发提示浮层（AI 编码提示等） */
[data-testid="stToast"], [data-testid="stNotification"], .stToast { display: none !important; }

/* 滚动条 */
::-webkit-scrollbar { width: 8px; height: 8px; }
::-webkit-scrollbar-track { background: transparent; }
::-webkit-scrollbar-thumb { background: rgba(11, 61, 99, 0.18); border-radius: 8px; }
::-webkit-scrollbar-thumb:hover { background: rgba(11, 61, 99, 0.32); }

/* 内置 Material Symbols 字体（离线环境） */
@font-face {
  font-family: "Material Symbols Rounded";
  font-style: normal;
  font-weight: 100 700;
  src: url("/app/static/material-symbols-rounded.woff2") format("woff2");
}
[class*="material-symbols"], [class*="material-icons"],
[data-testid="stIconMaterial"] {
  font-family: "Material Symbols Rounded", sans-serif !important;
  font-feature-settings: "liga";
  -webkit-font-feature-settings: "liga";
  font-variation-settings: "FILL" 0, "wght" 400, "GRAD" 0, "opsz" 24;
}
</style>
"""


def inject_css() -> None:
    """注入全站样式（每个页面渲染时调用一次）。"""
    st.markdown(_CSS, unsafe_allow_html=True)
