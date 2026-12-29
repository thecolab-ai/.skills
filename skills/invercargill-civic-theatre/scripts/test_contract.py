#!/usr/bin/env python3
"""Offline council calendar checks."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import SAMPLE, NOW, check_fixture
from contract_test import audit_skill


def invoke(*args, expected=0, page=SAMPLE, now=NOW, final=cli.URL):
    output = io.StringIO()
    reply = (page.encode(), "text/html", final) if isinstance(page, str) else page
    with redirect_stdout(output), patch.object(cli.nzfetch, "fetch_bytes", side_effect=[reply]), \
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
    check_fixture()
    data = invoke("--category", "musical", "--find", "SAMPLE", "--date", "2027-03-30")
    assert data["meta"]["returned"] == 1 and data["meta"]["total"] == 2 and data["meta"]["paging_complete"]
    assert data["results"][0]["categories"] == ["Comedy", "Musical"]
    assert invoke("--category", "music")["results"][0]["show"] == "Another Test"
    titled = SAMPLE.replace("Another Test", "Māori Garden Maintenance")
    assert invoke("--find", "Maori", page=titled)["results"][0]["show"] == "Māori Garden Maintenance"
    invoke(expected=6, page=SAMPLE.replace("<ul>", "<p>Under maintenance</p><ul>"))
    for args in (("--date", "2027-05-01"), ("--date", "2027-02-31"), ("--category", "bad"), ("--find", " ")):
        invoke(*args, expected=2)
    assert "All dates have passed" in invoke(now=datetime(2028, 1, 1))["meta"]["warning"]
    invoke(expected=6, page="")
    for old, new in (("</html>", ""), ("item=", "id="), ('class="category"', 'class="type"'),
                     ("<li>", "<article>"), ("heading", "title"), ('value="20"', 'value="2"'),
                     ("hide button", "button"), ('class="total-pages"', 'value="2" class="total-pages"'),
                     ("at the Civic", "elsewhere")):
        invoke(expected=6, page=SAMPLE.replace(old, new))
    for old, new, bad in (("Tue", "Wed", 0), ("+12:", "+13:", 1), ("T05:", "T06:", 0),
                          ("7:30 pm", "4:00 am", 0), ("item=id:test1", "unknown", 0),
                          ("Comedy", "Com�dy", 0), ("Music </div>", " </div>", 1)):
        page = SAMPLE.replace(old, new)
        titles = ["Test & Sample", "Another Test"]
        data = invoke(page=page)
        assert [r["show"] for r in data["results"]] == [titles[1-bad]]
        assert "Skipped 1" in data["meta"]["warning"] and titles[bad] in data["meta"]["warning"]
        assert titles[bad] in invoke("--find", titles[bad], expected=6, page=page)["error"]["message"]
    full = SAMPLE.split("<ul>")[1].split("</ul>")[0]
    invoke(expected=6, page=SAMPLE.replace(full, full * 10))
    refused = cli.nzfetch.FetchError("405")
    refused.status = 405
    invoke(expected=4, page=refused)
    invoke(expected=4, page=cli.nzfetch.Blocked("403"))
    invoke(expected=5, page=cli.nzfetch.FetchError("timeout"))
    data = invoke(expected=4, page=cli.nzfetch.RateLimited("429", retry_after="60"))
    assert data["error"]["retry_after"] == "60"


def check_answers():
    summary = "An evening of Māui’s music — live &amp; local."
    page = SAMPLE.replace("</a></li>", f"<p>{summary}</p></a></li>", 1).replace(" - ", " – ")
    page = page.replace("<h1>", "<h3>Online services temporarily unavailable</h3><h1>")
    data = invoke("--keyword", "Maui's music-live", "--category", "Comedy", page=page)
    row, = data["results"]
    assert row["summary"] == "An evening of Māui’s music — live & local."
    assert row["listed_end_time"] == "19:30" and "All dates have passed" in data["meta"]["warning"]
    assert invoke("--keyword", "another", page=page)["results"][0]["summary"] is None
    invoke("--find", "Maui", page=page, expected=2)
    invoke("--keyword", " ’ ", expected=2)
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(page.encode(), "text/html", cli.URL)), \
            redirect_stdout(io.StringIO()) as out:
        assert cli.main(["--keyword", "local"]) == 0
    assert row["summary"] in out.getvalue()


def check_empty():
    blank = (Path(__file__).parents[1] / "tests/fixtures/empty.html").read_text()
    for flags in (["--json"], []):
        args = flags
        out = io.StringIO()
        with (patch.object(cli.nzfetch, "fetch_bytes", return_value=(blank.encode(), "text/html", cli.URL)),
              redirect_stdout(out)):
            assert cli.main(args) == 0, out.getvalue()
        text = out.getvalue()
        if flags:
            data = json.loads(text)
            assert data["results"] == [] and data["meta"]["source_url"]
        assert "No events listed" in text
    assert invoke(page=blank, final=cli.URL + "/")["results"] == []
    invoke(page="<!--" + blank + "-->", expected=6)
    invoke(page=blank, final=cli.URL + "?startDate=2030-01-01", expected=6)
    invoke(page=blank, final="https://www.icc.govt.nz/events", expected=6)
    for bad in (blank.replace('class=""', 'class="hide"'), blank.replace(' class=""', ''),
                blank.replace("at the Civic", "in town"), "<title>Service unavailable</title>" + blank,
                "<p>Calendar is temporarily unavailable</p>" + blank,
                blank.replace("</html>", '<li><a href="?item=id:other">Other</a></li></html>'),
                blank.replace('</html>', '<p>Calendar unavailable</p></html>'),
                blank.replace('</html>', '<a class="load-more-anchor button">Load More</a></html>'),
                blank.replace("</ul>", "Unavailable</ul>"), SAMPLE.replace("<li>", "<section>"),
                blank.replace("</ul>", "<a rel='next'></a></ul>"), blank.replace("no-events-message", "other")):
        invoke(page=bad, expected=6)


def check_calendar_variants():
    page = SAMPLE.replace("</a></li>", '<p class="summary">Māui on tour.</p></a></li>', 1)
    assert invoke("--keyword", "Maui", page=page)["results"][0]["summary"] == "Māui on tour."
    for extra in ('<a href="?page=2">2</a>', '<p>Unable to load events</p>'):
        invoke(expected=6, page=SAMPLE.replace('<div id="results-wrapper">', extra + '<div id="results-wrapper">'))
    invoke(expected=6, page=SAMPLE.replace("<ul>", "<ul><li>Calendar unavailable</li>"))
    invoke("--find", "Never listed", expected=2)
    invoke("--keyword", "Never listed", expected=2)


if __name__ == "__main__":
    check_calendar_variants()
    check_answers()
    check_empty()
    assert cli.plain("Hawke's Bay 2026-27") == cli.plain("Hāwke’s Bay 2026–27") == "hawkes bay 2026 27"
    assert cli.plain(" ’ ") == ""
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        checks()
        report["checks"].append("local time, UTC links, filters, expiry, pagination and network errors")
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
