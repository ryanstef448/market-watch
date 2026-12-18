from datetime import date

from app.analytics.signals import TradeLike, cluster_buys, large_buy_threshold


def t(i, ticker, person, day, tx="buy", value=1000.0):
    return TradeLike(i, ticker, person, tx, date(2026, 3, day), value)


def test_cluster_needs_three_distinct_people_within_window():
    trades = [
        t(1, "XYZ", 1, 1), t(2, "XYZ", 1, 2),  # same person twice
        t(3, "XYZ", 2, 5), t(4, "XYZ", 3, 10),
        t(5, "ABC", 1, 1), t(6, "ABC", 2, 1), t(7, "ABC", 3, 25),  # too far apart
        t(8, "QQQ", 4, 1, tx="sell"), t(9, "QQQ", 5, 1, tx="sell"), t(10, "QQQ", 6, 1, tx="sell"),
    ]
    clusters = cluster_buys(trades)
    assert [c.ticker for c in clusters] == ["XYZ"]
    c = clusters[0]
    assert c.people == {1, 2, 3}
    assert c.start == date(2026, 3, 1) and c.end == date(2026, 3, 10)
    assert sorted(c.trade_ids) == [1, 2, 3, 4]
    assert c.total_value == 4000


def test_overlapping_windows_merge_into_one_signal():
    trades = [t(i, "XYZ", i, d) for i, d in enumerate([1, 3, 5, 9, 13, 17], start=1)]
    clusters = cluster_buys(trades)
    assert len(clusters) == 1
    assert len(clusters[0].people) == 6


def test_large_buy_threshold():
    assert large_buy_threshold([1, 2, 3]) is None
    assert large_buy_threshold(list(range(1, 101))) == 91
