"""v2.8：①③④ 三页统一用 add_field_image（Image + 0.02° 掩膜）。"""
from pathlib import Path
import ast

# ---------- ① page_map ----------
P = Path(r"D:\work\Gao\capesafe\ui\page_map.py")
t = P.read_text(encoding="utf-8")
old_map = '''    figure.add_trace(
        go.Heatmap(
            z=values,
            x=lon,
            y=lat,
            colorscale=info["colorscale"],
            zmin=0.0 if var == "mwd" else None,
            zmax=360.0 if var == "mwd" else None,
            colorbar={
                "title": {"text": f"{info['label']} ({info['unit']})"},
                "thickness": 14,
            },
            hovertemplate=hover,
            connectgaps=False,  # 缺测格点留空，露出底图
        )
    )'''
new_map = '''    add_field_image(
        figure,
        lat,
        lon,
        values,
        colorscale=info["colorscale"],
        colorbar_title=f"{info['label']} ({info['unit']})",
        vmin=0.0 if var == "mwd" else None,
        vmax=360.0 if var == "mwd" else None,
        hovertemplate=hover,
    )'''
assert old_map in t, "page_map Heatmap 段未找到"
t = t.replace(old_map, new_map, 1)
if "add_field_image" not in t.split("def ")[0]:
    t = t.replace("from ui.mapbase import OCEAN_COLOR, basemap_traces, region_axes",
                  "from ui.mapbase import OCEAN_COLOR, add_field_image, basemap_traces, region_axes", 1)
    if "add_field_image" not in t.split("def ")[0]:
        # 兼容不同导入写法
        import re
        t = re.sub(r"from ui\.mapbase import ([^\n]+)", lambda m: "from ui.mapbase import " + ", ".join(sorted(set(m.group(1).split(", ")) | {"add_field_image"})), t, count=1)
P.write_text(t, encoding="utf-8", newline="\n")
ast.parse(t)
print("① page_map 已改")

# ---------- ③ page_route ----------
P = Path(r"D:\work\Gao\capesafe\ui\page_route.py")
t = P.read_text(encoding="utf-8")
old_route = '''    figure = go.Figure()
    for trace in basemap_traces():
        figure.add_trace(trace)

    figure.add_trace(
        go.Heatmap(
            z=np.asarray(risk["values"], dtype=float),
            x=np.asarray(risk["lon"], dtype=float),
            y=np.asarray(risk["lat"], dtype=float),
            colorscale="RdYlGn_r",
            zmin=0.0,
            zmax=1.0,
            colorbar={"title": {"text": "风险指数 R"}, "thickness": 14},
            hovertemplate=(
                "经度 %{x:.2f}°E<br>纬度 %{y:.2f}°<br>风险指数 %{z:.3f}"
                "<extra></extra>"
            ),
            connectgaps=False,
        )
    )'''
new_route = '''    figure = go.Figure()
    # 先画风险场（0.02° 像素级），海岸线后画，避免被图块盖住
    add_field_image(
        figure,
        np.asarray(risk["lat"], dtype=float),
        np.asarray(risk["lon"], dtype=float),
        np.asarray(risk["values"], dtype=float),
        colorscale="RdYlGn_r",
        colorbar_title="风险指数 R",
        vmin=0.0,
        vmax=1.0,
        hovertemplate="经度 %{x:.2f}°E<br>纬度 %{y:.2f}°<extra></extra>",
    )
    for trace in basemap_traces():
        figure.add_trace(trace)'''
assert old_route in t, "page_route Heatmap 段未找到"
t = t.replace(old_route, new_route, 1)
import re
t = re.sub(r"from ui\.mapbase import ([^\n]+)", lambda m: "from ui.mapbase import " + ", ".join(sorted(set(m.group(1).split(", ")) | {"add_field_image"})), t, count=1)
P.write_text(t, encoding="utf-8", newline="\n")
ast.parse(t)
print("③ page_route 已改")

# ---------- ④ page_compare ----------
P = Path(r"D:\work\Gao\capesafe\ui\page_compare.py")
t = P.read_text(encoding="utf-8")
old_cmp = '''    figure = go.Figure()
    for trace in basemap_traces():
        figure.add_trace(trace)
    figure.add_trace(
        go.Heatmap(
            z=np.asarray(risk["values"], dtype=float),
            x=np.asarray(risk["lon"], dtype=float),
            y=np.asarray(risk["lat"], dtype=float),
            colorscale="RdYlGn_r",
            zmin=0.0,
            zmax=1.0,
            showscale=False,
            hovertemplate=(
                "经度 %{x:.2f}°E<br>纬度 %{y:.2f}°<br>风险 %{z:.3f}<extra></extra>"
            ),
            connectgaps=False,
        )
    )'''
new_cmp = '''    figure = go.Figure()
    add_field_image(
        figure,
        np.asarray(risk["lat"], dtype=float),
        np.asarray(risk["lon"], dtype=float),
        np.asarray(risk["values"], dtype=float),
        colorscale="RdYlGn_r",
        vmin=0.0,
        vmax=1.0,
        hovertemplate="经度 %{x:.2f}°E<br>纬度 %{y:.2f}°<extra></extra>",
    )
    # 色标单独由一张小图提供，这里隐藏 Image 自带的空色标
    if figure.data and figure.data[-1].type == "scatter":
        figure.data[-1].marker.showscale = False
    for trace in basemap_traces():
        figure.add_trace(trace)'''
assert old_cmp in t, "page_compare Heatmap 段未找到"
t = t.replace(old_cmp, new_cmp, 1)
t = re.sub(r"from ui\.mapbase import ([^\n]+)", lambda m: "from ui.mapbase import " + ", ".join(sorted(set(m.group(1).split(", ")) | {"add_field_image"})), t, count=1)
P.write_text(t, encoding="utf-8", newline="\n")
ast.parse(t)
print("④ page_compare 已改")
