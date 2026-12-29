#!/usr/bin/env python3
"""Check reduced gig cards and the public listing."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli


def invoke(*args):
    with redirect_stdout(io.StringIO()) as out:
        code = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"] == cli.URL and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return code, data


def fixtures():
    page = (Path(__file__).resolve().parents[1] / "tests/fixtures/guide.html").read_text()
    with patch.object(cli, "datetime", wraps=datetime) as clock, \
            patch.object(cli, "fetch_text", return_value=page) as fetch:
        clock.now.return_value = datetime(2027, 1, 16)
        code, data = invoke()
        assert not code and data["meta"]["total"] == 2 and not data["meta"]["partial"]
        a, b = data["results"]
        assert a["title"] == "Sample Band" and a["byline"] == "With Example" and a["includes_past_dates"]
        assert a["date_lines"] == ["Fri 15 Jan 2027 Few Tickets Left", "Sat 16 Jan 2027 Sold Out"]
        assert b["date_lines"] == ["Tue 11 May - Sun 16 2027"]
        assert invoke("--title", "BAND")[1]["results"] == [a]
        assert invoke("--title", "missing")[0] == invoke("--title", " ")[0] == invoke("--bad")[0] == 2
        fetch.return_value = page.replace("Fri 15", "Sat 16")
        assert len(invoke()[1]["results"][0]["date_lines"]) == 2
        for bad in ("", page[:-10], page.replace("/demo", "/music"), page.replace("image-body", "body"),
                    page.replace("<html>", '<html><a rel="next">Next</a>'),
                    page.replace("</html>", '<a rel=next href="?page=2">More</a></html>')):
            fetch.return_value = bad
            assert invoke()[0] == 6
        for bad in (page.replace("Fri 15", "Sat 15"), page.replace("Sold Out", ""),
                    page.replace("Fri 15", "Fri 32"), page.replace("/demo", "/new", 1),
                    page.replace("Sold Out", "<del>Sold Out</del>"), page.replace("Fri 15", "")):
            fetch.return_value = bad
            code, data = invoke()
            assert not code and data["meta"]["partial"] and data["results"] == [b]
            assert data["meta"]["skipped"] == ["Show 1 Sample Band"]
            assert invoke("--title", "Band")[0] == 6
        fetch.return_value = page
        clock.now.return_value = datetime(2027, 5, 17)
        assert invoke()[0] == 6
        for exc, expected in [(cli.nzfetch.FetchError("timeout"), 5), (cli.nzfetch.Blocked("403"), 4),
                              (cli.nzfetch.RateLimited("429", retry_after="45"), 4)]:
            fetch.side_effect = exc
            code, data = invoke()
            assert code == expected and data["error"].get("retry_after") == exc.retry_after


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture: dates, status labels, partial cards and errors")
    code, data = invoke()
    if code in (4, 5):
        print("[SKIP] live", data["error"]["message"])
    elif code:
        print("[FAIL] live", data["error"]["message"])
        raise SystemExit(code)
    else:
        m = data["meta"]
        assert m["returned"] == len(data["results"]) == m["total"] - m["skipped_count"]
        assert all(r["title"] and r["date_lines"] for r in data["results"])
        print("[PASS] live", m["returned"], "of", m["total"], "shows")
