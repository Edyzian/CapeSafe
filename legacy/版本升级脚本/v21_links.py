"""v2.1：事故表直接内嵌可点击来源链接。"""
from pathlib import Path
import ast

p = Path(r"D:\work\Gao\capesafe\ui\page_route.py")
text = p.read_text(encoding="utf-8")

old = '''    rows = [
        {
            "日期": item["date"],
            "船名": item["ship"],
            "位置": item["location"],
            "丢失箱": str(item["lost"]) if item["lost"] is not None else "—",
            "受损箱": str(item["damaged"]) if item["damaged"] is not None else "—",
            "航线": item["route"] or "—",
            "状态": item["status"] or "—",
        }
        for item in records
    ]
    st.dataframe(rows, hide_index=True, width="stretch")'''

new = '''    rows = [
        {
            "日期": item["date"],
            "船名": item["ship"],
            "位置": item["location"],
            "丢失箱": str(item["lost"]) if item["lost"] is not None else "—",
            "受损箱": str(item["damaged"]) if item["damaged"] is not None else "—",
            "航线": item["route"] or "—",
            "状态": item["status"] or "—",
            # 首个来源链接直接放进表格，点击“打开”即可跳转
            "来源链接": item["links"][0] if item["links"] else "",
        }
        for item in records
    ]
    st.dataframe(
        rows,
        hide_index=True,
        width="stretch",
        column_config={
            "来源链接": st.column_config.LinkColumn(
                "来源链接",
                display_text="打开",
                help="点击打开原始来源（SAMSA / 船公司 / 法院或旗国报告）",
            ),
        },
    )'''
assert old in text, "未找到事故表构造段"
text = text.replace(old, new, 1)
p.write_text(text, encoding="utf-8", newline="\n")
ast.parse(text)
print("事故表已加来源链接列；行数:", len(text.splitlines()))
