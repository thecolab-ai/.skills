#!/usr/bin/env python3
"""Check an ACT forecast at midnight in Canberra, and malformed inputs."""
import io
import json
from contextlib import redirect_stdout
from datetime import datetime, timezone, timedelta
from pathlib import Path
from unittest.mock import patch

from smoke_test import SAMPLE, cli, fixture_checks
from contract_test import audit_skill

NOW = datetime(2026, 12, 23, 13, tzinfo=timezone.utc)


def run(code, *args, page=SAMPLE, failure=None, now=NOW, final=cli.SOURCE, fetched=True):
    out = io.StringIO()
    with patch.object(cli, "datetime", wraps=datetime) as clock, redirect_stdout(out), patch.object(
            cli.nzfetch, "fetch_bytes", return_value=(page.encode(), "text/html", final), side_effect=failure) as fetch:
        clock.now.return_value = now
        assert cli.main([*args, "--json"]) == code, out.getvalue()
        assert fetch.call_count == int(fetched)
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"] == cli.SOURCE and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and data["results"] == []
    return data


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    fixture_checks()
    assert run(0)["meta"]["returned"] == 4
    assert run(0, "--day", "today")["results"][0]["date"] == "2026-12-24"
    assert run(0, "--day", "tomorrow")["results"] == [{"date": "2026-12-25", "fire_danger": "High"}]
    rollover = SAMPLE.replace(">24<", ">31<")
    for day in range(1, 4):
        rollover = rollover.replace(f">{24+day}</div>\n", f">0{day}</div>\n")
    rollover = rollover.replace("Dec", "Jan").replace("Jan", "Dec", 1)
    assert run(0, page=rollover, now=NOW + timedelta(days=7))["meta"]["forecast_end"] == "2027-01-03"
    run(2, "--day", "yesterday", fetched=False)
    run(2, "--page", "2", fetched=False)
    run(6, now=NOW - timedelta(seconds=1))
    late = run(0, "--day", "today", now=NOW + timedelta(days=1))
    assert late["results"] == [{"date": "2026-12-25", "fire_danger": "High"}]
    assert "Stale forecast" in late["meta"]["warning"]
    assert run(0, "--day", "tomorrow", page=rollover, now=NOW + timedelta(days=8))["results"][0]["date"] == "2027-01-02"
    run(6, "--day", "tomorrow", now=NOW + timedelta(days=3))
    run(6, now=NOW + timedelta(days=4))
    for name in ("‘Sāturday’", "2026-12-26", "day–after–tomorrow"):
        assert run(0, "--day", name)["results"][0]["date"] == "2026-12-26"
    run(2, "--day", "2026-02-31", fetched=False)
    assert "outside" in run(2, "--day", "Monday")["error"]["message"]
    with patch.object(cli, "datetime", wraps=datetime) as clock, redirect_stdout(io.StringIO()) as out:
        clock.now.return_value = NOW
        broken = SAMPLE.replace(">High<", ">Unknown<").encode()
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(broken, "text/html", cli.SOURCE)):
            assert cli.main([]) == 0
        assert "Skipped 1" in out.getvalue() and "2026-12-25" in out.getvalue()
    run(6, final=cli.SOURCE + "offline")
    orphan = '<div class="fire-danger-display__date-forecast">Extreme</div>'
    run(6, page=SAMPLE.replace("</html>", orphan + "</html>"))
    no_rating = SAMPLE.replace("state=high", "state=no-rating").replace(">High<", ">No Rating<")
    assert run(0, "--day", "tomorrow", page=no_rating)["results"][0]["fire_danger"] == "No Rating"
    for bad in ("", SAMPLE[:-10], SAMPLE + SAMPLE, SAMPLE + '<a rel="next">',
                SAMPLE.replace("</html>", "<link rel = next href='?page=2'></html>"),
                "<!--" + SAMPLE + "--></html>", SAMPLE.replace("date-month", "month"),
                SAMPLE.replace("date-forecast", "other")):
        run(6, page=bad)
    for bad, day in ((SAMPLE.replace("Friday", "Thursday"), 25),
                     (SAMPLE.replace("Moderate", "Extreme", 1), 24),
                     (SAMPLE.replace("High", "Unknown"), 25),
                     (SAMPLE.replace("state=high", "state=extreme"), 25),
                     (SAMPLE.replace(">High</div>", ">High</div>" + orphan), 25),
                     (SAMPLE.replace(">High</div>", ">High</div>" + orphan.replace("Extreme", "")), 25),
                     (SAMPLE.replace(">26<", ">25<"), 26),
                     (SAMPLE.replace("date-month", "month", 1), 24),
                     (SAMPLE.replace(">High<", "><"), 25)):
        result = run(0, page=bad)
        meta = result["meta"]
        assert meta["partial"] and meta["skipped_count"] == 1 and meta["returned"] == 3
        assert meta["forecast_start"] == "2026-12-24" and meta["forecast_end"] == "2026-12-27"
        missing = f"2026-12-{day}"
        assert meta["skipped"][0]["date"] == missing
        assert all(r["date"] != missing for r in result["results"])
        run(6, "--day", missing, page=bad)
        assert run(0, "--day", "Sunday", page=bad)["results"][0]["date"] == "2026-12-27"
    run(4, failure=cli.nzfetch.Blocked("403"))
    run(5, failure=cli.nzfetch.FetchError("timeout"))
    assert run(4, failure=cli.nzfetch.RateLimited("429", retry_after="120"))["error"]["retry_after"] == "120"
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
