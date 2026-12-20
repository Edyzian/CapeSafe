# -*- coding: utf-8 -*-
"""CapeSafe v7.5 应用入口：总览 + 五个主界面 + 事件新闻子页。

导航采用 URL 查询参数（``?page=home|map|extreme|route|compare|optimize``），
顶栏与总览四入口均为原生锚点链接，可整卡点击、可分享、可刷新；
事件新闻子页继续沿用 ``session_state["_page_override"]="news"``。
右上角主题按钮在 Aegean 晴海 / Abyss 夜航间切换，``?theme=`` 参数与页面链接
一起保留当前背景色调。

运行方式（在项目根目录执行）::

    streamlit run app.py
"""

from __future__ import annotations

import sys
from pathlib import Path

# 保证从任意目录启动（streamlit run D:/.../app.py）时 core / ui 都可导入
PROJECT_ROOT = Path(__file__).resolve().parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import streamlit as st

from ui import page_compare, page_extreme, page_home, page_map, page_news, page_route, page_optimize
from ui.common import inject_css, inject_theme_widget_js, render_topbar
from ui.theme import apply_theme_request

APP_VERSION = "v7.5 (2026-12-15)"
PAGE_OVERRIDE_KEY = "_page_override"
DEFAULT_PAGE = "home"

#: 路由键 → 渲染函数（与顶栏 / 总览入口保持一致）
PAGE_RENDERERS = {
    "home": page_home.render,
    "map": page_map.render,
    "extreme": page_extreme.render,
    "route": page_route.render,
    "compare": page_compare.render,
    "optimize": page_optimize.render,
}


def _resolve_page() -> str:
    """从 URL 查询参数解析当前页面；非法值回退总览。"""
    raw = st.query_params.get("page", DEFAULT_PAGE)
    if isinstance(raw, (list, tuple)):
        raw = raw[0] if raw else DEFAULT_PAGE
    key = str(raw).strip().lower()
    return key if key in PAGE_RENDERERS else DEFAULT_PAGE


def main() -> None:
    """应用主流程：主题与全局样式 → 顶栏 → 页面内容。"""
    st.set_page_config(
        page_title="CapeSafe · 好望角海域航行风险预警",
        page_icon="🌊",
        layout="wide",
        initial_sidebar_state="collapsed",
    )
    # 主题先于 CSS / 页面渲染同步：URL ?theme= → 会话状态 → URL 回写
    apply_theme_request()
    inject_css()

    # 事件新闻子页：不占顶栏入口，仍高亮“极端海况识别”
    if st.session_state.get(PAGE_OVERRIDE_KEY) == "news":
        render_topbar("extreme", news=True)
        with st.container(key="page_frame"):
            page_news.render()
        inject_theme_widget_js()
        return

    page_key = _resolve_page()
    render_topbar(page_key)
    with st.container(key="page_frame"):
        PAGE_RENDERERS[page_key]()
    # 放在页面内容之后：避免空的 st.html 容器在顶栏前占用垂直间距；
    # 脚本用 MutationObserver 补丁滑块轨道，即使后续 rerun 也会持续生效。
    inject_theme_widget_js()


if __name__ == "__main__":
    main()
