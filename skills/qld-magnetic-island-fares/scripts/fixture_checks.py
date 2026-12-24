"""Synthetic prices and hostile response checks."""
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
    source = (FIXTURES / "prices.html").read_text()
    page = dict(link=cli.URL, modified_gmt="2026-12-01T04:30:00", content=dict(rendered=source, protected=False))
    with patch.object(cli, "datetime", wraps=datetime) as clock, patch.object(cli.nzfetch, "fetch_json") as fetch:
        clock.now.return_value = datetime(2026, 12, 23, tzinfo=cli.timezone.utc)
        fetch.return_value = page
        data = run()
        assert data["meta"]["latest_data"] == "2026-12-01T04:30:00Z"
        assert data["meta"]["source_rows"] == data["meta"]["returned"] == 9
        tickets = run("ticket")["results"]
        assert len(tickets) == 6 and tickets[1]["passenger"] == "Student & trainee"
        assert tickets[0]["one_way"] == "$20" and tickets[0]["return_fare"] == "$30"
        assert tickets[4]["one_way"] == "FREE"
        passes = run("multipass")["results"]
        assert len(passes) == 3 and passes[0]["regular"]["total"] == "$110"
        assert passes[2]["island_resident"] == {"total": "$71.45", "per_trip": "$7.15"}
        run("missing", expected=2)
        fetch.return_value = dict(page, modified_gmt="2020-12-01T04:30:00")
        old = run()
        for bad in ({}, dict(page, link="other"),
                    dict(page, modified_gmt="2027-01-01T04:30:00"), dict(page, content={"protected": True})):
            fetch.return_value = bad
            run(expected=6)
        for a, b in (("Return", "Single"), ("Adult", "Someone"), ("$30", ""), (" per trip", ""),
                     ("$71.45", "TBC"), ("</main>", ""), ("verified", "all"), ("</main>", '<a rel="next"></a></main>'),
                     ("</main>", "<a class='next' href='?page=2'>More</a></main>")):
            assert a in source
            fetch.return_value = dict(page, content=dict(rendered=source.replace(a, b), protected=False))
            run(expected=6)
        for exc, code in ((cli.nzfetch.RateLimited("429", retry_after="120"), 4),
                          (cli.nzfetch.Blocked("403"), 4), (cli.nzfetch.FetchError("timeout"), 5)):
            fetch.side_effect = exc
            failure = run(expected=code)
            if isinstance(exc, cli.nzfetch.RateLimited):
                assert failure["error"]["retry_after"] == "120"
    print("[PASS] fares, trip amounts, changed terms, paging, blocked, stale and invalid responses")
    return old
