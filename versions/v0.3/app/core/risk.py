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
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """返回三个指标归一化后的分量 ``(Hs', s', U')``，形状为广播后的形状。

    界面鼠标悬停时用它说明“这一段主要是波陡导致的危险”，调参时也用它
    判断哪个指标在主导风险。三个分量各自在 [0, 1]，缺测位置为 NaN。
    """
    hs_arr, steep_arr, wind_arr = np.broadcast_arrays(
        _as_float_array(hs), _as_float_array(steep), _as_float_array(wind)
    )
    hs_norm = _normalize(hs_arr, np.asarray(HS_THRESHOLDS, dtype=np.float64))
    steep_norm = _normalize(steep_arr, np.asarray(STEEP_THRESHOLDS, dtype=np.float64))
    wind_norm = _normalize(wind_arr, np.asarray(WIND_THRESHOLDS, dtype=np.float64))
    return hs_norm, steep_norm, wind_norm


def risk_index(
    hs: ArrayLike,
    steep: ArrayLike,
    wind: ArrayLike,
    ship: Optional[object] = None,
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

    返回:
        R：形状为三个输入广播后的形状，dtype=float64；标量输入返回 0 维
        数组；缺测位置为 NaN；数值严格落在闭区间 [0, 1]。

    异常:
        ValueError: ship 权重长度不为 3、含 NaN/inf、和不为 1（容差 1e-6），
            或整场缺风时 hs/steep 权重之和为 0。
    """
    weight_hs, weight_steep, weight_wind = _weights(ship)

    if wind is None:
        # 整场缺风：把风项权重按比例分摊给波高与波陡，绝不把缺测风当 0。
        hs_arr, steep_arr = np.broadcast_arrays(
            _as_float_array(hs), _as_float_array(steep)
        )
        hs_norm = _normalize(hs_arr, np.asarray(HS_THRESHOLDS, dtype=np.float64))
        steep_norm = _normalize(
            steep_arr, np.asarray(STEEP_THRESHOLDS, dtype=np.float64)
        )
        rest = weight_hs + weight_steep
        if rest <= 0.0:
            raise ValueError(
                "整场缺风时波高与波陡权重之和必须为正数，当前权重为 "
                "{0!r}".format((weight_hs, weight_steep, weight_wind))
            )
        result = (weight_hs / rest) * hs_norm + (weight_steep / rest) * steep_norm
    else:
        hs_norm, steep_norm, wind_norm = risk_components(hs, steep, wind)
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
    import traceback
    from typing import Callable

    def _check(name: str, test: Callable[[], None]) -> None:
        """执行一条测试，打印 PASS/FAIL；失败立即退出，避免带病交付。"""
        try:
            test()
        except Exception:
            print("[FAIL] " + name)
            traceback.print_exc()
            sys.exit(1)
        print("[PASS] " + name)

    def _test_mid() -> None:
        """(1) 中危样点：hs=5, steep=0.03, wind=12 -> 0.5075。"""
        result = risk_index(5.0, 0.03, 12.0)
        assert isinstance(result, np.ndarray), "返回值必须是 ndarray"
        assert result.shape == (), "标量输入应返回 0 维数组"
        assert result.dtype == np.float64, "dtype 必须是 float64"
        assert abs(float(result) - 0.5075) <= 1e-12, "R 应为 0.5075"
        hs_n, steep_n, wind_n = risk_components(5.0, 0.03, 12.0)
        assert abs(float(hs_n) - 0.625) <= 1e-12, "hs' 应为 0.625"
        assert abs(float(steep_n) - 0.4166666666666667) <= 1e-12, "steep' 应为 0.41667"
        assert abs(float(wind_n) - 0.35) <= 1e-12, "wind' 应为 0.35"
        print("       R = {0:.10f}".format(float(result)))

    def _test_threshold() -> None:
        """(2) 三指标压阈值：R=0.5；左极限连续；三个指标的锚点也正确。"""
        result = risk_index(4.0, 0.035, 15.0)
        assert abs(float(result) - 0.5) <= 1e-12, "阈值处 R 应为 0.5"
        left = risk_index(
            np.nextafter(4.0, 0.0),
            np.nextafter(0.035, 0.0),
            np.nextafter(15.0, 0.0),
        )
        gap = abs(float(left) - 0.5)
        assert gap < 1e-6, "左极限应连续，差值 {0:.3e}".format(gap)
        assert np.allclose(
            _normalize(np.asarray(HS_THRESHOLDS), np.asarray(HS_THRESHOLDS)),
            [0.25, 0.50, 0.75, 1.00],
        ), "Hs 锚点不正确"
        assert np.allclose(
            _normalize(np.asarray(STEEP_THRESHOLDS), np.asarray(STEEP_THRESHOLDS)),
            [0.25, 0.50, 0.75, 1.00],
        ), "波陡锚点不正确"
        assert np.allclose(
            _normalize(np.asarray(WIND_THRESHOLDS), np.asarray(WIND_THRESHOLDS)),
            [0.25, 0.50, 0.75, 1.00],
        ), "风速锚点不正确"
        print("       右值 R = {0:.15f}，左极限 = {1:.15f}，差 = {2:.3e}".format(
            float(result), float(left), gap
        ))

    def _test_safe() -> None:
        """(3) 全安全级：hs=1, steep=0.01, wind=5 -> 0.125。"""
        result = risk_index(1.0, 0.01, 5.0)
        assert abs(float(result) - 0.125) <= 1e-12, "R 应为 0.125"
        print("       R = {0:.10f}".format(float(result)))

    def _test_saturate() -> None:
        """(4) 全饱和：三个指标都超最高阈值 -> 1.0，且不得大于 1。"""
        result = risk_index(10.0, 0.09, 30.0)
        assert abs(float(result) - 1.0) <= 1e-12, "饱和时 R 应为 1.0"
        assert float(result) <= 1.0, "R 不得大于 1"
        assert float(risk_index(100.0, 1.0, 100.0)) == 1.0, "远高于阈值仍应饱和为 1"
        assert float(risk_index(-1.0, -0.1, -1.0)) == 0.0, "负值应截到 0"
        # 权重和略大于 1 的浮点情形也必须被 clip 兜住。
        result_tol = risk_index(
            10.0, 0.09, 30.0, ship={"w": (0.5, 0.3, 0.2000005)}
        )
        assert float(result_tol) <= 1.0, "浮点误差不得让 R 超过 1"
        print("       R = {0:.10f}".format(float(result)))

    def _test_nan() -> None:
        """(5) 缺测传染：hs=[5, nan, 3] -> [0.5075, nan, 0.3825]。"""
        result = risk_index([5.0, np.nan, 3.0], 0.03, 12.0)
        assert result.shape == (3,), "形状应为 (3,)"
        assert abs(float(result[0]) - 0.5075) <= 1e-12, "第 1 项应为 0.5075"
        assert np.isnan(result[1]), "第 2 项必须是 NaN，不能是 1.0"
        assert abs(float(result[2]) - 0.3825) <= 1e-12, "第 3 项应为 0.3825"
        assert not np.isnan(result[0]) and not np.isnan(result[2]), "有效点不应为 NaN"
        print("       R = [{0:.10f}, nan, {1:.10f}]".format(
            float(result[0]), float(result[2])
        ))

    def _test_inf() -> None:
        """(6) inf 视为缺测：hs=inf -> NaN；三个指标分别验证。"""
        assert np.isnan(float(risk_index(np.inf, 0.03, 12.0))), "hs=inf 应为 NaN"
        assert np.isnan(float(risk_index(5.0, np.inf, 12.0))), "steep=inf 应为 NaN"
        assert np.isnan(float(risk_index(5.0, 0.03, -np.inf))), "wind=-inf 应为 NaN"
        mixed = risk_index(np.array([np.inf, 5.0]), 0.03, 12.0)
        assert np.isnan(mixed[0]) and not np.isnan(mixed[1]), "仅 inf 位置为 NaN"
        print("       inf 位置均为 NaN，有效位置保留")

    def _test_monotonic() -> None:
        """(7) 单调性：hs 从 0 到 10 取 101 点，R 单调不减。"""
        hs = np.linspace(0.0, 10.0, 101)
        result = risk_index(hs, 0.03, 12.0)
        assert result.shape == (101,), "形状应为 (101,)"
        assert np.all(np.diff(result) >= -1e-12), "R 应随 hs 单调不减"
        assert np.all((result >= 0.0) & (result <= 1.0)), "R 应落在 [0, 1]"
        print("       min(diff) = {0:.3e}，R 范围 = [{1:.6f}, {2:.6f}]".format(
            float(np.min(np.diff(result))), float(np.min(result)), float(np.max(result))
        ))

    def _test_shape_and_side_effect() -> None:
        """(8) 形状、广播、空数组、输入不被修改、NaN 数量不变。"""
        rng = np.random.default_rng(20261209)
        hs = rng.uniform(0.0, 10.0, (3, 4, 5))
        steep = rng.uniform(0.0, 0.1, (3, 4, 5))
        wind = rng.uniform(0.0, 30.0, (3, 4, 5))
        hs[1, 2, 3] = np.nan
        hs_copy = hs.copy()
        steep_copy = steep.copy()
        wind_copy = wind.copy()

        result = risk_index(hs, steep, wind)
        assert result.shape == (3, 4, 5), "输出形状应为 (3, 4, 5)"
        assert result.dtype == np.float64, "dtype 必须是 float64"
        assert int(np.isnan(result).sum()) == 1, "NaN 数量应保持 1"
        assert np.isnan(result[1, 2, 3]), "被挖掉的格点应为 NaN"
        assert np.allclose(hs, hs_copy, equal_nan=True), "hs 被就地修改"
        assert np.allclose(steep, steep_copy, equal_nan=True), "steep 被就地修改"
        assert np.allclose(wind, wind_copy, equal_nan=True), "wind 被就地修改"

        # 广播：hs (2,1)、steep (1,3)、wind 标量 -> (2,3)
        hs_b = np.array([[1.0], [4.0]])
        steep_b = np.array([[0.02, 0.035, 0.05]])
        result_b = risk_index(hs_b, steep_b, 15.0)
        assert result_b.shape == (2, 3), "广播后形状应为 (2, 3)"

        empty = risk_index(np.array([]), 0.03, 12.0)
        assert empty.shape == (0,) and empty.dtype == np.float64, "空数组应返回空数组"
        all_nan = risk_index(np.full((2, 2), np.nan), 0.03, 12.0)
        assert all_nan.shape == (2, 2) and np.isnan(all_nan).all(), "全 NaN 应返回全 NaN"
        print("       shape={0}，NaN={1}，输入未被修改".format(
            result.shape, int(np.isnan(result).sum())
        ))

    def _test_ship_weights() -> None:
        """(9) 船型机制：三组不同权重结果两两不等；非法权重抛 ValueError。"""
        # 注意：以下三组只是“机制占位”，不是生产权重；实际船型权重在
        # ships.py 中定稿后作为 {"w": (...)} 传入，risk.py 不再改动。
        result_1 = float(risk_index(5.0, 0.03, 12.0, ship={"w": (0.5, 0.3, 0.2)}))
        result_2 = float(risk_index(5.0, 0.03, 12.0, ship={"w": (0.3, 0.2, 0.5)}))
        result_3 = float(risk_index(5.0, 0.03, 12.0, ship={"w": (0.2, 0.5, 0.3)}))
        assert abs(result_1 - result_2) > 1e-9, "前两组权重结果不应相同"
        assert abs(result_1 - result_3) > 1e-9, "第 1、3 组结果不应相同"
        assert abs(result_2 - result_3) > 1e-9, "第 2、3 组结果不应相同"
        assert abs(result_1 - 0.5075) <= 1e-12, "默认权重结果应为 0.5075"
        # tuple / list 两种写法与 dict 等价
        assert abs(
            float(risk_index(5.0, 0.03, 12.0, ship=(0.5, 0.3, 0.2))) - result_1
        ) <= 1e-12, "tuple 权重应与 dict 等价"
        assert abs(
            float(risk_index(5.0, 0.03, 12.0, ship=[0.5, 0.3, 0.2])) - result_1
        ) <= 1e-12, "list 权重应与 dict 等价"

        def _expect_value_error(bad_ship: object) -> None:
            """断言非法权重抛 ValueError，且错误信息带上当前值。"""
            try:
                risk_index(5.0, 0.03, 12.0, ship=bad_ship)
            except ValueError as exc:
                assert "权重" in str(exc), "错误信息应说明权重问题"
                return
            raise AssertionError("非法权重 {0!r} 应抛 ValueError".format(bad_ship))

        _expect_value_error((0.5, 0.3, 0.3))       # 和不为 1
        _expect_value_error((0.5, 0.3))            # 长度不为 3
        _expect_value_error({"w": (0.5, 0.3)})     # dict 里长度不为 3
        _expect_value_error({"x": (0.5, 0.3, 0.2)})  # 缺少键 "w"
        print("       R = {0:.6f} / {1:.6f} / {2:.6f}".format(
            result_1, result_2, result_3
        ))

    def _test_level() -> None:
        """(10) 分级：risk_level([0.1,0.25,0.6,0.9]) -> [0,1,2,3]，NaN -> -1。"""
        levels = risk_level([0.1, 0.25, 0.6, 0.9])
        assert isinstance(levels, np.ndarray), "risk_level 应返回 ndarray"
        assert levels.dtype == np.int8, "risk_level 应返回 int8"
        assert levels.tolist() == [0, 1, 2, 3], "分级结果应为 [0, 1, 2, 3]"
        assert int(risk_level(np.nan)) == -1, "NaN 应分级为 -1"
        assert risk_level(np.array([np.nan, 0.1])).tolist() == [-1, 0], "NaN 位置应为 -1"
        assert risk_level([0.249999, 0.5, 0.75]).tolist() == [0, 2, 3], "切点应归入上一级"
        assert LEVEL_NAMES == ("安全", "注意", "危险", "极端"), "LEVEL_NAMES 不正确"
        print("       levels = {0}".format(levels.tolist()))

    def _print_anchor_table() -> None:
        """打印阈值—分数对照表，供算法说明附录截图。"""
        hs_scores = _normalize(np.asarray(HS_THRESHOLDS), np.asarray(HS_THRESHOLDS))
        steep_scores = _normalize(
            np.asarray(STEEP_THRESHOLDS), np.asarray(STEEP_THRESHOLDS)
        )
        wind_scores = _normalize(
            np.asarray(WIND_THRESHOLDS), np.asarray(WIND_THRESHOLDS)
        )
        assert np.allclose(hs_scores, [0.25, 0.50, 0.75, 1.00])
        assert np.allclose(steep_scores, [0.25, 0.50, 0.75, 1.00])
        assert np.allclose(wind_scores, [0.25, 0.50, 0.75, 1.00])

        print()
        print("阈值—分数对照表（锚点分数；级内线性插值，阈值点归入上一级）")
        print("-" * 94)
        print(
            "指标" + " " * 14 + "单位" + " " * 4
            + "阈值1" + " " * 3 + "分数1" + " " * 4
            + "阈值2" + " " * 3 + "分数2" + " " * 4
            + "阈值3" + " " * 3 + "分数3" + " " * 4
            + "阈值4" + " " * 3 + "分数4"
        )
        print(
            "有效波高 Hs" + " " * 7 + "m" + " " * 7
            + f"{HS_THRESHOLDS[0]:>8.3g}{float(hs_scores[0]):>9.4f}"
            + f"{HS_THRESHOLDS[1]:>8.3g}{float(hs_scores[1]):>9.4f}"
            + f"{HS_THRESHOLDS[2]:>8.3g}{float(hs_scores[2]):>9.4f}"
            + f"{HS_THRESHOLDS[3]:>8.3g}{float(hs_scores[3]):>9.4f}"
        )
        print(
            "波陡 s" + " " * 12 + "-" + " " * 7
            + f"{STEEP_THRESHOLDS[0]:>8.3g}{float(steep_scores[0]):>9.4f}"
            + f"{STEEP_THRESHOLDS[1]:>8.3g}{float(steep_scores[1]):>9.4f}"
            + f"{STEEP_THRESHOLDS[2]:>8.3g}{float(steep_scores[2]):>9.4f}"
            + f"{STEEP_THRESHOLDS[3]:>8.3g}{float(steep_scores[3]):>9.4f}"
        )
        print(
            "10 m 风速 U" + " " * 7 + "m/s" + " " * 5
            + f"{WIND_THRESHOLDS[0]:>8.3g}{float(wind_scores[0]):>9.4f}"
            + f"{WIND_THRESHOLDS[1]:>8.3g}{float(wind_scores[1]):>9.4f}"
            + f"{WIND_THRESHOLDS[2]:>8.3g}{float(wind_scores[2]):>9.4f}"
            + f"{WIND_THRESHOLDS[3]:>8.3g}{float(wind_scores[3]):>9.4f}"
        )
        print("-" * 94)
        print("注：Hs 单位 m；波陡无量纲；U 为 10 m 风速，单位 m/s。")

    _check("(1) 中危样点 hs=5, steep=0.03, wind=12 -> 0.5075", _test_mid)
    _check("(2) 阈值 4.0/0.035/15.0 -> 0.5 且左极限连续", _test_threshold)
    _check("(3) 全安全级 hs=1, steep=0.01, wind=5 -> 0.125", _test_safe)
    _check("(4) 全饱和 -> 1.0 且不超过 1", _test_saturate)
    _check("(5) 缺测传染 -> [0.5075, nan, 0.3825]", _test_nan)
    _check("(6) inf 视为缺测 -> NaN", _test_inf)
    _check("(7) R 随 hs 单调不减", _test_monotonic)
    _check("(8) 形状/广播/无副作用/NaN 计数", _test_shape_and_side_effect)
    _check("(9) 三组船型权重结果两两不等、非法权重报错", _test_ship_weights)
    _check("(10) risk_level 分级与 NaN -> -1", _test_level)
    _print_anchor_table()
    print("\nALL TESTS PASSED (10/10)")
