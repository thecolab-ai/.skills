#!/usr/bin/env python3
"""Offline checks for partner links, labels, dates, partial rows and errors."""
from contextlib import redirect_stdout
from datetime import datetime
from io import StringIO
import re
from unittest.mock import patch

import cli
from smoke_test import PAGE, ROOT, check, fixture
from contract_test import run_contract_test


def tests():
    check()
    central = fixture("--region", "Central Canberra region")["results"]
    assert central == fixture("--region", "central-south")["results"] + fixture("--region", "central-north")["results"]
    assert len(fixture("--region", "Central Canberra", "--name", "Galileo")["results"]) == 2
    for label in ("CENTRĀL–NORTH", "Central Canberra North"):
        assert fixture("--region", label)["results"] == central[3:]
    heading = "Woden, Weston Creek and Molonglo region"
    assert fixture("--region", heading)["results"] == fixture("--region", "woden")["results"]
    bad = PAGE.replace("Bright Buds Symonston", "")
    miss = fixture("--region", "Central Canberra", "--name", "absent", page=bad)
    assert miss["error"]["code"] == 6 and miss["meta"]["skipped"][0]["name"] == "central-south entry 1"
    assert fixture("--region", "CENTRAL–NORTH", "--name", "absent", page=bad)["error"]["code"] == 2
    empty = re.sub(r"(<h3>North</h3>\s*<ul>).*?</ul>", r"\1</ul>", PAGE, flags=re.S)
    north = fixture("--region", "central-north", page=empty)
    assert north["results"] == [] and "No providers listed" in north["meta"]["notice"]
    assert fixture("--region", "Central Canberra", page=empty)["results"] == central[:3]
    assert fixture("--region", "Central Canberra", "--name", "absent", page=empty)["error"]["code"] == 2
    for style in ("display: none", "visibility:hidden!important"):
        hidden = re.sub(r"<li>(?=<a [^>]+>Bright Buds)", f'<li style="{style}">', PAGE)
        miss = fixture("--region", "Central Canberra", "--name", "Bright Buds", page=hidden)
        assert not miss["results"] and miss["error"]["code"] == 6
        assert miss["meta"]["skipped"][0]["group"] == "central-south"
        assert fixture(page=PAGE.replace("<ul>", f'<ul style="{style}">', 1))["error"]["code"] == 6
    empty = re.sub(r"<li>.*?</li>", "", PAGE, flags=re.S)
    data = fixture(page=empty)
    assert data["results"] == [] and set(data["meta"]["empty_regions"]) == set(cli.REGIONS)
    with patch.object(cli, "fetch_text", return_value=empty), redirect_stdout(StringIO()) as out:
        assert cli.main([]) == 0
    assert "No providers listed" in out.getvalue() and cli.URL in out.getvalue()
    for bad in (empty.replace("</main>", "Unable to load</main>"),
                empty.replace("<main>", "<!--<main>").replace("</main>", "</main>-->"),
                empty.replace("</main>", "<a rel='next'>Next</a></main>")):
        assert fixture(page=bad)["error"]["code"] == 6
    assert fixture(page=empty.replace("<ul>", "<ul>Blocked", 1))["error"]["code"] == 6
    for args in (["--name", ""], ["--region", "unknown"], ["--name", "none"],
                 ["--name", "galileo", "--region", "belconnen"]):
        assert fixture(*args)["error"]["code"] == 2
    for page in ("", PAGE[:-10], PAGE.replace("</html>", '<a rel="next"></a></html>'),
                 PAGE.replace("11 December", "10 December"), PAGE.replace("+11:00", "+10:00"),
                 PAGE.replace("South</h3>", "East</h3>"), PAGE.replace("<ul>", "", 1),
                 PAGE.replace("<h3>", '<h3 style="text-decoration:line-through">', 1)):
        assert fixture(page=page)["error"]["code"] == 6
    assert "over a year" in fixture(now=datetime(2028, 1, 25))["meta"]["notice"]
    assert fixture(now=datetime(2026, 12, 11, 6))["error"]["code"] == 6
    for old, new in (("https://", "javascript:"), ("Anglicare at Southern Cross ECS", ""),
                     ("href", "link"), ("<li>", "<li hidden>"), ("Anglicare", "<del>Anglicare</del>")):
        bad = fixture(page=PAGE.replace(old, new, 1))
        assert bad["meta"]["partial"] and bad["meta"]["skipped_count"] == 1
        assert bad["meta"]["skipped"][0]["position"] == 1 and len(bad["results"]) == 13
    plain = fixture(page=PAGE.replace("<li>", '<li class="provider">'))
    tracked = fixture(page=PAGE.replace('school">', 'school?utm_source=directory">', 1))
    assert tracked["results"] == plain["results"] and len(plain["results"]) == 14
    for exc, code in [(cli.nzfetch.RateLimited("HTTP 429", retry_after="20"), 4),
                      (cli.nzfetch.Blocked("403"), 4), (cli.nzfetch.FetchError("timeout"), 5)]:
        with patch.object(cli, "fetch_text", side_effect=exc):
            data = cli.lookup(["--json"])
        assert data["error"]["code"] == code and data["results"] == []
        if exc.retry_after:
            assert data["error"]["retry_after"] == "20"


def check_empty():
    assert fixture("--name", "missing", page=PAGE.replace("<li>", "<li hidden>", 1))["error"]["code"] == 6
    unrelated = PAGE.replace("<li>", "<li hidden>", 1)
    assert fixture("--region", "woden", "--name", "missing", page=unrelated)["error"]["code"] == 2
    mixed = re.sub(r"(<ul>).*?(</ul>)", r"\1\2", PAGE, count=1, flags=re.S)
    data = fixture(page=mixed)
    assert len(data["results"]) == 12 and data["meta"]["partial"]
    assert "belconnen" in data["meta"]["notice"]
    assert fixture("--region", "belconnen", page=mixed)["meta"]["returned"] == 0
    with patch.object(cli, "fetch_text", return_value=mixed), redirect_stdout(StringIO()) as out:
        assert cli.main(["--region", "belconnen"]) == 0
    assert "belconnen" in out.getvalue() and "No providers listed" in out.getvalue()
    assert fixture("--region", "woden", page=mixed)["results"] == fixture("--region", "woden")["results"]
    assert fixture("--name", "absent", page=mixed)["error"]["code"] == 2


def check_redirects():
    url = cli.URL
    canonical = url + "/"
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(b"page", "text/html", canonical)) as response:
        assert cli.fetch_text(url) == "page"
        response.return_value = (b"page", "text/html", url.removesuffix("/") + "/maintenance")
        try:
            cli.fetch_text(url)
        except ValueError:
            pass
        else:
            raise AssertionError("Accepted a different page")


if __name__ == "__main__":
    check_redirects()
    check_empty()
    assert cli.plain("Hawke's Bay 2026-27") == cli.plain("Hāwke’s Bay 2026–27") == "hawkes bay 2026 27"
    assert cli.plain(" ’ ") == ""
    tests()
    print("[PASS] ACT regions, provider links, partial directory, dates and transport errors")
    raise SystemExit(run_contract_test(ROOT))
