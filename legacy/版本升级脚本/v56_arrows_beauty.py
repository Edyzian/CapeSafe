"""v5.6：波向矢量图美化（参考 Windy 风场：浅色背景 + 颜色按波高编码的箭头）。"""
from pathlib import Path
import ast

P = Path(r"D:\work\Gao\capesafe\ui\page_map.py")
t = P.read_text(encoding="utf-8")

# 1) _wave_arrows 重写：颜色按波高、长度按波高加权、箭头更精致
old_func_start = t.find("def _wave_arrows(")
old_func_end = t.find("def _make_figure(")
assert old_func_start != -1 and old_func_end != -1

new_func = '''def _wave_arrows(
    lon: np.ndarray,
    lat: np.ndarray,
    mwd: np.ndarray,
    hs: np.ndarray | None = None,
    step: int = 4,
) -> go.Scatter:
    """波向矢量场（参考 Windy 风场样式）：箭头指向传播方向，颜色与长度按波高加权。"""
    from plotly.colors import get_colorscale

    # 波高归一化（箭头颜色与长度都用它）
    if hs is not None and np.isfinite(hs).any():
        hs_values = np.asarray(hs, dtype=float)
        hs_min = float(np.nanmin(hs_values))
        hs_max = float(np.nanmax(hs_values))
        if hs_max <= hs_min:
            hs_max = hs_min + 1.0
    else:
        hs_values = None
        hs_min, hs_max = 0.0, 1.0

    # 色阶：Plotly Viridis → 256 级 RGB
    scale = get_colorscale("Viridis")
    positions = [stop[0] for stop in scale]
    colors = []
    for stop in scale:
        color = stop[1]
        if color.startswith("#"):
            colors.append((int(color[1:3], 16), int(color[3:5], 16), int(color[5:7], 16)))
        else:
            parts = color[color.index("(") + 1 : color.index(")")].split(",")
            colors.append(tuple(int(float(part)) for part in parts[:3]))
    import numpy as np

    scales = np.array(positions)
    channels = np.array(colors)

    def color_of(ratio: float) -> str:
        rgb = [int(round(float(np.interp(ratio, scales, channels[:, i])))) for i in range(3)]
        return f"rgb({rgb[0]},{rgb[1]},{rgb[2]})"

    lat_count, lon_count = mwd.shape
    # 按波高分档收集线段（每档一个 trace，颜色一致）
    buckets: dict[int, dict[str, list]] = {}
    for j in range(0, lat_count, step):
        for i in range(0, lon_count, step):
            value = mwd[j, i]
            if not np.isfinite(value):
                continue
            ratio = 0.5
            if hs_values is not None and np.isfinite(hs_values[j, i]):
                ratio = (float(hs_values[j, i]) - hs_min) / (hs_max - hs_min)
                ratio = min(max(ratio, 0.0), 1.0)
            level = int(round(ratio * 9))
            # 来向 → 传播方向，地理角 → 东西/南北分量
            angle = np.deg2rad((float(value) + 180.0) % 360.0)
            unit = np.sin(angle), np.cos(angle)
            length = 0.32 + 0.45 * ratio
            x0, y0 = float(lon[i]), float(lat[j])
            x1 = x0 + unit[0] * length
            y1 = y0 + unit[1] * length
            store = buckets.setdefault(level, {"x": [], "y": []})
            store["x"].extend([x0, x1, None])
            store["y"].extend([y0, y1, None])
            for offset in (155.0, -155.0):
                head_angle = angle + np.deg2rad(offset)
                hx = x1 - np.sin(head_angle) * length * 0.34
                hy = y1 - np.cos(head_angle) * length * 0.34
                store["x"].extend([x1, hx, None])
                store["y"].extend([y1, hy, None])

    traces: list[go.Scatter] = []
    for level in sorted(buckets):
        store = buckets[level]
        traces.append(
            go.Scatter(
                x=store["x"],
                y=store["y"],
                mode="lines",
                line={"color": color_of(level / 9.0), "width": 1.4},
                opacity=0.9,
                hoverinfo="skip",
                showlegend=False,
            )
        )
    # 合并成一个“图例载体”：用最后一个 trace 的 name 占位
    if traces:
        traces[-1].name = "波向（箭头指向传播方向，颜色/长度≈波高）"
    return traces


'''
t = t[:old_func_start] + new_func + t[old_func_end:]

# 2) mwd 分支：加浅色波高背景 + 箭头
old_block = '''    if var == "mwd":
        # 波向用矢量箭头场（不是热力图）：箭头指向波浪传播方向
        figure.add_trace(_wave_arrows(lon, lat, values))
        figure.add_trace(coastline_trace())
        figure.update_layout(
            title={"text": f"{year} 年 {month} 月平均波向（箭头指向传播方向）"},
            height=600,
            margin={"l": 64, "r": 10, "t": 56, "b": 56},
            plot_bgcolor="rgba(0,0,0,0)",
            showlegend=False,
            **region_axes(),
        )
        return figure
'''
new_block = '''    if var == "mwd":
        # 波向参考 Windy 风场：浅色波高背景 + 颜色按波高编码的箭头
        try:
            hs_lat, hs_lon, hs_field = cdata.load_field(year, month, var="swh")
        except (OSError, ValueError):
            hs_field = None
        if hs_field is not None:
            add_field_image(
                figure,
                hs_lat,
                hs_lon,
                hs_field,
                colorscale="Viridis",
                colorbar_title="有效波高 (m)",
                vmin=0.0,
                vmax=8.0,
                hovertemplate="经度 %{x:.2f}°E<br>纬度 %{y:.2f}°<extra></extra>",
                step=4,
            )
        for trace in _wave_arrows(lon, lat, values, hs=hs_field):
            figure.add_trace(trace)
        figure.add_trace(coastline_trace())
        figure.update_layout(
            title={"text": f"{year} 年 {month} 月平均波向（箭头指向传播方向，颜色/长度按有效波高）"},
            height=600,
            margin={"l": 64, "r": 10, "t": 56, "b": 56},
            plot_bgcolor="rgba(0,0,0,0)",
            showlegend=False,
            **region_axes(),
        )
        return figure
'''
assert old_block in t
t = t.replace(old_block, new_block, 1)

P.write_text(t, encoding="utf-8", newline="\n")
ast.parse(t)
print("波向矢量图已美化（浅色背景 + 颜色/长度按波高）")
