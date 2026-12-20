"""升 v1.4：③ 页航线途径点（曲线航线），同步便携包。"""
from pathlib import Path
import shutil

proj = Path(r"D:\work\Gao\capesafe")
pkg = Path(r"D:\work\Gao\CapeSafe-Portable_v0.3")

app = proj / "app.py"
text = app.read_text(encoding="utf-8-sig")
text = text.replace('APP_VERSION = "v1.3（2026-12-11）"',
                    'APP_VERSION = "v1.4（2026-12-11）"')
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
old = "v1.3（2026-12-11）：修复近岸航线（如开普敦→伊丽莎白港）因风险全为 NaN 导致的页面崩溃"
new = ("v1.4（2026-12-11）：③ 页新增「航线途径点」表格（最多 5 个），航线分段连接、图上呈折线/曲线；\n"
       "    起终点仍支持预设/自定义。\n"
       "v1.3（2026-12-11）：修复近岸航线（如开普敦→伊丽莎白港）因风险全为 NaN 导致的页面崩溃")
assert old in t
readme.write_text(t.replace(old, new, 1), encoding="utf-8", newline="\r\n")
print("版本:", [l for l in app.read_text(encoding='utf-8').splitlines() if 'APP_VERSION' in l][0])
print("同步完成")
