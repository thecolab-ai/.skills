#!/usr/bin/env python3
"""Offline vacancy register checks."""
import io
from contextlib import redirect_stdout
from unittest.mock import patch
import json
from pathlib import Path

import cli
from smoke_test import NOW, PAGES, fixtures, invoke
from contract_test import audit_skill


def main():
    report = audit_skill(Path(__file__).resolve().parents[1])
    assert report["ok"], report
    fixtures()
    first, last = PAGES
    blank = (Path(__file__).parents[1] / "tests/fixtures/empty.html").read_text()
    empty = invoke(pages=[blank])
    for flags in (["--json"], []):
        with patch.object(cli, "read_page", return_value=blank), redirect_stdout(io.StringIO()) as out:
            assert cli.main(flags) == 0, out.getvalue()
        assert "No vacancies listed" in out.getvalue(), out.getvalue()
        if flags:
            data = json.loads(out.getvalue())
            assert data["results"] == []
            assert data["meta"]["source_url"] and data["meta"]["retrieved_at"]
    for extra in ("Unable to load", "<a rel='next'></a>", "Showing 1 - 1 of 1 vacancy"):
        invoke(pages=[blank.replace("</html>", extra + "</html>")], code=6)
    invoke(pages=["<script>" + blank + "</script></html>"], code=6)
    assert empty["results"] == [] and "No vacancies listed" in empty["meta"]["note"]
    invoke(pages=[blank.replace("No vacancies", "Check later")], code=6)
    invoke(pages=[blank.replace('id="filter-result"', 'id="filter-result" hidden')], code=6)
    invoke(pages=[blank.replace("<main ", "<template><main ").replace("</main>", "</main></template>")], code=6)
    invoke(pages=[blank.replace("</main>", '<template><div class="nsw-list-item"></div></template></main>')], code=6)
    invoke(pages=[blank.replace("<main ", "<main hidden ")], code=6)
    # A repeated link still breaks paging when the new copy has a bad date.
    invoke(pages=[first, last.replace("1696", "1695").replace("December 22, 2026", "invalid")], code=6)
    invoke(pages=[first, last.replace("1696", "1695").replace("nsw-list-item__label", "missing")], code=6)
    invoke(pages=[first, blank], code=6)
    invoke(pages=[last.split('<div class="nsw-list-item">')[0].replace("3 - 3 of 3", "0 - 0 of 0") + "</html>"], code=6)
    with patch.object(cli.nzfetch, "fetch_bytes") as fetch:
        for destination in ("?start=2", "home?start=2", "", "?start=3", "?start=2&start=0", "other?start=2"):
            fetch.side_effect = [(first.encode(), "text/html", cli.URL),
                                 (last.encode(), "text/html", cli.URL + destination)]
            reply = cli.lookup([], NOW)
            if destination in ("?start=2", "home?start=2"):
                assert reply["meta"]["total"] == 3
            else:
                assert reply["error"]["code"] == 6
        fetch.side_effect = [(blank.encode(), "text/html", cli.URL + "?keywords=absent")]
        assert cli.lookup([], NOW)["error"]["code"] == 6
    assert invoke("--region", "Central West & Orana")["meta"]["returned"] == 2
    assert invoke("--region", "Central West and Orana")["meta"]["returned"] == 2
    halls = first.replace("Kalang Public Hall", "Kalang Public Hall &amp; Park")
    assert invoke("--search", "hall and park", pages=[halls, last])["meta"]["returned"] == 1
    # "Land Manager" contains the letters "and" but no conjunction.
    invoke("--search", "&", code=2)
    invoke("--agency", "&", pages=[first.replace("Housing and Infrastructure", "Housing"), last], code=2)
    flora = first.replace("Kalang Public Hall", "Flora And Fauna")
    assert invoke("--search", "Flora & Fauna", pages=[flora, last])["meta"]["returned"] == 1
    assert invoke("--search", "and Manager")["meta"]["returned"] == 1
    assert invoke("--search", "R&", pages=[first.replace("Kalang", "R&amp;D"), last])["meta"]["returned"] == 1
    copies = [page.replace('<dl class="wrth__flex_list">',
                           f'<div class="nsw-list-item__copy">Up to {n} positions<br />Skills &amp; more…</div><dl>')
              for page, n in zip(PAGES, ("three", "two"))]
    jobs = invoke("--agency", "Trēasury", "--region", "Illawarra–Shoalhaven",
                  "--interest", "Small Business", pages=copies)
    assert [r["excerpt"] for r in jobs["results"]] == [
        "Up to three positions Skills & more…", "Up to two positions Skills & more…"]
    assert invoke("--interest", "Finance")["results"][0]["url"].endswith("/1696")
    assert invoke("--agency", "Crown Lands")["results"][0]["excerpt"] is None
    invoke("--agency", "Treasury", "--interest", "Lands and Water", code=2)
    for flag in ("--interest", "--agency"):
        invoke(flag, " ’ ", code=2)
    with patch.object(cli, "read_page", side_effect=copies), redirect_stdout(io.StringIO()) as out, \
            patch.object(cli, "datetime", wraps=cli.datetime) as clock:
        clock.now.return_value = NOW
        assert cli.main(["--interest", "Finance"]) == 0
    assert "Up to two positions" in out.getvalue() and "Up to three" not in out.getvalue()
    for args in (["--region", "Western"], ["--search", "absent"], ["--region", " "], ["--page", "1"]):
        invoke(*args, code=2)
    for pages in ([""], [first, last[:-12]], [first, first], [first.replace("start=2", "start=3")],
                  [first, last.replace("1696", "1695")], [first, last.replace("of 3", "of 4")]):
        invoke(pages=pages, code=6)
    for bad in (first.replace("Region</dt>", "Place</dt>", 1), first.replace("November 24, 2026", "bad"),
                first.replace("January 10, 2027", "July 10, 2026"), first.replace("November 24, 2026", "May 6, 2030")):
        m = invoke(pages=[bad, last])["meta"]
        assert m["partial"] and m["skipped_count"] == 1 and m["returned"] == 2
        assert "Kalang" in m["skipped"][0]["title"]
        invoke("--search", "kalang", pages=[bad, last], code=6)
    invoke(now=NOW.replace(year=2027), code=6)
    winter = first.replace("January 10, 2027", "July 10, 2027")
    assert invoke(pages=[winter, last])["results"][0]["closes"].endswith("+10:00")
    invoke(pages=[cli.nzfetch.Blocked("403")], code=4)
    invoke(pages=[first, cli.nzfetch.FetchError("timeout")], code=5)
    limited = invoke(pages=[cli.nzfetch.RateLimited("429", retry_after="9")], code=4)
    assert limited["error"]["retry_after"] == "9"
    print(json.dumps(report))


assert cli.plain("Hawke’s Bāy 2026–27") == cli.plain("Hawke's Bay 2026-27")
assert not cli.plain(" ’ ")

if __name__ == "__main__":
    main()
