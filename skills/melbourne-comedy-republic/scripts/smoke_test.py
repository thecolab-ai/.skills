#!/usr/bin/env python3
"""Exercise a trimmed calendar followed by a live listing."""
from contextlib import redirect_stdout
from datetime import date
import io
import json
import re
from pathlib import Path
from unittest.mock import patch

import cli

FILE = Path(__file__).resolve().parents[1] / "tests/fixtures/calendar.html"


def invoke(*args):
    out = io.StringIO()
    with redirect_stdout(out):
        code = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"] == cli.URL and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return code, data


@patch.object(cli, "today", return_value=date(2026, 12, 24))
def check_fixture(_today):
    page = FILE.read_text(encoding="utf-8")
    empty = re.sub(r"<article\b.*?</article>", "", page, flags=re.S)
    from contract_test import assert_empty_text
    for changed in (empty.replace('class="wo-day"', 'class="changed"'),
                    empty.replace('class="wo-rows"', 'class="changed"')):
        with patch.object(cli.nzfetch, "fetch_text", return_value=changed):
            assert invoke()[0] == 6
    with patch.object(cli.nzfetch, "fetch_text", return_value=empty):
        code, result = invoke()
        assert code == 0 and result["results"] == [] and result["meta"]["total"] == 0
        assert_empty_text(cli.main, [], "No sessions listed")
    for bad in ('<a aria-label="Next page" href="?page=2">&gt;</a></html>', "<p>Calendar unavailable</p></html>", "<div></html>"):
        with patch.object(cli.nzfetch, "fetch_text", return_value=empty.replace("</html>", bad)):
            assert invoke()[0] == 6
    with patch.object(cli.nzfetch, "fetch_text", return_value=page.replace("</html>", '<a aria-label="Next page" href="?page=2">&gt;</a></html>')):
        assert invoke()[0] == 6
    with patch.object(cli.nzfetch, "fetch_text", return_value=page):
        code, data = invoke()
        assert code == 0 and data["meta"]["total"] == 3 and not data["meta"]["partial"]
        first, second, third = data["results"]
        assert first["price"] == "$25 / Citizens $20" and first["time"] == "8:00pm"
        assert second["price"] is None and third["price"] == "$39"
        assert invoke("--date", "2027-01-02")[1]["results"] == [second, third]
        assert invoke("--search", "STAGE")[1]["results"] == [first, third]
        for args in (("--date", "2027-02-29"), ("--date", "2027-05-01"), ("--search", "missing"),
                     ("--search", " "), ("--oops",)):
            assert invoke(*args)[0] == 2
    for bad in ("", page[:-12], page.replace("2026-12-24", "2026-12-25"),
                page.replace("<body>", '<body><a rel="next">Next</a>')):
        with patch.object(cli.nzfetch, "fetch_text", return_value=bad):
            assert invoke()[0] == 6
    for old, new in (("slot=2000", "slot=1700"), ("$25", "<del>$25</del>"), ("$25", "TBC"),
                     ("8:00pm", "9:00pm"), (">Wednesday", ">Tuesday"),
                     ('class="wo-row__title"', 'class="changed"'), ('<p class="wo-row__price"', '<p hidden')):
        with patch.object(cli.nzfetch, "fetch_text", return_value=page.replace(old, new, 1)):
            code, data = invoke()
            assert not code and data["meta"]["partial"] and data["meta"]["skipped_count"] == 1
            assert data["results"] == [second, third]
            assert invoke("--search", "missing")[0] == 6
    duplicate = page.replace("comedyish", "main-stage").replace("1830", "2000").replace("6:30pm", "8:00pm")
    with patch.object(cli.nzfetch, "fetch_text", return_value=duplicate):
        code, data = invoke()
        assert not code and data["results"] == [first] and data["meta"]["skipped_count"] == 2
    for exc, expected in [(cli.nzfetch.Blocked("403"), 4), (cli.nzfetch.FetchError("503"), 5),
                          (cli.nzfetch.RateLimited("429", retry_after="30"), 4)]:
        with patch.object(cli.nzfetch, "fetch_text", side_effect=exc):
            code, data = invoke()
            assert code == expected and data["error"].get("retry_after") == exc.retry_after


def main():
    check_fixture()
    print("[PASS] fixture: price labels, date roll-over, unknowns, partial results and access errors")
    code, data = invoke()
    if code in (4, 5):
        print(f"[SKIP] live: {data['error']['message']}")
        return 0
    if code:
        print(f"[FAIL] live: {data['error']['message']}")
        return code
    m = data["meta"]
    assert m["returned"] + m["skipped_count"] == m["total"]
    print(f"[PASS] live: {m['returned']} sessions, {m['skipped_count']} skipped")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
