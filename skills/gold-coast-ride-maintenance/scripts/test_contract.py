#!/usr/bin/env python3
"""Deterministic repository contract test for this skill."""
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT / "lib"))

from contract_test import audit_skill  # noqa: E402
from fixture_checks import check_fixtures  # noqa: E402


def main() -> int:
    result = audit_skill(Path(__file__).resolve().parents[1])
    if result["ok"]:
        check_fixtures()
        result["checks"].extend(("provenance", "json_errors", "schedule_counts", "local_date"))
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0 if result["ok"] else 1


def check_details():
    from fixture_checks import FIXTURES, run, datetime, patch, cli
    schedule = (FIXTURES / "schedule.html").read_text()
    with patch.object(cli, "datetime", wraps=datetime) as clock, patch.object(cli, "fetch_text") as fetch:
        clock.now.return_value = datetime(2026, 12, 23, 10, tzinfo=cli.AEST)
        fetch.return_value = schedule.replace("Example Mountain", "Éxample–Mountain! Ride").replace(
            "Wind delay</p></div></div>", 'Wind delay</p></div></div><p class="x_maintenanceMessage">Wind &amp; rain</p>')
        match, = run("Sea World", "--ride", "example mountain ride")["results"][0]["matches"]
        assert match["notice"] == "Wind delay" and match["maintenance_message"] == "Wind & rain"
        miss = run("Seā World", "--ride", "wetnwild", expected=2)
        assert miss["meta"]["source_url"] == cli.PARKS["seaworld"]
        assert run("seaworld", "--ride", "!")["results"][0]["matches"] == [match]
        import io
        from contextlib import redirect_stdout
        with redirect_stdout(io.StringIO()) as out:
            cli.display(run("seaworld"))
        assert "Wind delay" in out.getvalue() and "Wind & rain" in out.getvalue()
        for broken in (schedule.replace("Wind delay", ""), schedule.replace("Example Mountain", "")):
            fetch.return_value = broken
            doc = run("seaworld", "--ride", "Slide")
            assert doc["results"][0]["matches"][0]["green_tick"]
            assert not doc["meta"]["complete"] and doc["meta"]["skipped_count"] == 1
            assert "attraction 2" in doc["meta"]["skipped"][0] and doc["meta"]["source_rows"] == 2
            run("seaworld", "--ride", "Mountain", expected=6)
        clock.now.return_value = datetime(2026, 12, 24, 2, tzinfo=cli.AEST)
        assert "Skipped 1" in run("seaworld")["meta"]["note"]
        fetch.return_value = schedule
        assert "2026-12-23" in run("seaworld", "--ride", "Missing", expected=2)["error"]["message"]
        fetch.return_value = schedule.replace("Wind delay", "").replace("Sample &amp; Slide", "")
        run("seaworld", expected=6)
        fetch.side_effect = cli.nzfetch.FetchError("timeout")
        failure = run("Wet’n’Wild", expected=5)
        assert failure["meta"]["source_url"] == cli.PARKS["wetnwild"]


def check_empty():
    from fixture_checks import FIXTURES, run, datetime, patch, cli
    schedule = (FIXTURES / "schedule.html").read_text().split('<div class="x_attraction">')[0] + "</body></html>"
    with patch.object(cli, "datetime", wraps=datetime) as clock:
        clock.now.return_value = datetime(2026, 12, 23, 10, tzinfo=cli.AEST)
        with patch.object(cli, "fetch_text") as fetch:
            empty = schedule.replace("1<!--", "0<!--")
            fetch.return_value = empty
            doc = run("seaworld")
            assert doc["results"] == [] and doc["meta"]["returned"] == 0
            assert "No attractions listed" in doc["meta"]["note"] and not doc["meta"]["complete"]
            for page in (schedule, empty.replace("</body>", "Unavailable</body>"),
                         empty.replace("</body>", "<link rel='alternate next'></body>")):
                fetch.return_value = page
                run("seaworld", expected=6)
        clock.now.return_value = datetime(2026, 12, 26, 12, tzinfo=cli.AEST)
        clear = (FIXTURES / "no-maintenance.html").read_bytes()
        url = cli.PARKS["wetnwild"]
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(clear, "text/html", url + "/")):
            park, = run("wetnwild")["results"]
            assert park["notices"] == [] and park["maintenance_count"] == 0 and park["operational_count"] == 19
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(clear, "text/html", url + "/other")):
            run("wetnwild", expected=6)


if __name__ == "__main__":
    check_details()
    check_empty()
    import cli
    assert cli.plain("Hawke's Bay 2026-27") == cli.plain("Hāwke’s Bay 2026–27") == "hawkes bay 2026 27"
    assert cli.plain(" ’ ") == ""
    raise SystemExit(main())
