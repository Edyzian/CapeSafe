# -*- coding: utf-8 -*-
"""页面④：船型对比（界面壳，算法 12-12 联调）。

本页最终要做的事：同一时刻、同一海域（或同一航线）下并列三种船型的风险，
回答“同样的浪，哪类船更危险”。算法由 B 组 ``core/api.py`` 的
``compare_ships`` / ``ship_table`` 提供，风险指数本身在 ``core.risk.risk_index``。
"""

from __future__ import annotations

from ui.common import pending_page


def render() -> None:
    """页面入口：当前仅展示页面目标与接口约定。"""
    pending_page(
        badge="④",
        title="船型对比",
        subtitle="同一海况下集装箱船 / 散货船 / 油轮的风险并列对比与船型参数表。",
        due="12 月 12 日",
        planned=[
            "船型参数表：总长、型宽、吃水、设计航速、脆弱度与指标权重",
            "面尺度对比：三种船型的面平均/最大风险、高风险以上面积占比",
            "沿程对比：同一条航线上三种船型的风险曲线叠加",
            "结论摘要：中文一句话说明哪种船型在该海况下风险最高",
        ],
        interfaces=[
            (
                "compare_ships",
                "api.compare_ships(year, month, lon1=None, lat1=None, lon2=None, lat2=None, speed_kn=None, stat=\"mean\")",
                "三船型对比表 + 各船型风险场 + 沿程剖面",
            ),
            (
                "ship_table",
                "api.ship_table()",
                "三种船型的参数表（可直接 st.dataframe）",
            ),
            (
                "risk_index",
                "core.risk.risk_index(hs, steep, wind, ship=...)",
                "单点风险指数 R∈[0,1]，供其他模块复用",
            ),
        ],
        contract=(
            "from core import api\n"
            "\n"
            "table = api.ship_table()                    # 船型参数表\n"
            "result = api.compare_ships(2025, 7)         # 面尺度三船型对比\n"
            "result[\"rows\"]                              # 每条船一行\n"
            "result[\"text\"]                              # 中文小结"
        ),
        tip=(
            "口径：R = clip(脆弱度 × (0.50H′ + 0.30s′ + 0.20U′), 0, 1)；"
            "数据包暂无风场时按两因素重归一化，严禁把缺测风当 0。"
        ),
    )
