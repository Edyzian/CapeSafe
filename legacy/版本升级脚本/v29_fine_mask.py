"""v2.9：0.005° 海岸线掩膜 + 数据最近邻填充，色块完全贴合海岸线。"""
from pathlib import Path
import ast

P = Path(r"D:\work\Gao\capesafe\ui\mapbase.py")
t = P.read_text(encoding="utf-8")

# 1) 掩膜优先读 0.005°，回退 0.02°
old_mask = '''#: 预计算的研究区 0.02° 陆海掩膜（由 Natural Earth 国家多边形判定，随包分发 5 KB）
LAND_MASK_FILE = Path(__file__).resolve().parents[1] / "data" / "geo" / "land_mask_0.02.npz"


@st.cache_data(show_spinner=False)
def _load_land_mask() -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """读取细网格经纬度与陆地掩膜（缺失时返回空数组，调用方回退到原网格）。"""
    try:
        data = np.load(LAND_MASK_FILE)
        return (
            np.asarray(data["lat"], dtype=float),
            np.asarray(data["lon"], dtype=float),
            np.asarray(data["land"], dtype=bool),
        )
    except (OSError, KeyError, ValueError):
        return np.array([]), np.array([]), np.array([], dtype=bool)'''
new_mask = '''#: 预计算的研究区陆海掩膜（Natural Earth 国家多边形判定，随包分发）：
#: 优先 0.005°（≈500 m，足够贴合任何显示像素），回退 0.02°
_GEO = Path(__file__).resolve().parents[1] / "data" / "geo"
LAND_MASK_FILES = (_GEO / "land_mask_0.005.npz", _GEO / "land_mask_0.02.npz")


@st.cache_data(show_spinner=False)
def _load_land_mask() -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """读取最细的陆海掩膜；全部缺失时返回空数组，调用方回退到原网格。"""
    for path in LAND_MASK_FILES:
        try:
            data = np.load(path)
            return (
                np.asarray(data["lat"], dtype=float),
                np.asarray(data["lon"], dtype=float),
                np.asarray(data["land"], dtype=bool),
            )
        except (OSError, KeyError, ValueError):
            continue
    return np.array([]), np.array([]), np.array([], dtype=bool)


def _fill_nearest(values: np.ndarray, max_iter: int = 40) -> np.ndarray:
    """用邻域均值迭代填充 NaN（近岸缺测格点用最近海点近似，只用于显示）。"""
    filled = np.asarray(values, dtype=float).copy()
    if not np.isnan(filled).any():
        return filled
    for _ in range(max_iter):
        nan_mask = np.isnan(filled)
        if not nan_mask.any():
            break
        padded = np.pad(filled, 1, mode="constant", constant_values=np.nan)
        neighbors = np.stack(
            [
                padded[0:-2, 1:-1],
                padded[2:, 1:-1],
                padded[1:-1, 0:-2],
                padded[1:-1, 2:],
                padded[0:-2, 0:-2],
                padded[0:-2, 2:],
                padded[2:, 0:-2],
                padded[2:, 2:],
            ]
        )
        with np.errstate(invalid="ignore"):
            neighbor_mean = np.nanmean(neighbors, axis=0)
        fillable = nan_mask & ~np.isnan(neighbor_mean)
        if not fillable.any():
            break
        filled[fillable] = neighbor_mean[fillable]
    return filled'''
assert old_mask in t
t = t.replace(old_mask, new_mask, 1)

# 2) refine_field：先填充再插值（参数 fill）
old_ref = '''    ``step`` > 1 时对掩膜按步长抽样（如 step=2 得 0.04° 网格），
    供 Plotly Heatmap 使用——网格过大会触发 Plotly 的自动降采样。
    """
    fine_lat, fine_lon, land = _load_land_mask()
    if step > 1 and fine_lat.size:
        fine_lat = fine_lat[::step]
        fine_lon = fine_lon[::step]
        land = land[::step, ::step]
    lat = np.asarray(lat, dtype=float)
    lon = np.asarray(lon, dtype=float)
    values = np.asarray(values, dtype=float)
    if fine_lat.size == 0 or values.ndim != 2:
        return lat, lon, values
    order = np.argsort(lat)
    lat_sorted = lat[order]
    values_sorted = values[order]'''
new_ref = '''    ``step`` > 1 时对掩膜按步长抽样（0.005° 掩膜 step=2 得 0.01°），
    供 Plotly Heatmap 使用——网格过大会触发 Plotly 的自动降采样。

    ``fill=True`` 时先用最近邻迭代填充数据的 NaN（近岸缺测），
    使色块能一直铺到海岸线，不留白色空隙（填充值仅用于显示）。
    """
    fine_lat, fine_lon, land = _load_land_mask()
    if step > 1 and fine_lat.size:
        fine_lat = fine_lat[::step]
        fine_lon = fine_lon[::step]
        land = land[::step, ::step]
    lat = np.asarray(lat, dtype=float)
    lon = np.asarray(lon, dtype=float)
    values = np.asarray(values, dtype=float)
    if fine_lat.size == 0 or values.ndim != 2:
        return lat, lon, values
    if fill:
        values = _fill_nearest(values)
    order = np.argsort(lat)
    lat_sorted = lat[order]
    values_sorted = values[order]'''
assert old_ref in t
t = t.replace(old_ref, new_ref, 1)

# 3) refine_field 签名加 fill
t = t.replace('''def refine_field(
    lat: np.ndarray,
    lon: np.ndarray,
    values: np.ndarray,
    step: int = 1,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:''', '''def refine_field(
    lat: np.ndarray,
    lon: np.ndarray,
    values: np.ndarray,
    step: int = 2,
    fill: bool = True,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:''', 1)

# 4) add_field_image 默认 step=2（0.01°）
t = t.replace('''    lat = np.asarray(lat, dtype=float)
    lon = np.asarray(lon, dtype=float)
    values = np.asarray(values, dtype=float)
    fine_lat, fine_lon, fine = refine_field(lat, lon, values)''', '''    lat = np.asarray(lat, dtype=float)
    lon = np.asarray(lon, dtype=float)
    values = np.asarray(values, dtype=float)
    fine_lat, fine_lon, fine = refine_field(lat, lon, values, step=2, fill=True)''', 1)

P.write_text(t, encoding="utf-8", newline="\n")
ast.parse(t)
print("mapbase 已更新（0.005° 掩膜 + NaN 填充 + step=2）")

# 5) ① 页改回 add_field_image（Image 像素渲染）
P = Path(r"D:\work\Gao\capesafe\ui\page_map.py")
t = P.read_text(encoding="utf-8")
old = '''    # 背景场细化到 0.04° 网格（0.2° 的 5 倍密度，且不触发 Plotly Heatmap 的自动降采样），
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
    )'''
new = '''    # 背景场：最近邻填充近岸缺测 → 插值到 0.01° → 用 0.005° 海岸线掩膜裁剪，
    # 再用 go.Image 像素渲染（陆地白色），色块一直铺到海岸线，不留空隙
    add_field_image(
        figure,
        lat,
        lon,
        values,
        colorscale=info["colorscale"],
        colorbar_title=f"{info['label']} ({info['unit']})",
        vmin=0.0 if var == "mwd" else None,
        vmax=360.0 if var == "mwd" else None,
        hovertemplate="经度 %{x:.2f}°E<br>纬度 %{y:.2f}°<extra></extra>",
    )'''
assert old in t
t = t.replace(old, new, 1)
t = t.replace("from ui.mapbase import OCEAN_COLOR, basemap_traces, refine_field, region_axes",
              "from ui.mapbase import OCEAN_COLOR, add_field_image, basemap_traces, region_axes", 1)
P.write_text(t, encoding="utf-8", newline="\n")
ast.parse(t)
print("① 页改回 add_field_image（0.01° 像素渲染）")
