#!/usr/bin/env python3
"""Test listing sections, advertised dates and failures."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
FIX = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text(encoding="utf-8"))
PAGE = FIX["current"]
DATE = "Auction: 2:00pm Tue 6 January 2026"


def check(page, code=0, args=("listed",)):
    out = io.StringIO()
    now = cli.datetime(2026, 2, 1, tzinfo=cli.nztime.NZ)
    with patch.object(cli, "fetch_text", side_effect=[page]), redirect_stdout(out), \
            patch.object(cli.nztime, "now", return_value=now):
        actual = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert actual == code, data.get("error")
    meta = data["meta"]
    assert meta["retrieved_at"].endswith("Z") and meta["source_url"] == cli.URL
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
        return data["error"]
    assert len(data["results"]) == meta["returned"] == meta["total"]
    return data


def check_fixtures():
    data = check(PAGE, args=["listed", "MORTGAGEE"])
    row, = data["results"]
    assert row["availability"] is None and row["event_time_passed"]
    assert row["advertised_event"] == "2026-01-06T14:00:00+13:00"
    assert row["details"] == ["2 Bed", "1 Bath"] and data["meta"]["page_updated"] is None
    winter = check(PAGE.replace(DATE, "Tender Closes: 8 June 2026, 5:00 pm"))["results"][0]
    assert winter["advertised_event"] == "2026-06-08T17:00:00+12:00" and not winter["event_time_passed"]
    assert check(PAGE.replace(DATE, "Price by Negotiation"))["results"][0]["event_time_passed"] is None
    sold = check(FIX["sold"], args=["sold", "sample"])["results"][0]
    assert sold["badge"] == "Sold" and sold["details"] == ["House"] and "terms" not in sold
    for args in (["listed", "missing"], ["sold"], ["listed", ""], ["listed", "--page", "2"]):
        check(PAGE, 2, args)
    for a, b in ((DATE, "Closing soon"), ("Tue", "Wed"), ("</html>", ""), ("current-card-address", "road"),
                 ("</a>", ""), ("current-card-meta", "new"), ("www.grenadier.co.nz", "other.invalid"),
                 ("current-card-badge", "sold-badge"), ("Current Listings", "Earlier Listings")):
        check(PAGE.replace(a, b), 6)
    check("", 6)
    for indicator in ('<link rel="next" href="/listings?page=2">',
                      "<a href='/listings?page=2' rel='nofollow next'>Next</a>",
                      '<nav class="pagination"><a href="/listings/2">2</a></nav>'):
        check(PAGE.replace("</html>", indicator + "</html>"), 6)
        check(FIX["sold"].replace("</html>", indicator + "</html>"), 6, ["sold", "sample"])
    check(FIX["sold"], 6)
    check(PAGE.replace("<a href", "<div>Changed</div><a href"), 6)
    check(cli.nzfetch.Blocked("blocked"), 4)
    check(cli.nzfetch.FetchError("unavailable"), 5)
    assert check(cli.nzfetch.RateLimited("429", retry_after="45"), 4)["retry_after"] == "45"


def check_empty_listing():
    import re
    for section, args in (("current", ["listed"]), ("sold", ["sold", "sample"])):
        blank = re.sub("<a .*?</a>", "", FIX[section], flags=re.S)
        check(blank.replace("<h2>", "<!--<h2>").replace("</h2>", "</h2>-->"), 6, args)
        doc = check(blank, 0, args)
        assert not doc["results"] and "No properties listed" in doc["meta"]["note"]
        for marker in ("Temporarily unavailable", "<link rel=next>", "Unable to load"):
            check(blank.replace("</html>", marker + "</html>"), 6, args)
    for target, code in ((cli.URL + "/", 0), (cli.URL + "/other", 6)):
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(PAGE.encode(), "text/html", target)):
            assert cli.run(["listed"]).get("error", {}).get("code", 0) == code


def check_details_and_skips():
    assert check(PAGE, args=["listed", "2 bed"])["results"][0]["details"][0] == "2 Bed"
    check(PAGE.replace("2 Bed", "12 Bed"), 2, ["listed", "2 bed"])
    check(PAGE.replace("</html>", "Failed to load listings</html>"), 6)
    negotiated = PAGE.replace(DATE, "Price by Negotiation")
    assert check(negotiated, args=["listed", "by negotiation"])["meta"]["returned"] == 1
    assert check(FIX["sold"], args=["sold", "house"])["meta"]["returned"] == 1
    card = PAGE[PAGE.index("<a "):PAGE.index("</a>") + 4]
    # A damaged card still occupies its destination in the section.
    check(PAGE.replace(card, card + card.replace(DATE, "Closing soon")), 6)
    check(PAGE.replace("</html>", '<script>console.error("error")</script></html>'))
    other = card.replace("example-current", "other").replace("1 Sample Road", "2 Other Street")
    for bad in (other.replace(DATE, "Unavailable"), other.replace("www.grenadier.co.nz", "other.invalid"),
                other.replace("2 Bed", "\ufffd Bed")):
        mixed = PAGE.replace(card, card + bad)
        data = check(mixed)
        meta = data["meta"]
        assert meta["returned"] == 1 and meta["section_total"] == 2
        assert meta["skipped_count"] == 1 and "2 Other Street" in meta["skipped"][0]
        assert "2 Other Street" in meta["note"] and meta["partial"]
        check(mixed, 6, ["listed", "Other"])


if __name__ == "__main__":
    check_details_and_skips()
    check_empty_listing()
    import cli
    assert cli.plain("Hawke’s Bāy–2026") == cli.plain("Hawkes Bay 2026")
    assert cli.plain(" \u200b’ ") == ""

    result = audit_skill(ROOT)
    if result["ok"]:
        check_fixtures()
        result["checks"].append("sale sections, times, stale events, unmatched and failure cases")
    print(json.dumps(result, indent=2))
    raise SystemExit(0 if result["ok"] else 1)
