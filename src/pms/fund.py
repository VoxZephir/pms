"""Could the stacked fund close? A due diligence of RSST (`docs/epargne.md`).

`stacked.py` asks whether the fund does its job; this asks whether it will
still be there. Two kinds of facts, kept apart:

- what moves, read by `--fund` (and once a day by `--refresh`) into
  `data/fund.json`: the assets and shares of the fund and of its sisters, from
  the issuer's own daily files; the fund's page (spread, and any word of a
  liquidation); the supplements filed with the SEC, where a closure is
  announced;
- what only a reader finds in a report -- who runs it, who gets the fee, what
  the managers own -- written below with the day it was read and its document
  (the `due-diligence` skill reads them again). Public facts about a fund, no
  one's own data.

Money entering and leaving is read in the *shares* outstanding: assets also
move with the market.
"""

from __future__ import annotations

import csv
import datetime as dt
import html
import io
import json
import re
import urllib.request
from pathlib import Path

NAME = "fund.json"
FUND = "RSST"
# What each sister stacks.
FAMILY = {
    "RSST": "actions US + trend", "RSSB": "actions monde + obligations",
    "RSBT": "obligations + trend", "RSSY": "actions US + portage",
    "RSIT": "actions internationales + trend", "RSBA": "obligations + arbitrage de fusions",
    "RSBY": "obligations + portage", "RSSX": "actions US + or et bitcoin",
}
HOLDINGS = "https://static.returnstackedetfs.com/data/TidalFG_Holdings_{}.csv"
PAGE = "https://www.returnstackedetfs.com/rsst-return-stacked-us-stocks-managed-futures/"
FILINGS = "https://data.sec.gov/submissions/CIK0001924868.json"      # Tidal Trust II
# A filing names its fund only in its file name, when it does.
OURS = re.compile(r"newfound|return-?stack|(?<![a-z])rs(?:st|sb|bt|sy|it|ba|by|sx)(?![a-z])")

# ---------------------------------------------------------------- read by hand
CHECKED = dt.date(2026, 12, 23)
# Two reports a year: past this, one has come out since.
REREAD = dt.timedelta(days=200)
THRESHOLD = 50.0        # M$: under it, 92 % of the ETFs closed in 2025
FEE = 0.0095            # what the issuer takes, of assets, per year

_PDF = "https://www.returnstackedetfs.com/wp-content/uploads/pdf/"
SOURCES = {
    "daily": ("fichier quotidien de l'émetteur", HOLDINGS.format(FUND)),
    "page": ("page du fonds", PAGE),
    "semi": ("rapport semestriel au 31.07.2026", _PDF + "Return-Stacked-Semi-Annual-Financials-Other-Info-7-31-26.pdf"),
    "annual": ("rapport annuel au 31.01.2026", _PDF + "Return-Stacked-Financials-Other-Info-1.31.26.pdf"),
    "prospectus": ("prospectus du 27.04.2026", _PDF + "return-PRO.pdf"),
    "sai": ("complément au prospectus (SAI)", _PDF + "return-SAI.pdf"),
    "control": ("note du 27.02.2025 sur le contrôle de Newfound", _PDF + "Info-Statement-CIC-Dec-2024-2.27.25-WEB.pdf"),
    "quarter": ("commentaire trimestriel au 30.09.2026", _PDF + "Return-Stacked-Q3-2026-Commentary.pdf"),
    "cerulli": ("Cerulli, par InvestmentNews", "https://www.investmentnews.com/etfs/active-etfs-dominate-us-product-launches-as-closures-stay-in-check/267083"),
    "sec": ("SEC, bulletin sur la liquidation d'un fonds", "https://www.investor.gov/introduction-investing/general-resources/news-alerts/alerts-bulletins/investor-bulletins/investor-bulletin-fund-liquidation"),
}

# (day, assets in M$, shares or None) from the audited reports, then the quarter's.
HISTORY = [
    ("2024-01-31", 57.999, 2_900_000), ("2025-01-31", 282.674, 11_350_000),
    ("2026-01-31", 344.251, 11_650_000), ("2026-07-31", 480.306, 14_775_000),
    ("2026-09-30", 575.86, None),
]
FAMILY_BEFORE = ("2026-09-30", {"RSSB": 489.44, "RSBT": 164.08, "RSST": 575.86, "RSIT": 80.13,
                                "RSSY": 99.79, "RSBY": 56.56, "RSBA": 51.53, "RSSX": 102.15})

UNKNOWN = [
    "Le courtier qui garde la marge des futures : aucun document lu ne le nomme.",
    "Qui décide derrière les parts tenues chez les courtiers : la SAI ne donne que les dépositaires.",
    "Le préavis en cas de fermeture : aucun document du fonds n'en fixe un, et la SEC dit qu'il varie.",
    "Les comptes de Newfound et de ReSolve, deux sociétés privées : rien de public.",
    "Le traitement fiscal suisse d'une liquidation : pas vérifié.",
]


# --------------------------------------------------------------------- capture
def _get(url: str) -> str:
    request = urllib.request.Request(url, headers={"User-Agent": "personal-finance-app/1.0"})
    with urllib.request.urlopen(request, timeout=30) as response:
        return response.read().decode("utf-8-sig", errors="replace")


def load(path: Path) -> dict:
    try:
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return raw if isinstance(raw, dict) else {}


def read_holdings(text: str, ticker: str) -> tuple[str, float, int]:
    """(day, net assets in M$, shares outstanding) from the issuer's file,
    which repeats the three on every line."""
    row = next(csv.DictReader(io.StringIO(text)), None)
    if not row or row.get("Account") != ticker:
        raise ValueError("not this fund's file")
    try:
        day = dt.datetime.strptime(row["Date"], "%m/%d/%Y").date()
        assets, shares = float(row["NetAssets"]) / 1e6, int(float(row["SharesOutstanding"]))
    except (KeyError, TypeError) as exc:
        raise ValueError("columns changed") from exc
    if assets <= 0 or shares <= 0:
        raise ValueError("no assets")
    return day.isoformat(), round(assets, 3), shares


def read_page(text: str) -> dict:
    """What the fund's page prints: spread, premium and fee in %, and whether
    it speaks of a liquidation. A label that is gone is left out."""
    text = re.sub(r"(?s)<(script|style)\b.*?</\1>", " ", text)
    text = " ".join(html.unescape(re.sub(r"<[^>]+>", " ", text)).split())
    out: dict = {"notice": bool(re.search(r"liquidat|fund clos(?:ure|ing)|cease trading", text, re.I))}
    for key, label in (("spread", r"Median 30 Day Spread\*?"), ("premium", "Premium/Discount Percentage"),
                       ("fee", "Expense Ratio")):
        found = re.search(label + r"\s*(-?[\d.]+)\s*%", text)
        if found:
            out[key] = float(found[1])
    if len(out) == 1:
        raise ValueError("no figure on the page")
    return out


def read_filings(text: str) -> list[list[str]]:
    """[day, file name] of the prospectus supplements (form 497) filed under
    the family's name, the latest first."""
    recent = json.loads(text)["filings"]["recent"]
    return sorted(([day, name] for form, day, name in
                   zip(recent["form"], recent["filingDate"], recent["primaryDocument"])
                   if form == "497" and OURS.search(name.lower())), reverse=True)


def capture(path: Path, fetcher=_get, today: dt.date | None = None) -> dict:
    """Read the sources and fold them into `path`: one dated point per fund,
    never rewriting another day's. Each source on its own; the ones that
    failed are in `failed`, and what they said before is kept, with its day."""
    raw, failed = load(path), []
    day = (today or dt.date.today()).isoformat()
    sizes = raw.setdefault("sizes", {})
    for ticker in FAMILY:
        try:
            when, assets, shares = read_holdings(fetcher(HOLDINGS.format(ticker)), ticker)
        except (OSError, ValueError):
            failed.append(ticker)
            continue
        kept = [p for p in sizes.get(ticker, []) if p[0] != when]
        sizes[ticker] = sorted([*kept, [when, assets, shares]])
    for key, url, read in (("page", PAGE, read_page), ("filings", FILINGS, read_filings)):
        try:
            raw[key] = {"on": day, "read": read(fetcher(url))}
        except (OSError, ValueError, KeyError, TypeError):
            failed.append({"page": "page du fonds", "filings": "dépôts SEC"}[key])
    if len(failed) < len(FAMILY) + 2:
        Path(path).write_text(json.dumps(raw, ensure_ascii=False, indent=1), encoding="utf-8")
    return {**raw, "failed": failed}


def held(data_dir: Path) -> bool:
    """Whether the portfolio holds the fund: nobody else needs its files."""
    positions = load(Path(data_dir) / "ibkr.json").get("positions") or []
    return any(str(p.get("name", "")).upper() == FUND for p in positions)


# ------------------------------------------------------------------- judgement
def _m(value: float) -> str:
    return f"{value / 1000:.1f} Md$" if value >= 1000 else f"{value:.0f} M$"


def _signed(share: float) -> str:
    return f"{'+' if share >= 0 else '−'}{abs(share) * 100:.0f} %"


def _day(text: str) -> str:
    return f"{dt.date.fromisoformat(text):%d.%m.%Y}"


def _since(points: list, low: int, high: int) -> tuple[str, float] | None:
    """(day, change in the shares) against the closest point to `low` days
    before the last, no older than `high`; None when there is none."""
    known = [p for p in points if p[2]]
    if not known:
        return None
    last = dt.date.fromisoformat(known[-1][0])
    old = [p for p in known if low <= (last - dt.date.fromisoformat(p[0])).days <= high]
    return (old[-1][0], known[-1][2] / old[-1][2] - 1) if old else None


def read(path: Path, today: dt.date | None = None) -> dict:
    """The due diligence as the page shows it. Without a capture, the
    reports' own figures, with their days."""
    today = today or dt.date.today()
    raw = load(path)
    sizes = raw.get("sizes") or {}
    captured = {p[0]: list(p) for p in sizes.get(FUND, [])}
    points = sorted({**{h[0]: list(h) for h in HISTORY}, **captured}.values())
    day, assets, _ = points[-1]

    before_day, before = FAMILY_BEFORE
    family = []
    for ticker, what in FAMILY.items():
        latest = sizes.get(ticker, [])[-1:] or [[before_day, before[ticker], None]]
        now = latest[0][1]
        family.append({"ticker": ticker, "what": what, "date": latest[0][0], "assets": now,
                       "before": before[ticker], "small": now < THRESHOLD,
                       "change": now / before[ticker] - 1 if latest[0][0] > before_day else None})
    family.sort(key=lambda f: -f["assets"])
    page = (raw.get("page") or {}).get("read") or {}
    filings = [f for f in (raw.get("filings") or {}).get("read") or [] if f[0] > CHECKED.isoformat()]

    answers = _answers(points, family, before_day, page)
    alerts = []
    if page.get("notice"):
        alerts.append("La page du fonds parle de liquidation ou de fermeture : à lire tout de suite.")
    for when, name in filings:
        alerts.append(f"Supplément au prospectus déposé le {_day(when)} ({name}), pas encore relu : "
                      "c'est par là qu'une fermeture s'annonce.")
    return {
        "headline": _headline(answers, assets, bool(page.get("notice"))), "verdict": answers,
        "alerts": alerts, "as_of": day, "threshold": THRESHOLD,
        "sizes": [{"date": p[0], "assets": p[1], "shares": p[2]} for p in points],
        "family": family, "family_before": before_day, "unknown": UNKNOWN,
        "checked": CHECKED, "reread": today - CHECKED > REREAD,
        "watched": {k: (raw.get(k) or {}).get("on") for k in ("page", "filings")},
    }


def _answers(points: list, family: list[dict], before_day: str, page: dict) -> list[dict]:
    out = []

    def say(id_: str, question: str, answer: str, text: str, tone: str, *sources: str) -> None:
        out.append({"id": id_, "question": question, "answer": answer, "text": text, "tone": tone,
                    "sources": [{"name": SOURCES[s][0], "url": SOURCES[s][1]} for s in sources]})

    day, assets, _ = points[-1]
    times = assets / THRESHOLD
    text = (f"{_m(assets)} au {_day(day)}. 92 % des ETF américains fermés en 2025 avaient moins de "
            f"{_m(THRESHOLD)} : il fait {times:.1f} fois cette taille. ")
    if times > 1:
        text += (f"Pour y descendre, il faudrait que {(1 - 1 / times) * 100:.0f} % de l'argent sorte. "
                 f"Après une chute de moitié, il en resterait {_m(assets / 2)}.")
    say("size", "Est-il assez gros ?", "Oui, largement" if times >= 4 else "Oui, sans marge" if times >= 2 else "Non",
        text, "good" if times >= 4 else "warn" if times >= 2 else "bad", "daily", "cerulli")

    year, recent = _since(points, 300, 800), _since(points, 60, 200)
    if year:
        change = year[1]
        worst = min(change, 2 * recent[1]) if recent else change
        tone = "good" if worst >= -0.05 else "warn" if worst >= -0.3 else "bad"
        text = f"Parts en circulation, que la bourse ne fait pas bouger : {_signed(change)} depuis le {_day(year[0])}"
        text += f", {_signed(recent[1])} depuis le {_day(recent[0])}." if recent else "."
        say("flows", "L'argent entre-t-il ou sort-il ?",
            {"good": "Il entre" if change > 0.05 else "Il reste", "warn": "Il sort un peu", "bad": "Il sort"}[tone],
            text + " Mais il tourne : de février à juillet 2026, 385 M$ sont entrés et 287 M$ sortis.",
            tone, "daily", "semi", "annual")

    total = sum(f["assets"] for f in family)
    own = next(f["assets"] for f in family if f["ticker"] == FUND)
    say("owner", "L'émetteur a-t-il intérêt à le garder ?", "Oui",
        f"C'est {'son plus gros fonds' if family[0]['ticker'] == FUND else 'un de ses fonds'} : "
        f"{own / total * 100:.0f} % des {_m(total)} de la gamme, et environ {assets * FEE:.1f} M$ de frais par an. "
        "Newfound et ReSolve touchent ce qui reste une fois les coûts payés, et comblent le manque s'il y en a un : "
        "un petit fonds leur coûte, celui-ci leur rapporte.",
        "good", "daily", "prospectus")

    small = [f for f in family if f["small"]]
    if small:
        names = " et ".join(f"{f['ticker']} ({_m(f['before'])} → {_m(f['assets'])})" for f in small)
        text = (f"Sous {_m(THRESHOLD)}, depuis le {_day(before_day)} : {names}. "
                "Leur fermeture ne toucherait pas RSST, mais elle dirait que la gamme se resserre.")
    else:
        text = f"Aucun des {len(family)} fonds de la gamme n'est sous {_m(THRESHOLD)}."
    say("family", "Le reste de la gamme tient-il ?", f"{len(small)} fonds sur {len(family)} sont fragiles" if small else "Oui",
        text, "warn" if small else "good", "daily", "quarter")

    say("team", "L'équipe peut-elle tenir ?", "Elle dépend d'une personne",
        "Cinq gérants : Corey Hoffstein (Newfound) ; Rodrigo Gordillo, Adam Butler, Michael Philbrick et "
        "Andrew Butler (ReSolve), le dernier arrivé en 2026, les autres là depuis le lancement en 2023. "
        "Depuis le rachat des parts de son associé, en décembre 2024, Hoffstein contrôle seul Newfound. "
        "Le modèle de trend vient de ReSolve. L'adviser, Tidal (47 Md$, 376 fonds au 31.03.2026), peut remplacer "
        "un sous-gérant sans vote des porteurs.",
        "warn", "prospectus", "control")
    say("skin", "Les gérants y mettent-ils leur argent ?", "Un seul nettement",
        "Au 31.01.2026, Hoffstein avait entre 100'001 et 500'000 $ de RSST ; Gordillo, Adam Butler et Philbrick, "
        "entre 10'001 et 50'000 $ chacun ; Andrew Butler, rien.", "warn", "sai")
    say("structure", "L'argent est-il en sûreté ?", "Oui, à une part près",
        "Les titres sont gardés par U.S. Bank, les comptes audités par Cohen & Company. Le trend passe par des futures "
        "cotés, garantis par la chambre de compensation, en partie dans une filiale aux Caïmans. La part exposée à un "
        "courtier est la marge : 58.5 M$ au 31.07.2026, 12 % du fonds.",
        "good", "semi", "sai")
    say("holders", "Quelqu'un peut-il partir d'un coup ?", "On ne peut pas le voir",
        "Au 30.03.2026, 79 % des parts étaient chez Schwab (52 %) et Fidelity (27 %). Ce sont des dépositaires : "
        "derrière, beaucoup de clients, ou quelques conseillers qui bougent ensemble. Rien ne le dit.",
        "warn", "sai")

    if page.get("spread") is not None:
        spread, premium = page["spread"], page.get("premium")
        fine = spread <= 0.3 and abs(premium or 0) <= 0.5
        text = f"Écart achat-vente médian de {spread:.2f} % sur 30 jours"
        text += f", cours à {premium:+.2f} % de la valeur des actifs. ".replace("-", "−") if premium is not None else ". "
        say("market", "Peut-on en sortir au bon prix ?", "Oui" if fine else "Avec une perte",
            text + f"Frais : {page.get('fee', 0.99):.2f} % par an.", "good" if fine else "warn", "page")

    say("closing", "Et s'il ferme quand même ?", "Ta part revient en cash",
        "Un fonds qui ferme vend ses actifs et verse à chacun sa part, en cash, moins les coûts de fermeture. "
        "On peut aussi vendre avant le dernier jour de cotation. Ce qu'on perd : le choix de la date, et quelques jours "
        "hors du marché. Le montage se refait avec un ETF S&P 500 et un fonds trend, mais sans le levier : "
        "la réplique mesurée plus haut suppose un emprunt au taux des bons du Trésor.",
        "good", "sec", "sai")
    return out


def _headline(answers: list[dict], assets: float, notice: bool) -> dict:
    """What can close a fund is its size and its flows; the rest is what to
    watch."""
    tone = {a["id"]: a["tone"] for a in answers}
    if notice:
        return {"tone": "bad", "text": "La page du fonds parle de liquidation : à lire tout de suite."}
    core = (tone["size"], tone.get("flows", "warn"))
    if "bad" in core:
        return {"tone": "bad", "text": "Le risque est réel : le fonds est petit, ou se vide."}
    if "warn" in core:
        return {"tone": "warn", "text": "Pas de danger immédiat, mais la marge se réduit : à suivre."}
    return {"tone": "good", "text": f"Peu probable aujourd'hui : {assets / THRESHOLD:.0f} fois la taille sous laquelle "
                                    "presque toutes les fermetures arrivent, et l'argent ne part pas."}
