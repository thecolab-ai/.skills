#!/usr/bin/env python3
"""Test sale prices, dates and paging without live requests."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
FIX = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text(encoding="utf-8"))
ARGS = ["search", "Auckland City", "--page", "2"]
URL = cli.SITE + "/auctions/epsom/example"
DETAIL = ["detail", URL]
PAGE = FIX["search"] + FIX["card"] + FIX["footer"]


def check(reply, code=0, args=ARGS):
    out = io.StringIO()
    with patch.object(cli.nzfetch, "fetch_text", side_effect=[reply]), redirect_stdout(out):
        actual = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert actual == code, data.get("error")
    meta = data["meta"]
    assert meta["retrieved_at"].endswith("Z") and meta["source_url"].startswith(cli.SITE)
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
        return data["error"]
    assert len(data["results"]) == meta["returned"]
    return data


def check_fixtures():
    data = check(PAGE)
    row, = data["results"]
    assert row["sold_nzd"] == 1680000 and row["agency"] == "Barfoot & Thompson"
    assert row["auction_date"] is None and row["auction_date_label"] == "Tue, 22 Dec"
    assert row["url"] == URL
    meta = data["meta"]
    assert meta["source_url"] == cli.BASE + "?q=Auckland+City&page=2"
    assert meta["total"] == 25 and meta["paging_complete"] and not meta["complete"]
    detail = check(FIX["detail"], args=DETAIL)
    assert detail["meta"]["latest_data"] == "2026-12-22"
    assert detail["results"][0]["sold_nzd"] == row["sold_nzd"]
    badge = PAGE.replace("$1,680,000</b>", "$600,000</b><small>3% over CV</small>")
    assert check(badge)["results"][0]["sold_nzd"] == 600000
    hidden = PAGE.replace("<b>$1,680,000</b>", '<span class="pc-none">—</span>')
    hidden = hidden.replace(
        "</span></a>", '</span><span class="pc-num pc-cv"><span class="pc-lbl">CV</span><b>$1,675,000</b></span></a>')
    assert check(hidden)["results"][0]["sold_nzd"] is None
    private = FIX["detail"].replace("$1,680,000", "No bid log", 1).replace("$1,680,000", "—")
    assert check(private, args=DETAIL)["results"][0]["sold_nzd"] is None
    check(private.replace("—", "$1,680,000"), 6, DETAIL)
    check(private.replace("No bid log", "unknown"), 6, DETAIL)
    first = FIX["search"].replace("<small>Page 2 of 2</small>", "")
    first += "".join(FIX["card"].replace("example", f"example-{i}") for i in range(24))
    first += '<a rel="next" href="/?q=Auckland+City&amp;outcome=sold&amp;page=2#properties">Next</a>'
    first += FIX["footer"].replace(">2<", ">1<")
    assert check(first, args=ARGS[:2])["meta"]["next_page"] == 2
    odd = check(first.replace("$1,680,000", "???", 1), args=ARGS[:2])
    assert len(odd["results"]) == 23 and odd["meta"]["partial"]
    assert odd["meta"]["skipped"] == ["/auctions/epsom/example-0"]
    assert odd["meta"]["skipped_count"] == 1 and odd["meta"]["next_page"] == 2
    check(first.replace("page=2", "page=3"), 6, ARGS[:2])
    check(first.replace("example-1", "example-0"), 6, ARGS[:2])
    for old, new in (("25 properties", "26 properties"), ("25 properties", "0 properties"),
                     ("Page 2", "Page 1"), ("Sold for", "Highest bid"), ("$1,680,000", "$0"),
                     ("Auckland City", "Otago"), ("Sold at auction", "Passed in"),
                     ("</html>", ""), ("22 Dec", "32 Dec"), ("pc-agency", "other")):
        check(PAGE.replace(old, new), 2 if new == "0 properties" else 6)
    for old, new in (("2026", "2999"), ("Tue,", "Wed,"), ("Sold for", "Asking"),
                     ("Sold at auction", "Passed in"), ("example", "other")):
        check(FIX["detail"].replace(old, new), 6, DETAIL)
    check(FIX["detail"].replace("1,680,000", "1,650,000", 1), 6, DETAIL)
    check("", 6)
    check(PAGE, 2, ["detail", cli.SITE + "/auctions/../outside"])
    check(PAGE, 2, ["search", "--page", "0"])
    check(PAGE, 2, ["search", " "])
    check(cli.nzfetch.Blocked("challenge"), 4)
    check(cli.nzfetch.FetchError("unavailable"), 5)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="60")
    assert check(limited, 4)["retry_after"] == "60"


if __name__ == "__main__":
    result = audit_skill(ROOT)
    if result["ok"]:
        check_fixtures()
        result["checks"].append("sale price, dates, locations, paging and failures")
    print(json.dumps(result, indent=2))
    raise SystemExit(0 if result["ok"] else 1)
