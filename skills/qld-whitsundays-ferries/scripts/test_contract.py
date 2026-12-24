#!/usr/bin/env python3
"""Offline Whitsunday transfer and failure checks."""
from contextlib import redirect_stdout
from datetime import datetime, timezone
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import fixture
from contract_test import audit_skill


def probe(expected, page, mode="airport", failure=None):
    with patch.object(cli.nzfetch, "fetch_text", return_value=page, side_effect=failure), \
            redirect_stdout(io.StringIO()) as out:
        code = cli.main([*mode.split(), "--json"])
    result = json.loads(out.getvalue())
    assert code == expected, result
    assert result["meta"]["source_url"] == cli.URL and result["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert result["error"]["code"] == code and result["results"] == []
    return result


def main():
    report = audit_skill(Path(__file__).resolve().parents[1])
    print(json.dumps(report))
    if not report["ok"]:
        return 1
    page = fixture()
    found = probe(0, page)
    assert found["meta"]["total"] == 10 and found["meta"]["returned"] == 2
    assert found["meta"]["latest_data"] == "2026-12-01"
    assert "Departure from Shute Harbour" in found["results"][0]["note"]
    assert "Departure to Shute Harbour" in found["results"][1]["note"]
    assert probe(0, page, "shute")["meta"]["returned"] == 4
    for group in cli.GROUPS:
        tables = probe(0, page, group)["results"]
        assert [x["direction"] for x in tables[:2]] == list(cli.GROUPS[group])
    with patch.object(cli, "datetime", wraps=datetime) as clock:
        clock.now.return_value = datetime(2028, 1, 1, tzinfo=timezone.utc)
        assert "stale" in probe(0, page)["meta"]["warning"]
    probe(2, page, "unknown")
    probe(6, "")
    for old, new in (("</html>", ""), ("2026-12", "2999-12"), ("December 2026", "December 2999"),
                     ("<td>", "<th>"), ("<table ", ""), ("Departs Daydream", "Arrives Daydream"),
                     ("Airlie Beach to Hamilton Island", "Hamilton Island to Airlie Beach"),
                     ("9:29am", "8:44am"), ("10:02am", "10:62am"),
                     ("Advance bookings", ""), ("Daydream Island Escapes", ""),
                     ("<html>", '<html><a rel="next">'),
                     ("</html>", '<a href="/two"><span>Next</span></a></html>')):
        assert old in page
        probe(6, page.replace(old, new, 1))
    probe(4, page, failure=cli.nzfetch.Blocked("403"))
    limited = probe(4, page, failure=cli.nzfetch.RateLimited("429", retry_after="60"))
    assert limited["error"]["retry_after"] == "60"
    probe(5, page, failure=cli.nzfetch.FetchError("timeout"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
