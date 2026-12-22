#!/usr/bin/env python3
"""Deterministic repository contract test for this skill."""
import contextlib
import io
import json
import sys
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT / "lib"))

from contract_test import run_contract_test  # noqa: E402

import cli  # noqa: E402

FIXTURES = Path(__file__).resolve().parents[1] / "tests" / "fixtures"


def run_cli(argv, pages):
    """Run the CLI with trimmed real pages served by URL fragment."""

    def fake_fetch(url, **_):
        for fragment, name in pages.items():
            if fragment in url:
                return (FIXTURES / name).read_text(encoding="utf-8") if name.endswith(".html") else name
        raise cli.nzfetch.FetchError(f"HTTP 404 from {url}")

    out, err = io.StringIO(), io.StringIO()
    with mock.patch.object(cli.nzfetch, "fetch_text", side_effect=fake_fetch), mock.patch.object(
        sys, "argv", ["cli.py", *argv, "--json"]
    ), contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = cli.main()
    return code, json.loads(out.getvalue()) if out.getvalue() else {}, err.getvalue()


SEARCH = {"/search/SearchForm": "search-judicial-review.html", "/cases/": "case-information-page.html"}


def check_common_search_is_not_empty():
    code, data, err = run_cli(["search", "judicial review"], SEARCH)
    assert code == 0 and len(data["data"]) == 2, f"case-information hits were dropped: {data.get('data')} {err}"
    row = data["data"][1]
    assert row["record_type"] == "case_information" and row["citation"] is None, row
    assert row["case_name"] == "Tannadyce Investments Limited v Commissioner of Inland Revenue", row
    assert row["case_number"] == "SC 63/2010" and row["court"] == "NZSC", row
    assert row["decisions"][1]["citation"] == "[2011] NZSC 158", row["decisions"]
    assert data["coverage"]["site_total"] == 4365 and data["coverage"]["complete"] is False, data["coverage"]
    assert any("4365" in note for note in data["warnings"]), data["warnings"]


def check_empty_result_is_explained():
    # Nothing on the page shows the words, but the site claims thousands.
    code, data, _ = run_cli(["search", "wool scouring"], SEARCH)
    assert code == 0 and data["data"] == [], data
    assert any("does not mean no case exists" in note for note in data["warnings"]), data["warnings"]
    page = (FIXTURES / "search-judicial-review.html").read_text(encoding="utf-8")
    none = page[: page.index("<article")].replace("Found <strong>4365</strong> items matching", "No items were found matching")
    code, data, _ = run_cli(["search", "judicial review"], {"/search/": none})
    assert code == 0 and data["data"] == [] and data["coverage"]["complete"] is True, data
    for broken in (page.replace("Found", "Discovered"), page.replace("<article class=\"result", "<article class=\"hit")):
        code, data, err = run_cli(["search", "judicial review"], {"/search/": broken})
        assert code == 6 and not data and "source_schema_failure" in err, (code, data, err)


def check_a_judgment_on_the_page_read_is_found():
    for argv in (["citation", "[2011] NZSC 158"], ["citation", "2011 NZSC 158"], ["judgment", "[2011] NZSC 158"], ["search", "[2011] NZSC 158"],
                 ["judgment", "SC63/2010"], ["judgment", "SC 63/2010"]):
        code, data, err = run_cli(argv, SEARCH)
        assert code == 0 and "SC 63/2010" in [row.get("case_number") for row in data["data"]], (argv, data.get("data"), err)
    code, data, _ = run_cli(["citation", "[2011] NZSC 15"], SEARCH)
    assert data["data"] == [] and any("do not show that citation" in note for note in data["warnings"]), data["warnings"]


def check_clipped_or_unread_cases_are_not_complete():
    page = (FIXTURES / "search-judicial-review.html").read_text(encoding="utf-8")
    small = page.replace("4365", str(page.count("<article")))
    whole = {"/search/SearchForm": small, "/cases/": "case-information-page.html"}
    code, data, _ = run_cli(["search", "judicial review"], whole)
    assert code == 0 and data["coverage"]["complete"] is True, data["coverage"]
    code, data, _ = run_cli(["search", "judicial review", "--limit", "1"], whole)
    assert data["coverage"]["complete"] is False and any("Showing 1 of 2" in note for note in data["warnings"]), data["warnings"]
    code, data, _ = run_cli(["search", "Tannadyce tax"], {"/search/SearchForm": small})
    assert code == 0 and data["coverage"]["complete"] is False, data["coverage"]
    assert any("could not be read; they may match" in note for note in data["warnings"]), data["warnings"]
    assert not any("do not show" in note for note in data["warnings"]), data["warnings"]


def check_supreme_court_names():
    pages = {"start=10": "<div>later page failed</div>", "judgments-supreme": "judgments-supreme.html"}
    code, data, err = run_cli(["recent", "--court", "NZSC", "--limit", "2"], pages)
    names = [row["case_name"] for row in data["data"]]
    assert code == 0 and names == ["Re Example", "M (SC 1/2026) v Health New Zealand"], (names, err)
    assert data["coverage"]["complete"] is False, data["coverage"]


def check_skipped_judgment_on_an_earlier_page_leaves_recent_incomplete():
    first = (FIXTURES / "judgments-supreme.html").read_text(encoding="utf-8")
    last = first.split('            <div class="judgment">', 1)[0] + "</div>"
    last = last.replace("NZSC 196", "NZSC 179").replace("NZSC-196", "NZSC-179")
    pages = {"start=10": last, "judgments-supreme": first}
    code, data, err = run_cli(["recent", "--court", "NZSC", "--limit", "5"], pages)
    assert code == 0 and data["coverage"] == {"pages_read": 2, "complete": True, "returned": 3}, (data, err)
    pages["judgments-supreme"] = first.replace("17 December 2026", "Date pending")
    code, data, err = run_cli(["recent", "--court", "NZSC", "--limit", "5"], pages)
    assert code == 0 and len(data["data"]) == 2, (data, err)
    assert data["coverage"] == {"pages_read": 2, "complete": False, "returned": 2}, data
    assert any("1 judgment card(s)" in note and "could not be read" in note for note in data["warnings"]), data


def check_recent_deduplicates_overlapping_pages_before_limiting():
    first = (FIXTURES / "judgments-supreme.html").read_text(encoding="utf-8")
    overlap = first.split('            <div class="judgment">', 1)[0] + "</div>"
    pages = {"start=10": overlap, "judgments-supreme": first}
    args = ["recent", "--court", "NZSC", "--limit", "3"]
    code, data, err = run_cli(args, pages)
    assert code == 0, (data, err)
    assert [row["citation"] for row in data["data"]] == ["[2026] NZSC 196", "[2026] NZSC 180"], data
    assert data["coverage"] == {"pages_read": 2, "complete": False, "returned": 2}, data

    pages["start=10"] = overlap.replace("NZSC-196", "NZSC-196-copy") + (
        '<a class="pagination__link--next" href="?start=20">Next</a>'
    )
    pages = {"start=20": overlap.replace("NZSC 196", "NZSC 179").replace("NZSC-196", "NZSC-179"), **pages}
    code, data, err = run_cli(args, pages)
    assert code == 0, (data, err)
    assert [row["citation"] for row in data["data"]] == ["[2026] NZSC 196", "[2026] NZSC 180", "[2026] NZSC 179"], data
    assert data["coverage"] == {"pages_read": 3, "complete": False, "returned": 3}, data


if __name__ == "__main__":
    status = run_contract_test(Path(__file__).resolve().parents[1])
    for check in (check_common_search_is_not_empty, check_empty_result_is_explained, check_a_judgment_on_the_page_read_is_found,
                  check_clipped_or_unread_cases_are_not_complete, check_supreme_court_names,
                  check_skipped_judgment_on_an_earlier_page_leaves_recent_incomplete,
                  check_recent_deduplicates_overlapping_pages_before_limiting):
        try:
            check()
            print(f"[PASS] {check.__name__}")
        except Exception as exc:  # noqa: BLE001
            status = 1
            print(f"[FAIL] {check.__name__}: {type(exc).__name__}: {str(exc)[:300]}")
    raise SystemExit(status)
