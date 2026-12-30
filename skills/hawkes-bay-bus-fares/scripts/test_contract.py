#!/usr/bin/env python3
"""Test fare periods, headings, alerts and filters offline."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests/fixtures"
PAGE = (FIXTURES / "fares.html").read_text()


def run(*args, expected=0, page=PAGE, failure=None, final=cli.SOURCE):
    reply = (page.encode(), "text/html", final)
    with patch.object(cli.nztime, "now", return_value=datetime(2026, 12, 24)), \
            patch.object(cli.nzfetch, "fetch_bytes", return_value=reply, side_effect=failure), redirect_stdout(io.StringIO()) as out:
        code = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert code == expected, data
    assert data["meta"]["source_url"] and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return data


def fixtures():
    data = run()
    meta = data["meta"]
    assert meta["total"] == meta["returned"] == 10 and meta["latest_data"] == "2026-05-03"
    assert meta["banners"][0]["text"] == "Example Routes 1 & 2 only"
    assert "overlap" in meta["notice"] and "90 minutes" in meta["conditions"][2]
    first, second = run("--passenger", "ADULT")["results"]
    assert first["cash"] == "$3.40" and second["bee_card"] == "$3.40"
    row, = run("--passenger", "community", "--zones", "2")["results"]
    assert row["bee_card"] == "$1.70" and row["cash"] == "$4.40"
    assert all(r["cash"] == r["bee_card"] == "Free" for r in run("--passenger", "Child")["results"])
    assert not run(page=PAGE[:PAGE.index('<div id="site-message')] + PAGE[PAGE.index('<button id="uparrow"'):])["meta"]["banners"]
    for args in (("--passenger", " "), ("--passenger", "missing"), ("--zones", "3"), ("--page", "2")):
        run(*args, expected=2)
    assert "366 days" in run(page=PAGE.replace("2026", "2020"))["meta"]["notice"]
    assert run("--passenger", "“Super–Gōld peak”")["meta"]["returned"] == 2
    assert run("--passenger", "Youth 5–18")["results"] == run("--passenger", "youth")["results"]
    assert run("--passenger", "(5")["results"] == run("--passenger", "youth")["results"]
    assert run("--passenger", "Youth (5–18)")["results"] == run("--passenger", "youth")["results"]
    assert run("--passenger", "(")["meta"]["returned"] == 8
    run(final=cli.SOURCE + "?old=1", expected=6)
    run(page=PAGE.replace("</html>", "<link rel = next></html>"), expected=6)
    run(page=PAGE.replace("Children", "Ch�ldren"), expected=6)
    for bad in (PAGE.replace("$3.40", "", 1), PAGE.replace("<td><p>$2.20</p></td>", "", 1),
                PAGE.replace("$3.40", "<del>$3.40</del>", 1),
                PAGE.replace("Adult", "Ad�lt", 1), PAGE.replace("Adult", "Unclear", 1)):
        partial = run(page=bad)
        assert partial["results"] == data["results"][1:]
        assert partial["meta"]["partial"] and partial["meta"]["skipped_count"] == 1
        assert "Zone 1 row 1" in partial["meta"]["skipped"][0]
        run("--passenger", "adult", "--zones", "1", page=bad, expected=6)
    assert run(page=PAGE.replace("$3.40", ""))["meta"]["skipped_count"] == 6
    duplicate = PAGE.split("<tr>")[2].split("</tr>")[0]
    repeated = PAGE.replace(duplicate, duplicate + "</tr><tr>" + duplicate, 1)
    assert run(page=repeated)["meta"]["skipped"] == ["Zone 1 row 1: Adult (18+)", "Zone 1 row 2: Adult (18+)"]
    with patch.object(cli.nztime, "now", return_value=datetime(2026, 12, 24)), \
            patch.object(cli.nzfetch, "fetch_bytes", return_value=(repeated.encode(), "text/html", cli.SOURCE)), \
            redirect_stdout(io.StringIO()) as out:
        assert cli.main([]) == 0
    assert "Skipped | 2 | Zone 1 row 1: Adult" in out.getvalue()
    run(page=PAGE.replace("Free", "").replace("$", ""), expected=6)
    for old, new in (("</html>", ""), ("2026", "2030"), ("Cash", "Card"),
                     ("90 minutes", ""), ("data-lastedited", "edit"), ("Two zone fare", "One-zone fare"),
                     ("</tr>", ""), ("<td>", '<td colspan="2">'), ("Youth", "Old"), ("</td>", ""),
                     ("</html>", '<a rel="next">Next</a></html>'), ("Fares until", "Fares from")):
        assert old in PAGE
        run(page=PAGE.replace(old, new), expected=6)
    for bad in ("", "Please sign in", PAGE + PAGE):
        run(page=bad, expected=6)
    run(failure=cli.nzfetch.Blocked("403"), expected=4)
    run(failure=cli.nzfetch.FetchError("timeout"), expected=5)
    limited = run(failure=cli.nzfetch.RateLimited("HTTP 429", retry_after="40"), expected=4)
    assert limited["error"]["retry_after"] == "40"


if __name__ == "__main__":
    assert not cli.age_warning(366)
    assert "This schedule is over 366 days old" in cli.age_warning(367)
    assert cli.plain("Hawke’s Bay – Café") == cli.plain("Hawkes Bay - Cafe")
    assert cli.plain(" ’ ") == ""
    report = audit_skill(ROOT)
    fixtures()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
