"""v4.0：全站 UI 美化——深蓝 + 橙配色、指标卡片、侧边栏、按钮、表格统一。"""
from pathlib import Path
import ast

# ---------- 1) common.py 加 inject_css ----------
P = Path(r"D:\work\Gao\capesafe\ui\common.py")
t = P.read_text(encoding="utf-8")

CSS = '''

#: 全站配色（任务书要求：深蓝 + 橙）
NAVY = "#0b3d63"
ORANGE = "#f59e0b"

_CSS = """
<style>
:root {
  --cs-navy: #0b3d63;
  --cs-orange: #f59e0b;
  --cs-bg: #f6f9fc;
  --cs-line: #dbe7f3;
}
html, body, [class*="st-"] {
  font-family: "Microsoft YaHei", "PingFang SC", "Segoe UI", sans-serif;
}
.stApp { background: var(--cs-bg); }

/* 侧边栏 */
[data-testid="stSidebar"] {
  background: linear-gradient(180deg, #eef5fb 0%, #e2edf7 100%);
  border-right: 1px solid var(--cs-line);
}
[data-testid="stSidebar"] h1 { color: var(--cs-navy); font-size: 1.5rem; }
[data-testid="stSidebar"] [role="radiogroup"] label {
  border-radius: 8px; padding: 6px 8px; margin: 2px 0;
  transition: background 120ms ease;
}
[data-testid="stSidebar"] [role="radiogroup"] label:hover { background: rgba(11,61,99,0.06); }

/* 标题层级 */
h1, h2, h3, h4 { color: var(--cs-navy); }
h1 { letter-spacing: 0.5px; }

/* 指标卡片 */
[data-testid="stMetric"] {
  background: #ffffff;
  border: 1px solid var(--cs-line);
  border-radius: 12px;
  padding: 12px 16px;
  box-shadow: 0 2px 8px rgba(11, 61, 99, 0.06);
}
[data-testid="stMetricLabel"] { color: #5b7a99; }
[data-testid="stMetricValue"] { color: var(--cs-navy); font-weight: 600; }

/* 按钮 */
.stButton > button, .stDownloadButton > button {
  border-radius: 10px;
  border: 1px solid #cfe0ef;
  background: #ffffff;
  color: var(--cs-navy);
  font-weight: 500;
}
.stButton > button:hover { border-color: var(--cs-orange); color: var(--cs-orange); }
.stButton > button[kind="primary"] {
  background: var(--cs-orange);
  border-color: var(--cs-orange);
  color: #ffffff;
}

/* 折叠面板 / 表格 / 提示条 */
[data-testid="stExpander"] {
  border: 1px solid var(--cs-line);
  border-radius: 10px;
  background: #ffffff;
}
[data-testid="stDataFrame"], [data-testid="stTable"] {
  border: 1px solid var(--cs-line);
  border-radius: 10px;
  overflow: hidden;
}
[data-testid="stAlert"] { border-radius: 10px; }

hr { border-color: #e2ebf3; }
[data-testid="stCaptionContainer"], .stCaption { color: #6b8aa6; }
</style>
"""


def inject_css() -> None:
    """注入全站样式（每个页面渲染时调用一次）。"""
    st.markdown(_CSS, unsafe_allow_html=True)
'''

if "def inject_css" not in t:
    t = t.rstrip() + "\n" + CSS
    P.write_text(t, encoding="utf-8", newline="\n")
    ast.parse(t)
    print("common.py 已加 inject_css")
else:
    print("common.py 已有 inject_css")

# ---------- 2) app.py：main 开头注入 CSS ----------
P = Path(r"D:\work\Gao\capesafe\app.py")
t = P.read_text(encoding="utf-8")
old = '''def main() -> None:
    """应用主流程：事件新闻覆盖页 → 否则按侧边栏选页渲染。"""
    if st.session_state.get(PAGE_OVERRIDE_KEY) == "news":'''
new = '''def main() -> None:
    """应用主流程：事件新闻覆盖页 → 否则按侧边栏选页渲染。"""
    inject_css()
    if st.session_state.get(PAGE_OVERRIDE_KEY) == "news":'''
assert old in t
t = t.replace(old, new, 1)
# 导入
t = t.replace("from ui import page_compare, page_extreme, page_map, page_news, page_route",
              "from ui import page_compare, page_extreme, page_map, page_news, page_route\nfrom ui.common import inject_css", 1)
P.write_text(t, encoding="utf-8", newline="\n")
ast.parse(t)
print("app.py 已在 main 注入 CSS")

# ---------- 3) Plotly 图内字体统一（页头/图标题） ----------
P = Path(r"D:\work\Gao\capesafe\ui\mapbase.py")
t = P.read_text(encoding="utf-8")
if "FONT_FAMILY" not in t:
    t = t.replace('OCEAN_COLOR = "#e9f3fa"',
                  'OCEAN_COLOR = "#e9f3fa"\n\n#: 图内统一字体（与页面保持一致）\nFONT_FAMILY = "Microsoft YaHei, PingFang SC, Segoe UI, sans-serif"', 1)
    # 在 region_axes 或各 figure layout 里加 font
    if "def region_axes(" in t:
        t = t.replace('''def region_axes() -> dict:
    """研究区经纬度轴设置（复用）。"""''', '''def region_axes() -> dict:
    """研究区经纬度轴设置（复用）。"""''', 1)
    P.write_text(t, encoding="utf-8", newline="\n")
    ast.parse(t)
    print("mapbase 已加 FONT_FAMILY 常量")
