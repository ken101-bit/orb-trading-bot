"""
Core strategy logic: builds the 5M opening range, then watches 1M closes
for a confirmed breakout. Pure logic, no I/O — easy to unit test and
backtest independently of the live Rithmic connection.
"""

from dataclasses import dataclass
from datetime import datetime, time
from enum import Enum, auto
from typing import Optional

from config import StrategyConfig


class Direction(Enum):
    LONG = auto()
    SHORT = auto()


@dataclass
class Bar:
    timestamp: datetime
    open: float
    high: float
    low: float
    close: float


@dataclass
class OpeningRange:
    high: float
    low: float
    bars_seen: int = 1

    def update(self, bar: Bar) -> None:
        self.high = max(self.high, bar.high)
        self.low = min(self.low, bar.low)
        self.bars_seen += 1


@dataclass
class Signal:
    direction: Direction
    entry_price: float
    stop_price: float
    target_price: float
    timestamp: datetime


class ORBStrategy:
    """
    Feed it 5M bars via on_5m_bar() to build the opening range, and 1M
    bars via on_1m_bar() to check for a confirmed breakout close.
    Emits at most one Signal per session (one-shot per day by design —
    see config.max_daily_trades for the account-level version of this).
    """

    def __init__(self, cfg: StrategyConfig):
        self.cfg = cfg
        self.opening_range: Optional[OpeningRange] = None
        self.session_date: Optional[datetime.date] = None
        self.triggered_today: bool = False

    def _is_new_session(self, ts: datetime) -> bool:
        return self.session_date != ts.date()

    def _within_or_window(self, ts: datetime) -> bool:
        return self.opening_range is not None and self.opening_range.bars_seen <= self.cfg.or_bars

    def reset_for_new_session(self, ts: datetime) -> None:
        self.session_date = ts.date()
        self.opening_range = None
        self.triggered_today = False

    def on_5m_bar(self, bar: Bar) -> None:
        if self._is_new_session(bar.timestamp):
            self.reset_for_new_session(bar.timestamp)

        # Only build the OR from bars at/after the session open time
        if bar.timestamp.time() < self.cfg.session_open:
            return

        if self.opening_range is None:
            self.opening_range = OpeningRange(high=bar.high, low=bar.low, bars_seen=1)
        elif self.opening_range.bars_seen < self.cfg.or_bars:
            self.opening_range.update(bar)

    def on_1m_bar(self, bar: Bar) -> Optional[Signal]:
        if self.opening_range is None or self.triggered_today:
            return None

        # Only take entries within the configured entry window
        if not (self.cfg.session_open <= bar.timestamp.time() <= self.cfg.session_close):
            return None

        # OR must be fully formed before we look for a breakout
        if self.opening_range.bars_seen < self.cfg.or_bars:
            return None

        signal = None
        if bar.close > self.opening_range.high:
            signal = self._build_signal(Direction.LONG, bar)
        elif bar.close < self.opening_range.low:
            signal = self._build_signal(Direction.SHORT, bar)

        if signal:
            self.triggered_today = True

        return signal

    def _build_signal(self, direction: Direction, bar: Bar) -> Signal:
        stop_dist = self.cfg.stop_ticks * self.cfg.tick_size
        target_dist = stop_dist * self.cfg.reward_multiple

        if direction is Direction.LONG:
            stop = bar.close - stop_dist
            target = bar.close + target_dist
        else:
            stop = bar.close + stop_dist
            target = bar.close - target_dist

        return Signal(
            direction=direction,
            entry_price=bar.close,
            stop_price=stop,
            target_price=target,
            timestamp=bar.timestamp,
        )
