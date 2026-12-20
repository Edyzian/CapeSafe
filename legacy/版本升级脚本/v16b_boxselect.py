"""v1.6-b：地图框选取点（框中心作为途径点）。"""
from pathlib import Path
import ast

p = Path(r"D:\work\Gao\capesafe\ui\page_route.py")
text = p.read_text(encoding="utf-8")

# 1) 模块级函数：处理框选
HANDLER = '''def _handle_box_selection(chart_state) -> None:
    """地图框选 → 取框中心作为途径点候选。

    Streamlit 的 Plotly 只把框选（box）传回后端，单击任意位置传不回；
    所以“点图取点”用框选实现：拖一个框，取框中心，再填入下方表格细化。
    """
    selection = getattr(chart_state, "selection", None)
    if selection is None and isinstance(chart_state, dict):
        selection = chart_state.get("selection")
    boxes = None
    if selection is not None:
        boxes = getattr(selection, "box", None)
        if boxes is None and isinstance(selection, dict):
            boxes = selection.get("box")
    if boxes:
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
                st.rerun()

    extra = st.session_state.get("route_extra_waypoints") or []
    if extra:
        st.caption(
            f"已通过框选添加 {len(extra)} 个途径点："
            + "、".join(f"{lon:.2f}°E/{abs(lat):.2f}°S" for lon, lat in extra)
        )
        if st.button("清空框选途径点", icon="🗑️", key="route_clear_box_points"):
            st.session_state.pop("route_extra_waypoints", None)
            st.rerun()


'''
anchor = "def _controls(years: list[int]) -> dict:"
assert anchor in text
text = text.replace(anchor, HANDLER + anchor, 1)

# 2) render：合并框选途径点
old = '''    options = _controls(status["years"])
    if options["lon1"] == options["lon2"] and options["lat1"] == options["lat2"]:'''
new = '''    options = _controls(status["years"])
    extra_points = tuple(st.session_state.get("route_extra_waypoints") or [])
    if extra_points:
        options["waypoints"] = tuple(options["waypoints"]) + extra_points
    if options["lon1"] == options["lon2"] and options["lat1"] == options["lat2"]:'''
assert old in text
text = text.replace(old, new, 1)

# 3) 地图图加 on_select + 框选处理
old2 = '''    with left:
        st.plotly_chart(
            _risk_map_figure(profile, risk),
            width="stretch",
            key="route_map_chart",
            alt="风险场与航线，节点按四级风险着色",
        )'''
new2 = '''    with left:
        chart_state = st.plotly_chart(
            _risk_map_figure(profile, risk),
            width="stretch",
            key="route_map_chart",
            on_select="rerun",
            selection_mode=("box",),
            alt="风险场与航线，节点按四级风险着色；在地图上拖框可取框中心作为途径点",
        )
        _handle_box_selection(chart_state)'''
assert old2 in text
text = text.replace(old2, new2, 1)

p.write_text(text, encoding="utf-8", newline="\n")
ast.parse(text)
print("框选取点已写入；行数:", len(text.splitlines()))
