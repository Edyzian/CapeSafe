"""升 v2.1：事故表内嵌来源链接。"""
from pathlib import Path
import shutil

proj = Path(r"D:\work\Gao\capesafe")
pkg = Path(r"D:\work\Gao\CapeSafe-Portable_v0.3")

app = proj / "app.py"
text = app.read_text(encoding="utf-8-sig")
text = text.replace('APP_VERSION = "v2.0（2026-12-12）"',
                    'APP_VERSION = "v2.1（2026-12-12）"')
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
old = "v2.0（2026-12-12）：③ 航线风险页新增「历史航运事故（2016 年以来）」板块"
new = ("v2.1（2026-12-12）：事故表内嵌「来源链接」列，点击“打开”直接跳转原始来源。\n"
       "v2.0（2026-12-12）：③ 航线风险页新增「历史航运事故（2016 年以来）」板块")
assert old in t
readme.write_text(t.replace(old, new, 1), encoding="utf-8", newline="\r\n")
print("版本:", [l for l in app.read_text(encoding='utf-8').splitlines() if 'APP_VERSION' in l][0])
