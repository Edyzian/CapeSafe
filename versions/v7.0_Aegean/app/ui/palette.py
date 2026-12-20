# -*- coding: utf-8 -*-
"""CapeSafe 标准色阶：全站固定 0–8 的统一数据色。

设计约定
--------
* **范围固定 0–8**：海况页直接把有效波高（m）映射到 0–8；风险页把风险指数
  ``R∈[0,1]`` 乘 8 映射到同一 0–8 标度（界面明确标注 ``R×8``），因此四个
  主界面的色标完全同域、同色、可比。
* **标准色**：深海蓝 → 青 → 海绿 → 黄 → 橙 → 信号红，低值沉稳、高值醒目；
  同一色阶既服务于波高，也服务于风险强度，避免各页“各画各的”。
* 地图用 ``add_field_image`` 渲染，HTML 色标和 Plotly 图元全部引用本模块。
"""

from __future__ import annotations

from typing import Iterable, Sequence

#: 固定色标上下界（四个主界面一致）
VALUE_MIN = 0.0
VALUE_MAX = 8.0
VALUE_TICKS: tuple[int, ...] = tuple(range(0, 9))

#: 标准色阶停靠点：位置（0–1）、颜色
STANDARD_STOPS: tuple[tuple[float, str], ...] = (
    (0.0, "#0A2A5C"),
    (0.125, "#0D4F7F"),
    (0.25, "#137F9E"),
    (0.375, "#20A8A0"),
    (0.5, "#62C47C"),
    (0.625, "#C4DA52"),
    (0.75, "#F4C84A"),
    (0.875, "#F08A3A"),
    (1.0, "#D83A2E"),
)

#: 四级风险（0.25 / 0.50 / 0.75）在 0–8 标度上的代表色
RISK_LEVEL_COLORS: tuple[str, ...] = ("#137F9E", "#62C47C", "#F4C84A", "#D83A2E")

#: 波高玫瑰的分箱（m）与每箱代表色（取标准色阶对应位置）
HS_BINS: tuple[tuple[float, float, str], ...] = (
    (0.0, 2.0, "#137F9E"),
    (2.0, 4.0, "#62C47C"),
    (4.0, 6.0, "#F4C84A"),
    (6.0, 8.0, "#F08A3A"),
    (8.0, 16.0, "#D83A2E"),
)


def plotly_colorscale() -> list[list]:
    """返回 Plotly 可用的标准色阶（0–1 位置）。"""
    return [[float(position), color] for position, color in STANDARD_STOPS]


def gradient_css(stops: Sequence[tuple[float, str]] = STANDARD_STOPS, angle: str = "90deg") -> str:
    """生成 CSS ``linear-gradient`` 值，用于 HTML 色标与色带标签。"""
    parts = [f"{color} {position * 100:.1f}%" for position, color in stops]
    return f"linear-gradient({angle}, {', '.join(parts)})"


def _hex_to_rgb(color: str) -> tuple[int, int, int]:
    value = color.lstrip("#")
    return int(value[0:2], 16), int(value[2:4], 16), int(value[4:6], 16)


def color_at(value: float) -> str:
    """按 0–8 标度取标准色（线性插值），用于图例圆点、节点等。"""
    position = (float(value) - VALUE_MIN) / (VALUE_MAX - VALUE_MIN)
    position = min(max(position, 0.0), 1.0)
    stops = STANDARD_STOPS
    for index in range(len(stops) - 1):
        left_pos, left_color = stops[index]
        right_pos, right_color = stops[index + 1]
        if left_pos <= position <= right_pos:
            ratio = (position - left_pos) / max(right_pos - left_pos, 1e-9)
            left = _hex_to_rgb(left_color)
            right = _hex_to_rgb(right_color)
            rgb = tuple(round(left[i] + (right[i] - left[i]) * ratio) for i in range(3))
            return f"#{rgb[0]:02X}{rgb[1]:02X}{rgb[2]:02X}"
    return stops[-1][1]


def risk_to_scale(values):
    """风险指数 R（0–1）→ 统一 0–8 标准标度；保持 NaN 不变。"""
    import numpy as np

    array = np.asarray(values, dtype=float)
    return array * VALUE_MAX


def scale_to_risk(value: float) -> float:
    """0–8 标准标度 → 风险指数 R（0–1），供坐标轴/提示文字使用。"""
    return float(value) / VALUE_MAX


def iter_ticks() -> Iterable[int]:
    return iter(VALUE_TICKS)
