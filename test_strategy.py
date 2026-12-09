from datetime import datetime

from config import StrategyConfig
from strategy import ORBStrategy, Bar, Direction
from risk import RiskManager


def make_cfg(**overrides) -> StrategyConfig:
    base = StrategyConfig()
    return StrategyConfig(**{**base.__dict__, **overrides})


def test_long_breakout_triggers_signal():
    cfg = make_cfg(or_bars=1, stop_ticks=20, reward_multiple=2.0, tick_size=0.25)
    strat = ORBStrategy(cfg)

    or_bar = Bar(datetime(2026, 8, 10, 9, 30), 100, 105, 99, 103)
    strat.on_5m_bar(or_bar)
    assert strat.opening_range.high == 105
    assert strat.opening_range.low == 99

    breakout_bar = Bar(datetime(2026, 8, 10, 9, 41), 105, 108, 105, 107)
    signal = strat.on_1m_bar(breakout_bar)

    assert signal is not None
    assert signal.direction is Direction.LONG
    assert signal.entry_price == 107
    assert signal.stop_price == 107 - 20 * 0.25
    assert signal.target_price == 107 + (20 * 0.25 * 2.0)


def test_no_signal_inside_range():
    cfg = make_cfg()
    strat = ORBStrategy(cfg)
    strat.on_5m_bar(Bar(datetime(2026, 8, 10, 9, 30), 100, 105, 99, 103))
    inside_bar = Bar(datetime(2026, 8, 10, 9, 41), 101, 102, 100, 101)
    assert strat.on_1m_bar(inside_bar) is None


def test_only_one_signal_per_session():
    cfg = make_cfg()
    strat = ORBStrategy(cfg)
    strat.on_5m_bar(Bar(datetime(2026, 8, 10, 9, 30), 100, 105, 99, 103))
    strat.on_1m_bar(Bar(datetime(2026, 8, 10, 9, 41), 105, 108, 105, 107))
    second = strat.on_1m_bar(Bar(datetime(2026, 8, 10, 9, 45), 108, 110, 107, 109))
    assert second is None


def test_risk_manager_blocks_after_daily_loss_limit():
    cfg = make_cfg(max_daily_loss=100.0)
    risk = RiskManager(cfg)
    today = datetime(2026, 8, 10).date()

    risk.record_trade_result(today, -60.0)
    allowed, _ = risk.can_trade(today)
    assert allowed

    risk.record_trade_result(today, -50.0)
    allowed, reason = risk.can_trade(today)
    assert not allowed
    assert "loss limit" in reason


def test_risk_manager_blocks_after_max_trades():
    cfg = make_cfg(max_daily_trades=2)
    risk = RiskManager(cfg)
    today = datetime(2026, 8, 10).date()

    risk.record_trade_result(today, 10.0)
    risk.record_trade_result(today, 10.0)
    allowed, reason = risk.can_trade(today)
    assert not allowed
    assert "trades" in reason


if __name__ == "__main__":
    import sys
    import traceback

    tests = [v for k, v in list(globals().items()) if k.startswith("test_")]
    failed = 0
    for t in tests:
        try:
            t()
            print(f"PASS  {t.__name__}")
        except Exception:
            failed += 1
            print(f"FAIL  {t.__name__}")
            traceback.print_exc()
    sys.exit(1 if failed else 0)
