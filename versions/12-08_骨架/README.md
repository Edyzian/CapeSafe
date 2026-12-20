# CapeSafe 应用骨架（v0.1 · 2026-12-08）

挑战杯 2026「好望角海域极端海浪智能识别与航行风险预警系统」的**界面骨架**。
本版只做一件事：**四个功能页能切换，各页返回占位文字**，数据与算法按排期接入。

---

## 运行

```bash
pip install streamlit
streamlit run app.py
```

本版不依赖 numpy / xarray / netCDF4，也不需要数据文件，装 Streamlit 即可跑通四个页面。

> ⚠️ 不能用 `python app.py` 直接运行（Streamlit 应用）。

---

## 目录

```
CapeSafe_骨架/
├─ app.py              # 入口：侧边栏四页切换
├─ ui/
│  ├─ common.py        # 统一页头与占位版式
│  ├─ page_map.py      # ① 海况监测（占位）
│  ├─ page_extreme.py  # ② 极端海况识别（占位）
│  ├─ page_route.py    # ③ 航线风险（占位）
│  └─ page_compare.py  # ④ 船型对比（占位）
├─ 接口清单.md          # 四页 ↔ 数据/算法接口冻结表（12-08 发给全队）
└─ requirements.txt
```

---

## 四页与排期

| 页 | 名称 | 本版状态 | 接入日 | 依赖 |
|---|---|---|---|---|
| ① | 海况监测 | 占位 | 12-09 | A 组 `load_field` |
| ② | 极端海况识别 | 占位 | 12-10 | B 组 P95/P99 阈值掩膜 |
| ③ | 航线风险 | 占位 | 12-11 | B 组 `route_profile` |
| ④ | 船型对比 | 占位 | 12-12 | B 组 `risk_index` |

接口签名、返回字段、数据口径见 [接口清单.md](接口清单.md)。
