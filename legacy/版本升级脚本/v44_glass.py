"""v4.4：参考现代数据看板 UI——玻璃拟态卡片、渐变背景、等宽数字、Bento 主卡。"""
from pathlib import Path
import ast

P = Path(r"D:\work\Gao\capesafe\ui\common.py")
t = P.read_text(encoding="utf-8")

OLD_HERO = """/* 指标卡片 */
[data-testid="stMetric"] {
  background: #ffffff;
  border: 1px solid var(--cs-line);
  border-radius: 12px;
  padding: 12px 16px;
  box-shadow: 0 2px 8px rgba(11, 61, 99, 0.06);
}
[data-testid="stMetricLabel"] { color: #5b7a99; }
[data-testid="stMetricValue"] { color: var(--cs-navy); font-weight: 600; }"""

NEW_HERO = """/* 页面背景：柔和径向渐变 + 网格纹理（参考气象看板） */
.stApp {
  background:
    radial-gradient(1200px 600px at 8% -10%, rgba(20, 90, 138, 0.10), transparent 60%),
    radial-gradient(900px 500px at 100% 0%, rgba(245, 158, 11, 0.08), transparent 55%),
    linear-gradient(180deg, #f6f9fc 0%, #f2f7fb 100%);
}

/* 指标卡片：玻璃拟态 + 等宽数字（参考 SaaS Bento 布局） */
[data-testid="stMetric"] {
  background: rgba(255, 255, 255, 0.72);
  backdrop-filter: blur(10px);
  -webkit-backdrop-filter: blur(10px);
  border: 1px solid rgba(255, 255, 255, 0.85);
  border-radius: 14px;
  padding: 14px 18px;
  box-shadow:
    0 1px 2px rgba(11, 61, 99, 0.04),
    0 8px 24px rgba(11, 61, 99, 0.08);
  transition: transform 140ms ease, box-shadow 140ms ease;
}
[data-testid="stMetric"]:hover {
  transform: translateY(-2px);
  box-shadow:
    0 2px 4px rgba(11, 61, 99, 0.06),
    0 14px 34px rgba(11, 61, 99, 0.12);
}
[data-testid="stMetric"]:first-of-type {
  background: linear-gradient(140deg, #0b3d63 0%, #145a8a 100%);
  border-color: rgba(255, 255, 255, 0.15);
}
[data-testid="stMetric"]:first-of-type [data-testid="stMetricLabel"] { color: rgba(255,255,255,0.78); }
[data-testid="stMetric"]:first-of-type [data-testid="stMetricValue"] { color: #ffffff; }
[data-testid="stMetricLabel"] {
  color: #5b7a99;
  font-size: 0.82rem;
  letter-spacing: 0.3px;
}
[data-testid="stMetricValue"] {
  color: var(--cs-navy);
  font-weight: 700;
  font-variant-numeric: tabular-nums;
  letter-spacing: 0.4px;
}

/* 图表容器：白卡片包裹 */
[data-testid="stPlotlyChart"] {
  background: rgba(255, 255, 255, 0.82);
  border: 1px solid rgba(255, 255, 255, 0.9);
  border-radius: 16px;
  padding: 10px 8px 4px 8px;
  box-shadow: 0 6px 22px rgba(11, 61, 99, 0.07);
}

/* 滚动条 */
::-webkit-scrollbar { width: 8px; height: 8px; }
::-webkit-scrollbar-track { background: transparent; }
::-webkit-scrollbar-thumb {
  background: rgba(11, 61, 99, 0.18);
  border-radius: 8px;
}
::-webkit-scrollbar-thumb:hover { background: rgba(11, 61, 99, 0.32); }"""

if OLD_HERO in t:
    t = t.replace(OLD_HERO, NEW_HERO, 1)
    P.write_text(t, encoding="utf-8", newline="\n")
    ast.parse(t)
    print("metric 卡片已玻璃拟态化 + 图表卡片化")
else:
    print("未找到旧 metric CSS，检查当前内容")
