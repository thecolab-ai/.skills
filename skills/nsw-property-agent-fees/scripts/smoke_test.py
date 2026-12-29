#!/usr/bin/env python3
"""Check NSW property and stock agent fee terms, failures and live coverage."""
from datetime import date
from pathlib import Path
from unittest.mock import patch

import cli


def check_fixtures():
    page = (Path(__file__).resolve().parents[1] / "tests/fixtures/fees.html").read_text()
    now = date(2026, 12, 23)
    rows, m = cli.parse(page, now)
    assert len(rows) == 35 and not m["partial"] and not m["outside_period"]
    assert m["latest_data"] == "2026-07-01" and m["page_modified"] == "2026-10-12"
    assert cli.parse(page, date(2027, 7, 1))[1]["outside_period"]
    assert not cli.parse(page, date(2027, 6, 30))[1]["outside_period"]
    assert rows[16]["fees"]["Total fee"] == "$1,486, or $1,198 if lodged online"
    assert rows[16]["item"] == "3 years" and "Restore" in rows[16]["transaction"]
    assert rows[19]["fees"]["Certificate fee"] == "$60" and "exceptional" in rows[19]["item"]
    assert "stock only" in rows[21]["transaction"] and "not renewable" in " ".join(rows[18]["notes"])
    assert "cannot apply" in rows[25]["notes"][0] and rows[30]["fees"]["Fixed Fee"] == "$2,183"
    assert rows[-1]["category"] == "auctioneer" and rows[-1]["fees"]["Total fee"] == "$90"
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(page.encode(), "", cli.URL)):
        assert len(cli.lookup(["corporation", "--match", "5 YEARS"])["results"]) == 3
        for term in ("'Stock and station", "Stock and station - stock only", "restoration - exceptional"):
            assert cli.lookup(["certificate", "--match", term])["results"]
        for args in (["bad"], ["--match", "unknown"], ["--match", " "], ["--next"]):
            assert cli.lookup(args)["error"]["code"] == 2
    for damaged in (page.replace("$391", ""), page.replace("$391", "&#xfffd;391"),
                    page.replace("$391", "<del>$391</del>"), page.replace("$391", "$3,91")):
        partial, meta = cli.parse(damaged, now)
        assert meta["partial"] and len(partial) == 34 and meta["skipped_count"] == 1
        assert "1 year" in meta["skipped"][0] and not meta["missing"]
    partial, meta = cli.parse(page.replace("3 years", "1 year", 1), now)
    assert meta["partial"] and len(partial) == 33 and meta["skipped_count"] == 2
    assert "3 years" in meta["missing"][0] and partial[0]["item"] == "5 years"
    for broken in ("", page[:-10], page.replace("</html>", '<a rel="next"></a></html>'),
                   page.replace("2026-10-12", "2099-01-01"), page.replace("Total fee", "Other fee", 1),
                   page.replace("cannot apply for mutual recognition", "unknown"),
                   page.replace("Restore a Class 2 licence", "Renew a Class 2 licence"),
                   page.replace("will not be refunded", "&#xfffd;"), page.replace("Fixed Fee", "Fee")):
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(broken.encode(), "", cli.URL)):
            assert cli.lookup([])["error"]["code"] == 6
    for exc, code in [(cli.nzfetch.RateLimited("429", retry_after="30"), 4),
                      (cli.nzfetch.Blocked("blocked"), 4), (cli.nzfetch.FetchError("timeout"), 5)]:
        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=exc):
            failure = cli.lookup([])
            assert failure["error"]["code"] == code and not failure["results"]
            if isinstance(exc, cli.nzfetch.RateLimited):
                assert failure["error"]["retry_after"] == "30"


def main():
    check_fixtures()
    print("[PASS] fixture: transactions, conditions, columns, conflicts, dates and outages")
    data = cli.lookup([])
    if "error" in data:
        if data["error"]["code"] in (4, 5):
            print("[SKIP] live", data["error"]["message"])
            return 0
        print("[FAIL] live", data["error"])
        return 1
    assert not data["meta"]["partial"] and len(data["results"]) == 35
    print("[PASS] live", data["meta"]["financial_year"], data["meta"]["returned"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
