# -*- coding: utf-8 -*-
"""极端海况识别模型（纯计算，不依赖 Streamlit）。

从原 ``page_extreme`` 中抽出的公共部分，供 ② 极端识别页与总览“三板”共用，
保证两处的阈值口径、连通事件编号和事件数据完全一致：

* 阈值：**当前月月平均有效波高场**在有效海域上的空间分位（P95 / P99）；
* 事件：极端格点按 8 邻域连通区编号；
* 说明：这里只用于界面识别演示；逐格点完整时间轴 P95/P99 在
  ``core.api.month_extreme`` 中保留，本页不启用。
"""

from __future__ import annotations

from dataclasses import dataclass
from urllib.parse import quote_plus

import numpy as np

YEAR_MIN, YEAR_MAX = 2016, 2025
DEFAULT_YEAR, DEFAULT_MONTH = 2025, 1
DEFAULT_LEVEL = "P95"
QUANTILE_BY_LEVEL = {"P95": 0.95, "P99": 0.99}

#: 极端区叠加色（与 0–8 标准色阶高值端一致）
EXTREME_COLOR = "#D83A2E"
DATA_PRODUCT_URL = (
    "https://data.marine.copernicus.eu/product/"
    "GLOBAL_MULTIYEAR_WAV_001_032/description"
)


@dataclass(frozen=True)
class ExtremeEvent:
    """一个连通极端事件的地理和波高摘要。"""

    event_id: int
    cells: int
    peak_swh: float
    mean_swh: float
    center_lon: float
    center_lat: float
    peak_lon: float
    peak_lat: float
    lon_min: float
    lon_max: float
    lat_min: float
    lat_max: float


@dataclass(frozen=True)
class ExtremeField:
    """一次极端识别结果：阈值、掩膜、事件编号和事件摘要。"""

    threshold: float
    mask: np.ndarray
    labels: np.ndarray
    sizes: tuple[int, ...]
    events: tuple[ExtremeEvent, ...]

    @property
    def event_count(self) -> int:
        """连通极端区的数量，即页面展示的事件计数。"""
        return len(self.sizes)


@dataclass(frozen=True)
class NewsSelection:
    """从红区点击选中的事件，用于弹窗、右侧新闻与独立新闻页面。"""

    year: int
    month: int
    level: str
    threshold: float
    event_count: int
    event: ExtremeEvent
    links: tuple[tuple[str, str], ...]


def label_events(mask: np.ndarray) -> tuple[np.ndarray, tuple[int, ...]]:
    """用 8 邻域把极端格点标成连通事件，返回编号图和每个事件的格点数。"""
    height, width = mask.shape
    labels = np.zeros((height, width), dtype=np.int32)
    sizes: list[int] = []

    for start_row, start_col in np.argwhere(mask):
        row, col = int(start_row), int(start_col)
        if labels[row, col] != 0:
            continue

        event_id = len(sizes) + 1
        labels[row, col] = event_id
        pending = [(row, col)]
        size = 0
        while pending:
            current_row, current_col = pending.pop()
            size += 1
            for delta_row in (-1, 0, 1):
                for delta_col in (-1, 0, 1):
                    if delta_row == 0 and delta_col == 0:
                        continue
                    next_row = current_row + delta_row
                    next_col = current_col + delta_col
                    if (
                        0 <= next_row < height
                        and 0 <= next_col < width
                        and mask[next_row, next_col]
                        and labels[next_row, next_col] == 0
                    ):
                        labels[next_row, next_col] = event_id
                        pending.append((next_row, next_col))
        sizes.append(size)

    return labels, tuple(sizes)


def summarize_events(
    labels: np.ndarray,
    sizes: tuple[int, ...],
    lat: np.ndarray,
    lon: np.ndarray,
    values: np.ndarray,
) -> tuple[ExtremeEvent, ...]:
    """把每个连通事件压缩成可展示、可点击的摘要。"""
    events: list[ExtremeEvent] = []
    for event_id, size in enumerate(sizes, start=1):
        rows, cols = np.where(labels == event_id)
        event_values = values[rows, cols]
        peak_index = int(np.argmax(event_values))
        events.append(
            ExtremeEvent(
                event_id=event_id,
                cells=size,
                peak_swh=float(event_values[peak_index]),
                mean_swh=float(np.mean(event_values)),
                center_lon=float(np.mean(lon[cols])),
                center_lat=float(np.mean(lat[rows])),
                peak_lon=float(lon[cols[peak_index]]),
                peak_lat=float(lat[rows[peak_index]]),
                lon_min=float(np.min(lon[cols])),
                lon_max=float(np.max(lon[cols])),
                lat_min=float(np.min(lat[rows])),
                lat_max=float(np.max(lat[rows])),
            )
        )
    return tuple(events)


def detect_extremes(
    values: np.ndarray,
    lat: np.ndarray,
    lon: np.ndarray,
    quantile: float,
) -> ExtremeField:
    """按有效海域的空间分位阈值识别极端格点，并做连通事件标记。"""
    finite = np.isfinite(values)
    if not finite.any():
        raise ValueError("该年月没有可用的有效波高数据")

    threshold = float(np.nanquantile(values, quantile))
    mask = finite & (values >= threshold)
    labels, sizes = label_events(mask)
    events = summarize_events(labels, sizes, lat, lon, values)
    return ExtremeField(
        threshold=threshold,
        mask=mask,
        labels=labels,
        sizes=sizes,
        events=events,
    )


def news_links(year: int, month: int) -> tuple[tuple[str, str], ...]:
    """生成按年月检索的外部新闻链接（不伪造具体报道）。"""
    chinese_query = quote_plus(f"好望角 极端海浪 {year}年{month}月")
    shipping_query = quote_plus(f"好望角 大浪 航运 {year}年{month}月")
    english_query = quote_plus(f"Cape of Good Hope extreme waves {year}-{month:02d}")
    return (
        (
            f"Bing 新闻检索：好望角极端海浪 {year} 年 {month} 月",
            f"https://www.bing.com/news/search?q={chinese_query}",
        ),
        (
            f"Bing 网页检索：Cape of Good Hope extreme waves {year}-{month:02d}",
            f"https://www.bing.com/search?q={english_query}",
        ),
        (
            f"百度检索：好望角大浪与航运 {year} 年 {month} 月",
            f"https://www.baidu.com/s?wd={shipping_query}",
        ),
    )


# 兼容旧接口命名（原 page_extreme 中的私有函数）
_label_events = label_events
_summarize_events = summarize_events
_detect_extremes = detect_extremes
_news_links = news_links
