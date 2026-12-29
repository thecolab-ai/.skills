#!/usr/bin/env python3
"""Offline source fixtures and one bounded live request."""
from contextlib import redirect_stdout
from datetime import datetime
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
    page = (FIXTURES / "show.html").read_text()
    with patch.object(cli, "fetch", return_value=page) as fetch, patch.object(
            cli, "datetime", wraps=datetime) as clock:
        clock.now.return_value = datetime(2026, 12, 1)
        assert invoke("--page", "0")[0] == 2 and not fetch.called
        assert invoke()[0] == 6
        args = ("--page", "2")
        code, data = invoke(*args)
        assert not code and data["meta"]["total_pages"] == 2 and not data["meta"]["paging_complete"]
        row, = data["results"]
        assert row["title"] == "Example & Co" and row["venue"] is None
        assert row["performances"] == ["2026-12-29T11:00+11:00", "2027-06-24T19:30+10:00"]
        assert cli.page_count("<html></html>", 1, 12) == 1
        fetch.return_value = page.replace("<html>", '<html><a href="/shows/promo">Promo</a>')
        assert invoke(*args)[1]["results"] == [row]
        card = page[page.index("<article"):page.index("</article>") + len("</article>")]
        bad_card = card.replace("example", "other").replace("Example", "Other").replace("09:30:00Z", "19:30:00Z")
        fetch.return_value = page.replace(card, card + bad_card)
        code, partial = invoke(*args)
        assert not code and partial["results"] == [row]
        meta = partial["meta"]
        assert meta["partial"] and meta["skipped_count"] == 1 and "Other & Co" in meta["warning"]
        assert meta["total_pages"] == 2 and meta["next_page"] is None
        long_nav = page.replace("</ul>", '<li class="pager__item--ellipsis">…</li>'
                                '<a href="?page=12" rel="last">Last</a></ul>')
        assert cli.page_count(long_nav, 2, 12) == 13
        tail = page.replace("<ul", '<span class="ellipsis">…</span><ul').replace(
            "page=1", "page=12").replace("page=0", "page=11").replace("Go to page 1", "Go to page 12")
        assert cli.page_count(tail, 13, 1) == 13
        for bad in ("", page[:-10], page.replace("2 performances", "3 performances"),
                    page.replace("page=0", "page=1"), page.replace("19:30", "19:31"),
                    page.replace("Current page", "Go to page 2"), page.replace("about=", "data=")):
            fetch.return_value = bad
            assert invoke(*args)[0] == 6
        clock.now.return_value = datetime(2027, 6, 25)
        fetch.return_value = page
        assert invoke(*args)[0] == 0
    for exc, expected in [(cli.nzfetch.Blocked("403"), 4), (cli.nzfetch.FetchError("down"), 5),
                          (cli.nzfetch.RateLimited("429", retry_after="30"), 4)]:
        with patch.object(cli, "fetch", side_effect=exc):
            code, data = invoke()
            assert code == expected and data["error"].get("retry_after") == exc.retry_after


def main():
    check_fixture()
    print("[PASS] fixture: source rows, filters and failures")
    code, data = invoke()
    if code in (4, 5):
        print(f"[SKIP] live: {data['error']['message']}")
        return 0
    if code:
        print(f"[FAIL] live: {data['error']['message']}")
        return code
    assert data["meta"]["returned"] == len(data["results"])
    print(f"[PASS] live: {len(data['results'])} records")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
