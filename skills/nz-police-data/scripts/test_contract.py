#!/usr/bin/env python3
"""Deterministic repository contract and parser tests for nz-police-data."""
from __future__ import annotations

import io
import json
import sys
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

SKILL_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = SKILL_DIR.parents[1]
sys.path.insert(0, str(REPO_ROOT / "lib"))
sys.path.insert(0, str(SKILL_DIR / "scripts"))

from contract_test import run_contract_test  # noqa: E402
import cli  # noqa: E402
import police_data_catalog as pdc  # noqa: E402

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

    # SKILL.md accurately documents trend/area/demographics as unsupported exit 7.
    skill_md = (SKILL_DIR / "SKILL.md").read_text(encoding="utf-8")
    assert "exit `7`" in skill_md or "unsupported_operation" in skill_md


def main() -> int:
    rc = run_contract_test(SKILL_DIR)
    if rc != 0:
        return rc
    test_parse_catalog_does_not_unescape_before_link_parsing()
    test_parse_tableau_stops_at_query_and_angle_bracket()
    test_human_default_output_and_unsupported_exit_7()
    print("[PASS] nz-police-data catalog, tableau regex, human output, and docs contract tests")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
