"""v4.8：把图构建（含 PNG 编码与插值）也纳入缓存，进一步加快页面切换。"""
from pathlib import Path
import ast

# ---------- ① page_map：缓存整张图 ----------
P = Path(r"D:\work\Gao\capesafe\ui\page_map.py")
t = P.read_text(encoding="utf-8")

anchor = "def render() -> None:"
cache_fn = '''@st.cache_data(show_spinner=False, max_entries=32)
def _cached_map_figure(year: int, month: int, var: str) -> go.Figure:
    """缓存整张图：省掉参考线构建 + 0.005° 插值 + PNG 编码（约 0.3 s）。"""
    lat, lon, values = cdata.load_field(year, month, var=var)
    return _make_figure(year, month, var, lat, lon, values)


'''
if "_cached_map_figure" not in t:
    t = t.replace(anchor, cache_fn + anchor, 1)

old_call = '''    pan_figure(_make_figure(year, month, var, lat, lon, values)),'''
new_call = '''    pan_figure(_cached_map_figure(year, month, var)),'''
if old_call in t:
    t = t.replace(old_call, new_call, 1)
else:
    # 兜底：直接替换 render 里的 st.plotly_chart 参数
    import re
    t = re.sub(r"pan_figure\(_make_figure\(year, month, var, lat, lon, values\)\)",
               "pan_figure(_cached_map_figure(year, month, var))", t, count=1)

P.write_text(t, encoding="utf-8", newline="\n")
ast.parse(t)
print("① 页图构建已缓存")

# ---------- ② page_extreme：缓存图 + 极端识别 ----------
P = Path(r"D:\work\Gao\capesafe\ui\page_extreme.py")
t = P.read_text(encoding="utf-8")

anchor = "def render() -> None:"
cache_fn = '''@st.cache_data(show_spinner=False, max_entries=48)
def _cached_extreme(year: int, month: int, level: str):
    """缓存极端识别 + 整张图（含 PNG），只按 (年, 月, 阈值档) 命中。"""
    lat, lon, values = _load_month(year, month)
    extremes = _detect_extremes(values, lat, lon, QUANTILE_BY_LEVEL[level])
    figure = _make_figure(year, month, level, lat, lon, values, extremes)
    return figure, extremes, values, lat, lon


'''
if "_cached_extreme" not in t:
    t = t.replace(anchor, cache_fn + anchor, 1)

old_block = '''        lat, lon, values = _load_month(int(year), int(month))'''
new_block = '''        figure, extremes, values, lat, lon = _cached_extreme(
            int(year), int(month), level
        )
        _ = (values, lat, lon)'''
if old_block in t:
    # 仅在 render 内第一次出现处替换（保留后续使用）
    t = t.replace(old_block, new_block, 1)

P.write_text(t, encoding="utf-8", newline="\n")
ast.parse(t)
print("② 页图构建已缓存（初步）")
