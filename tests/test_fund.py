"""Could the stacked fund close (`fund.py`): invented files of the issuer's
and the SEC's shape."""

from __future__ import annotations

import datetime as dt
import json

import pytest

from pms import fund, refresh

D = dt.date
HEAD = "Date,Account,StockTicker,Weightings,NetAssets,SharesOutstanding,CreationUnits\n"


def _csv(ticker: str, assets: float, shares: int, day: str = "03/12/2031") -> str:
    return HEAD + "".join(f"{day},{ticker},{line},50.00%,{assets},{shares},10.0\n" for line in ("AAA", "BBB"))


PAGE = """<script>var x = "liquidation";</script><table><tr><td>Expense Ratio</td><td>0.99%</td></tr>
<tr><td>Premium/Discount Percentage</td><td>-0.04%</td></tr>
<tr><td>Median 30 Day Spread*</td><td>0.16%</td></tr></table>"""


def _filings(*rows) -> str:
    form, day, name = zip(*rows)
    return json.dumps({"filings": {"recent": {"form": form, "filingDate": day, "primaryDocument": name}}})


QUIET = _filings(("497", "2031-01-05", "autre-497_010531.htm"), ("497K", "2031-01-05", "rsst-497k.htm"))


def _fetch(assets: float = 500e6, shares: int = 16_000_000, page: str = PAGE, filings: str = QUIET,
           small: float = 80e6, down: tuple = ()):
    def fetch(url: str) -> str:
        if any(d in url for d in down):
            raise OSError("down")
        if url == fund.PAGE:
            return page
        if url == fund.FILINGS:
            return filings
        ticker = next(t for t in fund.FAMILY if url == fund.HOLDINGS.format(t))
        return _csv(ticker, *((assets, shares) if ticker == fund.FUND else (small, 4_000_000)))
    return fetch


def _tone(read: dict) -> dict:
    return {a["id"]: a["tone"] for a in read["verdict"]}


def test_a_day_is_captured_once_and_the_others_are_kept(tmp_path):
    path = tmp_path / fund.NAME
    assert fund.capture(path, _fetch())["failed"] == []
    fund.capture(path, _fetch(assets=510e6))                     # the same day, corrected
    assert fund.load(path)["sizes"]["RSST"] == [["2031-03-12", 510.0, 16_000_000]]
    later = lambda url: _fetch()(url).replace("03/12/2031", "03/13/2031")  # noqa: E731
    fund.capture(path, later)
    assert [p[0] for p in fund.load(path)["sizes"]["RSST"]] == ["2031-03-12", "2031-03-13"]


def test_a_source_down_costs_only_itself(tmp_path):
    path = tmp_path / fund.NAME
    fund.capture(path, _fetch(), today=D(2031, 3, 12))
    snap = fund.capture(path, _fetch(down=("RSSX", "sec.gov")), today=D(2031, 3, 13))
    assert snap["failed"] == ["RSSX", "dépôts SEC"]
    assert snap["filings"]["on"] == "2031-03-12" and snap["page"]["on"] == "2031-03-13"
    assert snap["sizes"]["RSSX"]                                 # what it said before stays
    empty = tmp_path / "rien.json"
    fund.capture(empty, _fetch(down=("http",)))
    assert not empty.exists()


def test_a_file_that_changed_is_refused_not_misread():
    with pytest.raises(ValueError):
        fund.read_holdings(_csv("RSSB", 1e8, 1000), "RSST")      # another fund's
    with pytest.raises(ValueError):
        fund.read_holdings(_csv("RSST", 1e8, 1000).replace("NetAssets", "Net"), "RSST")
    with pytest.raises(ValueError):
        fund.read_holdings("<html>", "RSST")
    with pytest.raises(ValueError):
        fund.read_page("<p>rien</p>")


def test_the_page_is_read_as_printed_and_its_scripts_are_not():
    assert fund.read_page(PAGE) == {"notice": False, "spread": 0.16, "premium": -0.04, "fee": 0.99}
    assert fund.read_page(PAGE + "<p>The Board approved the Fund's liquidation.</p>")["notice"]


def test_a_big_fund_that_grows_is_not_likely_to_close(tmp_path):
    path = tmp_path / fund.NAME
    fund.capture(path, _fetch().__call__)
    raw = fund.load(path)
    raw["sizes"]["RSST"] = [["2030-03-12", 450.0, 14_000_000], *raw["sizes"]["RSST"]]
    path.write_text(json.dumps(raw), encoding="utf-8")
    read = fund.read(path, today=D(2031, 3, 13))
    tone = _tone(read)
    assert read["headline"]["tone"] == tone["size"] == tone["flows"] == tone["family"] == "good"
    assert read["alerts"] == [] and read["sizes"][-1]["assets"] == 500.0
    assert all(a["sources"] for a in read["verdict"])


@pytest.mark.parametrize("assets,shares,size,flows,headline", [
    (150e6, 14_000_000, "warn", "good", "warn"),     # three times the threshold
    (40e6, 14_000_000, "bad", "good", "bad"),        # under it
    (400e6, 11_000_000, "good", "warn", "warn"),     # a fifth of the shares gone
    (400e6, 6_000_000, "good", "bad", "bad"),        # more than half
])
def test_a_shrinking_fund_is_said_to_shrink(tmp_path, assets, shares, size, flows, headline):
    path = tmp_path / fund.NAME
    fund.capture(path, _fetch(assets, shares))
    raw = fund.load(path)
    raw["sizes"]["RSST"] = [["2030-03-12", 450.0, 14_000_000], *raw["sizes"]["RSST"]]
    path.write_text(json.dumps(raw), encoding="utf-8")
    read = fund.read(path, today=D(2031, 3, 13))
    assert (_tone(read)["size"], _tone(read)["flows"], read["headline"]["tone"]) == (size, flows, headline)


def test_what_announces_a_closure_is_raised(tmp_path):
    path = tmp_path / fund.NAME
    filings = _filings(("497", "2031-03-10", "rsst-497_031031.htm"), ("497", "2031-03-11", "totalreturn-497.htm"),
                       ("497", "2020-01-02", "newfound-497_010220.htm"))
    fund.capture(path, _fetch(filings=filings, page=PAGE + "liquidation", small=20e6))
    read = fund.read(path, today=D(2031, 3, 13))
    assert len(read["alerts"]) == 2 and "10.03.2031" in read["alerts"][1]       # not the other two
    assert read["headline"]["tone"] == "bad" and _tone(read)["family"] == "warn"
    assert read["reread"]                                        # read by hand long before 2031


def test_without_a_capture_the_reports_speak(tmp_path):
    read = fund.read(tmp_path / "absent.json", today=fund.CHECKED)
    assert read["as_of"] == fund.HISTORY[-1][0] and not read["reread"]
    assert read["watched"] == {"page": None, "filings": None}
    assert all(f["change"] is None for f in read["family"]) and "market" not in _tone(read)


def test_only_a_holder_fetches_it(tmp_path):
    names = lambda: [n for n, _ in refresh.steps(tmp_path / "ledger.json", tmp_path / "inbox")]  # noqa: E731
    assert "fonds RSST" not in names()
    (tmp_path / "ibkr.json").write_text(json.dumps({"positions": [{"name": "RSST"}]}), encoding="utf-8")
    assert "fonds RSST" in names()
