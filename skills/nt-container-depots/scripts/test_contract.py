#!/usr/bin/env python3
"""Offline section, mobile schedule and transport checks."""
from contextlib import redirect_stderr, redirect_stdout
import io
import json
from unittest.mock import patch

import cli
from contract_test import run_contract_test
from smoke_test import PAGE, SECTIONS, SKILL, fixture


def invoke(*args, page=PAGE, failure=None, code=0, final=cli.SOURCE):
    reply = (page.encode(), "text/html", final)
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=reply, side_effect=failure), redirect_stdout(io.StringIO()) as out:
        assert cli.main([*args, "--json"]) == code
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"] == cli.SOURCE and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return data


@patch.object(cli, "SECTIONS", SECTIONS)
def checks():
    fixture()
    data = invoke("--find", "OUTER")
    assert data["meta"]["matched_listings"] == 3 and data["meta"]["total_listings"] == 6
    assert data["meta"]["paging_complete"] and "Historical" in data["meta"]["note"]
    assert invoke("--find", "shop")["results"][0]["published_schedule"] == "Every second Saturday"
    invoke("--find", "missing", code=2)
    invoke("--find", " ", code=2)
    invoke("--page", "2", code=2)
    invoke(page=PAGE.replace("</body>", '<a href="?page=2" rel="next">Next</a></body>'), code=6)
    invoke(final=cli.SOURCE + "/closed", code=6)
    notice = "Note that collection depots are not required to accept example containers."
    variants = PAGE.replace("<body>", f"<body><p>{notice}</p>").replace(
        "Example North", "Drop’N’Go North").replace("Example South", "Drop N Go South")
    for query in ("Drop 'n' Go", "Drop’N’Go", "Drōp–N-Go"):
        data = invoke("--find", query, page=variants)
        assert len(data["results"]) == 2 and data["meta"]["acceptance_note"] == notice
    hidden = PAGE.replace("<body>", f"<body><!-- <p>{notice}</p> -->")
    assert "acceptance_note" not in invoke(page=hidden)["meta"]
    bold = PAGE.replace("Coming soon", "<strong>Coming soon</strong>")
    assert invoke(page=bold)["results"] == invoke()["results"]
    missing = PAGE.replace("<p>Monday: 9am to 5pm<br />Saturday: Closed</p>", "")
    unstyled = missing.replace("<b>Sample Express</b>", "Sample Express")
    assert invoke(page=unstyled)["results"] == invoke(page=missing)["results"]
    council = missing.replace("Address: 8", "Example Regional Council<br />Address: 8")
    assert invoke(page=council)["results"][0]["name"] == "Sample Express / Example Regional Council"
    unnamed = PAGE.replace("<p><b>Sample Express</b></p>", "")
    partial = invoke(page=unnamed)
    assert partial["results"][0] == invoke()["results"][0]
    assert "8 Sample Park" in partial["meta"]["skipped"][0]
    for broken, label in [(PAGE.replace("10 Sample St", ""), "Example North"),
                          (PAGE.replace("<p>Monday: 9am to 5pm<br />Saturday: Closed</p>", ""), "Example North"),
                          (PAGE.replace("<br />Address: 9 Sample St", ""), "Example South"),
                          (PAGE.replace("<p>Address: 8 Sample Park</p>", ""), "Sample Express"),
                          (PAGE.replace("Opening hours", "Notice", 1), "Example Golf Club"),
                          (PAGE.replace("<li>1 May 2022</li><li>2 July 2022</li>", ""), "Example Golf Club")]:
        partial = invoke(page=broken)
        assert len(partial["results"]) == 5 and partial["meta"]["total_listings"] == 6
        assert partial["meta"]["skipped_count"] == 1 and label in partial["meta"]["skipped"][0]
        invoke("--find", label, page=broken, code=6)
    reply = (variants.replace("10 Sample St", "").encode(), "text/html", cli.SOURCE)
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=reply), redirect_stdout(io.StringIO()) as out, \
            redirect_stderr(io.StringIO()) as err:
        assert cli.main([]) == 0
    assert "Skipped 1" in err.getvalue() and "North" in err.getvalue()
    assert notice in out.getvalue() and "5 of 6" in out.getvalue()
    for page in ("", PAGE[:-20], PAGE.replace("no</strong>", "two</strong>"), PAGE.replace("2025", "2099"),
                 PAGE.replace("Opening hours", "Notice"), PAGE.replace("Sample depots", "New"),
                 PAGE.replace("travel conditions", "weather")):
        invoke(page=page, code=6)
    for section, text in [(cli.TIWI, "<p>Example - Lot 3<br />Last Tuesday</p>"),
                          (cli.GROOTE, "<p>Example - Lot 3</p><h5>Hours</h5><p>Last Tuesday</p>")]:
        row, = cli.listings(section, "<p>Island Regional Council</p>" + text)
        assert row["location"] == "Example - Lot 3" and row["published_schedule"] == "Last Tuesday"
        skipped = []
        bad = "<p>Other - Lot 1</p>" + ("<h5>Hours</h5>" if section == cli.GROOTE else "")
        assert list(cli.listings(section, "<p>Island Regional Council</p>" + bad + text, skipped)) == [row]
        assert len(skipped) == 1 and "Other" in skipped[0]
    table = "<table><tr><th>Community</th><th>Opening hours</th></tr>"
    table += "".join(f"<tr><td>Place {n}</td><td>Monthly</td></tr>" for n in range(6))
    table += "</table><p>East Arnhem Regional Council Mobile Collection Depot</p>"
    assert list(cli.listings(cli.ARNHEM, table))[-1]["location"] == "Place 5"
    skipped = []
    assert len(list(cli.listings(cli.ARNHEM, table.replace("<td>Monthly</td>", "", 1), skipped))) == 5
    assert len(skipped) == 1 and "Place 0" in skipped[0]
    invoke(failure=cli.nzfetch.Blocked("403"), code=4)
    invoke(failure=cli.nzfetch.FetchError("timeout"), code=5)
    limited = invoke(failure=cli.nzfetch.RateLimited("429", retry_after="15"), code=4)
    assert limited["error"]["retry_after"] == "15"


assert cli.plain("Hawke's Bay 2026-27") == cli.plain("Hawke’s Bay 2026–27")
assert cli.plain("Turkiye") == cli.plain("Türkiye")
assert not cli.plain(" ’ ")


if __name__ == "__main__":
    checks()
    invoke(code=6)
    raise SystemExit(run_contract_test(SKILL))
