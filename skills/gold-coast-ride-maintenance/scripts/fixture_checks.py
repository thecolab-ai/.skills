"""Synthetic park schedule and failure cases."""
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
    schedule = (FIXTURES / "schedule.html").read_text()
    args = ("seaworld",)
    with patch.object(cli, "datetime", wraps=datetime) as clock, patch.object(cli, "fetch_text") as fetch:
        clock.now.return_value = datetime(2026, 12, 23, 0, 5, tzinfo=cli.AEST)
        fetch.return_value = schedule
        data = run(*args)
        clock.now.assert_called_with(cli.AEST)
        assert data["meta"]["latest_data"] == "2026-12-23" and data["meta"]["source_rows"] == 2
        assert data["meta"]["today_confirmed"] and data["meta"]["complete"]
        notice, = data["results"][0]["notices"]
        assert notice["notice"] == "Wind delay" and not notice["green_tick"]
        match, = run(*args, "--ride", "SLIDE")["results"][0]["matches"]
        assert match["green_tick"] and match["notice"] is None and match["attraction"] == "Sample & Slide"
        run("unknown", expected=2)
        run(*args, "--ride", "", expected=2)
        run(*args, "--ride", "missing", expected=2)
        run("wetnwild", expected=6)
        clear = "\n".join(l for l in schedule.splitlines() if "Example Mountain" not in l)
        fetch.return_value = clear.replace('maintenance">1', 'maintenance">0')
        data = run(*args)
        assert data["meta"]["returned"] == 1 and data["meta"]["attractions_shown"] == 0
        assert data["results"][0]["maintenance_count"] == 0 and data["results"][0]["notices"] == []
        for bad in ("", clear, schedule[:-10], schedule.replace("Wednesday", "Friday"),
                    schedule.replace("2026-12-23", "2026-12-22"), schedule.replace("greenTick", "other"),
                    schedule.replace("Example Mountain", "Sample &amp; Slide"),
                    schedule.replace("<head>", '<head><link rel="next">')):
            fetch.return_value = bad
            run(*args, expected=6)
        # All three parks can still select the UTC date after Queensland midnight.
        clock.now.return_value = datetime(2026, 12, 24, 2, 43, tzinfo=cli.AEST)
        fetch.return_value = schedule
        lag = run(*args, "--ride", "SLIDE")
        assert lag["meta"]["latest_data"] == "2026-12-23"
        assert lag["meta"]["queensland_today"] == "2026-12-24"
        assert not lag["meta"]["complete"] and not lag["meta"]["today_confirmed"]
        assert lag["results"][0]["matches"] == [match]
        text = io.StringIO()
        with redirect_stdout(text):
            cli.display(lag)
        assert "2026-12-23" in text.getvalue() and "2026-12-24" in text.getvalue()
        assert "unknown" in text.getvalue() and lag["meta"]["note"] in text.getvalue()
        fetch.return_value = schedule.replace('value="2026-12-23"', 'value="2026-12-24"')
        run(*args, expected=6)
        fetch.return_value = schedule.replace("Wednesday", "Thursday")
        run(*args, expected=6)
        fetch.return_value = schedule
        clock.now.return_value = datetime(2026, 12, 24, 10, tzinfo=cli.AEST)
        run(*args, expected=6)
        for exc, code in ((cli.nzfetch.RateLimited("429", retry_after="120"), 4),
                          (cli.nzfetch.Blocked("403"), 4), (cli.nzfetch.FetchError("timeout"), 5)):
            fetch.side_effect = exc
            failure = run(*args, expected=code)
            if isinstance(exc, cli.nzfetch.RateLimited):
                assert failure["error"]["retry_after"] == "120"
    print("[PASS] selected day, counts, no maintenance, markers, bad input, date rollover and network")
