# -*- coding: utf-8 -*-
"""CapeSafe 界面公共部件：统一页头、未联调页面的占位卡片。

四页共用一套排版，保证答辩现场翻页时标题层级、字号、间距一致。
"""

from __future__ import annotations

import streamlit as st


def page_header(title: str, subtitle: str, badge: str | None = None) -> None:
    """统一页头：大标题 + 一行说明 + 分隔线。"""
    st.title(f"{badge} {title}" if badge else title)
    st.caption(subtitle)
    st.divider()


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


def pan_figure(figure):
    """统一图表交互：左键按住拖动 = 平移，滚轮 = 缩放（dragmode 是 layout 属性）。"""
    figure.update_layout(dragmode="pan")
    return figure
