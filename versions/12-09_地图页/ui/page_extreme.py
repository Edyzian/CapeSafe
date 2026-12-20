# -*- coding: utf-8 -*-
"""页面②：极端海况识别（界面壳，算法 12-10 联调）。

本页最终要做的事：用逐格点 P95/P99 阈值判断超阈，标出当月极端区、
统计极端事件数，并把超阈最多的格点列成表。算法由 B 组 ``core/api.py``
提供，代码在这里只负责画图与排版。
"""

from __future__ import annotations

from ui.common import pending_page


def render() -> None:
    """页面入口：当前仅展示页面目标与接口约定。"""
    pending_page(
        badge="②",
        title="极端海况识别",
        subtitle="按逐格点 P95/P99 阈值识别超阈极端海浪，给出极端区、事件数与峰值时次。",
        due="12 月 10 日",
        planned=[
            "阈值底图：切换 P95 / P99，看研究区各格点的极端门槛（m）",
            "极端区掩膜：当月峰值时次超阈格点标红叠加在波高场上",
            "事件统计：全海域极端事件数、超阈格点数、占海上格点比例",
            "重灾格点表：当月超阈次数最多的前 10 个经纬度与次数",
        ],
        interfaces=[
            (
                "month_extreme",
                "api.month_extreme(year, month, q=95)",
                "某年月、某分位的极端识别结果（掩膜、事件数、峰值时次）",
            ),
            (
                "threshold_fields",
                "api.threshold_fields()",
                "逐格点 P95/P99 阈值场（来自 A 组 14612 时次预计算）",
            ),
        ],
        contract=(
            "from core import api\n"
            "\n"
            "extreme = api.month_extreme(2025, 7, q=95)\n"
            "mask = extreme[\"mask_peak\"]      # (lat, lon) bool：峰值时次极端区\n"
            "peak = extreme[\"peak_time\"]      # 峰值时次字符串\n"
            "top = extreme[\"top_cells\"]       # 超阈次数前 10 的格点"
        ),
        tip=(
            "口径：阈值沿 2016—2025 完整 14612 个时次逐格点计算，严格大于记为超阈；"
            "同一格点连续超阈时次合并为 1 次事件。月平均场不能用来算分位数。"
        ),
    )
