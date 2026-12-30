#!/usr/bin/env python3
"""Check all date layouts, card isolation and availability errors offline."""
from contextlib import redirect_stdout
from datetime import datetime
import io
from pathlib import Path
from unittest.mock import patch
from urllib.parse import urlsplit

import cli
from contract_test import run_contract_test

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "tests/fixtures/calendar.html").read_text()


def check(*args, page=PAGE, failure=None, code=0, year=2027):
    with patch.object(cli.nztime, "now", return_value=datetime(year, 1, 1)), \
            patch.object(cli, "read_source", return_value=page, side_effect=failure):
        doc = cli.lookup(list(args))
    assert doc.get("error", {}).get("code", 0) == code, doc
    assert doc["meta"]["source_url"] == cli.URL and doc["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert not doc["results"]
    return doc


def fixtures():
    m = check()["meta"]
    assert m["returned"] == m["total"] == 3 and not m["partial"] and m["paging_complete"]
    assert m["latest_data"] == "2028-03-02"
    pair = check("--date", "2028-03-01", "--search", "taone")["results"]
    assert len(pair) == 2 and urlsplit(pair[1]["url"]).hostname == "www.freshwaterswimfest.com"
    first, = check("--date", "2028-02-29")["results"]
    assert first["name"] == "2028 Sample & Test" and first["start_date"] == "2028-02-28"
    assert first["end_date"] == "2028-03-01" and first["venue"] == "Example Pool, Tāone"
    single, = check("--search", "other")["results"]
    assert single["start_date"] == single["end_date"] == "2027-03-07"


def tests():
    fixtures()
    import re
    blank = re.sub(r'(<div [^>]*role="list">).*?</div></section>', r'\1</div></section>', PAGE, flags=re.S)
    assert check(page=blank)["results"] == []
    check(page=blank.replace("</main>", "<a rel='next'>Next</a></main>"), code=6)
    check(page=blank.replace("</main>", "Unable to load</main>"), code=6)
    with patch.object(cli, "read_source", return_value=blank), redirect_stdout(io.StringIO()) as out:
        assert cli.main([]) == 0 and "No meets listed" in out.getvalue()
    mixed = re.sub(r'(<div [^>]*role="list">).*?</div></section>', r'\1</div></section>', PAGE, count=1, flags=re.S)
    partial = check(page=mixed)
    assert partial["results"] == check()["results"][-1:]
    assert partial["meta"]["partial"] and "section 1" in partial["meta"]["note"]
    check("--search", "Tāone", page=mixed, code=6)
    assert check("--search", "Tāone")["results"] == check("--search", "Taone")["results"]
    check(page=mixed.replace('role="list">', 'role="list">Unavailable', 1), code=6)
    stale = check(year=2029)["meta"]
    assert stale["partial"] and stale["past_only"]
    for args in (("--search", "nowhere"), ("--date", "2027-02-29"), ("--date", "2028-03-03"), ("--search", "\u0304")):
        check(*args, code=2)
    for old, new in (("28 FEB", "31 FEB"), ("28 FEB", "9 APR"), ("2028 Sample", "2027 Sample"),
                     ("28 FEB", "<del>28 FEB</del>"), ("2028 Sample", "\ufffd"), ("<h3>28", "<h4>28"),
                     ("sample-2028", "bad?url"), ("Example Pool, Tāone", "")):
        bad = PAGE.replace(old, new, 1)
        doc = check(page=bad)
        assert doc["meta"]["partial"] and doc["meta"]["skipped"] == ["Calendar item 1"]
        assert doc["results"] == check()["results"][1:]
        check("--search", "nowhere", page=bad, code=6)
    repeated = check(page=PAGE.replace("sample-2028", "other-2027"))
    assert repeated["meta"]["skipped_count"] == 2 and len(repeated["results"]) == 1
    for bad in (PAGE[:-10], PAGE.replace("<main>", '<main><a rel="next">Next</a>'),
                PAGE.replace("h3", "h4"), PAGE.replace("events-calendar", "events")):
        check(page=bad, code=6)
    check(failure=cli.nzfetch.Blocked("403"), code=4)
    check(failure=cli.nzfetch.FetchError("timeout"), code=5)
    limited = check(failure=cli.nzfetch.RateLimited("429", retry_after="20"), code=4)
    assert limited["error"]["retry_after"] == "20"


assert cli.plain("Hawke's Bay 2026-27") == cli.plain("Hawke’s Bay 2026–27")
assert cli.plain("Turkiye") == cli.plain("Türkiye")
assert not cli.plain(" ’ ")


def check_redirects():
    body = PAGE.encode()

    def read(destination, payload=body):
        def reply(url, **kwargs):
            return payload, "text/html", destination(url)

        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=reply):
            data = cli.lookup([])
        return data.get("error", {}).get("code", 0)

    assert read(lambda url: url + "/") == 0
    assert read(lambda url: url + "/maintenance") == 6
    assert read(lambda url: url, b"") == 6


if __name__ == "__main__":
    check_redirects()
    tests()
    raise SystemExit(run_contract_test(ROOT))
