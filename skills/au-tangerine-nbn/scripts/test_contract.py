#!/usr/bin/env python3
"""Offline repository and Tangerine NBN contracts."""
import json
import sys
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import fixtures, fixture_page, run

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import audit_skill  # noqa: E402


def check_redirects():
    url = cli.URL
    alternate = url[:-1] if url.endswith("/") else url + "/"
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(b"page", "text/html", alternate)):
        assert cli.fetch_text(url) == "page"
    for final in (url + "archive", url + "?page=2"):
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(b"page", "text/html", final)):
            try:
                cli.fetch_text(url)
            except ValueError as exc:
                assert "Redirect" in str(exc)
            else:
                raise AssertionError("Accepted a different listing")


def check_plans():
    banner = ("Test NBN just $45.00/mth for 2 months Then $70.00/mth ongoing.^ "
              "^New services only. Offer ends 28/02/21.")
    page = fixture_page()
    with patch.object(cli, "fetch_text") as fetch:
        fetch.return_value = banner + page
        code, doc = run("--plan", "300 / 30")
        assert not code and doc["results"][0]["plan"] == "Test"
        card = doc["results"][0]["card"]
        assert card["banner_condition"] == "New services only."
        assert (card["signup_start"], card["signup_end"]) == ("01/01/21", "28/02/21")
        assert run("--plan", "“300 / 30”")[0] == 0
        for invalid in ("30-0/30", "300/3 0", "300/-30", "300/30-"):
            assert run("--plan", invalid)[0] == 2, invalid
        for prefix in ("Ultra", "Other "):
            fetch.return_value = "<h2>" + prefix + banner + "</h2>" + page
            assert "banner_condition" not in run("--plan", "Test")[1]["results"][0]["card"]
        fetch.return_value = banner.replace("$45", "$46") + page
        assert "banner_condition" not in run("--plan", "“Tēst”")[1]["results"][0]["card"]
        fetch.return_value = page.replace("75/15", "unknown")
        code, doc = run()
        assert not code and doc["meta"]["skipped"] == ["Example"]
        assert doc["meta"]["total"] == 2 and doc["meta"]["returned"] == 1
        assert run("--plan", "Example")[0] == 6
        block = page[page.index('<div class="btn plan-btn'):page.index("</div></div>Add")] + "</div>"
        pair = page.replace("plans--1", "plans--2").replace(block, block + block.replace("Test", "Example"))
        fetch.return_value = pair.replace("45.00", "46.00", 1)
        code, doc = run()
        assert not code and doc["meta"]["skipped_count"] == doc["meta"]["priced_in_directory"] == 1
        assert doc["meta"]["skipped"] == ["Test price card"]
        first, second = doc["results"]
        assert first["card"] is None and "could not be verified" in first["warnings"][0]
        assert second["card"]["intro_monthly"] == "45.00"
        fetch.return_value = pair.replace("Test**", "Tēst**")
        assert run("--plan", "test")[1]["results"][0]["card"]["price_monthly"] == "70.00"


if __name__ == "__main__":
    check_plans()
    check_redirects()
    assert cli.plain("Hawke’s Bay – Café") == cli.plain("Hawkes Bay - Cafe")
    assert cli.plain("  ’ ") == ""
    result = audit_skill(Path(__file__).resolve().parents[1])
    fixtures()
    print(json.dumps(result))
    raise SystemExit(0 if result["ok"] else 1)
