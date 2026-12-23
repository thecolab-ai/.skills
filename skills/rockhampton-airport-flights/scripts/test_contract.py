#!/usr/bin/env python3
"""Offline timetable, freshness and query checks."""
import io
import json
from contextlib import redirect_stdout
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import NOW, fixture
from contract_test import audit_skill


def probe(expected, data, *args, failure=None):
    with patch.object(cli, "datetime", wraps=datetime) as clock, \
            patch.object(cli.nzfetch, "fetch_text", return_value=data, side_effect=failure), \
            redirect_stdout(io.StringIO()) as out:
        clock.now.return_value = NOW
        code = cli.main([*(args or ("arrivals",)), "--json"])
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
    data = fixture()
    found = probe(0, data, "arrivals", "--flight", "zz10")
    assert found["meta"]["scheduled_dates"] == ["2026-12-31"] and found["results"][0]["public_status"] == "Delayed"
    assert probe(0, data, "departures", "--airport", "mky")["results"][0]["estimated"] is None
    blank = data.replace("<span>Delayed</span>", "<span />").replace("<span></span>", "<span/>")
    arrival = probe(0, blank, "arrivals")["results"][0]
    assert arrival["public_status"] is None and arrival["estimated"] == "2027-01-01T00:20:00"
    departure = probe(0, blank, "departures")["results"][0]
    assert departure["public_status"] is None and departure["estimated"] is None
    probe(6, data.replace("<span>ZZ10</span>", "<span />"))
    start = data.index('<tr class="tbrow')
    first = data[start:data.index("</tr>", start) + 5]
    for malformed in (first.replace("ZZ10", ""), first.replace("11:45", "11:65")):
        mixed = data.replace(first, malformed + first.replace("ZZ10", "ZZ12"))
        partial = probe(0, mixed, "arrivals")
        assert [row["flight"] for row in partial["results"]] == ["ZZ12"]
        assert partial["meta"]["board_total"] == 2 and partial["meta"]["partial"]
        assert partial["meta"]["skipped_rows"] == {"arrivals": [1], "departures": []}
        assert partial["meta"]["skipped_count"] == 1 and "arrivals" in partial["meta"]["warning"]
        assert probe(0, mixed, "departures")["results"][0]["flight"] == "ZZ11"
        probe(6, mixed, "arrivals", "--flight", "ZZ10")
        probe(2, mixed, "departures", "--flight", "ZZ99")
    probe(6, data.replace("ZZ11", ""), "departures")
    probe(2, data, "invalid")
    probe(2, data, "arrivals", "--flight", "ZZ99")
    probe(2, data, "arrivals", "--airport", "AAA")
    probe(2, data, "arrivals", "--page", "2")
    probe(6, data.replace("ZZ10", "ZZ88", 1))
    for before, after in (("Destination", "From"), ("11:45:00 PM", "24:55:00 PM"),
                          ("31/12/2026", "30/11/2026"), ("Estimated Time", "Actual"),
                          ("</html>", ""), ("</html>", '<a rel="next"></a></html>'),
                          ('</html>', '<a rel=next href="?page=2">Next</a></html>'),
                          ("</tr>", ""), ("<span>Delayed</span>", "")):
        assert before in data
        probe(6, data.replace(before, after))
    probe(6, "")
    probe(4, data, failure=cli.nzfetch.Blocked("403"))
    limited = probe(4, data, failure=cli.nzfetch.RateLimited("429", retry_after="60"))
    assert limited["error"]["retry_after"] == "60"
    probe(5, data, failure=cli.nzfetch.FetchError("timeout"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
