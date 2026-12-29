#!/usr/bin/env python3
"""Offline council fee schedule and failure tests."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import NOW, PAGE, fixtures
from contract_test import audit_skill


def query(*args, page=PAGE, code=0, final=cli.URL):
    response = (page.encode(), "text/html", final) if isinstance(page, str) else page
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=[response]):
        data = cli.lookup([*args, "--json"], NOW)
    assert data.get("error", {}).get("code", 0) == code, data
    assert data["meta"]["source_url"] == cli.URL and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == []
    return data


def check():
    fixtures()
    query(final=cli.URL + "/maintenance", code=6)
    assert query("--search", "St Clair half–season")["results"][0]["price"] == "$150.00"
    assert query("--search", "Adult Port Chalmers")["results"][0]["price"] == "$85.90"
    assert query("--search", "Te Puna o Whakaehu")["results"] == query("--search", "Whakaehu")["results"]
    expanded = PAGE.replace("Whakaehu", "Te Puna o Whakaehu")
    assert query("--search", "Te Puna", page=expanded)["meta"]["returned"] == 3
    for changed in ("<p hidden>Example support person</p>", "<p><del>Example support person</del></p>"):
        query("--search", "support person", page=PAGE.replace("<p>Example support person</p>", changed), code=6)
    note = query("--search", "“support person”")
    assert note["meta"]["matched_notes"] == ["Example support person"] and not note["results"]
    with patch.object(cli, "lookup", return_value=note), redirect_stdout(io.StringIO()) as out:
        assert cli.main(["--search", "support person"]) == 0
    assert "Example support person" in out.getvalue() and "Example card" not in out.getvalue()
    assert "travel charge" in query("--search", "travel charge")["meta"]["matched_notes"][0]
    missing = PAGE.replace('<td headers="table05223r1c2"> $9.20 </td>', "")
    data = query(page=missing)
    assert data["meta"]["skipped_count"] == 1 and data["results"][0]["item"] == "Concession Swim"
    data = query("--search", "half SEASON")
    assert data["meta"]["returned"] == 2 and data["meta"]["paging_complete"]
    assert query("--search", "concession")["results"][0]["price"] == "$5.30"
    split = PAGE.replace("Adult Swim", "Adult S<strong>wim</strong>")
    assert query("--search", "Adult Swim", page=split)["results"][0]["price"] == "$9.20"
    half = "Port Chalmers - season ticket (half season sold from 31 December)"
    full = "Port Chalmers - season ticket (6 months)"
    first = PAGE.index('<tr><td colspan="2" headers="table96652')
    last = PAGE.index("</tbody>", first)
    season = PAGE[first:last].replace(half, full).replace("$85.90", "$171.90")
    for empty in ("<strong></strong>", "&nbsp;"):
        missing = PAGE[first:last].replace(f"<strong>{half}</strong>", empty)
        broken = PAGE[:first] + season + missing + PAGE[last:]
        data = query("--search", "Port Chalmers - season ticket", page=broken)
        assert [r["price"] for r in data["results"]] == ["$171.90"]
        assert data["meta"]["partial"] and data["meta"]["skipped_count"] == 1
        assert "$85.90" in data["meta"]["skipped"][0]
    struck = PAGE.replace("Spectator all pools", "<s>Spectator all pools</s>")
    query("--search", "Spectator", page=struck, code=6)
    for args in [("--search", " "), ("--search", "Dolphins"), ("--page", "2")]:
        query(*args, code=2)
    assert "Stale" in query(page=PAGE.replace("2026/27", "2025/26"))["meta"]["note"]
    for page in ("", PAGE[:-12], PAGE.replace("<table ", "<table hidden ", 1),
                 PAGE.replace("GST Inclusive", "<del>GST Inclusive</del>"), PAGE.replace("2026/27", "2025/27"), PAGE.replace("GST Inclusive", "GST Extra"),
                 PAGE.replace("2026/27 (GST", "2027/28 (GST", 1), PAGE.replace("25 Jun 2026", "25 Jun 2027"),
                 PAGE.replace("support person", ""), PAGE.replace("</table>", "", 1), PAGE + '<a rel="next">'):
        query(page=page, code=6)
    for page in (PAGE.replace("$9.20", "<del>$9.20</del>"),
                 PAGE.replace("$9.20", "<span hidden>$9.20</span>"),
                 PAGE.replace("$9.20", ""), PAGE.replace("$9.20", "POA"),
                 PAGE.replace('headers="table05223r1c1"> Adult', 'headers="table05223r1c2"> Adult')):
        data = query(page=page)
        assert data["meta"]["partial"] and data["meta"]["skipped_count"] == 1
        assert data["meta"]["returned"] == 5 and "Adult Swim" in data["meta"]["skipped"][0]
        query("--search", "Adult Swim", page=page, code=6)
    query(page=cli.nzfetch.FetchError("timeout"), code=5)
    query(page=cli.nzfetch.Blocked("403"), code=4)
    limited = query(page=cli.nzfetch.RateLimited("429", retry_after="30"), code=4)
    assert limited["error"]["retry_after"] == "30"


if __name__ == "__main__":
    import nztime
    assert cli.nztime.NZ.utcoffset(cli.datetime(2027, 1, 1)).total_seconds() == 13 * 3600
    assert cli.plain("Hawke’s Bāy 2026–27") == cli.plain("Hawkes Bay 2026-27") == "hawkes bay 2026 27"
    assert not cli.plain(" ’ ")
    check()
    result = audit_skill(Path(__file__).resolve().parents[1])
    print(json.dumps(result))
    raise SystemExit(0 if result["ok"] else 1)
