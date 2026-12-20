"""CapeSafe 航线风险页入口。

运行方式：
- 双击同目录的 ``start.bat``；或
- 在项目根目录执行 ``py -m streamlit run app.py``。

当前仓库只有航线页面本身，核心模块（``core.route`` / ``core.data``）接入后，
海况热力背景和航线风险计算会自动生效。
"""

from __future__ import annotations

import sys
from pathlib import Path

import streamlit as st

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

st.set_page_config(
    page_title="CapeSafe 航线风险",
    page_icon=":material/route:",
    layout="wide",
)

from ui.page_route import render  # noqa: E402

render()
