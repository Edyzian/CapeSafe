"""v1.8：四页统一交互——去工具栏、左键拖动平移、滚轮缩放；③ 框选模式切 dragmode。"""
from pathlib import Path
import ast

UI = Path(r"D:\work\Gao\capesafe\ui")

# ---------- 1) common.py 增加统一配置与 helper ----------
common = UI / "common.py"
text = common.read_text(encoding="utf-8")
if "PLOT_CONFIG" not in text:
    text += '''

#: Plotly 统一交互配置：去掉工具栏、滚轮缩放、双击复位
PLOT_CONFIG = {
    "displayModeBar": False,
    "displaylogo": False,
    "scrollZoom": True,
    "doubleClick": "reset",
    "showTips": False,
}


def pan_figure(figure):
    """统一图表交互：左键按住拖动 = 平移，滚轮 = 缩放（dragmode 是 layout 属性）。"""
    figure.update_layout(dragmode="pan")
    return figure
'''
    common.write_text(text, encoding="utf-8", newline="\n")
    print("common.py 已加 PLOT_CONFIG/pan_figure")
else:
    print("common.py 已存在 PLOT_CONFIG")

# ---------- 2) page_map ----------
p = UI / "page_map.py"
t = p.read_text(encoding="utf-8")
if "pan_figure" not in t:
    t = t.replace(
        "from ui.common import page_header",
        "from ui.common import PLOT_CONFIG, page_header, pan_figure",
        1,
    )
    old = '''    st.plotly_chart(
        _make_figure(year, month, var, lat, lon, values),
        width="stretch",
        key="map_field_chart",
        alt=f"{year} 年 {month} 月区域{info['label']}月平均分布（含海岸线底图）",
    )'''
    new = '''    st.plotly_chart(
        pan_figure(_make_figure(year, month, var, lat, lon, values)),
        width="stretch",
        key="map_field_chart",
        config=PLOT_CONFIG,
        alt=f"{year} 年 {month} 月区域{info['label']}月平均分布（含海岸线底图）",
    )'''
    assert old in t, "page_map 调用未找到"
    t = t.replace(old, new, 1)
    p.write_text(t, encoding="utf-8", newline="\n")
    print("page_map 已统一交互")

# ---------- 3) page_extreme ----------
p = UI / "page_extreme.py"
t = p.read_text(encoding="utf-8")
if "pan_figure" not in t:
    # 找 import 行插入
    if "from ui.common import" in t:
        t = t.replace("from ui.common import", "from ui.common import PLOT_CONFIG, pan_figure,", 1)
    else:
        # 在 page_header import 后补
        anchor = "from ui.common import page_header"
        t = t.replace(anchor, anchor + "\nfrom ui.common import PLOT_CONFIG, pan_figure", 1)
    old = '''        chart_state = st.plotly_chart(
            _make_figure(int(year), int(month), level, lat, lon, values, extremes),
            height=600,
            key="extreme_wave_chart",
            on_select="rerun",
            selection_mode="points",
            alt=chart_alt,
        )'''
    new = '''        chart_state = st.plotly_chart(
            pan_figure(_make_figure(int(year), int(month), level, lat, lon, values, extremes)),
            height=600,
            key="extreme_wave_chart",
            on_select="rerun",
            selection_mode="points",
            config=PLOT_CONFIG,
            alt=chart_alt,
        )'''
    assert old in t, "page_extreme 调用未找到"
    t = t.replace(old, new, 1)
    p.write_text(t, encoding="utf-8", newline="\n")
    print("page_extreme 已统一交互")

# ---------- 4) page_compare ----------
p = UI / "page_compare.py"
t = p.read_text(encoding="utf-8")
if "pan_figure" not in t:
    t = t.replace(
        "from ui.common import page_header",
        "from ui.common import PLOT_CONFIG, page_header, pan_figure",
        1,
    )
    old1 = '''            st.plotly_chart(
                _field_figure(
                    risk,
                    f"{row['船型']} · 面平均 {row['面平均风险']:.2f}",
                ),
                width="stretch",
                key=f"compare_field_{key}",
                alt=f"{row['船型']}风险场",
            )'''
    new1 = '''            st.plotly_chart(
                pan_figure(
                    _field_figure(
                        risk,
                        f"{row['船型']} · 面平均 {row['面平均风险']:.2f}",
                    )
                ),
                width="stretch",
                key=f"compare_field_{key}",
                config=PLOT_CONFIG,
                alt=f"{row['船型']}风险场",
            )'''
    assert old1 in t, "page_compare 风险场调用未找到"
    t = t.replace(old1, new1, 1)
    old2 = '''    st.plotly_chart(
        _bar_figure(result),
        width="stretch",
        key="compare_bar_chart",
        alt="三船型风险指标柱状对比",
    )'''
    new2 = '''    st.plotly_chart(
        pan_figure(_bar_figure(result)),
        width="stretch",
        key="compare_bar_chart",
        config=PLOT_CONFIG,
        alt="三船型风险指标柱状对比",
    )'''
    assert old2 in t, "page_compare 柱状图调用未找到"
    t = t.replace(old2, new2, 1)
    p.write_text(t, encoding="utf-8", newline="\n")
    print("page_compare 已统一交互")

# ---------- 5) page_route：dragmode 移到 layout，config 用 common ----------
p = UI / "page_route.py"
t = p.read_text(encoding="utf-8")

# 删掉本地 PLOT_CONFIG 定义（用 common 的）
start = t.find("#: Plotly 图配置：去掉工具栏")
if start != -1:
    end = t.find("def _catmull_rom(", start)
    t = t[:start] + t[end:]
    print("page_route 本地 PLOT_CONFIG 已删除")

t = t.replace(
    "from ui.common import page_header",
    "from ui.common import PLOT_CONFIG, page_header",
    1,
) if "from ui.common import page_header" in t else t

old = '''    plot_config = dict(PLOT_CONFIG)
    plot_config["dragmode"] = "select" if box_mode else "pan"

    left, right = st.columns([1.25, 1], gap="medium")
    with left:
        chart_state = st.plotly_chart(
            _risk_map_figure(profile, risk),
            width="stretch",
            key="route_map_chart",
            on_select="rerun",
            selection_mode=("box",),
            config=plot_config,
            alt="风险场与航线；勾选框选模式后拖框可加途径点",
        )
        _handle_box_selection(chart_state)
    with right:
        st.plotly_chart(
            _profile_figure(profile),
            width="stretch",
            key="route_profile_chart",
            config=plot_config,
            alt="沿程风险剖面对比距离与风险指数",
        )
        st.success(profile["text"], icon="🚢")'''
new = '''    left, right = st.columns([1.25, 1], gap="medium")
    with left:
        route_figure = _risk_map_figure(profile, risk)
        # dragmode 是 layout 属性：默认拖动平移；勾选“框选取点模式”时改为拖框
        route_figure.update_layout(dragmode="select" if box_mode else "pan")
        chart_state = st.plotly_chart(
            route_figure,
            width="stretch",
            key="route_map_chart",
            on_select="rerun",
            selection_mode=("box",),
            config=PLOT_CONFIG,
            alt="风险场与航线；不勾选时左键拖动平移、滚轮缩放，勾选后可拖框加途径点",
        )
        _handle_box_selection(chart_state)
    with right:
        profile_figure = _profile_figure(profile)
        profile_figure.update_layout(dragmode="pan")
        st.plotly_chart(
            profile_figure,
            width="stretch",
            key="route_profile_chart",
            config=PLOT_CONFIG,
            alt="沿程风险剖面对比距离与风险指数",
        )
        st.success(profile["text"], icon="🚢")'''
assert old in t, "page_route 图调用未找到"
t = t.replace(old, new, 1)
p.write_text(t, encoding="utf-8", newline="\n")
print("page_route 已统一交互")

for name in ("common.py", "page_map.py", "page_extreme.py", "page_compare.py", "page_route.py"):
    ast.parse((UI / name).read_text(encoding="utf-8"))
print("全部语法 OK")
