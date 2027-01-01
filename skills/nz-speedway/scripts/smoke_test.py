#!/usr/bin/env python3
"""Exercise speedway fixture dates and failures."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli


def run(*args):
    with redirect_stdout(io.StringIO()) as buf:
        code = cli.main([*args, "--json"])
    data = json.loads(buf.getvalue())
    assert data["meta"]["source_url"] and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return code, data


def fixtures():
    from datetime import datetime
    sample = (Path(__file__).resolve().parents[1] / "tests/fixtures/upcoming.html").read_text()
    reply = sample.encode(), "text/html", cli.INDEX
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=reply) as fetch, \
            patch.object(cli, "datetime", wraps=datetime) as now:
        now.now.return_value = datetime(2026, 12, 26)
        code, data = run()
        assert code == 0 and data["meta"]["listed"] == 3
        first, second, last = data["results"]
        assert first["listed_time"] is None and first["town"] == "Stratford"
        assert second["listed_time"] == "11:00 AM" and second["date"] == "2027-01-03"
        assert last["date"] == "2027-09-05" and "TBC" in last["title"]
        assert run("--place", "Melton", "--on", "2027-01-03")[1]["results"] == [second]
        assert run("--title", "club")[1]["results"] == [second]
        for args in [("--place", "unknown"), ("--title", " "), ("--on", "2026-02-29")]:
            assert run(*args)[0] == 2
        now.now.return_value = datetime(2027, 1, 1)
        assert run()[1]["meta"]["excluded_past"] == 1
        now.now.return_value = datetime(2027, 10, 1)
        assert run()[0] == 6
        now.now.return_value = datetime(2026, 12, 24)
        fetch.return_value = sample.encode(), "text/html", cli.SITE
        assert run()[0] == 6
        fetch.return_value = sample.encode(), "text/html", cli.INDEX + "/"
        assert run()[0] == 0
        for before, after in [("Saturday", "Friday"), ("2027-09", "2026-09"), ("11:00 AM", "13:00 AM")]:
            fetch.return_value = sample.replace(before, after).encode(), "text/html", cli.INDEX
            code, data = run()
            assert code == 0 and data["meta"]["skipped_count"] == 1 and len(data["results"]) == 2
        for before, after in [("</html>", ""),
                              ("</html>", '<a rel="nofollow next" href="/page/2/">Next</a></html>'),
                              ("</html>", '<a rel="next"></a></html>'),
                              ("Showing <!-- -->3", "Showing <!-- -->4"), ("<h3 ", "<h4 ")]:
            fetch.return_value = sample.replace(before, after).encode(), "text/html", cli.INDEX
            assert run()[0] == 6
        for exc, code in [(cli.nzfetch.RateLimited("HTTP 429", retry_after="20"), 4),
                          (cli.nzfetch.Blocked("HTTP 403"), 4), (cli.nzfetch.FetchError("timeout"), 5)]:
            fetch.side_effect = exc
            assert run()[0] == code


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture dates, filters and failures")
    code, data = run()
    if code in (4, 5):
        print("[SKIP]", data["error"]["message"])
    elif code:
        print("[FAIL]", data["error"]["message"])
        raise SystemExit(1)
    else:
        meta = data["meta"]
        assert meta["listed"] - meta["excluded_past"] - meta["skipped_count"] == len(data["results"]) > 0
        print("[PASS] live meetings", data["meta"]["listed"])
