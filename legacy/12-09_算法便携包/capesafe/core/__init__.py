# -*- coding: utf-8 -*-
"""CapeSafe 核心算法包（B 组负责的算法模块与接口）。

模块清单
--------
* :mod:`core.threshold` —— 逐格点 P95/P99 阈值与极端海况布尔掩膜
* :mod:`core.risk`      —— 多因子归一化加权 + 船型权重 → 0—1 风险指数
* :mod:`core.ships`     —— 三种船型参数与船舶遭遇周期（含 Tm02→Tp 近似）
* :mod:`core.route`     —— 航线离散、沿程风险剖面
* :mod:`core.cmems`     —— 真实 CMEMS WAVERYS 数据访问层（v0.2 新增）
* :mod:`core.api`       —— Streamlit 界面调用的算法接口层（v0.2 新增）
* :mod:`core.sample`    —— 无真实数据时的合成样本场（禁止用于研究结果）

说明
----
本包不在这里 import 子模块，避免某个可选依赖（如 xarray/h5py）缺失时整包不可用。
使用方按需 ``from core.threshold import calc_threshold`` 方式导入即可。
"""

__all__ = ["threshold", "risk", "ships", "route", "cmems", "api", "sample"]
__version__ = "0.3.0"
