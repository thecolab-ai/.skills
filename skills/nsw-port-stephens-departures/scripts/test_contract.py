#!/usr/bin/env python3
"""Offline departure board consistency and failure tests."""
import re
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import NOW, check_fixture, fixture, main as smoke_main

PAGE = fixture()


class Clock(datetime):
    @classmethod
    def now(cls, tz=None):
        return NOW.astimezone(tz)


FAQ = """<script type="application/ld+json" id="json-ld-tea-gardens-ferry">{
"@graph":[{"@type":"FAQPage","mainEntity":[{"name":"Does the ferry operate every day?",
"acceptedAnswer":{"text":"No service on example holiday."}}]}]}</script>"""


def invoke(*args, page=PAGE, faq=FAQ, expected=0):
    with patch.object(cli, "datetime", Clock), patch.object(
            cli, "fetch_text", side_effect=[page, faq]), redirect_stdout(io.StringIO()) as out:
        code = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert code == expected, data
    assert data["meta"]["source_url"] == cli.URL and data["meta"]["retrieved_at"].endswith("Z")
    if expected:
        assert data["error"]["code"] == expected and not data["results"]
    return data


def main():
    # A cancelled copy of the scheduled sailing contradicts that sailing.
    conflict = PAGE.replace("2026-02-01T09:05", "2026-01-31T11:30")
    invoke(page=conflict.replace("EventScheduled", "EventCancelled", 1), expected=6)
    before, _, after = conflict.rpartition("EventScheduled")
    invoke(page=before + "EventCancelled" + after, expected=6)
    assert invoke(page=PAGE.replace("11:30 am", "11:30 am<br />"))["meta"]["total"] == 2
    audit = audit_skill(Path(__file__).resolve().parents[1])
    assert audit["ok"], audit
    check_fixture()
    data = invoke("--match", "ferry", "--day", "today")
    assert data["meta"]["paging_complete"] and data["meta"]["matched"] == 1
    assert data["results"][0]["departure"] == "2026-01-31T11:30:00+11:00"
    assert invoke("--match", "island", "--day", "tomorrow")["meta"]["selected_date"] == "2026-02-01"
    # The source can repeat a time and its event. Neither copy establishes
    # which sailing or label is current. The other dated departure is verified.
    table, script = PAGE.split('id="json-ld-departures">')
    listing = json.loads(script.removesuffix("</script>"))
    listing["itemListElement"].append(dict(listing["itemListElement"][0], position=3))
    listing["numberOfItems"] += 1
    duplicate = (table.replace("11:30 am", "11:30 am<br>11:30 am (sold out)")
                 + 'id="json-ld-departures">' + json.dumps(listing) + "</script>")
    partial = invoke(page=duplicate)
    assert partial["results"] == invoke()["results"][1:]
    assert partial["meta"]["skipped_count"] == 2 and not partial["meta"]["paging_complete"]
    assert all("Duplicate displayed departure" in entry for entry in partial["meta"]["skipped"])
    invoke("--day", "today", page=duplicate, expected=6)
    empty = re.sub(r"<tbody>.*?</tbody>", "<tbody></tbody>", PAGE, flags=re.S)
    empty = re.sub(r'"numberOfItems": 2, .*?</script>', '"numberOfItems": 0, "itemListElement": []}</script>', empty)
    zero = invoke(page=empty)
    assert zero["results"] == [] and zero["meta"]["board_updated"] and "No departures listed" in zero["meta"]["notice"]
    with patch.object(cli, "fetch_text", return_value=empty), redirect_stdout(io.StringIO()) as out:
        assert cli.main([]) == 0 and "Operating status unknown" in out.getvalue()
    invoke(page=empty.replace("Last Updated:", "Date:"), expected=6)
    invoke(page=empty.replace("<table>", "Service unavailable<table>"), expected=6)
    invoke(page=empty.replace('"numberOfItems": 0', '"numberOfItems": 1'), expected=6)
    invoke(page='<a href="?p=2" rel="nofollow NEXT">More</a>' + PAGE, expected=6)
    invoke(page='<a href="?page=2">Next</a>' + PAGE, expected=6)
    outage = (Path(__file__).resolve().parents[1] / "tests/fixtures/unavailable.html").read_text()
    unavailable = invoke(page=outage, expected=5)["error"]
    assert unavailable["type"] == "upstream_unavailable" and "temporarily unavailable" in unavailable["message"]
    mixed_board = PAGE.replace("<table>", f"<p>{cli.OUTAGE_NOTICE}</p><table>", 1)
    invoke(page=mixed_board, expected=6)
    for notice in (
            f'<p aria-hidden="true">{cli.OUTAGE_NOTICE}</p>',
            '<style>#board-status {display: block !important}</style>'
            f'<p id="board-status" style="display:none">{cli.OUTAGE_NOTICE}</p>',
            "<p>Live departure\ninformation is temporarily unavailable.</p>",
            "<p>Live dep<em>ar<strong>ture</strong></em> information is temporarily unavailable.</p>",
            "<p>LIVE&nbsp;DEPARTURE INFORMATION IS TEMPORARILY UNAVAIL&#65;BLE.</p>",
            "<div>Live departure<br/>information is</div><div>temporarily unavailable.</div>"):
        invoke(page=PAGE.replace("<table>", notice + "<table>", 1), expected=6)
    baseline = invoke()["results"]
    for hidden_notice in (
            f"<!-- {cli.OUTAGE_NOTICE} -->",
            f"<script>const message = '{cli.OUTAGE_NOTICE}';</script>",
            f"<style>/* {cli.OUTAGE_NOTICE} */</style>"):
        board = invoke(page=PAGE.replace("<table>", hidden_notice + "<table>", 1))
        assert len(board["results"]) == 2 and board["results"] == baseline
    malformed_notice = outage.replace("</p>", "</p><table>")
    invoke(page=malformed_notice, expected=6)
    for page, status, marker in ((outage, 0, "[SKIP]"), (malformed_notice, 1, "[FAIL]")):
        with patch.object(cli, "fetch_text", return_value=page), redirect_stdout(io.StringIO()) as out:
            assert smoke_main() == status
        assert marker in out.getvalue()
    sold = PAGE.replace("9:05 am", "9:05 am (sold out)")
    rows = invoke(page=sold)["results"]
    assert rows[0] == invoke()["results"][0]
    assert rows[1] == dict(invoke()["results"][1], board_label="sold out")
    with patch.object(cli, "datetime", Clock), patch.object(cli, "fetch_text", return_value=sold), \
            redirect_stdout(io.StringIO()) as out:
        assert cli.main([]) == 0
    assert out.getvalue().count("(sold out)") == 1
    invoke(page=PAGE.replace(">Duration<", ">Prices<"), expected=6)
    malformed = re.sub(r'\{"@type": "ListItem".*?EventScheduled"\}\}', "null", PAGE, count=1)
    assert "event 1" in invoke(page=malformed)["meta"]["skipped"][0]
    vessel = PAGE.replace(" · Example", " · Blue Star").replace("Not listed", "90 minutes")
    listed = invoke("--match", "Blūe–Star", page=vessel)
    with patch.object(cli, "datetime", Clock), patch.object(cli, "fetch_text", return_value=vessel), \
            redirect_stdout(io.StringIO()) as out:
        assert cli.main(["--match", "Blue Star"]) == 0
    assert out.getvalue().count("Vessel Blue Star | Duration 90 minutes") == 2
    assert len(listed["results"]) == 2
    assert all(r["vessel"] == "Blue Star" and r["duration"] == "90 minutes" for r in listed["results"])
    unspecified = invoke(page=PAGE.replace(" · Example", ""))["results"][0]
    assert unspecified["vessel"] is None and unspecified["duration"] is None
    for damaged in (sold.replace("sold out", "cancelled"), PAGE.replace("11:30 am", "11:31 am"),
                    PAGE.replace("02-01", "02-02"), PAGE.replace("organizer", "host", 1),
                    PAGE.replace("EventScheduled", "EventCancelled", 1), PAGE.replace("+11:00", "+10:00", 1)):
        partial = invoke(page=damaged)
        meta = partial["meta"]
        assert meta["partial"] and meta["skipped_count"] == 1 and not meta["paging_complete"]
        assert "Island & Bay" in meta["skipped"][0] and meta["skipped"][0] in meta["notice"]
        assert meta["matched"] == meta["total"] == len(partial["results"]) == 1
    invoke("--day", "tomorrow", page=sold.replace("sold out", "cancelled"), expected=6)
    invoke(page=PAGE.replace("11:30 am", "11:30 am<br>11:30 am"), expected=6)
    invoke(page=PAGE.replace("11:30 am", "—"), expected=6)
    invoke(page=PAGE + '<a rel="next">Next</a>', expected=6)
    invoke(page=empty.replace("<tbody>", "<tbody>Unavailable"), expected=6)
    invoke(page=empty.replace('"numberOfItems": 0', '"numberOfItems": 1'), expected=6)
    assert invoke()["meta"]["total"] == 2
    assert "Older board" in invoke(page=PAGE.replace("01-31T00", "01-30T23"))["meta"]["notice"]
    assert "time missing" in invoke(page=PAGE.replace("Last Updated:", ""))["meta"]["notice"]
    with patch.object(Clock, "now", return_value=datetime.fromisoformat("2026-01-31T13:01:00+00:00")):
        result = invoke("--day", "today", page=PAGE.replace("T00:00:00.", "T12:59:00."))
        assert result["meta"]["matched"] == 1 and "Older board" in result["meta"]["notice"]
    ferry = PAGE.replace("Example Ferry", "Tea Gardens Ferry")
    result = invoke(page=ferry)
    assert "holiday" in result["meta"]["ferry_operating_days"] and "contradict" in result["meta"]["notice"]
    invoke(page=ferry, faq="", expected=6)
    invoke(page=ferry, faq=FAQ + '<link rel="next" href="?p=2">', expected=6)
    invoke(page=ferry, faq=cli.nzfetch.Blocked("403"), expected=4)
    for args in (["--match", "missing"], ["--match", "  "], ["--day", "monday"]):
        invoke(*args, expected=2)
    for old, new in (("EventScheduled", "EventCancelled"), ("+11:00", "+10:00"),
                     ('"position": 2', '"position": 3'), ("organizer", "host"),
                     ('"numberOfItems": 2', '"numberOfItems": 3'), ("</tbody>", "")):
        invoke(page=PAGE.replace(old, new), expected=6)
    for page in ("", PAGE[:-14], PAGE + PAGE):
        invoke(page=page, expected=6)
    invoke(page=cli.nzfetch.Blocked("403"), expected=4)
    invoke(page=cli.nzfetch.FetchError("timeout"), expected=5)
    limited = invoke(page=cli.nzfetch.RateLimited("429", retry_after="120"), expected=4)
    assert limited["error"]["retry_after"] == "120"
    print(json.dumps(audit))


assert cli.plain("Hawke's Bay 2026-27") == cli.plain("Hawke’s Bay 2026–27")
assert cli.plain("Turkiye") == cli.plain("Türkiye")
assert not cli.plain(" ’ ")


def check_redirects():
    url = cli.URL
    canonical = url[:-1] if url.endswith("/") else url + "/"
    with patch.object(cli.nzfetch, "fetch_bytes") as fetch:
        fetch.return_value = b"sample", "text/plain", canonical
        assert cli.fetch_text(url) == "sample"
        for wrong in (url + "/other", url + "?page=2"):
            fetch.return_value = b"sample", "text/plain", wrong
            with TestCase().assertRaisesRegex(ValueError, "Redirect"):
                cli.fetch_text(url)


if __name__ == "__main__":
    check_redirects()
    raise SystemExit(main())
