# CapeSafe v7.0 截图索引

三主题 × 六屏（总览、海况、极端、航线、船型、事件新闻），1600×1000 视口截图（`*_viewport.png`）与整页截图（`*_full.png`）。

| 主题 | 总览 | 海况 | 极端 | 航线 | 船型 | 新闻 |
|---|---|---|---|---|---|---|
| 晴海 Aegean | aegean_home_* | aegean_map_* | aegean_extreme_* | aegean_route_* | aegean_compare_* | aegean_news_* |
| 夜航 Abyss | abyss_home_* | abyss_map_* | abyss_extreme_* | abyss_route_* | abyss_compare_* | abyss_news_* |
| 图志 Atlas | atlas_home_* | atlas_map_* | atlas_extreme_* | atlas_route_* | atlas_compare_* | atlas_news_* |

- 固定 0–8 标准色标：① 有效波高 0–8 m（周期为指数 0–8，8≙20 s；波向为 Hs 0–8 底图+箭头）；② 有效波高 0–8 m + P95 阈值打点；③④ 风险标度 R×8 → 0–8。
- 总览三板与四入口、③ P95 深链（`?page=route&stat=p95`）与默认 mean 的 0.715 / 0.474 口径已对齐。
- 截图由 Playwright 在 8501/8511/8512 三主题服务上采集；QA 报告见工作区 `_work/screens/final/qa_*.json`。
