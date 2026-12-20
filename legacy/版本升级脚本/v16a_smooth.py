"""v1.6-a：航线样条平滑 + 坐标范围标注。"""
from pathlib import Path
import ast

p = Path(r"D:\work\Gao\capesafe\ui\page_route.py")
text = p.read_text(encoding="utf-8")

SMOOTH = '''def _catmull_rom(values: np.ndarray, t: np.ndarray) -> np.ndarray:
    """一维 Catmull-Rom 样条插值（首尾自然延拓），用于把航线节点加密成平滑曲线。"""
    n = len(values)
    result = np.empty(len(t), dtype=float)
    for index, position in enumerate(t):
        k = min(max(int(np.floor(position)), 0), n - 2)
        local = position - k
        p0 = values[max(k - 1, 0)]
        p1 = values[k]
        p2 = values[min(k + 1, n - 1)]
        p3 = values[min(k + 2, n - 1)]
        result[index] = 0.5 * (
            2.0 * p1
            + (-p0 + p2) * local
            + (2.0 * p0 - 5.0 * p1 + 4.0 * p2 - p3) * local ** 2
            + (-p0 + 3.0 * p1 - 3.0 * p2 + p3) * local ** 3
        )
    return result


def _nearest_sample(lon: np.ndarray, lat: np.ndarray, grid_lon, grid_lat, values) -> np.ndarray:
    """按最近格点采样风险场；越界返回 NaN（不填零）。"""
    gx = np.asarray(grid_lon, dtype=float)
    gy = np.asarray(grid_lat, dtype=float)
    grid = np.asarray(values, dtype=float)
    lon = np.asarray(lon, dtype=float)
    lat = np.asarray(lat, dtype=float)
    ix = np.abs(gx[None, :] - lon[:, None]).argmin(axis=1)
    iy = np.abs(gy[None, :] - lat[:, None]).argmin(axis=1)
    sampled = grid[iy, ix].astype(float)
    # 超出研究区半格范围的点记为 NaN
    outside = (
        (lon < gx.min() - 0.1) | (lon > gx.max() + 0.1)
        | (lat < gy.min() - 0.1) | (lat > gy.max() + 0.1)
    )
    sampled[outside] = np.nan
    return sampled


def _smooth_profile(profile: dict, risk: dict, speed_kn: float, samples: int = 320) -> dict:
    """用 Catmull-Rom 样条把航线加密成平滑曲线，并重新计算里程/风险/等级。"""
    lon_path = np.asarray(profile["lon"], dtype=float)
    lat_path = np.asarray(profile["lat"], dtype=float)
    if lon_path.size < 3:
        return profile

    t = np.linspace(0.0, lon_path.size - 1.0, samples)
    smooth_lon = _catmull_rom(lon_path, t)
    smooth_lat = _catmull_rom(lat_path, t)

    radius = 6371.0088
    phi1 = np.radians(smooth_lat[:-1])
    phi2 = np.radians(smooth_lat[1:])
    dphi = phi2 - phi1
    dlam = np.radians(smooth_lon[1:] - smooth_lon[:-1])
    a = np.sin(dphi / 2.0) ** 2 + np.cos(phi1) * np.cos(phi2) * np.sin(dlam / 2.0) ** 2
    seg_km = 2.0 * radius * np.arcsin(np.sqrt(np.clip(a, 0.0, 1.0)))
    dist = np.concatenate([[0.0], np.cumsum(seg_km)])

    sampled = _nearest_sample(smooth_lon, smooth_lat, risk["lon"], risk["lat"], risk["values"])
    level = np.full(sampled.shape, -1, dtype=int)
    finite = np.isfinite(sampled)
    level[finite] = np.digitize(sampled[finite], (0.25, 0.5, 0.75))

    speed_kmh = float(speed_kn) * 1.852
    total_km = float(dist[-1])
    danger_mask = (level[1:] >= 2) | (level[:-1] >= 2)
    danger_km = float(np.diff(dist)[danger_mask].sum()) if dist.size > 1 else 0.0
    max_risk = float(sampled[finite].max()) if finite.any() else None

    summary = dict(profile["summary"])
    summary.update(
        {
            "total_km": total_km,
            "total_hours": total_km / speed_kmh if speed_kmh > 0 else 0.0,
            "max_risk": max_risk,
            "danger_km": danger_km,
            "danger_hours": danger_km / speed_kmh if speed_kmh > 0 else 0.0,
        }
    )

    smoothed = dict(profile)
    smoothed.update(
        {
            "lon": smooth_lon,
            "lat": smooth_lat,
            "dist_km": dist,
            "risk": sampled,
            "level": level,
            "time_h": dist / speed_kmh if speed_kmh > 0 else np.zeros_like(dist),
            "summary": summary,
            "text": (
                f"航线全长 {total_km:.1f} km，预计 {total_km / speed_kmh:.1f} h；"
                + (
                    f"沿程最大风险 {max_risk:.2f}，危险航段合计 {danger_km:.1f} km。"
                    if max_risk is not None
                    else "该航线不在有效海域内，无法给出沿程风险。"
                )
            ),
        }
    )
    return smoothed


'''

anchor = "def _controls(years: list[int]) -> dict:"
assert anchor in text
text = text.replace(anchor, SMOOTH + anchor, 1)

# _load_route：平滑后再返回
old = """    profile = _merge_profiles(profiles, speed_kn)
    risk = api.risk_map(year, month, ship=ship, stat=stat)
    return profile, risk"""
new = """    profile = _merge_profiles(profiles, speed_kn)
    risk = api.risk_map(year, month, ship=ship, stat=stat)
    profile = _smooth_profile(profile, risk, speed_kn)
    return profile, risk"""
assert old in text
text = text.replace(old, new, 1)

# 坐标范围说明（_controls 开头）
old2 = '''    with st.container(horizontal=True):
        preset = st.selectbox(
            "预设航线", list(PRESET_ROUTES), index=0, key="route_preset"
        )'''
new2 = '''    st.caption(
        "坐标范围：经度 14—26°E、纬度 -44—-28°（南纬填负值，如 34.5°S 填 -34.5）。"
    )
    with st.container(horizontal=True):
        preset = st.selectbox(
            "预设航线", list(PRESET_ROUTES), index=0, key="route_preset"
        )'''
assert old2 in text
text = text.replace(old2, new2, 1)

# number_input label 带范围
text = text.replace('"起点经度 (°E)"', '"起点经度 (°E，14—26)"')
text = text.replace('"起点纬度 (°)"', '"起点纬度 (°，-44—-28)"')
text = text.replace('"终点经度 (°E)"', '"终点经度 (°E，14—26)"')
text = text.replace('"终点纬度 (°)"', '"终点纬度 (°，-44—-28)"')

p.write_text(text, encoding="utf-8", newline="\n")
ast.parse(text)
print("平滑与范围标注已写入；行数:", len(text.splitlines()))
