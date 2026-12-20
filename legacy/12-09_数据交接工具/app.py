"""CapeSafe 极端海浪识别应用入口。

页面：
- page/extreme.py：极端识别主页面。
- page/news.py：点击红区后的事件新闻页面（通过弹窗内链接进入）。

在项目根目录运行：``streamlit run app.py``；Windows 可直接双击 ``start.bat``。
"""

from __future__ import annotations

import streamlit as st

if not st.runtime.exists():
    raise SystemExit(
        "这是 Streamlit 应用，不能用 python app.py 直接运行。\n"
        "请双击 start.bat，或执行： py -m streamlit run app.py"
    )

st.set_page_config(
    page_title="CapeSafe 极端海浪识别",
    page_icon=":material/waves:",
    layout="wide",
)

navigation = st.navigation(
    [
        st.Page(
            "page/extreme.py",
            title="极端识别",
            icon=":material/waves:",
            default=True,
            url_path="extreme",
            help="选择年份、月份和 P95/P99 阈值，查看极端海浪区并点击红区查看事件。",
        ),
        st.Page(
            "page/news.py",
            title="事件新闻",
            icon=":material/newspaper:",
            url_path="news",
            help="查看当前选中极端事件的概述和外部新闻检索入口。",
        ),
    ],
    position="hidden",
)
navigation.run()
