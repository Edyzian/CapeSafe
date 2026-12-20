"""v4.2：number_input 按钮改箭头样式 + colorbar 收窄 0—8 m。"""
from pathlib import Path
import ast

# ---------- 1) 箭头按钮 CSS ----------
P = Path(r"D:\work\Gao\capesafe\ui\common.py")
t = P.read_text(encoding="utf-8")

if "stNumberInputStepUp" not in t:
    css_add = '''
/* number_input 的步进按钮：离线环境 Material Icons 字体加载不到，
   会显示成 "keyboard_double_arrow_left" 之类的原文，这里换成箭头字符 */
[data-testid="stNumberInputStepDown"] button,
[data-testid="stNumberInputStepUp"] button,
.stNumberInput button {
  font-size: 0 !important;
  position: relative;
  min-width: 2rem;
}
[data-testid="stNumberInputStepDown"] button::before {
  content: "\\25BC";  /* ▼ */
  position: absolute;
  inset: 0;
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 0.72rem;
  color: #0b3d63;
}
[data-testid="stNumberInputStepUp"] button::before {
  content: "\\25B2";  /* ▲ */
  position: absolute;
  inset: 0;
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 0.72rem;
  color: #0b3d63;
}
/* 兜底：未识别到 testid 时，两个按钮都只显示一个三角 */
.stNumberInput button::before {
  content: "\\25B2";
  position: absolute;
  inset: 0;
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 0.72rem;
  color: #0b3d63;
}

hr { border-color: #e2ebf3; }'''
    t = t.replace("hr { border-color: #e2ebf3; }", css_add, 1)
    P.write_text(t, encoding="utf-8", newline="\n")
    ast.parse(t)
    print("common.py：箭头按钮 CSS 已加")
else:
    print("箭头按钮 CSS 已存在")

# ---------- 2) colorbar 收窄 0—8 m ----------
P = Path(r"D:\work\Gao\capesafe\ui\page_map.py")
t = P.read_text(encoding="utf-8")
t = t.replace('"swh": (0.0, 10.0),   # 有效波高 m', '"swh": (0.0, 8.0),    # 有效波高 m（收窄让颜色更亮，仍跨月可比）', 1)
P.write_text(t, encoding="utf-8", newline="\n")
ast.parse(t)
print("① 页 swh 固定范围 → 0—8 m")

P = Path(r"D:\work\Gao\capesafe\ui\page_extreme.py")
t = P.read_text(encoding="utf-8")
t = t.replace("        vmin=0.0,\n        vmax=10.0,", "        vmin=0.0,\n        vmax=8.0,", 1)
P.write_text(t, encoding="utf-8", newline="\n")
ast.parse(t)
print("② 页固定范围 → 0—8 m")
