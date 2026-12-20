"""柱状对比图演示入口。

运行：

    py -m streamlit run app.py

页面实现位于 ``ui/page_compare.py``，入口只负责路径注册、页面配置和调用
``render()``。
"""

from __future__ import annotations

import sys
from pathlib import Path

import streamlit as st

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

# 直接 python app.py 不会启动 Streamlit 运行时，给出明确提示。
if not st.runtime.exists():
    raise SystemExit(
        "这是 Streamlit 应用，不能用 python app.py 直接运行。\n"
        "请用： py -m streamlit run app.py"
    )

st.set_page_config(
    page_title="船型风险对比",
    page_icon=":material/bar_chart:",
    layout="wide",
)

from ui.page_compare import render  # noqa: E402

render()
