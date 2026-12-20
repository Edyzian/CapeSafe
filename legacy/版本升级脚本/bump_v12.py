"""升 v1.2：版本号、报告第 2 章、A/B 文档，同步到便携包。"""
from pathlib import Path
import shutil

proj = Path(r"D:\work\Gao\capesafe")
pkg = Path(r"D:\work\Gao\CapeSafe-Portable_v0.3")
deliver = Path(r"D:\work\Gao\交付")

# 1) 报告第 2 章进项目 docs
shutil.copy2(deliver / "报告" / "第2章_数据与方法.md", proj / "docs" / "报告" / "第2章_数据与方法.md")
shutil.copy2(deliver / "报告" / "研究报告_第2章_数据与方法.docx",
             proj / "docs" / "报告" / "研究报告_第2章_数据与方法.docx")
shutil.copy2(deliver / "v1.2变更说明.md", proj / "docs" / "v1.2变更说明.md")

# 2) 版本号
app = proj / "app.py"
text = app.read_text(encoding="utf-8-sig")
text = text.replace('APP_VERSION = "v1.1（2026-12-11 修正版）"',
                    'APP_VERSION = "v1.2（2026-12-11）"')
app.write_text(text, encoding="utf-8", newline="\n")

# 3) 同步项目到便携包（app/core/ui/docs）
shutil.copy2(app, pkg / "app" / "app.py")
for name in ("data.py", "cmems.py", "api.py", "risk.py", "route.py",
             "ships.py", "threshold.py", "sample.py", "geo.py", "__init__.py"):
    shutil.copy2(proj / "core" / name, pkg / "app" / "core" / name)
for f in (proj / "ui").glob("*.py"):
    shutil.copy2(f, pkg / "app" / "ui" / f.name)

# docs 全量同步（报告、数据验收、B算法、figs）
for name in ("报告", "数据验收", "B算法", "figs"):
    src_dir = proj / "docs" / name
    if src_dir.exists():
        shutil.copytree(src_dir, pkg / "app" / "docs" / name, dirs_exist_ok=True)

for cache in ("core", "ui"):
    shutil.rmtree(pkg / "app" / cache / "__pycache__", ignore_errors=True)

# 4) 使用说明
readme = pkg / "使用说明.txt"
t = readme.read_text(encoding="utf-8")
old = "v1.1（2026-12-11）：修复中文路径下 ③④ 页读不了 clean.nc 的问题"
new = ("v1.2（2026-12-11）：整合 A 组数据验收记录与 B 组算法文档/图；新增研究报告第 2 章（数据与方法）。\n"
       "v1.1（2026-12-11）：修复中文路径下 ③④ 页读不了 clean.nc 的问题")
assert old in t
readme.write_text(t.replace(old, new, 1), encoding="utf-8", newline="\r\n")

print("版本:", [l for l in app.read_text(encoding='utf-8').splitlines() if 'APP_VERSION' in l][0])
print("docs 同步完成")
