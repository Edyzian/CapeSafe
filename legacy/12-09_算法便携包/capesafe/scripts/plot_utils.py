# -*- coding: utf-8 -*-
"""绘图公共设置：中文字体、统一配色、保存。

Windows 下 matplotlib 默认字体不含中文，会显示成方框，所以这里先注册
微软雅黑/黑体；没有这些字体时（例如 Linux 服务器）退化为 DejaVu Sans，
图仍能出，只是中文标签会缺字。
"""

from __future__ import annotations

import os

import matplotlib

matplotlib.use("Agg")  # 服务器/无界面环境也能出图

import matplotlib.pyplot as plt  # noqa: E402
from matplotlib import font_manager  # noqa: E402

FONT_CANDIDATES = (
    r"C:\Windows\Fonts\msyh.ttc",      # 微软雅黑
    r"C:\Windows\Fonts\msyhbd.ttc",
    r"C:\Windows\Fonts\simhei.ttf",    # 黑体
    r"C:\Windows\Fonts\simsun.ttc",    # 宋体
    "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
    "/System/Library/Fonts/PingFang.ttc",
)

# 波高色标（蓝—青—黄—红），软件界面①用的就是这组颜色
SWH_CMAP = "turbo"
RISK_CMAP = "RdYlGn_r"
RISK_COLORS = ["#2ca25f", "#ffe08a", "#f58518", "#c0392b"]  # 低/中/高/极高


def setup_chinese_font(verbose: bool = False) -> str | None:
    """注册并启用中文字体，返回实际使用的字体名（找不到则返回 None）。"""
    for path in FONT_CANDIDATES:
        if os.path.exists(path):
            try:
                font_manager.fontManager.addfont(path)
                name = font_manager.FontProperties(fname=path).get_name()
            except Exception:  # pragma: no cover - 字体文件损坏等异常情况
                continue
            plt.rcParams["font.sans-serif"] = [name] + list(plt.rcParams["font.sans-serif"])
            plt.rcParams["axes.unicode_minus"] = False
            if verbose:
                print(f"[plot] 中文字体：{name} ({path})")
            return name
    if verbose:
        print("[plot] 未找到中文字体，中文标签可能显示为方框")
    return None


def savefig(fig, path: str, dpi: int = 150) -> str:
    """保存图片（自动建目录），返回路径。"""
    directory = os.path.dirname(os.path.abspath(path))
    if directory:
        os.makedirs(directory, exist_ok=True)
    fig.savefig(path, dpi=dpi, bbox_inches="tight", facecolor="white")
    return path


__all__ = ["setup_chinese_font", "savefig", "SWH_CMAP", "RISK_CMAP", "RISK_COLORS", "plt"]
