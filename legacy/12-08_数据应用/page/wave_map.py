"""波高地图页面：st.navigation 的页面脚本，内容由 ui.page_map.render() 提供。"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import streamlit as st

try:
    from ui.page_map import render
except ModuleNotFoundError as exc:  # 依赖没装全时给出明确提示，而不是整页 traceback
    st.error(
        f"缺少依赖 {exc.name}。请先运行 setup.bat（Windows）或 setup.sh（macOS/Linux），"
        "或执行 `python -m pip install -r requirements.txt`。",
        title="环境未安装完整",
    )
    st.stop()

render()
