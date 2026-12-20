"""v3.1：接入磁盘缓存（月平均场、风险场），加速页面切换。"""
from pathlib import Path
import ast

API = Path(r"D:\work\Gao\capesafe\core\api.py")
t = API.read_text(encoding="utf-8")

# ---------- 1) risk_map 开头查磁盘缓存 ----------
old_risk = '''    if stat not in RISK_STATS:
        raise ValueError(f"stat 只支持 {list(RISK_STATS)}，收到 {stat!r}")
    ship_type = get_ship(ship)
    key = ("risk_map", int(year), int(month), ship_type.key, stat)
    if key in _RISK_CACHE:
        return _RISK_CACHE[key]

    cube = _risk_cube(year, month, ship_type)'''
new_risk = '''    if stat not in RISK_STATS:
        raise ValueError(f"stat 只支持 {list(RISK_STATS)}，收到 {stat!r}")
    ship_type = get_ship(ship)
    key = ("risk_map", int(year), int(month), ship_type.key, stat)
    if key in _RISK_CACHE:
        return _RISK_CACHE[key]

    # 磁盘缓存（预计算，仅 mean）：命中则直接组装返回，省掉整月逐时次计算
    cached_values = cache_store.risk_map(int(year), int(month), ship_type.key, stat)
    if cached_values is not None:
        level = np.asarray(risk_level(cached_values), dtype=np.int32)
        ocean = cmems.ocean_mask()
        total = max(int(ocean.sum()), 1)
        stats = {
            "mean_risk": float(np.nanmean(cached_values[ocean])),
            "max_risk": float(np.nanmax(cached_values[ocean])),
            "level_area_frac": [
                float(np.sum(level[ocean] == level_value) / total) for level_value in range(4)
            ],
            "level_area_frac_pct": [
                round(float(np.sum(level[ocean] == level_value) / total * 100.0), 2)
                for level_value in range(4)
            ],
        }
        result = {
            "values": _clean(cached_values),
            "level": level,
            "level_names": list(RISK_LEVEL_NAMES),
            "hs_field": None,
            "steep_field": None,
            "wind_field": None,
            "stat": stat,
            "stat_label": RISK_STATS[stat],
            "ship": ship_type,
            "ships": [ship_type.key],
            "lat": cmems.grid()["lat"].copy(),
            "lon": cmems.grid()["lon"].copy(),
            "ocean": ocean.copy(),
            "stats": stats,
            "note": (
                "风险指数 R = w_hs·Hs′ + w_steep·s′ + w_wind·U′（B 组 v0.3 四参数版）；"
                "本场来自预计算缓存（口径与实时计算一致）；"
                "船型通过指标权重体现，脆弱度仅作参数展示"
            ),
        }
        _RISK_CACHE[key] = result
        return result

    cube = _risk_cube(year, month, ship_type)'''
assert old_risk in t, "risk_map 段未找到"
t = t.replace(old_risk, new_risk, 1)

# 导入 cache_store
if "from core import cache_store" not in t:
    t = t.replace("from core import cmems, ships", "from core import cache_store, cmems, ships", 1)
    if "cache_store" not in t.split("\n")[0:40][0]:
        pass

API.write_text(t, encoding="utf-8", newline="\n")
ast.parse(t)
print("api.risk_map 已接磁盘缓存")

# ---------- 2) cmems.monthly_mean 开头查缓存 ----------
P = Path(r"D:\work\Gao\capesafe\core\cmems.py")
t = P.read_text(encoding="utf-8")

old_mean = '''def monthly_mean(year: int, month: int, var: str = "swh") -> tuple[np.ndarray, dict[str, Any]]:
    """某年某月的月平均二维场 ``(field (lat, lon), meta)``。"""
    values, times = month_slice(year, month, var)'''
new_mean = '''def monthly_mean(year: int, month: int, var: str = "swh") -> tuple[np.ndarray, dict[str, Any]]:
    """某年某月的月平均二维场 ``(field (lat, lon), meta)``。

    优先读预计算缓存（``cache/monthly_fields.npz``），没有则现算。
    """
    import calendar

    from core import cache_store

    cached = cache_store.monthly_field(int(year), int(month), var)
    if cached is not None:
        info = VARIABLE_INFO[var]
        days = calendar.monthrange(int(year), int(month))[1]
        meta = {
            "year": int(year),
            "month": int(month),
            "var": var,
            "label": info["label"],
            "unit": info["unit"],
            "n_time": 4 * days,
            "time_start": f"{int(year):04d}-{int(month):02d}-01 00:00",
            "time_end": f"{int(year):04d}-{int(month):02d}-{days:02d} 18:00",
            "n_valid_cells": int(np.isfinite(cached).sum()),
            "note": "月平均仅用于地图，不得用于 P95/P99 计算（缓存）",
        }
        return np.asarray(cached, dtype=float), meta

    values, times = month_slice(year, month, var)'''
assert old_mean in t, "monthly_mean 段未找到"
t = t.replace(old_mean, new_mean, 1)
P.write_text(t, encoding="utf-8", newline="\n")
ast.parse(t)
print("cmems.monthly_mean 已接磁盘缓存")
