#!/usr/bin/env python3
"""Offline Karratha flight board and failure checks."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import fixture
from contract_test import audit_skill


def probe(expected, page, mode="arrivals", failure=None):
    with patch.object(cli, "datetime") as clock, patch.object(cli.nzfetch, "fetch_text", return_value=page, side_effect=failure), \
            redirect_stdout(io.StringIO()) as out:
        clock.now.return_value = datetime.fromisoformat("2026-12-31T12:00:00+08:00")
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
    import re
    arrivals, departures = page.rsplit("</table>", 2)[:2]
    departures = re.sub(r"<tr\b[^>]*>\s*<td\b.*?</tr>", "", departures, flags=re.S)
    without_departures = "</table>".join((arrivals, departures, page.rsplit("</table>", 1)[1]))
    assert probe(0, without_departures, "arrivals")["results"]
    empty = probe(0, without_departures, "departures")
    assert empty["results"] == [] and "No flights listed" in empty["meta"]["warning"]
    for bad in ("<table><p>Flights unavailable</p>", "<table><tr><td>", "<table></div>"):
        probe(6, bad.join(without_departures.rsplit("<table>", 1)), "departures")
    for extra in ("<p>Unable to load flights</p>", "<a class='next' href='/flights/2'>2</a>", "<div>"):
        probe(6, without_departures.replace("</html>", extra + "</html>"), "departures")
    probe(6, page.replace("</html>", "<a class='next' href='/flights/2'>2</a></html>"))
    flight = probe(0, page, "arrivals --flight xx101")["results"][0]
    assert flight["origin"] == "Town" and flight["flight_status"] == "DELAYED"
    assert probe(0, page.replace("31/12", "01/01"), "departures")["results"][0]["destination"] == "Town"
    probe(2, page, "departures --flight XX101")
    probe(2, page, "arrivals --flight missing")
    probe(2, page, "unknown")
    assert "may be old" in probe(0, page.replace("31/12", "30/12"))["meta"]["warning"]
    probe(6, "")
    for old, new in (("</html>", ""), ("31/12", "31/11"), ("Origin", "Destination"),
                     ("<tr>", ""), ("23:48", "25:48"), ("00:14", "00:77"),
                     ("ctype-d", "ctype-a"), ("<html>", '<html><a rel="next">')):
        assert old in page
        probe(6, page.replace(old, new, 1))
    probe(4, page, failure=cli.nzfetch.Blocked("403"))
    limited = probe(4, page, failure=cli.nzfetch.RateLimited("429", retry_after="60"))
    assert limited["error"]["retry_after"] == "60"
    probe(5, page, failure=cli.nzfetch.FetchError("timeout"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
