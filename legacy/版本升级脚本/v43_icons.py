"""v4.3：内置 Material Symbols 字体，修复离线环境图标显示成原文的问题。"""
import shutil
from pathlib import Path
import ast

proj = Path(r"D:\work\Gao\capesafe")
static = proj / "static"
static.mkdir(exist_ok=True)

# 1) 字体复制到 static/
src_font = Path(r"D:\work\Gao\_fonts\google.woff2")
dst_font = static / "material-symbols-rounded.woff2"
shutil.copy2(src_font, dst_font)
print("字体已复制:", dst_font, "%.0f KB" % (dst_font.stat().st_size / 1024))

# 2) config.toml 开启静态文件服务
cfg = proj / ".streamlit" / "config.toml"
text = cfg.read_text(encoding="utf-8")
if "enableStaticServing" not in text:
    text = text.replace("[server]\n", "[server]\nenableStaticServing = true\n", 1)
    cfg.write_text(text, encoding="utf-8", newline="\n")
    print("config.toml：enableStaticServing=true")
else:
    print("config.toml 已有 enableStaticServing")

# 3) common.py：@font-face + 图标字体覆盖，移除箭头伪元素
P = proj / "ui" / "common.py"
t = P.read_text(encoding="utf-8")

if "material-symbols-rounded.woff2" not in t:
    face = '''
/* 内置 Material Symbols 字体（离线环境不再显示成 keyboard_double 之类原文） */
@font-face {
  font-family: "Material Symbols Rounded";
  font-style: normal;
  font-weight: 100 700;
  src: url("/static/material-symbols-rounded.woff2") format("woff2");
}
[class*="material-symbols"], [class*="material-icons"],
[data-testid="stIconMaterial"] {
  font-family: "Material Symbols Rounded", sans-serif !important;
  font-feature-settings: "liga";
  -webkit-font-feature-settings: "liga";
  font-variation-settings: "FILL" 0, "wght" 400, "GRAD" 0, "opsz" 24;
}

'''
    t = t.replace("<style>", "<style>\n" + face, 1)
    # 移除之前的箭头伪元素（字体修好后图标能正常显示）
    start = t.find('/* number_input 的步进按钮')
    if start != -1:
        end = t.find("hr { border-color: #e2ebf3; }", start)
        if end != -1:
            t = t[:start] + t[end:]
            print("已移除箭头伪元素 CSS")
    P.write_text(t, encoding="utf-8", newline="\n")
    ast.parse(t)
    print("common.py：@font-face 已加")
else:
    print("common.py 已有字体声明")
