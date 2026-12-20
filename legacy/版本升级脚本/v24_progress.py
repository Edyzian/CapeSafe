"""v2.4：开发进度按 12/12 实际进度更新。"""
from pathlib import Path
import ast

p = Path(r"D:\work\Gao\capesafe\app.py")
text = p.read_text(encoding="utf-8-sig")

# 1) 四页状态：全部到计划节点
text = text.replace('''        "沿程风险剖面与危险航段",
        "提前可用（原计划 12/11）",''', '''        "沿程风险剖面与危险航段",
        "可用（12/11）",''')
text = text.replace('''        "三船型风险并列对比",
        "提前可用（原计划 12/12）",''', '''        "三船型风险并列对比",
        "可用（12/12）",''')

# 2) 开发进度说明：按 12/12 实际
old = '''    with st.sidebar.expander("开发进度", expanded=False):
        st.caption("按任务书计划：12/10 地图 + 极端识别；12/11 航线；12/12 对比。"
                   "标注“提前可用”的页面虽已联调，仍按原计划节点验收。")
        for label, _, desc, state in PAGES:
            st.markdown(f"- **{label}**：{state} — {desc}")
        st.markdown("- **事件新闻**：可用（② 页跳转）")
        st.caption("③④ 页首次打开需读取 792 MB 十年风浪数据并算风险场，"
                   "约 10—30 秒；之后有缓存。")'''
new = '''    with st.sidebar.expander("开发进度", expanded=False):
        st.caption(
            "按任务书计划：12/10 地图 + 极端识别；12/11 航线；12/12 对比；"
            "12/13 修 bug 并冻结代码。当前四页均已按计划节点联调完成。"
        )
        for label, _, desc, state in PAGES:
            st.markdown(f"- **{label}**：{state} — {desc}")
        st.markdown("- **事件新闻**：可用（② 页跳转）")
        st.markdown("- **历史事故**：可用（③ 页底部，2016 年以来 11 起）")
        st.caption("③④ 页首次打开需读取 792 MB 十年风浪数据并算风险场，"
                   "约 10—30 秒；之后有缓存。")'''
assert old in text, "未找到开发进度段"
text = text.replace(old, new, 1)

# 3) 版本 v2.4
text = text.replace('APP_VERSION = "v2.3（2026-12-12）"', 'APP_VERSION = "v2.4（2026-12-12）"')
p.write_text(text, encoding="utf-8", newline="\n")
ast.parse(text)
print("开发进度已更新；版本 v2.4")
for line in text.splitlines():
    if '"可用（' in line or "APP_VERSION" in line:
        print("  ", line.strip())
