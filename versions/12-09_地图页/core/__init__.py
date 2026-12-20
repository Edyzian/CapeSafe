# -*- coding: utf-8 -*-
"""CapeSafe 核心层。

- :mod:`core.data`：A 组数据和界面之间的读盘接口（``load_field`` 等）
- :mod:`core.geo`：离线世界地图底图（Natural Earth 110m topojson 解码）
- :mod:`core.api`：B 组算法接口层（12-10 起接入，当前尚未放入）

本包不依赖 Streamlit，可以被脚本或单元测试单独调用。
"""

from . import data, geo

__all__ = ["data", "geo"]
