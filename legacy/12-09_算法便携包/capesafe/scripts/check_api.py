# -*- coding: utf-8 -*-
"""Streamlit 算法接口冒烟测试：逐个调用 core.api 的接口，打印形状与关键数字。

界面组（C 组）在接 Streamlit 之前先跑这个脚本，确认数据、阈值缓存和四个
算法接口都能用；答辩彩排前也建议跑一遍。

运行：
    python scripts/check_api.py
"""

from __future__ import annotations

import os
import sys

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from core import api  # noqa: E402

YEAR, MONTH = 2025, 7
SHIP = "container"


def show(title: str) -> None:
    print("\n" + "=" * 70)
    print(title)
    print("=" * 70)


def main() -> int:
    failures = 0

    show("0. 数据状态 / 元信息")
    status = api.data_status()
    print("数据可用:", status["data_available"], "| 数据路径:", status["data_root"])
    print("阈值缓存:", status["threshold_cache_available"], "|", status["threshold_cache"])
    if status["error"]:
        print("错误:", status["error"])
        return 1
    if not status["threshold_cache_available"]:
        print("缺少阈值缓存，请先运行：python scripts/precompute_real.py")
        return 1
    info = api.meta()
    print("区域:", info.get("region"))
    print("时间:", info.get("time"))
    print("阈值范围:", info.get("threshold_summary"))
    print("提示:", *info["caveats"], sep="\n  - ")

    show("1. 网格 / 可选月份 / 船型表")
    g = api.grid()
    print("网格:", g["shape"], "纬度", g["lat"][0], "→", g["lat"][-1], "| 经度", g["lon"][0], "→", g["lon"][-1])
    months = api.available_months()
    print("可选年月数:", len(months), "首尾:", months[0], months[-1])
    print("船型表:")
    for row in api.ship_table():
        print("  ", row)

    show(f"2. 界面① month_field({YEAR}, {MONTH})")
    field = api.month_field(YEAR, MONTH)
    values = field["values"]
    print("形状:", values.shape, "| 有效格点:", int(np.isfinite(values).sum()),
          "| 范围: %.2f—%.2f m" % (np.nanmin(values), np.nanmax(values)))
    print("meta:", field["meta"])

    show(f"3. 界面② threshold_fields() / month_extreme({YEAR}, {MONTH})")
    thr = api.threshold_fields()
    print("P95 阈值场: %.2f—%.2f m | P99: %.2f—%.2f m" % (
        np.nanmin(thr["thr95"]), np.nanmax(thr["thr95"]),
        np.nanmin(thr["thr99"]), np.nanmax(thr["thr99"])))
    for q in (95, 99):
        extreme = api.month_extreme(YEAR, MONTH, q=q)
        print(f"P{q}: 极端事件 {extreme['n_events']} 次 | 极端格点 {extreme['n_extreme_cells']} 个 "
              f"({extreme['extreme_frac']:.1%}) | 峰值时次 {extreme['peak_time']}")
        print("   超阈次数前 3 格点:", extreme["top_cells"][:3])

    show(f"4. 界面③ risk_map({YEAR}, {MONTH}, ship={SHIP})")
    for stat in api.RISK_STATS:
        risk = api.risk_map(YEAR, MONTH, ship=SHIP, stat=stat)
        stats = risk["stats"]
        print(f"stat={stat:5s} 面平均 {stats['mean_risk']:.3f} | 面最大 {stats['max_risk']:.3f} | "
              f"各级面积占比% {stats['level_area_frac_pct']}")

    show(f"5. 界面③ route_risk（好望角西侧 → 厄加勒斯下游）")
    for ship in ("container", "bulk", "tanker"):
        profile = api.route_risk(17.0, -35.0, 24.5, -38.5, speed_kn=None,
                                 year=YEAR, month=MONTH, ship=ship)
        print(f"  {profile['ship']['name_cn']}: {profile['text']}")

    show(f"6. 界面④ compare_ships({YEAR}, {MONTH})")
    comparison = api.compare_ships(YEAR, MONTH, 17.0, -35.0, 24.5, -38.5)
    for row in comparison["rows"]:
        print("  ", row)
    print("小结:", comparison["text"])

    show("7. 遭遇周期表")
    for row in api.encounter_table(YEAR, MONTH):
        print("  ", row)

    show("完成")
    if failures:
        print(f"失败 {failures} 项")
    else:
        print("全部接口调用成功 ✅")
    return 0 if failures == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
