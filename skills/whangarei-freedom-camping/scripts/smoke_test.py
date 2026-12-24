#!/usr/bin/env python3
"""Check reduced camping lists and live page structure."""
from pathlib import Path
from unittest.mock import patch

import cli

PAGE = (Path(__file__).resolve().parents[1] / "tests/fixtures/camping.html").read_text()


def fixtures(place="WAHI"):
    def run(page=PAGE, args=(), code=0, error=None):
        with patch.object(cli.nzfetch, "fetch_text", return_value=page, side_effect=error):
            data = cli.lookup([*args, "--json"])
        assert data.get("error", {}).get("code", 0) == code, data
        assert data["meta"]["source_url"] == cli.URL and data["meta"]["retrieved_at"].endswith("Z")
        if code:
            assert not data["results"]
        return data

    page = PAGE.replace("Creek", "Woolleys Bay – A.H.")
    assert run(page, ["--place", "Woolley's Bay - AH"])["results"][0]["location"] == "Woolleys Bay – A.H. (grass)"
    full = run()
    rows = full["results"]
    assert full["meta"]["total"] == len(rows) == 6 and not full["meta"]["partial"]
    import re
    section = run(re.sub(r"(<h3>Coastal</h3>)<p>.*?</p>", r"\1", PAGE))
    assert section["results"] == rows[:4] + rows[5:]
    assert section["meta"]["section_counts"]["No camping areas - Coastal"] == 0
    assert "does not establish camping permission" in section["meta"]["warning"]
    empty_page = re.sub(r"<tr><td>.*?</tr>|<p><a href=.*?</p>", "", PAGE, flags=re.S)
    empty = run(empty_page)
    assert empty["results"] == [] and empty["meta"]["total"] == 0
    with patch.object(cli.nzfetch, "fetch_text", return_value=empty_page):
        default = cli.lookup([])
    assert "error" not in default and default["results"] == []
    assert "No sites listed in the Council sections" in default["meta"]["warning"]
    assert rows[0]["spaces_text"] == "Summer only" and rows[0]["max_stay"] is None
    assert rows[1]["unknown_fields"] == ["spaces_text", "max_stay"]
    assert rows[3]["location"] == "Creek (grass)" and rows[3]["max_stay"] == "3 nights"
    matches = run(args=["--place", place])["results"]
    assert matches == [rows[0], rows[2], rows[4]]
    assert matches[2]["section"] == "No camping areas - Coastal" and matches[2]["location"].endswith("(overflow)")
    assert matches[2]["plan_url"] == matches[1]["plan_url"]
    assert run(args=["--place", "absent"], code=2)["meta"]["match"] == "no match"
    # An empty list counts only when the page holding it is whole and reports no fault.
    for extra in ("<p>Camping locations could not be loaded.</p>", "<div>", '<a href="/two"><span>Next</span></a>'):
        run(empty_page.replace("<h2>No camping areas</h2>", extra + "<h2>No camping areas</h2>"), code=6)
    run(PAGE.replace("</html>", '<a href="/two"><span>Next</span></a></html>'), code=6)
    run(args=["--place", "  "], code=2)
    for before, after in [("Summer only", "<del>Summer only</del>"), ("3 nights", "6 spaces"),
                          ("<tr><td>", "<tr hidden><td>"), ("one.pdf", "../one.pdf"),
                          ("<p><a href=", '<p style="display:none"><a href='), ("<td>2", '<td rowspan="2">2')]:
        bad = run(PAGE.replace(before, after, 1))
        assert bad["meta"]["skipped_count"] == 1 and bad["meta"]["partial"] and len(bad["results"]) == 5
        missed = run(PAGE.replace(before, after, 1), ["--place", "absent"], code=6)
        assert missed["meta"]["match"] == "unknown" and "permission unknown" in missed["error"]["message"]
    for bad in ["", PAGE[:-9], PAGE.replace("Number of spaces", "Fee"), PAGE.replace("a tent.", "a vehicle."),
                PAGE.replace("2017", "unknown"), PAGE.replace("<table ", "<table hidden ", 1),
                PAGE.replace("<h3>Coastal", "<div hidden><h3>Coastal"), PAGE.replace("No camping areas", "Places"),
                PAGE.replace("</html>", "<a rel='next'></a></html>")]:
        run(bad, code=6)
    run(error=cli.nzfetch.Blocked("403"), code=4)
    run(error=cli.nzfetch.FetchError("unavailable"), code=5)
    assert run(error=cli.nzfetch.RateLimited("429", retry_after="15"), code=4)["error"]["retry_after"] == "15"


if __name__ == "__main__":
    fixtures()
    data = cli.lookup([])
    assert data["results"], data.get("error")
    print("[PASS] live Council rows", data["meta"]["total"], "skipped", data["meta"]["skipped_count"])
