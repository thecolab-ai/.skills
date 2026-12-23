#!/usr/bin/env python3
"""Offline checks for the events calendar, venue filters and failures."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import run_contract_test

SKILL = Path(__file__).resolve().parents[1]
PAGE = (SKILL / "tests/fixtures/events.html").read_text(encoding="utf-8")


def invoke(pages, *args):
    out = io.StringIO()
    with patch.object(cli.nzfetch, "fetch_text", side_effect=pages), redirect_stdout(out):
        code = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"] == cli.SOURCE_URL
    assert data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return code, data


@patch.object(cli, "PAGE_SIZE", 1)
def check_fixture():
    second = (PAGE.replace("EX1", "EX2").replace(" is-current", "")
              .replace('link" href="https://npeventvenues.nz/Whats-On?page=2',
                       'link is-current" href="https://npeventvenues.nz/Whats-On?page=2')
              .replace('<time datetime="2099-01-14T12:00:00">14 January</time>', ""))
    pages = [PAGE, second[:second.index('<div class="c-list-block__tags"')] + second[second.index("<h2"):]]
    code, data = invoke(pages)
    assert code == 0 and data["meta"]["pages"] == 2 and data["meta"]["unknown_venues"] == 1
    a, b = data["results"]
    assert a["date"] == "2099-01-14" and a["last_listed_date"] == b["date"] == "2099-01-30"
    assert a["title"] == "Example & test" and a["tags"] == ["Stadium Taranaki", "Regular Event"]
    assert b["venue"] is None and b["last_listed_date"] is None and b["listing_url"].endswith("?page=2")
    assert invoke(pages, "--venue", "Stadium Taranaki")[1]["results"] == [a]
    assert invoke(pages, "--venue", "TSB Showplace")[0] == 2
    assert invoke([], "--venue", "stadium")[0] == 2
    for bad in ("", PAGE[:-10], PAGE.replace("2099-01-14", "2099-01-13"),
                PAGE.replace("item-title", "name"), PAGE.replace("?page=2", "?page=3"),
                PAGE.replace("Example &amp; test", ""), PAGE[:PAGE.index("<nav")] + "</html>"):
        assert invoke([bad])[0] == 6
    assert invoke([PAGE, PAGE])[0] == 6
    assert invoke([PAGE, second.replace("EX2", "EX1")])[0] == 6
    assert invoke([p.replace("2099", "2001") for p in pages])[0] == 6
    assert invoke([cli.nzfetch.Blocked("challenge")])[0] == 4
    code, data = invoke([PAGE, cli.nzfetch.RateLimited("HTTP 429", retry_after="30")])
    assert code == 4 and data["error"]["retry_after"] == "30"
    assert invoke([cli.nzfetch.FetchError("timeout")])[0] == 5


if __name__ == "__main__":
    check_fixture()
    raise SystemExit(run_contract_test(SKILL))
