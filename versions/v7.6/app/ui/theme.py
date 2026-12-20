# -*- coding: utf-8 -*-
"""三套界面主题（晴海 / 夜航 / 图志）与运行时主题切换。

每套主题只改变“界面气质”（底色、字体、圆角、阴影、地图陆海色、航线色），
数据色阶始终引用 :mod:`ui.palette` 的固定 0–8 标准色，保证四页与三版之间
的数值颜色完全一致、可横向比较。

双主题整合版（v7.2 起）在同一个程序内提供 Aegean（晴海，浅色）与 Abyss（夜航，深色）
切换：页面右上角按钮通过 :func:`switch_theme` 写入会话状态并同步 URL。没有会话
主题时，默认主题读取顺序：
1. 环境变量 ``CAPESAFE_THEME``（aegean / abyss / atlas）；
2. ``app/ui/theme.txt`` 第一行（整合版默认写入 abyss）；
3. 回退 ``aegean``。

主题字典按主题 key 缓存；带 :func:`theme_keyed` 的 ``st.cache_data`` 图表函数会把
当前主题键纳入缓存键，主题切换后不会沿用旧主题配色。
"""

from __future__ import annotations

import os
from functools import lru_cache, wraps
from pathlib import Path

THEME_ORDER: tuple[str, ...] = ("aegean", "abyss", "atlas")
#: 顶栏切换按钮只在晴海 / 夜航两套背景色调之间切换
SWITCHABLE_THEMES: tuple[str, ...] = ("aegean", "abyss")
#: 会话状态与 URL 查询参数中保存当前主题的键名
THEME_SESSION_KEY = "capesafe_theme"
THEME_QUERY_KEY = "theme"

_THEME_FILE = Path(__file__).resolve().parent / "theme.txt"


@lru_cache(maxsize=1)
def _file_theme_key() -> str:
    try:
        file_value = _THEME_FILE.read_text(encoding="utf-8").strip().splitlines()[0].strip().lower()
    except (OSError, IndexError):
        file_value = ""
    return file_value if file_value in THEME_ORDER else "aegean"


def _configured_theme_key() -> str:
    """环境变量 / theme.txt 给出的默认主题（不读会话状态）。"""
    env_value = (os.environ.get("CAPESAFE_THEME") or "").strip().lower()
    if env_value in THEME_ORDER:
        return env_value
    return _file_theme_key()


def _session_theme_key() -> str:
    """当前 Streamlit 会话选择的主题；无上下文或未选择时返回空串。"""
    try:
        import streamlit as st

        value = str(st.session_state.get(THEME_SESSION_KEY, "") or "").strip().lower()
        return value if value in THEME_ORDER else ""
    except Exception:  # noqa: BLE001 - 无脚本上下文（如单元测试）时回退默认主题
        return ""


def current_theme_key() -> str:
    """当前生效主题 key：会话选择 > 环境变量 > theme.txt > aegean。"""
    return _session_theme_key() or _configured_theme_key()


def next_theme_key(key: str) -> str:
    """右上角按钮的目标主题：夜航与晴海互换；其他主题切入夜航。"""
    return "aegean" if key == "abyss" else "abyss"


def switch_theme(target_key: str) -> None:
    """切换当前会话主题并同步 URL；只接受 abyss / aegean。"""
    if target_key not in SWITCHABLE_THEMES:
        return
    try:
        import streamlit as st

        st.session_state[THEME_SESSION_KEY] = target_key
        try:
            st.query_params[THEME_QUERY_KEY] = target_key
        except Exception:  # noqa: BLE001 - URL 同步失败不影响会话内切换
            pass
    except Exception:  # noqa: BLE001
        pass


def apply_theme_request() -> str:
    """应用入口每次 rerun 开始时调用：URL 主题参数 → 会话状态 → URL 回写。

    URL 携带合法 ``theme`` 时以 URL 为准（刷新、分享、手改链接均可生效）；否则
    沿用会话已选主题或默认主题，并把当前主题写回 URL，便于后续刷新和跳转保持。
    """
    try:
        import streamlit as st

        raw = st.query_params.get(THEME_QUERY_KEY, "")
        if isinstance(raw, (list, tuple)):
            raw = raw[0] if raw else ""
        requested = str(raw or "").strip().lower()
        session_value = str(st.session_state.get(THEME_SESSION_KEY, "") or "").strip().lower()
        if requested in THEME_ORDER and requested != session_value:
            st.session_state[THEME_SESSION_KEY] = requested
        current = current_theme_key()
        if st.session_state.get(THEME_SESSION_KEY) != current:
            st.session_state[THEME_SESSION_KEY] = current
        if requested != current:
            st.query_params[THEME_QUERY_KEY] = current
        return current
    except Exception:  # noqa: BLE001 - 非 Streamlit 环境下退回默认主题
        return current_theme_key()


def theme_keyed(cache_callable):
    """包装 ``st.cache_data`` 函数：调用时把当前主题键插入第一个参数。

    用法::

        @theme_keyed
        @st.cache_data(show_spinner=False)
        def _figure(theme_key: str, value: float):
            ...

    调用方仍写 ``_figure(value)``；切换主题后缓存键随主题键变化，新主题重新绘图。
    """

    @wraps(cache_callable)
    def wrapper(*args, **kwargs):
        return cache_callable(current_theme_key(), *args, **kwargs)

    for attr in ("clear", "clear_async"):
        if hasattr(cache_callable, attr):
            setattr(wrapper, attr, getattr(cache_callable, attr))
    return wrapper


THEMES: dict[str, dict] = {
    "aegean": {
        "key": "aegean",
        "label": "晴海",
        "label_en": "AEGEAN",
        "version_label": "晴海版 · AEGEAN",
        "mode": "light",
        "tagline": "明亮、克制的海洋数据工作台",
        "hero_eyebrow": "CAPE OF GOOD HOPE · MARITIME DECISION INTELLIGENCE",
        "hero_title": "好望角海况，<br><em>沿程风险分析。</em>",
        "hero_lead": (
            "融合 CMEMS WAVERYS 十年再分析海浪场、P95/P99 极端海况识别与航线风险模型，"
            "把海况感知、风险研判与船型决策收进同一块屏幕。"
        ),
        "hero_note": "2026 挑战杯 · 软件系统",
        "seal": "",
        "fonts": {
            "sans": '"CapeSafe Sans", "Noto Sans SC", "Microsoft YaHei UI", "Microsoft YaHei", "PingFang SC", "Segoe UI", sans-serif',
            "display": '"CapeSafe Sans", "Noto Sans SC", "Microsoft YaHei UI", "Microsoft YaHei", "PingFang SC", "Segoe UI", sans-serif',
            "serif": '"CapeSafe Serif", "Noto Serif SC", "STSong", "Songti SC", "SimSun", Georgia, serif',
            "num": '"Bahnschrift", "DIN Alternate", "Segoe UI", "Noto Sans SC", sans-serif',
            "mono": '"Cascadia Mono", "Consolas", "SFMono-Regular", monospace',
        },
        "colors": {
            "bg": "#F2F6F8",
            "bg_soft": "#EAF2F5",
            "bg_deep": "#E1EDF1",
            "card": "#FFFFFF",
            "card_alt": "#F7FAFB",
            "ink": "#0B2239",
            "ink_soft": "#2E4A5C",
            "muted": "#5C7480",
            "line": "#DEE9ED",
            "line_strong": "#C4D7DE",
            "accent": "#0B7A93",
            "accent_2": "#E8613C",
            "accent_soft": "#E3F3F6",
            "accent_ink": "#FFFFFF",
            "danger": "#D83A2E",
            "warning": "#D98E22",
            "success": "#1A8F6A",
            "chip_bg": "rgba(255,255,255,0.72)",
            "chip_line": "rgba(11,34,57,0.10)",
            "nav_bg": "rgba(250,253,254,0.88)",
            "nav_border": "rgba(11,34,57,0.08)",
            "table_head": "#F1F6F8",
            "shadow_card": "0 1px 2px rgba(11,34,57,0.04), 0 14px 38px rgba(16,58,80,0.07)",
            "shadow_float": "0 24px 60px rgba(12,46,64,0.18)",
        },
        "layout": {
            "radius_xl": "24px",
            "radius_lg": "18px",
            "radius_md": "12px",
            "radius_sm": "9px",
            "border_width": "1px",
            "hero_bg": (
                "radial-gradient(70% 120% at 96% 4%, rgba(32,168,160,0.18) 0%, transparent 58%),"
                " radial-gradient(60% 100% at 2% 100%, rgba(232,97,60,0.09) 0%, transparent 62%),"
                " linear-gradient(135deg, #FBFDFD 0%, #EFF6F8 48%, #E8F3F6 100%)"
            ),
            "hero_border": "rgba(11,122,147,0.14)",
            "hero_ink": "#0B2239",
            "hero_muted": "#4D6877",
            "hero_accent": "#0B7A93",
            "hero_em": "#E8613C",
        },
        "map": {
            "ocean": "#DCEBF0",
            "land": "#E7E2D5",
            "coast": "#9BA9A6",
            "grid": "rgba(63,92,100,0.16)",
            "ink": "#3B535F",
            "axis": "#9FB1B8",
            "hover_bg": "#0B2239",
            "hover_fg": "#FFFFFF",
        },
        "route": {
            "line": "#0B2239",
            "casing": "rgba(255,255,255,0.92)",
            "label": "#0B2239",
            "label_bg": "rgba(255,255,255,0.86)",
            "start": "#0B7A93",
            "end": "#E8613C",
        },
        "chart": {
            "palette": ["#0B7A93", "#E8613C", "#2FA48F", "#D9A13B", "#6D7FA8", "#C05C7E"],
            "grid": "rgba(63,92,100,0.12)",
            "axis": "#7E959F",
        },
    },
    "abyss": {
        "key": "abyss",
        "label": "夜航",
        "label_en": "ABYSS",
        "version_label": "夜航版 · ABYSS",
        "mode": "dark",
        "tagline": "深色航海指挥台，为夜航与风暴值班而生",
        "hero_eyebrow": "CAPESAFE NIGHT WATCH · 24/7 MARITIME RISK",
        "hero_title": "好望角海况，<br><em>沿程风险分析。</em>",
        "hero_lead": (
            "以 2016–2025 十年海浪再分析与风险场为底图，实时识别极端海况、评估沿程风险、"
            "比较船型差异，让每一次穿越好望角都有据可依。"
        ),
        "hero_note": "NIGHT WATCH · 2026",
        "seal": "",
        "fonts": {
            "sans": '"CapeSafe Sans", "Noto Sans SC", "Microsoft YaHei UI", "Microsoft YaHei", "PingFang SC", "Segoe UI", sans-serif',
            "display": '"CapeSafe Sans", "Noto Sans SC", "Microsoft YaHei UI", "Microsoft YaHei", "PingFang SC", "Segoe UI", sans-serif',
            "serif": '"CapeSafe Serif", "Noto Serif SC", "STSong", "Songti SC", "SimSun", Georgia, serif',
            "num": '"Bahnschrift", "DIN Alternate", "Segoe UI", "Noto Sans SC", sans-serif',
            "mono": '"Cascadia Mono", "Consolas", "SFMono-Regular", monospace',
        },
        "colors": {
            "bg": "#06131D",
            "bg_soft": "#081B28",
            "bg_deep": "#040E16",
            "card": "#0B2231",
            "card_alt": "#0E2A3A",
            "ink": "#EAF6F8",
            "ink_soft": "#B9D2DA",
            "muted": "#86A3AE",
            "line": "rgba(156,210,220,0.13)",
            "line_strong": "rgba(156,210,220,0.26)",
            "accent": "#4FE0CD",
            "accent_2": "#FFB454",
            "accent_soft": "rgba(79,224,205,0.10)",
            "accent_ink": "#06202B",
            "danger": "#FF6B5E",
            "warning": "#FFB454",
            "success": "#5BE0B0",
            "chip_bg": "rgba(12,38,52,0.78)",
            "chip_line": "rgba(156,210,220,0.18)",
            "nav_bg": "rgba(6,19,29,0.84)",
            "nav_border": "rgba(156,210,220,0.12)",
            "table_head": "rgba(18,48,64,0.9)",
            "shadow_card": "0 1px 0 rgba(156,210,220,0.05) inset, 0 18px 48px rgba(0,0,0,0.28)",
            "shadow_float": "0 28px 70px rgba(0,0,0,0.48)",
        },
        "layout": {
            "radius_xl": "24px",
            "radius_lg": "18px",
            "radius_md": "12px",
            "radius_sm": "9px",
            "border_width": "1px",
            "hero_bg": (
                "radial-gradient(60% 110% at 88% 12%, rgba(40,148,164,0.32) 0%, transparent 58%),"
                " radial-gradient(55% 90% at 6% 96%, rgba(255,180,84,0.10) 0%, transparent 62%),"
                " linear-gradient(145deg, #06131D 0%, #08202E 52%, #0A2838 100%)"
            ),
            "hero_border": "rgba(79,224,205,0.18)",
            "hero_ink": "#F2FBFC",
            "hero_muted": "#9CBAC5",
            "hero_accent": "#4FE0CD",
            "hero_em": "#FFB454",
        },
        "map": {
            "ocean": "#0B2634",
            "land": "#15313E",
            "coast": "#6B909C",
            "grid": "rgba(150,200,210,0.14)",
            "ink": "#B9D2D9",
            "axis": "#527582",
            "hover_bg": "#EAF6F8",
            "hover_fg": "#06131D",
        },
        "route": {
            "line": "#FFD166",
            "casing": "rgba(4,14,22,0.9)",
            "label": "#EAF6F8",
            "label_bg": "rgba(6,19,29,0.82)",
            "start": "#4FE0CD",
            "end": "#FFB454",
        },
        "chart": {
            "palette": ["#4FE0CD", "#FFB454", "#FF6B5E", "#7FB3FF", "#B5E36B", "#D8A4FF"],
            "grid": "rgba(150,200,210,0.13)",
            "axis": "#6E8E9A",
        },
    },
    "atlas": {
        "key": "atlas",
        "label": "图志",
        "label_en": "ATLAS",
        "version_label": "图志版 · ATLAS",
        "mode": "light",
        "tagline": "暖纸、衬线与朱红，让海况像一部可查的图志",
        "hero_eyebrow": "CAPESAFE ATLAS · 好望角海域航行风险图志",
        "hero_title": "在风浪之间，<br><em>读懂航向。</em>",
        "hero_lead": (
            "一部关于好望角海域的航行风险图志：以十年再分析海况为经，"
            "以极端识别、航线风险与船型对比为纬，把复杂海况整理成可读、可查、可决策的图版。"
        ),
        "hero_note": "图志 · VOL. 01",
        "seal": "CAPESAFE\n2026\n图志",
        "fonts": {
            "sans": '"CapeSafe Sans", "Noto Sans SC", "Microsoft YaHei UI", "Microsoft YaHei", "PingFang SC", "Segoe UI", sans-serif',
            "display": '"CapeSafe Serif", "Noto Serif SC", "STZhongsong", "STSong", "Songti SC", "SimSun", Georgia, serif',
            "serif": '"CapeSafe Serif", "Noto Serif SC", "STZhongsong", "STSong", "Songti SC", "SimSun", Georgia, serif',
            "num": '"Bahnschrift", "DIN Alternate", "Segoe UI", "Noto Sans SC", sans-serif',
            "mono": '"Cascadia Mono", "Consolas", "SFMono-Regular", monospace',
        },
        "colors": {
            "bg": "#F2EEE3",
            "bg_soft": "#EAE4D5",
            "bg_deep": "#E2DAC7",
            "card": "#FBF8F0",
            "card_alt": "#F5F0E4",
            "ink": "#162B34",
            "ink_soft": "#354B50",
            "muted": "#65756E",
            "line": "#D8CFBC",
            "line_strong": "#BFB199",
            "accent": "#B5432C",
            "accent_2": "#1E6B63",
            "accent_soft": "#F2E6DC",
            "accent_ink": "#FBF8F0",
            "danger": "#B5432C",
            "warning": "#B9822E",
            "success": "#2F7D62",
            "chip_bg": "rgba(251,248,240,0.78)",
            "chip_line": "rgba(22,43,52,0.14)",
            "nav_bg": "rgba(247,243,234,0.92)",
            "nav_border": "rgba(22,43,52,0.14)",
            "table_head": "#F1EBDE",
            "shadow_card": "0 1px 0 rgba(22,43,52,0.04), 0 10px 28px rgba(52,46,30,0.06)",
            "shadow_float": "0 22px 48px rgba(52,46,30,0.16)",
        },
        "layout": {
            "radius_xl": "10px",
            "radius_lg": "8px",
            "radius_md": "6px",
            "radius_sm": "4px",
            "border_width": "1px",
            "hero_bg": (
                "linear-gradient(90deg, rgba(22,43,52,0.05) 1px, transparent 1px),"
                " linear-gradient(0deg, rgba(22,43,52,0.05) 1px, transparent 1px),"
                " linear-gradient(180deg, #F7F3E9 0%, #F0EADB 100%)"
            ),
            "hero_border": "rgba(22,43,52,0.18)",
            "hero_ink": "#142A33",
            "hero_muted": "#596A64",
            "hero_accent": "#B5432C",
            "hero_em": "#B5432C",
        },
        "map": {
            "ocean": "#E6ECE6",
            "land": "#E3D9C2",
            "coast": "#91856E",
            "grid": "rgba(58,72,62,0.14)",
            "ink": "#344A48",
            "axis": "#A79E8B",
            "hover_bg": "#162B34",
            "hover_fg": "#FBF8F0",
        },
        "route": {
            "line": "#B5432C",
            "casing": "rgba(251,248,240,0.94)",
            "label": "#162B34",
            "label_bg": "rgba(251,248,240,0.88)",
            "start": "#1E6B63",
            "end": "#B5432C",
        },
        "chart": {
            "palette": ["#B5432C", "#1E6B63", "#C69A4B", "#4F6B7A", "#8A5A44", "#6D7C52"],
            "grid": "rgba(58,72,62,0.12)",
            "axis": "#8D8574",
        },
    },
}


@lru_cache(maxsize=3)
def _theme_for_key(key: str) -> dict:
    return THEMES[key]


def get_theme() -> dict:
    """返回当前生效主题（按主题键缓存，主题切换后立即生效）。"""
    return _theme_for_key(current_theme_key())


def reset_theme_cache() -> None:
    """清空主题字典与默认主题文件缓存（仅测试/多主题预览时使用）。"""
    _theme_for_key.cache_clear()
    _file_theme_key.cache_clear()


def all_themes() -> tuple[str, ...]:
    return THEME_ORDER
