#!/usr/bin/env python3
"""Offline status, hour and refusal checks."""
from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text())
PAGE = ("<html><h1>Lifts expected to open&nbsp;today</h1>" + SAMPLE["legend"] +
        "<table>" + SAMPLE["header"] + "".join(SAMPLE["rows"]) +
        "</table>This report reflects conditions</html>")


def run(body, code=0, *args, final=cli.URL):
    out = StringIO()
    error = body if isinstance(body, Exception) else None
    reply = error or (body.encode(), "text/html", final)
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=[reply]), redirect_stdout(out):
        assert cli.main([*args, "--json"]) == code, out.getvalue()
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"] and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return data


def fixture():
    tomorrow = PAGE.replace("today", "tomorrow")
    empty = tomorrow.replace("".join(SAMPLE["rows"]), "").replace(": 1", ": 0")
    run(empty, 6)
    run(tomorrow, final=cli.URL + "/")
    run(tomorrow, 6, final=cli.URL + "/other")
    assert run(tomorrow)["meta"]["heading"].endswith("tomorrow")
    run(empty.replace("Closed: 0", "Closed: 1"), 6)
    run(empty.replace("</table>", "Unavailable</table>"), 6)
    run(tomorrow.replace(": 1", ": 0"), 6)
    answer = run(PAGE, 0, "--area", "north hill", "--lift", "upper")
    meta = answer["meta"]
    assert meta["report_date"] is None and not meta["partial"] and meta["total"] == 2
    assert meta["returned"] == 1 and meta["published_totals"]["Open"] == 1
    current = run(PAGE.replace("Lifts expected to open&nbsp;today", "Current Lift Status"))
    assert current["meta"]["heading"] == "Current Lift Status" and current["meta"]["total"] == 2
    assert meta["heading"] == "Lifts expected to open today"
    row, = answer["results"]
    assert row["report_status"] == "Closed" and row["opens"] == "8:00AM"
    assert row["lift"].endswith(", training only")
    for args in (("--area", "North"), ("--lift", "unknown"), ("--lift", " ")):
        run(PAGE, 2, *args)
    for old, new in (("title='closed'", "title='Open'"), ("Upper Chair, training only", ""),
                     ("<td>8:00AM</td>", "")):
        partial = run(PAGE.replace(old, new))
        assert partial["meta"]["partial"] and partial["meta"]["skipped_count"] == 1
        assert partial["results"][0]["lift"] == "Lower Tow"
    icons = PAGE.replace("Open: 1", "<img src='/open.png' alt='open'> Open: 1")
    conflict = icons.replace("alt='Closed'", "src='/open.png' alt='Closed'")
    assert run(conflict)["meta"]["skipped_count"] == 1
    run(conflict, 6, "--lift", "upper")
    run(PAGE.replace("</table>", "</table><a rel='next' href='?page=2'>Next</a>"), 6)
    run(PAGE.replace("<html>", "<html><head><link rel='next' href='?page=2'></head>"), 6)
    assert run(PAGE, 0, "--area", "Nōrth Hill", "--lift", "Ūpper")["results"] == answer["results"]
    hidden = PAGE.replace(SAMPLE["rows"][1], SAMPLE["rows"][1].replace("<tr>", "<tr hidden>"))
    assert run(hidden)["meta"]["skipped_count"] == 1
    run(hidden, 6, "--lift", "lower")
    for status in ("On Hold", "Busy", "On Standby"):
        changed = PAGE.replace("Open: 1", "Open: 0").replace(status + ": 0", status + ": 1")
        result = run(changed.replace("'Open'", f"'{status}'"))
        assert result["results"][1]["report_status"] == status and not result["meta"]["partial"]
    missing = run(PAGE.replace("8:00AM", ""))
    assert missing["meta"]["partial"] and missing["results"][0]["opens"] is None
    assert run(PAGE.replace("Closed: 1", "Closed: 2"))["meta"]["partial"]
    assert run(PAGE.replace("</table>", SAMPLE["rows"][0] + "</table>"))["meta"]["skipped_count"] == 2
    for bad in (PAGE[:-10], PAGE.replace("Opens", "Changed"), "", PAGE.replace("today", "yesterday")):
        run(bad, 6)
    run("<title>Just a moment...</title>", 4)
    run(cli.nzfetch.Blocked("403"), 4)
    run(cli.nzfetch.FetchError("timeout"), 5)
    limited = cli.nzfetch.RateLimited("429", retry_after="60")
    assert run(limited, 4)["error"]["retry_after"] == "60"


if __name__ == "__main__":
    import cli
    assert cli.plain("Hawke’s Bāy–2026") == cli.plain("Hawkes Bay 2026")
    assert cli.plain(" \u200b’ ") == ""

    result = audit_skill(ROOT)
    assert result["ok"], result
    fixture()
    print("[PASS] audit, status labels, times, partial rows and network failures")
