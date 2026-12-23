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
    found = probe(0, data, "arrivals", "--ship", "lotus")
    assert found["meta"]["partial_coverage"] and found["results"][0]["ship"] == "Yasa Lotus"
    assert probe(0, data, "arrivals", "--actual")["results"][0]["time"] == "2026-12-22T03:24:00+11:00"
    assert probe(0, data, "departures")["results"][0]["origin"] == "Geelong Refinery4"
    assert probe(0, data, "departures", "--actual")["results"][0]["to"] == "Unknown"
    assert probe(0, data, "in-port")["results"][0]["etd"] == "2026-12-26T15:01:00+11:00"
    probe(2, data, "invalid")
    probe(2, data, "arrivals", "--ship", "Unknown vessel")
    probe(2, data, "in-port", "--actual")
    for old, new in (("21:10", "15:10"), ("21:10", "23:55"), ("Ship Name", "Renamed"),
                     ("<tbody>", "<tbody><tr></tr>"), ("</table>", ""), ("</html>", ""),
                     ("Dec 24 2026  2:31AM", "Oct 04 2026  2:31AM"),
                     ("</section>", '<a rel="next">Next</a></section>'),
                     ("Expected Arrivals", "Actual Arrivals"), ("<td>Hobart</td>", "")):
        probe(6, data.replace(old, new))
    probe(4, data, failure=cli.nzfetch.Blocked("403"))
    limited = probe(4, data, failure=cli.nzfetch.RateLimited("429", retry_after="60"))
    assert limited["error"]["retry_after"] == "60"
    probe(5, data, failure=cli.nzfetch.FetchError("timeout"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
