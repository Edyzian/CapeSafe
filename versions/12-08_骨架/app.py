# -*- coding: utf-8 -*-
"""CapeSafe 应用入口（v0.1 骨架版 · 2026-12-08）。

本版目标（任务书 12-08）：**空壳能切换**。
侧边栏四个功能页，各页先返回占位文字；数据与算法接口按排期接入：

======  ==========================  ==========================
页号     页面                        状态
======  ==========================  ==========================
①       海况监测                    12-09 接 load_field 出图
②       极端海况识别                12-10 接阈值掩膜
③       航线风险                    12-11 接 route_profile
④       船型对比                    12-12 接 risk_index
======  ==========================  ==========================

运行::

    pip install -r requirements.txt
    streamlit run app.py
"""

from __future__ import annotations

import sys
from pathlib import Path

# 保证从任意目录启动时 ui 包都能导入
PROJECT_ROOT = Path(__file__).resolve().parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import streamlit as st

from ui import page_compare, page_extreme, page_map, page_route

APP_VERSION = "v0.1（2026-12-08 骨架）"

#: (页号标签, 渲染函数, 侧边栏一句话说明, 状态)
PAGES: tuple[tuple[str, object, str, str], ...] = (
    ("① 海况监测", page_map.render, "月平均海浪场（有效波高 / 周期 / 波向）", "12-09 出图"),
    ("② 极端海况识别", page_extreme.render, "P95/P99 阈值与超阈极端区", "12-10 联调"),
    ("③ 航线风险", page_route.render, "沿程风险剖面与危险航段", "12-11 联调"),
    ("④ 船型对比", page_compare.render, "三船型风险并列对比", "12-12 联调"),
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

    st.sidebar.divider()
    st.sidebar.markdown("**接口状态**")
    st.sidebar.info(
        "本版仅页面骨架：数据层 `core/data.py` 与算法层 `core/api.py` "
        "按排期接入，接口约定见《接口清单.md》。",
        icon="🛠️",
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
