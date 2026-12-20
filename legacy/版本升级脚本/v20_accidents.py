"""v2.0：③ 页加「历史航运事故（2016 年以来）」板块。"""
from pathlib import Path
import ast

p = Path(r"D:\work\Gao\capesafe\ui\page_route.py")
text = p.read_text(encoding="utf-8")

# 1) 导入 json 与常量
if "import json" not in text:
    text = text.replace(
        "from __future__ import annotations\n\nimport numpy as np",
        "from __future__ import annotations\n\nimport json\n\nimport numpy as np",
        1,
    )

ACC = '''#: 历史航运事故数据（2016 年以来，由 List_Shipping_Accident.xlsx 筛选而来）
ACCIDENTS_FILE = Path(__file__).resolve().parents[1] / "data" / "accidents.json"


@st.cache_data(show_spinner=False)
def _load_accidents() -> list[dict]:
    """读取事故记录；文件不存在时返回空列表（不影响航线页）。"""
    try:
        return json.loads(ACCIDENTS_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []


def _render_accidents() -> None:
    """历史事故板块：表格 + 详情链接（2016 年以来）。"""
    records = _load_accidents()
    if not records:
        return
    st.markdown("#### 历史航运事故（2016 年以来）")
    st.caption(
        "来源：SAMSA 通报、船公司公告、法院与旗国调查报告；共 "
        f"{len(records)} 起。表格用于航线风险参考，非本系统预测结果。"
    )
    rows = [
        {
            "日期": item["date"],
            "船名": item["ship"],
            "位置": item["location"],
            "丢失箱": item["lost"] if item["lost"] is not None else "—",
            "受损箱": item["damaged"] if item["damaged"] is not None else "—",
            "航线": item["route"] or "—",
            "状态": item["status"] or "—",
        }
        for item in records
    ]
    st.dataframe(rows, hide_index=True, width="stretch")
    with st.expander("事故详情与来源链接", expanded=False):
        for item in records:
            st.markdown(
                f"**{item['date']} · {item['ship']}**（{item['ship_type'] or '船型未注'}）"
            )
            if item["weather"]:
                st.markdown(f"- 天气与海况：{item['weather']}")
            if item["other"]:
                st.markdown(f"- 损害：{item['other']}")
            for link in item["links"]:
                st.markdown(f"- 来源：[{link}]({link})")
            st.divider()


'''
anchor = "def _catmull_rom("
assert anchor in text
text = text.replace(anchor, ACC + anchor, 1)

# 2) render 末尾调用
old_tail = '''    st.caption(
        "口径：大圆航线 slerp 100 节点、haversine 距离（6371.0088 km）、1 kn = 1.852 km/h；"
        "危险航段按两端任一节点风险等级 ≥2（危险 / 极端）计入。"
        f"沿程风险取自 {profile['year']} 年 {profile['month']} 月风险场"
        f"（{risk['stat_label']}）；{risk['note']}。"
    )'''
new_tail = old_tail + '''

    st.divider()
    _render_accidents()'''
assert old_tail in text
text = text.replace(old_tail, new_tail, 1)

# Path 导入
if "from pathlib import Path" not in text:
    text = text.replace("import json", "import json\nfrom pathlib import Path", 1)

p.write_text(text, encoding="utf-8", newline="\n")
ast.parse(text)
print("事故板块已写入；行数:", len(text.splitlines()))
