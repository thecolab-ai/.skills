#!/usr/bin/env python3
"""Test filtered and incomplete cards, then make one live listing request."""
from contextlib import redirect_stdout
from datetime import datetime, timezone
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


def reply(page, final=cli.URL):
    return page.encode(), "text/html", final


def fixtures():
    page = (Path(__file__).resolve().parents[1] / "tests/fixtures/events.html").read_text(encoding="utf-8")
    with patch.object(cli, "ZoneInfo", return_value=timezone.utc), \
            patch.object(cli, "datetime", wraps=datetime) as clock, \
            patch.object(cli.nzfetch, "fetch_bytes", return_value=reply(page)) as fetch:
        clock.now.return_value = datetime(2026, 12, 24)
        code, data = invoke()
        assert not code and not data["meta"]["partial"] and data["meta"]["total"] == 2
        a, b = data["results"]
        assert a["title"] == "Sample & Show" and a["time_warning"] and a["price_label"] == "Free"
        assert b["date_label"] == "27 December" and b["range_end"] == "2026-12-27"
        assert b["schedule"].startswith("Every Sunday") and b["price_label"] == "$12" and not b["time_warning"]
        assert invoke("--bogus")[0] == 2
        fetch.return_value = reply(page, cli.URL + "other/")
        assert invoke()[0] == 6
        fetch.return_value = reply(page, cli.URL.rstrip("/"))
        assert invoke()[0] == 0
        for bad in ("", page[:-10], page.replace("2 events", "1 event", 1),
                    page.replace("</html>", "<a rel = 'next' href='more'>Next</a></html>"),
                    page.replace("</html>", "<a rel='nofollow next' href='more'>Next</a></html>"),
                    page.replace("/demo/", "/sample/"), page.replace("Price", "Other"),
                    page.replace("<html>", '<html><a rel="next">Next</a>')):
            fetch.return_value = reply(bad)
            assert invoke()[0] == 6
        for bad in (page.replace("Free", ""), page.replace("Free", "<s>Free</s>"),
                    page.replace("20261224", "20261223"), page.replace("20261201", "20261301"),
                    page.replace("9am – 5am", ""), page.replace("/sample/", "/other/", 1),
                    page.replace("<article ", "<article hidden ", 1)):
            fetch.return_value = reply(bad)
            code, data = invoke()
            assert not code and data["meta"]["partial"] and data["results"] == [b]
            assert data["meta"]["skipped"] == ["Upcoming event 1"]
        for changed in (page.replace("20261224", "20261230"), page.replace("1 to", "2 to")):
            fetch.return_value = reply(changed)
            assert invoke()[1]["results"] == [b]
        new_year = (page.replace("20261206-20261227:7", "20261206-20270224:3")
                    .replace("27 December", "6 January").replace("Sunday until 27 Dec", "Wednesday until 24 Feb"))
        fetch.return_value = reply(new_year)
        assert invoke()[1]["results"][1]["date_label"] == "6 January"
        fetch.return_value = reply(new_year.replace("6 January", "6 March"))
        assert invoke()[1]["results"] == [a]
        fetch.return_value = reply(new_year)
        clock.now.return_value = datetime(2027, 1, 7)
        assert invoke()[0] == 6
        fetch.return_value = reply(page)
        clock.now.return_value = datetime(2026, 12, 28)
        assert invoke()[0] == 6
        for exc, expected in [(cli.nzfetch.FetchError("timeout"), 5), (cli.nzfetch.Blocked("403"), 4),
                              (cli.nzfetch.RateLimited("429", retry_after="45"), 4)]:
            fetch.side_effect = exc
            code, data = invoke()
            assert code == expected and data["error"].get("retry_after") == exc.retry_after
    with patch.object(cli, "ZoneInfo", side_effect=cli.ZoneInfoNotFoundError()):
        assert invoke()[0] == 3


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture: counts, dates, prices, partial cards and errors")
    code, data = invoke()
    if code in (4, 5):
        print("[SKIP] live", data["error"]["message"])
    elif code:
        print("[FAIL] live", data["error"]["message"])
        raise SystemExit(code)
    else:
        m = data["meta"]
        assert m["returned"] == len(data["results"]) == m["total"] - m["skipped_count"]
        assert all(r["title"] and r["url"].startswith(cli.URL) for r in data["results"])
        print("[PASS] live", m["returned"], "of", m["total"], "events")
