"""v5.5：经纬度刻度改 S/E；① 页波向改为矢量箭头场。"""
from pathlib import Path
import ast

# ---------- 1) 经纬度刻度改 S/E（所有地图统一） ----------
P = Path(r"D:\work\Gao\capesafe\ui\mapbase.py")
t = P.read_text(encoding="utf-8")

old = '''def region_axes() -> dict:
    """研究区视图的 xaxis/yaxis 配置。"""
    return {
        "xaxis": {
            "title": "经度 (°E)",
            "range": list(LON_RANGE),
            "dtick": TICK_STEP,
            "showgrid": True,
            "gridcolor": GRID_COLOR,
            "zeroline": False,
        },
        "yaxis": {
            "title": "纬度 (°)",
            "range": list(LAT_RANGE),
            "dtick": TICK_STEP,
            "showgrid": True,
            "gridcolor": GRID_COLOR,
            "zeroline": False,
            "constrain": "domain",
        },
    }'''
new = '''def region_axes() -> dict:
    """研究区视图的 xaxis/yaxis 配置（刻度用 14°E / 30°S 表示）。"""
    lon_ticks = [value for value in range(14, 27, 2)]
    lat_ticks = [value for value in range(-42, -27, 2)]
    return {
        "xaxis": {
            "title": "经度",
            "range": list(LON_RANGE),
            "tickvals": lon_ticks,
            "ticktext": [f"{value}°E" for value in lon_ticks],
            "showgrid": True,
            "gridcolor": GRID_COLOR,
            "zeroline": False,
        },
        "yaxis": {
            "title": "纬度",
            "range": list(LAT_RANGE),
            "tickvals": lat_ticks,
            "ticktext": [f"{abs(value)}°S" for value in lat_ticks],
            "showgrid": True,
            "gridcolor": GRID_COLOR,
            "zeroline": False,
            "constrain": "domain",
        },
    }'''
assert old in t
t = t.replace(old, new, 1)
P.write_text(t, encoding="utf-8", newline="\n")
ast.parse(t)
print("region_axes 已改 S/E 刻度")

# ---------- 2) ① 页波向改矢量箭头 ----------
P = Path(r"D:\work\Gao\capesafe\ui\page_map.py")
t = P.read_text(encoding="utf-8")

# 2a) 加箭头绘制函数（放在 _make_figure 之前）
arrow_func = '''def _wave_arrows(
    lon: np.ndarray,
    lat: np.ndarray,
    mwd: np.ndarray,
    step: int = 4,
    length: float = 0.55,
) -> go.Scatter:
    """把波向（来向）转成箭头场，箭头指向波浪传播方向。

    每个采样格点画一条主线 + 两条箭头头线，全部合并进一个 Scatter trace。
    """
    xs: list[float | None] = []
    ys: list[float | None] = []
    lat_count, lon_count = mwd.shape
    for j in range(0, lat_count, step):
        for i in range(0, lon_count, step):
            value = mwd[j, i]
            if not np.isfinite(value):
                continue
            # 来向 → 去向（传播方向），地理角（北=0，顺时针）→ 东/北分量
            angle = np.deg2rad((float(value) + 180.0) % 360.0)
            u = np.sin(angle)
            v = np.cos(angle)
            x0, y0 = float(lon[i]), float(lat[j])
            x1 = x0 + u * length
            y1 = y0 + v * length
            xs.extend([x0, x1, None])
            ys.extend([y0, y1, None])
            # 箭头头：从末端往回画两条短线
            for offset in (150.0, -150.0):
                head_angle = angle + np.deg2rad(offset)
                hx = x1 - np.sin(head_angle) * length * 0.30
                hy = y1 - np.cos(head_angle) * length * 0.30
                xs.extend([x1, hx, None])
                ys.extend([y1, hy, None])
    return go.Scatter(
        x=xs,
        y=ys,
        mode="lines",
        line={"color": "#0b3d63", "width": 1.5},
        hoverinfo="skip",
        showlegend=False,
    )


'''
if "_wave_arrows" not in t:
    anchor = "def _make_figure("
    t = t.replace(anchor, arrow_func + anchor, 1)

# 2b) mwd 分支：跳过热力图，改箭头场
old_block = '''    # 背景场：最近邻填充近岸缺测 → 插值到 0.01° → 用 0.005° 海岸线掩膜裁剪，
    # 再用 go.Image 像素渲染（陆地白色），色块一直铺到海岸线，不留空隙
    fixed_min, fixed_max = FIXED_RANGES.get(var, (None, None))
    add_field_image(
        figure,
        lat,
        lon,
        values,
        colorscale="Viridis",
        colorbar_title=f"{info['label']} ({info['unit']})",
        vmin=fixed_min,
        vmax=fixed_max,
        hovertemplate="经度 %{x:.2f}°E<br>纬度 %{y:.2f}°<extra></extra>",
        step=2,
    )
    # 与 ② 页一致：不做 110m 陆地填充（避免与 PNG 边界错位），只叠海岸线描边
    figure.add_trace(coastline_trace())'''
new_block = '''    if var == "mwd":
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

    # 背景场：最近邻填充近岸缺测 → 插值到 0.01° → 用 0.005° 海岸线掩膜裁剪，
    # 再用 go.Image 像素渲染（陆地白色），色块一直铺到海岸线，不留空隙
    fixed_min, fixed_max = FIXED_RANGES.get(var, (None, None))
    add_field_image(
        figure,
        lat,
        lon,
        values,
        colorscale="Viridis",
        colorbar_title=f"{info['label']} ({info['unit']})",
        vmin=fixed_min,
        vmax=fixed_max,
        hovertemplate="经度 %{x:.2f}°E<br>纬度 %{y:.2f}°<extra></extra>",
        step=2,
    )
    # 与 ② 页一致：不做 110m 陆地填充（避免与 PNG 边界错位），只叠海岸线描边
    figure.add_trace(coastline_trace())'''
assert old_block in t
t = t.replace(old_block, new_block, 1)
P.write_text(t, encoding="utf-8", newline="\n")
ast.parse(t)
print("① 页波向已改矢量箭头场")
