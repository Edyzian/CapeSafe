"""v1.7：去工具栏、拖动平移/滚轮缩放、框选自动填点、细化开普敦→伊丽莎白港。"""
from pathlib import Path
import ast

p = Path(r"D:\work\Gao\capesafe\ui\page_route.py")
text = p.read_text(encoding="utf-8")

# 1) 细化开普敦 → 伊丽莎白港：多途径点贴合实际海路
old_route = '''    "开普敦 → 伊丽莎白港（绕厄加勒斯角）": (18.45, -34.10, 25.60, -34.15, ((20.00, -35.30),)),'''
new_route = '''    "开普敦 → 伊丽莎白港（绕厄加勒斯角）": (
        18.45,
        -34.10,
        25.60,
        -34.15,
        (
            (18.50, -34.38),  # 绕开 Cape Point 外海
            (19.10, -34.95),  # 向东南
            (20.00, -35.30),  # 厄加勒斯角以南（非洲最南端让出约 25 nm）
            (21.50, -35.25),  # 沿南岸外海东行
            (23.20, -34.80),  # 转向东北
            (24.60, -34.40),  # 接近伊丽莎白港
        ),
    ),'''
assert old_route in text
text = text.replace(old_route, new_route, 1)

# 2) 图表配置：去工具栏、滚轮缩放、默认拖动平移
CONFIG = '''#: Plotly 图配置：去掉工具栏，滚轮缩放，默认左键拖动平移（框选模式由页面开关切换）
PLOT_CONFIG = {
    "displayModeBar": False,
    "displaylogo": False,
    "scrollZoom": True,
    "dragmode": "pan",
    "modeBarButtonsToRemove": [],
    "doubleClick": "reset",
    "showTips": False,
}


'''
anchor = "def _catmull_rom("
assert anchor in text
text = text.replace(anchor, CONFIG + anchor, 1)

# 3) _handle_box_selection：框选后自动追加（去重），不再需要点按钮
old_handler = '''    if boxes:
        box = boxes[0]
        x_range = box.get("x") if isinstance(box, dict) else getattr(box, "x", None)
        y_range = box.get("y") if isinstance(box, dict) else getattr(box, "y", None)
        if x_range and y_range and len(x_range) == 2 and len(y_range) == 2:
            center_lon = (float(x_range[0]) + float(x_range[1])) / 2.0
            center_lat = (float(y_range[0]) + float(y_range[1])) / 2.0
            st.info(
                f"框选中心：{center_lon:.2f}°E、{abs(center_lat):.2f}°S"
                "（可把中心加为途径点，或直接填到下方表格里细化）"
            )
            if st.button("把框中心添加为途径点", icon="➕", key="route_add_box_point"):
                st.session_state.setdefault("route_extra_waypoints", []).append(
                    (center_lon, center_lat)
                )
                st.rerun()'''
new_handler = '''    if boxes:
        box = boxes[0]
        x_range = box.get("x") if isinstance(box, dict) else getattr(box, "x", None)
        y_range = box.get("y") if isinstance(box, dict) else getattr(box, "y", None)
        if x_range and y_range and len(x_range) == 2 and len(y_range) == 2:
            center_lon = round((float(x_range[0]) + float(x_range[1])) / 2.0, 2)
            center_lat = round((float(y_range[0]) + float(y_range[1])) / 2.0, 2)
            # 框选后自动追加为途径点（同一位置不重复追加）
            if st.session_state.get("_route_last_box") != (center_lon, center_lat):
                st.session_state["_route_last_box"] = (center_lon, center_lat)
                st.session_state.setdefault("route_extra_waypoints", []).append(
                    (center_lon, center_lat)
                )
                st.rerun()
            st.info(
                f"已自动加入途径点：{center_lon:.2f}°E、{abs(center_lat):.2f}°S"
                "（可在上方表格里改成精确坐标）"
            )'''
assert old_handler in text
text = text.replace(old_handler, new_handler, 1)

# 4) render：框选模式开关 + 两个图加 config
old_left = '''    left, right = st.columns([1.25, 1], gap="medium")
    with left:
        chart_state = st.plotly_chart(
            _risk_map_figure(profile, risk),
            width="stretch",
            key="route_map_chart",
            on_select="rerun",
            selection_mode=("box",),
            alt="风险场与航线，节点按四级风险着色；在地图上拖框可取框中心作为途径点",
        )
        _handle_box_selection(chart_state)
    with right:
        st.plotly_chart(
            _profile_figure(profile),
            width="stretch",
            key="route_profile_chart",
            alt="沿程风险剖面对比距离与风险指数",
        )
        st.success(profile["text"], icon="🚢")'''
new_left = '''    box_mode = st.checkbox(
        "框选取点模式（勾选后拖框 = 加途径点；不勾选时左键拖动平移、滚轮缩放）",
        value=False,
        key="route_box_mode",
    )
    plot_config = dict(PLOT_CONFIG)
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
assert old_left in text
text = text.replace(old_left, new_left, 1)

p.write_text(text, encoding="utf-8", newline="\n")
ast.parse(text)
print("v1.7 改动完成；行数:", len(text.splitlines()))
