"""v3.8：红区合并进背景 PNG（消除 3111 个 SVG 矩形，② 页放大不再卡）。"""
from pathlib import Path
import ast

# ---------- 1) mapbase：add_field_image 支持红区叠加 ----------
P = Path(r"D:\work\Gao\capesafe\ui\mapbase.py")
t = P.read_text(encoding="utf-8")

# 加最近邻上采样工具
helper = '''

def _upsample_nearest(
    mask: np.ndarray,
    lat: np.ndarray,
    lon: np.ndarray,
    fine_lat: np.ndarray,
    fine_lon: np.ndarray,
) -> np.ndarray:
    """把粗网格布尔掩膜按最近邻放大到细网格（用于红区叠加）。"""
    lat = np.asarray(lat, dtype=float)
    lon = np.asarray(lon, dtype=float)
    order = np.argsort(lat)
    lat_sorted = lat[order]
    mask_sorted = np.asarray(mask, dtype=bool)[order]
    iy = np.clip(np.searchsorted(lat_sorted, fine_lat) - 1, 0, lat_sorted.size - 1)
    ix = np.clip(np.searchsorted(lon, fine_lon) - 1, 0, lon.size - 1)
    return mask_sorted[np.ix_(iy, ix)]

'''
anchor = "def _dilate("
assert anchor in t
t = t.replace(anchor, helper + anchor, 1)

# add_field_image 加 overlay 参数
t = t.replace('''    hovertemplate: str | None = None,
    step: int = 4,
) -> None:''', '''    hovertemplate: str | None = None,
    step: int = 4,
    overlay_mask=None,
    overlay_color: str = "#dc2626",
    overlay_alpha: float = 0.72,
) -> None:''', 1)

# 在 rgba 生成后、PNG 编码前叠加红区
old = '''    rgba = np.zeros((*fine.shape, 4), dtype=np.uint8)'''
new = '''    rgba = np.zeros((*fine.shape, 4), dtype=np.uint8)'''
assert old in t  # 保持锚点

old_after = '''    rgba[..., :3] = np.where(land[..., None], land_rgb, palette[index])
    rgba[..., 3] = 255'''
new_after = '''    rgba[..., :3] = np.where(land[..., None], land_rgb, palette[index])
    rgba[..., 3] = 255

    # 红区叠加直接画进 PNG：避免 Plotly 为每个格点生成 SVG 矩形（放大卡顿主因）
    if overlay_mask is not None:
        mask_fine = _upsample_nearest(overlay_mask, lat, lon, fine_lat, fine_lon)
        color_rgb = np.array(_parse_color(overlay_color), dtype=float)
        alpha = float(min(max(overlay_alpha, 0.0), 1.0))
        target = mask_fine & ~land
        if target.any():
            base = rgba[..., :3].astype(float)
            blended = base[target] * (1.0 - alpha) + color_rgb * alpha
            rgba[..., :3][target] = np.clip(blended, 0, 255).astype(np.uint8)'''
assert old_after in t
t = t.replace(old_after, new_after, 1)

P.write_text(t, encoding="utf-8", newline="\n")
ast.parse(t)
print("add_field_image 支持 overlay_mask（红区进 PNG）")

# ---------- 2) ② 页：红区不再单独画 heatmap ----------
P = Path(r"D:\work\Gao\capesafe\ui\page_extreme.py")
t = P.read_text(encoding="utf-8")

# add_field_image 传入红区掩膜
old_call = '''        hovertemplate="经度 %{x:.2f}°E<br>纬度 %{y:.2f}°<extra></extra>",
        step=8,
    )'''
new_call = '''        hovertemplate="经度 %{x:.2f}°E<br>纬度 %{y:.2f}°<extra></extra>",
        step=8,
        overlay_mask=extremes.mask,
    )'''
assert old_call in t
t = t.replace(old_call, new_call, 1)

# 删除红区 overlay heatmap 整段
start = t.index("    if extremes.mask.any():")
# 该段以 "        peak_customdata = np.column_stack(" 前的 overlay 结束
end_marker = "        peak_customdata = np.column_stack("
end = t.index(end_marker)
removed = t[start:end]
assert "overlay_customdata" in removed or "go.Heatmap" in removed
t = t[:start] + t[end:]
P.write_text(t, encoding="utf-8", newline="\n")
ast.parse(t)
print("② 页红区 heatmap 已删除（合并进 PNG）")
