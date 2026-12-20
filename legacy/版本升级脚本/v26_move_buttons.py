"""v2.6：极端区切换按钮移到右侧事件新闻面板上方。"""
from pathlib import Path
import ast

p = Path(r"D:\work\Gao\capesafe\ui\page_extreme.py")
text = p.read_text(encoding="utf-8")

old = '''        # 极端区按钮：点一下右侧弹出该区新闻
        if extremes.events:
            st.markdown("#### 极端区（点击在右侧查看新闻）")
            for event in extremes.events:
                if st.button(
                    f"极端区 {event.event_id} · {event.cells} 格点 · "
                    f"峰值 {event.peak_swh:.2f} m · 中心 "
                    f"{event.center_lon:.1f}°E/{abs(event.center_lat):.1f}°S",
                    key=f"extreme_news_btn_{event.event_id}",
                    width="stretch",
                    icon=":material/newspaper:",
                ):
                    st.session_state["extreme_news_selection"] = NewsSelection(
                        year=int(year),
                        month=int(month),
                        level=level,
                        threshold=extremes.threshold,
                        event_count=extremes.event_count,
                        event=event,
                        links=_news_links(int(year), int(month)),
                    )
                    st.rerun()
            st.caption("点任一行，新闻在右侧面板显示；点右侧「收起新闻」可隐藏。")

    with right_column:
        _ensure_panel_selection(int(year), int(month), level, extremes)
        _render_news_panel(st.session_state.get("extreme_news_selection"))'''

new = '''    with right_column:
        _ensure_panel_selection(int(year), int(month), level, extremes)
        # 极端区切换按钮：放在右侧新闻面板上方，点击即切换右侧内容
        if extremes.events:
            st.markdown("**极端区（点击切换新闻）**")
            for event in extremes.events:
                if st.button(
                    f"极端区 {event.event_id} · {event.cells} 格点 · "
                    f"{event.peak_swh:.2f} m",
                    key=f"extreme_news_btn_{event.event_id}",
                    width="stretch",
                    icon=":material/newspaper:",
                    help=(
                        f"中心 {event.center_lon:.1f}°E / {abs(event.center_lat):.1f}°S，"
                        f"峰值 {event.peak_swh:.2f} m，{event.cells} 个极端格点"
                    ),
                ):
                    st.session_state["extreme_news_selection"] = NewsSelection(
                        year=int(year),
                        month=int(month),
                        level=level,
                        threshold=extremes.threshold,
                        event_count=extremes.event_count,
                        event=event,
                        links=_news_links(int(year), int(month)),
                    )
                    st.rerun()
            st.divider()
        _render_news_panel(st.session_state.get("extreme_news_selection"))'''

assert old in text, "未找到极端区按钮段"
text = text.replace(old, new, 1)
p.write_text(text, encoding="utf-8", newline="\n")
ast.parse(text)
print("按钮已移到右侧面板上方；行数:", len(text.splitlines()))
