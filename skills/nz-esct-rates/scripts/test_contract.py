#!/usr/bin/env python3
"""Check published ESCT threshold bands, legislation dates and source failures."""
from datetime import date
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "tests/fixtures/bands.html").read_text()


def run(*args, page=PAGE, day=date(2026, 12, 24), code=0, redirect=False):
    final_url = cli.URL + ("other" if redirect else "")
    reply = page if isinstance(page, Exception) else (page.encode(), "text/html", final_url)
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=[reply]) as request:
        data = cli.lookup([*args, "--json"], day)
    assert data.get("error", {}).get("code", 0) == code, data
    assert data["meta"]["source_url"] == cli.URL and data["meta"]["retrieved_at"].endswith("Z")
    if code == 2:
        request.assert_not_called()
    if code:
        assert data["results"] == []
    return data


def check_fixtures():
    data = run()
    meta, rows = data["meta"], data["results"]
    assert meta["paging_complete"] and not meta["partial"] and meta["total"] == meta["returned"] == 5
    assert meta["latest_data"] == "2026-09-04" and meta["table_replaced"] == "2025-04-01"
    assert meta["clause_url"].endswith("#DLM1523216") and len(meta["basis"]) == 2
    assert [r["rate_percent"] for r in rows] == ["10.5", "17.5", "30.0", "33.0", "39.0"]
    assert rows[0]["threshold_nzd"] == "$0 – $18,720" and rows[4]["threshold_nzd"] == "$216,001 upwards"
    assert rows[1]["rate_per_dollar"] == "0.175"
    for separator in ("-", " — ", "‑"):
        alternate = PAGE.replace(" – ", separator).replace("employer’s", "employer's")
        result = run(page=alternate)
        assert not result["meta"]["partial"]
        assert result["results"][0]["threshold_nzd"] == "$0" + separator + "$18,720"
        assert result["results"][-1] == rows[-1]
    for number in ("", "TBC", "99"):
        odd = PAGE.replace('headers="col1">2', 'headers="col1">' + number)
        result = run(page=odd)
        assert result["results"] == rows[:1] + rows[2:]
        assert result["meta"]["skipped_count"] == 1 and "row 2 " in result["meta"]["skipped"][0]
    shifted = PAGE.replace('headers="col1">2', 'headers="col1">3').replace('headers="col1">4', 'headers="col1">5')
    run(page=shifted, code=6)
    # Dropping the penultimate row leaves exactly one unexpected row number.
    start = PAGE.index('<tr>\n<td headers="col1">4')
    end = PAGE.index("</tr>", start) + len("</tr>")
    run(page=PAGE[:start] + PAGE[end:], code=6)
    bad_number = PAGE.replace('headers="col1">2', 'headers="col1">?')
    run(page=bad_number.replace("$64,201", "$64,200"), code=6)
    run(page=PAGE.replace("last dollar", "<del>last dollar</del>"), code=6)
    run(page=PAGE.replace("<thead>", "<thead hidden>"), code=6)
    run(page=PAGE.replace("<tbody>", "<tbody hidden>"), code=6)
    run("--amount", "20000", code=2)
    run("--page", "2", code=2)
    run(day=date(2026, 9, 3), code=6)
    for row in rows:
        number = row["row"]
        for field in ("threshold_nzd", "rate_per_dollar"):
            val = row[field]
            for bad in ("", "TBC", "<span hidden>" + val + "</span>", "<del>" + val + "</del>"):
                result = run(page=PAGE.replace(val, bad, 1))
                assert result["meta"]["partial"] and result["meta"]["skipped_count"] == 1
                assert f"row {number} " in result["meta"]["skipped"][0]
                assert result["results"] == rows[:number-1] + rows[number:]
    for old in ('<td headers="col3">0.175</td>', '0.175'):
        broken = PAGE.replace(old, "")
        assert run(page=broken)["results"] == rows[:1] + rows[2:]
    for bad in (PAGE[:-10], PAGE.replace("In force", "Repealed"), PAGE.replace("2007 No 97", "2007 No 96"),
                PAGE.replace("04 September 2026", "04 September 2027"), PAGE.replace("1 April 2025", "1 April 2027"),
                PAGE.replace("Tax rate", "Cents"), PAGE.replace("$18,721", "$18,720"),
                PAGE.replace("last dollar", "each dollar"), PAGE + '<a rel="next">'):
        run(page=bad, code=6)
    run(page=PAGE.replace("</html>", "<link rel = 'next'></html>"), code=6)
    hidden = PAGE.replace("<tr>\n<td headers=", "<tr hidden>\n<td headers=", 1)
    assert run(page=hidden)["meta"]["partial"]
    run(redirect=True, code=6)
    run(page="", code=4)
    run(page=cli.nzfetch.Blocked("challenge"), code=4)
    run(page=cli.nzfetch.FetchError("unavailable"), code=5)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
    assert run(page=limited, code=4)["error"]["retry_after"] == "120"


if __name__ == "__main__":
    report = audit_skill(ROOT)
    check_fixtures()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
