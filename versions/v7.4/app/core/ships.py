# -*- coding: utf-8 -*-
"""CapeSafe 船舶模块：船型参数与船舶遭遇周期计算。

本模块属于“好望角海域极端海浪风险预警系统”的算法层，向上为
``core.risk`` 提供船型权重与脆弱度，为报告/界面提供船型参数表。

角度与单位约定
--------------
* 航向夹角 beta 定义为“波浪传播方向与船舶航向之间的夹角”，单位弧度；
  beta = 0 表示顺浪（随浪，波浪与船舶同向），beta = pi/2 表示横浪，
  beta = pi 表示迎浪（顶浪，船舶逆浪航行）。
  校验方式：``omega_e = |omega - k*U*cos(beta)|``，beta=0 时 omega_e 变小、
  遭遇周期变长（顺浪），beta=pi 时 omega_e 变大、遭遇周期变短（迎浪）。
* 全部物理量采用国际单位制：长度 m、时间 s、速度 m/s、角度 rad。

数值约定
--------
* 纯函数：不修改输入、不打印、不读写文件，导入本模块没有副作用。
* 支持 Python 标量、列表与 numpy 数组，计算遵循 numpy 广播规则。
* NaN 透传：输入为 NaN 的位置输出亦为 NaN；物理上非法的 Tp、U 抛 ValueError。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Sequence, Union

import numpy as np

__all__ = [
    "ShipType",
    "SHIP_TYPES",
    "G",
    "KN_TO_MS",
    "TP_FROM_TM02_FACTOR",
    "get_ship",
    "design_speed_ms",
    "tm02_to_tp",
    "encounter_period",
    "encounter_frequency",
    "encounter_period_from_tm02",
    "ship_table",
]

#: 重力加速度 (m/s^2)
G: float = 9.81

#: 航速单位换算系数：1 kn = 0.5144444444 m/s
KN_TO_MS: float = 0.5144444444

#: Tm02 → 谱峰周期 Tp 的经验放大系数（Tp ≈ 1.20 × Tm02）。
#:
#: 当前 CMEMS WAVERYS 数据包只提供 Tm02（谱二阶矩平均周期），没有 Tp；
#: 而船舶遭遇周期公式需要 **Tp**，不能直接把 Tm02 当 Tp 用（会把 Te 算小）。
#: 风浪充分成长时 Tp/Tm02 大致在 1.1—1.3 之间，这里取 1.20 作为工程近似，
#: 报告中必须写明这是近似并给出敏感性说明；如后续拿到 Tp 数据，直接改用
#: :func:`encounter_period` 即可。
TP_FROM_TM02_FACTOR: float = 1.20

#: 数值输入类型别名：标量、序列或 numpy 数组（支持广播）
ArrayLike = Union[float, int, Sequence[float], np.ndarray]


@dataclass(frozen=True)
class ShipType:
    """船型参数（不可变数据类）。

    参数:
        key: 英文键名，``"container"`` / ``"bulk"`` / ``"tanker"`` 之一。
        name_cn: 中文船型名。
        name_en: 英文船型名。
        loa_m: 总长 (m)。
        beam_m: 型宽 (m)。
        draft_m: 满载吃水 (m)。
        design_speed_kn: 设计航速 (kn)。
        fragility: 脆弱度系数（无量纲，以集装箱船 1.15 为最高）；数值越大，
            表示同等海况下该船型的风险越高。
        weights: 三元组 ``(波高, 波陡, 风速)`` 指标权重，三者之和必须为 1。

    说明:
        冻结数据类保证船型参数在运行期不可被意外修改；``__post_init__``
        会校验权重个数与归一性，避免构造出物理上无意义的数据。
    """

    key: str
    name_cn: str
    name_en: str
    loa_m: float
    beam_m: float
    draft_m: float
    design_speed_kn: float
    fragility: float
    weights: tuple[float, float, float]

    def __post_init__(self) -> None:
        """校验权重个数与归一性（三者之和须为 1，容差 1e-6）。"""
        if len(self.weights) != 3:
            raise ValueError(
                "船型 {0!r} 的 weights 必须包含 3 个权重（波高、波陡、风速），"
                "当前收到 {1} 个".format(self.key, len(self.weights))
            )
        total = float(sum(self.weights))
        if abs(total - 1.0) > 1e-6:
            raise ValueError(
                "船型 {0!r} 的 weights 之和必须为 1，当前为 {1!r}".format(self.key, total)
            )


#: 三种目标船型的参数定义（键为英文键名，直接用于风险模型中查询）
SHIP_TYPES: dict[str, ShipType] = {
    "container": ShipType(
        key="container",
        name_cn="集装箱船",
        name_en="Container ship",
        loa_m=300.0,
        beam_m=40.0,
        draft_m=13.0,
        design_speed_kn=20.0,
        fragility=1.15,
        weights=(0.50, 0.30, 0.20),
    ),
    "bulk": ShipType(
        key="bulk",
        name_cn="散货船",
        name_en="Bulk carrier",
        loa_m=225.0,
        beam_m=32.0,
        draft_m=12.5,
        design_speed_kn=14.0,
        fragility=0.85,
        weights=(0.55, 0.25, 0.20),
    ),
    "tanker": ShipType(
        key="tanker",
        name_cn="油轮",
        name_en="Oil tanker",
        loa_m=330.0,
        beam_m=60.0,
        draft_m=20.5,
        design_speed_kn=15.0,
        fragility=0.95,
        weights=(0.45, 0.30, 0.25),
    ),
}

# 船型别名索引：键名 / 中文名 / 英文名（统一去首尾空格并转小写）-> 英文键名
_SHIP_ALIASES: dict[str, str] = {
    alias.strip().casefold(): ship.key
    for ship in SHIP_TYPES.values()
    for alias in (ship.key, ship.name_cn, ship.name_en)
}


def _is_scalar(*values: object) -> bool:
    """判断所有输入是否均为标量（0 维），用于决定返回 float 还是 ndarray。"""
    return all(np.ndim(value) == 0 for value in values)


def _to_float_array(value: ArrayLike, name: str) -> np.ndarray:
    """把输入转换为 float64 数组；类型不合法时抛出带中文说明的 TypeError。"""
    try:
        return np.asarray(value, dtype=float)
    except (TypeError, ValueError) as exc:  # 仅防御不可转换的异常输入
        raise TypeError(
            "{0} 必须为数值标量、序列或 numpy 数组，收到 {1!r}".format(name, value)
        ) from exc


def _validate_positive(arr: np.ndarray, name: str, unit: str) -> None:
    """校验数组中的有限元素严格大于 0；NaN/inf 跳过，交由后续透传处理。"""
    flat = np.ravel(arr)
    flat = flat[np.isfinite(flat)]
    bad = flat[flat <= 0.0]
    if bad.size > 0:
        raise ValueError(
            "{0} 必须为正数（单位：{1}），收到非法值 {2}".format(name, unit, bad.tolist())
        )


def _validate_non_negative(arr: np.ndarray, name: str, unit: str) -> None:
    """校验数组中的有限元素不小于 0；NaN/inf 跳过，交由后续透传处理。"""
    flat = np.ravel(arr)
    flat = flat[np.isfinite(flat)]
    bad = flat[flat < 0.0]
    if bad.size > 0:
        raise ValueError(
            "{0} 必须非负（单位：{1}），收到非法值 {2}".format(name, unit, bad.tolist())
        )


def _finalize(result: np.ndarray, scalar: bool) -> Union[float, np.ndarray]:
    """按输入是否为标量，把计算结果整理为 float 或 ndarray 返回。"""
    if scalar:
        return float(result)
    return np.asarray(result, dtype=float)


def get_ship(
    ship: Union[ShipType, str, None] = None,
    default: Union[ShipType, str] = "container",
) -> ShipType:
    """按多种写法解析出船型参数对象。

    参数:
        ship: 船型标识。支持：

            * ``None``（使用 ``default``）；
            * ``ShipType`` 实例（原样返回）；
            * 英文键名 ``"container"`` / ``"bulk"`` / ``"tanker"``；
            * 中文名 ``"集装箱船"`` / ``"散货船"`` / ``"油轮"``；
            * 英文名 ``"Container ship"`` / ``"Bulk carrier"`` / ``"Oil tanker"``。

            字符串匹配忽略大小写与首尾空格。
        default: 当 ``ship`` 为 ``None`` 时使用的默认取值，默认 ``"container"``。

    返回:
        对应的 :class:`ShipType` 船型参数对象。

    异常:
        KeyError: ``ship``（或 ``default``）不是可识别的船型取值，
            错误信息中会列出全部可用取值。
    """
    if ship is None:
        if isinstance(default, ShipType):
            return default
        ship = default
    if isinstance(ship, ShipType):
        return ship
    token = str(ship).strip().casefold()
    key = _SHIP_ALIASES.get(token)
    if key is None:
        available = "；".join(
            "{0} / {1} / {2}".format(item.key, item.name_cn, item.name_en)
            for item in SHIP_TYPES.values()
        )
        raise KeyError(
            "无法识别的船型取值 {0!r}，可用取值：{1}".format(ship, available)
        )
    return SHIP_TYPES[key]


def design_speed_ms(ship: Union[ShipType, str, None] = "container") -> float:
    """把设计航速由节（kn）换算为米每秒（m/s）。

    换算关系：1 kn = 0.5144444444 m/s。

    参数:
        ship: 船型标识，接受键名、中英文名或 :class:`ShipType` 实例
            （解析规则见 :func:`get_ship`）；``None`` 时按集装箱船处理。

    返回:
        设计航速 (m/s)。
    """
    return float(get_ship(ship).design_speed_kn * KN_TO_MS)


def encounter_period(
    Tp: ArrayLike,
    U: ArrayLike,
    beta: ArrayLike,
    g: float = G,
) -> Union[float, np.ndarray]:
    """计算船舶在波浪中的遭遇周期 Te（s）。

    公式（深水、忽略海流；omega 为波浪圆频率，k 为波数）:

    .. math::

        omega = 2\\pi / T_p,\\quad k = omega^2 / g,\\\\
        omega_e = \\left| omega - k U \\cos\\beta \\right|,\\\\
        T_e = 2\\pi / omega_e

    其中 ``beta`` 为波浪传播方向与航向的夹角：``beta = 0`` 顺浪（随浪，
    遭遇周期变长）、``beta = pi/2`` 横浪（Te = Tp）、``beta = pi`` 迎浪
    （顶浪，遭遇周期变短）。

    参数:
        Tp: 谱峰周期 (s)，标量或数组，必须为正（NaN 位置跳过校验并透传）。
        U: 船舶相对波浪的航速 (m/s)，标量或数组，必须非负。
        beta: 波浪传播方向与航向的夹角 (rad)，标量或数组，可与 Tp、U 广播。
        g: 重力加速度 (m/s^2)，默认 9.81。

    返回:
        Te (s)：标量输入返回 float，数组输入返回同广播形状的 ndarray。
        当 ``|omega_e| < 1e-9``（共振，遭遇周期趋于无穷）时返回 ``np.inf``；
        NaN 输入对应位置返回 NaN。

    异常:
        ValueError: ``Tp <= 0`` 或 ``U < 0``（数组中任一有限元素满足即抛出），
            或 ``g <= 0``。
    """
    tp = _to_float_array(Tp, "波浪周期 Tp")
    u = _to_float_array(U, "船速 U")
    heading = _to_float_array(beta, "航向夹角 beta")
    if float(g) <= 0.0:
        raise ValueError("重力加速度 g 必须为正数，收到 {0!r}".format(g))
    _validate_positive(tp, "波浪周期 Tp", "s")
    _validate_non_negative(u, "船速 U", "m/s")

    omega = 2.0 * np.pi / tp
    k = omega**2 / float(g)
    omega_e = np.abs(omega - k * u * np.cos(heading))
    with np.errstate(divide="ignore", invalid="ignore"):
        te = 2.0 * np.pi / omega_e
    # omega_e 数值上接近 0 表示共振：遭遇周期取 +inf，避免 0 除异常
    te = np.where(omega_e < 1e-9, np.inf, te)
    return _finalize(te, _is_scalar(Tp, U, beta))


def encounter_frequency(
    Tp: ArrayLike,
    U: ArrayLike,
    beta: ArrayLike,
    g: float = G,
) -> Union[float, np.ndarray]:
    """计算船舶遭遇频率 fe = 1 / Te（Hz）。

    参数:
        Tp: 谱峰周期 (s)，必须为正（NaN 透传）。
        U: 船舶相对波浪的航速 (m/s)，必须非负。
        beta: 波浪传播方向与航向的夹角 (rad)。
        g: 重力加速度 (m/s^2)，默认 9.81。

    返回:
        fe (Hz)：标量输入返回 float，数组输入返回 ndarray。
        共振导致 Te = inf 时返回 0.0；NaN 输入对应位置返回 NaN。

    异常:
        ValueError: 参数非法，规则与 :func:`encounter_period` 相同。
    """
    te = np.asarray(encounter_period(Tp, U, beta, g=g), dtype=float)
    with np.errstate(divide="ignore", invalid="ignore"):
        frequency = np.where(np.isinf(te), 0.0, 1.0 / te)
    return _finalize(frequency, te.ndim == 0)


def ship_table() -> list[dict]:
    """生成“一行一条船”的船型参数表，便于直接写入报告表格。

    返回:
        ``list[dict]``：每个字典对应一种船型，键依次为 ``key``、``船型``、
        ``总长_m``、``型宽_m``、``吃水_m``、``设计航速_kn``、``设计航速_m/s``、
        ``脆弱度``、``权重_波高``、``权重_波陡``、``权重_风速``。
        其中 ``船型`` 为“中文名 / 英文名”的展示字符串。
    """
    rows: list[dict] = []
    for ship in SHIP_TYPES.values():
        rows.append(
            {
                "key": ship.key,
                "船型": "{0} / {1}".format(ship.name_cn, ship.name_en),
                "总长_m": ship.loa_m,
                "型宽_m": ship.beam_m,
                "吃水_m": ship.draft_m,
                "设计航速_kn": ship.design_speed_kn,
                "设计航速_m/s": design_speed_ms(ship),
                "脆弱度": ship.fragility,
                "权重_波高": ship.weights[0],
                "权重_波陡": ship.weights[1],
                "权重_风速": ship.weights[2],
            }
        )
    return rows


def tm02_to_tp(
    tm02: ArrayLike,
    factor: float = TP_FROM_TM02_FACTOR,
) -> Union[float, np.ndarray]:
    """把 Tm02 平均周期经验换算为谱峰周期 Tp（s）。

    公式::

        Tp ≈ factor × Tm02

    为什么需要这一步：CMEMS WAVERYS 只提供 Tm02（谱二阶矩平均周期），
    而船舶遭遇周期公式用的是谱峰周期 Tp；二者口径不同（本数据平均
    Tm02≈7.4 s，若直接当 Tp 会把遭遇周期算得偏小）。风浪充分成长时
    ``Tp/Tm02`` 大致在 1.1—1.3，默认 ``factor = 1.20``，报告中必须注明
    这是**工程近似**并给出敏感性范围。

    参数:
        tm02: Tm02 平均周期 (s)，标量或数组，必须为正（NaN 透传）。
        factor: 经验放大系数，默认 :data:`TP_FROM_TM02_FACTOR`（1.20）。

    返回:
        Tp 估计值 (s)：标量输入返回 float，数组输入返回同形状 ndarray。

    异常:
        ValueError: ``factor <= 0`` 或 ``tm02 <= 0``。
    """
    if float(factor) <= 0.0:
        raise ValueError("Tm02→Tp 的经验系数必须为正数，收到 {0!r}".format(factor))
    values = _to_float_array(tm02, "平均周期 Tm02")
    _validate_positive(values, "平均周期 Tm02", "s")
    result = float(factor) * values
    return _finalize(np.asarray(result, dtype=float), _is_scalar(tm02))


def encounter_period_from_tm02(
    tm02: ArrayLike,
    U: ArrayLike,
    beta: ArrayLike,
    factor: float = TP_FROM_TM02_FACTOR,
    g: float = G,
) -> Union[float, np.ndarray]:
    """用 Tm02 估算船舶遭遇周期 Te（s）：先按经验系数换成 Tp，再套公式。

    等价于 ``encounter_period(tm02_to_tp(tm02, factor), U, beta, g)``。
    见 :func:`tm02_to_tp` 与 :func:`encounter_period` 的参数说明。
    """
    tp = tm02_to_tp(tm02, factor=factor)
    return encounter_period(tp, U, beta, g=g)

