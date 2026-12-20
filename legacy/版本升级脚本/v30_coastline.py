"""v3.0：② 页补海岸线描边。"""
from pathlib import Path
import ast

# 1) mapbase 加 coastline_trace
P = Path(r"D:\work\Gao\capesafe\ui\mapbase.py")
t = P.read_text(encoding="utf-8")

FUNC = '''

def coastline_trace(width: float = 0.9, color: str = "#546e7a") -> go.Scatter:
    """只画海岸线（不填充陆地），叠在像素背景上勾出海岸轮廓。"""
    xs: list[float | None] = []
    ys: list[float | None] = []
    for line in world_coastlines():
        if not _in_base_bounds(line):
            continue
        for longitude, latitude in line:
            xs.append(longitude)
            ys.append(latitude)
        xs.append(None)
        ys.append(None)
    return go.Scatter(
        x=xs,
        y=ys,
        mode="lines",
        line={"color": color, "width": width},
        hoverinfo="skip",
        showlegend=False,
        name="海岸线",
    )
'''

if "def coastline_trace(" not in t:
    t = t.rstrip() + "\n" + FUNC
    P.write_text(t, encoding="utf-8", newline="\n")
    ast.parse(t)
    print("mapbase.coastline_trace 已加入")
else:
    print("coastline_trace 已存在")

# 2) ② 页：Image 之后加海岸线
P = Path(r"D:\work\Gao\capesafe\ui\page_extreme.py")
t = P.read_text(encoding="utf-8")

# 导入
t = t.replace(
    "from ui.mapbase import refine_field",
    "from ui.mapbase import coastline_trace, refine_field",
    1,
)

# 在色标散点后、红区 overlay 前插入海岸线
anchor = '''    # 用不可见散点提供 Viridis 色标
    figure.add_trace(
        go.Scatter(
            x=[None],
            y=[None],
            mode="markers",
            marker={
                "colorscale": "Viridis",
                "cmin": vmin,
                "cmax": vmax,
                "colorbar": {"title": {"text": "月均有效波高 (m)"}, "thickness": 14, "len": 0.9},
            },
            showlegend=False,
            hoverinfo="skip",
        )
    )'''
assert anchor in t, "未找到色标段"
t = t.replace(anchor, anchor + "\n    # 海岸线描边（叠在像素背景上，勾出海岸轮廓）\n    figure.add_trace(coastline_trace())", 1)

P.write_text(t, encoding="utf-8", newline="\n")
ast.parse(t)
print("② 页已加海岸线描边")
