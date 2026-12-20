"""升 v1.6：航线平滑 + 坐标范围标注 + 框选取点。"""
from pathlib import Path
import shutil

proj = Path(r"D:\work\Gao\capesafe")
pkg = Path(r"D:\work\Gao\CapeSafe-Portable_v0.3")

app = proj / "app.py"
text = app.read_text(encoding="utf-8-sig")
text = text.replace('APP_VERSION = "v1.5（2026-12-11）"',
                    'APP_VERSION = "v1.6（2026-12-11）"')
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
old = "v1.5（2026-12-11）：修复途径点经度被钳到 -28 的问题"
new = ("v1.6（2026-12-11）：航线用样条平滑（320 节点，曲线更圆润）；坐标输入处标注范围；"
       "地图上拖框可取框中心作为途径点（框选 + 表格两种方式并存）。\n"
       "v1.5（2026-12-11）：修复途径点经度被钳到 -28 的问题")
assert old in t
readme.write_text(t.replace(old, new, 1), encoding="utf-8", newline="\r\n")
print("版本:", [l for l in app.read_text(encoding='utf-8').splitlines() if 'APP_VERSION' in l][0])
