# -*- coding: utf-8 -*-
"""CapeSafe 界面层：四个功能页面 + 事件新闻页。

- :mod:`ui.page_map`：① 海况监测
- :mod:`ui.page_extreme`：② 极端海况识别（含事件详情弹窗）
- :mod:`ui.page_news`：事件新闻页（由 ② 页跳转，不占侧边栏）
- :mod:`ui.page_route`：③ 航线风险
- :mod:`ui.page_compare`：④ 船型对比

每个页面暴露一个无参 ``render()``，由 ``app.py`` 统一调度。
"""

from . import page_compare, page_extreme, page_map, page_news, page_route

__all__ = ["page_map", "page_extreme", "page_news", "page_route", "page_compare"]
