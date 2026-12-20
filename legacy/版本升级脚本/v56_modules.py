"""v5.6：② 页新增「同月年际对比」与「月内最恶劣时次」两个模块。"""
from pathlib import Path
import ast

P = Path(r"D:\work\Gao\capesafe\ui\page_extreme.py")
t = P.read_text(encoding="utf-8")

# ---------- 1) 数据函数（缓存） ----------
data_funcs = '''@st.cache_data(show_spinner=False, max_entries=24)
def _cached_year_comparison(month: int, level: str) -> list[dict]:
    """2016—2025 年同一月份的极端事件统计（空间分位口径）。"""
    rows: list[dict] = []
    for year in range(2016, 2026):
        try:
            lat, lon, values = _load_month(year, month)
            extremes = _detect_extremes(values, lat, lon, QUANTILE_BY_LEVEL[level])
        except (OSError, ValueError):
            continue
        rows.append(
            {
                "year": year,
                "cells": int(extremes.mask.sum()),
                "events": int(extremes.event_count),
                "peak": float(np.nanmax(values[extremes.mask])) if extremes.mask.any() else 0.0,
            }
        )
    return rows


@st.cache_data(show_spinner=False, max_entries=24)
def _cached_worst_times(year: int, month: int, level: str):
    """月内逐时次（6 小时间隔）的超阈格点数与最大波高，返回 Top 3 与全月序列。"""
    from core import cmems

    values, times = cmems.month_slice(year, month, var="swh")
    with np.errstate(invalid="ignore"):
        monthly = np.nanmean(values, axis=0)
        valid = np.isfinite(monthly)
        threshold = float(np.nanpercentile(monthly[valid], QUANTILE_BY_LEVEL[level] * 100.0))
    records: list[dict] = []
    for index in range(values.shape[0]):
        frame = values[index]
        total = int(np.nansum(frame > threshold))
        peak = float(np.nanmax(frame)) if np.isfinite(frame).any() else float("nan")
        records.append({"time": str(times[index])[:16], "cells": total, "peak": peak})
    worst = sorted(records, key=lambda item: (item["cells"], item["peak"]), reverse=True)[:3]
    return threshold, records, worst


'''
anchor = "def render() -> None:"
assert anchor in t
t = t.replace(anchor, data_funcs + anchor, 1)

# ---------- 2) 渲染模块（页面底部） ----------
render_block = '''    # ---------- 附加模块：同月年际对比 + 月内最恶劣时次 ----------
    st.divider()
    compare_column, worst_column = st.columns(2, gap="medium")

    with compare_column:
        st.markdown("**同月年际对比（2016—2025）**")
        year_rows = _cached_year_comparison(int(wheel_month), level)
        if year_rows:
            years = [row["year"] for row in year_rows]
            cells = [row["cells"] for row in year_rows]
            peaks = [row["peak"] for row in year_rows]
            colors = [
                "#dc2626" if row["year"] == int(wheel_year) else "#8ab4d8"
                for row in year_rows
            ]
            bar_figure = go.Figure()
            bar_figure.add_trace(
                go.Bar(
                    x=years,
                    y=cells,
                    marker_color=colors,
                    name="超阈格点数",
                    hovertemplate="%{x} 年<br>超阈格点 %{y} 个<extra></extra>",
                )
            )
            bar_figure.add_trace(
                go.Scatter(
                    x=years,
                    y=peaks,
                    mode="lines+markers",
                    yaxis="y2",
                    line={"color": "#b3261e", "width": 2},
                    marker={"size": 6},
                    name="峰值波高 (m)",
                    hovertemplate="%{x} 年<br>峰值 %{y:.2f} m<extra></extra>",
                )
            )
            bar_figure.update_layout(
                height=300,
                margin={"l": 56, "r": 46, "t": 16, "b": 40},
                showlegend=True,
                legend={"orientation": "h", "y": -0.25, "x": 0, "font": {"size": 10}},
                yaxis={"title": "超阈格点数", "range": [0, max(cells) * 1.15 if cells else 1]},
                yaxis2={
                    "title": "峰值波高 (m)",
                    "overlaying": "y",
                    "side": "right",
                    "showgrid": False,
                    "range": [0, max(peaks) * 1.25 if peaks else 1],
                },
            )
            st.plotly_chart(
                pan_figure(bar_figure),
                use_container_width=True,
                config=PLOT_CONFIG,
                key="extreme_year_compare",
            )
            st.caption(
                f"{int(wheel_month)} 月各年极端事件（{level} 口径）："
                f"超阈格点最多 {max(cells)} 个、峰值波高最大 {max(peaks):.2f} m。"
                "红色柱为当前所选年份。"
            )
        else:
            st.info("该月份没有可用的历史对比数据。")

    with worst_column:
        st.markdown("**月内最恶劣时次（逐 6 小时）**")
        try:
            threshold_worst, records, worst = _cached_worst_times(
                int(wheel_year), int(wheel_month), level
            )
        except (OSError, ValueError) as exc:
            st.info(f"逐时次数据不可用：{exc}")
        else:
            if worst:
                table_rows = []
                for item in worst:
                    table_rows.append(
                        {
                            "时次": item["time"],
                            "超阈格点数": item["cells"],
                            "最大波高 (m)": round(item["peak"], 2) if np.isfinite(item["peak"]) else None,
                        }
                    )
                st.dataframe(table_rows, use_container_width=True, hide_index=True)
                st.caption(
                    f"按当月空间分位阈值 {threshold_worst:.2f} m 统计；"
                    f"全月共 {len(records)} 个时次。"
                )
            else:
                st.info("该月没有可用的逐时次数据。")

'''
# 插到 render 末尾（文件最后 return 之前或函数末尾）
# 找 render 函数体末尾：文件结尾的 "\n\n\n" 前插入
lines = t.splitlines()
insert_index = None
for index in range(len(lines) - 1, -1, -1):
    if lines[index].startswith("def ") and index > 0:
        insert_index = index
        break
# 简化：直接在文件末尾（render 是最后一个函数）追加
t = t.rstrip() + "\n\n" + render_block
P.write_text(t, encoding="utf-8", newline="\n")
ast.parse(t)
print("② 页已加两个模块")
