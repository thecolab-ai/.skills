#!/usr/bin/env python3
"""Offline tests for listings, date ranges and failure modes."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import NOW, PAGE, fixtures
from contract_test import audit_skill


def query(*args, page=PAGE, code=0, final_url=cli.URL):
    response = (page.encode(), "text/html", final_url) if isinstance(page, str) else page
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=[response]):
        data = cli.lookup([*args, "--json"], NOW)
    assert data.get("error", {}).get("code", 0) == code, data
    assert data["meta"]["source_url"] == cli.URL and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == []
    return data


def check_filters():
    assert query("--search", "Stārs and ‘Sky’")["results"] == query("--search", "Stars & Sky")["results"]
    swapped = PAGE.replace("Example tour", "Sand and sea")
    assert len(query("--search", "&", page=swapped)["results"]) == 2
    assert query("--search", "Sand & sea", page=swapped)["results"][0]["title"] == "Sand and sea"
    assert len(query("--search", "&", page=PAGE.replace("Example tour", "Sand"))["results"]) == 1
    tagged = PAGE.replace('data-location=', 'data-category="dance / ballet" data-location=', 1)
    data = query("--category", "Bāllet", "--month", "2027-05", "--search", "autumn", page=tagged)
    assert data["results"][0]["category"] == "dance / ballet"
    with patch.object(cli, "lookup", return_value=data), redirect_stdout(io.StringIO()) as out:
        assert cli.main(["--category", "ballet"]) == 0
    assert "dance / ballet" in out.getvalue() and "Example tour (missing category)" in out.getvalue()
    assert data["meta"]["partial"] and data["meta"]["skipped_count"] == 1
    assert "Example tour" in data["meta"]["skipped"][0]
    query("--category", "tour", page=tagged, code=6)
    query("--category", "dance", code=6)
    query("--category", " ’ ", code=2)
    full = tagged.replace('data-start-date="1800489600000"', 'data-category="others" data-start-date="1800489600000"')
    assert query("--category", "dance—ballet", page=full)["meta"]["returned"] == 1
    query("--category", "comedy", page=full, code=2)
    for menu, tag in [("Family / Kids", "kids and family shows"), ("Musical Theatre", "musicals")]:
        result = query("--category", menu, page=full.replace("dance / ballet", tag))
        assert result["results"][0]["category"] == tag
    query("--search", "missing", final_url=cli.URL + "/moved", code=6)
    broken = PAGE.replace("Stars &amp; Sky", "Stars � Sky")
    assert query(page=broken)["meta"]["skipped_count"] == 1
    query("--search", "sky", page=broken, code=6)


def check_coverage():
    query(page=PAGE + '<link REL = "alternate next" href="?page=2">', code=6)
    tagged = PAGE.replace('data-location=', 'data-category="musical theatre" data-location=', 1)
    assert query("--category", "theatre", page=tagged)["results"][0]["title"] == "Stars & Sky"
    # A corrupt optional tag cannot invalidate a previously verifiable title.
    damaged = tagged.replace("musical theatre", "mus�cals")
    assert query("--search", "Stars", page=damaged)["results"][0]["category"] is None
    query("--category", "mus", page=damaged, code=6)


def check():
    check_coverage()
    check_filters()
    fixtures()
    blank = PAGE.split('<div class="custom-visual-card"')[0] + "</div></section>"
    query(page=blank, code=6)
    data = query("--search", "festival", "--month", "2027-05")
    assert data["meta"]["returned"] == 1 and data["meta"]["paging_complete"]
    assert query("--month", "2027-04")["results"] == data["results"]
    assert query("--search", "TOUR")["results"][0]["venue"] == "the auditorium and stage"
    for args in [("--search", " "), ("--search", "nope"), ("--month", "2027-13"), ("--page", "2"),
                 ("--month", "2027-02")]:
        query(*args, code=2)
    for page in ("", PAGE[:-12], PAGE.replace("custom-visual-card__", "changed"),
                 PAGE + '<a rel="next">', PAGE + '<div class="load-more">', PAGE + PAGE):
        query(page=page, code=6)
    for page in (PAGE.replace("1807833600000", ""), PAGE.replace("1809129600000", "1800489600000"),
                 PAGE.replace("isaactheatreroyal.co.nz", "example.org", 1), PAGE.replace("Stars &amp; Sky", ""),
                 PAGE.replace("the auditorium and stage", "", 1)):
        meta = query(page=page)["meta"]
        assert meta["partial"] and meta["skipped_count"] == 1 and meta["returned"] == 1
        assert "#1" in meta["skipped"][0]
        query("--search", "Stars", page=page, code=6)
    assert query(page=PAGE.replace("Thursday", "Friday"))["results"][1]["date_warning"]
    # New Zealand is already a day ahead of UTC just after midnight in January.
    rows, meta = cli.parse(PAGE, cli.datetime.fromisoformat("2027-01-21T11:00:00+00:00"))
    assert meta["expired"] == 1 and len(rows) == 1
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(PAGE.encode(), "text/html", cli.URL)):
        assert cli.lookup([], NOW.replace(year=2028))["error"]["code"] == 6
    query(page=cli.nzfetch.FetchError("timeout"), code=5)
    query(page=cli.nzfetch.Blocked("403"), code=4)
    limited = query(page=cli.nzfetch.RateLimited("429", retry_after="30"), code=4)
    assert limited["error"]["retry_after"] == "30"


if __name__ == "__main__":
    from cli import plain
    assert plain("Hawkes Bay 2026-27") == plain("Hawke’s Bāy 2026–27")
    assert plain("Turkiye") == plain("Türkiye") and not plain(" ’ ")
    check()
    result = audit_skill(Path(__file__).resolve().parents[1])
    print(json.dumps(result))
    raise SystemExit(0 if result["ok"] else 1)
