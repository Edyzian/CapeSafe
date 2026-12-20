# -*- coding: utf-8 -*-
"""CapeSafe 应用入口：好望角海域极端海浪智能识别与航行风险预警系统。

四个功能页面由侧边栏单选框切换，每个页面的入口都是无参 ``render()``：

======  ==========================  ==========================  ==========
页号     页面                        实现模块                    状态
======  ==========================  ==========================  ==========
①       海况监测                    ``ui.page_map``              可用
②       极端海况识别                ``ui.page_extreme``          可用（含事件新闻）
③       航线风险                    ``ui.page_route``            可用
④       船型对比                    ``ui.page_compare``          可用
事件新闻  (不在侧边栏，由 ② 页跳转)   ``ui.page_news``             可用
======  ==========================  ==========================  ==========

事件新闻不占侧边栏：在 ② 页点击红区编号 → 弹窗 → 「打开事件新闻页」，
通过 ``session_state["_page_override"]="news"`` 切到新闻页，新闻页可返回。

运行方式（在项目根目录执行）::

    pip install -r requirements.txt
    streamlit run app.py

注意：这是 Streamlit 应用，**不能**用 ``python app.py`` 直接运行。
"""

from __future__ import annotations

import sys
from pathlib import Path

# 保证从任意目录启动（streamlit run D:/.../app.py）时 core / ui 都能导入
PROJECT_ROOT = Path(__file__).resolve().parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import streamlit as st

from core import data as cdata
from ui import page_compare, page_extreme, page_map, page_news, page_route

APP_VERSION = "v2.7（2026-12-12）"
DATA_NOTE = "CMEMS WAVERYS 再分析 · 2016—2025 · 0.2° · 6 小时间隔"

#: 页面覆盖键：值为 "news" 时渲染事件新闻页（不占侧边栏）
PAGE_OVERRIDE_KEY = "_page_override"

#: (页号标签, 渲染函数, 侧边栏一句话说明, 状态)
PAGES: tuple[tuple[str, object, str, str], ...] = (
    (
        "① 海况监测",
        page_map.render,
        "月平均海浪场（有效波高 / 周期 / 波向）",
        "可用（12/10）",
    ),
    (
        "② 极端海况识别",
        page_extreme.render,
        "P95/P99 阈值与超阈极端区，红区可点开事件新闻",
        "可用（12/10）",
    ),
    (
        "③ 航线风险",
        page_route.render,
        "沿程风险剖面与危险航段",
        "可用（12/11）",
    ),
    (
        "④ 船型对比",
        page_compare.render,
        "三船型风险并列对比",
        "可用（12/12）",
    ),
)

# Streamlit 要求 set_page_config 只调用一次，且必须是第一个 st 命令。
st.set_page_config(
    page_title="CapeSafe · 好望角海浪风险",
    page_icon="🌊",
    layout="wide",
    initial_sidebar_state="expanded",
)


def _clear_page_override() -> None:
    """用户点了侧边栏任一项时，取消事件新闻页的覆盖状态。"""
    st.session_state.pop(PAGE_OVERRIDE_KEY, None)


def _render_sidebar() -> str:
    """画侧边栏并返回当前选中的页号标签。"""
    st.sidebar.title("🌊 CapeSafe")
    st.sidebar.caption("好望角海域极端海浪智能识别与航行风险预警系统")

    labels = [label for label, _, _, _ in PAGES]
    choice = st.sidebar.radio(
        "功能页面",
        labels,
        index=0,
        key="nav_page",
        on_change=_clear_page_override,
    )

    descriptions = {label: desc for label, _, desc, _ in PAGES}
    st.sidebar.caption(descriptions[choice])

    st.sidebar.divider()
    with st.sidebar.expander("开发进度", expanded=False):
        st.caption(
            "按任务书计划：12/10 地图 + 极端识别；12/11 航线；12/12 对比；"
            "12/13 修 bug 并冻结代码。当前四页均已按计划节点联调完成。"
        )
        for label, _, desc, state in PAGES:
            st.markdown(f"- **{label}**：{state} — {desc}")
        st.markdown("- **事件新闻**：可用（② 页跳转）")
        st.markdown("- **历史事故**：可用（③ 页底部，2016 年以来 11 起）")
        st.caption("③④ 页首次打开需读取 792 MB 十年风浪数据并算风险场，"
                   "约 10—30 秒；之后有缓存。")

    status = cdata.data_status()
    st.sidebar.divider()
    st.sidebar.markdown("**数据状态**")
    if status["available"]:
        years = status["years"]
        st.sidebar.success(
            f"数据就绪：{years[0]}—{years[-1]}，{status['n_files']} 个年度文件",
            icon="✅",
        )
        st.sidebar.caption(
            f"网格 {status['n_lat']}×{status['n_lon']}，"
            f"{status['time_step_hours']} 小时间隔；{DATA_NOTE}"
        )
        st.sidebar.caption(f"位置：`{status['data_root']}`")
    else:
        st.sidebar.error("数据未就绪：找不到 cmems_wave_YYYY.nc", icon="🗂️")
        if status.get("error"):
            st.sidebar.caption(status["error"])
        st.sidebar.caption(
            "请把 A 组数据包解压到项目 `data/` 目录，"
            "或设置环境变量 `CAPESAFE_DATA_DIR`。"
        )

    st.sidebar.caption(f"版本 {APP_VERSION}")
    return choice


def main() -> None:
    """应用主流程：事件新闻覆盖页 → 否则按侧边栏选页渲染。"""
    if st.session_state.get(PAGE_OVERRIDE_KEY) == "news":
        _render_sidebar()  # 保持侧边栏，避免布局跳变
        page_news.render()
        return

    choice = _render_sidebar()
    renderers = {label: render for label, render, _, _ in PAGES}
    renderers[choice]()


if __name__ == "__main__":
    main()
