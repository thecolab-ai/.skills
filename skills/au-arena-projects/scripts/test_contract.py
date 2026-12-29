#!/usr/bin/env python3
"""Offline checks for ARENA search, pagination, stale and damaged data."""
from copy import deepcopy
import json
from pathlib import Path

import cli
from smoke_test import fixtures, invoke, PAGES
from contract_test import audit_skill


def check_states():
    assert "acf.primary_location" in cli.FIELDS.split(",")
    pages = deepcopy(PAGES)
    pages[1][0]["state"] = "western-australia"
    pages[1][0]["acf"]["primary_location"] = {"name": "Perth"}
    pages[1][1]["acf"]["primary_location"] = {"name": "National"}
    # The substring finds Wales and misses Western Australia.
    assert [r["id"] for r in invoke("wa", pages)["results"]] == [46722]
    for query in ("WA", "“Wā”", "Western–Australia"):
        data = invoke(["--state", query], pages)
        assert data["meta"]["state_filter"] == "western australia"
        row, = data["results"]
        assert row["id"] == 46992 and row["primary_location"] == "Perth"
    row, = invoke(["hydrogen", "--state", "nsw"], pages)["results"]
    assert row["state"] == "new south wales" and row["primary_location"] == "National"
    assert invoke(["--state", "VIC"], pages)["results"][0]["primary_location"] is None
    assert invoke(["--state", "National"])["results"][0]["id"] == 46992
    pages[1][0]["state"] = "australia-wide"
    assert invoke(["--state", "Australia wide"], pages)["results"][0]["id"] == 46992
    invoke(["hydrogen", "--state", "WA"], pages, 2)
    invoke(["--state", "south"], code=2)
    invoke([], code=2)
    invoke([" ", "--state", "NSW"], code=2)


def check_damaged_ids():
    for broken in (None, {}, {"id": False}, {"id": "missing"}):
        pages = deepcopy(PAGES)
        pages[1][0] = broken
        data = invoke("gridzync", pages)
        m = data["meta"]
        assert m["partial"] and m["skipped_count"] == 1 and m["skipped_positions"] == ["page 1 row 1"]
        assert m["total"] == 3 and m["skipped_ids"] == [] and data["results"][0]["id"] == 45018
        invoke("alchemy", pages, 6)
    boundary, first, last = PAGES
    invoke("gridzync", [boundary, first, last + [None]], 6)
    invoke("gridzync", [[[]]], 6)


def check_optional_location():
    # A new optional field must not hide a previously searchable project.
    expected = invoke("Strāta–Assist")["results"]
    for name in (False, ["National"], {"text": "National"}, "Per\ufffdth"):
        pages = deepcopy(PAGES)
        pages[1][0]["acf"]["primary_location"] = {"name": name}
        for args in ("Strāta–Assist", ["--state", "National"]):
            data = invoke(args, pages)
            assert data["results"] == expected and not data["meta"]["skipped_count"]


def main():
    report = audit_skill(Path(__file__).resolve().parents[1])
    assert report["ok"], report
    fixtures()
    check_states()
    check_damaged_ids()
    check_optional_location()
    assert invoke("New South Wales")["results"][0]["warning"]
    assert invoke("electric vehicles")["results"][0]["end_date"] == "2028-02-29"
    assert "stale" in invoke("alchemy", year=2027)["meta"]["note"]
    invoke("  ", code=2)
    invoke("not a real project", code=2)
    invoke("gridzync", code=6, redirect=lambda url: url.replace("&page=2", ""))
    invoke("gridzync", code=6, redirect=lambda url: url.replace("order=asc", "order=desc"))
    invoke("gridzync", redirect=lambda url: url.replace("?", "/?").replace(",", "%2C"))
    boundary, first, last = PAGES
    # A filtered WordPress search can be empty, but cannot verify the unfiltered catalogue.
    empty = json.loads((Path(__file__).parents[1] / "tests/fixtures/empty-search.json").read_text())
    for pages in ([empty], [boundary, empty], [boundary, first[:1]], [boundary, first, first],
                  [boundary, first, []], [boundary, first, [{"id": 123}]]):
        invoke("project", pages, 6)
    for field, value in (("arena_funding_provided", ""), ("total_project_value", "unknown"),
                         ("end_date", "20260229"), ("start_date", "20390101")):
        pages = deepcopy(PAGES)
        pages[1][0]["acf"][field] = value
        m = invoke("gridzync", pages)["meta"]
        assert m["partial"] and m["skipped_count"] == 1 and m["skipped_ids"] == [46992]
        invoke("alchemy", pages, 6)
    pages = deepcopy(PAGES)
    for row in pages[1] + pages[2]:
        del row["acf"]["arena_funding_provided"]
    invoke("gridzync", pages, 6)
    invoke("abc", [boundary, first, cli.nzfetch.FetchError("timeout")], 5)
    invoke("abc", [cli.nzfetch.Blocked("403")], 4)
    limited = invoke("abc", [cli.nzfetch.RateLimited("429", retry_after="5")], 4)
    assert limited["error"]["retry_after"] == "5"
    print(json.dumps(report))



# Search ignores source typography, including embedded entities.
assert cli.plain("Hawke's Bay 2026-27") == cli.plain("Hawke&#8217;s Bay 2026–27")
assert cli.plain("Turkiye") == cli.plain("Türkiye")
assert not cli.plain(" ’ ")


if __name__ == "__main__":
    main()
