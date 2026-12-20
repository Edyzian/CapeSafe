"""One numerical path for route cards, charts, overview and CSV."""
from __future__ import annotations

import numpy as np

from core import api, voyage, route

MODES = {"great_circle": "分段大圆", "smooth": "平滑航线", "encounter": "遭遇修正"}
DEFAULT_MODE = "smooth"


def evaluate(lon1, lat1, lon2, lat2, waypoints, speed_kn, year, month, ship, stat,
             mode=DEFAULT_MODE):
    """Compute one voyage, keeping the gridded background independent of heading."""
    if mode not in MODES or not np.isfinite(speed_kn) or speed_kn <= 0:
        raise ValueError("请选择有效算法和正航速。")
    points = [(lon1, lat1), *waypoints, (lon2, lat2)]
    segments = []
    for start, end in zip(points, points[1:]):
        if tuple(start) == tuple(end):
            raise ValueError("存在连续重复的航路点，请删除重合的途径点。")
        segments.append(api.route_risk(*start, *end, speed_kn=speed_kn, year=year,
                                       month=month, ship=ship, stat=stat, n_nodes=100))
    field = api.risk_map(year, month, ship=ship, stat=stat)
    p = dict(voyage.merge_profiles(segments, speed_kn))
    if mode != "great_circle":
        # Identical 320-node Catmull-Rom and nearest-cell sampling to v6.8.
        p = voyage.smooth_profile(p, field, speed_kn, samples=320)
    enc = voyage._encounter_along_profile(p, voyage.month_environment(year, month), speed_kn)
    p.update(mode=mode, encounter=enc, risk_base=np.asarray(p["risk"], dtype=float))
    if mode == "encounter":
        p.update(risk=enc["risk"], level=enc["level"])
    # Rebuild every geometry-dependent summary, including a maximum at node zero.
    r = np.asarray(p["risk"], dtype=float)
    level = np.asarray(p["level"])
    dist = np.asarray(p["dist_km"])
    i = int(np.nanargmax(r)) if np.isfinite(r).any() else -1
    high = (level[1:] >= 2) | (level[:-1] >= 2)
    km = float(np.diff(dist)[high].sum())
    p["summary"] = dict(p["summary"], total_km=float(dist[-1]),
                        total_hours=float(dist[-1]) / (speed_kn * 1.852),
                        max_risk=float(r[i]) if i >= 0 else None, max_risk_index=i,
                        max_risk_lon=float(p["lon"][i]) if i >= 0 else None,
                        max_risk_lat=float(p["lat"][i]) if i >= 0 else None,
                        danger_km=km, danger_hours=km / (speed_kn * 1.852),
                        danger_segments=route._merge_danger_runs(level >= 2, dist))
    p["summary"].update(n_nodes=len(r), mean_risk=float(np.nanmean(r)) if i>=0 else None,
                        danger_nodes=int(np.sum(level >= 2)))
    p.update(total_km=float(dist[-1]), bearing_deg=enc["heading_deg"], year=year, month=month)
    p["time_h"] = dist / (speed_kn * 1.852)
    p["note"] = f"{MODES[mode]}，共 {len(r)} 个节点，风险缺测 {int((level < 0).sum())} 个"
    p["text"] = p["note"] + (f"，最大风险 {r[i]:.3f}" if i >= 0 else "，无有效风险")
    return p, field
