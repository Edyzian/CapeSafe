"""升 v2.7：② 页背景 go.Image 像素渲染（贴合海岸线）。"""
from pathlib import Path
import shutil

proj = Path(r"D:\work\Gao\capesafe")
pkg = Path(r"D:\work\Gao\CapeSafe-Portable_v0.3")

app = proj / "app.py"
text = app.read_text(encoding="utf-8-sig")
text = text.replace('APP_VERSION = "v2.6（2026-12-12）"',
                    'APP_VERSION = "v2.7（2026-12-12）"')
app.write_text(text, encoding="utf-8", newline="\n")

shutil.copy2(app, pkg / "app" / "app.py")
for name in ("data.py", "cmems.py", "api.py", "risk.py", "route.py",
             "ships.py", "threshold.py", "sample.py", "geo.py", "__init__.py"):
    shutil.copy2(proj / "core" / name, pkg / "app" / "core" / name)
for f in (proj / "ui").glob("*.py"):
    shutil.copy2(f, pkg / "app" / "ui" / f.name)
# 新掩膜数据
shutil.copy2(proj / "data" / "geo" / "land_mask_0.02.npz",
             pkg / "app" / "data" / "geo" / "land_mask_0.02.npz")
for cache in ("core", "ui"):
    shutil.rmtree(pkg / "app" / cache / "__pycache__", ignore_errors=True)

readme = pkg / "使用说明.txt"
t = readme.read_text(encoding="utf-8")
old = "v2.6（2026-12-12）：② 页「极端区」切换按钮"
new = ("v2.7（2026-12-12）：② 页背景场改用 0.02° 像素渲染（go.Image + 高分辨率陆海掩膜），色块边缘贴合海岸线。\n"
       "v2.6（2026-12-12）：② 页「极端区」切换按钮")
assert old in t
readme.write_text(t.replace(old, new, 1), encoding="utf-8", newline="\r\n")
print("版本:", [l for l in app.read_text(encoding='utf-8').splitlines() if 'APP_VERSION' in l][0])
