#!/usr/bin/env python3
"""Exercise festival dates and filters."""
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
    sample = (Path(__file__).resolve().parents[1] / "tests/fixtures/lineup.html").read_text()
    home = "<html>10 DAYS<br/>2 EVENTS<br/></html>"
    with patch.object(cli, "fetch_page") as fetch, patch.object(cli, "datetime", wraps=datetime) as now:
        now.now.return_value = datetime(2027, 3, 1)
        fetch.side_effect = lambda url, **kw: sample if url == cli.LINEUP else home
        code, data = run("--title", "Hikoi", "--on", "2027-02-21", "--category", "hamlit")
        assert code == 0 and data["results"][0]["dates"] == ["2027-02-20", "2027-02-21"]
        assert data["meta"]["listed"] == 2 and "Historical" in data["meta"]["warning"]
        code, data = run("--on", "2027-02-28")
        row, = data["results"]
        assert not code and row["listing_url"] is None and row["category"] is None
        assert run("--title", "hub", "--on", "2027-02-21")[0] == 2
        for args in [("--category", "unknown"), ("--title", " "), ("--on", "2027-02-29")]:
            assert run(*args)[0] == 2
        for old, new in [('field="dates"', 'field="day"'), ("</html>", ""),
                         ("</main>", '<a rel="next"></a></main>'), ("category", "genre")]:
            fetch.side_effect = [sample.replace(old, new), home]
            assert run()[0] == 6
        fetch.side_effect = [sample, home.replace("2 EVENTS", "3 EVENTS")]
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
        assert data["meta"]["listed"] == len(data["results"]) + data["meta"]["skipped_count"]
        print("[PASS] live lineup", data["meta"]["returned"], "events", "skipped", data["meta"]["skipped"])
