# -*- coding: utf-8 -*-
"""CapeSafe 核心层。

- :mod:`core.data`：A 组数据和界面之间的读盘接口（``load_field`` 等）
- :mod:`core.geo`：离线世界地图底图（Natural Earth 110m topojson 解码）
- :mod:`core.cmems`：B 组算法接口 → ``core.data`` 的数据适配层（含 ERA5 风场）
- :mod:`core.threshold` / ``core.risk`` / ``core.ships`` / ``core.route``：B 组算法
- :mod:`core.api`：B 组算法接口层（四页共用，返回纯 Python 字典）
- :mod:`core.sample`：B 组合成样本（仅单元测试用，禁止进入研究结果）

本包不依赖 Streamlit，可以被脚本或单元测试单独调用。
"""

from . import data, geo

__all__ = ["data", "geo"]
