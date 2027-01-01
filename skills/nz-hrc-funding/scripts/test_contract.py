#!/usr/bin/env python3
"""Check HRC calendar and detail consistency offline."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
FIX = ROOT / "tests/fixtures"


def check_fixtures():
    source = (FIX / "calendar.html").read_text()
    detail = (FIX / "detail.html").read_text()

    def run(args=("dates", "sample-award"), code=0, page=source, panel=detail, year=2026):
        output = io.StringIO()
        with patch.object(cli, "fetch_text", side_effect=[page, panel]) as fetch, \
                patch.object(cli, "datetime", wraps=datetime) as clock, redirect_stdout(output):
            clock.now.return_value = datetime(year, 12, 1)
            actual = cli.main([*args, "--json"])
        data = json.loads(output.getvalue())
        assert actual == code, data
        info = data["meta"]
        assert info["source_url"] == cli.SOURCE and info["retrieved_at"].endswith("Z")
        if code:
            assert not data["results"] and data["error"]["code"] == code
            return data["error"]
        assert info["total"] == len(data["results"]) == info["listed"] == 1
        assert info["paging_complete"] and info["latest_data"] is None and info["timezone"] == "Pacific/Auckland"
        assert fetch.call_count == (2 if args[0] == "dates" else 1)
        if year == 2028:
            assert "stale" in info["note"]
        return data["results"][0]

    row = run()
    # Earlier compact calendars omitted the outer row div.
    compact = source.replace('<div class="row">', '').replace('</dl></div>', '</dl>')
    assert run(page=compact) == row
    assert run(["find", "Māori"], page=compact)["stages"] == row["stages"][1:]
    assert row["slug"] == run(["find", "maori"])["slug"] == "sample-award"
    create, eoi, full, rebut = row["stages"]
    assert create["closes"] == "2026-07-14T13:00+12:00" and create["closes"] < eoi["closes"]
    assert eoi["results_at"] == "2026-10-05T13:00+13:00" == full["opens"]
    assert full["results_at"] == "2027-05-20T13:00+12:00" and rebut["results_at"] is None
    assert "Title filter" in run(["find", "missing"], 2)["message"]
    for args in [["find", " "], ["dates", "missing"], ["dates", "../x"]]:
        run(args, 2)
    for old, new in (("9 Aug", "4 Jul"), ("Results:", ""), ("fcHeading", "title"), ("<dd>", "<dl>"),
                     ("</html>", ""), ("Rebuttals", "Replies"), ("</html>", '<a rel="next"></a></html>')):
        run(code=6, page=source.replace(old, new, 1))
    for old in ("Test Award", "Application creation", "Rebuttals Close", "20 May", "Helpful links"):
        run(code=6, panel=detail.replace(old, "unknown"))
    run(year=2028)
    run(code=6, page="")
    run(code=4, panel=cli.nzfetch.Blocked("challenge"))
    run(code=5, page=cli.nzfetch.FetchError("timeout"))
    run(code=6, panel=cli.nzfetch.UnexpectedReply("HTTP 404"))
    run(["find"], 6, page=source.replace("Feb, 2027", "Feb, 2028"))
    run(["find"], 6, page=source.replace("Feb, 2027", "Feb, 2026"))
    assert run(code=4, page=cli.nzfetch.RateLimited("HTTP 429", retry_after="25"))["retry_after"] == "25"


def check_calendar_rows():
    page = (FIX / "calendar.html").read_text()
    detail = (FIX / "detail.html").read_text()
    marker = '<div class="row">'
    block = page[page.index(marker):page.index("</dl>") + len("</dl></div>")]
    other = block.replace("sample-award", "other-award").replace("Māori Test Award", "Other Award")
    other = other.replace('class="row"', 'class="row expired-stage"')
    with patch.object(cli, "fetch_text", return_value=page):
        row, = cli.lookup(["find", "“Maori–test”"])["results"]
        assert [s["stage"] for s in row["stages"]] == [cli.EOI, cli.FULL, cli.REBUT]
        assert row["stages"][0]["closes"] == "2026-08-09T13:00+12:00"
    for broken in (other.replace("9 Aug", "39 Aug"), other.replace("Rebuttals", "Unknown"),
                   other.replace("/funding/", "/different/"), other.split("<dl")[0],
                   other.replace("fcHeading", "other"), other.replace("Results:", "Res�lts:")):
        mixed = page.replace(block, broken + block)
        with patch.object(cli, "fetch_text", return_value=mixed):
            data = cli.lookup(["find"])
            assert [r["slug"] for r in data["results"]] == ["sample-award"]
            meta = data["meta"]
            assert meta["listed"] == 2 and meta["total"] == meta["skipped_count"] == 1
            assert meta["partial"] and not meta["paging_complete"]
            assert meta["skipped"][0]["round"] == "Other Award" and meta["skipped"][0]["position"] == 1
            for args in (["find", "other"], ["dates", "other-award"]):
                assert cli.lookup(args)["error"]["code"] == 6
            out = io.StringIO()
            with redirect_stdout(out):
                assert cli.main(["find"]) == 0
            assert "Other Award" in out.getvalue() and "skipped 1" in out.getvalue()
        with patch.object(cli, "fetch_text", side_effect=[mixed, detail]):
            row, = cli.lookup(["dates", "sample-award"])["results"]
            assert row["stages"][0]["stage"] == cli.CREATION
    with patch.object(cli, "fetch_text", return_value=page.replace(block, block + other + other)):
        data = cli.lookup(["find"])
        assert data["meta"]["skipped_count"] == 2 and data["results"][0]["slug"] == "sample-award"
    with patch.object(cli, "fetch_text", return_value=page.replace(block, block + block)):
        assert cli.lookup(["find"])["error"]["code"] == 6


def check_empty():
    page = (FIX / "calendar.html").read_text()
    empty = page.split('<div class="row">')[0] + page.split("</dl></div>")[1]
    with patch.object(cli, "fetch_text", return_value=empty):
        assert cli.lookup(["find"])["error"]["code"] == 6
    outage = page.replace('<div id="funding-calendar-zone"', '<p>Unable to load calendar</p><div id="funding-calendar-zone"')
    with patch.object(cli, "fetch_text", return_value=outage):
        assert cli.lookup(["find"])["error"]["code"] == 6
    for bad in (page.replace("fcHeading", "other"), empty.replace("</div>", "Unable to load</div>"),
                empty.replace("</html>", "<a rel='next'></a></html>")):
        with patch.object(cli, "fetch_text", return_value=bad):
            assert cli.lookup(["find"])["error"]["code"] == 6


def check_redirects():
    url = cli.SOURCE
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(b'{}', "", url + "/")):
        assert cli.fetch_text(url, allowed_hosts={cli.HOST}, timeout=15) == '{}'
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(b'{}', "", url + "/other")):
        error = cli.lookup(["find"])["error"]
        assert error["code"] == 6 and "Redirect" in error["message"]


if __name__ == "__main__":
    check_redirects()
    check_empty()
    check_calendar_rows()
    assert cli.plain("Hawke's Bay 2026-27") == cli.plain("Hāwke’s Bay 2026–27") == "hawkes bay 2026 27"
    assert cli.plain(" ’ ") == ""
    report = audit_skill(ROOT)
    check_fixtures()
    report["checks"].append("funding_dates")
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
