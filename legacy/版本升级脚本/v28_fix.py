"""v2.8 修正：撤销 sizing；① 页改用 0.04° 细网格 Heatmap（不触发降采样）。"""
from pathlib import Path
import ast

# 1) 撤销 sizing
P = Path(r"D:\work\Gao\capesafe\ui\mapbase.py")
t = P.read_text(encoding="utf-8")
t = t.replace('            sizing="stretch",  # 强制拉伸到坐标范围，避免按像素尺寸摆放导致图区变窄\n', "")
assert 'sizing="stretch"' not in t

# 2) refine_field 加 step 参数
old_sig = '''def refine_field(
    lat: np.ndarray,
    lon: np.ndarray,
    values: np.ndarray,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """把 0.2° 网格场双线性插值到 0.02° 绘图网格，并用高分辨率掩膜遮掉陆地。

    这是**显示层细化**：数据仍是 0.2° 再分析产品，插值只让色块边缘贴合海岸线，
    不增加真实分辨率。掩膜文件缺失时返回原网格（行为与旧版一致）。
    """
    fine_lat, fine_lon, land = _load_land_mask()'''
new_sig = '''def refine_field(
    lat: np.ndarray,
    lon: np.ndarray,
    values: np.ndarray,
    step: int = 1,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """把 0.2° 网格场双线性插值到 0.02° 绘图网格，并用高分辨率掩膜遮掉陆地。

    这是**显示层细化**：数据仍是 0.2° 再分析产品，插值只让色块边缘贴合海岸线，
    不增加真实分辨率。掩膜文件缺失时返回原网格（行为与旧版一致）。

    ``step`` > 1 时对掩膜按步长抽样（如 step=2 得 0.04° 网格），
    供 Plotly Heatmap 使用——网格过大会触发 Plotly 的自动降采样。
    """
    fine_lat, fine_lon, land = _load_land_mask()
    if step > 1 and fine_lat.size:
        fine_lat = fine_lat[::step]
        fine_lon = fine_lon[::step]
        land = land[::step, ::step]'''
assert old_sig in t
t = t.replace(old_sig, new_sig, 1)
P.write_text(t, encoding="utf-8", newline="\n")
ast.parse(t)
print("mapbase: sizing 已撤销，refine_field 增加 step")

# 3) ① 页改用 Heatmap（0.04° 细网格）
P = Path(r"D:\work\Gao\capesafe\ui\page_map.py")
t = P.read_text(encoding="utf-8")
old = '''    add_field_image(
        figure,
        lat,
        lon,
        values,
        colorscale=info["colorscale"],
        colorbar_title=f"{info['label']} ({info['unit']})",
        vmin=0.0 if var == "mwd" else None,
        vmax=360.0 if var == "mwd" else None,
        hovertemplate="经度 %{x:.2f}°E<br>纬度 %{y:.2f}°<extra></extra>",
    )
    for trace in basemap_traces():
        figure.add_trace(trace)'''
new = '''    # 背景场细化到 0.04° 网格（0.2° 的 5 倍密度，且不触发 Plotly Heatmap 的自动降采样），
    # 再用高分辨率陆海掩膜遮掉陆地，使色块边缘贴合海岸线
    fine_lat, fine_lon, fine_values = refine_field(lat, lon, values, step=2)
    figure.add_trace(
        go.Heatmap(
            z=fine_values,
            x=fine_lon,
            y=fine_lat,
            colorscale=info["colorscale"],
            zmin=0.0 if var == "mwd" else None,
            zmax=360.0 if var == "mwd" else None,
            colorbar={
                "title": {"text": f"{info['label']} ({info['unit']})"},
                "thickness": 14,
            },
            hovertemplate="经度 %{x:.2f}°E<br>纬度 %{y:.2f}°<extra></extra>",
            connectgaps=False,
        )
    )
    for trace in basemap_traces():
        figure.add_trace(trace)'''
assert old in t, "page_map add_field_image 段未找到"
t = t.replace(old, new, 1)
# 导入 refine_field（去掉 add_field_image 若不再使用）
t = t.replace("from ui.mapbase import OCEAN_COLOR, add_field_image, basemap_traces, region_axes",
              "from ui.mapbase import OCEAN_COLOR, basemap_traces, refine_field, region_axes", 1)
P.write_text(t, encoding="utf-8", newline="\n")
ast.parse(t)
print("① 页已改用 0.04° Heatmap")
