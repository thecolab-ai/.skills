#!/usr/bin/env python3
"""Verify archive references, availability flags and pages offline."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text())
ITEM = SAMPLE["results"][0]


def invoke(code, response, *args, final=None):
    with patch.object(cli.nzfetch, "fetch_bytes") as fetch, redirect_stdout(io.StringIO()) as out:
        if isinstance(response, Exception):
            fetch.side_effect = response
        else:
            fetch.side_effect = lambda url, **kw: (json.dumps(response).encode(), "application/json", final or url)
        result = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert result == code, data
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"].startswith(cli.URL)
    if code:
        assert data["error"]["code"] == code and data["results"] == []
    return data


def check_fixture():
    data = invoke(0, SAMPLE, "Whale Rider", "--online")
    assert data["meta"]["paging_complete"]
    assert data["meta"]["source_url"].endswith("?search=Whale+Rider&page=1&available_online=true")
    row, = data["results"]
    assert row["year"] == 2002 and row["reference_number"] == "F56694"
    assert row["url"].endswith("/F56694/") and row["available_online"]
    second = dict(SAMPLE, count=3, current_page=2, paging_start=2, paging_end=2, page_size=1, num_pages=3,
                  closest_matches=True, results=[dict(ITEM, year=None)])
    data = invoke(0, second, "film", "--page", "2")
    assert data["meta"]["next_page"] == 3 and not data["meta"]["paging_complete"]
    assert data["results"][0]["year"] is None and "Closest" in data["meta"]["warning"]
    # The online count, not the overall count, applies to the filtered result.
    facets = {"available_online": [{"name": "online", "count": 1}, {"name": "all", "count": 12}]}
    filtered = dict(SAMPLE, filters_facets=facets)
    meta = invoke(0, filtered, "Whale Rider", "--online")["meta"]
    assert meta["online_total"] == 1 and meta["all_total"] == 12
    invoke(6, filtered, "Whale Rider")
    facets["available_online"][0]["count"] = 0
    invoke(6, filtered, "Whale Rider", "--online")
    # Even on an unfiltered page, verified flags cannot exceed the source totals.
    facets["available_online"][1]["count"] = 1
    invoke(6, filtered, "Whale Rider")
    facets["available_online"][0]["count"] = 1
    invoke(6, dict(filtered, results=[dict(ITEM, available_online=False)]), "Whale Rider")


def check_records():
    mixed = dict(SAMPLE, count=4, paging_end=4,
                 results=[dict(ITEM, other_title="  Tētahi  "), None, dict(ITEM, reference_number="F2"), ITEM])
    data = invoke(0, mixed, "“Whāle–Rider”")
    meta = data["meta"]
    assert meta["source_url"].endswith("?search=Whale+Rider&page=1")
    assert meta["partial"] and meta["skipped_count"] == 3 and not meta["paging_complete"]
    assert meta["skipped"] == ["unknown (result 2)", "F2 (result 3)", "F56694 (result 4)"]
    assert data["results"][0]["other_title"] == "Tētahi" and meta["returned"] == 1
    assert "Skipped 3" in meta["warning"]
    for term in ("O'Brien", "O’Brīen"):
        assert invoke(0, SAMPLE, term)["meta"]["source_url"].endswith("?search=O%27Brien&page=1")
    assert invoke(0, SAMPLE, '"Whale Rider"')["meta"]["source_url"].endswith("?search=%22Whale+Rider%22&page=1")
    assert invoke(0, SAMPLE, "Whale-Rider")["meta"]["source_url"].endswith("?search=Whale-Rider&page=1")
    assert invoke(0, SAMPLE, "Māori", "--verbatim")["meta"]["source_url"].endswith("?search=M%C4%81ori&page=1")
    assert invoke(0, SAMPLE, "AB-123")["meta"]["source_url"].endswith("?search=AB-123&page=1")
    assert invoke(0, SAMPLE, "“AB–123”")["meta"]["source_url"].endswith("?search=AB-123&page=1")
    invoke(2, SAMPLE, " ”– ")
    invoke(2, SAMPLE, '""')
    invoke(2, SAMPLE, " - ")
    # Conflicting facts about the same reference are not resolved by result order.
    different = dict(ITEM, reference_number="F2", url="/search-use-collection/search/F2/")
    conflict = dict(SAMPLE, count=3, paging_end=3, results=[ITEM, different, dict(ITEM, year=1990)])
    checked = invoke(0, conflict, "film")
    assert [row["reference_number"] for row in checked["results"]] == ["F2"]
    assert checked["meta"]["skipped"] == ["F56694 (result 1)", "F56694 (result 3)"]
    raw = json.dumps(mixed).encode()
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=lambda url, **kw: (raw, "application/json", url)), \
            redirect_stdout(io.StringIO()) as out:
        assert cli.main(["film"]) == 0
    assert "Other title: Tētahi" in out.getvalue() and "F2 (result 3)" in out.getvalue()


def main():
    report = audit_skill(ROOT)
    print(json.dumps(report))
    if not report["ok"]:
        return 1
    check_fixture()
    check_records()
    invoke(2, SAMPLE, " ")
    invoke(2, SAMPLE, "film", "--page", "0")
    invoke(2, SAMPLE, "film", "--page", "2")
    for bad in ({}, dict(SAMPLE, results=[]), dict(SAMPLE, count=2), dict(SAMPLE, paging_start=0),
                dict(SAMPLE, closest_matches="false"), dict(SAMPLE, page_size=0)):
        invoke(6, bad, "film")
    for row in (dict(ITEM, available_online=False), dict(ITEM, available_online=1), dict(ITEM, title=""),
                dict(ITEM, reference_number="999"), dict(ITEM, year="2002"), dict(ITEM, media_type=None)):
        invoke(6, dict(SAMPLE, results=[row]), "film", "--online")
    invoke(4, cli.nzfetch.Blocked("403"), "film")
    invoke(5, cli.nzfetch.FetchError("unavailable"), "film")
    limited = invoke(4, cli.nzfetch.RateLimited("HTTP 429", retry_after="120"), "film")
    assert limited["error"]["retry_after"] == "120"
    print("[PASS] references, dates, closest matches, online flags, pages and failures")
    return 0


def check_empty_listing():
    raw = (ROOT / "tests/fixtures/empty.json").read_bytes()
    empty = json.loads(raw)
    args = ["qxzvbnmzzq", "--online"]
    for flags in (["--json"], []):
        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=lambda url, **kw: (raw, "application/json", url)), \
                redirect_stdout(io.StringIO()) as out:
            assert cli.main(args + flags) == 0, out.getvalue()
        assert "No records listed" in out.getvalue()
        if not flags:
            assert "Page 1 of 0" not in out.getvalue() and "Online flags across search: 0 of 0" in out.getvalue()
        if flags:
            data = json.loads(out.getvalue())
            assert data["results"] == [] and "error" not in data and data["meta"]["total"] == 0
    invoke(0, empty, "qxzvbnmzzq")
    offline_only = json.loads((ROOT / "tests/fixtures/empty-online.json").read_text())
    meta = invoke(0, offline_only, "TZP273031", "--online")["meta"]
    assert meta["all_total"] == 50 and meta["online_total"] == 0 and not meta["partial"]
    invoke(6, offline_only, "TZP273031")
    offline_only["filters_facets"]["available_online"][0]["count"] = 1
    invoke(6, offline_only, "TZP273031", "--online")
    for changes in ({"paging_start": 1}, {"results": SAMPLE["results"]}, {"errors": ["offline"]},
                    {"status": "maintenance"},
                    {"closest_matches": True}, {"filters_facets": {}}, {"next": "page2"}):
        invoke(6, dict(empty, **changes), *args)
    invoke(6, empty, *args, final=cli.URL + "?page=1&search=qxzvbnmzzq")
    invoke(6, SAMPLE, "Whale Rider", final=cli.URL)
    invoke(0, SAMPLE, "Whale Rider", "--online",
           final=cli.URL.rstrip("/") + "?page=1&available_online=true&search=Whale%20Rider")


if __name__ == "__main__":
    check_empty_listing()
    raise SystemExit(main())
