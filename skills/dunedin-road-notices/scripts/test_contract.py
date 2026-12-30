#!/usr/bin/env python3
"""Offline council road notice checks."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import INDEX, NOTICE, NOW, check_fixture
from contract_test import audit_skill


def invoke(*args, expected=0, pages=(INDEX, NOTICE), now=NOW, redirect=""):
    replies_iter = iter(pages)

    def fetch(url, **kwargs):
        reply = next(replies_iter)
        if isinstance(reply, Exception):
            raise reply
        return reply.encode(), "text/html", url + redirect

    output = io.StringIO()
    with redirect_stdout(output), patch.object(cli.nzfetch, "fetch_bytes", side_effect=fetch), \
            patch.object(cli, "datetime", wraps=datetime) as clock:
        clock.now.return_value = now
        code = cli.main([*args, "--json"])
    data = json.loads(output.getvalue())
    assert code == expected and "status" not in data, data
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"] == cli.URL
    if expected:
        assert data["error"]["code"] == code and not data["results"]
    return data


def checks():
    assert invoke("--find", "works Test Road")["results"][0]["title"] == "Example works"
    invoke(expected=6, pages=[INDEX.replace("</html>", '<a href="?page=2">Next</a></html>')])
    invoke(expected=6, pages=[INDEX.replace("</html>", '<link rel = "alternate NEXT" href="?start=10"></html>')])
    invoke(expected=0, pages=[INDEX.replace("</html>", '<link rel="next-door" href="?start=10"></html>')])
    invoke(redirect="/")
    invoke(expected=6, redirect="/archive")
    check_fixture()
    assert "90 days" in invoke("--find", "Tést", pages=[INDEX.replace("14 Dec", "14 Jan")])["meta"]["warning"]
    data = invoke("--find", "TEST", "--date", "2024-12-31", "--detail")
    assert data["meta"]["total"] == 2 and data["meta"]["returned"] == 1 and data["meta"]["paging_complete"]
    assert data["results"][0]["notice_updated_local"] == "2024-09-12T10:28"
    row, = invoke("--date", "2025-01-01", now=datetime(2025, 1, 3))["results"]
    assert row["location"] == "Second Street" and row["window_timing"] == "past"
    short = INDEX.replace(" - 3:00 pm", "")
    item, = invoke("--date", "2025-01-01", pages=[short])["results"]
    assert item["end_local"] is None and item["window_timing"] == "end unknown"
    later = invoke("--date", "2025-01-02", pages=[short], expected=2)
    assert "no end" in later["error"]["message"]
    assert item["url"] in later["error"]["message"] and "without --date" in later["error"]["message"]
    assert "no end" not in invoke("--find", "Test", pages=[short])["meta"]["warning"]
    assert item["url"] not in invoke("--date", "2024-12-31", pages=[short])["meta"]["warning"]
    street = INDEX.replace("Sample event", "Second Street - Construction")
    assert invoke("--find", "Sēcond St. – construction", pages=[street])["results"][0]["location"] == "Second Street"
    for args in (("--detail",), ("--date", "2024-02-31"), ("--date", "2025-01-02"),
                 ("--find", ""), ("--find", "missing")):
        invoke(*args, expected=2)
    for page in ("", INDEX[:-25], INDEX.replace("Where:", "Place:"), INDEX.replace("/example", "/sample"),
                 INDEX.replace(cli.CARD, "<div>", 1),
                 INDEX.replace("www.dunedin.govt.nz", "other.invalid"),
                 INDEX.replace("</html>", '<a rel="next">Next</a></html>')):
        invoke(expected=6, pages=[page])
    for page in (INDEX.replace("Where:", "Place:", 1), INDEX.replace("Sept 22", "Sept 31"),
                 INDEX.replace(cli.CARD, cli.CARD[:-1] + ' style="visibility:hidden">', 1),
                 INDEX.replace(cli.CARD, cli.CARD[:-1] + " hidden>", 1), INDEX.replace("Test Road", "Test �oad"),
                 INDEX.replace("Example works", "<del>Example works</del>"),
                 INDEX.replace("3:00 pm", "8:00 am")):
        m = invoke(pages=[page])["meta"]
        assert m["partial"] and m["skipped_count"] == m["returned"] == 1 and m["total"] == 2
        assert m["skipped"][0] in m["warning"]
        assert ("Sample event" if "8:00 am" in page else "Example works") in m["skipped"][0]
        invoke("--find", "missing", pages=[page], expected=6)
    for page in (NOTICE.replace("Test Road", "Other"), NOTICE.replace("7:00", "6:00"),
                 NOTICE.replace("Intermittent", "<del>Closed</del> Intermittent"),
                 NOTICE.replace("<strong>", "<img>"), NOTICE[:-50]):
        invoke("--find", "example", "--detail", expected=6, pages=[INDEX, page])
    amended = NOTICE.replace("Intermittent", "<!--<p>Closed</p>-->Intermittent")
    assert invoke("--find", "example", "--detail", pages=[INDEX, amended])["results"][0]["notice_lines"] == (
        data["results"][0]["notice_lines"])
    invoke(expected=4, pages=[cli.nzfetch.Blocked("403")])
    invoke("--find", "test", "--detail", expected=5, pages=[INDEX, cli.nzfetch.FetchError("timeout")])
    data = invoke(expected=4, pages=[cli.nzfetch.RateLimited("429", retry_after="60")])
    assert data["error"]["retry_after"] == "60"


if __name__ == "__main__":
    import cli
    page = INDEX.split(cli.CARD)[0] + "</div>" + INDEX.rsplit("</div>", 1)[1]
    invoke(expected=6, pages=[page])
    invoke(expected=6, pages=[page.replace("</div>\n<!", "Blocked</div>\n<!")])
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        checks()
        report["checks"].append("local time overlap, mismatched details, stale index and network failures")
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
