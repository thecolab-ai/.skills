#!/usr/bin/env python3
"""Offline repository and NT waterfowl seasons contracts."""
import json
import sys
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

import cli
from smoke_test import fixtures, run, sample_page

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import audit_skill  # noqa: E402


def check_answers():
    page = sample_page().replace("Sample 1 Reserve", "Example Bay Coastal Reserve")
    with patch.object(cli, "fetch_page", return_value=page) as fetch:
        code, data = run("Exāmple–Bay Reserve")
        assert code == 0 and data["results"][0]["area"] == "Example Bay Coastal Reserve"
        fetch.return_value = page.replace("December", "July", 1)
        code, data = run("reserve")
        assert code == 0 and len(data["results"]) == 3
        assert data["meta"]["skipped_count"] == 1 and data["meta"]["skipped"] == ["Sample 0 Reserve"]
        assert run("Sample 0")[0] == 6
        fetch.return_value = page.replace("12 August", "32 August")
        code, data = run()
        assert code == 0 and len(data["results"]) == 4 and data["meta"]["skipped"] == ["Private land"]
        assert "32 August" not in data["meta"]["private_land"]
        fetch.return_value = page.replace("Bird 2", "").replace("October - 6am", "October - 6:77am")
        code, data = run()
        assert code == 0 and data["meta"]["skipped"] == ["October hours", "Species 2"]
        assert len(data["meta"]["monthly_hours"]) == 5 and len(data["meta"]["species"]) == 7
        assert "Skipped 2" in data["meta"]["warning"]
        fetch.return_value = page.replace("6am to", "13am to")
        assert run()[0] == 6
    at_close = cli.datetime(2026, 12, 2, 18, tzinfo=cli.ZONE)
    assert "warning" in cli.parse(page, at_close)[0][0]


def check_notice():
    page = sample_page().replace("Example season", "<style>.page-alert {color: red}</style>Example season")
    with patch.object(cli, "fetch_page", return_value=page):
        notice = run()[1]["meta"]["notice"]
        assert "page-alert" not in notice and "Example season" in notice


def check_partial_counts():
    page = sample_page().replace("12 August", "32 August").replace("Bird 2", "")
    with patch.object(cli, "fetch_page", return_value=page):
        meta = run()[1]["meta"]
        assert meta["returned"] == 4 and meta["total"] == 5 and meta["skipped_count"] == 2


def check_private_year():
    with patch.object(cli, "fetch_page", return_value=sample_page().replace("January 2027", "January 20270")):
        assert run("private")[0] == 6
        assert run("reserve")[1]["meta"]["skipped"] == ["Private land"]


def check_redirects():
    url = cli.URL
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(b"page", "text/html", url + "/")):
        assert cli.fetch_page(url) == "page"
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(b"page", "text/html", url.rsplit("/", 1)[0])):
        with TestCase().assertRaises(ValueError):
            cli.fetch_page(url)


if __name__ == "__main__":
    check_redirects()
    assert cli.plain("Hawke’s Bāy–2026") == cli.plain("Hawkes Bay 2026")
    assert cli.plain(" \u200b’ ") == ""

    result = audit_skill(Path(__file__).resolve().parents[1])
    fixtures()
    check_answers()
    check_notice()
    check_partial_counts()
    check_private_year()
    print(json.dumps(result))
    raise SystemExit(0 if result["ok"] else 1)
