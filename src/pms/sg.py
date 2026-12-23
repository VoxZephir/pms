"""The SG Trend and SG CTA indices, day by day (`data/sg_indices.json`).

SG does not publish the daily history of its indices. Two things are public:

* their returns between two dates -- months and years quoted in reports, and
  the running month and year BarclayHedge shows every day;
* the daily price of the US mutual funds that seven of the indices' own
  members run (`benchmarks.MEMBERS`): the same managers, the same programs.

So the path between two published figures is the members' basket, and the
figures themselves are hit exactly: what the basket misses over an interval
is spread evenly over its days. On its own, never told the month, the basket
is right to about 0.6 % a month for the SG Trend (correlation 0.98 over ten
years); pinned at both ends of a month, it can only wander in between.

Everything here is above cash, (1+x)/(1+c) - 1, like the trend pocket it is
compared with (`stacked.py`): the basket is captured in francs, the figures
are in dollars, and above cash both are the same thing.

The file holds published returns, never levels:

    {"sg_trend": [["2026-10-31", "2026-11-30", -2.84, "source"], ...],
     "sg_cta":   [...]}

A return may span a month, a year, or a year to date. `capture` keeps it
going: on any day of a month, the year to date over the month to date is the
previous month's end, by then corrected by SG; and the year to date itself
is the latest point.
"""

from __future__ import annotations

import datetime as dt
import json
import math
import re
import urllib.request
from pathlib import Path

NAME = "sg_indices.json"
INDICES = {"sg_trend": "SG Trend Index", "sg_cta": "SG CTA Index"}
PAGE = "https://portal.barclayhedge.com/cgi-bin/indices/displayIndices.cgi?indexID=sg"
SOURCE = "SG, estimation du jour (BarclayHedge)"
MONTHS = ("january february march april may june july august september october "
          "november december").split()
# Fewer published months than this cannot say how far the index moves when
# the basket does: it is then taken as it is.
MIN_MONTHS = 12
# A month between two pins, in trading days.
MONTH_DAYS = 24
# A member this far from the others' median on one day is left out of it: a
# year-end distribution Yahoo has not put back into the price yet (-13.9 % in
# a day for one, December 2026) is no return.
OUTLIER = 0.03

Series = list[tuple[dt.date, float]]


def load(path: Path) -> dict:
    try:
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return raw if isinstance(raw, dict) else {}


def _page() -> str:
    request = urllib.request.Request(PAGE, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(request, timeout=30) as response:
        return response.read().decode("utf-8", errors="replace")


def read_page(text: str) -> tuple[dt.date, dict[str, tuple[float, float]]]:
    """(day of the estimate, {index: (month to date, year to date)}), in %."""
    stamp = re.search(r"as of ([A-Z][a-z]+)-(\d\d)-(\d{4})", text)
    if not stamp:
        raise ValueError("no date on the page")
    day = dt.date(int(stamp[3]), MONTHS.index(stamp[1].lower()) + 1, int(stamp[2]))
    out = {}
    for key, name in INDICES.items():
        row = re.search(re.escape(name) + r"</a></td><td>\s*(-?[\d.]+)%</td><td>\s*(-?[\d.]+)%", text)
        if row:
            out[key] = (float(row[1]), float(row[2]))
    if not out:
        raise ValueError("no figure on the page")
    return day, out


def capture(path: Path, fetcher=_page) -> dt.date | None:
    """Read the page and fold it in: the previous month's end, and the latest
    day in place of the one read before it. Returns that day, None when the
    page has nothing to add yet."""
    day, read = read_page(fetcher())
    # The estimate shown during a day is of the last close before it.
    close = day - dt.timedelta(days=1)
    while close.weekday() > 4:
        close -= dt.timedelta(days=1)
    if close.month != day.month:
        return None        # a month's first session: whose month to date is it?
    raw = load(path)
    year = dt.date(close.year - 1, 12, 31).isoformat()
    before = (close.replace(day=1) - dt.timedelta(days=1)).isoformat()
    for key, (mtd, ytd) in read.items():
        kept = [r for r in raw.get(key, []) if r[3] != SOURCE or r[1] < before]
        if before > year:
            kept.append([year, before, round(((1 + ytd / 100) / (1 + mtd / 100) - 1) * 100, 3), SOURCE])
        kept.append([year, close.isoformat(), ytd, SOURCE])
        raw[key] = sorted(kept, key=lambda r: (r[1], r[0]))
    Path(path).write_text(json.dumps(raw, ensure_ascii=False, indent=1), encoding="utf-8")
    return close


def _filled(series: Series, days: list[dt.date]) -> list[float | None]:
    """The level on or before each day; None before the first, and once the
    series has ended (a fund prices a day late: that day is not a zero)."""
    out, i, last = [], 0, None
    end = series[-1][0] if series else None
    for d in days:
        while i < len(series) and series[i][0] <= d:
            last = series[i][1]
            i += 1
        out.append(last if end and d <= end else None)
    return out


def _median(xs: list[float]) -> float:
    xs, n = sorted(xs), len(xs)
    return xs[n // 2] if n % 2 else (xs[n // 2 - 1] + xs[n // 2]) / 2


def basket(funds: list[Series], cash: list[float], days: list[dt.date]) -> list[float]:
    """The members' mean daily return above cash, one per step of `days`.
    Funds and cash in the same currency, whichever it is."""
    levels = [_filled(s, days) for s in funds if s]
    out = []
    for i in range(1, len(days)):
        moves = [lv[i] / lv[i - 1] - 1 for lv in levels if lv[i] and lv[i - 1]]
        if len(moves) > 2:
            middle = _median(moves)
            moves = [m for m in moves if abs(m - middle) <= OUTLIER] or [middle]
        out.append((1 + sum(moves) / len(moves)) / (cash[i] / cash[i - 1]) - 1 if moves else 0.0)
    return out


def rebuild(figures: list | None, moves: list[float], cash_usd: list[float], days: list[dt.date]) -> dict | None:
    """The index above cash on each day it is known, and how good the basket
    is where a published month can judge it: {"levels": {day: level},
    "pins": [day], "check": {"months", "corr", "error"}}.

    `figures`: [from, to, return in %, source], the return in dollars.
    `moves`: the basket's, one per step of `days`; `cash_usd`: one per day."""
    def at(text: str) -> int | None:
        day = dt.date.fromisoformat(text)
        i = next((i for i in range(len(days) - 1, -1, -1) if days[i] <= day), None)
        return None if i is None or (day - days[i]).days > 7 else i

    spans = []
    for start, end, value, *_ in figures or []:
        a, z = at(start), at(end)
        if a is not None and z is not None and a < z:
            spans.append((a, z, math.log((1 + value / 100) / (cash_usd[z] / cash_usd[a]))))
    if not spans:
        return None
    run = [0.0]
    for m in moves:
        run.append(run[-1] + math.log(1 + m))
    # The published figures alone first: a pin is a day whose level follows
    # from them. Of two ending the same day the longer wins -- a year to date
    # is one rounding, its months twelve. A year starts on a day no figure
    # ends on (the last December estimate is of the 30th at best): the basket
    # fills the days in between.
    pins = {min(a for a, _, _ in spans): 0.0}
    for a, z, gained in sorted(spans, key=lambda s: (s[1], s[0])):
        last = max(pins)
        if a > last:
            pins[a] = pins[last] + run[a] - run[last]
        if a in pins and z not in pins:
            pins[z] = pins[a] + gained
    at_pin = sorted(pins)

    months = [(run[z] - run[a], pins[z] - pins[a])
              for a, z in zip(at_pin, at_pin[1:]) if 15 <= z - a <= MONTH_DAYS]
    # How far the index moves when the basket does, and what is left over.
    beta, check = 1.0, None
    if len(months) >= MIN_MONTHS:
        mx, my = (sum(v) / len(months) for v in zip(*months))
        sxx = sum((x - mx) ** 2 for x, _ in months)
        sxy = sum((x - mx) * (y - my) for x, y in months)
        syy = sum((y - my) ** 2 for _, y in months)
        if sxx and syy:
            beta = sxy / sxx
            left = [y - my - beta * (x - mx) for x, y in months]
            check = {"months": len(months), "corr": sxy / math.sqrt(sxx * syy),
                     "error": math.sqrt(sum(e * e for e in left) / (len(months) - 2))}

    levels = {days[at_pin[0]]: 1.0}
    for a, z in zip(at_pin, at_pin[1:]):
        miss = pins[z] - pins[a] - beta * (run[z] - run[a])
        for i in range(a + 1, z + 1):
            levels[days[i]] = math.exp(pins[a] + beta * (run[i] - run[a]) + miss * (i - a) / (z - a))
    # Past the last figure, the basket alone: a few days, until the next one.
    last = at_pin[-1]
    for i in range(last + 1, len(days)):
        levels[days[i]] = math.exp(pins[last] + beta * (run[i] - run[last]))
    return {"levels": levels, "pins": [days[i] for i in at_pin], "check": check}


def indices(path: Path, series: dict[str, Series], members: list[str], cash: str, cash_usd: str) -> dict:
    """{"sg_trend": rebuild(...), "sg_cta": ...} from the captured series;
    empty when the figures, the members or the cash are not there."""
    figures = load(path)
    funds = [series[k] for k in members if series.get(k)]
    if not figures or not funds or not series.get(cash) or not series.get(cash_usd):
        return {}
    chf, usd = dict(series[cash]), dict(series[cash_usd])
    days = sorted(set(chf) & set(usd))
    if len(days) < 2:
        return {}
    moves = basket(funds, [chf[d] for d in days], days)
    built = {key: rebuild(figures.get(key), moves, [usd[d] for d in days], days) for key in INDICES}
    return {key: b for key, b in built.items() if b}
