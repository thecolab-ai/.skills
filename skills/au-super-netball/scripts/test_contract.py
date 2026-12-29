#!/usr/bin/env python3
"""Offline tests of the public JSON view and CLI."""
from contextlib import redirect_stdout
from io import StringIO
import html
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
ROWS = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text())["rows"]


def page(rows):
    return ('<title>View JSON for the full Super Netball 2025 fixture | Fixture Download</title>'
            '<textarea rows="20">' + html.escape(json.dumps(rows)) + '</textarea></html>')


def run(body, code, *args, final=cli.VIEW.format(2025)):
    out = StringIO()
    error = body if isinstance(body, Exception) else None
    reply = None if error else (body.encode(), "text/html", final)
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=reply, side_effect=error), redirect_stdout(out):
        assert cli.main(["2025", *args, "--json"]) == code, out.getvalue()
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"] and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return data


def fixture():
    run(page([]), 6)
    run(page(ROWS), 6, final=cli.VIEW.format(2024))
    run(page(ROWS), 0, final=cli.VIEW.format(2025) + "/")
    run(page([]).replace("</html>", "<a rel='next'>Next</a></html>"), 6)
    body = page(ROWS)
    partial = run(body.replace("{", "{&quot;HomeTeamScore&quot;: 99,", 1), 0)
    assert partial["meta"]["skipped_count"] == 1 and partial["results"][0]["round"] == 2
    nested = body.replace(html.escape('"HomeTeamScore": null'), html.escape('"HomeTeamScore": {"x":1,"x":2}'))
    assert run(nested, 0)["meta"]["skipped_count"] == 1
    run("<a rel = 'next' href='more'>Next</a>" + body, 6)
    run("<a rel='nofollow next' href='more'>Next</a>" + body, 6)
    run("<link rel='prev' href='?page=1'>" + body, 6)
    run("<a href='?page=2'>Next</a>" + body, 6)
    data = run(body, 0, "--team", "blue")
    assert data["meta"]["total"] == data["meta"]["returned"] == 2
    early, late = data["results"]
    assert early["listed_winner"] == "Gold" and late["listed_winner"] is None
    short = dict(ROWS[0], HomeTeam="Fever", AwayTeam="Vixens", Winner="Vixens")
    long = dict(ROWS[1], HomeTeam="NSW Swifts", AwayTeam="Melbourne Vixens")
    season = page([short, long])
    assert run(season, 0, "--team", "“West–Coast Fēver”", "--city", "perth")["meta"]["timezone"] == "Australia/Perth"
    assert run(season, 0, "--team", "Vixens")["meta"]["returned"] == 2
    assert run(season, 0, "--team", "Melbourne Vixens")["results"][0]["away"] == "Vixens"
    assert run(season, 0, "--team", "swifts")["results"][0]["home"] == "NSW Swifts"
    alias = page([dict(short, Winner="Melbourne Vixens")])
    assert run(alias, 0)["results"][0]["listed_winner"] == "Melbourne Vixens"
    run(season, 2, "--team", "Coast")
    draw = dict(short, Winner="Draw", AwayTeamScore=0)
    assert run(page([draw]), 0)["results"][0]["listed_winner"] == "Draw"
    for bad in (dict(short, Winner="Fever"), dict(short, Winner="Other"),
                dict(short, AwayTeam="West Coast Fever")):
        meta = run(page([bad, long]), 0)["meta"]
        assert meta["skipped_count"] == 1 and "match 1" in meta["skipped"][0]
    duplicate = dict(short, HomeTeam="West Coast Fever")
    meta = run(page([short, long, duplicate]), 0)["meta"]
    assert meta["skipped_count"] == 2 and "Fever v Vixens" in meta["skipped"][0]
    assert early["start_local"].endswith("17:00:00+11:00") and early["home_goals"] == 0
    assert late["start_local"].endswith("18:00:00+10:00") and late["home_goals"] is None
    west = run(body, 0, "--round", "1", "--city", "Perth")
    assert west["results"][0]["start_local"].endswith("14:00:00+08:00")
    for args in (("--team", "x"), ("--round", "5"), ("--team", "Green", "--round", "1"),
                 ("--city", "Unknown"), ("--round", "0")):
        run(body, 2, *args)
    for bad in (None, {}, dict(ROWS[0], DateUtc="2024-01-01 03:00:00Z"),
                dict(ROWS[0], HomeTeamScore=None), dict(ROWS[0], Location=" ")):
        meta = run(page([bad, ROWS[1]]), 0)["meta"]
        assert meta["partial"] and meta["skipped_count"] == 1 and "row 1" in meta["skipped"][0]
    assert run(page(ROWS + ROWS[:1]), 0)["meta"]["skipped_count"] == 2
    miss = run(page([None, ROWS[1]]), 6, "--team", "Gold")
    assert "Cannot verify" in miss["error"]["message"] and "row 1" in miss["error"]["message"]
    for bad in (page(None), body[:-9], body.replace("2025 fixture", "2024 fixture"),
                body.replace("HomeTeamScore", "points"), '<a rel="next">' + body):
        run(bad, 6)
    run("<title>Just a moment...</title>", 4)
    run(cli.nzfetch.Blocked("403"), 4)
    run(cli.nzfetch.FetchError("timeout"), 5)
    limited = cli.nzfetch.RateLimited("429", retry_after="60")
    assert run(limited, 4)["error"]["retry_after"] == "60"


if __name__ == "__main__":
    assert cli.plain("Hawke’s Bay – Café") == cli.plain("Hawkes Bay - Cafe")
    assert cli.plain("  ’ ") == ""
    result = audit_skill(ROOT)
    assert result["ok"], result
    fixture()
    print("[PASS] audit, season, timezone, filters, partial results and network errors")
