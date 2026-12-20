"""v3.4：Image 改 PNG source 传输 + 显示网格 0.005°（配合 0.0025° 掩膜）。"""
from pathlib import Path
import ast

p = Path(r"D:\work\Gao\capesafe\ui\mapbase.py")
t = p.read_text(encoding="utf-8")

# 1) add_field_image 内部：step=2（0.005° 显示）+ PNG source
old = """    fine_lat, fine_lon, fine = refine_field(lat, lon, values, step=4, fill=True)"""
new = """    fine_lat, fine_lon, fine = refine_field(lat, lon, values, step=2, fill=True)"""
assert old in t
t = t.replace(old, new, 1)

old_img = """    rows, cols = rgba.shape[0], rgba.shape[1]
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
    )"""
new_img = """    rows, cols = rgba.shape[0], rgba.shape[1]
    # 用 PNG（base64）作 Image 的 source：比裸 RGBA 数组小两个数量级，
    # 使 0.005° 显示网格（约 480 万像素）也能快速传输和渲染
    import base64
    import io

    from PIL import Image as _PILImage

    buffer = io.BytesIO()
    _PILImage.fromarray(np.flipud(rgba), mode="RGBA").save(
        buffer, format="PNG", optimize=True
    )
    data_uri = "data:image/png;base64," + base64.b64encode(buffer.getvalue()).decode("ascii")
    figure.add_trace(
        go.Image(
            source=data_uri,
            x0=float(fine_lon[0]),
            dx=float(fine_lon[-1] - fine_lon[0]) / max(cols - 1, 1),
            y0=float(fine_lat[0]),
            dy=float(fine_lat[-1] - fine_lat[0]) / max(rows - 1, 1),
            hovertemplate=hovertemplate or "经度 %{x:.2f}°E<br>纬度 %{y:.2f}°<extra></extra>",
            name=colorbar_title or "场",
        )
    )"""
assert old_img in t, "Image 构建段未找到"
t = t.replace(old_img, new_img, 1)

p.write_text(t, encoding="utf-8", newline="\n")
ast.parse(t)
print("add_field_image 已改 PNG source + 0.005° 显示")
