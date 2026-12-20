# -*- coding: utf-8 -*-
"""页面①：海况监测（12-08 占位版，12-09 接数据出图）。

12-09 的任务是把本页占位换成真实热力图：调 ``core.data.load_field`` 取月平均场，
Plotly 热力图 + 离线海岸线底图，图高 600，色标 Viridis。
"""

from __future__ import annotations

from ui.common import pending_page


def render() -> None:
    """页面入口：当前仅展示页面目标与接口约定。"""
    pending_page(
        badge="①",
        title="海况监测",
        subtitle="选出年月与变量，把海浪月平均场画到离线海岸线底图上。",
        due="12 月 9 日",
        planned=[
            "年月切换：2016—2025、1—12 月",
            "变量切换：有效波高 Hs / 平均周期 Tm02 / 平均波向",
            "地图：Plotly 热力图 + 离线海岸线，图高 600，色标 Viridis",
            "指标条：月平均、最大、海上有效格点、月内时次数",
        ],
        interfaces=[
            (
                "load_field",
                "core.data.load_field(year, month, var=\"swh\")",
                "某年某月的月平均二维场，返回 (lat, lon, values)",
            ),
            (
                "grid",
                "core.data.grid()",
                "经纬度坐标（升序）与网格形状",
            ),
        ],
        contract=(
            "from core.data import load_field\n"
            "\n"
            "lat, lon, values = load_field(2025, 7, var=\"swh\")\n"
            "# lat 61 个、lon 51 个、values (61, 51)，缺测为 NaN\n"
            "# 页面用 st.plotly_chart + go.Heatmap 出图"
        ),
        tip=(
            "口径：月平均场只用于地图浏览；P95/P99 必须沿完整时间轴逐格点计算。"
            "底图用项目自带 Natural Earth 110m 轮廓，离线绘制，答辩断网也能出图。"
        ),
    )
