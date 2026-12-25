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
    import re
    arrivals, departures = data.rsplit("</table>", 2)[:2]
    departures = re.sub(r"<tr\b[^>]*>\s*<td\b.*?</tr>", "", departures, flags=re.S)
    without_departures = "</table>".join((arrivals, departures, data.rsplit("</table>", 1)[1]))
    assert probe(0, without_departures, "arrivals")["results"]
    # Headings alone do not say that there are no flights.
    assert "does not say" in probe(6, without_departures, "departures")["error"]["message"]
    for extra in ("<tr><td colspan='6'>Unable to load</td></tr>", "Schedule unavailable", "<div>Schedule"):
        head, tail = without_departures.rsplit("</tbody>", 1)
        probe(6, head + extra + "</tbody>" + tail, "departures")
    for link in ("<link href='?page=2' rel=next>", '<a href="?page=2"><span>Next</span></a>'):
        probe(6, without_departures.replace("</html>", link + "</html>"), "departures")
        probe(6, data.replace("</html>", link + "</html>"))
    old = probe(0, data.replace("31-Dec", "30-Dec").replace("01-Jan", "31-Dec"))
    assert "precede today" in old["meta"]["warning"]
    found = probe(0, data, "arrivals", "--flight", "zz10")
    assert found["meta"]["scheduled_dates"] == ["31-Dec"] and found["results"][0]["public_status"] == "Delayed"
    assert probe(0, data, "departures")["results"][0]["actual_column"] is None
    probe(2, data, "invalid")
    probe(2, data, "arrivals", "--flight", "ZZ99")
    for before, after in (("elementor-hidden-desktop", ""), ("jet-dynamic-table", "another"),
                          ("23:45", "24:55"), ("31-Dec", "01-May"), ("Actual", "Estimated"),
                          ("</html>", ""), ("</html>", '<a rel="next"></a></html>'),
                          ("ZZ11", ""), ("</tr>", ""), ("<td>Delayed</td>", "")):
        probe(6, data.replace(before, after))
    probe(6, "")
    probe(4, data, failure=cli.nzfetch.Blocked("403"))
    limited = probe(4, data, failure=cli.nzfetch.RateLimited("429", retry_after="60"))
    assert limited["error"]["retry_after"] == "60"
    probe(5, data, failure=cli.nzfetch.FetchError("timeout"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
