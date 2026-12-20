"""v2.5：② 页删除检索链接、右侧默认显示第一个极端区、换年月自动刷新。"""
from pathlib import Path
import ast

p = Path(r"D:\work\Gao\capesafe\ui\page_extreme.py")
text = p.read_text(encoding="utf-8")

# 1) _render_news_panel：删除「新闻检索」段
old1 = '''    st.divider()
    st.markdown("**新闻检索**")
    st.caption("页面没有内置新闻数据库；以下链接按年月生成检索页，请以权威来源为准。")
    for label, url in selection.links:
        st.link_button(label, url, icon=":material/open_in_new:", width="stretch")

    st.divider()
    if st.button("收起新闻", icon=":material/keyboard_arrow_up:", width="stretch", key="extreme_close_news"):'''
new1 = '''    st.divider()
    if st.button("收起新闻", icon=":material/keyboard_arrow_up:", width="stretch", key="extreme_close_news"):'''
assert old1 in text, "未找到新闻检索段（右侧面板）"
text = text.replace(old1, new1, 1)

# 2) _show_event_dialog：删除外部检索段，保留数据来源链接
old2 = '''    st.markdown("**相关新闻与背景检索**")
    st.caption(
        "页面没有内置新闻数据库；以下链接按年月自动生成检索页，"
        "便于进一步核对同期报道，请以权威来源为准。"
    )
    for label, url in selection.links:
        st.link_button(
            label,
            url,
            icon=":material/open_in_new:",
            width="stretch",
        )
    st.markdown(
        f"[CMEMS WAVERYS 海浪产品说明（数据来源）]({DATA_PRODUCT_URL})"
    )'''
new2 = '''    st.markdown(
        f"[CMEMS WAVERYS 海浪产品说明（数据来源）]({DATA_PRODUCT_URL})"
    )'''
assert old2 in text, "未找到新闻检索段（弹窗）"
text = text.replace(old2, new2, 1)

# 3) 右侧面板：默认第一个极端区 + 换年月自动刷新
helper = '''def _ensure_panel_selection(year: int, month: int, level: str, extremes: object) -> None:
    """右侧面板默认显示第一个极端区；年月或阈值变化时自动切换，避免残留旧事件。"""
    period = (int(year), int(month), level, int(extremes.event_count))
    if st.session_state.get("_extreme_panel_period") == period:
        return
    st.session_state["_extreme_panel_period"] = period
    if getattr(extremes, "events", None):
        first = extremes.events[0]
        st.session_state["extreme_news_selection"] = NewsSelection(
            year=int(year),
            month=int(month),
            level=level,
            threshold=extremes.threshold,
            event_count=extremes.event_count,
            event=first,
            links=_news_links(int(year), int(month)),
        )
    else:
        st.session_state.pop("extreme_news_selection", None)


'''
anchor = "def _render_news_panel(selection: \"NewsSelection | None\") -> None:"
assert anchor in text
text = text.replace(anchor, helper + anchor, 1)

old3 = '''    with right_column:
        _render_news_panel(st.session_state.get("extreme_news_selection"))'''
new3 = '''    with right_column:
        _ensure_panel_selection(int(year), int(month), level, extremes)
        _render_news_panel(st.session_state.get("extreme_news_selection"))'''
assert old3 in text
text = text.replace(old3, new3, 1)

p.write_text(text, encoding="utf-8", newline="\n")
ast.parse(text)
print("② 页改动完成；行数:", len(text.splitlines()))
