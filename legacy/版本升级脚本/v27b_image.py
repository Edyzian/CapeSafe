"""v2.7b：背景场改用 go.Image 渲染（绕过 Plotly heatmap 降采样，像素级贴合海岸线）。"""
from pathlib import Path
import ast

p = Path(r"D:\work\Gao\capesafe\ui\page_extreme.py")
text = p.read_text(encoding="utf-8")

old = '''    # 背景场细化到 0.02° 绘图网格，并用高分辨率陆海掩膜贴合海岸线
    fine_lat, fine_lon, fine_values = refine_field(lat, lon, values)
    fine_customdata = np.full(fine_values.shape, float(event_count))[..., np.newaxis]

    figure = go.Figure()
    figure.add_trace(
        go.Heatmap(
            z=fine_values,
            x=fine_lon,
            y=fine_lat,
            colorscale="Viridis",
            colorbar={"title": {"text": "月均有效波高 (m)"}, "thickness": 14, "len": 0.9},
            customdata=fine_customdata,
            hovertemplate=(
                "经度 %{x:.2f}°E<br>"
                "纬度 %{y:.2f}°<br>"
                "月均有效波高 %{z:.2f} m<br>"
                "当前视图极端事件计数 %{customdata[0]:.0f} 个"
                "<extra></extra>"
            ),
            connectgaps=False,
            hoverongaps=False,
            zsmooth=False,
        )
    )'''

new = '''    # 背景场细化到 0.02° 绘图网格，并用高分辨率陆海掩膜贴合海岸线。
    # 用 go.Image 直接渲染 RGBA（陆地透明），避免 Plotly heatmap 的超大网格自动降采样。
    fine_lat, fine_lon, fine_values = refine_field(lat, lon, values)
    vmin = float(np.nanmin(values)) if np.isfinite(values).any() else 0.0
    vmax = float(np.nanmax(values)) if np.isfinite(values).any() else 1.0
    if not np.isfinite(vmin) or not np.isfinite(vmax) or vmax <= vmin:
        vmin, vmax = 0.0, max(vmax, 1.0)

    palette = np.array(
        [[int(part) for part in color[4:-1].split(",")] for color in VIRIDIS_COLORS],
        dtype=np.uint8,
    )
    normalized = np.clip((fine_values - vmin) / (vmax - vmin), 0.0, 1.0)
    color_index = np.nan_to_num(normalized * (len(palette) - 1)).astype(np.int16)
    rgba = np.zeros((*fine_values.shape, 4), dtype=np.uint8)
    rgba[..., :3] = palette[color_index]
    rgba[..., 3] = np.where(np.isnan(fine_values), 0, 255).astype(np.uint8)

    figure = go.Figure()
    figure.add_trace(
        go.Image(
            z=rgba,
            x=[float(fine_lon[0]), float(fine_lon[-1])],
            y=[float(fine_lat[0]), float(fine_lat[-1])],
            hovertemplate="经度 %{x:.2f}°E<br>纬度 %{y:.2f}°<extra></extra>",
            name="月均有效波高",
        )
    )
    # 用不可见散点提供 Viridis 色标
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

assert old in text, "未找到背景 Heatmap 段"
text = text.replace(old, new, 1)

# 加 VIRIDIS 色表常量（plotly 自带）
if "VIRIDIS_COLORS" not in text:
    text = text.replace(
        "from ui.mapbase import refine_field",
        "from plotly.colors import sequential as _plotly_sequential\n\nfrom ui.mapbase import refine_field",
        1,
    )
    text = text.replace(
        "from ui.mapbase import refine_field\n",
        "from ui.mapbase import refine_field\n\n#: Plotly 官方 Viridis 色表（256 级）\nVIRIDIS_COLORS = _plotly_sequential.Viridis\n",
        1,
    )

p.write_text(text, encoding="utf-8", newline="\n")
ast.parse(text)
print("背景已改 go.Image；行数:", len(text.splitlines()))
