from datetime import date, datetime, timedelta

import numpy as np
import pandas as pd
import pytest

from app.analytics.returns import abnormal_return_after, event_move, reaction_day_index


def trading_days(start: date, n: int) -> list[date]:
    out, d = [], start
    while len(out) < n:
        if d.weekday() < 5:
            out.append(d)
        d += timedelta(days=1)
    return out


DAYS = trading_days(date(2026, 1, 5), 100)  # Mon 2026-01-05 ...


def series(values):
    return pd.Series(values, index=DAYS[: len(values)], dtype=float)


def test_reaction_day_before_and_after_close():
    days = DAYS[:5]  # Mon..Fri
    assert reaction_day_index(days, datetime(2026, 1, 6, 9, 0)) == 1  # Tue morning -> Tue
    assert reaction_day_index(days, datetime(2026, 1, 6, 16, 5)) == 2  # Tue after close -> Wed
    assert reaction_day_index(days, date(2026, 1, 10)) is None  # Saturday, no later day in list


def test_event_move_hand_computed():
    # Flat 100 for 70 days, then the event day jumps to 110 and drifts to 115.5 by day +4.
    stock = [100.0] * 70 + [110.0, 111.0, 112.0, 113.0, 115.5] + [115.5] * 5
    bench = [400.0] * 70 + [404.0, 404.0, 404.0, 404.0, 408.0] + [408.0] * 5
    event_at = datetime.combine(DAYS[70], datetime.min.time()).replace(hour=10)
    mv = event_move(series(stock), series(bench), event_at)
    assert mv.ret_pre == pytest.approx(0.0)
    assert mv.ret_d1 == pytest.approx(0.10)
    assert mv.ret_d5 == pytest.approx(0.155)
    assert mv.abn_d1 == pytest.approx(0.10 - 0.01)
    assert mv.abn_d5 == pytest.approx(0.155 - 0.02)
    # Trailing abnormal returns are all zero -> volatility 0 -> impact undefined
    assert mv.impact is None


def test_impact_uses_trailing_volatility():
    rng = np.random.default_rng(0)
    rets = rng.normal(0, 0.01, 79)
    stock = list(100 * np.cumprod(1 + np.concatenate([[0], rets])))
    stock[70] = stock[69] * 1.05  # +5% on the event day
    bench = [400.0] * 80
    mv = event_move(series(stock), series(bench), DAYS[70])
    window = pd.Series(stock[9:70]).pct_change().dropna()  # the 60 returns before the event
    assert len(window) == 60
    assert mv.impact == pytest.approx(0.05 / window.std(), rel=1e-6)
    assert mv.impact > 3


def test_event_without_enough_history():
    mv = event_move(series([100, 101]), series([400, 400]), DAYS[0])
    assert mv.ret_d1 is None and mv.impact is None
    mv = event_move(series([100, 101, 102]), series([400, 400, 400]), DAYS[2])
    assert mv.ret_d1 == pytest.approx(102 / 101 - 1)
    assert mv.ret_d5 is None  # window not complete yet


def test_abnormal_return_after():
    stock = [100.0 + i for i in range(60)]
    bench = [100.0] * 60
    start = DAYS[10]
    got = abnormal_return_after(series(stock), series(bench), start, 30)
    end_idx = max(i for i, d in enumerate(DAYS[:60]) if d <= start + timedelta(days=30))
    assert got == pytest.approx(stock[end_idx] / stock[10] - 1)
    # Horizon in the future -> None
    assert abnormal_return_after(series(stock), series(bench), DAYS[55], 30) is None
    # Start date long before the stored history -> None (not a crash)
    assert abnormal_return_after(series(stock), series(bench), date(2025, 1, 1), 30) is None
