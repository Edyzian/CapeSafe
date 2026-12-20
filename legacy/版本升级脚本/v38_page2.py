"""v3.8：② 页背景改用 add_field_image（PNG + 红区合并），消除大数组和 SVG 矩形。"""
from pathlib import Path
import ast

P = Path(r"D:\work\Gao\capesafe\ui\page_extreme.py")
t = P.read_text(encoding="utf-8")

# 1) 导入 add_field_image
t = t.replace("from ui.mapbase import coastline_trace, refine_field",
              "from ui.mapbase import add_field_image, coastline_trace, refine_field", 1)

# 2) 替换自绘背景段：从“# 背景场细化到”到 coastline_trace 调用
start = t.index("    # 背景场细化到 0.02° 绘图网格")
end_marker = "    figure.add_trace(coastline_trace())"
end = t.index(end_marker) + len(end_marker)
new_bg = '''    # 背景场：0.02° 网格 + PNG 渲染，红区直接画进 PNG（避免 3000+ 个 SVG 矩形）
    add_field_image(
        figure,
        lat,
        lon,
        values,
        colorscale="Viridis",
        colorbar_title="月均有效波高 (m)",
        hovertemplate="经度 %{x:.2f}°E<br>纬度 %{y:.2f}°<extra></extra>",
        step=8,
        overlay_mask=extremes.mask if extremes.mask.any() else None,
        overlay_color=EXTREME_COLOR,
        overlay_alpha=0.72,
    )
    # 海岸线描边（叠在像素背景上，勾出海岸轮廓）
    figure.add_trace(coastline_trace())'''
t = t[:start] + new_bg + t[end:]

# 3) 删除红区 overlay heatmap 段（保留事件编号点）
start2 = t.index("    if extremes.mask.any():")
end_marker2 = "        peak_customdata = np.column_stack("
end2 = t.index(end_marker2)
removed = t[start2:end2]
assert "overlay_customdata" in removed
t = t[:start2] + t[end2:]

P.write_text(t, encoding="utf-8", newline="\n")
ast.parse(t)
print("② 页已改用 add_field_image；删除红区 heatmap，行数:", len(t.splitlines()))
