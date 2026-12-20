"""v4.9：② 页年/月改用 iOS 风格滚轮选择器（自定义组件）。

组件支持：
- 鼠标滚轮上下翻转
- 点击上/下一行切换
- 双击中间值直接输入
"""

from pathlib import Path

import streamlit as st
import streamlit.components.v1 as components

_COMPONENT_DIR = Path(__file__).resolve().parents[1] / "components" / "date_wheel"
_date_wheel = components.declare_component("date_wheel", path=str(_COMPONENT_DIR))


def year_month_wheel(
    year: int,
    month: int,
    year_min: int = 2016,
    year_max: int = 2025,
    key: str = "year_month_wheel",
) -> tuple[int, int]:
    """渲染滚轮选择器，返回 (year, month)。

    滚轮翻转 / 点击上下行 / 双击中间值输入；组件无响应时回退到传入值。
    """
    value = _date_wheel(
        year=int(year),
        month=int(month),
        yearMin=int(year_min),
        yearMax=int(year_max),
        default={"year": int(year), "month": int(month)},
        key=key,
    )
    if isinstance(value, dict):
        try:
            return int(value.get("year", year)), int(value.get("month", month))
        except (TypeError, ValueError):
            pass
    return int(year), int(month)
