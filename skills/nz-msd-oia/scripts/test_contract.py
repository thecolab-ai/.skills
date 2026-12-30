#!/usr/bin/env python3
"""Offline tests for selected MSD response listings."""
import re
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import run_contract_test

SKILL = Path(__file__).resolve().parents[1]
FIXTURES = SKILL / "tests" / "fixtures"
INDEX = (FIXTURES / "msd.html").read_text(encoding="utf-8")
JULY = (FIXTURES / "msjul.html").read_text(encoding="utf-8")
MONTH = ["--month", "2026-07"]


def read(args, pages=(INDEX, JULY)):
    with patch.object(cli, "fetch", side_effect=pages):
        return cli.run([*args, "--json"])


def fixtures():
    for args, pages in (([], [INDEX]), (MONTH, [INDEX, JULY])):
        blank = re.sub(r'<div class="links .*?</a>', "", pages[-1], flags=re.S)
        pages[-1] = blank
        assert read(args, pages)["error"]["code"] == 6
        for issue in ("<a rel='next'>", "Unavailable"):
            pages[-1] = blank.replace("</h1>", "</h1>" + issue)
            assert read(args, pages)["error"]["code"] == 6
    source = INDEX.encode(), "text/html", cli.INDEX + "/"
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=source):
        index = cli.run([])
    wrong = JULY.encode(), "text/html", cli.INDEX
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=[source, wrong]):
        assert cli.run(MONTH)["error"]["code"] == 6
    assert index["meta"]["latest_data"] == "2026-07"
    assert index["meta"]["retrieved_at"].endswith("Z") and index["meta"]["paging_complete"]
    result = read([*MONTH, "--title", "BOND grants"])
    assert result["meta"]["source_url"] == index["results"][0]["url"]
    pdf, excel = result["results"]
    assert pdf["release_date"] == "2026-07-01" and pdf["format"] == "pdf"
    assert excel["title"].endswith("[DATA]") and excel["format"] == "xlsx"
    assert read([*MONTH, "--title", "data"])["meta"]["matched"] == 1
    compact = JULY.replace("01/07/2026", "01072026")
    assert read(MONTH, [INDEX, compact])["results"] == result["results"]


def malformed_date():
    pages = [INDEX, (FIXTURES / "december.html").read_text(encoding="utf-8")]
    data = read(["--month", "2025-12"], pages)
    assert "error" not in data, data.get("error")
    known, unknown, conflict = data["results"]
    assert data["meta"]["latest_data"] == known["release_date"] == "2025-12-01"
    assert conflict["release_date"] == "2025-01-23" and "conflicts" in conflict["warning"]
    assert unknown["release_date"] is None and unknown["raw_date"] == "15/12/025"
    assert "unknown" in unknown["warning"] and "screen reading" in unknown["title"]


def archive_variants():
    for value in ("1102206", "11/092025", "3/10/32023"):
        data = read(MONTH, [INDEX, JULY.replace("01/07/2026", value, 1)])
        assert "error" not in data, data.get("error")
        bad, good = data["results"]
        assert bad["raw_date"] == value and bad["release_date"] is None and bad["warning"]
        assert bad["title"].startswith("A breakdown") and good["release_date"] == "2026-07-01"
    page = JULY.replace(".pdf", "..pdf").replace(".xlsx", ".xlsm").replace("01/07/2026 -", "1/07/2026")
    pdf, excel = read(MONTH, [INDEX, page])["results"]
    assert pdf["url"].endswith("..pdf") and pdf["release_date"] == "2026-07-01"
    assert excel["format"] == "xlsm" and excel["title"].startswith("A breakdown")
    typo = (FIXTURES / "february.html").read_text(encoding="utf-8")
    feb = read(["--month", "2018-02"], [INDEX, typo])
    assert feb["results"][0]["release_date"] == "2018-02-21"
    assert feb["results"][0]["title"] == "Wait times for appointments with W&I Case Managers"
    assert "Febraury" in feb["meta"]["heading_warning"]
    unknown = read(MONTH, [INDEX, JULY.replace("01/07/2026 - ", "", 1)])
    assert unknown["results"][0]["warning"] and unknown["results"][0]["release_date"] is None
    reordered = JULY.replace('<a href=', '<a class="file" href=', 1)
    assert read(MONTH, [INDEX, reordered])["results"] == read(MONTH)["results"]
    for replacement in ('<a href="">', '<a>', '<a    >', '<a class="unavailable">', '<a data-href="file">'):
        missing = re.sub(r'<a href="[^"]+"\s*>', replacement, JULY, count=1)
        data = read(MONTH, [INDEX, missing])
        assert data["meta"]["partial"] and data["meta"]["skipped_count"] == 1
        assert "Bond Grants" in data["meta"]["skipped"][0]["label"]
        assert [row["format"] for row in data["results"]] == ["xlsx"]
        assert read([*MONTH, "--title", "missing"], [INDEX, missing])["error"]["code"] == 6
    for invalid in ("../", "%2e%2e/", "..%2f"):
        bad = JULY.replace("july/", "july/" + invalid, 1)
        assert read([*MONTH, "--title", "missing"], [INDEX, bad])["error"]["code"] == 6
        data = read(MONTH, [INDEX, bad])
        assert data["meta"]["partial"] and data["meta"]["skipped_count"] == 1
        assert data["meta"]["total_links"] == 2 and data["results"][0]["format"] == "xlsx"
        assert data["meta"]["skipped"][0]["link"] == 1


def hostile():
    for args in (["--title", "missing"], ["--month", "2026-13"], ["--month", "2027-01"],
                 [*MONTH, "--title", "not present"]):
        assert read(args)["error"]["code"] == 2
    for bad in ("", JULY[:-10], JULY.replace("links pdf", "file pdf"), JULY.replace(".pdf", ".exe").replace(".xlsx", ".exe"),
                JULY.replace("July 2026", "March 2026"), JULY.replace("July 2026", "July 20260"),
                JULY.replace("</html>", "<a rel=next>Next</a></html>"),
                JULY.replace("</html>", '<a href="?page=2" rel="nofollow next">Next</a></html>'),
                JULY.replace("</html>", '<a rel="next">Next</a></html>')):
        result = read(MONTH, [INDEX, bad])
        assert result["results"] == [] and result["error"]["code"] == 6
    assert read([], [INDEX.replace('href="/', 'href="https://example.invalid/')])["error"]["code"] == 6
    for exc, code in ((cli.nzfetch.Blocked("blocked"), 4), (cli.nzfetch.FetchError("timeout"), 5),
                      (cli.nzfetch.RateLimited("429", retry_after="45"), 4)):
        result = read(MONTH, [INDEX, exc])
        assert result["error"]["code"] == code and not result["results"]
        if isinstance(exc, cli.nzfetch.RateLimited):
            assert result["error"]["retry_after"] == "45"


if __name__ == "__main__":
    assert cli.plain("Hawke’s Bāy 2026–27") == cli.plain("Hawkes Bay 2026-27") == "hawkes bay 2026 27"
    assert not cli.plain(" ’ ")
    fixtures()
    malformed_date()
    archive_variants()
    hostile()
    raise SystemExit(run_contract_test(SKILL))
