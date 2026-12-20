"""船型定义：船型名称、船型敏感度与展示说明。

``risk_factor`` 只描述船型对同一海况的相对敏感程度，不包含航线或海况信息；
真正的风险指数由 :mod:`core.risk` 统一计算，保证三种船型在完全相同的
航线与海况下比较。
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class ShipType:
    """一种船型的静态定义。"""

    code: str
    name: str
    risk_factor: float
    description: str


# 顺序即页面柱状图的显示顺序。
SHIP_TYPES: tuple[ShipType, ...] = (
    ShipType(
        code="container",
        name="集装箱船",
        risk_factor=1.15,
        description="甲板堆箱多、受风面积大，横摇和货箱绑扎受载更敏感。",
    ),
    ShipType(
        code="bulk",
        name="散货船",
        risk_factor=1.30,
        description="干舷较低、舱盖面积大，上浪和货舱进水风险更敏感。",
    ),
    ShipType(
        code="tanker",
        name="油轮",
        risk_factor=0.95,
        description="尺度大、干舷与稳性储备较高，相对敏感度较低。",
    ),
)

SHIP_BY_CODE: dict[str, ShipType] = {ship.code: ship for ship in SHIP_TYPES}
