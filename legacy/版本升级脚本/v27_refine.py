"""v2.7：高分辨率陆地掩膜——把 0.2° 场细化到 0.02° 并贴合海岸线。"""
from pathlib import Path
import ast

MAP = Path(r"D:\work\Gao\capesafe\ui\mapbase.py")
text = MAP.read_text(encoding="utf-8")

REFINE = '''

#: 预计算的研究区 0.02° 陆海掩膜（由 Natural Earth 国家多边形判定，随包分发 5 KB）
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
        return np.array([]), np.array([]), np.array([], dtype=bool)


def refine_field(
    lat: np.ndarray,
    lon: np.ndarray,
    values: np.ndarray,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """把 0.2° 网格场双线性插值到 0.02° 绘图网格，并用高分辨率掩膜遮掉陆地。

    这是**显示层细化**：数据仍是 0.2° 再分析产品，插值只让色块边缘贴合海岸线，
    不增加真实分辨率。掩膜文件缺失时返回原网格（行为与旧版一致）。
    """
    fine_lat, fine_lon, land = _load_land_mask()
    lat = np.asarray(lat, dtype=float)
    lon = np.asarray(lon, dtype=float)
    values = np.asarray(values, dtype=float)
    if fine_lat.size == 0 or values.ndim != 2:
        return lat, lon, values
    order = np.argsort(lat)
    lat_sorted = lat[order]
    values_sorted = values[order]

    # 先沿经度逐行插值，再沿纬度逐列插值（纯 numpy，不依赖 scipy）
    rows = np.empty((lat_sorted.size, fine_lon.size), dtype=float)
    for index in range(lat_sorted.size):
        rows[index] = np.interp(fine_lon, lon, values_sorted[index])
    fine = np.empty((fine_lat.size, fine_lon.size), dtype=float)
    for column in range(fine_lon.size):
        fine[:, column] = np.interp(fine_lat, lat_sorted, rows[:, column])
    fine[land] = np.nan
    return fine_lat, fine_lon, fine
'''

text = text.rstrip() + "\n" + REFINE
# 依赖导入
if "import numpy as np" not in text:
    text = text.replace("from __future__ import annotations", "from __future__ import annotations\n\nimport numpy as np", 1)
if "from pathlib import Path" not in text:
    text = text.replace("import numpy as np", "import numpy as np\nfrom pathlib import Path", 1)
if "import streamlit as st" not in text:
    text = text.replace("from pathlib import Path", "from pathlib import Path\n\nimport streamlit as st", 1)

MAP.write_text(text, encoding="utf-8", newline="\n")
ast.parse(text)
print("mapbase.refine_field 已加入；行数:", len(text.splitlines()))

# ---------- ② 页：背景 Heatmap 用细网格 ----------
P = Path(r"D:\work\Gao\capesafe\ui\page_extreme.py")
t = P.read_text(encoding="utf-8")

# 导入
t = t.replace(
    "from ui.mapbase import OCEAN_COLOR, basemap_traces, region_axes",
    "from ui.mapbase import OCEAN_COLOR, basemap_traces, refine_field, region_axes",
    1,
) if "from ui.mapbase import OCEAN_COLOR" in t else t

old_bg = '''    figure = go.Figure()
    figure.add_trace(
        go.Heatmap(
            z=values,
            x=lon,
            y=lat,
            colorscale="Viridis",
            colorbar={"title": {"text": "月均有效波高 (m)"}, "thickness": 14, "len": 0.9},
            customdata=base_customdata,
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
new_bg = '''    # 背景场细化到 0.02° 绘图网格，并用高分辨率陆海掩膜贴合海岸线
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
assert old_bg in t, "未找到背景 Heatmap 段"
t = t.replace(old_bg, new_bg, 1)
P.write_text(t, encoding="utf-8", newline="\n")
ast.parse(t)
print("page_extreme 背景已改细网格；行数:", len(t.splitlines()))
