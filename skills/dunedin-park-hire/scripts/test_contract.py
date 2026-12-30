#!/usr/bin/env python3
"""Check free, quoted and fixed rates, missing headings and fee-year limits."""
import json
from unittest.mock import patch
import cli
from smoke_test import NOW, PAGES, ROOT, fixtures
from contract_test import audit_skill


def query(*args, page=None, code=0, now=NOW, final=None):
    if page is None:
        page = PAGES.get(args[0], "")
    reply = page if isinstance(page, Exception) else (page.encode(), "text/html", final or cli.BASE + args[0])
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=[reply]):
        data = cli.lookup([*args, "--json"], now)
    assert data.get("error", {}).get("code", 0) == code, data
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"].startswith("https://")
    if code:
        assert data["results"] == []
    return data


def check():
    fixtures()
    fac, sports = "facilities", "sportsgrounds"
    assert query(fac, "--search", "BONDS")["results"][0]["section"] == "Event Use"
    condition, = query(sports, "--search", "tournament")["results"]
    assert condition["price"] is None and "to be quoted" in condition["item"]
    assert query(sports, "--search", "training")["meta"]["related_conditions"] == [condition]
    assert query(sports, "--search", "Softball Field")["results"][0]["price"] == "quoted at time of booking"
    assert query(fac, "--search", "“Chīngford—Pavilion”")["results"][0]["section"].endswith("Pavillion")
    turf = PAGES[sports].replace("Training use only for schools", "Artifical turf per season")
    assert query(sports, "--search", "artificial turf", page=turf)["results"][0]["item"].startswith("Artifical")
    assert len(query(sports, "--search", "free")["results"]) == 2
    assert len(query(sports, "--search", "quoted")["results"]) == 5
    extra = PAGES[sports].replace("Out of season play including field preparation", "Athletics unmarked field")
    assert len(query(sports, "--search", "softball field", page=extra)["results"]) == 1
    gym, = query(sports, "--search", "adult gymnasium")["results"]
    assert gym["price"] == "$31.40"
    query(sports, "--search", "gymnasium training", code=2)
    assert query(fac, "--search", "Octagon stall")["results"][0]["section"].startswith("Stalls")
    nonprofit = PAGES[fac].replace("Single for profit", "Single not for profit")
    assert "not for profit" in query(fac, "--search", "non-profit stall", page=nonprofit)["results"][0]["item"]
    assert all("not for profit" not in r["item"] for r in query(fac, "--search", "for profit", page=nonprofit)["results"])
    query(fac, page=PAGES[fac] + """<a rel = 'nofollow next' href="?page=2">More</a>""", code=6)
    query(fac, final=cli.BASE + "sportsgrounds", code=6)
    query(fac, final=cli.BASE + "facilities?outage", code=6)
    for args in (["parks"], [fac, "--search", " "], [sports, "--search", "nonsense"]):
        query(*args, code=2)
    query(fac, now=NOW.replace(year=2027, month=6, day=30))
    assert "Stale" in query(fac, now=NOW.replace(year=2027, month=7, day=1))["meta"]["note"]
    page = PAGES[fac]
    heading = next(line for line in page.splitlines() if "<strong>Marina" in line)
    for damaged in ("", page[:-10], page + '<a rel="next">', page.replace(heading, ""),
                    page.replace("GST Inclusive", "GST Exclusive"), page.replace("2026/27", "2024/26"),
                    page.replace("25 Jun 2026", "25 Jun 2099"), page.replace("</tbody>", "")):
        query(fac, page=damaged, code=6)
    for replacement in ("", "$3.4", "<del>$31.60</del>", '<span hidden>$31.60</span>', "30"):
        data = query(fac, page=page.replace("$31.60", replacement, 1))
        assert data["meta"]["partial"] and data["meta"]["skipped_count"] == 1
        assert data["results"][0]["section"].endswith("Pavillion")
    missing = query(fac, "--search", "$31.60", page=page.replace("$31.60", "?"), code=6)
    assert "unknown" in missing["error"]["message"]
    blank = page.replace("<strong>Marina</strong>", "<strong></strong>")
    assert query(fac, page=blank)["meta"]["partial"]
    query(fac, "--search", "Berth", page=blank, code=6)
    damaged = page.replace("Bonds are negotiable from $500", "Bonds are negotiable from $")
    assert query(fac, page=damaged)["meta"]["partial"]
    query(fac, page=cli.nzfetch.FetchError("timeout"), code=5)
    query(fac, page=cli.nzfetch.Blocked("403"), code=4)
    limited = query(sports, page=cli.nzfetch.RateLimited("429", retry_after="15"), code=4)
    assert limited["error"]["retry_after"] == "15"


if __name__ == "__main__":
    import nztime
    assert cli.nztime.NZ.utcoffset(cli.datetime(2027, 1, 1)).total_seconds() == 13 * 3600
    assert cli.plain("Hawke’s Bāy 2026–27") == cli.plain("Hawkes Bay 2026-27") == "hawkes bay 2026 27"
    assert not cli.plain(" ’ ")
    check()
    result = audit_skill(ROOT)
    print(json.dumps(result))
    raise SystemExit(0 if result["ok"] else 1)
