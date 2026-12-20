"""升 v2.3：清理冗余 + 测试结论 + 注释确认。"""
from pathlib import Path
import shutil

proj = Path(r"D:\work\Gao\capesafe")
pkg = Path(r"D:\work\Gao\CapeSafe-Portable_v0.3")

app = proj / "app.py"
text = app.read_text(encoding="utf-8-sig")
text = text.replace('APP_VERSION = "v2.2（2026-12-12）"',
                    'APP_VERSION = "v2.3（2026-12-12）"')
app.write_text(text, encoding="utf-8", newline="\n")

shutil.copy2(app, pkg / "app" / "app.py")
for name in ("data.py", "cmems.py", "api.py", "risk.py", "route.py",
             "ships.py", "threshold.py", "sample.py", "geo.py", "__init__.py"):
    shutil.copy2(proj / "core" / name, pkg / "app" / "core" / name)
for f in (proj / "ui").glob("*.py"):
    shutil.copy2(f, pkg / "app" / "ui" / f.name)

for name in ("报告", "数据验收", "B算法", "figs", "reference"):
    src_dir = proj / "docs" / name
    if src_dir.exists():
        shutil.copytree(src_dir, pkg / "app" / "docs" / name, dirs_exist_ok=True)

for cache in ("core", "ui"):
    shutil.rmtree(pkg / "app" / cache / "__pycache__", ignore_errors=True)
# 便携包内也不保留旧下载脚本（若存在）
old_script = pkg / "app" / "era5_download.py"
if old_script.is_file():
    old_script.unlink()

readme = pkg / "使用说明.txt"
t = readme.read_text(encoding="utf-8")
old = "v2.2（2026-12-12）：整合 A 组数据核对记录"
new = ("v2.3（2026-12-12）：两轮真实鼠标操作测试 37 项全通过；清理冗余（旧下载脚本移入 docs/reference），__pycache__ 清理。\n"
       "v2.2（2026-12-12）：整合 A 组数据核对记录")
assert old in t
readme.write_text(t.replace(old, new, 1), encoding="utf-8", newline="\r\n")
print("版本:", [l for l in app.read_text(encoding='utf-8').splitlines() if 'APP_VERSION' in l][0])
