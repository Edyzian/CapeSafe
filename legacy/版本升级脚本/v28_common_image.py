"""v2.8：四页统一像素级渲染（go.Image + 0.02° 掩膜）。"""
from pathlib import Path
import ast

MAP = Path(r"D:\work\Gao\capesafe\ui\mapbase.py")
text = MAP.read_text(encoding="utf-8")

FUNC = '''

def _parse_color(color: str) -> tuple[int, int, int]:
    """把 '#rrggbb' 或 'rgb(r,g,b)' 统一解析成 0—255 三元组。"""
    if color.startswith("#"):
        value = color[1:]
        return (int(value[0:2], 16), int(value[2:4], 16), int(value[4:6], 16))
    inner = color[color.index("(") + 1 : color.index(")")].split(",")
    return tuple(int(float(part)) for part in inner[:3])


def _palette(colorscale: str, levels: int = 256) -> np.ndarray:
    """把 Plotly 色表名解析成 (levels, 3) 的 uint8 调色板。"""
    from plotly.colors import get_colorscale

    stops = get_colorscale(colorscale)
    positions = np.array([stop[0] for stop in stops], dtype=float)
    colors = np.array([_parse_color(stop[1]) for stop in stops], dtype=float)
    target = np.linspace(0.0, 1.0, levels)
    return np.stack(
        [np.interp(target, positions, colors[:, channel]) for channel in range(3)],
        axis=1,
    ).astype(np.uint8)


def add_field_image(
    figure,
    lat,
    lon,
    values,
    colorscale: str = "Viridis",
    colorbar_title: str = "",
    vmin: float | None = None,
    vmax: float | None = None,
    hovertemplate: str | None = None,
) -> None:
    """把 0.2° 场细化到 0.02° 并用 go.Image 绘制（陆地白色），再补一个色标。

    这样色块边缘贴合海岸线（0.02°），且绕过 Plotly heatmap 对超大网格的自动降采样。
    数据本身仍是 0.2° 再分析产品，插值只作用于显示。
    """
    lat = np.asarray(lat, dtype=float)
    lon = np.asarray(lon, dtype=float)
    values = np.asarray(values, dtype=float)
    fine_lat, fine_lon, fine = refine_field(lat, lon, values)

    finite = np.isfinite(values)
    if vmin is None:
        vmin = float(np.nanmin(values)) if finite.any() else 0.0
    if vmax is None:
        vmax = float(np.nanmax(values)) if finite.any() else 1.0
    if not np.isfinite(vmin) or not np.isfinite(vmax) or vmax <= vmin:
        vmin, vmax = 0.0, max(float(vmax), 1.0)

    palette = _palette(colorscale)
    land = ~np.isfinite(fine)
    normalized = np.clip((fine - vmin) / (vmax - vmin), 0.0, 1.0)
    index = np.nan_to_num(normalized * (len(palette) - 1)).astype(np.int16)
    rgba = np.zeros((*fine.shape, 4), dtype=np.uint8)
    rgba[..., :3] = np.where(
        land[..., None],
        np.array([255, 255, 255], dtype=np.uint8),
        palette[index],
    )
    rgba[..., 3] = 255

    rows, cols = rgba.shape[0], rgba.shape[1]
    figure.add_trace(
        go.Image(
            z=rgba,
            x0=float(fine_lon[0]),
            dx=float(fine_lon[-1] - fine_lon[0]) / max(cols - 1, 1),
            y0=float(fine_lat[0]),
            dy=float(fine_lat[-1] - fine_lat[0]) / max(rows - 1, 1),
            hovertemplate=hovertemplate or "经度 %{x:.2f}°E<br>纬度 %{y:.2f}°<extra></extra>",
            name=colorbar_title or "场",
        )
    )
    figure.add_trace(
        go.Scatter(
            x=[None],
            y=[None],
            mode="markers",
            marker={
                "colorscale": colorscale,
                "cmin": vmin,
                "cmax": vmax,
                "colorbar": {"title": {"text": colorbar_title}, "thickness": 14, "len": 0.9},
            },
            showlegend=False,
            hoverinfo="skip",
        )
    )
'''

text = text.rstrip() + "\n" + FUNC
MAP.write_text(text, encoding="utf-8", newline="\n")
ast.parse(text)
print("mapbase.add_field_image 已加入；行数:", len(text.splitlines()))
