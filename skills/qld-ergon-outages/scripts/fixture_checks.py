"""Ergon text view layout with invented event details and places."""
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
    page = (FIXTURES / "register.html").read_text()
    args = ("4400",)
    with patch.object(cli, "datetime", wraps=datetime) as clock, patch.object(cli.nzfetch, "fetch_text") as fetch:
        clock.now.return_value = datetime(2026, 12, 23, 21, 20, tzinfo=cli.AEST)
        fetch.return_value = page
        p = run("Example Regional", "--limit", "1")
        assert p["meta"]["source_url"] == cli.URL and p["meta"]["latest_data"].startswith("2026-12-23T21:10:29")
        assert p["meta"]["truncated"] and p["meta"]["listed_events"] == 2 and not p["meta"]["coverage_complete"]
        first = p["results"][0]
        assert first["timing_value"] == "Under Investigation" and first["customers_affected"] == 6
        assert first["start"] == "2026-12-23T15:10:00+10:00"
        assert first["locations"][1] == {"suburb": "second", "streets": "sample rd"}
        assert run(*args)["results"] == [first] and run("First")["results"] == [first]
        assert run("SECOND")["meta"]["matched"] == 2
        second = run("ex2")["results"][0]
        assert second["timing_value"] == "24/12/2026 08:00" and second["customers_affected"] == 1002
        print("[PASS] fixture timestamps, suburb and street pairs, councils, postcodes, IDs, unknown times and limits")
        for extra in ((" ",), ("123",), ("--limit", "0"), ("Unknown",), ("4409",)):
            run(*extra, expected=2)
        for old, new in (("1798024229", "1798000000"), ("1798024229", "1898024229"), ("hiddenDate", "other"),
                         ("Est. fix time", "Changed"), ("EX2", "EX1"), ("EXAMPLE REGIONAL'>Example", "OTHER'>Other"),
                         ("23/12/2026", "31/11/2026"), ("1,002", "-1"),
                         ("data-suburb", "missing"), ("FIRST,SECOND", "FIRST"), ("street-data", "street"),
                         ("</html>", ""), ("<html>", '<html><a rel="next">')):
            assert old in page
            fetch.return_value = page.replace(old, new)
            run(expected=6)
        fetch.return_value = ""
        run(expected=6)
        for exc, code in ((cli.nzfetch.RateLimited("429", retry_after="120"), 4),
                          (cli.nzfetch.Blocked("403"), 4), (cli.nzfetch.FetchError("timeout"), 5)):
            fetch.side_effect = exc
            failure = run(*args, expected=code)
            if isinstance(exc, cli.nzfetch.RateLimited):
                assert failure["error"]["retry_after"] == "120"
    print("[PASS] fixture empty, incomplete, duplicate, stale, changed, paged, blocked and rate-limited data")
