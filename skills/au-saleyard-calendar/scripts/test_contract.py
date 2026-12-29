#!/usr/bin/env python3
"""Check both monthly layouts and the printed date, time and venue of each event."""
import io
from contextlib import redirect_stdout
import json
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import SAMPLE
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
A = SAMPLE["event"]
B = A.replace("123", "124").replace("Sheep", "Pig")
HOLIDAY = A.replace("mc_livestock-sales", "mc_holiday").replace("Livestock sales", "Holiday")


def grid(events):
    cells = [SAMPLE["empty_day"].replace("-31", f"-{n:02d}").replace(">31", f">{n}") for n in range(1, 32)]
    cells[3] = ("<td id='calendar-2027-01-04' class='has-events'>"
                '<span class="mc-list-details event-count">(3 events)</span>' + events + "</td>")
    return ("<html><span>Events in January 2027</span><table class='my-calendar-table'>" +
            "".join(cells) + "</table></html>")


def list_checks():
    page = (ROOT / "tests/fixtures/month-list.html").read_text()
    with patch.object(cli, "fetch", return_value=page) as fetch:
        args = ["2027-01", "--search", "SA"]
        doc = cli.lookup(args)
        row, = doc["results"]
        assert row["date"] == "2027-01-05" and row["start"] == "8:30 am" and row["state"] == "SA"
        assert row["venue"] == "Example Yard" and row["event_id"] == "125" and row["recurring"]
        assert doc["meta"]["total_events"] == 1 and not doc["meta"]["partial"]
        group = page[page.index("<li "):page.index("</li>") + len("</li>")]
        for bad in (page.replace("January 2027", "February 2027", 1),
                    page.replace("5 January, 2027", "6 January, 2027", 1),
                    page.replace(group, group * 2), page.replace("</article>", "", 1),
                    page.replace("</ul>", "<li>Unexpected listing</li></ul>"), page + ">Load more"):
            fetch.return_value = bad
            assert cli.lookup(args)["error"]["code"] == 6


def checks():
    empty = (ROOT / "tests/fixtures/empty-month.html").read_bytes()
    url = cli.URL + "?month=2&yr=2025"
    for final in (url, cli.URL + "?yr=2025&month=2"):
        for flags in (["--json"], []):
            with patch.object(cli.nzfetch, "fetch_bytes", return_value=(empty, "", final)), redirect_stdout(io.StringIO()) as out:
                assert cli.main(["2025-02", *flags]) == 0, out.getvalue()
            assert "No livestock sales listed" in out.getvalue()
            if flags:
                data = json.loads(out.getvalue())
                assert data["results"] == [] and data["meta"]["source_url"] == url
    for final in (cli.URL, cli.URL + "?month=2", url.replace("2025", "2026")):
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(empty, "", final)):
            assert cli.lookup(["2025-02"])["error"]["code"] == 6
    for bad in (empty.replace(b"1 February,", b"Maintenance", 1), empty + b"<a rel='next'>",
                empty.replace(b"</table>", b"<article>Unassigned sale</article></table>"),
                b"<!--" + empty + b"--></html>", b"Calendar unavailable" + empty,
                empty.replace(b"28 February,", b"27 February,"), b""):
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(bad, "", url)):
            assert cli.lookup(["2025-02"])["error"]["code"] == 6
    page = grid(A + B + HOLIDAY)
    with patch.object(cli, "fetch", return_value=page) as fetch:
        def lookup(*args):
            return cli.lookup(["2027-01", *args])

        doc = lookup("--json")
        x, y = doc["results"]
        assert x["end"] == "10:00 am" and x["recurring"] is True
        assert x["street"] is None and x["postcode"] is None
        assert x["date"] == "2027-01-04" and x["start"] == "9:00 am" and y["event_id"] == "124"
        assert doc["meta"]["total_events"] == 3 and doc["meta"]["excluded_other_events"] == 1
        assert doc["meta"]["timezone"] is None and not doc["meta"]["partial"]
        assert lookup("--search", "sheep")["results"] == [x]
        assert lookup("--search", "yard")["results"] == [x, y]
        fetch.return_value = grid(A.replace("<article ", "<article hidden ", 1) + B + HOLIDAY)
        assert lookup()["error"]["code"] == 6
        south = A.replace("NSW", "South Australia").replace("Sheep", "Sheep &amp; Lamb")
        south = south.replace(" recurring", " nonrecurring").replace(
            "</article>", '<div class="street-address p-street-address">Lot 7</div>'
            '<div class="street-address p-extended-address">O’Neil Rd</div>'
            '<span class="postal-code p-postal-code">5271</span></article>')
        west = B.replace("Example Town", "Wagga Wagga").replace("NSW", "SA").replace(
            "<span class='end-time dtend'><time class='value-title'>10:00 am</time></span>", "")
        fetch.return_value = grid(south + west + A.replace("123", "125").replace("NSW", "WA"))
        for state in ("SA", "South–Australia"):
            one, two = lookup("--search", state)["results"]
            assert one["recurring"] is False and two["end"] is None
            assert one["street"] == "Lot 7, O’Neil Rd" and one["postcode"] == "5271"
        for state in ("WA", "Western Australia"):
            assert [r["state"] for r in lookup("--search", state)["results"]] == ["WA"]
        # State and postcode shortcuts must leave the original text search available.
        assert [r["locality"] for r in lookup("--substring", "Wā")["results"]] == ["Wagga Wagga", "Example Town"]
        assert lookup("--substring", "SA")["meta"]["matched"] == 3
        assert lookup("--substring", "5271")["error"]["code"] == 2
        assert lookup("--substring", " ’ ")["error"]["code"] == 2
        assert lookup("--search", "SA", "--substring", "WA")["error"]["code"] == 2
        for query in ("5271", "O'neil", "sheep and lamb", "Shēep & Lamb"):
            assert lookup("--search", query)["results"] == [one]
        with redirect_stdout(io.StringIO()) as out:
            assert cli.main(["2027-01", "--search", "5271"]) == 0
        assert all(t in out.getvalue() for t in ("10:00 am", "Non-recurring", "O’Neil Rd", "5271"))
        fetch.return_value = grid(south.replace(">5271<", "> 5271\n<") + B + HOLIDAY)
        assert lookup("--search", "5271")["results"] == [one]
        fetch.return_value = page
        for q in ["other", " "]:
            assert lookup("--search", q)["error"]["code"] == 2
        for month in ["2027-00", "January", "2026-03-07", "2027-13"]:
            assert cli.lookup([month])["error"]["code"] == 2
        for bad in [page[:-9], page.replace("calendar-2027-01-20", "calendar-2027-01-19"),
                    page.replace("3 events", "2 events"), page.replace("January 2027", "May 2027"),
                    page.replace("my-calendar-table", "another"), page + ">Load more",
                    page.replace("<html>", "<html>Calendar unavailable")]:
            fetch.return_value = bad
            assert lookup()["error"]["code"] == 6
        for bad in [A.replace(label, "<span>West</span> " + label)
                    for label in ("Example Yard", "Example Town", "NSW")] + [
                    A.replace("10:00 am", "unavailable"), A.replace("9:00 am:", "7:00 am:"),
                    A.replace("4 January,", "5 January,"),
                    A.replace("p-name", "unreadable"), A.replace("Example Yard", "<del>Example Yard</del>")]:
            fetch.return_value = grid(bad + B + HOLIDAY)
            partial = lookup()
            assert partial["results"] == [y] and partial["meta"]["partial"]
            assert partial["meta"]["skipped"] == [dict(date="2027-01-04", position=1, title="Sample Sheep Sale",
                                                       reason="Unverified calendar entry")]
            assert lookup("--search", "sheep")["error"]["code"] == 6
        fetch.return_value = grid(A + A + B)
        assert lookup()["results"] == [y] and lookup()["meta"]["skipped_count"] == 2
        assert lookup()["meta"]["skipped"][0]["title"] == "Sample Sheep Sale"
        fetch.return_value = grid(HOLIDAY * 3)
        assert lookup()["results"] == []
        assert lookup("--search", "Missing")["error"]["code"] == 2
        for err, code in [(cli.nzfetch.Blocked("403"), 4), (cli.nzfetch.FetchError("503"), 5),
                          (cli.nzfetch.RateLimited("429", retry_after="45"), 4)]:
            fetch.side_effect = err
            e = lookup()["error"]
            assert e["code"] == code
            if err.retry_after:
                assert e["retry_after"] == "45"


if __name__ == "__main__":
    assert cli.plain("Hawke’s Bay 2026–27") == cli.plain("Hawke's Bay 2026-27")
    assert cli.plain("TÜRKİYE") == "turkiye" and not cli.plain(" ’ ")
    report = audit_skill(ROOT)
    checks()
    list_checks()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
