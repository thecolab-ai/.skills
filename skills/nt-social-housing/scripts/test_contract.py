#!/usr/bin/env python3
"""Exercise region matching, totals, dates and source failures offline."""
from contextlib import redirect_stdout
import io
import json
from unittest import TestCase
from unittest.mock import patch

import cli
from contract_test import run_contract_test
from smoke_test import PAGE, SKILL, fixture


def invoke(*args, page=PAGE, failure=None, code=0):
    with patch.object(cli, "fetch_page", return_value=page, side_effect=failure), redirect_stdout(io.StringIO()) as out:
        assert cli.main([*args, "--json"]) == code
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"] == cli.SOURCE and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return data


def checks():
    fixture()
    data = invoke("waits", "--region", "DARWIN")
    assert data["meta"]["matched_regions"] == 1 and data["meta"]["unit"] == "years"
    assert data["results"][0]["Priority"]["1 bedroom"] == "2-4"
    assert data["meta"]["paging_complete"] and "Current figures unknown" in data["meta"]["note"]
    applications = invoke("applications", "--region", "Darwin")
    assert applications["results"][0]["region"] == "Darwin region"
    assert applications["results"][0]["General"]["Total"] == 234
    totals = applications["meta"]["all_regions_totals"]
    assert totals["General"] == {"1 bedroom": 1200, "2 bedroom": 180, "≥3 bedroom": 24, "Total": 1404}
    assert totals["Priority"]["Total"] == 378 and "all_regions_totals" not in data["meta"]
    assert len(invoke("applications")["results"]) == 6
    with patch.object(cli, "fetch_page", return_value=PAGE.replace("10+", "-", 1)), \
            redirect_stdout(io.StringIO()) as out:
        assert cli.main(["applications", "--region", "Darwin"]) == 0
    assert "Published total (all urban regions)" in out.getvalue() and "Total: 1404" in out.getvalue()
    assert "Skipped 1: waits: Darwin/Casuarina" in out.getvalue()
    for page in (PAGE.replace("10+", "-", 1), PAGE.replace("2-4", "4-2", 1)):
        partial = invoke("waits", page=page)
        assert len(partial["results"]) == 5 and partial["meta"]["skipped_count"] == 1
        assert partial["meta"]["skipped"] == ["waits: Darwin/Casuarina"]
        invoke("waits", "--region", "Darwin", page=page, code=6)
    for page in (PAGE.replace("234", "233", 1), PAGE.replace("<td>30</td>", "", 1),
                 PAGE.replace(">200<", ">unknown<", 1)):
        partial = invoke("applications", page=page)
        assert len(partial["results"]) == 5 and partial["meta"]["skipped"] == ["applications: Darwin region"]
        assert "all_regions_totals" not in partial["meta"]
    unnamed = invoke("waits", page=PAGE.replace(">Katherine<", "><", 1))
    assert len(unnamed["results"]) == 5 and unnamed["meta"]["skipped"] == ["waits: row 3 (missing region)"]
    bad_total = invoke("applications", page=PAGE.replace("1,404", "1,405"))
    assert bad_total["meta"]["skipped"] == ["applications: Total"] and len(bad_total["results"]) == 6
    assert "all_regions_totals" not in bad_total["meta"]
    invoke("applications", "--region", "Casuarina", code=2)
    invoke("waits", "--region", " ", code=2)
    invoke("other", code=2)
    for page in ("", PAGE[:-20], PAGE.replace("</html>", '<a rel="nofollow NEXT" href="?page=2">More</a></html>'),
                 PAGE.replace("</html>", '<a rel="next"></html>'),
                 PAGE.replace("2026", "2099"), PAGE.replace("2026", "2024", 1),
                 PAGE.replace("years", "months"), PAGE.replace("General wait times", "Priority wait times"),
                 PAGE.replace("10+", "-"), PAGE.replace("2-4", "4-2"), PAGE.replace("1,404", "1,405").replace("1,200", "1,201"),
                 PAGE.replace("234", "233"), PAGE.replace("Katherine", "Elsewhere"),
                 PAGE.replace("excludes", "includes")):
        invoke("waits", page=page, code=6)
    invoke("waits", failure=cli.nzfetch.Blocked("403"), code=4)
    invoke("waits", failure=cli.nzfetch.FetchError("timeout"), code=5)
    limited = invoke("waits", failure=cli.nzfetch.RateLimited("429", retry_after="20"), code=4)
    assert limited["error"]["retry_after"] == "20"


def check_missing_cell():
    for kind, name in (("waits", "Darwin/Casuarina"), ("applications", "Darwin region")):
        page = PAGE.replace(f"<td>{name}</td>", "")
        data = invoke(kind, page=page)
        assert data["meta"]["skipped"] == [f"{kind}: row 1 (missing region)"]
        assert "all_regions_totals" not in data["meta"]
        assert len(data["results"]) == 5
        invoke(kind, "--region", "Darwin", page=page, code=6)


def check_partial_count():
    partial = invoke("waits", page=PAGE.replace("10+", "-", 1))
    assert partial["meta"]["matched_regions"] == 5 and partial["meta"]["total_regions"] == 6


def check_redirects():
    url = cli.SOURCE
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(b"page", "text/html", url + "/")):
        assert cli.fetch_page(url) == "page"
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(b"page", "text/html", url.rsplit("/", 1)[0])):
        with TestCase().assertRaises(ValueError):
            cli.fetch_page(url)


if __name__ == "__main__":
    check_redirects()
    import cli
    assert cli.plain("Hawke’s Bāy–2026") == cli.plain("Hawkes Bay 2026")
    assert cli.plain(" \u200b’ ") == ""

    checks()
    check_missing_cell()
    check_partial_count()
    raise SystemExit(run_contract_test(SKILL))
