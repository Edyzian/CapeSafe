"""v3.9：按反馈精简界面——删开发进度/Deploy/数据路径，固定 colorbar 范围，UI 微调。"""
from pathlib import Path
import ast

# ---------- 1) app.py：删开发进度、删数据路径、精简侧边栏 ----------
p = Path(r"D:\work\Gao\capesafe\app.py")
t = p.read_text(encoding="utf-8")

old_progress = '''    st.sidebar.divider()
    with st.sidebar.expander("开发进度", expanded=False):
        st.caption(
            "按任务书计划：12/10 地图 + 极端识别；12/11 航线；12/12 对比；"
            "12/13 修 bug 并冻结代码。当前四页均已按计划节点联调完成。"
        )
        for label, _, desc, state in PAGES:
            st.markdown(f"- **{label}**：{state} — {desc}")
        st.markdown("- **事件新闻**：可用（② 页跳转）")
        st.markdown("- **历史事故**：可用（③ 页底部，2016 年以来 11 起）")
        st.caption("③④ 页首次打开需读取 792 MB 十年风浪数据并算风险场，"
                   "约 10—30 秒；之后有缓存。")

    status = cdata.data_status()'''
new_progress = '''    status = cdata.data_status()'''
assert old_progress in t
t = t.replace(old_progress, new_progress, 1)

# 删数据路径 caption
old_path = '''        st.sidebar.caption(f"位置：`{status['data_root']}`")
'''
assert old_path in t
t = t.replace(old_path, "", 1)

p.write_text(t, encoding="utf-8", newline="\n")
ast.parse(t)
print("app.py：开发进度与数据路径已删除")

# ---------- 2) config.toml：隐藏 Deploy 与菜单 ----------
cfg = Path(r"D:\work\Gao\capesafe\.streamlit\config.toml")
text = cfg.read_text(encoding="utf-8")
if "toolbarMode" not in text:
    text += '''
[client]
# 隐藏右上角 Deploy 按钮与菜单（评审演示时更像成品软件）
toolbarMode = "minimal"
showErrorDetails = true
'''
    cfg.write_text(text, encoding="utf-8", newline="\n")
    print("config.toml：toolbarMode=minimal")
else:
    print("config.toml 已有 toolbarMode")

# ---------- 3) 固定 colorbar 范围 ----------
# ① 页按变量给固定范围；② 页固定波高 0—10 m
mp = Path(r"D:\work\Gao\capesafe\ui\page_map.py")
t = mp.read_text(encoding="utf-8")

CONST = '''
#: 固定色标范围（跨月份/跨年份可比）：变量 → (vmin, vmax)
FIXED_RANGES: dict[str, tuple[float, float]] = {
    "swh": (0.0, 10.0),   # 有效波高 m
    "mwp": (0.0, 20.0),   # 平均周期 s
    "mwd": (0.0, 360.0),  # 波向 °
}
'''
if "FIXED_RANGES" not in t:
    # 插到常量区（第一个空行后）
    marker = "DEFAULT_MONTH = 7"
    if marker in t:
        t = t.replace(marker, marker + "\n" + CONST, 1)
    else:
        t = t.replace("from ui.mapbase import", CONST + "\nfrom ui.mapbase import", 1)

old_call = '''    add_field_image(
        figure,
        lat,
        lon,
        values,
        colorscale=info["colorscale"],
        colorbar_title=f"{info['label']} ({info['unit']})",
        vmin=0.0 if var == "mwd" else None,
        vmax=360.0 if var == "mwd" else None,
        hovertemplate="经度 %{x:.2f}°E<br>纬度 %{y:.2f}°<extra></extra>",
        step=2,
    )'''
new_call = '''    fixed_min, fixed_max = FIXED_RANGES.get(var, (None, None))
    add_field_image(
        figure,
        lat,
        lon,
        values,
        colorscale=info["colorscale"],
        colorbar_title=f"{info['label']} ({info['unit']})",
        vmin=fixed_min,
        vmax=fixed_max,
        hovertemplate="经度 %{x:.2f}°E<br>纬度 %{y:.2f}°<extra></extra>",
        step=2,
    )'''
assert old_call in t, "page_map add_field_image 段未匹配"
t = t.replace(old_call, new_call, 1)
mp.write_text(t, encoding="utf-8", newline="\n")
ast.parse(t)
print("① 页 colorbar 固定范围已接入")

# ② 页：固定 0—10 m
ep = Path(r"D:\work\Gao\capesafe\ui\page_extreme.py")
t = ep.read_text(encoding="utf-8")
old2 = '''        hovertemplate="经度 %{x:.2f}°E<br>纬度 %{y:.2f}°<extra></extra>",
        step=8,
        overlay_mask=extremes.mask if extremes.mask.any() else None,'''
new2 = '''        hovertemplate="经度 %{x:.2f}°E<br>纬度 %{y:.2f}°<extra></extra>",
        step=8,
        vmin=0.0,
        vmax=10.0,
        overlay_mask=extremes.mask if extremes.mask.any() else None,'''
assert old2 in t, "page_extreme add_field_image 段未匹配"
t = t.replace(old2, new2, 1)
ep.write_text(t, encoding="utf-8", newline="\n")
ast.parse(t)
print("② 页 colorbar 固定 0—10 m")
