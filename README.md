# MTF Opening-Range Breakout Bot (NQ futures)

An automated intraday trading bot in Python that trades an opening range breakout
on NQ futures through the TopstepX / ProjectX API (`project-x-py` SDK).

**Strategy:** the first 5-minute bar of the NY session (9:30 ET) defines the opening
range. A 1-minute bar that *closes* beyond the range high or low confirms the
breakout and produces one signal per day, with a fixed-tick stop and a fixed
R-multiple target.

## Architecture

| File | Role |
|---|---|
| `config.py` | All tunable settings (instrument, session times, stop/target, size, risk limits) |
| `strategy.py` | Pure strategy logic: bars in, signals out. No network or SDK dependency, so it is unit-testable on its own |
| `risk.py` | `RiskManager` with veto power over signals: daily loss limit, max trades per day, max consecutive losses |
| `live.py` | Runtime loop: connects to TopstepX, verifies the account, polls bars, routes signals through risk checks to order placement |
| `test_strategy.py` | Unit tests for the strategy and risk manager |

## Design notes

- **Polling instead of streaming.** The SDK's real-time streaming path raised a
  polars DataFrame width-mismatch error in its internal statistics module on live
  data. The bot connects with `auto_connect=False` and polls `get_bars()` every
  10 seconds, which is plenty for 1m/5m bars.
- **Closed-bar confirmation.** Only fully closed candles are fed to the strategy; a
  still-forming bar is skipped until the next poll.
- **Timezone normalization.** Bars are converted to US/Eastern, because the session
  times in `config.py` are defined in Eastern.
- **Account safety check.** On startup the bot refuses to run unless the connected
  account matches `ALLOWED_ACCOUNT_IDENTIFIER`, to avoid trading the wrong account.

## Setup

```bash
pip install -r requirements.txt

export PROJECT_X_API_KEY='...'
export PROJECT_X_USERNAME='...'
export PROJECT_X_ACCOUNT_NAME='...'
export ALLOWED_ACCOUNT_IDENTIFIER='...'   # the only account the bot may trade

python live.py
```

Credentials and the account ID come from environment variables and are never
stored in the repo.

## Tests

```bash
python -m pytest -q
```

## Status and known limitations

This is a work in progress, not a finished production system.

- Orders are sent as **market orders only**. Stop and target prices are computed and
  logged, but bracket orders are not yet attached (see the `TODO` in `live.py`).
- **Realized P&L is not yet wired to the risk manager.** Fills are not tracked, so in
  live mode only the max-trades-per-day limit takes effect. The daily-loss and
  consecutive-loss limits are implemented and unit-tested but need fill data.
- Intended for paper or sim accounts until the two items above are complete.

## Disclaimer

For educational purposes only. Not financial advice. Futures trading involves
substantial risk of loss.
