#!/usr/bin/env python3
"""Deterministic repository contract and parser tests for nz-police-data."""
from __future__ import annotations

import io
import json
import sys
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

SKILL_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = SKILL_DIR.parents[1]
sys.path.insert(0, str(REPO_ROOT / "lib"))
sys.path.insert(0, str(SKILL_DIR / "scripts"))

from contract_test import run_contract_test  # noqa: E402
import cli  # noqa: E402
import police_data_catalog as pdc  # noqa: E402
import police_statistics as ps  # noqa: E402

SOURCE = "https://www.police.govt.nz/about-us/publications-statistics/data-and-statistics/policedatanz"
STAMP = "2026-07-19T00:00:00Z"


def test_parse_catalog_does_not_unescape_before_link_parsing() -> None:
    html = (
        '<p>Example: &lt;a href="/about-us/publications-statistics/data-and-statistics/policedatanz/fake"&gt;Escaped&lt;/a&gt;</p>'
        '<a href = "/about-us/publications-statistics/data-and-statistics/policedatanz/victimisations-real?a=1&amp;b=2">Real &amp; Valid</a>'
    )
    rows = pdc.parse_catalog(html, SOURCE, STAMP)
    assert [r["id"] for r in rows] == ["victimisations-real"], rows
    assert rows[0]["title"] == "Real & Valid", rows[0]
    assert rows[0]["report_url"].endswith("victimisations-real?a=1&b=2"), rows[0]


def test_parse_tableau_stops_at_query_and_angle_bracket() -> None:
    t1 = pdc.parse_tableau(
        '<iframe src="https://public.tableau.com/views/Victimisations/Summary?:embed=y&:showVizHome=no">',
        SOURCE + "/v",
        STAMP,
    )
    assert t1["workbook"] == "Victimisations" and t1["view"] == "Summary", t1
    assert t1["tableau_url"] == "https://public.tableau.com/views/Victimisations/Summary", t1

    t2 = pdc.parse_tableau(
        "<a href=https://public.tableau.com/views/Proceedings/Monthly>Open</a>",
        SOURCE + "/p",
        STAMP,
    )
    assert t2["workbook"] == "Proceedings" and t2["view"] == "Monthly", t2

    # Neighbouring valid HTML-encoded static/images fixture still works.
    fx = (SKILL_DIR / "tests" / "fixtures" / "report.html").read_text(encoding="utf-8")
    t3 = pdc.parse_tableau(fx, SOURCE + "/v", STAMP)
    assert t3["workbook"] == "Victimisations" and t3["view"] == "Summary", t3


def test_human_default_output_and_unsupported_exit_7() -> None:
    catalog_html = (SKILL_DIR / "tests" / "fixtures" / "catalog.html").read_text(encoding="utf-8")
    report_html = (SKILL_DIR / "tests" / "fixtures" / "report.html").read_text(encoding="utf-8")

    def fake_fetch(url: str, **kwargs):
        return catalog_html if url == SOURCE else report_html

    out = io.StringIO()
    with mock.patch.object(cli.nzfetch, "fetch_text", side_effect=fake_fetch), \
            mock.patch.object(sys, "argv", ["cli.py", "datasets"]), redirect_stdout(out):
        rc = cli.main()
    assert rc == 0, rc
    text = out.getvalue()
    assert not text.lstrip().startswith("["), f"default output should be human text, got JSON: {text!r}"
    assert "Police Data NZ (datasets): 2 report(s)" in text, text
    assert "Victimisations (demographics)" in text, text

    # --json returns envelope JSON.
    out_json = io.StringIO()
    with mock.patch.object(cli.nzfetch, "fetch_text", side_effect=fake_fetch), \
            mock.patch.object(sys, "argv", ["cli.py", "datasets", "--json"]), redirect_stdout(out_json):
        rc = cli.main()
    assert rc == 0
    payload = json.loads(out_json.getvalue())
    assert payload["ok"] is True and len(payload["data"]) == 2

    # The workbook with a tested export points at the command that reads it.
    assert payload["data"][0]["tableau"]["row_command"] == "area NAME --measure victimisations"

    # Demographics still has no tested export and says so.
    err = io.StringIO()
    with mock.patch.object(sys, "argv", ["cli.py", "demographics", "--measure", "age"]), redirect_stderr(err):
        assert cli.main() == 7
    assert "unsupported_operation" in err.getvalue()


FIXTURES = SKILL_DIR / "tests" / "fixtures"
SETTINGS = json.dumps({"allowDataAccess": True, "lastPublishDate": 1797545553130})


def fixture(name: str) -> str:
    return (FIXTURES / name).read_text(encoding="utf-8")


def police(table1: str | None = None, northland: str | None = None, settings: str = SETTINGS):
    """Stands in for public.tableau.com with exports captured on 2026-12-22 (CC BY 4.0)."""
    def fetch(url: str, **_kw) -> str:
        if "/single_workbook/" in url:
            return settings
        if "Table1.csv" in url:
            assert "District" not in url, "Table1 must be fetched without a filter"
            return table1 or fixture("victimisations-table1.csv")
        if url.endswith("&Police%20District=Northland"):
            return northland or fixture("victimisations-table2-northland.csv")
        assert url.endswith("showVizHome=no"), url
        return fixture("victimisations-table2.csv")
    return fetch


def run(*argv: str, **source) -> tuple[int, dict]:
    out, err = io.StringIO(), io.StringIO()
    with mock.patch.object(cli.nzfetch, "fetch_text", side_effect=police(**source)), \
            mock.patch.object(sys, "argv", ["cli.py", *argv, "--json"]), \
            redirect_stdout(out), redirect_stderr(err):
        rc = cli.main()
    return rc, json.loads(out.getvalue() or err.getvalue())


# The default sleep is bound at import, so tests replace it where it is used.
ps.statistics.__kwdefaults__["sleep"] = lambda _seconds: None


def test_area_returns_real_numbers() -> None:
    """Regression: `area` used to exit 7 without any statistics."""
    rc, p = run("area", "northland")
    assert rc == 0, p
    rows = {r["period"]: r for r in p["data"]["rows"]}
    assert rows["2025"]["count"] == 14476 and rows["2025"]["coverage"] == "full year"
    assert rows["2026"]["coverage"] == "part year to date" and "part year" in rows["2018"]["coverage"]
    from datetime import datetime, timezone
    published = datetime(2026, 12, 17, tzinfo=timezone.utc)
    assert ps.staleness(published, datetime(2027, 1, 30, tzinfo=timezone.utc)) is None
    assert "days ago" in ps.staleness(published, datetime(2027, 6, 1, tzinfo=timezone.utc))
    assert "All" not in rows and p["data"]["workbook_published"] == "2026-12-17"
    for name in ("Waitemat\u0101", "waitemata police district", "Counties Manukau"):
        assert run("area", name, "--year", "2025")[0] == 0, name
    rc, p = run("area", "New Zealand", "--year", "2025")
    assert rc == 0 and [r["count"] for r in p["data"]["rows"]] == [359718], "the 'All' row, not a sum of rows"


def test_trend_and_breakdown() -> None:
    rc, p = run("trend", "--offence", "assault", "--area", "Northland")
    assert rc == 0, p
    assert {r["period"]: r["count"] for r in p["data"]["rows"]}["2019"] == 2059
    rc, p = run("area", "Northland", "--breakdown", "--year", "2019")
    *parts, total = p["data"]["rows"]
    assert total["category"].startswith("Total") and total["count"] == 11075 == sum(r["count"] for r in parts)
    assert p["data"]["total_check"]
    rc, p = run("area", "Northland", "--limit", "2")
    assert rc == 0 and p["data"]["rows_omitted"] == 7 and any("PARTIAL" in w for w in p["warnings"])


def test_ignored_filter_is_caught() -> None:
    """Tableau answers an unknown filter with national figures and status 200."""
    national = fixture("victimisations-table2.csv")
    rc, p = run("trend", "--offence", "assault", "--area", "Northland", northland=national)
    assert rc == 6 and "did not apply" in p["message"], p


def test_bad_input_and_changed_exports_fail_closed() -> None:
    for argv, message in (
        (["area", "Narnia"], "unknown police district"),
        (["area", "Auckland City", "--year", "1999"], "Available years"),
        (["area", "Auckland", "--year", "2025"], "Similar: Auckland City. Available:"),
        (["area", "an"], "unknown police district"),
        (["trend", "--offence", "arson"], "unknown offence"),
    ):
        rc, p = run(*argv)
        assert rc == 2 and message in p["message"], (argv, p)
    good = fixture("victimisations-table1.csv")
    lines = good.splitlines(keepends=True)
    for bad in (
        "\n",  # a wrong filter value returns an empty file
        "<html>challenge</html>",
        good.replace("Police District,", "District,"),
        good.replace('"14,476"', "S"),
        "".join(line for line in lines if not line.startswith("Canterbury")),  # truncated
    ):
        rc, p = run("area", "Northland", table1=bad)
        assert rc == 6 and p["error"] == "schema_failure", (bad[:40], p)
    rc, p = run("area", "Northland", settings=json.dumps({"allowDataAccess": False, "lastPublishDate": 1}))
    assert rc == 7 and "turned off" in p["message"]


def main() -> int:
    rc = run_contract_test(SKILL_DIR)
    if rc != 0:
        return rc
    test_parse_catalog_does_not_unescape_before_link_parsing()
    test_parse_tableau_stops_at_query_and_angle_bracket()
    test_human_default_output_and_unsupported_exit_7()
    test_area_returns_real_numbers()
    test_trend_and_breakdown()
    test_ignored_filter_is_caught()
    test_bad_input_and_changed_exports_fail_closed()
    print("[PASS] nz-police-data catalogue, statistics export, filter check and human output tests")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
