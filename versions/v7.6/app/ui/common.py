# -*- coding: utf-8 -*-
"""CapeSafe 统一界面壳层与公共部件。

本模块负责：
* 顶栏导航（总览 / 五个主界面）与全局路由链接；
* 主题变量注入、全局 CSS（``_base.css``）、页面级 CSS 注入；
* 页头、KPI 卡片、标准 0–8 色标、风险等级图例、原生表格、页脚；
* Plotly 统一主题与渲染封装。

页面模块只需关注“本页内容”，不再各自写页头、侧边栏、全局样式或裸色值。
"""

from __future__ import annotations

import html
from pathlib import Path
from typing import Any, Iterable, Sequence
from urllib.parse import urlencode

import streamlit as st

from ui.palette import (
    RISK_LEVEL_COLORS,
    VALUE_MAX,
    VALUE_MIN,
    VALUE_TICKS,
    gradient_css,
)
from ui.theme import (
    THEME_QUERY_KEY,
    THEMES,
    current_theme_key,
    get_theme,
    next_theme_key,
    switch_theme,
)

APP_VERSION = "v7.6"
APP_NAME = "CapeSafe 好望角海域极端海浪智能识别与航行风险预警系统"
DATA_NOTE = "CMEMS WAVERYS 再分析 · 2016–2025 · 0.2° · 6 h"

#: 顶部导航：(key, 中文名, 英文名, 序号)
NAV_ITEMS: tuple[tuple[str, str, str, str], ...] = (
    ("home", "总览", "OVERVIEW", "00"),
    ("map", "海况监测", "SEA STATE", "01"),
    ("extreme", "极端海况识别", "EXTREMES", "02"),
    ("route", "航线风险", "VOYAGE", "03"),
    ("compare", "船型对比", "FLEET", "04"),
    ("optimize", "航向航速优化", "OPTIMIZE", "05"),
)

NAV_LABELS: dict[str, str] = {key: label for key, label, _, _ in NAV_ITEMS}
#: 兼容旧代码的无主题参数链接；新代码请使用 :func:`nav_url`，会自动带上当前主题
NAV_URLS: dict[str, str] = {key: f"?page={key}" for key in NAV_LABELS}


def nav_url(key: str, *, theme_key: str | None = None, **params: Any) -> str:
    """站内页面链接：自动附带当前主题，返回可直接放入 HTML 属性的安全字符串。

    例如 ``nav_url("route", stat="p95")`` → ``?page=route&stat=p95&theme=abyss``
    （``&`` 已转义为 ``&amp;``）。整页跳转或刷新后主题保持不变。
    """
    query: dict[str, str] = {"page": key}
    for name, value in params.items():
        if value is not None and value != "":
            query[name] = str(value)
    query[THEME_QUERY_KEY] = theme_key or current_theme_key()
    return "?" + urlencode(query).replace("&", "&amp;")

PAGE_KEYS: tuple[str, ...] = tuple(key for key, _, _, _ in NAV_ITEMS)
PAGE_NUMBERS: dict[str, str] = {key: number for key, _, _, number in NAV_ITEMS}

_BASE_DIR = Path(__file__).resolve().parent
_BASE_CSS_PATH = _BASE_DIR / "_base.css"

#: 交互配置：普通图表不抢占滚轮；地图单独开启滚轮缩放。
PLOT_CONFIG: dict[str, Any] = {
    "displayModeBar": False,
    "displaylogo": False,
    "scrollZoom": False,
    "doubleClick": "reset",
    "showTips": False,
    "responsive": True,
}
MAP_CONFIG: dict[str, Any] = {**PLOT_CONFIG, "scrollZoom": True}

_MARK_SVG = (
    '<svg viewBox="0 0 24 24" fill="none" aria-hidden="true">'
    '<path d="M3.2 15.4c2.2-2.5 4.2-2.5 6.4 0s4.2 2.5 6.4 0 3.4-2.2 5.2-.9" '
    'stroke="currentColor" stroke-width="1.9" stroke-linecap="round"/>'
    '<path d="M5.2 11.6 11.8 5.4l4.2 4 4.2-2.2" stroke="currentColor" stroke-width="1.9" '
    'stroke-linejoin="round" stroke-linecap="round"/>'
    '<circle cx="17.2" cy="5.6" r="1.4" fill="currentColor"/>'
    "</svg>"
)

#: 五个主界面的入口卡（总览用）
PORTALS: tuple[dict[str, str], ...] = (
    {
        "key": "map",
        "no": "01",
        "title": "海况监测",
        "en": "SEA STATE MONITORING",
        "desc": "逐月查看有效波高、平均周期与波向的十年再分析场；固定 0–8 标准色标，一眼读懂海况骨架。",
        "icon": "waves",
        "accent": "#137F9E",
        "stat": "0–8 标准色标",
        "stat_note": "月均场 · 2016–2025",
        "cta": "查看海况场",
    },
    {
        "key": "extreme",
        "no": "02",
        "title": "极端海况识别",
        "en": "EXTREME SEA DETECTION",
        "desc": "以月均场 P95 / P99 空间分位圈出极端高值区，按 8 邻域连通区编号，点击即可查看事件摘要。",
        "icon": "crisis_alert",
        "accent": "#D83A2E",
        "stat": "P95 / P99",
        "stat_note": "空间分位 · 连通事件",
        "cta": "识别极端区",
    },
    {
        "key": "route",
        "no": "03",
        "title": "航线风险",
        "en": "VOYAGE RISK",
        "desc": "切换分段大圆、平滑航线和遭遇修正，查看沿程风险、波高与方向谱。",
        "icon": "explore",
        "accent": "#F08A3A",
        "stat": "3 种算法",
        "stat_note": "沿程风险 · 危险航段",
        "cta": "评估航线",
    },
    {
        "key": "compare",
        "no": "04",
        "title": "船型对比",
        "en": "FLEET COMPARISON",
        "desc": "同一海况下集装箱船、散货船与油轮的并列风险画像；用权重差异解释“同浪不同险”。",
        "icon": "directions_boat",
        "accent": "#62C47C",
        "stat": "3 船型",
        "stat_note": "风险场 · 指标对比",
        "cta": "比较船型",
    },
    {
        "key": "optimize", "no": "05", "title": "航向航速优化",
        "en": "HEADING & SPEED", "icon": "tune", "accent": "#137F9E",
        "desc": "设置航速范围与风险上限，比较不同航路偏移下的风险、航时和燃油指数。",
        "stat": "4 项权重", "stat_note": "候选矩阵 · 方案对比", "cta": "比较方案",
    },
)


# ---------------------------------------------------------------------------
# 主题变量与样式注入
# ---------------------------------------------------------------------------
def _page_background(key: str) -> str:
    if key == "abyss":
        return (
            "radial-gradient(1000px 560px at 90% -12%, rgba(43,143,157,0.20), transparent 62%),"
            " radial-gradient(900px 520px at -2% 28%, rgba(255,180,84,0.055), transparent 58%),"
            " linear-gradient(180deg, #06131D 0%, #071824 48%, #06131D 100%)"
        )
    if key == "atlas":
        return (
            "repeating-linear-gradient(0deg, rgba(22,43,52,0.018) 0 1px, transparent 1px 4px),"
            " radial-gradient(900px 500px at 96% -10%, rgba(181,67,44,0.06), transparent 60%),"
            " linear-gradient(180deg, #F4F0E5 0%, #F2EEE3 55%, #EFEADD 100%)"
        )
    return (
        "radial-gradient(1100px 620px at 92% -10%, rgba(32,168,160,0.11), transparent 62%),"
        " radial-gradient(850px 480px at -4% 24%, rgba(232,97,60,0.055), transparent 58%),"
        " linear-gradient(180deg, #F4F8FA 0%, #F2F6F8 55%, #EFF5F7 100%)"
    )


def _theme_css_vars() -> str:
    theme = get_theme()
    colors = theme["colors"]
    layout = theme["layout"]
    fonts = theme["fonts"]
    key = theme["key"]
    active_bg = colors["accent"] if key == "abyss" else colors["ink"]
    active_fg = colors["accent_ink"] if key == "abyss" else colors["bg"]
    mark_fg = "#06202B" if key == "abyss" else "#FFFFFF"
    css = f"""
:root {{
  --cs-key: {key};
  --cs-font-sans: {fonts["sans"]};
  --cs-font-display: {fonts["display"]};
  --cs-font-serif: {fonts["serif"]};
  --cs-font-num: {fonts["num"]};
  --cs-font-mono: {fonts["mono"]};
  --cs-bg: {colors["bg"]};
  --cs-bg-soft: {colors["bg_soft"]};
  --cs-bg-deep: {colors["bg_deep"]};
  --cs-card: {colors["card"]};
  --cs-card-alt: {colors["card_alt"]};
  --cs-ink: {colors["ink"]};
  --cs-ink-soft: {colors["ink_soft"]};
  --cs-muted: {colors["muted"]};
  --cs-line: {colors["line"]};
  --cs-line-strong: {colors["line_strong"]};
  --cs-accent: {colors["accent"]};
  --cs-accent-2: {colors["accent_2"]};
  --cs-accent-soft: {colors["accent_soft"]};
  --cs-accent-ink: {colors["accent_ink"]};
  --cs-danger: {colors["danger"]};
  --cs-warning: {colors["warning"]};
  --cs-success: {colors["success"]};
  --cs-chip-bg: {colors["chip_bg"]};
  --cs-chip-line: {colors["chip_line"]};
  --cs-nav-bg: {colors["nav_bg"]};
  --cs-nav-border: {colors["nav_border"]};
  --cs-table-head: {colors["table_head"]};
  --cs-shadow-card: {colors["shadow_card"]};
  --cs-shadow-float: {colors["shadow_float"]};
  --cs-radius-xl: {layout["radius_xl"]};
  --cs-radius-lg: {layout["radius_lg"]};
  --cs-radius-md: {layout["radius_md"]};
  --cs-radius-sm: {layout["radius_sm"]};
  --cs-border-width: {layout["border_width"]};
  --cs-hero-bg: {layout["hero_bg"]};
  --cs-hero-border: {layout["hero_border"]};
  --cs-hero-ink: {layout["hero_ink"]};
  --cs-hero-muted: {layout["hero_muted"]};
  --cs-hero-accent: {layout["hero_accent"]};
  --cs-hero-em: {layout["hero_em"]};
  --cs-nav-active-bg: {active_bg};
  --cs-nav-active-fg: {active_fg};
  --cs-mark-fg: {mark_fg};
  --cs-page-bg: {_page_background(key)};
  --cs-scale-gradient: {gradient_css()};
  --cs-accent-2-soft: {colors["accent_2"]}18;
}}
"""
    return css


def inject_css() -> None:
    """注入主题变量与全局样式；应用入口每次 rerun 调用一次。"""
    css = _BASE_CSS_PATH.read_text(encoding="utf-8")
    st.markdown(
        f"<style>{_theme_css_vars()}\n{css}</style>",
        unsafe_allow_html=True,
    )


def inject_page_css(css: str) -> None:
    """页面模块注入本页专用样式（放在页面渲染开始处即可）。"""
    st.markdown(f"<style>{css}</style>", unsafe_allow_html=True)


_THEME_WIDGET_JS = """
<script>
(function () {
  // v7.6：Streamlit 原生滑块的"已填充"渐变由基础主题色写在内联样式里，无法仅靠 CSS
  // 变量改色。这里把滑块当前位置（thumb 的 left 百分比）写到轨道 CSS 变量上，
  // 再由 _base.css 用当前主题的 --cs-accent / --cs-line-strong 重绘轨道。幂等且跨 rerun 复用。
  if (window.__capesafeSliderTheme) { return; }
  window.__capesafeSliderTheme = true;
  function patch() {
    document.querySelectorAll('[data-testid="stSlider"] [role="group"]').forEach(function (group) {
      var thumb = group.querySelector('[data-rac][style*="position: absolute"]');
      if (!thumb || !thumb.parentElement) { return; }
      var track = thumb.parentElement.firstElementChild;
      if (!track) { return; }
      var left = thumb.style.left || '';
      if (!left) { return; }
      if (track.getAttribute('data-cs-slider-track') !== '1') {
        track.setAttribute('data-cs-slider-track', '1');
      }
      if (track.style.getPropertyValue('--cs-slider-fill') !== left) {
        track.style.setProperty('--cs-slider-fill', left);
      }
    });
  }
  var pending = false;
  function schedule() {
    if (pending) { return; }
    pending = true;
    requestAnimationFrame(function () { pending = false; patch(); });
  }
  new MutationObserver(schedule).observe(document.body, {
    subtree: true, childList: true, attributes: true, attributeFilter: ['style']
  });
  document.addEventListener('input', schedule, true);
  document.addEventListener('pointerup', schedule, true);
  schedule();
})();
</script>
"""

_MAP_ZOOM_JS = """
<script>
(function () {
  // v7.6：地图缩放/平移约束——初始视图就是最小视图。
  // 1) 滚轮/手势/框选缩放只允许放大；缩小最多回到初始范围，不能更小；
  // 2) 放大后往回缩最多回到初始范围；3) 平移不越出初始边界；
  // 4) 双击重置/自动缩放也回到初始视图。
  // 初始范围由 mapbase.style_map_figure 写入 layout.meta.capesafe_map（按各图实际初始范围）。
  if (window.__capesafeMapZoom) { return; }
  window.__capesafeMapZoom = true;
  var EPS = 1e-6;

  function sameRange(a, b) {
    return a && b && Math.abs(a[0] - b[0]) < EPS && Math.abs(a[1] - b[1]) < EPS;
  }

  function clampRange(cur, base) {
    var c0 = Number(cur[0]), c1 = Number(cur[1]);
    var b0 = Number(base[0]), b1 = Number(base[1]);
    if (!isFinite(c0) || !isFinite(c1) || c1 <= c0) { return [b0, b1]; }
    var span = c1 - c0;
    var baseSpan = b1 - b0;
    // 缩小到初始范围或更广：直接回到初始视图（最小视图）
    if (span >= baseSpan - EPS) { return [b0, b1]; }
    // 放大状态下平移：保持当前缩放跨度，但不越出初始边界
    if (c0 < b0) { c0 = b0; c1 = b0 + span; }
    if (c1 > b1) { c1 = b1; c0 = b1 - span; }
    return [c0, c1];
  }

  function initOne(gd) {
    if (!gd || gd.__csMapZoomBound) { return; }
    if (typeof gd.on !== "function" || !window.Plotly || typeof window.Plotly.relayout !== "function") { return; }
    var layout = gd.layout || {};
    var meta = layout.meta && layout.meta.capesafe_map;
    if (!meta || !meta.x || !meta.y) { return; }
    var baseX = [Number(meta.x[0]), Number(meta.x[1])];
    var baseY = [Number(meta.y[0]), Number(meta.y[1])];
    if (!isFinite(baseX[0]) || !isFinite(baseX[1]) || !isFinite(baseY[0]) || !isFinite(baseY[1])) { return; }
    gd.__csMapZoomBound = true;
    var busy = false;
    var pending = false;
    var raf = 0;
    var resetRequested = false;

    function currentRanges() {
      var fl = gd._fullLayout || {};
      var xr = fl.xaxis && fl.xaxis.range;
      var yr = fl.yaxis && fl.yaxis.range;
      if ((!xr || xr.length < 2) && gd.layout && gd.layout.xaxis) { xr = gd.layout.xaxis.range; }
      if ((!yr || yr.length < 2) && gd.layout && gd.layout.yaxis) { yr = gd.layout.yaxis.range; }
      if (!xr || !yr || xr.length < 2 || yr.length < 2) { return null; }
      return {x: [Number(xr[0]), Number(xr[1])], y: [Number(yr[0]), Number(yr[1])]};
    }

    function apply() {
      if (busy) { return; }
      var cur = currentRanges();
      if (!cur) { return; }
      var nx = clampRange(cur.x, baseX);
      var ny = clampRange(cur.y, baseY);
      if (resetRequested) {
        nx = baseX.slice();
        ny = baseY.slice();
        resetRequested = false;
      }
      if (sameRange(nx, cur.x) && sameRange(ny, cur.y)) { return; }
      busy = true;
      var released = false;
      function release() {
        if (released) { return; }
        released = true;
        busy = false;
        if (pending) { schedule(); }
      }
      try {
        var ret = window.Plotly.relayout(gd, {
          "xaxis.range": [nx[0], nx[1]],
          "yaxis.range": [ny[0], ny[1]]
        });
        if (ret && typeof ret.then === "function") {
          ret.then(function () { setTimeout(release, 25); }, release);
        } else {
          setTimeout(release, 60);
        }
      } catch (err) {
        release();
      }
      setTimeout(release, 700);
    }

    function schedule() {
      pending = true;
      if (raf) { return; }
      raf = requestAnimationFrame(function () {
        raf = 0;
        if (busy) { return; } // 保持 pending，等当前 relayout 完成后再执行
        pending = false;
        apply();
      });
    }

    gd.on("plotly_relayout", function (ev) {
      if (ev && (ev["xaxis.autorange"] || ev["yaxis.autorange"])) { resetRequested = true; }
      schedule();
    });
  }

  function scan() {
    try {
      if (!window.Plotly) { return; }
      var nodes = document.querySelectorAll(".js-plotly-plot");
      for (var i = 0; i < nodes.length; i++) { initOne(nodes[i]); }
    } catch (err) { /* 地图约束失败不应影响页面其他脚本 */ }
  }

  var scanPending = false;
  function scheduleScan() {
    if (scanPending) { return; }
    scanPending = true;
    requestAnimationFrame(function () { scanPending = false; scan(); });
  }

  try {
    new MutationObserver(scheduleScan).observe(document.body, {
      subtree: true, childList: true, attributes: true, attributeFilter: ["class", "style"]
    });
  } catch (err) {}
  window.addEventListener("resize", scheduleScan);
  setInterval(scan, 600);
  scan();
})();
</script>
"""


def inject_theme_widget_js() -> None:
    """启用滑块轨道主题重绘与地图缩放约束脚本；app 入口每次 rerun 调用一次。"""
    try:
        st.html(_THEME_WIDGET_JS + _MAP_ZOOM_JS, unsafe_allow_javascript=True)
    except TypeError:  # 兼容不支持 unsafe_allow_javascript 的旧版 Streamlit
        pass


def _write_html(markup: str) -> None:
    """输出自定义 HTML（不经 Markdown 解析，避免缩进/下划线被误处理）。"""
    st.html(markup)


# ---------------------------------------------------------------------------
# 顶栏与导航
# ---------------------------------------------------------------------------
def _data_status_text() -> tuple[str, bool]:
    try:
        from core import data as cdata

        status = cdata.data_status()
        if status.get("available"):
            years = status.get("years") or []
            span = f"{years[0]}–{years[-1]}" if years else "2016–2025"
            return f"数据就绪 · {span}", True
        return "数据待接入", False
    except Exception:  # noqa: BLE001 - 顶栏不应因数据检查失败而报错
        return "数据待接入", False


def render_topbar(active: str, *, news: bool = False) -> None:
    """绘制全宽吸顶导航：品牌 + 六个页面入口 + 数据/版本状态。"""
    theme = get_theme()
    status_text, ready = _data_status_text()
    links: list[str] = []
    for key, label, en, number in NAV_ITEMS:
        is_active = key == active
        current = ' aria-current="page"' if is_active else ""
        cls = "cs-nav-link is-active" if is_active else "cs-nav-link"
        title = f"{label} · {en}" if not is_active else f"{label}（当前页）"
        links.append(
            f'<a class="{cls}" href="{nav_url(key)}" title="{html.escape(title)}"{current}>'
            f'<span class="cs-nav-num">{number}</span>{html.escape(label)}</a>'
        )
    status_cls = "cs-status is-ready" if ready else "cs-status is-warn"
    topbar = f"""
<header class="cs-topbar" role="banner">
  <div class="cs-theme-marker" data-theme="{html.escape(theme["key"])}" hidden></div>
  <div class="cs-topbar-inner">
    <a class="cs-brand" href="{nav_url("home")}" aria-label="CapeSafe 总览">
      <span class="cs-mark" aria-hidden="true">{_MARK_SVG}</span>
      <span class="cs-brand-text">
        <span class="cs-brand-name">CapeSafe</span>
        <span class="cs-brand-sub">好望角海域 · 航行风险预警</span>
      </span>
    </a>
    <nav class="cs-nav" aria-label="主导航">
      {''.join(links)}
    </nav>
    <div class="cs-topbar-right">
      <span class="{status_cls}" title="{html.escape(status_text)}"><i class="cs-status-dot" aria-hidden="true"></i>{html.escape(status_text)}</span>
  <span class="cs-version">v7.6 · {html.escape(theme["label_en"])}</span>
      <span class="cs-theme-slot" aria-hidden="true"></span>
    </div>
  </div>
</header>
"""
    _write_html(topbar)
    _render_theme_switch(theme)


def _render_theme_switch(theme: dict) -> None:
    """顶栏右上角主题切换按钮：Aegean 晴海 ⇄ Abyss 夜航（原生 st.button，无刷新丢状态）。"""
    target_key = next_theme_key(theme["key"])
    target = THEMES[target_key]
    target_label = f'{target["label_en"].capitalize()} {target["label"]}'
    icon = ":material/light_mode:" if target_key == "aegean" else ":material/dark_mode:"
    with st.container(key="theme_switch_slot"):
        st.button(
            f"切换到 {target_label}",
            key="theme_switch_btn",
            icon=icon,
            on_click=switch_theme,
            args=(target_key,),
        )


# ---------------------------------------------------------------------------
# 页头 / 标题 / 卡片头
# ---------------------------------------------------------------------------
def page_header(
    *,
    page_no: str,
    kicker: str,
    title: str,
    subtitle: str,
    tags: Sequence[str] | None = None,
    scale_tag: str = "固定色标 0–8 · 标准色",
) -> None:
    """页面头部：序号、英文眉题、中文大标题、导语与标签。

    Aegean 晴海版 / Abyss 夜航版按用户反馈不再显示「固定色标 0–8 · 标准色」胶囊；
    色标本体与 0–8 刻度仍保留在地图卡片中。Atlas 图志保持原设计。
    """
    tag_html: list[str] = []
    if get_theme()["key"] not in {"aegean", "abyss"}:
        tag_html.append(
            '<span class="cs-tag cs-tag--scale"><span class="cs-tag-gradient" aria-hidden="true"></span>'
            f"{html.escape(scale_tag)}</span>"
        )
    for tag in tags or ():
        tag_html.append(f'<span class="cs-tag">{html.escape(tag)}</span>')
    markup = f"""
<section class="cs-page-head">
  <div class="cs-page-head-main">
    <div class="cs-eyebrow"><span class="cs-page-no">{html.escape(page_no)}</span><span class="cs-eyebrow-rule" aria-hidden="true"></span>{html.escape(kicker)}</div>
    <h1>{html.escape(title)}</h1>
    <p class="cs-lead">{html.escape(subtitle)}</p>
    <div class="cs-tag-row">{''.join(tag_html)}</div>
  </div>
  <div class="cs-page-watermark" aria-hidden="true">{html.escape(page_no)}</div>
</section>
"""
    _write_html(markup)


def section_heading(
    title: str,
    subtitle: str = "",
    *,
    eyebrow: str = "",
    right: str = "",
    anchor: str = "",
) -> None:
    """区块标题（总览三板、四大入口等）。"""
    eyebrow_html = f'<div class="cs-section-eyebrow">{html.escape(eyebrow)}</div>' if eyebrow else ""
    subtitle_html = f'<p class="cs-section-sub">{html.escape(subtitle)}</p>' if subtitle else ""
    right_html = f'<div class="cs-section-right">{right}</div>' if right else ""
    anchor_attr = f' id="{html.escape(anchor)}"' if anchor else ""
    markup = f"""
<section class="cs-section-head"{anchor_attr}>
  <div class="cs-section-head-main">
    {eyebrow_html}
    <h2 class="cs-section-title">{html.escape(title)}</h2>
    {subtitle_html}
  </div>
  {right_html}
</section>
"""
    _write_html(markup)


def card_head(
    title: str,
    subtitle: str = "",
    *,
    eyebrow: str = "",
    meta: str = "",
    icon: str = "",
) -> None:
    """卡片内的标题区，放在 ``st.container(key="card_...")`` 内。"""
    icon_html = f'<span class="cs-card-icon ms" aria-hidden="true">{html.escape(icon)}</span>' if icon else ""
    eyebrow_html = f'<div class="cs-card-eyebrow">{html.escape(eyebrow)}</div>' if eyebrow else ""
    subtitle_html = f'<p class="cs-card-sub">{html.escape(subtitle)}</p>' if subtitle else ""
    meta_html = f'<span class="cs-card-meta">{html.escape(meta)}</span>' if meta else ""
    markup = f"""
<div class="cs-card-head">
  <div class="cs-card-head-main">
    {eyebrow_html}
    <div class="cs-card-title-row">{icon_html}<h3 class="cs-card-title">{html.escape(title)}</h3></div>
    {subtitle_html}
  </div>
  {meta_html}
</div>
"""
    _write_html(markup)


# ---------------------------------------------------------------------------
# KPI / 色标 / 图例 / 表格
# ---------------------------------------------------------------------------
_TONES = {
    "accent": "var(--cs-accent)",
    "accent2": "var(--cs-accent-2)",
    "danger": "var(--cs-danger)",
    "warning": "var(--cs-warning)",
    "success": "var(--cs-success)",
    "ink": "var(--cs-ink)",
}


def kpi_row(items: Sequence[dict[str, Any]]) -> None:
    """一排 KPI 卡片。每项支持 label/value/unit/hint/tone/icon/tag。"""
    cards: list[str] = []
    for item in items:
        tone = _TONES.get(str(item.get("tone", "accent")), "var(--cs-accent)")
        icon = str(item.get("icon", "") or "")
        tag = str(item.get("tag", "") or "")
        icon_html = f'<span class="cs-kpi-icon ms" aria-hidden="true">{html.escape(icon)}</span>' if icon else ""
        tag_html = f'<span class="cs-kpi-tag">{html.escape(tag)}</span>' if tag else ""
        unit = str(item.get("unit", "") or "")
        unit_html = f'<span class="cs-kpi-unit">{html.escape(unit)}</span>' if unit else ""
        hint = str(item.get("hint", "") or "")
        hint_html = f'<div class="cs-kpi-hint">{html.escape(hint)}</div>' if hint else ""
        value = html.escape(str(item.get("value", "—")))
        cards.append(
            f'<div class="cs-kpi" style="--cs-kpi-tone:{tone}">'
            f'<div class="cs-kpi-top"><span class="cs-kpi-label">{html.escape(str(item.get("label", "")))}</span>'
            f'<span class="cs-kpi-side">{tag_html}{icon_html}</span></div>'
            f'<div class="cs-kpi-value">{value}{unit_html}</div>'
            f"{hint_html}</div>"
        )
    _write_html(f'<div class="cs-kpi-row">{"".join(cards)}</div>')


def colorbar_legend(
    title: str = "有效波高 Hs",
    unit: str = "m",
    *,
    note: str = "固定色标 0–8 · 标准色",
    value_min: float = VALUE_MIN,
    value_max: float = VALUE_MAX,
    ticks: Iterable[int] | None = None,
    compact: bool = False,
) -> str:
    """标准 0–8 色标 HTML；五个主界面与总览统一使用。"""
    tick_values = list(ticks) if ticks is not None else list(VALUE_TICKS)
    ticks_html = "".join(f"<span>{html.escape(str(tick))}</span>" for tick in tick_values)
    unit_html = f'<span class="cs-scale-unit">{html.escape(unit)}</span>' if unit else ""
    cls = "cs-scale is-compact" if compact else "cs-scale"
    return (
        f'<div class="{cls}" role="group" aria-label="{html.escape(title)} {html.escape(note)}">'
        f'<div class="cs-scale-head"><span class="cs-scale-title">{html.escape(title)}{unit_html}</span>'
        f'<span class="cs-scale-note">{html.escape(note)}</span></div>'
        f'<div class="cs-scale-strip" aria-hidden="true"></div>'
        f'<div class="cs-scale-ticks" aria-hidden="true">{ticks_html}</div>'
        f"</div>"
    )


def show_colorbar(
    title: str = "有效波高 Hs",
    unit: str = "m",
    *,
    note: str = "固定色标 0–8 · 标准色",
    compact: bool = False,
) -> None:
    _write_html(colorbar_legend(title, unit, note=note, compact=compact))


_LEVEL_RANGES = ("<0.25", "0.25–0.50", "0.50–0.75", "≥0.75")


def level_legend(labels: Sequence[str] | None = None) -> str:
    """四级风险图例：安全 / 注意 / 危险 / 极端，默认带 R 区间，避免只靠颜色误读。"""
    names = list(labels or ("安全", "注意", "危险", "极端"))
    items = []
    for index, name in enumerate(names[:4]):
        color = RISK_LEVEL_COLORS[index]
        range_html = (
            f'<small class="cs-level-range">{html.escape(_LEVEL_RANGES[index])}</small>'
            if labels is None
            else ""
        )
        items.append(
            f'<span class="cs-level"><i style="background:{color}" aria-hidden="true"></i>{html.escape(name)}{range_html}</span>'
        )
    return (
        '<div class="cs-levels" role="group" aria-label="风险等级图例：安全 R<0.25，注意 R 0.25–0.50，'
        '危险 R 0.50–0.75，极端 R≥0.75">' + "".join(items) + "</div>"
    )


def show_levels(labels: Sequence[str] | None = None) -> None:
    _write_html(level_legend(labels))


def html_table(
    headers: Sequence[str],
    rows: Sequence[Sequence[Any]],
    *,
    caption: str = "",
    compact: bool = False,
    numeric_cols: Sequence[int] = (),
) -> str:
    """轻量原生 HTML 表格（与主题一致，可带链接/数值右对齐）。"""
    head_cells = []
    numeric = set(numeric_cols)
    for index, header in enumerate(headers):
        cls = ' class="is-num"' if index in numeric else ""
        head_cells.append(f"<th{cls}>{html.escape(str(header))}</th>")
    body_rows = []
    for row in rows:
        cells = []
        for index, cell in enumerate(row):
            classes: list[str] = []
            if index in numeric:
                classes.append("is-num")
            if isinstance(cell, dict):
                text = html.escape(str(cell.get("text", "")))
                href = cell.get("href")
                tone = cell.get("tone")
                if tone:
                    classes.append(f"tone-{tone}")
                if href:
                    text = f'<a href="{html.escape(str(href), quote=True)}" target="_blank" rel="noopener noreferrer">{text}</a>'
            else:
                text = html.escape(str(cell if cell is not None else "—"))
            cls_attr = f' class="{" ".join(classes)}"' if classes else ""
            cells.append(f"<td{cls_attr}>{text}</td>")
        body_rows.append(f"<tr>{''.join(cells)}</tr>")
    caption_html = f'<caption>{html.escape(caption)}</caption>' if caption else ""
    cls = "cs-table-wrap is-compact" if compact else "cs-table-wrap"
    return (
        f'<div class="{cls}"><table class="cs-table">{caption_html}'
        f'<thead><tr>{"".join(head_cells)}</tr></thead>'
        f'<tbody>{"".join(body_rows)}</tbody></table></div>'
    )


def show_table(
    headers: Sequence[str],
    rows: Sequence[Sequence[Any]],
    *,
    caption: str = "",
    compact: bool = False,
    numeric_cols: Sequence[int] = (),
) -> None:
    _write_html(
        html_table(headers, rows, caption=caption, compact=compact, numeric_cols=numeric_cols)
    )


def kv_list(items: Sequence[tuple[str, Any]]) -> str:
    """键值信息列表；值可为字符串或 HTML 片段（由调用方保证安全）。"""
    rows = []
    for label, value in items:
        rows.append(
            f'<div class="cs-kv-row"><span class="cs-kv-label">{html.escape(label)}</span>'
            f'<span class="cs-kv-value">{value}</span></div>'
        )
    return f'<div class="cs-kv-list">{"".join(rows)}</div>'


def note_box(title: str, body_html: str, *, icon: str = "info", tone: str = "accent") -> str:
    """说明/提示卡片；正文允许受控 HTML。"""
    return (
        f'<div class="cs-note" data-tone="{html.escape(tone)}">'
        f'<span class="cs-note-icon ms" aria-hidden="true">{html.escape(icon)}</span>'
        f'<div class="cs-note-body"><div class="cs-note-title">{html.escape(title)}</div>'
        f'<div class="cs-note-text">{body_html}</div></div></div>'
    )


def show_note(title: str, body_html: str, *, icon: str = "info", tone: str = "accent") -> None:
    _write_html(note_box(title, body_html, icon=icon, tone=tone))


def empty_state(title: str, body: str, *, icon: str = "sailing") -> None:
    _write_html(
        f'<div class="cs-empty"><span class="cs-empty-icon ms" aria-hidden="true">{html.escape(icon)}</span>'
        f'<div class="cs-empty-title">{html.escape(title)}</div>'
        f'<div class="cs-empty-body">{html.escape(body)}</div></div>'
    )


# ---------------------------------------------------------------------------
# 页脚
# ---------------------------------------------------------------------------
def render_footer(*, note: str = "") -> None:
    theme = get_theme()
    extra = f'<div class="cs-footer-note">{html.escape(note)}</div>' if note else ""
    markup = f"""
<footer class="cs-footer">
  <div class="cs-footer-brand"><span class="cs-mark cs-mark--sm" aria-hidden="true">{_MARK_SVG}</span><span>CapeSafe</span></div>
  <div class="cs-footer-mid">
    <span>{html.escape(APP_NAME)}</span>
    <span>{html.escape(DATA_NOTE)} · 离线渲染</span>
    {extra}
  </div>
<div class="cs-footer-meta">{html.escape(theme["version_label"])} · {APP_VERSION} · 2026-12-15</div>
</footer>
"""
    _write_html(markup)


# ---------------------------------------------------------------------------
# Plotly 主题与渲染
# ---------------------------------------------------------------------------
def apply_plotly_theme(figure, *, grid: bool = True, compact: bool = False):
    """统一非地图图表样式（字体、网格、图例、悬停、透明背景）。"""
    theme = get_theme()
    chart = theme["chart"]
    colors = theme["colors"]
    axis_common = {
        "showgrid": grid,
        "gridcolor": chart["grid"],
        "gridwidth": 1,
        "zeroline": False,
        "showline": False,
        "ticks": "",
        "tickfont": {"size": 10, "color": colors["muted"]},
        "automargin": True,
    }
    figure.update_layout(
        font={"family": theme["fonts"]["sans"], "size": 11, "color": colors["ink"]},
        colorway=list(chart["palette"]),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        margin={"l": 42, "r": 14, "t": 14, "b": 34} if not compact else {"l": 34, "r": 10, "t": 8, "b": 26},
        legend={
            "font": {"size": 10, "color": colors["muted"]},
            "bgcolor": "rgba(0,0,0,0)",
            "borderwidth": 0,
            "orientation": "h",
            "yanchor": "top",
            "y": -0.2,
            "xanchor": "left",
            "x": 0,
        },
        hoverlabel={
            "bgcolor": theme["map"]["hover_bg"],
            "bordercolor": theme["map"]["hover_bg"],
            "font": {"family": theme["fonts"]["sans"], "size": 12, "color": theme["map"]["hover_fg"]},
            "align": "left",
        },
    )
    figure.update_xaxes(**axis_common)
    figure.update_yaxes(**axis_common)
    return figure


def pan_figure(figure, *, grid: bool = True, compact: bool = False):
    """套用图表主题并开启左键拖动平移（地图用；普通图表可直接用 apply_plotly_theme）。"""
    apply_plotly_theme(figure, grid=grid, compact=compact)
    figure.update_layout(dragmode="pan")
    return figure


def render_plotly(
    figure,
    *,
    key: str,
    alt: str,
    config: dict[str, Any] | None = None,
    on_select: str | None = None,
    selection_mode: Any = ("points",),
    height: int | None = None,
):
    """统一渲染 Plotly 图：关闭 Streamlit 默认主题覆盖、去工具栏、全宽。"""
    kwargs: dict[str, Any] = {
        "figure_or_data": figure,
        "width": "stretch",
        "theme": None,
        "config": config or PLOT_CONFIG,
        "key": key,
        "alt": alt,
    }
    if on_select is not None:
        kwargs.update({"on_select": on_select, "selection_mode": selection_mode})
    if height is not None:
        kwargs["height"] = height
    return st.plotly_chart(**kwargs)
