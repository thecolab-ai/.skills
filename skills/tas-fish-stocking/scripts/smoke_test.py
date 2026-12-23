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
    page = (FIXTURES / "stocking.html").read_text()
    with patch.object(cli.nzfetch, "fetch_text", return_value=page) as fetch:
        assert invoke("--page", "0")[0] == 2 and not fetch.called
        assert invoke("--water", "Example")[0] == 2
        code, data = invoke()
        row, = data["results"]
        assert not code and data["meta"]["latest_data"] == "2019-02-01"
        assert data["meta"]["paging_complete"] and data["meta"]["total_records"] == 1
        assert row["fish_count"] == 800 and row["weight_g"] == "2.5" and row["stocked_from"] == "Hatchery & Farm"
        for bad in ("", page[:-10], page.replace("(g)", "(kg)"), page.replace("800", ""),
                    page.replace("02/2019", "13/2019"), page.replace("</table>", "</table>Page 1 of 5"),
                    page.replace("</main>", '<a href="?page=2">Next page</a></main>')):
            fetch.return_value = bad
            assert invoke()[0] == 6
        filtered = page.replace(" selected", "").replace('value="123"', 'value="123" selected')
        pager = '<div class="pagination"><a href="?page=1&amp;water=123">Previous page</a>Page 2 of 2</div>'
        last = filtered.replace("</main>", pager + "</main>")
        args = ("--water", "example lake", "--page", "2")
        fetch.side_effect = [page, last]
        code, data = invoke(*args)
        assert not code and data["meta"]["total_pages"] == 2 and not data["meta"]["paging_complete"]
        assert data["meta"]["source_url"].endswith("?page=2&water=123") and data["meta"]["next_page"] is None
        for bad in (page, filtered, last.replace("2 of 2", "2 of 3"), last.replace("water=123", "water=42"),
                    last.replace("Example Lake</a>", "Unexpected</a>")):
            fetch.side_effect = [page, bad]
            assert invoke(*args)[0] == 6
    for exc, expected in [(cli.nzfetch.Blocked("403"), 4), (cli.nzfetch.FetchError("down"), 5),
                          (cli.nzfetch.RateLimited("429", retry_after="30"), 4)]:
        with patch.object(cli.nzfetch, "fetch_text", side_effect=exc):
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
    assert data["meta"]["returned"] == len(data["results"]) > 0
    print(f"[PASS] live: {len(data['results'])} records")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
