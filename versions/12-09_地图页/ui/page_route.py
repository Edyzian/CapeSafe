# -*- coding: utf-8 -*-
"""页面③：航线风险（界面壳，算法 12-11 联调）。

本页最终要做的事：给定起终点与船型，沿大圆航线离散取样、逐节点取风险、
汇总最大风险与危险航段，并给出航行时间估算。算法由 B 组
``core/api.py`` 的 ``route_risk``（内部调 ``core.route.route_profile``）提供。
"""

from __future__ import annotations

from ui.common import pending_page


def render() -> None:
    """页面入口：当前仅展示页面目标与接口约定。"""
    pending_page(
        badge="③",
        title="航线风险",
        subtitle="起终点 → 大圆航线离散 → 逐节点风险剖面 → 危险航段与航行时间。",
        due="12 月 11 日",
        planned=[
            "起终点输入：经纬度或预设航线（开普敦—伊丽莎白港等）",
            "航线剖面：沿程波高与风险指数曲线，危险航段标红",
            "风险地图：底图上叠加航线与风险场，节点按等级着色",
            "行程摘要：总里程、航行时间、最大风险、危险航段公里数",
        ],
        interfaces=[
            (
                "route_risk",
                "api.route_risk(lon1, lat1, lon2, lat2, speed_kn=None, year=2025, month=7, ship=\"container\", n_nodes=100, stat=\"mean\")",
                "沿程风险剖面 + 中文摘要（总里程、危险段、航时）",
            ),
            (
                "risk_map",
                "api.risk_map(year, month, ship=\"container\", stat=\"mean\")",
                "航线页底图用的风险场与四级分级",
            ),
        ],
        contract=(
            "from core import api\n"
            "\n"
            "profile = api.route_risk(\n"
            "    17.0, -35.0, 24.5, -38.5,   # 起点/终点经纬度（南纬为负）\n"
            "    speed_kn=20, year=2025, month=7, ship=\"container\",\n"
            ")\n"
            "summary = profile[\"summary\"]     # 里程/航时/最大风险/危险段\n"
            "profile[\"text\"]                 # 直接显示的中文结论"
        ),
        tip=(
            "口径：大圆航线 slerp 100 节点、haversine 距离（6371.0088 km）、"
            "1 kn = 1.852 km/h；危险段按两端任一节点风险等级 ≥2 计入。"
        ),
    )
