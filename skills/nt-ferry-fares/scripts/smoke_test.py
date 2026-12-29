#!/usr/bin/env python3
"""Offline source fixtures and one bounded live request."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli

FIXTURES = Path(__file__).resolve().parents[1] / "tests/fixtures"


def invoke(*args):
    out = io.StringIO()
    with redirect_stdout(out):
        code = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"] and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and data["results"] == []
    return code, data


def check_fixture():
    page = (FIXTURES / "tiwi.html").read_text()
    with patch.object(cli, "datetime", wraps=cli.datetime) as clock:
        clock.now.return_value = cli.datetime(2026, 12, 20, tzinfo=cli.timezone.utc)
        url = cli.BASE + cli.PAGES["tiwi"]
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(page.encode(), "text/html", url)) as fetch:
            assert invoke("unknown")[0] == 2
            fetch.assert_not_called()
            code, data = invoke("tiwi")
            assert code == 0 and data["meta"]["listed"] == 5
            assert data["meta"]["notes"]["Ferry fares"] == "*First **Second ^Conditions"
            assert data["results"][3]["fares"] == {"One way": "N/A", "Return": "$7.00", "Multi-ticket": None}
            assert data["results"][4]["fares"]["Multi-ticket"] == "1,234.50"
            assert invoke("groote")[0] == 6
            for bad in ["", page[:-10], page + 'rel="next"', page.replace("Return", "Round trip"),
                        page.replace("2026", "2028"),
                        page.replace("^Conditions", ""), page.replace("<td>", "<div>")]:
                fetch.return_value = (bad.encode(), "text/html", url)
                assert invoke("tiwi")[0] == 6
    for exc, expected in [(cli.nzfetch.Blocked("403"), 4), (cli.nzfetch.FetchError("down"), 5),
                          (cli.nzfetch.RateLimited("429", retry_after="30"), 4)]:
        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=exc):
            code, data = invoke("tiwi")
            assert code == expected and data["error"].get("retry_after") == exc.retry_after


def main():
    check_fixture()
    print("[PASS] fixture: source rows, filters and failures")
    code, data = invoke("tiwi")
    if code in (4, 5):
        print(f"[SKIP] live: {data['error']['message']}")
        return 0
    if code:
        print(f"[FAIL] live: {data['error']['message']}")
        return code
    assert data["meta"]["listed"] == len(data["results"]) + data["meta"]["skipped_count"]
    assert len(data["results"]) > 0
    print(f"[PASS] live: {len(data['results'])} records")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
