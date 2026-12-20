"""v4.1：Turbo 亮色阶 + Streamlit 主题 + UI 丰富。"""
from pathlib import Path
import ast

# ---------- 1) ① ② 页波高色阶改 Turbo ----------
P = Path(r"D:\work\Gao\capesafe\ui\page_map.py")
t = P.read_text(encoding="utf-8")
t = t.replace('add_field_image(\n        figure,\n        lat,\n        lon,\n        values,\n        colorscale=info["colorscale"],',
              'add_field_image(\n        figure,\n        lat,\n        lon,\n        values,\n        colorscale="Turbo",', 1)
P.write_text(t, encoding="utf-8", newline="\n")
ast.parse(t)
print("① 页色阶 → Turbo")

P = Path(r"D:\work\Gao\capesafe\ui\page_extreme.py")
t = P.read_text(encoding="utf-8")
t = t.replace('colorscale="Viridis",', 'colorscale="Turbo",', 1)
t = t.replace('"colorscale": "Viridis",', '"colorscale": "Turbo",', 1)
P.write_text(t, encoding="utf-8", newline="\n")
ast.parse(t)
print("② 页色阶 → Turbo")

# ---------- 2) config.toml 加主题 ----------
cfg = Path(r"D:\work\Gao\capesafe\.streamlit\config.toml")
text = cfg.read_text(encoding="utf-8")
if "[theme]" not in text:
    text += '''
[theme]
# 深蓝 + 橙（与页面 CSS 一致）
primaryColor = "#0b3d63"
backgroundColor = "#f6f9fc"
secondaryBackgroundColor = "#eef5fb"
textColor = "#12324a"
font = "sans serif"
'''
    cfg.write_text(text, encoding="utf-8", newline="\n")
    print("config.toml 已加 theme")
else:
    print("config.toml 已有 theme")

# ---------- 3) page_header：渐变页头 + 图标 ----------
P = Path(r"D:\work\Gao\capesafe\ui\common.py")
t = P.read_text(encoding="utf-8")

if "cs-hero" not in t:
    # 在 CSS 里加页头样式
    t = t.replace('''hr { border-color: #e2ebf3; }''', '''.cs-hero {
  background: linear-gradient(120deg, #0b3d63 0%, #145a8a 55%, #f59e0b 140%);
  border-radius: 16px;
  padding: 18px 24px 16px 24px;
  margin: 4px 0 14px 0;
  box-shadow: 0 6px 18px rgba(11, 61, 99, 0.18);
}
.cs-hero h1 {
  color: #ffffff !important;
  margin: 0;
  font-size: 1.9rem;
  letter-spacing: 1px;
}
.cs-hero p {
  color: rgba(255,255,255,0.86);
  margin: 6px 0 0 0;
  font-size: 0.92rem;
}
.cs-badge {
  display: inline-block;
  background: rgba(255,255,255,0.18);
  color: #ffffff;
  border: 1px solid rgba(255,255,255,0.35);
  border-radius: 999px;
  padding: 2px 10px;
  font-size: 0.78rem;
  margin-right: 8px;
}

hr { border-color: #e2ebf3; }''', 1)
    P.write_text(t, encoding="utf-8", newline="\n")
    ast.parse(t)
    print("common.py 已加页头样式")
else:
    print("页头样式已存在")

# page_header 函数改为渲染渐变页头
P = Path(r"D:\work\Gao\capesafe\ui\common.py")
t = P.read_text(encoding="utf-8")
import re
m = re.search(r"def page_header\((.*?)\) -> None:\n(.*?)\n\n\n", t, re.S)
if m and "cs-hero" in t:
    body = m.group(0)
    if "cs-hero" not in body:
        new_body = '''def page_header(title: str, subtitle: str = "", badge: str = "") -> None:
    """页头：品牌色渐变条 + 标题 + 副标题 + 序号徽章。"""
    badge_html = f'<span class="cs-badge">{badge}</span>' if badge else ""
    st.markdown(
        f'<div class="cs-hero">{badge_html}<h1>{title}</h1>'
        f'<p>{subtitle}</p></div>',
        unsafe_allow_html=True,
    )


'''
        t = t.replace(body, new_body, 1)
        P.write_text(t, encoding="utf-8", newline="\n")
        ast.parse(t)
        print("page_header 已改为渐变页头")
