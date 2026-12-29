#!/usr/bin/env python3
"""Check reduced programme and show markup, then a live listing."""
from pathlib import Path
from unittest.mock import patch

import cli

ROOT = Path(__file__).resolve().parents[1] / "tests/fixtures"
LIST = (ROOT / "programme.html").read_text()
SHOW = (ROOT / "show.html").read_text()


def fixtures():
    def run(args=(), page=LIST, detail=SHOW, code=0, error=None):
        with patch.object(cli, "fetch_text", side_effect=error or [page, detail]), patch.object(cli.time, "sleep"):
            data = cli.lookup([*args, "--json"])
        assert data.get("error", {}).get("code", 0) == code, data
        assert data["meta"]["source_url"].startswith(cli.BASE) and data["meta"]["retrieved_at"].endswith("Z")
        if code:
            assert not data["results"]
        return data

    full = run()
    one, two = full["results"]
    assert full["meta"]["listed"] == 2 and not full["meta"]["partial"]
    assert one["start"] == "2024-03-03" and one["ended"] and one["title"] == "Example & Company"
    assert two["start"] == "2024-12-24" and two["end"] == "2025-01-05" and two["show"] is None
    assert run(["--title", "COMPANY"])["results"] == [one]
    assert run(["--title", "absent"])["meta"]["match"] == "no match"
    assert run(["--show", "no-such-show"])["meta"]["match"] == "no match"
    for args in [["--show", "../show"], ["--title", " "], ["--show", ""]]:
        run(args, code=2)
    for before, after in [('class="showdate"', 'class="other"'), ("3-13", "3-33"),
                          ("3-13", "13-3"), ("<article ", "<article hidden ")]:
        data = run(page=LIST.replace(before, after, 1))
        assert data["results"] == [two] and data["meta"]["partial"]
        assert data["meta"]["skipped"] == ["Example & Company"]
    for bad in ["", LIST[:-9], LIST.replace("2023-", "2099-"), LIST.replace("+00:00", "+00:60"),
                LIST.replace("</main>", "<a rel='next'>Next</a></main>")]:
        run(page=bad, code=6)

    show = ["--show", "example"]
    detail = run(show)
    row, = detail["results"]
    assert detail["meta"]["partial"] and len(row["warnings"]) == 2
    assert row["date_field"] == "datePublished" and row["venue"] == "Example Room"
    assert len(row["dates_and_times"]) == 2 and row["prices_and_fees"][-1] == "Card Processing Fee 2.5%"
    assert "Booking Fee $1.00 per booking" in row["prices_and_fees"]
    run(show, detail=SHOW.replace("Mar ", "May "), code=6)
    partial = run(show, detail=SHOW.replace("Mar 4", "Mar 31"))
    assert partial["meta"]["skipped_count"] == 1 and len(partial["results"][0]["dates_and_times"]) == 1
    for date_range in ["29 February-4 March 2024", "31 December 2023-4 March 2024"]:
        spanning = LIST.replace("3-13 March 2024", date_range)
        assert run(show, page=spanning)["results"][0]["dates_and_times"] == row["dates_and_times"]
    prefix = SHOW.partition('<div class="prices">')[0]
    fees = SHOW.partition("<h3>Additional fees</h3>")[2]
    fees_only = prefix + '<div class="prices"><h3>Additional fees</h3>' + fees
    run(show, detail=fees_only.replace("<h3>Additional fees</h3>", ""), code=6)
    run(show, detail=fees_only, code=6)
    for before, after in [("Example Room", ""), ("$12.00", "<del>$12.00</del>"), ("$12.00", ""),
                          ("$12.00", "12"), ("<table>", "<table hidden>"), ("Venue", "Changed"),
                          ("Example &amp;", "Other"), ("/show/example/", "/show/wrong/")]:
        run(show, detail=SHOW.replace(before, after), code=6)
    run(error=cli.nzfetch.Blocked("403"), code=4)
    run(error=cli.nzfetch.FetchError("unavailable"), code=5)
    assert run(error=cli.nzfetch.RateLimited("429", retry_after="30"), code=4)["error"]["retry_after"] == "30"


if __name__ == "__main__":
    fixtures()
    data = cli.lookup([])
    assert data["results"], data.get("error")
    print("[PASS] Programme", data["meta"]["listed"], "skipped", data["meta"]["skipped"])
