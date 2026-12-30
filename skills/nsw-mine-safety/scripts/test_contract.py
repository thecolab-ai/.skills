#!/usr/bin/env python3
"""Replay trimmed NSW library pages offline."""
from contextlib import redirect_stderr, redirect_stdout
from datetime import date, datetime
import io
import json
from pathlib import Path
import re
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text())
PAGE = (ROOT / "tests/fixtures/alerts.html").read_text()
TODAY = date(2026, 12, 23)


def run(code, *args, pages=None):
    replies = iter(pages or [PAGE])

    def fetch(url, **options):
        reply = next(replies)
        if isinstance(reply, Exception):
            raise reply
        return reply.encode(), "text/html", url

    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=fetch):
        data = cli.lookup([*args, "--json"], TODAY)
    assert data.get("error", {}).get("code", 0) == code, data.get("error")
    assert data["meta"]["source_url"] and data["meta"]["retrieved_at"].endswith("Z")
    assert bool(data["results"]) == (code == 0)
    return data


def fixtures():
    data = run(0)
    assert not data["meta"]["partial"] and data["meta"]["source_url"] == SAMPLE["source_url"]
    assert [r["published"] for r in data["results"]] == SAMPLE["publication_dates"]
    assert "Worker's arm" in data["results"][0]["title"]
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(PAGE.encode(), "text/html", SAMPLE["source_url"])):
        assert cli.lookup(["--year", "2026"], date(2027, 1, 1))["results"] == data["results"]
    filtered = run(0, "--search", "sa26-06")
    assert filtered["meta"]["total"] == 2 and filtered["results"] == data["results"][1:]
    for query in ("SA2606", "SA 26–06", "sā2606 haul truck"):
        assert run(0, "--search", query)["results"] == filtered["results"]
    run(2, "--search", "SA26060")
    for printed, fragment in (("SA 26-06", "SA 26"), ("SA2606", "2606")):
        variant = PAGE.replace("SA26-06", printed)
        assert len(run(0, "--search", fragment, pages=[variant])["results"]) == 1
    assert filtered["results"][0]["pdf_size"] == "953.75 KB"
    assert run(0, pages=[PAGE.replace(", 953.75 KB", "")])["results"][1]["pdf_size"] is None
    damaged = PAGE.replace("27 October", "28 October")
    for answer in (run(0, pages=[damaged]), run(6, "--search", "SA2607", pages=[damaged])):
        assert answer["meta"]["skipped_count"] == 1
        assert "SA26-07" in answer["meta"]["skipped"][0]
    assert run(2, "--search", "absent")["meta"]["total"] == 2
    with patch.object(cli, "read_page", return_value=(damaged, SAMPLE["source_url"])), \
            patch.object(cli, "datetime", wraps=cli.datetime) as clock:
        clock.now.return_value = datetime.combine(TODAY, datetime.min.time())
        with redirect_stdout(io.StringIO()) as out:
            assert cli.main(["--year", "2026", "--search", "SA2606"]) == 0
        assert "953.75 KB" in out.getvalue()
        with redirect_stderr(io.StringIO()) as err:
            assert cli.main(["--year", "2026", "--search", "SA2607"]) == 6
        assert "Skipped 1" in err.getvalue() and "SA26-07" in err.getvalue()
    print("[PASS] fixture dates, status, titles and links")
    for args in (["--year", "2008"], ["--year", "2030"], ["--type", "other"],
                 ["--year", "26"], ["--search", "  "], ["--search", "absent"]):
        run(2, *args)
    run(6, pages=[PAGE.split("<p>Showing page")[0] + "<!-- No results found --></html>"])
    for before, after in (("27 October", "28 October"), ("nsw-list-item__content", "unknown"),
                          ("<h3 ", '<h3 style="text-decoration:line-through" '),
                          ("https://www.resources.nsw.gov.au", "https://example.org")):
        bad = run(0, pages=[PAGE.replace(before, after, 1)])
        assert bad["meta"]["skipped_count"] == 1 and bad["meta"]["partial"]
        assert bad["results"] == filtered["results"]
    no_title = re.sub(r'(href="[^"]+sa26-07[^"]+">)[^<]+(\(PDF, [^<]+</a>)', r'\1\2', PAGE)
    for label in ("(PDF, 242.25 KB)", " (PDF) ", "PDF"):
        damaged = no_title.replace("(PDF, 242.25 KB)", label)
        answer = run(0, pages=[damaged])
        assert answer["meta"]["partial"] and answer["meta"]["skipped_count"] == 1
        assert answer["results"] == filtered["results"]
        run(6, "--search", "SA26-07", pages=[damaged])
    missing = run(0, pages=[PAGE.replace("Current", "", 1).replace("Current", "", 1)])
    assert missing["meta"]["partial"] and missing["results"][0]["document_status"] is None
    assert missing["meta"]["skipped_count"] == 0
    for bad in (PAGE[:-10], PAGE.replace(">2026</option>", ">2025</option>"),
                PAGE.replace("1 of 1", "2 of 2"), PAGE.replace("1 of 1", "1 of 2")):
        run(6, pages=[bad])
    print("[PASS] fixture withdrawn documents, invalid filters, stale or short pages")
    raw, = re.findall(re.escape(cli.ITEM) + r"(.*?</span></div></div>)" + r"(?=\s*</html>)", PAGE.split(cli.ITEM, 1)[1], re.S)
    first = PAGE.split(cli.ITEM)[0].replace("1 of 1", "1 of 2")
    first += "".join(cli.ITEM + raw.replace(".pdf", f"-{i}.pdf") for i in range(10)) + "</html>"
    last = PAGE.replace("1 of 1", "2 of 2")
    answer = run(0, pages=[first, last])
    assert answer["meta"]["pages"] == 2 and len(answer["results"]) == 12
    assert answer["meta"]["paging_complete"]
    dup = run(0, pages=[first, last.replace(".pdf", "-1.pdf")])
    assert dup["meta"]["skipped_count"] == 2 and dup["meta"]["partial"]
    assert all("SA26-06" in name for name in dup["meta"]["skipped"])
    damaged = last.replace(".pdf", "-1.pdf").replace("17 September", "18 September")
    answer = run(0, pages=[first, damaged])
    assert answer["meta"]["skipped_count"] == 2
    assert not any(r["pdf_url"].endswith("collide-1.pdf") for r in answer["results"])
    run(6, pages=[first, (ROOT / "tests/fixtures/empty.html").read_text()])
    run(6, pages=[first, last.replace("</html>", '<a rel="next">Next</a></html>')])
    extra = '<ul class="nsw-pagination js-pager__items"><li><a href="?display_date_value=1&amp;page=2">3</a></li></ul>'
    run(6, pages=[first, last.replace("</html>", extra + "</html>")])
    run(6, pages=[first, first])
    run(6, pages=[first, last.replace("2 of 2", "2 of 3")])
    run(4, pages=[cli.nzfetch.Blocked("403")])
    run(5, pages=[first, cli.nzfetch.FetchError("timeout")])
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="60")
    assert run(4, pages=[limited])["error"]["retry_after"] == "60"
    print("[PASS] fixture second page, duplicate links and network errors")


def check_empty():
    empty = (ROOT / "tests/fixtures/empty.html").read_text()
    url = cli.ROOT + "/?page=0&display_date_value=1&document_type_target_id=29"
    reply = (empty.encode(), "text/html", url)
    for flags in (["--json"], []):
        args = ["--year", "2026"] + flags
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=reply), redirect_stdout(io.StringIO()) as out:
            status = cli.main(args)
        assert status == 0, out.getvalue()
        assert "none listed" in out.getvalue().lower(), out.getvalue()
        if flags:
            data = json.loads(out.getvalue())
            assert data["results"] == []
            assert data["meta"]["source_url"] and data["meta"]["retrieved_at"]
    for final in (cli.ROOT, url.replace("page=0", "page=1"), url.replace("=29", "=28"), url + "&page=0",
                  url.replace("regulator-library", "other"), url.replace("display_date_value=1&", "")):
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(empty.encode(), "text/html", final)):
            assert cli.lookup([], TODAY)["error"]["code"] == 6
    run(6, pages=[empty.replace("<select ", '<input value="filtered" name="keywords"><select ', 1)])
    run(6, pages=[empty.replace(
        '<div class="nsw-search-results">', '<p>Failed to load results</p><div class="nsw-search-results">')])
    for bad in (empty.replace("No results found.", "Unavailable"), empty.replace("</ul>", "<li>2</li></ul>"),
                empty.replace("<p>No results found.</p>", "<!-- <p>No results found.</p> -->"),
                empty.replace("</html>", cli.ITEM + "</html>"), empty.replace("</html>", "")):
        run(6, pages=[bad])
    run(6, pages=[empty.replace("No results", '<a rel="next">Next</a>No results')])


if __name__ == "__main__":
    check_empty()
    from cli import plain
    assert plain("Hawkes Bay 2026-27") == plain("Hawke’s Bāy 2026–27")
    assert plain("Turkiye") == plain("Türkiye") and not plain(" ’ ")
    result = audit_skill(ROOT)
    print(json.dumps(result))
    if not result["ok"]:
        raise SystemExit(1)
    fixtures()
