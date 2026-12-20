"""v1.9：框选途径点列表（可排序/删除/撤回上一个）。"""
from pathlib import Path
import ast

p = Path(r"D:\work\Gao\capesafe\ui\page_route.py")
text = p.read_text(encoding="utf-8")

old = '''    extra = st.session_state.get("route_extra_waypoints") or []
    if extra:
        st.caption(
            f"已通过框选添加 {len(extra)} 个途径点："
            + "、".join(f"{lon:.2f}°E/{abs(lat):.2f}°S" for lon, lat in extra)
        )
        if st.button("清空框选途径点", icon="🗑️", key="route_clear_box_points"):
            st.session_state.pop("route_extra_waypoints", None)
            st.rerun()'''

new = '''    extra = list(st.session_state.get("route_extra_waypoints") or [])
    if extra:
        st.markdown("**框选途径点（按序号连接）**")
        header = st.columns([0.35, 1.7, 0.5, 0.5, 0.5])
        header[0].caption("#")
        header[1].caption("坐标（°E / °S）")
        for index, (lon, lat) in enumerate(extra):
            row = st.columns([0.35, 1.7, 0.5, 0.5, 0.5])
            row[0].write(f"{index + 1}")
            row[1].write(f"{lon:.2f} / {abs(lat):.2f}")
            if row[2].button("↑", key=f"box_up_{index}", disabled=index == 0, help="上移（提前经过）"):
                extra[index - 1], extra[index] = extra[index], extra[index - 1]
                st.session_state["route_extra_waypoints"] = extra
                st.rerun()
            if row[3].button("↓", key=f"box_down_{index}", disabled=index == len(extra) - 1, help="下移（推后经过）"):
                extra[index + 1], extra[index] = extra[index], extra[index + 1]
                st.session_state["route_extra_waypoints"] = extra
                st.rerun()
            if row[4].button("✕", key=f"box_del_{index}", help="删除这个点"):
                extra.pop(index)
                st.session_state["route_extra_waypoints"] = extra
                st.rerun()
        undo_columns = st.columns([1.4, 1.4])
        if undo_columns[0].button("撤回上一个", icon="↩️", key="route_undo_box", width="stretch"):
            extra.pop()
            st.session_state["route_extra_waypoints"] = extra
            st.rerun()
        if undo_columns[1].button("清空全部", icon="🗑️", key="route_clear_box_points", width="stretch"):
            st.session_state.pop("route_extra_waypoints", None)
            st.rerun()'''
assert old in text, "未找到框选点显示段"
text = text.replace(old, new, 1)

p.write_text(text, encoding="utf-8", newline="\n")
ast.parse(text)
print("框选点列表已写入；行数:", len(text.splitlines()))
