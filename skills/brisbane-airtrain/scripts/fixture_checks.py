"""Offline checks against trimmed timetable facts and abbreviated notices."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli

FIXTURES = Path(__file__).resolve().parents[1] / "tests" / "fixtures"


def run(command, response, expected=0, final=None):
    output = io.StringIO()
    reply = (response.encode(), "text/html", final or cli.URLS.get(command)) if isinstance(response, str) else None
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=reply,
                      side_effect=response if isinstance(response, Exception) else None) as fetch:
        with redirect_stdout(output):
            code = cli.main([command, "--json"])
        assert code == expected, output.getvalue()
        assert fetch.call_count == (0 if expected == 2 else 1)
    data = json.loads(output.getvalue())
    assert data["meta"]["retrieved_at"].endswith("Z")
    if expected:
        assert data["error"]["code"] == expected and data["results"] == []
    else:
        assert data["meta"]["source_url"] == cli.URLS[command]
        assert data["meta"]["total"] == len(data["results"])
        assert data["meta"]["paging_complete"]
    return data


def check_fixtures():
    hours = (FIXTURES / "hours.html").read_text(encoding="utf-8")
    changes = (FIXTURES / "changes.html").read_text(encoding="utf-8")
    rows = run("hours", hours)["results"]
    assert len(rows) == 6 and rows[2]["first_departure"] == "4:31am"
    assert rows[-1]["last_departure"] == "9:31pm" and rows[-1]["off_peak_interval"] == "–"
    notices = run("changes", changes)
    assert notices["meta"]["latest_data"].startswith("2025-08")
    assert "unknown" in notices["meta"]["date_basis"]
    station, closure = notices["results"]
    assert "Moorooka" in station["details"][0] and station["impacts"] == []
    first, last = closure["impacts"]
    assert first["dates"].startswith("Saturday 2") and first["travel_changes"].endswith("Banoon")
    assert "Tuesday 26" in last["dates"] and last["travel_changes"].endswith("Varsity Lakes")
    assert [a["label"] for a in last["links"]] == ["Monday 25", "Tuesday 26 January"]
    run("tomorrow", "", 2)
    run("hours", "", 6)
    run("hours", hours.replace("First Departure", "Arrival", 1), 6)
    run("changes", changes.replace("Travel changes", "Other"), 6)
    run("changes", changes.split("</table>")[0], 6)
    run("changes", changes + '<link rel="next">', 6)
    run("changes", changes.replace("2025-08", "2099-08"), 6)
    run("changes", cli.nzfetch.Blocked("blocked"), 4)
    run("hours", cli.nzfetch.FetchError("timeout"), 5)
    limited = run("hours", cli.nzfetch.RateLimited("HTTP 429", retry_after="120"), 4)
    assert limited["error"]["retry_after"] == "120"
