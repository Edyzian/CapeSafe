"""v3.2：接入 Natural Earth 10m 岸线（图上描边 + 掩膜）。"""
from pathlib import Path
import ast

# ---------- 1) geo.py 加 10m 接口 ----------
P = Path(r"D:\work\Gao\capesafe\core\geo.py")
t = P.read_text(encoding="utf-8")

ADD = '''

#: Natural Earth 10m 岸线/陆地（研究区裁剪，JSON，约 1.5 MB）
_GEO_DIR = Path(__file__).resolve().parents[1] / "data" / "geo"
_JSON_10M = _GEO_DIR / "world_10m.json"


@lru_cache(maxsize=1)
def world_10m() -> dict | None:
    """读 10m 岸线与陆地环（缺失时返回 None）。"""
    try:
        return json.loads(_JSON_10M.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def world_coastlines_precise() -> tuple[tuple[tuple[float, float], ...], ...]:
    """优先 10m 海岸线（研究区裁剪），没有则回退 110m。"""
    data = world_10m()
    if data and data.get("coastline"):
        return tuple(
            tuple((float(point[0]), float(point[1])) for point in line)
            for line in data["coastline"]
        )
    return world_coastlines()


def world_land_rings_precise() -> tuple[tuple[tuple[float, float], ...], ...]:
    """优先 10m 陆地环，没有则回退 110m 国家环。"""
    data = world_10m()
    if data and data.get("land"):
        return tuple(
            tuple((float(point[0]), float(point[1])) for point in ring)
            for ring in data["land"]
        )
    return world_country_rings()
'''

if "world_coastlines_precise" not in t:
    t = t.rstrip() + "\n" + ADD
    # 确保 json/lru_cache 已导入
    if "import json" not in t:
        t = t.replace("from __future__ import annotations", "from __future__ import annotations\n\nimport json", 1)
    if "from functools import lru_cache" not in t:
        t = t.replace("import json", "import json\nfrom functools import lru_cache", 1)
    P.write_text(t, encoding="utf-8", newline="\n")
    ast.parse(t)
    print("geo.py 已加 10m 接口")
else:
    print("geo.py 已有 10m 接口")

# ---------- 2) mapbase：海岸线用 10m ----------
P = Path(r"D:\work\Gao\capesafe\ui\mapbase.py")
t = P.read_text(encoding="utf-8")

# coastline_trace 用 10m
t = t.replace('''    for line in world_coastlines():
        if not _in_base_bounds(line):
            continue''', '''    for line in world_coastlines_precise():
        if not _in_base_bounds(line):
            continue''', 1)

# basemap_traces 的海岸线部分也用 10m（陆地填充仍用 110m，避免 8 万点填充拖慢渲染）
t = t.replace('''    for line in world_coastlines():
        if not _in_base_bounds(line):
            continue
        for longitude, latitude in line:''', '''    for line in world_coastlines_precise():
        if not _in_base_bounds(line):
            continue
        for longitude, latitude in line:''', 1)

t = t.replace("from core.geo import world_coastlines, world_country_rings",
              "from core.geo import world_coastlines, world_coastlines_precise, world_country_rings")

P.write_text(t, encoding="utf-8", newline="\n")
ast.parse(t)
print("mapbase 已改用 10m 海岸线")
