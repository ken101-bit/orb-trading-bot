"""
Account-level risk guardrails. This layer has veto power over the
strategy — it can block a trade even if the strategy fires a valid
signal. This is what actually protects a prop firm account: the bot
enforces discipline instead of relying on you to.
"""

from dataclasses import dataclass, field
from datetime import date

from config import StrategyConfig


@dataclass
class DailyState:
    day: date
    realized_pnl: float = 0.0
    trades_taken: int = 0
    consecutive_losses: int = 0


class RiskManager:
    def __init__(self, cfg: StrategyConfig):
        self.cfg = cfg
        self.state: DailyState | None = None

    def _ensure_today(self, today: date) -> None:
        if self.state is None or self.state.day != today:
            self.state = DailyState(day=today)

    def can_trade(self, today: date) -> tuple[bool, str]:
        self._ensure_today(today)
        s = self.state

        if s.realized_pnl <= -self.cfg.max_daily_loss:
            return False, f"Daily loss limit hit ({s.realized_pnl:.2f})"
        if s.trades_taken >= self.cfg.max_daily_trades:
            return False, f"Max daily trades reached ({s.trades_taken})"
        if s.consecutive_losses >= self.cfg.max_consecutive_losses:
            return False, f"Max consecutive losses reached ({s.consecutive_losses})"

        return True, "ok"

    def record_trade_result(self, today: date, pnl: float) -> None:
        self._ensure_today(today)
        s = self.state
        s.realized_pnl += pnl
        s.trades_taken += 1
        if pnl < 0:
            s.consecutive_losses += 1
        else:
            s.consecutive_losses = 0
