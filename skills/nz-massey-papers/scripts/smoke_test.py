#!/usr/bin/env python3
"""Check offering dates offline and a public paper live."""
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli

FIXTURES = Path(__file__).resolve().parents[1] / "tests/fixtures"
INDEX = (FIXTURES / "index.xml").read_text(encoding="utf-8")


def fixtures():
    page = (FIXTURES / "course.html").read_text(encoding="utf-8")

    def check(code, reply=page, args=("999111", "2020"), xml=INDEX):
        with patch.object(cli, "fetch", side_effect=[xml, reply]):
            doc = cli.lookup([*args, "--json"])
        assert doc.get("error", {}).get("code", 0) == code, doc
        assert doc["meta"]["retrieved_at"].endswith("Z")
        return doc

    doc = check(0)
    m = doc["meta"]
    assert m["title"] == "Example & Lab" and m["returned"] == 2 and not m["partial"]
    assert m["page_last_modified"] == "2020-05-01" and m["paging_complete"]
    a, b = doc["results"]
    assert a["location"] == "Test Campus" and a["withdrawal_without_financial_penalty"] == "2020-06-05"
    assert b["administrative_end"] == "2021-02-04" and b["final_withdrawal"] == "2021-01-15"
    assert b["past_dates"] == ["start", "without_penalty", "final_withdrawal", "end"]
    for bad in (page.replace("22 June", "31 June"), page.replace("22 June", "4 June"),
                page.replace("2020", "null", 1), page.replace("full_location", "where", 1),
                page.replace("withdrawal_with_penalty", "renamed", 1)):
        doc = check(0, bad)
        assert doc["meta"]["partial"] and doc["meta"]["skipped_count"] == 1
        assert doc["results"] == [b] and "Non-standard" in doc["meta"]["skipped"][0]
    for args in (("999111", "2021"), ("999112", "2020"), ("111", "2020"), ("999111", "abc")):
        check(2, args=args)
    check(2, page.split("<div")[0] + "<h2>No offerings available</h2></html>")
    for xml in (INDEX[:-6], INDEX.replace("</urlset>", INDEX[INDEX.index("<url>"):]), INDEX.replace("urlset", "sitemapindex")):
        check(6, xml=xml)
    for bad in ("", page[:-10], page.replace("999111", "999112"),
                page.replace("</html>", '<a rel="next"></a></html>'),
                page.replace("withdrawal_with_penalty", "unknown"), page.replace("year", "yr"),
                page.split("[")[0] + "[]</script></html>"):
        check(6, bad)
    check(4, cli.nzfetch.Blocked("challenge"))
    check(5, cli.nzfetch.FetchError("timeout"))
    assert check(4, xml=cli.nzfetch.RateLimited("HTTP 429", retry_after="20"))["error"]["retry_after"] == "20"


if __name__ == "__main__":
    fixtures()
    print("[PASS] offline offering and withdrawal date checks")
    doc = cli.lookup(["159101", str(datetime.now(cli.ZoneInfo(cli.ZONE)).year)])
    code = doc.get("error", {}).get("code", 0)
    if code in (4, 5):
        print("[SKIP]", doc["error"]["message"])
    elif code:
        print("[FAIL]", doc["error"]["message"])
        raise SystemExit(1)
    else:
        assert doc["meta"]["paging_complete"] and all(r["final_withdrawal"] for r in doc["results"])
        print("[PASS] live offerings", len(doc["results"]))
