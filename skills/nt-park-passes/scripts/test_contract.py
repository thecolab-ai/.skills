#!/usr/bin/env python3
"""Offline checks with a shortened NT pass table."""
import io
import json
from contextlib import redirect_stdout
from datetime import datetime, timezone
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
HTML = (ROOT / "tests/fixtures/passes.html").read_text(encoding="utf-8")
NOW = datetime(2026, 12, 23, 10, 30, tzinfo=timezone.utc)


def invoke(code, *args, text=HTML, failure=None):
    out = io.StringIO()
    with patch.object(cli, "fetch_page", return_value=text, side_effect=failure), \
            patch.object(cli, "datetime", wraps=datetime) as clock, redirect_stdout(out):
        clock.now.return_value = NOW
        assert cli.main(["--json", *args]) == code, out.getvalue()
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"] == cli.URL
    assert data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return data


def check_fixture():
    data = invoke(0, "fees")
    assert data["meta"]["latest_data"] == "2026-04-16"
    assert data["meta"]["total"] == len(data["results"]) == 5
    assert data["results"][0]["prices_aud"]["Concession"] == "9"
    assert data["results"][-1]["prices_aud"]["Family (2 adults and 4 children)"] == "140"
    match = invoke(0, "parks", "--find", "DARWIN")
    assert match["meta"]["total"] == 2 and match["meta"]["paging_complete"]
    assert match["results"] == [{"park": "Example Gorge", "region": "Darwin region"}]
    assert "Example Reserve" in match["meta"]["conditions"][-1]


def check_answers():
    separate = HTML.replace("for Example Reserve.", "to enter Kakadu and Uluru-Kata Tjuta National Parks. "
                           "These parks require a separate pass.")
    for name in ("Kakadu National Park", "Uluṟu–Kata Tjuṯa", "Uluru"):
        data = invoke(0, "parks", "--find", name, text=separate)
        assert data["meta"]["separate_pass"] and data["meta"]["total"] == 2
        row, = data["results"]
        assert row["excluded"] and row["region"] is None and "separate pass" in row["condition"]
    with patch.object(cli, "fetch_page", return_value=separate.replace("$11", "11", 1)), \
            redirect_stdout(io.StringIO()) as out:
        assert cli.main(["parks", "--find", "Kakadu"]) == 0
    assert "Kakadu National Park | Separate pass required" in out.getvalue()
    assert "Skipped 1: 1-day pass" in out.getvalue()
    assert len(invoke(0, "parks", text=separate)["results"]) == 2
    invoke(2, "parks", "--find", "Kakadu")
    page = HTML.replace('<p class="mb-3 updated">', '<!--<p class="mb-3 updated">').replace(
        "16 April 2026</p>", "15 April 2026</p><table>retired</table>-->")
    page = page.replace("<html>", "<html><p>The visitor pass allows example visits.</p>"
                        "<p>You can only get your visitor pass online.</p>"
                        "<p>You must be logged in the parks booking system.</p>")
    meta = invoke(0, "fees", text=page)["meta"]
    assert meta["latest_data"] == "2026-04-16" and len(meta["conditions"]) == 7
    for bad in (HTML.replace("$11", "11", 1), HTML.replace("$6", ""), HTML.replace("</td>", "", 1)):
        data = invoke(0, "fees", text=bad)
        assert len(data["results"]) == 4 and data["meta"]["skipped"] == ["1-day pass"]
        assert data["meta"]["skipped_count"] == 1
    bad = HTML.replace("<td>Central Australia</td>", "")
    data = invoke(0, "parks", text=bad)
    assert data["meta"]["skipped"] == ["Test Creek"] and len(data["results"]) == 1
    invoke(6, "parks", "--find", "Test Creek", text=bad)
    invoke(6, "fees", text=HTML.replace("$", ""))


def check_missing_label():
    page = HTML.replace('<td headers="table99882r1c1">1-day pass</td>', '')
    data = invoke(0, "fees", text=page)
    assert data["meta"]["skipped"] == ["Pass type row 1"]
    assert [row["duration"] for row in data["results"]] == cli.DURATIONS[1:]


def check_partial_counts():
    page = HTML.replace("$11", "11", 1).replace("Central Australia", "")
    for mode, count in (("fees", 5), ("parks", 2)):
        meta = invoke(0, mode, text=page)["meta"]
        assert meta["returned"] == count - 1 and meta["total"] == count
        assert meta["skipped_count"] == 2


def check_visible_date():
    page = HTML.replace("16 April 2026", "<time>15 April 2026</time>")
    invoke(6, "fees", text=page)
    invoke(0, "fees", text=page.replace("15 April", "16 April"))


def errors():
    invoke(2, "parks", "--find", "unknown")
    invoke(2, "fees", "--find", "test")
    invoke(2, "parks", "--page", "2")
    assert "over a year" in invoke(0, "fees", text=HTML.replace("2026", "2024"))["meta"]["notice"]
    for broken in ("", HTML[:-40], HTML.replace("</html>", '<a rel="nofollow NEXT" href="?page=2">More</a></html>'),
                   HTML + HTML,
                   HTML.replace("2026", "2027"), HTML.replace("16 April", "17 April"),
                   HTML.replace("5 to 17", "5 to 16"),
                   HTML.replace("NT residents", "Residents"), HTML.replace("Test Creek", "Example Gorge"),
                   HTML.replace("</tr>", "", 2), HTML + '<a rel="next">Next</a>'):
        invoke(6, "fees", text=broken)
    invoke(4, "parks", failure=cli.nzfetch.Blocked("blocked"))
    invoke(5, "fees", failure=cli.nzfetch.FetchError("timeout"))
    limited = invoke(4, "parks", failure=cli.nzfetch.RateLimited("HTTP 429", retry_after="60"))
    assert limited["error"]["retry_after"] == "60"


def check_redirects():
    url = cli.URL
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(b"page", "text/html", url + "/")):
        assert cli.fetch_page(url) == "page"
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(b"page", "text/html", url.rsplit("/", 1)[0])):
        with TestCase().assertRaises(ValueError):
            cli.fetch_page(url)


if __name__ == "__main__":
    check_redirects()
    import cli
    assert cli.plain("Hawke’s Bāy–2026") == cli.plain("Hawkes Bay 2026")
    assert cli.plain(" \u200b’ ") == ""

    report = audit_skill(ROOT)
    check_fixture()
    check_answers()
    check_missing_label()
    check_partial_counts()
    check_visible_date()
    errors()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
