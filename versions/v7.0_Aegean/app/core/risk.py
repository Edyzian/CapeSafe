# -*- coding: utf-8 -*-
"""CapeSafe 风险指数模块（core/risk.py）。

职责
----
把有效波高、波陡、10 m 风速三个海况指标按统一的四级物理阈值连续归一化到
[0, 1]，再按船型权重加权合成综合风险指数 R，供地图页、极端识别页、航线
风险页和船型对比页使用。本模块只做数值计算：不读文件、不画图、不依赖
Streamlit，导入时没有计算和打印。

单指标归一化
------------
设某指标的阈值（严格递增）为 b0 < b1 < ... < b_{n-1}，n = len(bins) = 4。
对有效值 x：

    i = np.digitize(x, bins, right=False)   # 左闭右开，阈值点归入上一级
    lo = bins[i-1]（i=0 时取 0.0），hi = bins[i]
    t = (x - lo) / (hi - lo)
    x' = (i + t) / n

即第 i 级占据 [i/n, (i+1)/n]，级内线性插值；x < 0 取 0，x >= b_{n-1} 取 1。
因此归一化函数在阈值处连续，不会出现台阶式跳变。

锚点（阈值 -> 分数）
--------------------
有效波高 Hs (m):  2 -> 0.25, 4 -> 0.50, 6 -> 0.75, 8 -> 1.00
波陡 s (-):       0.02 -> 0.25, 0.035 -> 0.50, 0.05 -> 0.75, 0.07 -> 1.00
风速 U (m/s):     10 -> 0.25, 15 -> 0.50, 20 -> 0.75, 25 -> 1.00

加权合成
--------
R = clip(w_hs * Hs' + w_steep * s' + w_wind * U', 0, 1)

默认权重为 (0.50, 0.30, 0.20)。波高权重最大，因为波高是航行安全的主导因素；
波陡反映波浪的陡峭程度，风速反映风浪驱动与船舶操纵难度。船型权重由调用方
通过 ship 传入（{"w": (...)} 或长度 3 的 tuple/list），本模块不内置任何
船型参数，避免与 ships.py 形成两套权重。

缺测处理
--------
先用 np.isfinite 建立有效值掩膜，把 NaN 与 ±inf 一起排除；只在有效值上做
digitize 与插值；最后把无效位置回填为 NaN。np.digitize(NaN) 会返回 n，
若不遮罩会被误算成 1.0（地图上凭空出现大片红色极端区），因此这一步是硬要求。

阈值模式
--------
mode="fixed"（默认）：三个指标都使用各自固定四级阈值，走 np.digitize 分段
线性映射；不传 mode 时行为与旧版一致。

mode="quantile"：三个指标分别使用调用方传入的局地 P95 阈值 hs_p95 /
steep_p95 / wind_p95（数组与输入同形状，或标量），逐点计算

    x' = clip(x / P95, 0, 1)

即 P95 本身映射为 1.0；P95 <= 0、NaN、±inf 的位置返回 NaN。某个指标未提供
P95 时，该指标回退到固定阈值；三个都未提供则报错。旧参数 p95_threshold
作为 hs_p95 的别名保留，保证原有“只传一个 P95”的调用仍可用。quantile
模式适合“按局地气候态看相对极端程度”，fixed 模式适合跨海域用同一把物理
尺子比较。

数值约定
--------
* 纯函数、无副作用：不修改输入数组（上游缓存共享），不打印、不读写文件；
* 支持标量、list、0 维数组、ndarray、xarray.DataArray（统一走 np.asarray）；
* 三个输入按 numpy 广播规则对齐，输出形状等于广播后的形状；
* 返回 np.ndarray（dtype=float64），标量输入返回 0 维数组，不返回 float；
* 为兼容现有 core/api.py，ship 也接受带 weights 属性的船型对象（如
  core.ships.ShipType，只取其权重）或船型名称字符串（延迟导入 core.ships），
  wind 传 None 时按 hs/steep 两因素重归一化；单点缺测仍严格用 NaN 透传。
"""

from __future__ import annotations

from typing import Optional, Sequence, Union

import numpy as np

__all__ = [
    "G",
    "HS_THRESHOLDS",
    "STEEP_THRESHOLDS",
    "WIND_THRESHOLDS",
    "DEFAULT_WEIGHTS",
    "RISK_LEVEL_THRESHOLDS",
    "LEVEL_NAMES",
    "RISK_LEVEL_NAMES",
    "wave_steepness",
    "risk_components",
    "risk_index",
    "risk_level",
]

#: 重力加速度 (m/s^2)，仅用于由谱峰周期换算波陡
G: float = 9.81

#: 有效波高四级阈值 (m)：2、4、6、8 m；恰好等于阈值时归入上一级
HS_THRESHOLDS: tuple[float, float, float, float] = (2.0, 4.0, 6.0, 8.0)

#: 波陡（Hs/L，无量纲）四级阈值：0.02、0.035、0.05、0.07
STEEP_THRESHOLDS: tuple[float, float, float, float] = (0.02, 0.035, 0.05, 0.07)

#: 10 m 高度风速四级阈值 (m/s)：10、15、20、25 m/s
WIND_THRESHOLDS: tuple[float, float, float, float] = (10.0, 15.0, 20.0, 25.0)

#: 默认权重（波高、波陡、风速），三者之和为 1
DEFAULT_WEIGHTS: tuple[float, float, float] = (0.50, 0.30, 0.20)

#: 综合风险指数 R 的四级分级切点：R < 0.25 -> 0，0.25 -> 1，0.50 -> 2，0.75 -> 3
RISK_LEVEL_THRESHOLDS: tuple[float, float, float] = (0.25, 0.50, 0.75)

#: 四级中文名：0=安全、1=注意、2=危险、3=极端（界面配色与文案使用）
LEVEL_NAMES: tuple[str, str, str, str] = ("安全", "注意", "危险", "极端")

#: 兼容旧接口的别名；新代码统一使用 LEVEL_NAMES
RISK_LEVEL_NAMES: tuple[str, str, str, str] = LEVEL_NAMES

#: 数值输入类型别名：标量、序列或 numpy 数组（xarray.DataArray 也可直接传入）
ArrayLike = Union[float, int, Sequence[float], np.ndarray]


def _as_float_array(value: ArrayLike) -> np.ndarray:
    """把任意数值输入统一转成 float64 数组，不复制、不修改原对象。"""
    return np.asarray(value, dtype=np.float64)


def _normalize(x: np.ndarray, bins: np.ndarray) -> np.ndarray:
    """单指标四段线性归一化到 [0, 1]，NaN/±inf 原位置回填 NaN。

    物理含义：阈值来自海况等级划分，不是样本极值；级内线性插值保证沿程
    风险曲线连续。x 为负（插值或物理异常）按 0 处理，超过最高阈值按 1
    饱和，绝不允许外推出 [0, 1] 之外。

    参数:
        x: 指标值数组，可含 NaN/inf。
        bins: 严格递增的阈值数组，长度即级数 n（本项目 n=4）。

    返回:
        与 x 同形状的 float64 数组；无效位置为 NaN。
    """
    values = np.asarray(x, dtype=np.float64)
    edges = np.asarray(bins, dtype=np.float64).reshape(-1)
    n_levels = int(edges.size)
    if n_levels == 0:
        raise ValueError("bins 不能为空")
    if not np.all(np.isfinite(edges)):
        raise ValueError("bins 必须全部为有限数值，当前为 {0!r}".format(edges))

    # 先展平再统一处理：0 维、空数组、三维场走同一条路径，避免布尔索引
    # 在 0 维数组上的边界问题。values 本身只读，不就地修改。
    flat = values.reshape(-1)
    valid = np.isfinite(flat)
    safe = np.where(valid, flat, 0.0)

    # 缺测值替换成 0 后再 digitize，既保持向量化，又不会让 NaN 变成末级。
    level = np.digitize(safe, edges, right=False)
    score = np.ones_like(safe, dtype=np.float64)

    # level == n_levels 表示已达到/超过最高阈值，保持 1.0（饱和，不外推）。
    inner = level < n_levels
    if np.any(inner):
        idx = level[inner]
        lo = np.where(idx > 0, edges[np.maximum(idx - 1, 0)], 0.0)
        hi = edges[np.minimum(idx, n_levels - 1)]
        span = hi - lo
        # 理论上阈值不重复时 span > 0；仍用 where 保护退化的 hi == lo，
        # 避免除零警告，也避免依赖 Python 的 ZeroDivisionError。
        safe_span = np.where(span > 0.0, span, 1.0)
        frac = np.where(span > 0.0, (safe[inner] - lo) / safe_span, 0.0)
        score[inner] = (idx + frac) / n_levels

    score = np.clip(score, 0.0, 1.0)
    score = np.where(valid, score, np.nan)
    return score.reshape(values.shape)


def _check_mode(mode: str) -> str:
    """校验阈值模式，只允许 fixed / quantile，避免拼写错误静默走错分支。"""
    if mode not in ("fixed", "quantile"):
        raise ValueError(
            "mode 必须为 'fixed' 或 'quantile'，当前为 {0!r}".format(mode)
        )
    return mode


def _broadcast_p95(
    p95_threshold: Optional[ArrayLike],
    shape: tuple[int, ...],
) -> np.ndarray:
    """把局地 P95 阈值广播到输入形状，并给出可读的形状错误。

    p95_threshold 允许是标量、二维场或与 hs 同形状的三维场；只要它能广播到
    广播后的输入形状即可。这里用 broadcast_to 而不是 broadcast_arrays，避免
    P95 反过来把输出形状撑大。
    """
    if p95_threshold is None:
        raise ValueError(
            "mode='quantile' 时必须提供 p95_threshold"
            "（与 hs 同形状的局地 P95 数组，单位 m）"
        )
    try:
        p95 = np.asarray(p95_threshold, dtype=np.float64)
    except (TypeError, ValueError) as exc:
        raise ValueError(
            "p95_threshold 必须为数值数组，当前为 {0!r}".format(p95_threshold)
        ) from exc
    try:
        return np.broadcast_to(p95, shape)
    except ValueError as exc:
        raise ValueError(
            "p95_threshold 形状 {0} 不能广播到输入形状 {1}".format(
                p95.shape, shape
            )
        ) from exc


def _resolve_p95(
    mode: str,
    hs_p95: Optional[ArrayLike],
    steep_p95: Optional[ArrayLike],
    wind_p95: Optional[ArrayLike],
    legacy_p95: Optional[ArrayLike],
) -> tuple[Optional[ArrayLike], Optional[ArrayLike], Optional[ArrayLike]]:
    """解析三个指标的 P95 阈值，并兼容旧的单 p95_threshold 参数。

    旧参数 p95_threshold 只作为 hs_p95 的别名，不改变波陡、风速的语义。
    quantile 模式下允许只给部分指标（未给的指标回退固定阈值），但三者全空
    没有意义，直接报错。
    """
    if hs_p95 is None and legacy_p95 is not None:
        hs_p95 = legacy_p95
    if mode == "quantile" and hs_p95 is None and steep_p95 is None and wind_p95 is None:
        raise ValueError(
            "mode='quantile' 时至少提供 hs_p95、steep_p95、wind_p95 之一"
            "（旧参数 p95_threshold 等价于 hs_p95）"
        )
    return hs_p95, steep_p95, wind_p95


def _indicator_normalize(
    x: np.ndarray,
    bins: np.ndarray,
    mode: str,
    p95_threshold: Optional[ArrayLike],
) -> np.ndarray:
    """按 fixed / quantile 两种模式归一化单个指标。

    fixed：走 _normalize 的四级 digitize 分段线性映射。
    quantile：x' = clip(x / P95, 0, 1)；P95 无效的位置回填 NaN。
    某个指标没有提供 P95 时回退 fixed，保证旧调用仍能跑。
    """
    if mode == "fixed" or p95_threshold is None:
        return _normalize(x, np.asarray(bins, dtype=np.float64))

    p95 = _broadcast_p95(p95_threshold, x.shape)
    valid = np.isfinite(x) & np.isfinite(p95) & (p95 > 0.0)
    with np.errstate(divide="ignore", invalid="ignore"):
        ratio = x / p95
    return np.asarray(
        np.where(valid, np.clip(ratio, 0.0, 1.0), np.nan), dtype=np.float64
    )


def _weights(ship: Optional[object]) -> tuple[float, float, float]:
    """解析船型权重并校验，返回 (波高, 波陡, 风速) 三个 float。

    支持的形式：
    * None：使用 DEFAULT_WEIGHTS；
    * dict：读取 ``{"w": (w_hs, w_steep, w_wind)}``；
    * 长度 3 的 tuple/list/ndarray：直接作为权重；
    * 带 ``weights`` 属性的船型对象（兼容 core.ships.ShipType，只取权重）；
    * 船型名称字符串（延迟导入 core.ships.get_ship，权重仍只写在 ships.py）。

    权重必须长度 3、全部有限、和为 1（容差 1e-6）。不满足时抛出 ValueError，
    错误信息带上当前值；绝不静默归一化——静默改权重会让“三船型结果一样”
    这类问题很难排查。
    """
    if ship is None:
        raw: object = DEFAULT_WEIGHTS
    elif isinstance(ship, dict):
        if "w" not in ship:
            raise ValueError(
                "ship 为 dict 时必须包含键 'w'（长度 3 的权重），当前为 "
                "{0!r}".format(ship)
            )
        raw = ship["w"]
    elif isinstance(ship, (tuple, list, np.ndarray)):
        raw = ship
    elif isinstance(ship, str):
        # 延迟导入：risk.py 的计算路径仍只依赖 numpy；只有按名称取权重时
        # 才需要 core.ships，且权重仍只在 ships.py 中维护。
        try:
            from core.ships import get_ship
        except ImportError as exc:
            raise ValueError(
                "无法解析船型名称 {0!r}：当前环境不能导入 core.ships".format(ship)
            ) from exc
        try:
            raw = get_ship(ship).weights
        except KeyError as exc:
            raise ValueError(
                "无法识别的船型名称 {0!r}，可用取值见 core.ships.SHIP_TYPES".format(
                    ship
                )
            ) from exc
    elif hasattr(ship, "weights"):
        # 鸭子类型兼容 core.ships.ShipType：不 import ships，避免循环依赖。
        raw = ship.weights
    else:
        raise ValueError(
            "ship 必须为 None、dict（如 {{'w': (0.5, 0.3, 0.2)}}）或长度 3 "
            "的 tuple/list，当前为 {0!r}".format(ship)
        )

    try:
        values = np.asarray(raw, dtype=np.float64).reshape(-1)
    except (TypeError, ValueError) as exc:
        raise ValueError(
            "权重必须为 3 个数值，当前为 {0!r}".format(raw)
        ) from exc

    if values.size != 3:
        raise ValueError(
            "权重必须为长度 3（波高、波陡、风速），当前为 {0!r}（{1} 个）".format(
                raw, values.size
            )
        )
    if not np.all(np.isfinite(values)):
        raise ValueError("权重必须全部为有限数值，当前为 {0!r}".format(raw))

    total = float(values.sum())
    if abs(total - 1.0) > 1e-6:
        raise ValueError(
            "权重之和必须为 1（容差 1e-6），当前为 {0!r}，实际和为 {1!r}".format(
                raw, total
            )
        )
    return (float(values[0]), float(values[1]), float(values[2]))


def wave_steepness(hs: ArrayLike, tp: ArrayLike) -> np.ndarray:
    """由有效波高和谱峰周期计算深水波陡 s = 2*pi*Hs/(g*Tp^2)。

    这是给仍持有 Tp 的调用方（如 core/api.py）准备的便捷换算；风险主函数
    仍直接接收已经算好的 steep，避免在风险层重复做物理量换算。

    参数:
        hs: 有效波高 (m)。
        tp: 谱峰周期 (s)，有限值必须大于 0；NaN/inf 位置返回 NaN。

    返回:
        波陡（无量纲），形状为 hs 与 tp 广播后的形状，dtype=float64。
    """
    hs_arr = np.asarray(hs, dtype=np.float64)
    tp_arr = np.asarray(tp, dtype=np.float64)
    valid = np.isfinite(hs_arr) & np.isfinite(tp_arr)
    if np.any(valid & (tp_arr <= 0.0)):
        raise ValueError(
            "谱峰周期 Tp 必须为正数（单位：s），当前为 {0!r}".format(tp_arr)
        )
    with np.errstate(divide="ignore", invalid="ignore"):
        steep = 2.0 * np.pi * hs_arr / (G * tp_arr**2)
    steep = np.where(valid, steep, np.nan)
    return np.asarray(steep, dtype=np.float64)


def risk_components(
    hs: ArrayLike,
    steep: ArrayLike,
    wind: ArrayLike,
    mode: str = "fixed",
    p95_threshold: Optional[ArrayLike] = None,
    hs_p95: Optional[ArrayLike] = None,
    steep_p95: Optional[ArrayLike] = None,
    wind_p95: Optional[ArrayLike] = None,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """返回三个指标归一化后的分量 ``(Hs', s', U')``，形状为广播后的形状。

    界面鼠标悬停时用它说明“这一段主要是波陡导致的危险”，调参时也用它
    判断哪个指标在主导风险。三个分量各自在 [0, 1]，缺测位置为 NaN。

    参数:
        hs: 有效波高 (m)。
        steep: 波陡（无量纲）。
        wind: 10 m 风速 (m/s)。
        mode: ``"fixed"``（默认）用固定阈值；``"quantile"`` 各指标分别用
            hs_p95 / steep_p95 / wind_p95 做局地 P95 归一化。
        p95_threshold: 旧版兼容参数，等价于 hs_p95。
        hs_p95 / steep_p95 / wind_p95: quantile 模式下三个指标各自的局地
            P95（与输入同形状或标量）；未提供的指标回退固定阈值。

    返回:
        ``(Hs', s', U')`` 三个与广播后输入同形状的 float64 数组。
    """
    mode = _check_mode(mode)
    hs_p95, steep_p95, wind_p95 = _resolve_p95(
        mode, hs_p95, steep_p95, wind_p95, p95_threshold
    )
    hs_arr, steep_arr, wind_arr = np.broadcast_arrays(
        _as_float_array(hs), _as_float_array(steep), _as_float_array(wind)
    )
    return (
        _indicator_normalize(hs_arr, HS_THRESHOLDS, mode, hs_p95),
        _indicator_normalize(steep_arr, STEEP_THRESHOLDS, mode, steep_p95),
        _indicator_normalize(wind_arr, WIND_THRESHOLDS, mode, wind_p95),
    )


def risk_index(
    hs: ArrayLike,
    steep: ArrayLike,
    wind: ArrayLike,
    ship: Optional[object] = None,
    mode: str = "fixed",
    p95_threshold: Optional[ArrayLike] = None,
    hs_p95: Optional[ArrayLike] = None,
    steep_p95: Optional[ArrayLike] = None,
    wind_p95: Optional[ArrayLike] = None,
) -> np.ndarray:
    """计算综合风险指数 R，返回 [0, 1] 的 float64 ndarray。

    公式::

        R = clip(w_hs * Hs' + w_steep * s' + w_wind * U', 0, 1)

    参数:
        hs: 有效波高 (m)。
        steep: 波陡（无量纲）。
        wind: 10 m 风速 (m/s)。整场缺风时可传 None，此时按 hs/steep 的
            权重重新归一化（兼容旧 api.py，严禁把缺风当 0 m/s）；单点
            缺测请用 NaN，该点结果为 NaN。
        ship: 权重来源。None 用默认权重；dict 用 ``{"w": (...)}``；也可
            直接传长度 3 的 tuple/list，或带 weights 属性的船型对象。
        mode: 阈值模式。``"fixed"``（默认）三个指标都用固定阈值；
            ``"quantile"`` 三个指标分别用 hs_p95 / steep_p95 / wind_p95
            做局地 P95 归一化，即 ``x' = clip(x / P95, 0, 1)``。
        p95_threshold: 旧版兼容参数，等价于 hs_p95；新代码建议直接用下面三个。
        hs_p95 / steep_p95 / wind_p95: quantile 模式下三个指标各自的局地
            P95（与输入同形状或标量）。某个指标未提供时回退该指标固定阈值；
            三者都未提供则报错。P95 <= 0、NaN、±inf 的位置返回 NaN。

    返回:
        R：形状为三个输入广播后的形状，dtype=float64；标量输入返回 0 维
        数组；缺测位置为 NaN；数值严格落在闭区间 [0, 1]。

    异常:
        ValueError: mode 不是 fixed/quantile；quantile 模式三个 P95 都未提供
            或形状不能广播；ship 权重长度不为 3、含 NaN/inf、和不为 1
            （容差 1e-6）；或整场缺风时 hs/steep 权重之和为 0。
    """
    mode = _check_mode(mode)
    hs_p95, steep_p95, wind_p95 = _resolve_p95(
        mode, hs_p95, steep_p95, wind_p95, p95_threshold
    )
    weight_hs, weight_steep, weight_wind = _weights(ship)

    if wind is None:
        # 整场缺风：把风项权重按比例分摊给波高与波陡，绝不把缺测风当 0。
        hs_arr, steep_arr = np.broadcast_arrays(
            _as_float_array(hs), _as_float_array(steep)
        )
        hs_norm = _indicator_normalize(hs_arr, HS_THRESHOLDS, mode, hs_p95)
        steep_norm = _indicator_normalize(
            steep_arr, STEEP_THRESHOLDS, mode, steep_p95
        )
        rest = weight_hs + weight_steep
        if rest <= 0.0:
            raise ValueError(
                "整场缺风时波高与波陡权重之和必须为正数，当前权重为 "
                "{0!r}".format((weight_hs, weight_steep, weight_wind))
            )
        result = (weight_hs / rest) * hs_norm + (weight_steep / rest) * steep_norm
    else:
        hs_norm, steep_norm, wind_norm = risk_components(
            hs,
            steep,
            wind,
            mode=mode,
            hs_p95=hs_p95,
            steep_p95=steep_p95,
            wind_p95=wind_p95,
        )
        result = (
            weight_hs * hs_norm
            + weight_steep * steep_norm
            + weight_wind * wind_norm
        )

    return np.asarray(np.clip(result, 0.0, 1.0), dtype=np.float64)


def risk_level(r: ArrayLike) -> np.ndarray:
    """把连续风险指数 R 分成四级标号（int8）：0/1/2/3，NaN 为 -1。

    分级规则（阈值点归入上一级）::

        R < 0.25        -> 0（安全）
        0.25 <= R < 0.5 -> 1（注意）
        0.5 <= R < 0.75 -> 2（危险）
        R >= 0.75       -> 3（极端）

    只用于配色和文案，不参与风险数值运算。返回形状与输入相同；标量输入
    返回 0 维 int8 数组。
    """
    values = np.asarray(r, dtype=np.float64)
    levels = np.digitize(
        values, np.asarray(RISK_LEVEL_THRESHOLDS, dtype=np.float64), right=False
    ).astype(np.int8)
    # digitize 对 NaN 返回末级，这里显式改为 -1（无等级/未知）。
    levels = np.where(np.isfinite(values), levels, np.int8(-1)).astype(np.int8)
    return levels


# ---------------------------------------------------------------------------
# 自检：直接运行 python core/risk.py；任一失败立即 sys.exit(1)
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    import sys

    def _fmt(value: object) -> str:
        """把标量、None 或数组格式化成便于打印的一行。"""
        if value is None:
            return "-"
        arr = np.asarray(value)
        if arr.ndim == 0:
            return f"{float(arr):.6g}"
        return np.array2string(arr, precision=4, separator=", ")

    cases = [
        # hs=1 -> 1/8=0.125；steep=0.01 -> 0.01/0.02*0.25=0.125；
        # wind=5 -> 5/10*0.25=0.125；R=0.125。
        ("全安全级", 1.0, 0.01, 5.0, {"mode": "fixed"}, 0.125),
        # hs=5 -> (2+0.5)/4=0.625；steep=0.03 -> (1+2/3)/4=0.416667；
        # wind=12 -> (1+0.4)/4=0.35；R=0.5*0.625+0.3*0.416667+0.2*0.35=0.5075。
        ("中危样点", 5.0, 0.03, 12.0, {"mode": "fixed"}, 0.5075),
        # 三项都恰好压在第二个阈值：各为 0.5；R=0.5；左极限也应连续。
        ("阈值 4/0.035/15", 4.0, 0.035, 15.0, {"mode": "fixed"}, 0.5),
        # 三项都超过最高阈值：各为 1.0；R=1.0；负值应归零。
        ("全饱和", 10.0, 0.09, 30.0, {"mode": "fixed"}, 1.0),
        # 旧参数 p95_threshold 兼容：只给 hs 的 P95，steep/wind 回退 fixed。
        # hs=5、P95=5 -> hs'=1 -> R=0.695；
        # hs=3、P95=10 -> hs'=0.3 -> R=0.5*0.3+0.125+0.07=0.345；NaN 透传。
        (
            "quantile 旧参数（仅 hs）",
            np.array([5.0, np.nan, 3.0]),
            0.03,
            12.0,
            {"mode": "quantile", "p95_threshold": np.array([5.0, 5.0, 10.0])},
            np.array([0.695, np.nan, 0.345]),
        ),
        # 三指标全部 quantile：
        # hs'=5/10=0.5；steep'=0.03/0.04=0.75；wind'=12/20=0.6；
        # R=0.5*0.5 + 0.3*0.75 + 0.2*0.6 = 0.595。
        (
            "三指标全部 quantile",
            5.0,
            0.03,
            12.0,
            {"mode": "quantile", "hs_p95": 10.0, "steep_p95": 0.04, "wind_p95": 20.0},
            0.595,
        ),
    ]

    def _fmt_kwargs(kwargs: dict) -> str:
        """打印 mode 和 P95 参数，便于核对每组阈值。"""
        parts = [f"mode={kwargs.get('mode', 'fixed')}"]
        for key in ("p95_threshold", "hs_p95", "steep_p95", "wind_p95"):
            if key in kwargs:
                parts.append(f"{key}={_fmt(kwargs[key])}")
        return ", ".join(parts)

    failed = False
    for number, (name, hs, steep, wind, kwargs, expected) in enumerate(cases, start=1):
        result = risk_index(hs, steep, wind, **kwargs)
        hs_n, steep_n, wind_n = risk_components(hs, steep, wind, **kwargs)
        ok = bool(np.allclose(result, expected, equal_nan=True, atol=1e-12))
        print(f"[{number}] {name}    {_fmt_kwargs(kwargs)}")
        print(f"    输入: hs={_fmt(hs)}, steep={_fmt(steep)}, wind={_fmt(wind)}")
        print(f"    分量: hs'={_fmt(hs_n)}, steep'={_fmt(steep_n)}, wind'={_fmt(wind_n)}")
        print(f"    R={_fmt(result)}    期望={_fmt(expected)}    {'PASS' if ok else 'FAIL'}")
        if number == 6:
            print("    演算: hs'=5/10=0.5；steep'=0.03/0.04=0.75；wind'=12/20=0.6")
            print("          R=0.5*0.5 + 0.3*0.75 + 0.2*0.6 = 0.595")
        failed = failed or not ok

    # 边界补充：阈值左极限连续；负值归零。
    left = risk_index(
        np.nextafter(4.0, 0.0),
        np.nextafter(0.035, 0.0),
        np.nextafter(15.0, 0.0),
    )
    left_gap = abs(float(left) - 0.5)
    print(f"[边界] 阈值左极限 R={float(left):.15f}，与 0.5 差 {left_gap:.3e}")
    if left_gap >= 1e-6:
        print("       左极限不连续，FAIL")
        failed = True
    negative = float(risk_index(-1.0, -0.1, -1.0))
    print(f"[边界] 负值 R={negative:.6g}（应为 0）")
    if negative != 0.0:
        failed = True

    if failed:
        print("\n存在失败用例")
        sys.exit(1)
    print("\nALL 6 TESTS PASSED")
