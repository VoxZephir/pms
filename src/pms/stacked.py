"""Is the stacked fund doing its job? (RSST, `docs/epargne.md`).

RSST promises, for each franc, a franc of US stocks *and* a franc of
managed futures (trend following). What it should return is therefore the
S&P 500 plus a managed-futures fund minus the cash rate that finances the
second franc:

    replica = r(S&P 500) + r(managed futures) - r(T-bills)

All three are read in francs, and the weights sum to one, so the franc's
move cancels exactly: (1+f)(1+a) + (1+f)(1+b) - (1+f)(1+c) - 1 equals
(1+f)(1+a+b-c) - 1, the USD replica converted.

What the fund did with its second franc -- the trend pocket, the fund
without its stock franc -- is read above cash, and so is the trend fund it
is compared with: (1+x)/(1+c) - 1 takes the franc out exactly. Read in
francs, both carry the same USD/CHF moves, which passed for a likeness
(correlation 0.82 instead of 0.74) and for volatility.

The gap to the replica *is* the pocket's gap to that trend fund, day by
day: fund - (stocks + trend - cash) = pocket - trend. It is one fact, said
once, and with its margin: a few years of a gap this restless do not tell
a worse model from bad luck.

The managed-futures fund is a proxy (DBMF replicates the large CTAs; RSST
runs ReSolve's own trend model). The two SG indices, what the large trend
funds made, come rebuilt day by day from `sg.py`.

Daily US closes, all four, so a day's returns are the same moment.
"""

from __future__ import annotations

import datetime as dt
import math

FUND, STOCKS, TREND, CASH = "rsst", "sp500", "managed_futures", "tbill"
NEEDED = (FUND, STOCKS, TREND, CASH)
# Below this many daily returns, a volatility or a regression says nothing.
MIN_DAYS = 40
TRADING_DAYS = 252


def _returns(levels: list[float]) -> list[float]:
    return [b / a - 1 for a, b in zip(levels, levels[1:])]


def _cumulate(returns: list[float]) -> list[float]:
    out, level = [100.0], 100.0
    for r in returns:
        level *= 1 + r
        out.append(level)
    return out


def _mean(xs: list[float]) -> float:
    return sum(xs) / len(xs)


def _std(xs: list[float]) -> float:
    m = _mean(xs)
    return math.sqrt(sum((x - m) ** 2 for x in xs) / (len(xs) - 1))


def _corr(xs: list[float], ys: list[float]) -> float | None:
    mx, my = _mean(xs), _mean(ys)
    cov = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    vx = sum((x - mx) ** 2 for x in xs)
    vy = sum((y - my) ** 2 for y in ys)
    return cov / math.sqrt(vx * vy) if vx and vy else None


def _drawdown(levels: list[float]) -> float:
    peak, worst = levels[0], 0.0
    for v in levels:
        peak = max(peak, v)
        worst = min(worst, v / peak - 1)
    return worst


def _annual(total: float, days: int) -> float | None:
    """A rate per year, only past a year: below, it extrapolates."""
    return (1 + total) ** (365.25 / days) - 1 if days >= 365 else None


def _solve(a: list[list[float]], b: list[float]) -> list[float] | None:
    """Gaussian elimination with partial pivoting, for the 3x3 normal
    equations; None when the system is singular."""
    n = len(b)
    m = [row[:] + [b[i]] for i, row in enumerate(a)]
    for col in range(n):
        pivot = max(range(col, n), key=lambda r: abs(m[r][col]))
        if abs(m[pivot][col]) < 1e-18:
            return None
        m[col], m[pivot] = m[pivot], m[col]
        for r in range(col + 1, n):
            f = m[r][col] / m[col][col]
            for c in range(col, n + 1):
                m[r][c] -= f * m[col][c]
    x = [0.0] * n
    for r in reversed(range(n)):
        x[r] = (m[r][n] - sum(m[r][c] * x[c] for c in range(r + 1, n))) / m[r][r]
    return x


def regression(y: list[float], x1: list[float], x2: list[float]) -> dict | None:
    """y = alpha + b1·x1 + b2·x2 by least squares: the fund's excess return on
    the stocks' and the trend fund's. alpha is per year; r2 the share of the
    fund's daily moves the two explain."""
    n = len(y)
    rows = [(1.0, a, b) for a, b in zip(x1, x2)]
    xtx = [[sum(r[i] * r[j] for r in rows) for j in range(3)] for i in range(3)]
    xty = [sum(r[i] * v for r, v in zip(rows, y)) for i in range(3)]
    coef = _solve(xtx, xty)
    if coef is None:
        return None
    fitted = [coef[0] + coef[1] * a + coef[2] * b for a, b in zip(x1, x2)]
    my = _mean(y)
    total = sum((v - my) ** 2 for v in y)
    resid = sum((v - f) ** 2 for v, f in zip(y, fitted))
    return {"alpha_pa": coef[0] * TRADING_DAYS, "beta_stocks": coef[1], "beta_trend": coef[2],
            "r2": 1 - resid / total if total else None, "days": n}


def _chain(returns: list[float]) -> float:
    total = 1.0
    for r in returns:
        total *= 1 + r
    return total - 1


def _above(xs: list[float], cash: list[float]) -> list[float]:
    """Returns above cash, day by day: the exchange rate both carry divides out."""
    return [(1 + x) / (1 + c) - 1 for x, c in zip(xs, cash)]


def _months(days: list[dt.date], returns: dict[str, list[float]],
            start: dt.date, end: dt.date) -> list[dict]:
    """Each calendar month wholly inside the window, every series chained
    over it. `days[i + 1]` is the day of `returns[k][i]`."""
    # A month the data enters or leaves halfway is not a month either.
    start, end = max(start, days[0]), min(end, days[-1])
    by_month: dict[tuple[int, int], list[int]] = {}
    for i, day in enumerate(days[1:]):
        by_month.setdefault((day.year, day.month), []).append(i)
    out = []
    for (y, m), at in sorted(by_month.items()):
        first = dt.date(y, m, 1)
        last = (dt.date(y + (m == 12), m % 12 + 1, 1)) - dt.timedelta(days=1)
        # The month's own weekdays, not its calendar edges: a series ending
        # on Friday the 29th holds the whole month.
        while last.weekday() > 4:
            last -= dt.timedelta(days=1)
        if first < start or last > end:
            continue
        out.append({"month": f"{y:04d}-{m:02d}", **{k: _chain([rs[i] for i in at]) for k, rs in returns.items()}})
    return out


def _years(days: list[dt.date], returns: dict[str, list[float]]) -> list[dict]:
    """Each calendar year, `partial` when the data holds only a part of it
    (the first days of January and the last of December are holidays)."""
    by_year: dict[int, list[int]] = {}
    for i, day in enumerate(days[1:]):
        by_year.setdefault(day.year, []).append(i)
    return [{"year": y, "from": days[at[0] + 1], "to": days[at[-1] + 1],
             "partial": days[at[0]] < dt.date(y - 1, 12, 24) or days[at[0] + 1] > dt.date(y, 1, 7)
             or days[at[-1] + 1] < dt.date(y, 12, 28),
             **{k: _chain([rs[i] for i in at]) for k, rs in returns.items()}}
            for y, at in sorted(by_year.items())]


def _margin(gap: list[float], yearly: bool) -> dict:
    """How far luck alone could carry a mean gap: 1.96 standard errors, per
    year or over the period. `settled` when the gap is beyond it; else the
    years of data it would take at the same pace."""
    n, mean, sd = len(gap), _mean(gap), _std(gap)
    error = 1.96 * sd / math.sqrt(n)
    settled = abs(mean) > error
    return {"margin": error * (TRADING_DAYS if yearly else n), "settled": settled,
            "years_needed": ((1.96 * sd / mean) ** 2 / TRADING_DAYS
                             if not settled and abs(mean) > 1e-9 else None)}


# In francs, what the holder gets; above cash, what the second franc did.
VALUE_LINES = ("fund", "replica", "stocks")
POCKET_LINES = ("leg", "trend")


def _index_lines(indices: dict | None, days: list[dt.date], levels: dict[str, list[float]],
                 stocks_above: list[float]) -> tuple[dict, dict]:
    """The rebuilt SG indices (`sg.indices`) on the window's days: ({key: one
    level or None a day}, {key: its figures}). Each line starts at the level
    of the line it is compared with, on its own first day -- 100 when it
    covers the window: their gap is the difference since then."""
    lines, stats = {}, {}
    for key, ref in (("sg_trend", "leg"), ("sg_cta", "trend")):
        built = (indices or {}).get(key)
        known = [i for i, d in enumerate(days) if built and d in built["levels"]]
        if len(known) - 1 < MIN_DAYS or len(known) != known[-1] - known[0] + 1:
            continue
        raw = [built["levels"][days[i]] for i in known]
        line: list[float | None] = [None] * len(days)
        for i, v in zip(known, raw):
            line[i] = levels[ref][known[0]] * v / raw[0]
        lines[key] = line
        a, z = known[0], known[-1]
        total, span = raw[-1] / raw[0] - 1, (days[z] - days[a]).days
        moves = _returns(raw)
        stats[key] = {"total": total, "annual": _annual(total, span),
                      "vol": _std(moves) * math.sqrt(TRADING_DAYS), "drawdown": _drawdown(raw),
                      "corr_stocks": _corr(moves, stocks_above[a:z]),
                      "from": days[a], "whole": a == 0 and z == len(days) - 1,
                      "published": sum(1 for d in built["pins"] if days[a] <= d <= days[z]),
                      "check": built["check"]}
    return lines, stats


def analyse(series: dict[str, list[tuple[dt.date, float]]], start: dt.date,
            end: dt.date, indices: dict | None = None) -> dict | None:
    """The fund against its replica over [start, end], or None when a series
    is missing. A window too short for statistics says so (`short`) and
    gives the date the comparison can start from (`since`). `indices`: the
    SG indices rebuilt day by day (`sg.indices`), drawn next to the pocket."""
    if any(not series.get(k) for k in NEEDED):
        return None
    maps = {k: dict(series[k]) for k in NEEDED}
    common = sorted(set.intersection(*(set(m) for m in maps.values())))
    if not common:
        return None
    since = common[0]
    upto = [d for d in common if d <= end]
    first = next((i for i, d in enumerate(upto) if d >= start), None)
    if first is None:
        return {"short": True, "since": since, "days": 0}
    base = max(first - 1, 0)
    days = upto[base:]
    if len(days) - 1 < MIN_DAYS:
        return {"short": True, "since": since, "days": max(len(days) - 1, 0)}

    r = {k: _returns([maps[k][d] for d in days]) for k in NEEDED}
    cash = r[CASH]
    lines = {
        "fund": r[FUND],
        "replica": [s + t - c for s, t, c in zip(r[STOCKS], r[TREND], cash)],
        "stocks": r[STOCKS],
        "leg": _above([f - s + c for f, s, c in zip(r[FUND], r[STOCKS], cash)], cash),
        "trend": _above(r[TREND], cash),
    }
    stocks_above, fund_above = _above(r[STOCKS], cash), _above(r[FUND], cash)
    levels = {k: _cumulate(v) for k, v in lines.items()}
    span = (days[-1] - days[0]).days

    stats = {}
    for k, rs in lines.items():
        total = levels[k][-1] / 100 - 1
        stats[k] = {"total": total, "annual": _annual(total, span),
                    "vol": _std(rs) * math.sqrt(TRADING_DAYS),
                    "drawdown": _drawdown(levels[k]),
                    "corr_stocks": _corr(_above(rs, cash) if k in VALUE_LINES else rs, stocks_above)}

    # The one gap: the pocket minus the trend fund, which is also the fund
    # minus its replica.
    yearly = stats["leg"]["annual"] is not None
    key = "annual" if yearly else "total"
    daily = [a - b for a, b in zip(lines["leg"], lines["trend"])]
    gap = {"value": stats["leg"][key] - stats["trend"][key], "yearly": yearly,
           "error_pa": _std(daily) * math.sqrt(TRADING_DAYS),
           "corr": _corr(lines["leg"], lines["trend"]), **_margin(daily, yearly)}
    fit = regression(fund_above, stocks_above, lines["trend"])

    above = {"stocks": stocks_above, "fund": fund_above, "leg": lines["leg"], "trend": lines["trend"]}
    months = _months(days, above, start, end)
    down = sorted((m for m in months if m["stocks"] < 0), key=lambda m: m["stocks"])
    falls = ({"months": len(down), "of": len(months),
              **{k: _mean([m[k] for m in down]) for k in above},
              "leg_up": sum(1 for m in down if m["leg"] > 0),
              "worst": down[:5]} if down else None)

    drawn, index_stats = _index_lines(indices, days, levels, stocks_above)

    # At most ~260 points on screen: every n-th day, the last kept.
    step = max(1, len(days) // 260)
    keep = [i for i in range(len(days)) if i % step == 0 or i == len(days) - 1]
    out = {
        "short": False, "since": since, "from": days[0], "to": days[-1],
        "days": len(days) - 1, "span_days": span,
        "rows": [{"date": days[i], **{k: round(levels[k][i], 3) for k in lines},
                  **{k: None if v[i] is None else round(v[i], 3) for k, v in drawn.items()}} for i in keep],
        "stats": stats, "indices": index_stats, "gap": gap, "regression": fit, "falls": falls,
        "years": _years(days, lines),
    }
    out["verdict"] = verdict(out)
    out["headline"] = headline(out["verdict"])
    return out


def same_money(series: dict[str, list[tuple[dt.date, float]]], holdings: list[dict],
               name: str, quantity: float, value: float) -> dict | None:
    """What the holder's own purchases would be worth had each gone, the same
    day, into the S&P 500 alone or into the replica. Every change in the
    share count is a purchase (or a sale, taken out the same way); today's
    value of its shares is scaled by how much better or worse the other
    choice did since, both with dividends reinvested.

    None when the journal does not account for the shares held today: a
    comparison on part of the purchases would pass for the whole."""
    if any(not series.get(k) for k in NEEDED) or not holdings or not quantity:
        return None
    maps = {k: dict(series[k]) for k in NEEDED}
    days = sorted(set.intersection(*(set(m) for m in maps.values())))
    if len(days) < 2:
        return None
    r = {k: _returns([maps[k][d] for d in days]) for k in NEEDED}
    levels = {"fund": _cumulate(r[FUND]), "stocks": _cumulate(r[STOCKS]),
              "replica": _cumulate([s + t - c for s, t, c in zip(r[STOCKS], r[TREND], r[CASH])])}
    lots, held = [], 0.0
    for row in sorted(holdings, key=lambda h: str(h["date"])):
        shares = float((row.get("shares") or {}).get(name, 0.0))
        if abs(shares - held) > 1e-6:
            lots.append((dt.date.fromisoformat(str(row["date"])[:10]), shares - held))
        held = shares
    if not lots or abs(held - quantity) > 0.005 * quantity or lots[0][0] < days[0]:
        return None
    totals = {"stocks": 0.0, "replica": 0.0}
    for day, shares in lots:
        at = max((i for i, d in enumerate(days) if d <= day), default=0)
        for k in totals:
            ratio = (levels[k][-1] / levels[k][at]) / (levels["fund"][-1] / levels["fund"][at])
            totals[k] += value * shares / held * ratio
    return {"since": lots[0][0], "purchases": sum(1 for _, n in lots if n > 0), **totals}


INDEX_KEYS = ("sg_trend", "sg_cta", "dbmf")


def pocket(rsst: float, sptr: float) -> float:
    """RSST's trend pocket over a period, in %, net of all its fees: the
    fund with the S&P 500 taken out, the mean of the multiplicative and the
    additive readings (they part a little in a big year)."""
    mult = ((1 + rsst / 100) / (1 + sptr / 100) - 1) * 100
    return (mult + (rsst - sptr)) / 2


def excess(x: float, cash: float) -> float:
    """A return above cash, in %: what a trend index adds over its T-bills."""
    return ((1 + x / 100) / (1 + cash / 100) - 1) * 100


def load_periods(path) -> dict | None:
    """`data/trend_periods.json` as written ({rows, meta}), or None."""
    import json
    from pathlib import Path
    path = Path(path)
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def _against_indices(total: dict, start: dt.date | None, tie_within: float, settled: bool | None = None) -> str:
    """The table in two sentences; a gap of at most `tie_within` points, what
    the figures are good to, is a tie. `settled`: beyond luck or not, None
    when no daily series can tell."""
    gap, other = total["gap_trend"], total["gap_cta"]
    tie = abs(gap) <= tie_within
    since = f"Depuis le {start:%d.%m.%Y}, la" if start else "La"
    first = (f"{since} poche trend a fait {_pct(total['pocket'] / 100)} au-dessus du cash, "
             f"son indice {_pct(total['sg_trend'] / 100)} : "
             + ("à égalité, à la précision de ces chiffres." if tie
                else f"{_points(gap / 100)}"
                + {None: ".", True: ", plus que le hasard n'explique.",
                   False: ", ce que le hasard peut expliquer."}[settled]))
    return first + (f" DBMF, lui, a fait {_points(other / 100)} par rapport au sien : "
                    + ("c'est un repère exigeant." if other > 5 else "un repère ordinaire." if other > -5
                       else "un repère facile à battre."))


def _measured(series: dict | None, start: dt.date, end: dt.date) -> dict | None:
    """The pocket and DBMF above cash from one day to another, in %, chained
    from the daily series; None when those do not cover it."""
    if not series or any(not series.get(k) for k in NEEDED):
        return None
    maps = {k: dict(series[k]) for k in NEEDED}
    days = sorted(set.intersection(*(set(m) for m in maps.values())))
    if not days or days[0] > start or days[-1] < end - dt.timedelta(days=5):
        return None
    base = max(i for i, d in enumerate(days) if d <= start)
    days = [d for d in days[base:] if d <= end]
    r = {k: _returns([maps[k][d] for d in days]) for k in NEEDED}
    leg = [f - s + c for f, s, c in zip(r[FUND], r[STOCKS], r[CASH])]
    return {"pocket": _chain(_above(leg, r[CASH])) * 100, "dbmf": _chain(_above(r[TREND], r[CASH])) * 100}


def by_year(series: dict | None, indices: dict | None, end: dt.date) -> dict | None:
    """The trend pocket against the SG Trend Index and DBMF against the SG CTA
    Index, year by year since both indices and the fund are known, chained
    from the same days as the curve. None without the rebuilt indices."""
    if not indices or any(k not in indices for k in ("sg_trend", "sg_cta")) or not series \
            or any(not series.get(k) for k in NEEDED):
        return None
    maps = {k: dict(series[k]) for k in NEEDED}
    built = {k: indices[k]["levels"] for k in ("sg_trend", "sg_cta")}
    days = sorted(d for d in set.intersection(*(set(m) for m in (*maps.values(), *built.values()))) if d <= end)
    if len(days) - 1 < MIN_DAYS:
        return None
    r = {k: _returns([maps[k][d] for d in days]) for k in NEEDED}
    returns = {"pocket": _above([f - s + c for f, s, c in zip(r[FUND], r[STOCKS], r[CASH])], r[CASH]),
               "dbmf": _above(r[TREND], r[CASH]),
               **{k: _returns([lv[d] for d in days]) for k, lv in built.items()}}

    def read(values: dict) -> dict:
        got = {k: round(values[k] * 100, 4) for k in ("pocket", *INDEX_KEYS)}
        return {**got, "gap_trend": round(got["pocket"] - got["sg_trend"], 4),
                "gap_cta": round(got["dbmf"] - got["sg_cta"], 4)}
    rows = [{"period": f"{y['year']}{' (partielle)' if y['partial'] else ''}", **read(y),
             "sources": f"{y['from']:%d.%m.%Y} → {y['to']:%d.%m.%Y}, calculé jour par jour"}
            for y in _years(days, returns)]
    total = read({k: _chain(v) for k, v in returns.items()})
    settled = _margin([a - b for a, b in zip(returns["pocket"], returns["sg_trend"])], False)["settled"]
    return {"rows": rows, "total": total, "note": "", "estimated": False, "daily": True,
            "reading": _against_indices(total, days[0], 0.5, settled)}


def periods(path, series: dict | None = None) -> dict | None:
    """The trend pocket against the SG Trend Index, and DBMF against the SG
    CTA Index (its own index), period by period and cumulated, from
    `data/trend_periods.json` -- returns gathered by hand (the
    `analyse-poche-trend-rsst` skill), each row with its sources: what the
    panel shows while the rebuilt indices are not there (`by_year`).

    The pocket and DBMF do have daily `series`: given them, both are chained
    from the days, so the table says what the curve draws. Taking a year's
    S&P 500 off a year's RSST instead (`pocket`, the fallback) misses the
    daily rebalancing, by more than a point in a year like 2024."""
    raw = load_periods(path)
    if raw is None:
        return None
    rows = sorted(raw.get("rows") or [], key=lambda r: r.get("ordre", 0))
    if not rows:
        return None
    cum = {k: 1.0 for k in ("pocket", *INDEX_KEYS)}
    out = []
    for r in rows:
        read = {"pocket": pocket(r["rsst"], r["sptr"]),
                **{k: excess(r[k], r["cash"]) for k in INDEX_KEYS}}
        if r.get("debut") and r.get("fin"):
            read.update(_measured(series, dt.date.fromisoformat(r["debut"]),
                                  dt.date.fromisoformat(r["fin"])) or {})
        for k in cum:
            cum[k] *= 1 + read[k] / 100
        out.append({"period": r["periode"], **{k: round(v, 4) for k, v in read.items()},
                    "gap_trend": round(read["pocket"] - read["sg_trend"], 4),
                    "gap_cta": round(read["dbmf"] - read["sg_cta"], 4),
                    "sources": r.get("sources", "")})
    total = {k: round((v - 1) * 100, 2) for k, v in cum.items()}
    total["gap_trend"] = round(total["pocket"] - total["sg_trend"], 2)
    total["gap_cta"] = round(total["dbmf"] - total["sg_cta"], 2)
    # A gathered figure is good to about a point, n of them chained to about
    # the square root of n.
    start = dt.date.fromisoformat(rows[0]["debut"]) if rows[0].get("debut") else None
    note = next((m["value"] for m in raw.get("meta") or [] if m.get("label") == "Collecte"), "")
    return {"rows": out, "total": total, "note": note, "daily": False,
            "reading": _against_indices(total, start, math.sqrt(len(rows))),
            "estimated": any("est." in r.get("sources", "") or "déduit" in r.get("sources", "")
                             for r in rows)}


def _pct(v: float, signed: bool = True) -> str:
    text = f"{abs(v) * 100:.1f}"
    return (("+" if v >= 0 else "−") if signed else "") + text + " %"


def _points(v: float) -> str:
    return ("+" if v >= 0 else "−") + f"{abs(v) * 100:.1f} pts"


def verdict(read: dict) -> list[dict]:
    """The question, cut into the five it is made of, each answered from the
    figures: `id`, `question`, `answer` (a word or two), `text`, `tone`."""
    out = []
    fit, st, gap, falls = read["regression"], read["stats"], read["gap"], read["falls"]
    unit = " par an" if gap["yearly"] else " sur la période"
    key = "annual" if gap["yearly"] else "total"

    def say(id_: str, question: str, answer: str, text: str, tone: str) -> None:
        out.append({"id": id_, "question": question, "answer": answer, "text": text, "tone": tone})

    if fit:
        b = fit["beta_stocks"]
        ok = 0.85 <= b <= 1.2
        say("stocks", "Le franc d'actions est-il là ?", "Oui" if ok else "Pas comme promis",
            f"Quand le S&P 500 bouge de 1 %, cette part du fonds bouge de {b:.2f} % (1 visé).",
            "good" if ok else "warn")
        b, corr = fit["beta_trend"], gap["corr"] or 0.0
        ok = b >= 0.6 and corr >= 0.6
        say("trend", "Le franc de trend est-il là ?", "Oui" if ok else "Pas nettement",
            f"Il suit DBMF, un autre fonds trend, avec un bêta de {b:.2f} et une corrélation de {corr:.2f}"
            " (deux modèles différents : 1 n'est pas attendu).", "good" if ok else "warn")

    text = (f"Au-dessus du cash, sa poche trend a fait {_pct(st['leg'][key])}{unit}, DBMF {_pct(st['trend'][key])}. "
            f"L'écart est de {_points(gap['value'])}, à ±{gap['margin'] * 100:.1f} près")
    if abs(gap["value"]) < 0.005:
        answer, tone = "Oui", "good"
        text += "."
    elif gap["settled"]:
        answer, tone = ("Oui, mieux", "good") if gap["value"] > 0 else ("Non", "bad")
        text += " : plus que le hasard n'explique."
    else:
        answer, tone = ("Oui, jusqu'ici", "good") if gap["value"] > 0 else ("Pas jusqu'ici, sans preuve", "warn")
        text += " : le hasard peut l'expliquer."
        years = gap["years_needed"]
        if years is not None and years < 100:
            text += f" À ce rythme, il faudrait environ {max(1, round(years))} ans de données pour trancher."
    # DBMF is one fund: the index of the large trend funds says whether it is
    # the pocket that lags or DBMF that stands out.
    index = read["indices"].get("sg_trend")
    if index and index["whole"] and index[key] is not None:
        text += f" L'indice des grands fonds trend, SG Trend, a fait {_pct(index[key])}{unit}."
    say("model", "Ce trend rend-il autant que DBMF ?", answer, text, tone)

    fund, stocks = st["fund"], st["stocks"]
    ahead = fund["total"] - stocks["total"]
    say("worth", "A-t-il fait mieux que le S&P 500 seul ?",
        "Pareil" if abs(ahead) < 0.005 else "Oui" if ahead > 0 else "Non",
        f"100 CHF en valent {100 * (1 + fund['total']):.0f}, contre {100 * (1 + stocks['total']):.0f} dans le S&P 500. "
        f"Pire baisse : {_pct(fund['drawdown'])}, contre {_pct(stocks['drawdown'])}.",
        "good" if ahead >= 0.005 else "warn" if ahead > -0.005 else "bad")

    if falls:
        share = falls["leg_up"] / falls["months"]
        helps = falls["leg"] > 0 and share >= 0.5
        hurts = falls["leg"] < 0 and share <= 0.5
        say("falls", "Amortit-il les baisses ?", "Oui" if helps else "Non" if hurts else "Une fois sur deux",
            f"Sur {falls['months']} mois de baisse du S&P 500, la poche trend en a gagné {falls['leg_up']} ; "
            f"en moyenne {_pct(falls['leg'])}, quand le S&P 500 faisait {_pct(falls['stocks'])} "
            f"et DBMF {_pct(falls['trend'])}.",
            "good" if helps else "bad" if hurts else "warn")
    return out


def headline(answers: list[dict]) -> dict:
    """The panel's title, answered: the exposure first (what the fund
    controls), then whether it paid (what the market decided)."""
    tone = {a["id"]: a["tone"] for a in answers}
    if any(tone.get(k, "good") != "good" for k in ("stocks", "trend")):
        return {"tone": "warn", "text": "Pas comme promis : l'exposition annoncée ne se retrouve pas dans ses mouvements."}
    if tone["worth"] == "good":
        return {"tone": "good", "text": "Oui : l'exposition promise est là, et le second franc a payé."}
    return {"tone": "warn", "text": "À moitié : l'exposition promise est là, mais le second franc "
                                    "n'a rien ajouté au S&P 500 seul."}
