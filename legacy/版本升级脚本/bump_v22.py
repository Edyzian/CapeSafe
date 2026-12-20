"""升 v2.2：整合 A/B 12/12-13 成果 + 报告第 3 章。"""
from pathlib import Path
import shutil

proj = Path(r"D:\work\Gao\capesafe")
pkg = Path(r"D:\work\Gao\CapeSafe-Portable_v0.3")
deliver = Path(r"D:\work\Gao\交付")

# 报告第 3 章进项目 docs
shutil.copy2(deliver / "报告" / "第3章_系统设计.md", proj / "docs" / "报告" / "第3章_系统设计.md")
shutil.copy2(deliver / "报告" / "研究报告_第3章_系统设计.docx",
             proj / "docs" / "报告" / "研究报告_第3章_系统设计.docx")

app = proj / "app.py"
text = app.read_text(encoding="utf-8-sig")
text = text.replace('APP_VERSION = "v2.1（2026-12-12）"',
                    'APP_VERSION = "v2.2（2026-12-12）"')
app.write_text(text, encoding="utf-8", newline="\n")

shutil.copy2(app, pkg / "app" / "app.py")
for name in ("data.py", "cmems.py", "api.py", "risk.py", "route.py",
             "ships.py", "threshold.py", "sample.py", "geo.py", "__init__.py"):
    shutil.copy2(proj / "core" / name, pkg / "app" / "core" / name)
for f in (proj / "ui").glob("*.py"):
    shutil.copy2(f, pkg / "app" / "ui" / f.name)

# docs 全量同步
for name in ("报告", "数据验收", "B算法", "figs"):
    src_dir = proj / "docs" / name
    if src_dir.exists():
        shutil.copytree(src_dir, pkg / "app" / "docs" / name, dirs_exist_ok=True)

for cache in ("core", "ui"):
    shutil.rmtree(pkg / "app" / cache / "__pycache__", ignore_errors=True)

readme = pkg / "使用说明.txt"
t = readme.read_text(encoding="utf-8")
old = "v2.1（2026-12-12）：事故表内嵌「来源链接」列"
new = ("v2.2（2026-12-12）：整合 A 组数据核对记录/字段清单/数据说明、B 组正式算例与算法冻结材料；新增研究报告第 3 章（系统设计）。\n"
       "v2.1（2026-12-12）：事故表内嵌「来源链接」列")
assert old in t
readme.write_text(t.replace(old, new, 1), encoding="utf-8", newline="\r\n")
print("版本:", [l for l in app.read_text(encoding='utf-8').splitlines() if 'APP_VERSION' in l][0])
print("docs 同步完成")
