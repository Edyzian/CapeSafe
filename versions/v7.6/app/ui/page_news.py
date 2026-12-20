# -*- coding: utf-8 -*-
"""极端事件新闻子页：事件简报 + 外部检索 + 数据来源（不伪造报道）。

由 ② 极端海况识别页“打开事件新闻页”进入：``session_state["_page_override"]="news"``，
选中事件保存在 ``session_state["extreme_news_selection"]``（:class:`NewsSelection`）。
返回按钮清除 ``_page_override`` 并 rerun；无选中事件时展示空态与返回入口。
"""

from __future__ import annotations

import html
from pathlib import Path
from urllib.parse import urlparse

import streamlit as st

from ui.common import (
    card_head,
    empty_state,
    inject_page_css,
    kpi_row,
    note_box,
    render_footer,
)
from ui.extreme_model import DATA_PRODUCT_URL, QUANTILE_BY_LEVEL, NewsSelection
from ui.palette import VALUE_MAX

_CSS_PATH = Path(__file__).resolve().parent / "_page12.css"

#: 从 ② 页底部按钮进入新闻子页时，浏览器会保留原滚动位置；这里在子页渲染后滚回顶部，
#: 确保事件标题与 KPI 出现在首屏（st.html 默认不执行脚本，需显式允许）。
_SCROLL_TOP_HTML = """
<script>
(function () {
  function toTop() {
    try {
      var nodes = [
        document.querySelector('[data-testid="stMain"]'),
        document.querySelector('[data-testid="stAppViewContainer"]'),
        document.querySelector('.stApp'),
        document.scrollingElement,
        document.documentElement,
        document.body
      ];
      nodes.forEach(function (el) { if (el) { el.scrollTop = 0; } });
      window.scrollTo(0, 0);
    } catch (err) { /* 滚动失败不影响内容 */ }
  }
  toTop();
  requestAnimationFrame(toTop);
  setTimeout(toTop, 80);
  setTimeout(toTop, 260);
  setTimeout(toTop, 520);
})();
</script>
"""


def _inject_css() -> None:
    try:
        inject_page_css(_CSS_PATH.read_text(encoding="utf-8"))
    except OSError:
        pass


def _scroll_to_top() -> None:
    """新闻子页渲染完成后回到顶部（放在页面末尾调用，确保标题已挂载）。"""
    try:
        st.html(_SCROLL_TOP_HTML, unsafe_allow_javascript=True)
    except TypeError:  # 兼容不支持该参数的旧版 Streamlit
        pass


def _host(url: str) -> str:
    netloc = urlparse(url).netloc or url
    return netloc[4:] if netloc.startswith("www.") else netloc


_COLOR_BANDS: tuple[tuple[float, str, str], ...] = (
    (0.0, "0–2 m", "深蓝—青"),
    (2.0, "2–4 m", "青—海绿"),
    (4.0, "4–6 m", "海绿—黄绿"),
    (6.0, "6–8 m", "黄—橙"),
    (8.0, "≥8 m", "橙红—信号红"),
)


def _color_band(value: float) -> tuple[str, str]:
    """按固定 0–8 标准色阶给出峰值所在分箱与色带描述（文字辅助，不只靠颜色）。"""
    band = _COLOR_BANDS[0]
    for item in _COLOR_BANDS:
        if value >= item[0]:
            band = item
    return band[1], band[2]


def _back_button(key: str, *, label: str = "返回极端识别", primary: bool = False) -> bool:
    return st.button(
        label,
        key=key,
        icon=":material/arrow_back:",
        type="primary" if primary else "secondary",
        width="stretch",
        help="清除新闻子页状态，回到极端海况识别页（保留当前选中的极端区）。",
    )


def _go_back() -> None:
    """返回极端识别页：清子页状态，并让 ② 页渲染后滚回顶部。"""
    st.session_state["_scroll_top_once"] = True
    st.session_state.pop("_page_override", None)
    st.rerun()


def _scale_with_threshold(threshold: float, level: str) -> str:
    """固定 0–8 标准色标 + 阈值打点（与 ② 页同一语言）。"""
    position = min(max(threshold / VALUE_MAX * 100.0, 3.0), 97.0)
    ticks = "".join(f"<span>{tick}</span>" for tick in range(0, 9))
    return f"""
<div class="cs-scale cs-ext-scale cs-news-scale" role="group" aria-label="有效波高 Hs 固定 0–8 标准色标；{level} 阈值 {threshold:.2f} m，红区为月均有效波高 ≥ 阈值">
  <div class="cs-scale-head"><span class="cs-scale-title">有效波高 Hs<span class="cs-scale-unit">m</span></span><span class="cs-scale-note">固定色标 0–8 · 标准色</span></div>
  <div class="cs-scale-strip" aria-hidden="true"></div>
  <div class="cs-scale-ticks" aria-hidden="true">{ticks}</div>
  <div class="cs-thr-axis"><span class="cs-thr-pin" style="left:{position:.2f}%"><i aria-hidden="true"></i>{level} 阈值 {threshold:.2f} m · 红区 ≥ 阈值</span></div>
</div>
"""


def _news_header(selection: NewsSelection | None) -> None:
    """事件头：眉题、标题、导语、标签；右侧放返回按钮。"""
    columns = st.columns([3.6, 1], gap="medium", vertical_alignment="center")
    with columns[0]:
        if selection is not None:
            event = selection.event
            eyebrow = "EVENT BRIEF / 极端事件简报"
            title = f"极端事件新闻 · 极端区 {event.event_id}"
            lead = (
                f"{selection.year} 年 {selection.month} 月 · {selection.level} 空间分位 · "
                f"事件 {event.event_id} / {selection.event_count} · 峰值 {event.peak_swh:.2f} m"
            )
            tags = (
                f'<span class="cs-tag"><span class="ms" aria-hidden="true">newspaper</span>外部检索链接</span>'
                f'<span class="cs-tag"><span class="ms" aria-hidden="true">crisis_alert</span>8 邻域连通事件</span>'
                f'<span class="cs-tag"><span class="ms" aria-hidden="true">info</span>月均场识别</span>'
            )
            crumb = (
                '<nav class="cs-news-crumb" aria-label="面包屑">'
                '<span>02 极端海况识别</span><span aria-hidden="true">/</span><span>事件简报</span></nav>'
            )
        else:
            eyebrow = "EVENT BRIEF / 极端事件简报"
            title = "极端事件新闻"
            lead = "尚未选择极端事件；请返回极端识别页，点击红区、编号或事件列表后再打开新闻页。"
            tags = '<span class="cs-tag"><span class="ms" aria-hidden="true">newspaper</span>外部检索链接</span>'
            crumb = (
                '<nav class="cs-news-crumb" aria-label="面包屑">'
                '<span>02 极端海况识别</span><span aria-hidden="true">/</span><span>事件简报</span></nav>'
            )
        st.html(
            f"""
<section class="cs-page-head cs-news-head">
  <div class="cs-page-head-main">
    {crumb}
    <div class="cs-eyebrow"><span class="cs-page-no">02</span><span class="cs-eyebrow-rule" aria-hidden="true"></span>{html.escape(eyebrow)}</div>
    <h1>{html.escape(title)}</h1>
    <p class="cs-lead">{html.escape(lead)}</p>
    <div class="cs-tag-row">{tags}</div>
  </div>
  <div class="cs-page-watermark" aria-hidden="true">02</div>
</section>
"""
        )
    with columns[1]:
        if _back_button("news_back_top"):
            _go_back()


def _search_links_html(selection: NewsSelection) -> str:
    link_rows = []
    for index, (label, url) in enumerate(selection.links, start=1):
        link_rows.append(
            f'<a class="cs-news-link" href="{html.escape(str(url), quote=True)}" target="_blank" rel="noopener noreferrer">'
            f'<span class="cs-news-link-no">{index:02d}</span>'
            f'<span class="cs-news-link-body"><b>{html.escape(str(label))}</b>'
            f'<small>{html.escape(_host(str(url)))} · 外部检索 · 新窗口打开</small></span>'
            f'<span class="cs-news-link-arrow ms" aria-hidden="true">open_in_new</span></a>'
        )
    source = (
        f'<a class="cs-news-link cs-news-link--source" href="{html.escape(DATA_PRODUCT_URL, quote=True)}" target="_blank" rel="noopener noreferrer">'
        '<span class="cs-news-link-no">DS</span>'
        '<span class="cs-news-link-body"><b>CMEMS WAVERYS 海浪产品说明（数据来源）</b>'
        f'<small>{html.escape(_host(DATA_PRODUCT_URL))} · 数据产品主页 · 新窗口打开</small></span>'
        '<span class="cs-news-link-arrow ms" aria-hidden="true">open_in_new</span></a>'
    )
    return f"""
<div class="cs-news-links">
  {''.join(link_rows)}
</div>
<div class="cs-news-subhead"><span class="ms" aria-hidden="true">newspaper</span><span>数据来源</span></div>
<div class="cs-news-links">{source}</div>
<div class="cs-news-keywords">
  <span>检索建议</span>
  <span class="cs-chip"><i></i>好望角 极端海浪 {selection.year} 年 {selection.month} 月</span>
  <span class="cs-chip"><i></i>Cape of Good Hope extreme waves {selection.year}-{selection.month:02d}</span>
  <span class="cs-chip"><i></i>好望角 大浪 航运</span>
</div>
"""


def _event_lead(selection: NewsSelection) -> str:
    event = selection.event
    threshold = float(selection.threshold)
    level = str(selection.level)
    lon_span = event.lon_max - event.lon_min
    lat_span = event.lat_max - event.lat_min
    edge = "峰值点紧邻图幅南缘（42.0°S）" if event.peak_lat <= -41.5 else "峰值点位于研究区海域内"
    return (
        f"{selection.year} 年 {selection.month} 月，研究区月均有效波高场 {level} 阈值为 <b>{threshold:.2f} m</b>。"
        f"极端区 {event.event_id} 由 <b>{event.cells} 个</b> 8 邻域连通极端格点组成，"
        f"峰值月均有效波高 <b>{event.peak_swh:.2f} m</b>、区域平均 <b>{event.mean_swh:.2f} m</b>；"
        f"中心位于 {event.center_lon:.2f}°E、{abs(event.center_lat):.2f}°S，峰值点位于 "
        f"{event.peak_lon:.2f}°E、{abs(event.peak_lat):.2f}°S，{edge}，覆盖约 "
        f"{lon_span:.1f}° 经度 × {lat_span:.1f}° 纬度。"
    )


def _facts_html(selection: NewsSelection) -> str:
    event = selection.event
    threshold = float(selection.threshold)
    level = str(selection.level)
    quantile_pct = QUANTILE_BY_LEVEL.get(level, 0.95) * 100.0
    edge = "图幅南缘（42.0°S）" if event.peak_lat <= -41.5 else "研究区海域内"
    facts = (
        ("事件编号", f"{event.event_id} / {selection.event_count}"),
        ("阈值等级", f"{level} · {quantile_pct:.0f}% 空间分位"),
        ("中心位置", f"{event.center_lon:.2f}°E · {abs(event.center_lat):.2f}°S"),
        ("峰值位置", f"{event.peak_lon:.2f}°E · {abs(event.peak_lat):.2f}°S"),
        ("覆盖范围", f"{event.lon_max - event.lon_min:.1f}° 经度 × {event.lat_max - event.lat_min:.1f}° 纬度"),
        ("峰值相对位置", edge),
    )
    items = "".join(
        f'<div class="cs-news-fact"><span>{html.escape(label)}</span><b>{html.escape(value)}</b></div>'
        for label, value in facts
    )
    return f'<div class="cs-news-facts">{items}</div>'


def render() -> None:
    """页面入口：事件新闻子页（由 app.py 画顶栏，高亮“极端海况识别”）。"""
    _inject_css()
    selection = st.session_state.get("extreme_news_selection")
    if not isinstance(selection, NewsSelection):
        selection = None

    _news_header(selection)

    if selection is None:
        with st.container(key="card_news_empty"):
            empty_state(
                "尚未选择极端事件",
                "请返回极端识别页，点击地图上的红区、白底红圈编号或事件列表，再点击“打开事件新闻页”。",
                icon="newspaper",
            )
            back_cols = st.columns([1, 0.55, 1], gap="small")
            with back_cols[1]:
                if _back_button("news_back_empty", label="返回极端识别页", primary=True):
                    _go_back()
        render_footer(
            note="事件新闻为外部检索链接，不代表已核实报道；事件由月均场空间分位识别得到，仅用于界面识别演示。"
        )
        _scroll_to_top()
        return

    event = selection.event
    threshold = float(selection.threshold)
    level = str(selection.level)
    cells = int(event.cells)
    mean_swh = float(event.mean_swh)
    band_label, band_color = _color_band(float(event.peak_swh))

    # ---------- KPI ----------
    kpi_row(
        [
            {
                "label": "峰值月均波高",
                "value": f"{event.peak_swh:.2f}",
                "unit": "m",
                "hint": f"极端区 {event.event_id} · {selection.year} 年 {selection.month} 月",
                "tone": "danger",
                "icon": "waves",
                "tag": "PEAK",
            },
            {
                "label": "极端格点数",
                "value": f"{cells}",
                "unit": "个",
                "hint": "8 邻域连通极端格点 · 月均场 ≥ 阈值",
                "tone": "accent2",
                "icon": "location_on",
                "tag": "CELLS",
            },
            {
                "label": "判定阈值",
                "value": f"{threshold:.2f}",
                "unit": "m",
                "hint": f"{level} = {QUANTILE_BY_LEVEL.get(level, 0.95) * 100:.0f}% 空间分位 · 固定 0–8 标度",
                "tone": "accent",
                "icon": "speed",
                "tag": level,
            },
            {
                "label": "区域平均波高",
                "value": f"{mean_swh:.2f}",
                "unit": "m",
                "hint": "极端区全部格点的月均有效波高均值",
                "tone": "warning",
                "icon": "auto_awesome",
                "tag": "MEAN",
            },
        ]
    )

    # ---------- 主区：事件简报 + 检索 / 标度 ----------
    with st.container(key="news_main"):
        main_col, side_col = st.columns([1.42, 1], gap="medium")

        with main_col:
            with st.container(key="card_news_brief"):
                card_head(
                    "事件简报",
                    f"{selection.year} 年 {selection.month} 月 · {level} 空间分位 · 极端区 {event.event_id} / {selection.event_count}",
                    eyebrow="EVENT BRIEF / 01",
                    meta="月均场识别",
                    icon="newspaper",
                )
                st.html(
                    f"""
<div class="cs-news-brief">
  <p class="cs-news-lead">{_event_lead(selection)}</p>
  {_facts_html(selection)}
  <div class="cs-news-narrative">
    <p><b>尺度判断</b>：按固定 0–8 标准色标，本事件峰值 {event.peak_swh:.2f} m 位于 <b>{band_label}</b> 分箱（{band_color}区间，色标位置约 {event.peak_swh:.1f} / 8）；红区为月均有效波高 ≥ 阈值 {threshold:.2f} m 的极端格点，属于当月月均场的高值带。</p>
    <p><b>阅读提示</b>：该极端区是当月 {selection.event_count} 个 8 邻域连通极端区之一；月均场识别刻画的是月尺度高值区，不能定位某一次风暴的具体日期，也不代表已发生经核实的灾害事件。</p>
  </div>
</div>
"""
                )
                st.html(
                    note_box(
                        "口径与限制",
                        "本事件由当月月均有效波高场的空间分位阈值（P95 / P99）与 8 邻域连通识别得到，"
                        "仅用于界面识别演示；逐格点完整时间轴 P95/P99 口径保留在 <b>core.api.month_extreme</b>，本页未启用。"
                        "事件位置、范围与峰值均来自随包 CMEMS WAVERYS 再分析数据。",
                        icon="info",
                        tone="accent",
                    )
                )

        with side_col:
            with st.container(key="card_news_links"):
                card_head(
                    "新闻检索与数据来源",
                    "外部检索 · 按年月自动生成 · 不伪造报道",
                    eyebrow="EXTERNAL SEARCH",
                    meta="外部链接",
                    icon="open_in_new",
                )
                st.html(
                    '<p class="cs-news-search-note">页面不内置新闻数据库；以下链接按所选年月自动生成检索页，'
                    "便于进一步核对同期公开报道，请以权威来源为准。所有外部链接在新窗口打开，不代表已核实报道。</p>"
                )
                st.html(_search_links_html(selection))

            with st.container(key="card_news_scale"):
                card_head(
                    "固定 0–8 标度与阈值",
                    f"事件峰值与 {level} 阈值在统一色标上的位置",
                    eyebrow="STANDARD SCALE / 0–8",
                    meta="固定色标 0–8",
                    icon="speed",
                )
                st.html(_scale_with_threshold(threshold, level))
                st.html(
                    f'<div class="cs-card-foot"><span class="cs-card-foot-note">'
                    f"红区 = 月均有效波高 ≥ {level} 阈值（{threshold:.2f} m）；峰值 {event.peak_swh:.2f} m "
                    f"在 0–8 标度上的位置约 {event.peak_swh / VALUE_MAX * 100:.0f}%。四页与总览共用同一 0–8 标准色，"
                    "跨年月、跨页面颜色语义不变。</span></div>"
                )
                if _back_button("news_back_bottom", label="返回极端识别页", primary=True):
                    _go_back()
                st.html(
                    '<div class="cs-event-cta-note"><span class="ms" aria-hidden="true">info</span>'
                    "<span>返回后保留当前选中的极端区，可继续切换事件或查看同月年际对比。</span></div>"
                )

    # ---------- 口径折叠 ----------
    with st.expander("口径与方法 · 数据说明", expanded=False):
        st.html(
            """
<ul class="cs-news-method">
  <li><b>阈值口径</b>：P95 / P99 取当月月均有效波高场在有效海域（忽略 NaN）上的空间分位；月均场由当月逐 6 h 时次平均得到。</li>
  <li><b>事件识别</b>：月均有效波高 ≥ 阈值的格点按 8 邻域连通区编号，事件编号按扫描顺序生成；编号与格点数可在 ② 极端海况识别页地图与事件列表中核对。</li>
  <li><b>新闻链接</b>：按年月自动生成 Bing / 百度等检索入口，不伪造具体报道、不代表已核实新闻；事件相关报道请以权威来源为准。</li>
  <li><b>数据来源</b>：CMEMS WAVERYS 全球海浪再分析产品（GLOBAL_MULTIYEAR_WAV_001_032）、项目随包离线数据与 Natural Earth 海岸线；不依赖在线瓦片或外部服务。</li>
  <li><b>尺度限制</b>：月均场空间分位仅用于界面识别演示，不能定位单次风暴日期；逐格点完整时间轴 P95/P99 口径保留在 core.api.month_extreme，本页未启用。</li>
</ul>
"""
        )

    render_footer(
        note="事件新闻为外部检索链接，不代表已核实报道；事件由月均场空间分位识别得到，仅用于界面识别演示。"
    )
    _scroll_to_top()
