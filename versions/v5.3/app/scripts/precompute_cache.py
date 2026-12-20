"""预计算月平均场与风险场缓存（一次性，可重复运行）。

输出：
- ``cache/monthly_fields.npz``：120 个月 × 3 变量（swh/mwp/mwd）的月平均场
- ``cache/risk_maps_mean.npz``：120 个月 × 3 船型（mean 统计）的风险场
"""
import sys
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, r"D:\work\Gao\capesafe")

from core import api

CACHE = Path(r"D:\work\Gao\capesafe\cache")
CACHE.mkdir(parents=True, exist_ok=True)

YEARS = range(2016, 2026)
MONTHS = range(1, 13)
VARIABLES = ("swh", "mwp", "mwd")
SHIPS = ("container", "bulk", "tanker")

t_start = time.time()

# ---------- 1) 月平均场 ----------
fields: dict[str, np.ndarray] = {}
count = 0
for year in YEARS:
    for month in MONTHS:
        for var in VARIABLES:
            try:
                result = api.month_field(year, month, var)
                values = np.asarray(result["values"], dtype="float32")
            except Exception as exc:  # noqa: BLE001
                print(f"  跳过 {year}-{month:02d} {var}: {exc}")
                continue
            fields[f"{year}{month:02d}_{var}"] = values
            count += 1
        if count % 36 == 0:
            print(f"  月场进度: {year}-{month:02d}（{count} 个）")
np.savez_compressed(CACHE / "monthly_fields.npz", **fields)
print(f"月平均场完成: {len(fields)} 个，耗时 {time.time() - t_start:.0f}s")

# ---------- 2) 风险场（mean） ----------
risks: dict[str, np.ndarray] = {}
t2 = time.time()
for year in YEARS:
    for month in MONTHS:
        for ship in SHIPS:
            try:
                result = api.risk_map(year, month, ship=ship, stat="mean")
                risks[f"{year}{month:02d}_{ship}"] = np.asarray(result["values"], dtype="float32")
            except Exception as exc:  # noqa: BLE001
                print(f"  跳过风险场 {year}-{month:02d} {ship}: {exc}")
                continue
        print(f"  风险场进度: {year}-{month:02d}（{len(risks)} 个，{time.time() - t2:.0f}s）")
np.savez_compressed(CACHE / "risk_maps_mean.npz", **risks)
print(f"风险场完成: {len(risks)} 个，总耗时 {time.time() - t_start:.0f}s")
for path in ("monthly_fields.npz", "risk_maps_mean.npz"):
    p = CACHE / path
    print(f"  {path}: {p.stat().st_size / 1024 / 1024:.1f} MB")
