# -*- coding: utf-8 -*-
"""CapeSafe 航线风险剖面模块。

本模块负责“界面③：航线 + 沿程风险曲线”所需的全部几何与风险采样计算：

1. :func:`great_circle_nodes` —— 大圆航线等分节点生成（球面插值 slerp）；
2. :func:`sample_grid` —— 规则经纬网格上的双线性 / 最近邻场采样；
3. :func:`route_profile` —— 串联航速、航时、风险分级与危险航段统计；
4. :func:`route_summary_text` —— 生成中文摘要，供界面与报告直接引用。

坐标与单位约定
--------------
* 经度、纬度单位均为度（°）：东经、北纬为正，西经、南纬为负
  （好望角海区约在 lon ∈ [10, 35]、lat ∈ [-50, -20]）；
* 输出经度统一归一化到 ``[-180, 180)``，因此输入 180° 会输出 -180°；
* 距离单位为千米（km），地球半径取 ``EARTH_RADIUS_KM = 6371.0088`` km；
* 航速单位一律为节（kn），换算关系 ``1 kn = KNOT_TO_MS m/s = 1.852 km/h``；
* 时间单位为小时（h）；
* 方位角单位为度，范围 ``[0, 360)``：0° 正北、90° 正东、180° 正南、270° 正西；
* 风险值取值 0—1，缺失一律用 NaN 表示（NaN 全程透传，绝不当作 0）；
* 风险等级 0—3：0 低风险（R<0.25）、1 中风险（0.25≤R<0.5）、
  2 高风险（0.5≤R<0.75）、3 极高风险（R≥0.75）；NaN 对应等级 -1（未知）。

计算口径
--------
* 大圆航线：先转单位球直角坐标，用球面线性插值（slerp）
  ``v = (sin((1-f)θ)·A + sin(fθ)·B) / sin θ`` 得到球面节点，再转回经纬度；
  起终点重合（θ 极小）时退化为经纬度线性插值，避免除零；近对跖点
  （θ≈π）时 sin θ 亦趋近 0，改用“起点切向”参数化避免数值失稳。
* 段距离：对每一对相邻节点用 haversine 公式计算，再累加为累计航程。
* 航线耗时：``time_h = 累计航程 / (speed * 1.852)``。
* ``danger_km`` / ``danger_hours`` 的统计口径：对每条航段 i（连接节点 i 与
  i+1），只要其两端节点中**至少一端**风险等级 ≥ 2，该段航程与航时即计入
  危险里程 / 危险航时。因此危险统计会包含危险节点区间前后各“半段”。
* ``summary["danger_segments"]`` 把等级 ≥ 2 的**连续节点**合并为区间
  ``{"i0": 起点节点序号, "i1": 终点节点序号, "km": dist[i1]-dist[i0]}``；
  注意其 ``km`` 是节点区间内的累计航程，合计值通常略小于 ``danger_km``
  （后者按上述“段至少一端危险”口径，含区间两端各半段）。

设计原则
--------
纯函数、无副作用：不打印、不写文件、不修改入参，导入模块无任何副作用；
参数非法时抛出带中文说明的 ``ValueError``。仅依赖 numpy。
"""

from __future__ import annotations

import numpy as np

# ---------------------------------------------------------------------------
# 常量
# ---------------------------------------------------------------------------

#: 地球平均半径 (km)，用于 haversine 距离与大圆插值
EARTH_RADIUS_KM: float = 6371.0088

#: 航线离散的默认节点数（含起点与终点）
DEFAULT_NODES: int = 100

#: 节 → 米/秒 的换算系数（1 kn = 0.5144444444 m/s）
KNOT_TO_MS: float = 0.5144444444

#: 综合风险分级阈值：R<0.25→0 低风险；0.25≤R<0.5→1 中风险；
#: 0.5≤R<0.75→2 高风险；R≥0.75→3 极高风险（与 core.risk 保持一致）
RISK_LEVEL_THRESHOLDS: tuple[float, float, float] = (0.25, 0.5, 0.75)

#: 节 → 千米/小时 的换算系数（1 kn = 1.852 km/h，规格要求固定取 1.852）
_KMH_PER_KNOT: float = 1.852

#: 经度周期 (°)
_LON_PERIOD_DEG: float = 360.0

#: sin θ 小于该阈值时视为起终点重合，走线性插值退化分支 (rad)
_SLERP_EPS_RAD: float = 1e-10

#: π-θ 小于该阈值时视为近对跖点，改用切向参数化 (rad)
_ANTIPODAL_EPS_RAD: float = 1e-10


# ---------------------------------------------------------------------------
# 内部工具：参数校验与标量/数组整理
# ---------------------------------------------------------------------------


def _scalar_float(value: object, name: str) -> float:
    """把输入转换为 Python float 标量，失败时抛带中文说明的 ValueError。

    参数:
        value: 待转换的数值（接受 Python 标量、0 维 numpy 数组）。
        name: 参数名，仅用于错误信息。

    返回:
        转换后的 float。

    异常:
        ValueError: 输入不可转换为数值，或不是标量（如传入了数组）。
    """
    try:
        array = np.asarray(value, dtype=float)
    except (TypeError, ValueError) as exc:
        raise ValueError(
            "{0} 必须为数值标量（单位：度 或 节），收到 {1!r}".format(name, value)
        ) from exc
    if array.ndim != 0:
        raise ValueError(
            "{0} 必须为标量数值，收到形状为 {1} 的数组".format(name, array.shape)
        )
    return float(array)


def _validate_lat_values(lat: np.ndarray, name: str) -> None:
    """校验纬度是否落在 [-90, 90] 度内（NaN 视为缺失，放行）。

    参数:
        lat: 纬度数组（任意形状，单位：度）。
        name: 参数名，仅用于错误信息。

    异常:
        ValueError: 存在 |lat| > 90 的元素。
    """
    bad = np.abs(lat) > 90.0
    if bool(np.any(bad)):
        values = np.asarray(lat)[np.asarray(bad)]
        first = float(np.ravel(values)[0])
        raise ValueError(
            "{0} 超出纬度合法范围 [-90, 90] 度，非法值示例：{1}".format(name, first)
        )


def _validate_node_count(n: object) -> int:
    """校验节点数 n：必须为 ≥ 2 的整数。

    参数:
        n: 节点数，必须为 Python int 或 numpy 整型（bool 会被拒绝）。

    返回:
        转换后的 Python int。

    异常:
        ValueError: n 不是整数，或 n < 2。
    """
    if isinstance(n, (bool, np.bool_)) or not isinstance(n, (int, np.integer)):
        raise ValueError("节点数 n 必须为整数（≥ 2），收到 {0!r}".format(n))
    count = int(n)
    if count < 2:
        raise ValueError("节点数 n 必须 ≥ 2（含起点与终点），收到 {0}".format(count))
    return count


def _as_scalar_or_array(value: object) -> float | np.ndarray:
    """把计算结果整理为返回值：0 维结果返回 float，其余返回 ndarray。"""
    array = np.asarray(value)
    if array.ndim == 0:
        return float(array)
    return array


def _normalize_lon_scalar(lon: float) -> float:
    """把单个经度归一化到 [-180, 180)（180° 映射为 -180°）。

    已在 [-180, 180) 内的输入原样返回，避免 ``+180/-180`` 抵消带来的精度损失
    （极短距离航线需要保住末位精度）。
    """
    value = float(lon)
    if -180.0 <= value < 180.0:
        return value
    return float(np.mod(value + 180.0, _LON_PERIOD_DEG) - 180.0)


def _wrap_lon_array(lon_deg: np.ndarray) -> np.ndarray:
    """把度数制经度数组按一周期平移归一化到 [-180, 180)。

    与 ``np.mod(lon+180, 360)-180`` 等价，但对已在范围内（含 180→-180 边界）
    的值直接平移，不做 +180/-180 抵消，适合需要保精度的极短距离场景。
    """
    wrapped = np.asarray(lon_deg, dtype=float).copy()
    # 输入均落在 (-360, 360)，各方向最多平移一个周期即可；+180≡-180 统一取 -180
    wrapped = np.where(wrapped >= 180.0, wrapped - _LON_PERIOD_DEG, wrapped)
    wrapped = np.where(wrapped < -180.0, wrapped + _LON_PERIOD_DEG, wrapped)
    return wrapped



def _broadcast_lonlat(
    lon1: object,
    lat1: object,
    lon2: object,
    lat2: object,
    lon1_name: str = "lon1",
    lat1_name: str = "lat1",
    lon2_name: str = "lon2",
    lat2_name: str = "lat2",
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """把两组经纬度输入转为 float 数组并按 numpy 广播规则对齐，同时校验纬度。

    参数:
        lon1, lat1, lon2, lat2: 经纬度（度），可为标量、列表或数组。
        lon1_name, lat1_name, lon2_name, lat2_name: 参数名，仅用于错误信息。

    返回:
        ``(lon1, lat1, lon2, lat2)`` 四个广播后的 float64 数组。

    异常:
        ValueError: 输入不可转换为数值，或任一纬度 |lat| > 90。
    """
    try:
        lon1_a = np.asarray(lon1, dtype=float)
        lat1_a = np.asarray(lat1, dtype=float)
        lon2_a = np.asarray(lon2, dtype=float)
        lat2_a = np.asarray(lat2, dtype=float)
    except (TypeError, ValueError) as exc:
        raise ValueError("经纬度参数必须为数值（单位：度）") from exc
    lon1_b, lat1_b, lon2_b, lat2_b = np.broadcast_arrays(
        lon1_a, lat1_a, lon2_a, lat2_a
    )
    _validate_lat_values(lat1_b, lat1_name)
    _validate_lat_values(lat2_b, lat2_name)
    return lon1_b, lat1_b, lon2_b, lat2_b


# ---------------------------------------------------------------------------
# 内部工具：球面几何核心公式（不做校验，供已校验过的内部调用）
# ---------------------------------------------------------------------------


def _haversine_km_core(
    lon1: np.ndarray, lat1: np.ndarray, lon2: np.ndarray, lat2: np.ndarray
) -> np.ndarray:
    """haversine 球面距离核心公式（弧度制内部计算，不做参数校验）。

    公式::

        a = sin²(Δφ/2) + cos φ1 · cos φ2 · sin²(Δλ/2)
        c = 2 · atan2(√a, √(1-a))
        d = R · c

    参数:
        lon1, lat1, lon2, lat2: 广播后的经纬度数组（度）。

    返回:
        球面距离数组（km），NaN 透传。
    """
    phi1 = np.radians(lat1)
    phi2 = np.radians(lat2)
    dphi = np.radians(lat2 - lat1)
    dlam = np.radians(lon2 - lon1)
    a = np.sin(dphi / 2.0) ** 2 + np.cos(phi1) * np.cos(phi2) * np.sin(dlam / 2.0) ** 2
    # 浮点误差可能让 a 略超出 [0, 1]，clip 后开方更稳健
    a = np.clip(a, 0.0, 1.0)
    c = 2.0 * np.arctan2(np.sqrt(a), np.sqrt(1.0 - a))
    return EARTH_RADIUS_KM * c


def _initial_bearing_deg_core(
    lon1: np.ndarray, lat1: np.ndarray, lon2: np.ndarray, lat2: np.ndarray
) -> np.ndarray:
    """初始方位角核心公式（不做参数校验），结果归一化到 [0, 360)。

    公式::

        y = sin(Δλ) · cos φ2
        x = cos φ1 · sin φ2 - sin φ1 · cos φ2 · cos(Δλ)
        bearing = atan2(y, x)  （再取 mod 360）

    参数:
        lon1, lat1, lon2, lat2: 广播后的经纬度数组（度）。

    返回:
        初始方位角数组（度，[0, 360)），NaN 透传；起终点重合时为 0。
    """
    phi1 = np.radians(lat1)
    phi2 = np.radians(lat2)
    dlam = np.radians(lon2 - lon1)
    y = np.sin(dlam) * np.cos(phi2)
    x = np.cos(phi1) * np.sin(phi2) - np.sin(phi1) * np.cos(phi2) * np.cos(dlam)
    return np.mod(np.degrees(np.arctan2(y, x)), 360.0)


# ---------------------------------------------------------------------------
# 1) 距离与方位角工具函数
# ---------------------------------------------------------------------------


def haversine_km(
    lon1: object, lat1: object, lon2: object, lat2: object
) -> float | np.ndarray:
    """用 haversine 公式计算两点间的球面大圆距离（km）。

    参数:
        lon1, lat1, lon2, lat2: 起点、终点的经纬度（度），可为标量、列表或
            可广播数组。纬度必须落在 [-90, 90]；经度不限，差值直接参与公式
            （正弦平方自动处理跨 360°/跨日期变更线）。

    返回:
        球面距离（km）：全部输入为标量时返回 float，否则返回广播后的 ndarray；
        输入含 NaN 时对应位置为 NaN。

    异常:
        ValueError: 输入不可转换为数值，或纬度 |lat| > 90。

    示例:
        >>> round(haversine_km(0.0, 0.0, 1.0, 0.0), 3)
        111.195
    """
    lon1_a, lat1_a, lon2_a, lat2_a = _broadcast_lonlat(lon1, lat1, lon2, lat2)
    return _as_scalar_or_array(
        _haversine_km_core(lon1_a, lat1_a, lon2_a, lat2_a)
    )


def initial_bearing_deg(
    lon1: object, lat1: object, lon2: object, lat2: object
) -> float | np.ndarray:
    """计算从起点出发的初始方位角（度，范围 [0, 360)）。

    0° 为正北、90° 为正东、180° 为正南、270° 为正西；起终点重合时按
    ``atan2(0, 0) = 0`` 返回 0°。

    参数:
        lon1, lat1, lon2, lat2: 起点、终点的经纬度（度），可为标量、列表或
            可广播数组。纬度必须落在 [-90, 90]。

    返回:
        初始方位角（度，[0, 360)）：全部输入为标量时返回 float，否则返回
        广播后的 ndarray；输入含 NaN 时对应位置为 NaN。

    异常:
        ValueError: 输入不可转换为数值，或纬度 |lat| > 90。
    """
    lon1_a, lat1_a, lon2_a, lat2_a = _broadcast_lonlat(lon1, lat1, lon2, lat2)
    return _as_scalar_or_array(
        _initial_bearing_deg_core(lon1_a, lat1_a, lon2_a, lat2_a)
    )


# ---------------------------------------------------------------------------
# 2) 大圆航线节点
# ---------------------------------------------------------------------------


def great_circle_nodes(
    lon1: object,
    lat1: object,
    lon2: object,
    lat2: object,
    n: object = DEFAULT_NODES,
) -> dict:
    """生成起终点之间大圆弧上的 n 个等分节点（含起点与终点）。

    实现为球面线性插值（slerp）：把经纬度转成单位球直角坐标 A、B，令
    ``θ = arccos(A·B)``、``f ∈ {0, 1/(n-1), ..., 1}``，则

    ``v = (sin((1-f)θ)·A + sin(fθ)·B) / sin θ``

    再把 v 转回经纬度。起终点重合（θ 极小）时 sin θ → 0，改为经纬度线性
    插值；近对跖点（θ → π）时 sin θ 同样趋近 0，改用起点切向参数化
    ``v = cos(fθ)·A + sin(fθ)·u``（u 为起点处的单位切向）避免除零/失稳。

    参数:
        lon1, lat1: 起点经度、纬度（度）。纬度必须落在 [-90, 90]，否则抛
            ValueError；经度不限，输出时归一化。
        lon2, lat2: 终点经度、纬度（度），约束同起点。
        n: 节点总数（含起终点），必须为 ≥ 2 的整数，默认 100。

    特殊情形:
        * 起点与终点重合（θ 极小）：返回 n 个相同坐标，总距离 0，不报错；
        * 起点与终点近似对跖（θ≈π）：任取一条经过两点的大圆，避免除零；
        * ``bearing_deg`` 为各段初始方位角，范围 [0, 360)，0° 正北、90° 正东。

    返回:
        字典，键为：

        * ``lon``：ndarray (n,)，节点经度（度，已归一化到 [-180, 180)）；
        * ``lat``：ndarray (n,)，节点纬度（度，[-90, 90]）；
        * ``dist_km``：ndarray (n,)，从起点累计的球面距离（km，首元素 0）；
        * ``total_km``：float，航线总里程（km，= dist_km[-1]）；
        * ``bearing_deg``：ndarray (n-1,)，各航段的初始方位角（度，[0, 360)）。

    异常:
        ValueError: 纬度 |lat| > 90；n 不是 ≥ 2 的整数；经纬度不可转换为数值。
    """
    lon1_f = _scalar_float(lon1, "lon1")
    lat1_f = _scalar_float(lat1, "lat1")
    lon2_f = _scalar_float(lon2, "lon2")
    lat2_f = _scalar_float(lat2, "lat2")
    _validate_lat_values(np.asarray(lat1_f), "lat1")
    _validate_lat_values(np.asarray(lat2_f), "lat2")
    count = _validate_node_count(n)

    # 单位球直角坐标（z 轴指向北极）
    lam1 = np.radians(lon1_f)
    phi1 = np.radians(lat1_f)
    lam2 = np.radians(lon2_f)
    phi2 = np.radians(lat2_f)
    vec_a = np.array(
        [np.cos(phi1) * np.cos(lam1), np.cos(phi1) * np.sin(lam1), np.sin(phi1)],
        dtype=float,
    )
    vec_b = np.array(
        [np.cos(phi2) * np.cos(lam2), np.cos(phi2) * np.sin(lam2), np.sin(phi2)],
        dtype=float,
    )

    dot = float(np.clip(np.dot(vec_a, vec_b), -1.0, 1.0))
    theta = float(np.arccos(dot))
    frac = np.linspace(0.0, 1.0, count)

    if theta < _SLERP_EPS_RAD:
        # 起终点重合（或极近）：线性插值经纬度；经度差取最短方向 [-180, 180)
        # 先各自归一化再求差，避免 (x+180)%360-180 的抵消误差伤害极短距离精度
        lon1_norm = _normalize_lon_scalar(lon1_f)
        lon2_norm = _normalize_lon_scalar(lon2_f)
        dlon = lon2_norm - lon1_norm
        if dlon >= 180.0:
            dlon -= _LON_PERIOD_DEG
        elif dlon < -180.0:
            dlon += _LON_PERIOD_DEG
        lon_deg = _wrap_lon_array(lon1_norm + frac * dlon)
        lat_deg = lat1_f + frac * (lat2_f - lat1_f)
    else:
        if np.pi - theta < _ANTIPODAL_EPS_RAD:
            # 近对跖点：大圆不唯一，取起点处任意单位切向参数化，避免 sinθ≈0
            if abs(vec_a[0]) < 0.9:
                axis = np.array([1.0, 0.0, 0.0], dtype=float)
            else:
                axis = np.array([0.0, 1.0, 0.0], dtype=float)
            tangent = axis - np.dot(axis, vec_a) * vec_a
            tangent = tangent / np.linalg.norm(tangent)
            points = (
                np.cos(frac * theta)[:, None] * vec_a[None, :]
                + np.sin(frac * theta)[:, None] * tangent[None, :]
            )
        else:
            # 常规球面线性插值（slerp）
            points = (
                np.sin((1.0 - frac) * theta)[:, None] * vec_a[None, :]
                + np.sin(frac * theta)[:, None] * vec_b[None, :]
            ) / np.sin(theta)
        # 数值归一化，避免浮点误差让 z 略超出 [-1, 1]
        norm = np.linalg.norm(points, axis=1)
        points = points / norm[:, None]
        lon_deg = _wrap_lon_array(np.degrees(np.arctan2(points[:, 1], points[:, 0])))
        lat_deg = np.degrees(np.arcsin(np.clip(points[:, 2], -1.0, 1.0)))

    lon_deg = np.asarray(lon_deg, dtype=float).copy()
    lat_deg = np.asarray(lat_deg, dtype=float).copy()
    # 把首尾节点钉在精确的输入坐标上，避免往返转换的末位误差
    lon_deg[0] = _normalize_lon_scalar(lon1_f)
    lat_deg[0] = lat1_f
    lon_deg[-1] = _normalize_lon_scalar(lon2_f)
    lat_deg[-1] = lat2_f

    # 段距离用 haversine 公式逐段计算后累加
    segment_km = _haversine_km_core(lon_deg[:-1], lat_deg[:-1], lon_deg[1:], lat_deg[1:])
    dist_km = np.concatenate((np.zeros(1, dtype=float), np.cumsum(segment_km)))
    bearing_deg = _initial_bearing_deg_core(
        lon_deg[:-1], lat_deg[:-1], lon_deg[1:], lat_deg[1:]
    )

    return {
        "lon": lon_deg,
        "lat": lat_deg,
        "dist_km": dist_km,
        "total_km": float(dist_km[-1]),
        "bearing_deg": np.asarray(bearing_deg, dtype=float),
    }


# ---------------------------------------------------------------------------
# 3) 规则经纬网格采样
# ---------------------------------------------------------------------------


def _ensure_monotonic_axis(coord: np.ndarray, name: str) -> None:
    """校验一维坐标轴严格单调（递增或递减均可）。

    参数:
        coord: 一维坐标数组。
        name: 参数名，仅用于错误信息。

    异常:
        ValueError: 坐标不严格单调（存在重复值或乱序）。
    """
    if coord.size < 2:
        return
    diff = np.diff(coord)
    if bool(np.all(diff > 0.0)) or bool(np.all(diff < 0.0)):
        return
    raise ValueError(
        "{0} 必须严格单调递增或单调递减（不允许重复或乱序）".format(name)
    )


def _locate_axis(
    coord: np.ndarray, query: np.ndarray
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """在单调递增的一维坐标轴上定位查询点。

    参数:
        coord: 严格递增的一维坐标数组，长度 m ≥ 1。
        query: 一维查询数组（已做范围钳制前的原始值）。

    返回:
        ``(i0, i1, t, nearest)`` 四个与 query 同形状的数组：

        * ``i0``、``i1``：左右两侧网格下标（m=1 时均为 0）；
        * ``t``：线性插值权重，query 在 coord[i0] 处为 0、coord[i1] 处为 1；
        * ``nearest``：最近邻网格下标。
    """
    size = coord.size
    if size == 1:
        zeros_idx = np.zeros(query.shape, dtype=np.intp)
        zeros_t = np.zeros(query.shape, dtype=float)
        return zeros_idx, zeros_idx, zeros_t, zeros_idx

    # 超出网格范围时钳制到边界（clamp），保证返回有效值而不抛错
    clipped = np.clip(query, coord[0], coord[-1])
    right = np.searchsorted(coord, clipped, side="right") - 1
    i0 = np.clip(right, 0, size - 2).astype(np.intp)
    i1 = i0 + 1
    t = (clipped - coord[i0]) / (coord[i1] - coord[i0])

    right_near = np.clip(np.searchsorted(coord, clipped, side="left"), 0, size - 1)
    left_near = np.clip(right_near - 1, 0, size - 1).astype(np.intp)
    take_left = np.abs(clipped - coord[left_near]) <= np.abs(clipped - coord[right_near])
    nearest = np.where(take_left, left_near, right_near).astype(np.intp)
    return i0, i1, t, nearest


def sample_grid(
    field: object,
    lons: object,
    lats: object,
    lon_q: object,
    lat_q: object,
    method: str = "bilinear",
) -> float | np.ndarray:
    """在规则经纬网格上对二维场做双线性 / 最近邻采样。

    参数:
        field: 形状为 ``(len(lats), len(lons))`` 的二维数组（第 0 维纬度、
            第 1 维经度），可含 NaN。
        lons: 经度坐标一维数组（度），单调递增或递减均可（内部统一转为递增）；
            允许跨越 360°/0° 的取法，但必须严格单调。
        lats: 纬度坐标一维数组（度），单调递增或递减均可。
        lon_q, lat_q: 查询点经纬度（度），标量或可广播数组。
        method: ``"bilinear"``（默认，双线性插值）或 ``"nearest"``（最近邻）。

    采样细节:
        * 经度查询先用模运算换算成一个 360° 等价值，并取其中离网格经度窗口
          ``[lon_min, lon_max]`` 最近的那个（记 ``q' = lon_min + ((q - lon_min)
          mod 360)``，再在 ``q'`` 与 ``q' - 360`` 中择优），最后钳制到网格边界；
          因此网格从 0° 开始时 361° ≡ 1°，而 -5° 对 [0°, 4°] 网格会按最近方向
          钳制到西边界 0°（不会绕到东边界）；跨 360° 的网格也能正确取点；
        * 查询点超出网格范围时钳制到边界（clamp），返回边界处有效值，
          不抛错、不发出警告；
        * 双线性插值所用 4 个角点中任一为 NaN 时，结果置 NaN（不管该角点
          权重是否为 0）；``"nearest"`` 模式按最近网格点的原值返回（可能为 NaN）；
        * 查询经纬度为 NaN 时结果透传 NaN。

    返回:
        采样值：标量输入返回 float，数组输入返回同广播形状的 ndarray。

    异常:
        ValueError: ``field`` 不是二维 / 形状与坐标长度不匹配；``lons`` 或
            ``lats`` 不是一维、为空、含 NaN 或非严格单调；``method`` 不是
            ``"bilinear"`` 或 ``"nearest"``。
    """
    if not isinstance(method, str):
        raise ValueError(
            "采样方式 method 必须为字符串 'bilinear' 或 'nearest'，收到 {0!r}".format(
                method
            )
        )
    method_key = method.strip().lower()
    if method_key not in ("bilinear", "nearest"):
        raise ValueError(
            "采样方式 method 仅支持 'bilinear' 或 'nearest'，收到 {0!r}".format(method)
        )

    try:
        field_arr = np.asarray(field, dtype=float)
    except (TypeError, ValueError) as exc:
        raise ValueError("field 必须为可转换为浮点数的二维数组") from exc
    if field_arr.ndim != 2:
        raise ValueError(
            "field 必须为二维数组（第 0 维纬度、第 1 维经度），收到 {0} 维".format(
                field_arr.ndim
            )
        )
    try:
        lons_arr = np.asarray(lons, dtype=float)
        lats_arr = np.asarray(lats, dtype=float)
    except (TypeError, ValueError) as exc:
        raise ValueError("lons / lats 必须为可转换为浮点数的一维坐标数组") from exc
    if lons_arr.ndim != 1 or lats_arr.ndim != 1:
        raise ValueError(
            "lons / lats 必须为一维坐标数组，收到形状 {0} 与 {1}".format(
                lons_arr.shape, lats_arr.shape
            )
        )
    if lons_arr.size == 0 or lats_arr.size == 0:
        raise ValueError("网格坐标 lons / lats 不能为空")
    if field_arr.shape != (lats_arr.size, lons_arr.size):
        raise ValueError(
            "field 形状 {0} 与 (len(lats), len(lons)) = ({1}, {2}) 不匹配".format(
                field_arr.shape, lats_arr.size, lons_arr.size
            )
        )
    if bool(np.isnan(lons_arr).any()) or bool(np.isnan(lats_arr).any()):
        raise ValueError("网格坐标 lons / lats 含 NaN，无法定位网格")
    _ensure_monotonic_axis(lons_arr, "lons")
    _ensure_monotonic_axis(lats_arr, "lats")

    # 统一翻转为递增坐标（同时翻转场对应维度），后续定位逻辑只需处理递增
    if lons_arr.size >= 2 and lons_arr[0] > lons_arr[-1]:
        lons_arr = lons_arr[::-1].copy()
        field_arr = field_arr[:, ::-1]
    if lats_arr.size >= 2 and lats_arr[0] > lats_arr[-1]:
        lats_arr = lats_arr[::-1].copy()
        field_arr = field_arr[::-1, :]

    try:
        lon_q_arr = np.asarray(lon_q, dtype=float)
        lat_q_arr = np.asarray(lat_q, dtype=float)
    except (TypeError, ValueError) as exc:
        raise ValueError("查询点 lon_q / lat_q 必须为可转换为浮点数的数值") from exc
    lon_q_arr, lat_q_arr = np.broadcast_arrays(lon_q_arr, lat_q_arr)
    query_shape = lon_q_arr.shape
    scalar_input = lon_q_arr.ndim == 0

    lon_flat = np.ravel(lon_q_arr).astype(float, copy=True)
    lat_flat = np.ravel(lat_q_arr).astype(float, copy=True)

    # 经度归一化：先用模运算把查询点映射到 [lon_min, lon_min+360)，再在
    # 该值与它的 -360° 等价值中取“离网格经度窗口最近”的一个，最后钳制到边界。
    # 这样 361° ≡ 1°（网格从 0° 开始时）能正确取点，而 -5° 对 [0°, 4°] 网格
    # 会按最近方向钳制到西边界 0°，不会被错误地钳到东边界。
    lon_min = float(lons_arr[0])
    lon_max = float(lons_arr[-1])
    lon_high = lon_min + np.mod(lon_flat - lon_min, _LON_PERIOD_DEG)
    lon_low = lon_high - _LON_PERIOD_DEG
    dist_high = np.maximum(lon_high - lon_max, 0.0)
    dist_low = np.maximum(lon_min - lon_low, 0.0)
    lon_flat = np.where(dist_low < dist_high, lon_low, lon_high)

    nan_query = np.isnan(lon_flat) | np.isnan(lat_flat)
    lon_locate = np.where(nan_query, lons_arr[0], lon_flat)
    lat_locate = np.where(nan_query, lats_arr[0], lat_flat)

    i0, i1, tx, i_near = _locate_axis(lons_arr, lon_locate)
    j0, j1, ty, j_near = _locate_axis(lats_arr, lat_locate)

    if method_key == "bilinear":
        f00 = field_arr[j0, i0]
        f01 = field_arr[j0, i1]
        f10 = field_arr[j1, i0]
        f11 = field_arr[j1, i1]
        corner_nan = (
            np.isnan(f00) | np.isnan(f01) | np.isnan(f10) | np.isnan(f11)
        )
        # 可分离双线性：先沿经度插值两行，再沿纬度插值。
        # 这种 f0 + t*(f1-f0) 写法对常量场精确保持原值，可避免
        # 0.5 这类风险阈值因权重求和的末位误差被错分到下一级。
        top = f00 + tx * (f01 - f00)
        bottom = f10 + tx * (f11 - f10)
        value = top + ty * (bottom - top)
        value = np.where(corner_nan | nan_query, np.nan, value)
    else:
        value = field_arr[j_near, i_near]
        value = np.where(nan_query, np.nan, value)

    value = np.asarray(value, dtype=float).reshape(query_shape)
    if scalar_input:
        return float(value)
    return value


# ---------------------------------------------------------------------------
# 4) 航线风险剖面
# ---------------------------------------------------------------------------


def _merge_danger_runs(danger_mask: np.ndarray, dist_km: np.ndarray) -> list[dict]:
    """把布尔掩膜中连续的 True 合并成节点区间列表。

    参数:
        danger_mask: 形状 (n,) 的布尔数组，True 表示该节点风险等级 ≥ 2。
        dist_km: 形状 (n,) 的累计航程数组（km）。

    返回:
        区间列表，每个元素为 ``{"i0": int, "i1": int, "km": float}``，
        ``km = dist_km[i1] - dist_km[i0]``（该连续危险节点区间的累计航程）。
    """
    if danger_mask.size == 0:
        return []
    padded = np.concatenate(
        (
            np.zeros(1, dtype=np.int8),
            danger_mask.astype(np.int8),
            np.zeros(1, dtype=np.int8),
        )
    )
    changes = np.diff(padded)
    starts = np.flatnonzero(changes == 1)
    ends = np.flatnonzero(changes == -1) - 1
    segments = []
    for start, end in zip(starts, ends):
        i0 = int(start)
        i1 = int(end)
        segments.append(
            {"i0": i0, "i1": i1, "km": float(dist_km[i1] - dist_km[i0])}
        )
    return segments


def route_profile(
    lon1: object,
    lat1: object,
    lon2: object,
    lat2: object,
    speed: object,
    risk_field: object = None,
    lons: object = None,
    lats: object = None,
    ship: object = None,
    n: object = DEFAULT_NODES,
) -> dict:
    """生成航线风险剖面（界面③：画航线 + 下方风险曲线）。

    流程：先用 :func:`great_circle_nodes` 在大圆航线上等分 n 个节点；按航速
    把每段里程换算为航时；若提供风险场，则用 :func:`sample_grid` 双线性采样
    每个节点的风险值，按 :data:`RISK_LEVEL_THRESHOLDS` 分级并统计危险航段。

    参数:
        lon1, lat1, lon2, lat2: 起点、终点经纬度（度），标量。
        speed: 航速（节，kn），必须为正的有限数值。
        risk_field: 可选，二维风险场（0—1），形状须为
            ``(len(lats), len(lons))``。为 ``None`` 时 ``risk`` 全为 NaN，
            仅返回几何剖面。
        lons, lats: 风险场的经度、纬度坐标（一维，度，单调）。提供
            ``risk_field`` 时二者必须同时给出，否则抛 ValueError。
        ship: 预留的船舶对象（默认 None），当前不参与计算，仅作接口占位
            （界面层传入船舶信息时不会报错）。
        n: 航线离散节点数（含起终点），须为 ≥ 2 的整数，默认 100。

    返回:
        字典，键为：

        * ``lon`` / ``lat``：ndarray (n,)，节点经纬度（度，经度 [-180, 180)）；
        * ``dist_km``：ndarray (n,)，累计航程（km，首元素 0）；
        * ``time_h``：ndarray (n,)，累计航时（h，首元素 0），
          ``time_h = dist_km / (speed * 1.852)``；
        * ``risk``：ndarray (n,)，节点风险值（0—1；无风险场时全 NaN）；
        * ``level``：ndarray (n,)，风险等级 0—3，NaN 对应 -1；
        * ``summary``：dict，见下；
        * ``note``：str，说明性文字（无风险场时注明“仅返回几何剖面”）；
        * ``total_km``：float，航线总里程（km）；
        * ``bearing_deg``：ndarray (n-1,)，各航段初始方位角（度，[0, 360)）。

        ``summary`` 的键：

        * ``total_km``：float，总里程（km）；
        * ``total_hours``：float，总航时（h）；
        * ``n_nodes``：int，节点数；
        * ``max_risk``：float 或 None，最大风险（无任何有效风险值时为 None）；
        * ``mean_risk``：float 或 None，平均风险（nanmean；全 NaN 时为 None）；
        * ``max_risk_index``：int，最大风险所在节点序号（全 NaN 时为 -1）；
        * ``max_risk_lon`` / ``max_risk_lat``：float 或 None，最大风险节点经纬度；
        * ``danger_nodes``：int，风险等级 ≥ 2 的节点数；
        * ``danger_km``：float，危险航段里程（km）。口径：某航段两端节点中
          至少一端等级 ≥ 2，该段即计入；
        * ``danger_hours``：float，危险航段航时（h），口径同 ``danger_km``；
        * ``danger_segments``：list[dict]，等级 ≥ 2 的连续节点合并成的区间，
          元素为 ``{"i0": int, "i1": int, "km": float}``，``km`` 为首末节点
          之间的累计航程（合计通常略小于 ``danger_km``，见模块说明）。

    异常:
        ValueError: 航速 ≤ 0 或非有限；经纬度非法（|lat| > 90）；n 非法；
            提供了 ``risk_field`` 却缺 ``lons`` / ``lats``；风险场网格非法。
    """
    speed_kn = _scalar_float(speed, "speed（航速，单位：节）")
    if not np.isfinite(speed_kn) or speed_kn <= 0.0:
        raise ValueError(
            "航速 speed 必须为正的有限数值（单位：节），收到 {0!r}".format(speed)
        )
    speed_kmh = speed_kn * _KMH_PER_KNOT

    nodes = great_circle_nodes(lon1, lat1, lon2, lat2, n=n)
    lon_nodes = nodes["lon"]
    lat_nodes = nodes["lat"]
    dist_km = nodes["dist_km"]
    total_km = nodes["total_km"]
    node_count = lon_nodes.size

    # 逐段耗时与累计航时：time_h = dist_km / speed_kmh
    segment_km = np.diff(dist_km)
    leg_h = segment_km / speed_kmh
    time_h = np.concatenate((np.zeros(1, dtype=float), np.cumsum(leg_h)))
    total_hours = float(time_h[-1])

    # 风险采样
    if risk_field is None:
        risk = np.full(node_count, np.nan, dtype=float)
        note = "未提供风险场，仅返回几何剖面。"
    else:
        if lons is None or lats is None:
            raise ValueError(
                "提供了 risk_field 但缺少 lons / lats 网格坐标，无法采样风险场"
            )
        sampled = sample_grid(
            risk_field, lons, lats, lon_nodes, lat_nodes, method="bilinear"
        )
        risk = np.asarray(sampled, dtype=float).reshape(node_count)
        note = "已基于风险场双线性插值逐节点采样风险值。"

    # 风险分级：R<0.25→0，0.25≤R<0.5→1，0.5≤R<0.75→2，R≥0.75→3，NaN→-1
    level = np.full(node_count, -1, dtype=np.int64)
    valid = ~np.isnan(risk)
    if bool(np.any(valid)):
        level[valid] = np.digitize(
            risk[valid], np.asarray(RISK_LEVEL_THRESHOLDS, dtype=float), right=False
        ).astype(np.int64)

    # 风险汇总
    if bool(np.any(valid)):
        valid_risk = risk[valid]
        max_risk = float(np.max(valid_risk))
        mean_risk = float(np.mean(valid_risk))
        max_risk_index = int(np.flatnonzero(valid)[int(np.argmax(valid_risk))])
        max_risk_lon = float(lon_nodes[max_risk_index])
        max_risk_lat = float(lat_nodes[max_risk_index])
    else:
        max_risk = None
        mean_risk = None
        max_risk_index = -1
        max_risk_lon = None
        max_risk_lat = None

    # 危险航段统计：段两端至少一端等级 ≥ 2 即计入
    danger_mask = level >= 2
    danger_segment_mask = danger_mask[:-1] | danger_mask[1:]
    danger_km = float(np.sum(segment_km[danger_segment_mask]))
    danger_hours = float(np.sum(leg_h[danger_segment_mask]))
    danger_segments = _merge_danger_runs(danger_mask, dist_km)

    summary = {
        "total_km": float(total_km),
        "total_hours": total_hours,
        "n_nodes": int(node_count),
        "max_risk": max_risk,
        "mean_risk": mean_risk,
        "max_risk_index": max_risk_index,
        "max_risk_lon": max_risk_lon,
        "max_risk_lat": max_risk_lat,
        "danger_nodes": int(np.sum(danger_mask)),
        "danger_km": danger_km,
        "danger_hours": danger_hours,
        "danger_segments": danger_segments,
    }

    return {
        "lon": lon_nodes,
        "lat": lat_nodes,
        "dist_km": dist_km,
        "time_h": time_h,
        "risk": risk,
        "level": level,
        "summary": summary,
        "note": note,
        "total_km": float(total_km),
        "bearing_deg": nodes["bearing_deg"],
    }


# ---------------------------------------------------------------------------
# 5) 中文摘要文本
# ---------------------------------------------------------------------------


def _format_lon_text(lon: float) -> str:
    """把经度格式化为带方向的文本，如 ``24.3°E``、``18.5°W``。"""
    if lon >= 0.0:
        return "{0:.1f}°E".format(lon)
    return "{0:.1f}°W".format(-lon)


def _format_lat_text(lat: float) -> str:
    """把纬度格式化为带方向的文本，如 ``35.1°S``、``12.0°N``。"""
    if lat >= 0.0:
        return "{0:.1f}°N".format(lat)
    return "{0:.1f}°S".format(-lat)


def _summary_float(summary: dict, key: str, default: float = 0.0) -> float:
    """从 summary 中读取浮点字段，缺失或 None 时返回默认值。"""
    value = summary.get(key, default)
    if value is None:
        return default
    return float(value)


def route_summary_text(profile: dict) -> str:
    """生成航线剖面的一句话中文摘要（供界面与报告引用）。

    参数:
        profile: :func:`route_profile` 返回的字典。

    返回:
        中文摘要字符串。示例::

            “航线全长 1111.9 km，预计航行 60.0 h；最大风险 0.90（节点 100，
            10.0°E, 0.0°N）；高风险以上航段合计 703.7 km / 38.0 h。”

        无风险场（或风险值全为 NaN）时返回形如
        “航线全长 1111.9 km，预计航行 60.0 h；未提供有效的逐节点风险值，
        仅返回几何剖面。”，并明确说明只返回几何剖面。

    异常:
        ValueError: ``profile`` 不是字典，或缺少 ``summary`` / ``total_km`` /
            ``total_hours`` 等必要字段。
    """
    if not isinstance(profile, dict):
        raise ValueError("profile 必须是 route_profile() 返回的字典")
    summary = profile.get("summary")
    if not isinstance(summary, dict):
        raise ValueError("profile 缺少有效的 summary 字典，请传入 route_profile() 的返回值")
    if "total_km" not in summary or "total_hours" not in summary:
        raise ValueError("summary 缺少 total_km / total_hours 字段，无法生成摘要")

    total_km = float(summary["total_km"])
    total_hours = float(summary["total_hours"])
    parts = ["航线全长 {0:.1f} km，预计航行 {1:.1f} h".format(total_km, total_hours)]

    max_risk = summary.get("max_risk")
    if max_risk is None:
        parts.append("未提供有效的逐节点风险值，仅返回几何剖面")
        return "；".join(parts) + "。"

    max_risk_value = float(max_risk)
    max_risk_index = int(summary.get("max_risk_index", -1))
    max_risk_lon = summary.get("max_risk_lon")
    max_risk_lat = summary.get("max_risk_lat")
    if max_risk_lon is None or max_risk_lat is None:
        location_text = "位置未知"
    else:
        location_text = "{0}, {1}".format(
            _format_lon_text(float(max_risk_lon)),
            _format_lat_text(float(max_risk_lat)),
        )
    danger_km = _summary_float(summary, "danger_km")
    danger_hours = _summary_float(summary, "danger_hours")

    parts.append(
        "最大风险 {0:.2f}（节点 {1}，{2}）".format(
            max_risk_value, max_risk_index, location_text
        )
    )
    parts.append(
        "高风险以上航段合计 {0:.1f} km / {1:.1f} h".format(danger_km, danger_hours)
    )
    return "；".join(parts) + "。"


__all__ = [
    "EARTH_RADIUS_KM",
    "DEFAULT_NODES",
    "KNOT_TO_MS",
    "RISK_LEVEL_THRESHOLDS",
    "haversine_km",
    "initial_bearing_deg",
    "great_circle_nodes",
    "sample_grid",
    "route_profile",
    "route_summary_text",
]
