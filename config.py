"""
Configuration for the MTF Opening-Range Breakout bot.
Edit these values — nothing else in the codebase should need touching
to adjust the strategy's behavior.
"""

import os
from dataclasses import dataclass
from datetime import time


@dataclass(frozen=True)
class StrategyConfig:
    # --- Instrument ---
    symbol: str = "NQ"
    exchange: str = "CME"

    # --- Session / opening range ---
    session_open: time = time(9, 30)      # ET — first 5M bar starts here
    or_bars: int = 1                      # number of 5M bars that form the OR
    session_close: time = time(10, 30)    # stop looking for new entries after this
    timezone: str = "America/New_York"

    # --- Structure & entry timeframes ---
    structure_timeframe_seconds: int = 300   # 5M bars define OR high/low
    entry_timeframe_seconds: int = 60        # 1M bars confirm the breakout

    # --- Risk ---
    stop_ticks: int = 20          # fixed stop distance in ticks
    reward_multiple: float = 2.0  # target = stop_ticks * reward_multiple
    tick_size: float = 0.25       # NQ tick size
    tick_value: float = 5.0       # $ value per tick per contract

    contracts: int = 1

    # --- Account-level guardrails (prop firm compliance) ---
    max_daily_loss: float = 1000.0        # hard stop, in account currency
    max_daily_trades: int = 3             # circuit breaker
    max_consecutive_losses: int = 2       # pause after N losers in a row


# Safety guard: the bot will REFUSE to trade unless the connected TopstepX
# account's name/ID matches this exactly. This protects against accidentally
# trading the wrong account (e.g. an "ineligible" account) if TopstepX's own
# account-eligibility rules don't block API order placement.
# Read from the environment so the account ID is never committed to the repo:
#     export ALLOWED_ACCOUNT_IDENTIFIER='your_account_name_or_id'
ALLOWED_ACCOUNT_IDENTIFIER: str = os.environ.get("ALLOWED_ACCOUNT_IDENTIFIER", "")


@dataclass(frozen=True)
class ConnectionConfig:
    # Rithmic credentials — set via environment variables, never hardcode.
    user_env: str = "RITHMIC_USER"
    password_env: str = "RITHMIC_PASSWORD"
    system_name: str = "Rithmic Paper Trading"   # switch to your live system name
    app_name: str = "mtf_orb_bot"
    app_version: str = "0.1.0"
    account_id_env: str = "RITHMIC_ACCOUNT_ID"


STRATEGY = StrategyConfig()
CONNECTION = ConnectionConfig()
