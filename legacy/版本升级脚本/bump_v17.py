"""升 v1.7：去工具栏 + 拖动平移/滚轮缩放 + 框选自动填点 + 细化航线。"""
from pathlib import Path
import shutil

proj = Path(r"D:\work\Gao\capesafe")
pkg = Path(r"D:\work\Gao\CapeSafe-Portable_v0.3")

app = proj / "app.py"
text = app.read_text(encoding="utf-8-sig")
text = text.replace('APP_VERSION = "v1.6（2026-12-11）"',
                    'APP_VERSION = "v1.7（2026-12-11）"')
app.write_text(text, encoding="utf-8", newline="\n")

shutil.copy2(app, pkg / "app" / "app.py")
for name in ("data.py", "cmems.py", "api.py", "risk.py", "route.py",
             "ships.py", "threshold.py", "sample.py", "geo.py", "__init__.py"):
    shutil.copy2(proj / "core" / name, pkg / "app" / "core" / name)
for f in (proj / "ui").glob("*.py"):
    shutil.copy2(f, pkg / "app" / "ui" / f.name)
for cache in ("core", "ui"):
    shutil.rmtree(pkg / "app" / cache / "__pycache__", ignore_errors=True)

readme = pkg / "使用说明.txt"
t = readme.read_text(encoding="utf-8")
old = "v1.6（2026-12-11）：航线用样条平滑（320 节点，曲线更圆润）"
new = ("v1.7（2026-12-11）：去掉图上的 Plotly 工具栏；左键拖动平移、滚轮缩放；框选后自动加入途径点；"
       "开普敦→伊丽莎白港细化到 6 个途径点（7 段）。\n"
       "v1.6（2026-12-11）：航线用样条平滑（320 节点，曲线更圆润）")
assert old in t
readme.write_text(t.replace(old, new, 1), encoding="utf-8", newline="\r\n")
print("版本:", [l for l in app.read_text(encoding='utf-8').splitlines() if 'APP_VERSION' in l][0])
