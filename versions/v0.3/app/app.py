# -*- coding: utf-8 -*-
"""CapeSafe 应用入口：好望角海域极端海浪智能识别与航行风险预警系统。

四个功能页面由侧边栏单选框切换，每个页面的入口都是无参 ``render()``：

======  ==========================  ==========================  ==========
页号     页面                        实现模块                    状态
======  ==========================  ==========================  ==========
①       海况监测                    ``ui.page_map``              可用（12-09）
②       极端海况识别                ``ui.page_extreme``          12-10 联调
③       航线风险                    ``ui.page_route``            12-11 联调
④       船型对比                    ``ui.page_compare``          12-12 联调
======  ==========================  ==========================  ==========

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
from ui import page_compare, page_extreme, page_map, page_route

APP_VERSION = "v0.2（2026-12-09）"
DATA_NOTE = "CMEMS WAVERYS 再分析 · 2016—2025 · 0.2° · 6 小时间隔"

#: (页号标签, 渲染函数, 侧边栏一句话说明, 状态)
PAGES: tuple[tuple[str, object, str, str], ...] = (
    (
        "① 海况监测",
        page_map.render,
        "月平均海浪场（有效波高 / 周期 / 波向）",
        "可用",
    ),
    (
        "② 极端海况识别",
        page_extreme.render,
        "P95/P99 阈值与超阈极端区",
        "12-10 联调",
    ),
    (
        "③ 航线风险",
        page_route.render,
        "沿程风险剖面与危险航段",
        "12-11 联调",
    ),
    (
        "④ 船型对比",
        page_compare.render,
        "三船型风险并列对比",
        "12-12 联调",
    ),
)

# Streamlit 要求 set_page_config 只调用一次，且必须是第一个 st 命令。
st.set_page_config(
    page_title="CapeSafe · 好望角海浪风险",
    page_icon="🌊",
    layout="wide",
    initial_sidebar_state="expanded",
)


def _render_sidebar() -> str:
    """画侧边栏并返回当前选中的页号标签。"""
    st.sidebar.title("🌊 CapeSafe")
    st.sidebar.caption("好望角海域极端海浪智能识别与航行风险预警系统")

    labels = [label for label, _, _, _ in PAGES]
    choice = st.sidebar.radio("功能页面", labels, index=0, key="nav_page")

    descriptions = {label: desc for label, _, desc, _ in PAGES}
    st.sidebar.caption(descriptions[choice])

    st.sidebar.divider()
    with st.sidebar.expander("开发进度", expanded=False):
        for label, _, desc, state in PAGES:
            st.markdown(f"- **{label}**：{state} — {desc}")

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
    """应用主流程：侧边栏选页 → 调对应 render()。"""
    choice = _render_sidebar()
    renderers = {label: render for label, render, _, _ in PAGES}
    renderers[choice]()


if __name__ == "__main__":
    main()
