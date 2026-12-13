from __future__ import annotations

import math
from typing import List, Optional, Tuple


def calc_sma(prices: List[float], period: int) -> Optional[float]:
    if period <= 0 or len(prices) < period:
        return None
    window = prices[-period:]
    return sum(window) / period


def calc_rsi(prices: List[float], period: int = 14) -> Optional[float]:
    if period <= 0 or len(prices) < period + 1:
        return None
    gains = 0.0
    losses = 0.0
    for i in range(1, period + 1):
        diff = prices[i] - prices[i - 1]
        if diff >= 0:
            gains += diff
        else:
            losses -= diff

    avg_gain = gains / period
    avg_loss = losses / period

    for i in range(period + 1, len(prices)):
        diff = prices[i] - prices[i - 1]
        gain = diff if diff > 0 else 0.0
        loss = -diff if diff < 0 else 0.0
        avg_gain = (avg_gain * (period - 1) + gain) / period
        avg_loss = (avg_loss * (period - 1) + loss) / period

    if avg_loss == 0:
        return 100.0
    rs = avg_gain / avg_loss
    return round(100.0 - (100.0 / (1.0 + rs)), 2)


def calc_bollinger_bands(
    prices: List[float],
    period: int = 20,
    std_dev: float = 2.0,
) -> Optional[Tuple[float, float, float]]:
    """(하단, 중심, 상단) 튜플을 반환합니다."""
    if period <= 1 or len(prices) < period:
        return None
    window = prices[-period:]
    mid = sum(window) / period
    variance = sum((p - mid) ** 2 for p in window) / period
    sd = math.sqrt(variance)
    lower = mid - std_dev * sd
    upper = mid + std_dev * sd
    return (round(lower, 2), round(mid, 2), round(upper, 2))


def is_golden_cross(prices: List[float], short_period: int = 5, long_period: int = 20) -> bool:
    """단기 이평선이 장기 이평선 위에 위치(또는 직전 대비 상향 돌파)했는지 판별합니다."""
    if len(prices) < long_period + 1 or short_period >= long_period:
        return False
    prev_short = calc_sma(prices[:-1], short_period)
    prev_long = calc_sma(prices[:-1], long_period)
    cur_short = calc_sma(prices, short_period)
    cur_long = calc_sma(prices, long_period)
    if None in (prev_short, prev_long, cur_short, cur_long):
        return False
    return prev_short <= prev_long and cur_short > cur_long  # type: ignore[operator]


def is_dead_cross(prices: List[float], short_period: int = 5, long_period: int = 20) -> bool:
    """단기 이평선이 장기 이평선을 하향 돌파했는지 판별합니다."""
    if len(prices) < long_period + 1 or short_period >= long_period:
        return False
    prev_short = calc_sma(prices[:-1], short_period)
    prev_long = calc_sma(prices[:-1], long_period)
    cur_short = calc_sma(prices, short_period)
    cur_long = calc_sma(prices, long_period)
    if None in (prev_short, prev_long, cur_short, cur_long):
        return False
    return prev_short >= prev_long and cur_short < cur_long  # type: ignore[operator]
