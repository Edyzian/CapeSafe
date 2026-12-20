"""极端事件新闻页：展示点击红区后选中事件的详细概述与外部新闻检索。"""

from __future__ import annotations

import streamlit as st

from ui.page_extreme import DATA_PRODUCT_URL, NewsSelection


def render() -> None:
    """页面入口：展示当前选中事件的完整新闻页。"""
    st.title("极端事件新闻")
    if st.button(
        "← 返回极端识别",
        icon=":material/arrow_back:",
        width="stretch",
        key="news_back_top",
    ):
        st.session_state.pop("_page_override", None)
        st.rerun()

    selection = st.session_state.get("extreme_news_selection")
    if not isinstance(selection, NewsSelection):
        st.info(
            "还没有选择极端事件。请先回到极端识别页，点击红区或白色编号标记。",
            title="暂无事件",
        )
        return

    event = selection.event
    st.caption(
        f"{selection.year} 年 {selection.month} 月 · {selection.level} · "
        f"事件 {event.event_id} / {selection.event_count}"
    )

    metric_columns = st.columns(3)
    metric_columns[0].metric("峰值月均波高", f"{event.peak_swh:.2f} m")
    metric_columns[1].metric("极端格点数", f"{event.cells} 个")
    metric_columns[2].metric("判定阈值", f"{selection.threshold:.2f} m")

    st.markdown(
        f"**位置**：事件中心约在 {event.center_lon:.2f}°E、"
        f"南纬 {abs(event.center_lat):.2f}°；峰值点位于 "
        f"{event.peak_lon:.2f}°E、南纬 {abs(event.peak_lat):.2f}°。"
        f"事件覆盖约 {event.lon_max - event.lon_min:.1f}° 经度 × "
        f"{event.lat_max - event.lat_min:.1f}° 纬度。"
    )
    st.markdown(
        "**事件概述**："
        f"该连通区由 {event.cells} 个 8 邻域极端格点组成，峰值月均有效波高 "
        f"{event.peak_swh:.2f} m，区域平均 {event.mean_swh:.2f} m，"
        f"达到当前 {selection.level} 阈值（{selection.threshold:.2f} m）。"
        "好望角外海位于西风带，常年受长周期涌浪影响；厄加勒斯暖流与冷空气前锋叠加时，"
        "海况可能快速转差。本页使用月平均场识别高值区，不能给出单次风暴的准确日期。"
    )

    st.divider()
    st.subheader("新闻检索")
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
    )

    st.divider()
    if st.button(
        "← 返回极端识别页",
        icon=":material/arrow_back:",
        width="stretch",
        key="news_back_bottom",
    ):
        st.session_state.pop("_page_override", None)
        st.rerun()
