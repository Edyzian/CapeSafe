"""极端识别页面：st.navigation 的页面脚本，内容由 ui.page_extreme.render() 提供。"""

from __future__ import annotations

import sys
from pathlib import Path

import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

try:
    from ui.page_extreme import render
except ModuleNotFoundError as exc:  # 依赖没装全时给出明确提示，而不是整页 traceback
    st.error(
        f"缺少依赖或模块 {exc.name or exc}。请先安装 requirements.txt 中的依赖，"
        "并保留本目录下的 core/ 与 data/raw/。",
        title="环境未安装完整",
    )
    st.stop()

render()
