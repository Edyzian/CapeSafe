"""CapeSafe 海浪数据应用入口。

运行：``streamlit run app.py``
页面脚本放在 page/ 目录，由 st.navigation 显式注册（不依赖 pages/ 自动发现）。
"""

import streamlit as st

# 直接 python app.py 时没有 Streamlit 运行时，页面不会启动，这里给出明确提示。
if not st.runtime.exists():
    raise SystemExit(
        "这是 Streamlit 应用，不能用 python app.py 直接运行。\n"
        "请用： py -m streamlit run app.py"
    )

st.set_page_config(page_title="CapeSafe 海浪数据", page_icon=":material/waves:", layout="wide")

navigation = st.navigation(
    [
        st.Page(
            "page/wave_map.py",
            title="波高地图",
            icon=":material/map:",
            url_path="wave-map",
            default=True,
        ),
    ],
    position="sidebar",
)
navigation.run()
