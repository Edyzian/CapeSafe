"""离线世界地图底图：解码项目自带的 Plotly 110m topojson。

data/geo/world_110m.json 取自 Plotly 的 geo 底图资源（Natural Earth 110m），
本模块把它解码成经纬度陆地环线，交给 plotly 的笛卡尔坐标系直接绘制。
这样不需要地图瓦片服务、不需要 cartopy，也不需要联网。

解码规则（topojson 规范）：arcs 是量化后的增量坐标，先按 transform 还原；
环线由若干 arc 拼接而成，负索引 ~i 表示第 i 条 arc 的反向。
"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

GEO_PATH = Path(__file__).resolve().parent.parent / "data" / "geo" / "world_110m.json"


def _decode_arcs(topology: dict) -> list[list[tuple[float, float]]]:
    """把量化增量坐标还原成经纬度点串（保留 3 位小数，约 100 m 精度）。"""
    scale = topology["transform"]["scale"]
    translate = topology["transform"]["translate"]
    arcs: list[list[tuple[float, float]]] = []
    for arc in topology["arcs"]:
        x = y = 0.0
        points: list[tuple[float, float]] = []
        for dx, dy in arc:
            x += dx
            y += dy
            points.append(
                (
                    round(x * scale[0] + translate[0], 3),
                    round(y * scale[1] + translate[1], 3),
                )
            )
        arcs.append(points)
    return arcs


def _stitch(arcs: list[list[tuple[float, float]]], indices: list[int]) -> list[tuple[float, float]]:
    """把一串 arc 拼成一条连续折线（或闭合环）。"""
    points: list[tuple[float, float]] = []
    for index in indices:
        arc = arcs[index] if index >= 0 else arcs[~index][::-1]
        points.extend(arc if not points else arc[1:])
    return points


@lru_cache(maxsize=1)
def world_country_rings() -> tuple[tuple[tuple[float, float], ...], ...]:
    """返回按国家拆分的陆地环线：每个环是 (lon, lat) 点的元组。

    用国家面而不是整体陆地面，可以避免"非洲+欧亚"这种跨 ±180° 经线的大环线
    在区域视图里画不出陆地。
    """
    topology = json.loads(GEO_PATH.read_text(encoding="utf-8"))
    arcs = _decode_arcs(topology)
    countries = topology["objects"]["countries"]["geometries"]

    rings: list[tuple[tuple[float, float], ...]] = []
    for geometry in countries:
        kind = geometry.get("type")
        if kind == "Polygon":
            polygons = [geometry["arcs"]]
        elif kind == "MultiPolygon":
            polygons = geometry["arcs"]
        else:
            continue
        for polygon in polygons:
            for ring in polygon:
                points = _stitch(arcs, ring)
                if len(points) >= 4:
                    rings.append(tuple(points))
    return tuple(rings)


@lru_cache(maxsize=1)
def world_coastlines() -> tuple[tuple[tuple[float, float], ...], ...]:
    """返回海岸线：每条是需要连续绘制的 (lon, lat) 折线。"""
    topology = json.loads(GEO_PATH.read_text(encoding="utf-8"))
    arcs = _decode_arcs(topology)
    coastlines = topology["objects"]["coastlines"]["geometries"][0]

    lines: list[tuple[tuple[float, float], ...]] = []
    for line in coastlines["arcs"]:
        points = _stitch(arcs, line)
        if len(points) >= 2:
            lines.append(tuple(points))
    return tuple(lines)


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
