"""航线—海况场景与船型风险指数模型。

风险指数是一个 0—1 的可解释演示指标：

``风险指数 = 海况压力 × 航线暴露修正 × 船型敏感度``

- 海况压力：有效波高与风速分别按参考值归一化后加权；
- 航线暴露修正：暴露航段占比越高，修正系数越大；
- 船型敏感度：由 :mod:`core.ships` 中的 ``ShipType.risk_factor`` 提供。

同一航线、同一海况下，对三种船型只切换 ``ship``，其余输入完全相同。
正式业务使用时，可用标定后的模型替换本模块中的权重与阈值，页面无需改动。
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from core.ships import ShipType

# 风险指数的固定取值范围。
RISK_MIN = 0.0
RISK_MAX = 1.0

# 海况归一化参考值及权重。
WAVE_REFERENCE_M = 10.0
WIND_REFERENCE_KN = 50.0
WAVE_WEIGHT = 0.60
WIND_WEIGHT = 0.40

# 航线暴露修正：0.85—1.00。
ROUTE_EXPOSURE_BASE = 0.85
ROUTE_EXPOSURE_WEIGHT = 0.15


@dataclass(frozen=True, slots=True)
class Route:
    """一条用于对比的航线场景。"""

    code: str
    name: str
    exposure: float
    description: str


@dataclass(frozen=True, slots=True)
class SeaState:
    """一种用于对比的海况场景。"""

    code: str
    name: str
    wave_height_m: float
    wind_speed_kn: float
    description: str


@dataclass(frozen=True, slots=True)
class RiskGrade:
    """一个风险等级：颜色、阈值区间与展示名称。"""

    code: str
    label: str
    color: str
    lower: float
    upper: float

    @property
    def range_label(self) -> str:
        """返回可直接展示的阈值区间。"""
        return f"{self.lower:.2f}–{self.upper:.2f}"


ROUTES: tuple[Route, ...] = (
    Route(
        code="cape_singapore",
        name="好望角—新加坡",
        exposure=0.82,
        description="经好望角外海后横跨印度洋，暴露航段较长。",
    ),
    Route(
        code="cape_rotterdam",
        name="好望角—鹿特丹",
        exposure=0.72,
        description="南大西洋—好望角—北海，西风带航段占比较高。",
    ),
    Route(
        code="brazil_cape",
        name="巴西—好望角",
        exposure=0.64,
        description="南大西洋斜穿航线，可选避风余量相对较大。",
    ),
)

SEA_STATES: tuple[SeaState, ...] = (
    SeaState(
        code="calm",
        name="良好",
        wave_height_m=1.8,
        wind_speed_kn=12.0,
        description="轻浪，海况对航行影响较小。",
    ),
    SeaState(
        code="moderate",
        name="中等",
        wave_height_m=4.0,
        wind_speed_kn=24.0,
        description="中浪，需关注横摇、上浪和甲板作业安全。",
    ),
    SeaState(
        code="rough",
        name="恶劣",
        wave_height_m=7.0,
        wind_speed_kn=38.0,
        description="大浪，风险显著上升，应评估减速或绕航。",
    ),
)

# 风险等级按上界升序排列，阈值区间为左闭右开（最后一档含 1.0）。
RISK_GRADES: tuple[RiskGrade, ...] = (
    RiskGrade("low", "低风险", "#16a34a", 0.00, 0.25),
    RiskGrade("medium", "中风险", "#eab308", 0.25, 0.50),
    RiskGrade("high", "较高风险", "#f97316", 0.50, 0.75),
    RiskGrade("severe", "高风险", "#dc2626", 0.75, 1.00),
)

ROUTE_BY_CODE: dict[str, Route] = {route.code: route for route in ROUTES}
SEA_STATE_BY_CODE: dict[str, SeaState] = {
    sea_state.code: sea_state for sea_state in SEA_STATES
}

DEFAULT_ROUTE = ROUTES[0]
DEFAULT_SEA_STATE = SEA_STATES[1]


def _clamp(value: float) -> float:
    """把数值限制在风险指数的固定区间内。"""
    return min(max(value, RISK_MIN), RISK_MAX)


def _normalised(value: float, reference: float) -> float:
    """按参考值归一化，并限制在 0—1。"""
    return _clamp(value / reference)


def grade_for(risk_index: float) -> RiskGrade:
    """根据风险指数返回对应等级。"""
    if not math.isfinite(risk_index):
        raise ValueError("风险指数必须是有限数值")
    for grade in RISK_GRADES:
        if risk_index < grade.upper:
            return grade
    return RISK_GRADES[-1]


def evaluate_risk(
    ship: ShipType,
    route: Route,
    sea_state: SeaState,
) -> float:
    """计算指定船型在给定航线与海况下的风险指数。

    三个参数中只有 ``ship`` 会随船型变化；调用方只需固定 ``route`` 和
    ``sea_state``，即可得到同场景下的可比较结果。
    """
    sea_pressure = (
        WAVE_WEIGHT * _normalised(sea_state.wave_height_m, WAVE_REFERENCE_M)
        + WIND_WEIGHT * _normalised(sea_state.wind_speed_kn, WIND_REFERENCE_KN)
    )
    route_multiplier = (
        ROUTE_EXPOSURE_BASE
        + ROUTE_EXPOSURE_WEIGHT * _normalised(route.exposure, 1.0)
    )
    return _clamp(sea_pressure * route_multiplier * ship.risk_factor)
