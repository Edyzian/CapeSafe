"""把项目升到 v1.1 并同步到便携包。"""
from pathlib import Path
import shutil

proj = Path(r"D:\work\Gao\capesafe")
pkg = Path(r"D:\work\Gao\CapeSafe-Portable_v0.3")

# 1) 版本号
app = proj / "app.py"
text = app.read_text(encoding="utf-8-sig")
text = text.replace('APP_VERSION = "v1.0（2026-12-10 正式版）"',
                    'APP_VERSION = "v1.1（2026-12-11 修正版）"')
app.write_text(text, encoding="utf-8", newline="\n")

# 2) 同步代码到便携包
shutil.copy2(proj / "app.py", pkg / "app" / "app.py")
for name in ("data.py", "cmems.py", "api.py", "risk.py", "route.py",
             "ships.py", "threshold.py", "sample.py", "geo.py", "__init__.py"):
    shutil.copy2(proj / "core" / name, pkg / "app" / "core" / name)
for f in (proj / "ui").glob("*.py"):
    shutil.copy2(f, pkg / "app" / "ui" / f.name)

for cache in ("core", "ui"):
    shutil.rmtree(pkg / "app" / cache / "__pycache__", ignore_errors=True)

# 3) 使用说明版本记录
readme = pkg / "使用说明.txt"
t = readme.read_text(encoding="utf-8")
old = "v1.0（2026-12-10 正式版）：整合 A/B/C 12/10 成果与全部修正"
new = ("v1.1（2026-12-11）：修复中文路径下 ③④ 页读不了 clean.nc 的问题（netCDF4 不支持非 ASCII 路径，\n"
       "    已改为自动转存英文副本并缓存）；解压到中文目录（如桌面“免安装”）也能正常出图。\n"
       "v1.0（2026-12-10 正式版）：整合 A/B/C 12/10 成果与全部修正")
assert old in t
readme.write_text(t.replace(old, new, 1), encoding="utf-8", newline="\r\n")

print("版本:", [l for l in app.read_text(encoding='utf-8').splitlines() if 'APP_VERSION' in l][0])
print("同步完成")
