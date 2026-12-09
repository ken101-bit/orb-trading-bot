"""
Live execution loop for TopstepX via the project-x-py SDK.

This version POLLS for bars instead of using the SDK's real-time
NEW_BAR streaming/aggregation. The streaming path has a reproducible
bug in this SDK version (a polars DataFrame width-mismatch error in
its internal statistics module) that fires during live market data —
polling avoids that code path entirely. For a 1min/5min strategy,
polling every ~10 seconds is more than fast enough.

Requires: pip install project-x-py
Credentials come from environment variables (set these before running):
    export PROJECT_X_API_KEY='your_api_key'
    export PROJECT_X_USERNAME='your_topstepx_username'
    export PROJECT_X_ACCOUNT_NAME='your_account_name'
"""

import asyncio
from datetime import date, datetime
from zoneinfo import ZoneInfo

from project_x_py import TradingSuite

from config import STRATEGY, ALLOWED_ACCOUNT_IDENTIFIER
from strategy import ORBStrategy, Bar, Direction
from risk import RiskManager

POLL_INTERVAL_SECONDS = 10
EASTERN = ZoneInfo("America/New_York")


class WrongAccountError(Exception):
    """Raised when the connected TopstepX account doesn't match the allowed one."""


class LiveBot:
    def __init__(self):
        self.cfg = STRATEGY
        self.strategy = ORBStrategy(self.cfg)
        self.risk = RiskManager(self.cfg)
        self.suite = None
        self._last_seen_5m_ts = None
        self._last_seen_1m_ts = None

    def _verify_account(self) -> None:
        """
        Hard safety check: refuse to continue unless the connected account's
        name/id matches ALLOWED_ACCOUNT_IDENTIFIER exactly. This runs BEFORE
        any polling or order placement is possible.
        """
        if not ALLOWED_ACCOUNT_IDENTIFIER:
            # An empty value would otherwise match the empty-string fallbacks below.
            raise WrongAccountError(
                "ALLOWED_ACCOUNT_IDENTIFIER is not set. Export it before running "
                "the bot so the account safety check has something to enforce."
            )

        account_info = self.suite.client.account_info
        candidates = [
            str(getattr(account_info, "name", "")),
            str(getattr(account_info, "id", "")),
            str(getattr(account_info, "accountId", "")),
        ]
        print(f"[account check] Connected account details: {account_info}")

        if ALLOWED_ACCOUNT_IDENTIFIER not in candidates:
            raise WrongAccountError(
                f"Connected account does not match the allowed account "
                f"'{ALLOWED_ACCOUNT_IDENTIFIER}'. Got: {candidates}. "
                f"Refusing to proceed — check your TopstepX account selection "
                f"before running this again."
            )

        print(f"[account check] OK — trading on allowed account: {ALLOWED_ACCOUNT_IDENTIFIER}")

    async def connect(self) -> None:
        self.suite = await TradingSuite.create(
            instrument=self.cfg.symbol,
            timeframes=["5min"],  # required by config validation, but auto_connect=False below
            auto_connect=False,   # prevents the SDK from starting its background
                                   # real-time feed entirely — that feed is what's
                                   # been crashing. We poll get_bars() instead.
        )
        self._verify_account()

    @staticmethod
    def _last_closed_bar(df, interval_minutes: int) -> Bar | None:
        """
        Pull the most recently CLOSED bar from a polars DataFrame returned
        by get_bars(). We drop the last row if it looks like the bar still
        in progress (its close time hasn't fully elapsed yet), so we only
        ever act on confirmed, closed candles — same as the streaming
        version's close-confirmation logic.
        """
        if df is None or df.is_empty():
            return None

        row = df.tail(1).to_dicts()[0]
        ts = row["timestamp"]
        if isinstance(ts, str):
            ts = datetime.fromisoformat(ts)
        ts = ts.astimezone(EASTERN)  # bars come back in the feed's local tz (often
                                      # Chicago); the strategy's session times are
                                      # defined in Eastern, so normalize here.

        # If the bar's close time hasn't passed yet, it's still forming —
        # skip it and wait for the next poll.
        bar_close_time = ts.timestamp() + interval_minutes * 60
        if bar_close_time > datetime.now(ts.tzinfo).timestamp():
            if len(df) < 2:
                return None
            row = df.tail(2).to_dicts()[0]
            ts = row["timestamp"]
            if isinstance(ts, str):
                ts = datetime.fromisoformat(ts)
            ts = ts.astimezone(EASTERN)

        return Bar(
            timestamp=ts,
            open=row["open"],
            high=row["high"],
            low=row["low"],
            close=row["close"],
        )

    async def _poll_once(self) -> None:
        df_5m = await self.suite.client.get_bars(self.cfg.symbol, days=1, interval=5, unit=2)
        bar_5m = self._last_closed_bar(df_5m, interval_minutes=5)
        if bar_5m and bar_5m.timestamp != self._last_seen_5m_ts:
            self._last_seen_5m_ts = bar_5m.timestamp
            self.strategy.on_5m_bar(bar_5m)
            print(f"[5m bar] {bar_5m.timestamp} O{bar_5m.open} H{bar_5m.high} L{bar_5m.low} C{bar_5m.close}")

        df_1m = await self.suite.client.get_bars(self.cfg.symbol, days=1, interval=1, unit=2)
        bar_1m = self._last_closed_bar(df_1m, interval_minutes=1)
        if bar_1m and bar_1m.timestamp != self._last_seen_1m_ts:
            self._last_seen_1m_ts = bar_1m.timestamp
            signal = self.strategy.on_1m_bar(bar_1m)
            if signal:
                await self._handle_signal(signal, bar_1m.timestamp.date())

    async def _handle_signal(self, signal, today: date) -> None:
        allowed, reason = self.risk.can_trade(today)
        if not allowed:
            print(f"[risk] Trade blocked: {reason}")
            return

        side = 0 if signal.direction is Direction.LONG else 1  # 0 = Buy, 1 = Sell

        response = await self.suite.orders.place_market_order(
            contract_id=self.suite.instrument_id,
            side=side,
            size=self.cfg.contracts,
        )

        self.risk.record_trade_result(today, 0.0)  # placeholder until fills are wired to P&L

        print(
            f"[order] side={'BUY' if side == 0 else 'SELL'} "
            f"{self.cfg.contracts}x {self.cfg.symbol} | order_id={getattr(response, 'orderId', response)} "
            f"| planned entry ~{signal.entry_price} | stop {signal.stop_price} | target {signal.target_price}"
        )
        # TODO: attach stop/target as a bracket via suite.orders.place_bracket_order
        # (or separate stop + limit orders) once you confirm the SDK's exact call
        # signature for bracket orders in your installed version.

    async def run(self) -> None:
        await self.connect()
        print(f"Bot connected. Polling every {POLL_INTERVAL_SECONDS}s for new bars...")
        while True:
            try:
                await self._poll_once()
            except Exception as e:
                print(f"[poll error] {e}")
            await asyncio.sleep(POLL_INTERVAL_SECONDS)


if __name__ == "__main__":
    asyncio.run(LiveBot().run())
