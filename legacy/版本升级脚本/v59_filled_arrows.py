"""v5.9：波向箭头改为实心填充箭头（主线 + 三角箭头头）。"""
from pathlib import Path
import ast

P = Path(r"D:\work\Gao\capesafe\ui\page_map.py")
t = P.read_text(encoding="utf-8")

start = t.find("def _wave_arrows(")
end = t.find("def _make_figure(")
assert start != -1 and end != -1

new_func = '''def _wave_arrows(
    lon: np.ndarray,
    lat: np.ndarray,
    mwd: np.ndarray,
    hs: np.ndarray | None = None,
    step: int = 5,
) -> list:
    """波向矢量场：实心三角箭头（主线 + 填充箭头头），颜色与长度按波高加权。"""
    import numpy as np
    from plotly.colors import get_colorscale

    if hs is not None and np.isfinite(hs).any():
        hs_values = np.asarray(hs, dtype=float)
        hs_min = float(np.nanmin(hs_values))
        hs_max = float(np.nanmax(hs_values))
        if hs_max <= hs_min:
            hs_max = hs_min + 1.0
    else:
        hs_values = None
        hs_min, hs_max = 0.0, 1.0

    scale = get_colorscale("Viridis")
    positions = np.array([stop[0] for stop in scale])
    channels = []
    for stop in scale:
        color = stop[1]
        if color.startswith("#"):
            channels.append([int(color[1:3], 16), int(color[3:5], 16), int(color[5:7], 16)])
        else:
            parts = color[color.index("(") + 1 : color.index(")")].split(",")
            channels.append([int(float(part)) for part in parts[:3]])
    channels = np.array(channels)

    def color_of(ratio: float) -> str:
        rgb = [int(round(float(np.interp(ratio, positions, channels[:, i])))) for i in range(3)]
        return f"rgb({rgb[0]},{rgb[1]},{rgb[2]})"

    # 每档收集：尾巴线（lines）+ 三角形（fill toself）
    buckets: dict[int, dict[str, list]] = {}
    lat_count, lon_count = mwd.shape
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
            angle = np.deg2rad((float(value) + 180.0) % 360.0)
            ux, uy = float(np.sin(angle)), float(np.cos(angle))
            length = 0.36 + 0.42 * ratio
            head_len = length * 0.30
            head_half = length * 0.15
            x0, y0 = float(lon[i]), float(lat[j])
            tip_x, tip_y = x0 + ux * length, y0 + uy * length
            base_x, base_y = tip_x - ux * head_len, tip_y - uy * head_len
            perp_x, perp_y = -uy, ux
            store = buckets.setdefault(level, {"tail_x": [], "tail_y": [], "tri_x": [], "tri_y": []})
            store["tail_x"].extend([x0, base_x, None])
            store["tail_y"].extend([y0, base_y, None])
            store["tri_x"].extend(
                [
                    tip_x,
                    base_x + perp_x * head_half,
                    base_x - perp_x * head_half,
                    tip_x,
                    None,
                ]
            )
            store["tri_y"].extend(
                [
                    tip_y,
                    base_y + perp_y * head_half,
                    base_y - perp_y * head_half,
                    tip_y,
                    None,
                ]
            )

    traces: list = []
    for level in sorted(buckets):
        store = buckets[level]
        color = color_of(level / 9.0)
        traces.append(
            go.Scatter(
                x=store["tail_x"],
                y=store["tail_y"],
                mode="lines",
                line={"color": color, "width": 1.6},
                hoverinfo="skip",
                showlegend=False,
            )
        )
        traces.append(
            go.Scatter(
                x=store["tri_x"],
                y=store["tri_y"],
                mode="none",
                fill="toself",
                fillcolor=color,
                line={"width": 0, "color": color},
                hoverinfo="skip",
                showlegend=False,
            )
        )
    if traces:
        traces[-1].name = "波向（箭头指向传播方向，颜色/长度≈波高）"
    return traces


'''
t = t[:start] + new_func + t[end:]
P.write_text(t, encoding="utf-8", newline="\n")
ast.parse(t)
print("实心填充箭头已实现")
