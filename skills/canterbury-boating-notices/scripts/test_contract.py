#!/usr/bin/env python3
"""Verify boating lists, notice dates and link associations."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "tests/fixtures/events.html").read_text(encoding="utf-8")


def run(*args, page=PAGE, topic="events", code=0, failure=None):
    output = io.StringIO()
    with redirect_stdout(output), patch.object(cli, "fetch_text", return_value=page, side_effect=failure):
        assert cli.main([topic, *args, "--json"]) == code
    data = json.loads(output.getvalue())
    assert data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    else:
        assert data["meta"]["source_url"] == cli.URLS[topic]
    return data


def checks():
    for pager in ("<a rel = 'next' href='?page=2'>Next</a>", "<nav class='pagination'>2</nav>",
                  f'<a href="{cli.URLS["events"]}?page=2">Next</a>',
                  '<a href="?start=10">Next</a>'):
        run(page=PAGE.replace("</html>", pager + "</html>"), code=6)
    import re
    blank = re.sub('<div class="row listpage-item">.*?(?=<h2)', "", PAGE, flags=re.S)
    run(page=blank, code=6)
    for page in (PAGE, blank):
        run(page=re.sub("<li>.*?</li>", "", page, flags=re.S), code=6)
    curly = PAGE.replace("Sample event", "Harbourmaster’s Approval")
    assert run("--find", "Harbourmaster's Approval", page=curly)["meta"]["matched"] >= 1
    for label in ("", " "):
        page = PAGE.replace("Thursday to Friday", label)
        partial = run(page=page)
        assert partial["results"][0]["date_label"] is None
        assert "Pūkaki" in str(run("--find", "Club", page=page)["warnings"])
    data = run()
    meta = data["meta"]
    assert meta["paging_complete"] and meta["total"] == meta["matched"] == 3
    assert "safety unknown" in meta["note"] and meta["latest_data"] == "2001-01-02"
    event, temporary, approval = data["results"]
    assert run("--find", "PUKAKI")["results"] == [event] and "unknown" in event["uncertainty"]
    assert temporary["links"] == [cli.ROOT + "document/download?uri=123"]
    assert approval["links"] == [cli.ROOT + "document/download?uri=456"] and approval["date_label"] is None
    hazards = (ROOT / "tests/fixtures/hazards.html").read_text(encoding="utf-8")
    undated = hazards.replace('<p class="listpage-item__subtitle">1 January 2020</p>', "")
    assert run(topic="hazards", page=undated)["results"][0]["date_label"] is None
    river, lake = run(topic="hazards", page=hazards)["results"]
    assert river["links"] == [cli.ROOT + "assets/map.jpg", cli.ROOT + "assets/inline.jpg"] and not lake["links"]
    assert lake["date_label"] == "1 May 2018" and lake["text"] == "Example."
    for bad in (hazards.replace('src="/assets/inline.jpg"', ''), hazards.replace("Sample location.", "�")):
        partial = run(topic="hazards", page=bad)
        assert partial["results"] == [lake] and partial["meta"]["skipped"] == ["Test river"]
        assert partial["meta"]["skipped_count"] == 1 and not partial["meta"]["paging_complete"]
        assert partial["meta"]["total"] == 2 and "Test river" in partial["warnings"][0]
        run("--find", "river", topic="hazards", page=bad, code=6)
    run(topic="hazards", page=hazards.replace("subtitle", "old"), code=6)
    for args in (["--find", "missing"], ["--find", " "], ["--page", "2"]):
        run(*args, code=2)
    run(topic="marine", code=2)
    for bad, label in ((PAGE.replace("Club approval <span>(PDF)</span>", ""), "directions #1"),
                       (PAGE.replace("document/download?uri=456", "//example.org/wrong.pdf"), "Club approval")):
        data = run(page=bad)
        assert data["results"] == [event, temporary] and data["meta"]["skipped_count"] == 1
        assert label in data["warnings"][0]
    broken = PAGE.replace("/assets/example.pdf", "//example.org/wrong.pdf")
    assert run(page=broken)["results"] == [temporary, approval]
    assert "Pūkaki River" in run("--find", "Club", page=broken)["warnings"][0]
    for page in ("", PAGE[:-10], PAGE.replace("Upcoming", "Other"),
                 PAGE.replace("</li>", "", 1), PAGE.replace("<h3>", ""), PAGE.replace("2001-01", "2001-13"),
                 PAGE + '<a rel="next">', PAGE + PAGE):
        run(page=page, code=6)
    run(failure=cli.nzfetch.Blocked("403"), code=4)
    run(failure=cli.nzfetch.FetchError("timeout"), code=5)
    limited = cli.nzfetch.RateLimited("429", retry_after="15")
    assert run(failure=limited, code=4)["error"]["retry_after"] == "15"


def filename_checks():
    page = PAGE.replace("/document/download?uri=123", "/assets/Upper-Pukaki_River-v2.pdf")
    data = run("--find", "Pūkaki River", page=page)
    event, document = data["results"]
    assert "matched_filename" not in event and event["links"] == [cli.ROOT + "assets/example.pdf"]
    assert document["matched_filename"] == "Upper-Pukaki_River-v2.pdf"
    assert document["title"] == "Other event (PDF)" and data["meta"]["matched"] == 2
    assert run("--find", "Upper-Pukaki_River-v2.pdf", page=page)["results"] == [document]
    nested = page.replace("Upper-Pukaki_River", "Archive%2FUpper-Pukaki_River")
    run("--find", "Archive", page=nested, code=2)
    run("--find", "assets", page=page, code=2)
    run("--find", "456", page=page, code=2)
    output = io.StringIO()
    with redirect_stdout(output), patch.object(cli, "fetch_text", return_value=page):
        assert cli.main(["events", "--find", "Pukaki"]) == 0
    assert "Matched PDF filename Upper-Pukaki_River-v2.pdf" in output.getvalue()
    empty = PAGE.replace('7qam start. <a href="/assets/example.pdf">Example</a>', "")
    with redirect_stdout(io.StringIO()) as output, patch.object(cli, "fetch_text", return_value=empty):
        assert cli.main(["events", "--find", "Pukaki"]) == 0
    assert "Thursday to Friday" in output.getvalue() and "notice text unknown" in output.getvalue()


def check_redirects():
    url = cli.URLS["events"]
    args = ["events"]
    body = PAGE.encode()
    with patch.object(cli.nzfetch, "fetch_bytes") as fetch:
        fetch.return_value = body, "text/html", url + "/"
        assert "error" not in cli.lookup(args)
        for final in (url.rsplit("/", 1)[0], url + "?page=2"):
            fetch.return_value = body, "text/html", final
            assert cli.lookup(args)["error"]["code"] == 6


if __name__ == "__main__":
    filename_checks()
    check_redirects()
    assert cli.plain("Hawke’s  Bay – Türkiye") == cli.plain("Hawkes Bay-Turkiye") == "hawkes bay turkiye"
    checks()
    report = audit_skill(ROOT)
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
