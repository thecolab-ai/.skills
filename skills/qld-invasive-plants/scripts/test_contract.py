#!/usr/bin/env python3
"""Offline tests for all three plant directories."""
from contextlib import redirect_stdout
from datetime import date
from io import StringIO
import json
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import PAGES, fixture
from contract_test import audit_skill


def run(expected, term="hyacinth", pages=PAGES):
    with patch.object(cli.nzfetch, "fetch_text", side_effect=pages), redirect_stdout(StringIO()) as out:
        assert cli.main([term, "--json"]) == expected
    doc = json.loads(out.getvalue())
    assert doc["meta"]["source_url"].startswith(cli.URL) and doc["meta"]["retrieved_at"].endswith("Z")
    if expected:
        assert doc["error"]["code"] == expected and not doc["results"]
    return doc


def checks():
    fixture()
    doc = run(0, "ÉICHHORNIA")
    assert doc["meta"]["total"] == 5 and doc["meta"]["returned"] == 2
    assert [r["directory"] for r in doc["results"]] == ["prohibited", "restricted"]
    assert run(0, "curvula")["results"][0]["directory"] == "other"
    run(2, " ", [])
    run(2, "no such plant")
    first = PAGES[0]
    for bad in ["", first[:-8], first.replace("2026", "2099"), first.replace("scientific", "species"),
                first.replace("sch.1A", "other"), first + '<a rel="next">Next</a>',
                first + "<a class='next' href='?start=9'>&gt;</a>", PAGES[2]]:
        run(6, pages=[bad])
    for bad in [first.replace("scientific", "species", 1), first.replace("/prohibited/", "/other/", 1)]:
        pages = [bad, *PAGES[1:]]
        doc = run(0, pages=pages)
        m = doc["meta"]
        assert m["returned"] == 1 and m["partial"] and m["skipped_count"] == 1
        assert m["skipped"][0]["name"] == "Anchored water hyacinth"
        run(6, "azurea", pages)
    assert cli.parse(first, "prohibited", date(2028, 1, 1))[2]["possibly_stale"]
    run(4, pages=[cli.nzfetch.Blocked("403")])
    run(5, pages=[first, cli.nzfetch.FetchError("timeout")])
    assert run(4, pages=[first, cli.nzfetch.RateLimited("429", retry_after="30")])["error"]["retry_after"] == "30"


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        checks()
        report["checks"].extend(["profile cards", "directories", "partial", "errors"])
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
