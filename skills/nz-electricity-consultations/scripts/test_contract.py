#!/usr/bin/env python3
"""Exercise listing dates, archive pagination and offline failures."""
from contextlib import redirect_stdout
from datetime import date
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
FIX = ROOT / "tests/fixtures/list.html"


def check_fixtures():
    first = FIX.read_text()
    second = first.replace("roadmap-update", "roadmap-other")
    end = FIX.with_name("empty.html").read_text()

    def run(args=("open",), pages=(first,), code=0, size=1, final=None):
        replies = iter(pages)

        def reply(url, **kwargs):
            page = next(replies)
            if isinstance(page, Exception):
                raise page
            return page.encode(), "text/html", final or url

        output = io.StringIO()
        with patch.object(cli, "today", return_value=date(2026, 12, 24)), \
                patch.object(cli, "PAGE_SIZE", size), redirect_stdout(output), \
                patch.object(cli.nzfetch, "fetch_bytes", side_effect=reply):
            actual = cli.main([*args, "--json"])
        data = json.loads(output.getvalue())
        assert actual == code, data
        info = data["meta"]
        assert info["retrieved_at"].endswith("Z") and info["source_url"].startswith(cli.INDEX)
        if code:
            assert not data["results"] and data["error"]["code"] == code
            return data["error"]
        assert info["returned"] == len(data["results"])
        return data

    assert "past the closing date" in run(pages=[first.replace("2027</p>", "2025</p>", 1)])["meta"]["note"]
    data = run()
    assert data["meta"]["total"] == 2 and data["meta"]["latest_data"] == "2027-02-15"
    assert data["results"][0]["closing_date"] == "2027-01-27"
    assert data["results"][1]["title"].startswith("23 October 2025")
    filtered = run(["open", "--search", "“Ūnder‑frequency” determinations"])
    assert filtered["results"] == data["results"][1:] and filtered["meta"]["total"] == 1
    assert filtered["meta"]["source_pages"] == [cli.INDEX] and "Filtered" in filtered["meta"]["note"]
    run(["open", "--search", "not-listed"], code=2)
    run(["open", "--search", "levy"], [first.replace("Submissions open", "Unknown", 1)], 6)
    past = ["past"]
    assert run(past + ["--search", "‘Lēvy’–funded"], [end])["meta"]["source_url"].endswith(
        "?search=levy-funded&page=1")
    run(past, ["<title>Service unavailable</title>" + end], code=6)
    run(past, [end.replace("<table", '<div role="alert">There was an error loading results.</div><table')], 6)
    run(past, [first.replace("</tbody>", "<div>Unknown listing</div></tbody>")], code=6)
    data = run(past + ["--search", "A & B"], [first, second, end])
    assert data["meta"]["total"] is None and not data["meta"]["paging_complete"]
    assert data["meta"]["source_pages"][1].endswith("search=a+%26+b&page=2")
    assert data["results"][0]["closing_date"] == "2026-12-08"
    data = run(past, [first, second, second.replace("roadmap-other", "third")])
    assert data["meta"]["next_page_to_check"] == 4 and data["meta"]["total"] is None
    assert not run(past + ["--page", "2"], [second, end])["meta"]["paging_complete"]

    years = ('<select id="year" name="year"><option value="2026">2026</option>'
             '<option value="2025">2025</option></select>')
    by_year = past + ["--search", "roadmap", "--year", "2026"]
    dated = first.replace("<tbody", years + "<tbody")
    last = end.replace("<table", years + "<table")
    info = run(by_year, [dated, last], size=2)["meta"]
    assert info["total"] == 1 and info["source_pages"][1].endswith("?search=roadmap&year=2026&page=2")
    run(by_year, [dated.replace("December 2026", "December 2025")], code=6)
    run(by_year, [end], code=6)
    run(by_year, [last], code=6, final=cli.INDEX + "?search=roadmap&page=1")
    run(past + ["--year", "2005"], [last], code=2)
    run(past + ["--year", "26"], [], code=2)
    run(["open", "--year", "2026"], [], code=2)

    def overlap(number):
        rows = FIX.with_name(f"overlap-{number}.html").read_text()
        return end.replace("</tbody>", rows + "</tbody>")

    four, five = overlap(4), overlap(5)
    partial = run(past, [four.replace("30 June", "31 June", 1), first, end], size=2)
    info = partial["meta"]
    assert info["skipped_count"] == 1 and "Wholesale market" in info["skipped"][0]
    assert info["returned"] == 2 and info["total"] is None and not info["paging_complete"]
    assert "Skipped 1" in info["note"] and "page 1 row 1" in info["note"]
    data = run(past, [four, five, end], size=2)
    assert len(data["results"]) == 3 and data["meta"]["overlap_count"] == 1
    assert data["meta"]["total"] is None and not data["meta"]["paging_complete"]
    assert "overlap" in data["meta"]["note"]
    data = run(past + ["--page", "4"], [four, five, first], size=2)
    assert data["meta"]["next_page_to_check"] == 7 and len(data["results"]) == 4
    run(past, [four, four], 6, size=2)
    run(past, [four, five.replace("30 June", "29 June")], 6, size=2)
    # Replay loss of page 2 after a full five-row page.
    full = end.replace("</tbody>", "".join(
        first.split('<tbody data-listing="">')[1].split("</tbody>")[0]
        .replace("roadmap-update", f"roadmap-update-{n}") for n in range(5)
    ) + "</tbody>")
    blank = run(past, [full, end], size=5)
    info = blank["meta"]
    assert info["returned"] == 5 and info["total"] is None and not info["paging_complete"]
    assert info["next_page_to_check"] == 2 and "page 2" in info["note"]
    trailing = run(past, [first, end], size=5)
    assert trailing["meta"]["total"] == 1 and trailing["meta"]["paging_complete"]
    run(past, [first, second], 6, size=5)
    run(past, [first, first], 6)
    run(past, [end], code=6)
    run(past + ["--search", "A & B"], [end], code=6, final=cli.INDEX)
    run(past + ["--search", "A & B"], ["<h3>Temporarily unavailable capacity</h3>" + end])
    run(past, ['<p role="alert">Search service unavailable</p>' + end], code=6)
    run(past, [end.replace("<tbody", "Unable to load<tbody")], code=6)
    run(past, [first, end.replace("data-next-page", "changed")], code=6)
    run(past, [first, ""], code=6)
    run(past, [end.replace("<table", "<!--<table").replace("</table>", "</table>-->")], code=6)
    run(past, [end.replace("Load more", "Maintenance")], code=6)
    run(past, [end], code=6, final=cli.BASE + "/other/?page=1")
    run(past + ["--search", "A & B"], [end], final=cli.INDEX + "?page=1&search=a%20%26%20b")
    run(code=6, final=cli.BASE)
    run(past + ["--page", "2"], [end], 6)
    run(past, [first.replace("Closed:", "Open:"), end], 6)
    run(past, [first.replace("2026", "2027"), end], 6)
    run(past, [first.replace("</tr>", "")], 6)
    for args in (["future"], ["open", "--page", "1"], ["past", "--search", " "], ["past", "--page", "0"]):
        run(args, code=2)
    for old, new in (("</html>", ""), ("<h5>Open", "<h5>Closed")):
        run(pages=[first.replace(old, new, 1)], code=6)
    for old, new in (("View consultation", ""), ("Submissions open", "Closed"),
                     ("<h5>Levy-funded", "<h5>Levy-&#xfffd;"),
                     ("appropriations/consultation", "other/consultation")):
        partial = run(pages=[first.replace(old, new, 1)])
        assert partial["meta"]["skipped"] == ["page 1 row 1 (2027/28 Levy-funded appropriations)"]
        assert partial["results"][0]["closing_date"] == "2027-02-15"
        assert partial["meta"]["returned"] == 1 and partial["meta"]["total"] is None
    literal = past + ["--search", "A & B", "--literal"]
    info = run(literal, [first, second, end])["meta"]
    assert info["source_pages"][1].endswith("search=A+%26+B&page=2")
    assert run(past + ["--literal", "--search", "Māori"], [end])["meta"]["source_url"].endswith(
        "search=M%C4%81ori&page=1")
    run(["open", "--search", "levy", "--literal"], [], 2)
    run(past + ["--literal"], [], 2)
    run(pages=[""], code=6)
    run(pages=[cli.nzfetch.Blocked("challenge")], code=4)
    run(past, [first, cli.nzfetch.FetchError("timeout")], 5)
    assert run(pages=[cli.nzfetch.RateLimited("HTTP 429", retry_after="25")], code=4)["retry_after"] == "25"


def check_empty():
    page = FIX.read_text()
    # Remove the open cards and their wrapper while keeping the populated archive.
    empty = page.split("</h2>", 1)[0] + "</h2>\n" + page[page.index("<h2>Past"):]
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(empty.encode(), "text/html", cli.INDEX)):
        assert cli.lookup(["open"])["error"]["code"] == 6
    archive = FIX.with_name("empty.html").read_text()
    url = cli.INDEX + "?search=zzqxxvzz&page=1"
    for flags in (["--json"], []):
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(archive.encode(), "text/html", url)), \
                redirect_stdout(io.StringIO()) as out:
            assert cli.main(["past", "--search", "zzqxxvzz", *flags]) == 0
        assert "unverified" in out.getvalue() and "None listed" not in out.getvalue()
        if flags:
            data = json.loads(out.getvalue())
            assert data["results"] == [] and data["meta"]["source_url"] and data["meta"]["retrieved_at"]
            assert data["meta"]["total"] is None and not data["meta"]["paging_complete"]
    changed = page.replace("<h5>Open", "<h5>Changed")
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(changed.encode(), "text/html", cli.INDEX)):
        assert cli.lookup(["open"])["error"]["code"] == 6


if __name__ == "__main__":
    check_empty()
    import cli
    from nztime import NZ
    assert cli.NZ is NZ
    report = audit_skill(ROOT)
    check_fixtures()
    report["checks"].append("electricity_consultations")
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
