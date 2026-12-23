"""The SG indices rebuilt day by day (`sg.py`): an invented index whose
every day is known, given back from its published figures and the funds."""

from __future__ import annotations

import datetime as dt
import json
import random

import pytest

from pms import sg

D = dt.date


def _world(n: int = 420, noise: float = 0.002, seed: int = 5):
    """(days, index in dollars, seven funds and cash in francs, cash in
    dollars). Each fund is the index above cash at 0.8, and its own noise."""
    rng, day, days = random.Random(seed), D(2023, 12, 29), []
    while len(days) < n:
        if day.weekday() < 5:
            days.append(day)
        day += dt.timedelta(days=1)
    index, usd, rate = [100.0], [100.0], [0.9]
    funds = [[100.0] for _ in range(7)]
    for _ in days[1:]:
        own, cash = rng.gauss(0.0002, 0.006), 0.00015
        index.append(index[-1] * (1 + own) * (1 + cash))
        usd.append(usd[-1] * (1 + cash))
        rate.append(rate[-1] * (1 + rng.gauss(0, 0.005)))
        for f in funds:
            f.append(f[-1] * (1 + 0.8 * own + rng.gauss(0, noise)) * (1 + cash))
    in_chf = lambda levels: [(d, v * r) for d, v, r in zip(days, levels, rate)]  # noqa: E731
    return days, index, [in_chf(f) for f in funds], [v * r for v, r in zip(usd, rate)], usd


def _months(days: list[D], index: list[float]) -> list[list]:
    """The index's months as they would be printed: calendar ends, 2 decimals."""
    last = {}
    for d, v in zip(days, index):
        last[(d.year, d.month)] = v
    ends = [(dt.date(y + (m == 12), m % 12 + 1, 1) - dt.timedelta(days=1), v) for (y, m), v in sorted(last.items())]
    ends = [e for e in ends if e[0] <= days[-1] + dt.timedelta(days=2)]
    return [[a.isoformat(), b.isoformat(), round((y / x - 1) * 100, 2), "inventé"]
            for (a, x), (b, y) in zip(ends, ends[1:])]


def test_the_index_comes_back_day_by_day():
    days, index, funds, cash, usd = _world()
    built = sg.rebuild(_months(days, index), sg.basket(funds, cash, days), usd, days)
    truth = {d: (v / index[0]) / (c / usd[0]) for d, v, c in zip(days, index, usd)}
    # Exact where a figure is published, to its rounding; close in between.
    for d in built["pins"]:
        assert built["levels"][d] == pytest.approx(truth[d], rel=2e-3)
    assert max(abs(built["levels"][d] / truth[d] - 1) for d in built["levels"]) < 0.012
    assert built["check"]["months"] >= 12 and built["check"]["corr"] > 0.95
    assert list(built["levels"]) == days                   # past the last figure too


def test_a_distribution_is_not_a_loss():
    days, index, funds, cash, _ = _world()
    whole = sg.basket(funds, cash, days)
    paid = [[(d, v * (0.86 if d >= days[200] else 1)) for d, v in funds[0]], *funds[1:]]
    cut = sg.basket(paid, cash, days)
    assert abs(cut[199] - whole[199]) < 0.002              # -14 % that day in one fund
    assert cut[:199] == whole[:199]


def test_a_year_to_date_reaches_across_the_new_year():
    """The last December figure is of the 30th: the new year's own figures
    start on a day none ends on, and the chain holds."""
    days, index, funds, cash, usd = _world()
    at = dict(zip(days, index))
    figures = [["2023-12-31", "2024-12-30", (at[D(2024, 12, 30)] / index[0] - 1) * 100, "x"],
               ["2024-12-31", "2025-03-31", (at[D(2025, 3, 31)] / at[D(2024, 12, 31)] - 1) * 100, "x"]]
    built = sg.rebuild(figures, sg.basket(funds, cash, days), usd, days)
    a, z = days.index(D(2023, 12, 29)), days.index(D(2025, 3, 31))
    assert built["pins"][-1] == days[z]
    assert built["levels"][days[z]] == pytest.approx((index[z] / index[a]) / (usd[z] / usd[a]), rel=5e-3)
    assert built["check"] is None                          # no month to judge the basket on
    assert sg.rebuild([], [], usd, days) is None


PAGE = """<tr><td><a href='x'>SG CTA Index</a></td><td>{0}%</td><td>{1}%</td></tr>
<tr><td><a href='x'>SG Trend Index</a></td><td>{2}%</td><td>{3}%</td></tr>
<p>* Estimated performance as of {4} 10:55 US CST</p>"""


def test_the_daily_page_extends_the_figures(tmp_path):
    path = tmp_path / sg.NAME
    path.write_text(json.dumps({"sg_trend": [["2031-01-31", "2031-02-28", 1.5, "un rapport"]]}), encoding="utf-8")
    read = lambda *a: sg.capture(path, fetcher=lambda: PAGE.format(*a))  # noqa: E731
    assert read(1.0, 3.0, -2.0, 4.0, "March-12-2031") == D(2031, 3, 11)
    assert read(0.5, 2.5, -1.0, 5.0, "March-17-2031") == D(2031, 3, 14)       # a Monday: Friday's close
    rows = json.loads(path.read_text(encoding="utf-8"))["sg_trend"]
    assert [r[:2] for r in rows] == [["2030-12-31", "2031-02-28"], ["2031-01-31", "2031-02-28"],
                                     ["2030-12-31", "2031-03-14"]]
    assert rows[0][2] == pytest.approx((1.05 / 0.99 - 1) * 100, abs=1e-3) and rows[1][3] == "un rapport"
    # A month's first session cannot say whose month to date it shows.
    before = path.read_text(encoding="utf-8")
    assert read(0.0, 2.5, 0.0, 5.0, "April-01-2031") is None and path.read_text(encoding="utf-8") == before
    with pytest.raises(ValueError):
        sg.read_page("<p>rien</p>")
