"""Selected Brisbane City Council event rows including date-only records."""
import io
import json
from contextlib import redirect_stdout
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli

FIXTURES = Path(__file__).resolve().parents[1] / "tests" / "fixtures"


def run(*args, expected=0):
    out = io.StringIO()
    with redirect_stdout(out):
        rc = cli.main([*args, "--json"])
    payload = json.loads(out.getvalue())
    assert rc == expected and payload["meta"]["retrieved_at"].endswith("Z"), payload
    if expected:
        assert payload["error"]["code"] == rc and payload["results"] == []
    return payload


def check_fixtures():
    info = json.loads((FIXTURES / "metadata.json").read_text())
    rows = json.loads((FIXTURES / "events.json").read_text())
    args = ("search", "--on", "today")
    with patch.object(cli, "datetime", wraps=datetime) as clock, patch.object(cli.nzfetch, "fetch_json") as fetch:
        clock.now.return_value = datetime(2026, 12, 23, 18, tzinfo=cli.AEST)
        fetch.side_effect = [info, rows] * 8
        events = run(*args, "--limit", "3")
        meta = events["meta"]
        assert meta["source_url"] == cli.EXPORT and meta["latest_data"] == "2026-12-23"
        assert meta["matched"] == 5 and meta["truncated"] and meta["returned"] == 3
        assert meta["export_complete"] and not meta["calendar_complete"]
        dates = events["results"]
        assert dates[0]["title"] == "Precious" and dates[0]["last_date"] == "2027-04-01"
        assert dates[1]["last_date"] == dates[2]["last_date"] == "2026-12-23"
        assert all(r["start_local"] is None and r["end_local"] is None for r in dates)
        timed = run("search", "little planet", "--venue", "Mt Coot-tha")["results"][0]
        assert timed["start_local"] == "2026-12-23T10:15:00+10:00" and timed["bookings_required"] == "Yes"
        assert timed["cost"].startswith("Adult $11")
        assert run("search", "brick")["results"][0]["event_status"] == "Booked out"
        nye = run("search", "--on", "2027-01-01", "fireworks")["results"][0]
        assert nye["start_local"] == "2027-01-01T00:00:00+10:00" and "00:10:00" in nye["end_local"]
        print("[PASS] fixture partial calendar, date-only, ongoing, midnight session, price and booking fields")
        for extra in (("unknown",), ("--on", "2026-12-24", "Tiny Doors"), ("--on", "2027-04-02", "Precious"),
                      ("--venue", "missing")):
            assert "partial" in run("search", *extra, expected=2)["error"]["message"]
        custom = info["metas"]["custom"]
        none = {**info, "metas": {"default": {**info["metas"]["default"], "records_count": 0}, "custom": custom}}
        fetch.side_effect = [none, []]
        empty = run(*args)
        assert empty["results"] == [] and "any are on is unknown" in empty["meta"]["scope"]
        fetch.side_effect = [none, []]
        with redirect_stdout(io.StringIO()) as shown:
            assert cli.main(args) == 0
        assert "No events listed" in shown.getvalue()
        for pair in ([none, rows], [dict(none, errors=["timeout"]), []], [dict(none, partial=True), []],
                     [{**none, "error": "Service unavailable"}, []]):
            fetch.side_effect = pair
            run(*args, expected=6)
        fetch.side_effect = AssertionError("invalid input should not use the network")
        for extra in ((), ("--on", "2026-02-29"), ("--on", ""), ("--venue", " "), ("x", "--limit", "0")):
            run("search", *extra, expected=2)
        for bad in ([], rows[:-1], [rows[0]] * 6, {"next": "page2", "results": rows},
                    [dict(rows[0], end_datetime="2000-01-01T00:00:00Z"), *rows[1:]],
                    [dict(rows[0], start_datetime="2026-12-23T14:00:00"), *rows[1:]],
                    [{k: v for k, v in rows[0].items() if k != "status"}, *rows[1:]]):
            fetch.side_effect = [info, bad]
            run(*args, expected=6)
        clock.now.return_value = datetime(2026, 12, 25, tzinfo=cli.AEST)
        fetch.side_effect = [info]
        run(*args, expected=6)
        for exc, code in ((cli.nzfetch.RateLimited("429", retry_after="120"), 4),
                          (cli.nzfetch.Blocked("403"), 4), (cli.nzfetch.FetchError("timeout"), 5)):
            fetch.side_effect = exc
            failure = run(*args, expected=code)
            if isinstance(exc, cli.nzfetch.RateLimited):
                assert failure["error"]["retry_after"] == "120"
    print("[PASS] fixture missing, stale, malformed, partial, blocked and rate-limited data")
