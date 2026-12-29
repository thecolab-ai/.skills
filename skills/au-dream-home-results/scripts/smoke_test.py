#!/usr/bin/env python3
"""Check prize home results and paging."""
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
    assert data["meta"]["source_url"] == cli.URL and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and data["results"] == []
    return code, data


def check_fixture():
    page = (FIXTURES / "cards.html").read_text()
    with patch.object(cli.nzfetch, "fetch_text", return_value=page):
        code, data = invoke()
        assert not code and data["meta"]["latest_data"] == "2000-09-02"
        assert data["results"][0]["winning_number"] is None
        assert invoke("--draw", "24")[1]["results"][0]["winning_number"] == "012345"
        assert invoke("--draw", "9")[0] == invoke("--draw", "x")[0] == 2
    first = page.replace("1-2 of 2", '1-2 of 4<a href="/winners/2">2</a>')
    last = page.replace("1-2 of 2", "3-4 of 4").replace("24", "23").replace("25", "22")
    with patch.object(cli.nzfetch, "fetch_text", side_effect=[first, last]):
        code, data = invoke("--draw", "23")
        assert not code and data["meta"]["total"] == 4 and len(data["meta"]["pages"]) == 2
        assert data["results"][0]["draw"] == 23
    for bad in ("", first, last.replace("4 of 4", "4 of 6"), last[:-10]):
        with patch.object(cli.nzfetch, "fetch_text", side_effect=[first, bad]):
            assert invoke()[0] == 6
    for bad in (page.replace("012345", ""), page.replace("2099", "2000"),
                page.replace("24", "25", 1), page.replace("Sept", "??")):
        with patch.object(cli.nzfetch, "fetch_text", return_value=bad):
            code, data = invoke()
            assert not code and data["meta"]["partial"] and data["meta"]["skipped_count"] == 1
            assert data["meta"]["returned"] == 1 and invoke("--draw", "99")[0] == 6
    more = page.replace("</html>", '<a aria-label="Next page" href="?page=2">&gt;</a></html>')
    with patch.object(cli.nzfetch, "fetch_text", return_value=more):
        assert more != page and invoke()[0] == 6
    # A browser ends the script at "</script >" and shows the link.
    shown = page.replace("</html>", "<script>1</script ><a rel='next' href='/more'>Next</a><script></script></html>")
    with patch.object(cli.nzfetch, "fetch_text", return_value=shown):
        assert invoke()[0] == 6
    for exc, expected in [(cli.nzfetch.Blocked("403"), 4), (cli.nzfetch.FetchError("down"), 5),
                          (cli.nzfetch.RateLimited("429", retry_after="30"), 4)]:
        with patch.object(cli.nzfetch, "fetch_text", side_effect=[first, exc]):
            code, data = invoke()
            assert code == expected and data["error"].get("retry_after") == exc.retry_after


def main():
    check_fixture()
    print("[PASS] fixture: filters, dates, partial and paged results, network errors")
    code, data = invoke()
    if code in (4, 5):
        print(f"[SKIP] live: {data['error']['message']}")
        return 0
    if code:
        print(f"[FAIL] live: {data['error']['message']}")
        return code
    m = data["meta"]
    assert m["total"] == len(data["results"]) + m["skipped_count"]
    assert all(r["draw_url"] and r["draw_date"] for r in data["results"])
    print(f"[PASS] live: {m['returned']} draws, {m['skipped_count']} skipped")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
