#!/usr/bin/env python3
"""Offline repository and NSW donations contracts."""
import json
from contextlib import redirect_stdout
from io import StringIO
from unittest import TestCase
from unittest.mock import patch
import sys
from pathlib import Path

import cli
from smoke_test import PAGE, fixtures

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import audit_skill  # noqa: E402


def check_redirects():
    url = cli.INDEX
    with patch.object(cli.nzfetch, "fetch_bytes") as fetch:
        fetch.return_value = (b"page", "text/html", url.rstrip("/") + "/#top")
        assert cli.read_page(url) == "page"
        fetch.return_value = (b"page", "text/html", url + "/other")
        with TestCase().assertRaisesRegex(ValueError, "redirect"):
            cli.read_page(url)


def check_paging():
    page = PAGE.replace("</html>", '<a href="?page=2" rel = "nofollow next">More</a></html>')
    with patch.object(cli, "fetch", return_value=page):
        assert cli.lookup(["--all"])["error"]["code"] == 6


def check_interstate():
    # Even a reconciling table cannot have a positive sum for zero donations.
    page = PAGE.replace("157, 41", "157, 0").replace(">212<", ">171<")
    with patch.object(cli, "fetch", return_value=page):
        data = cli.lookup(["--all"])
        assert data["meta"]["skipped"] == ["Interstate"]
        assert len(data["results"]) == 3
        assert cli.lookup(["Interstate"])["error"]["code"] == 6


def check_malformed_amount():
    page = PAGE.replace("103488.12", "1e10000000000000000000")
    with patch.object(cli, "fetch", return_value=page):
        data = cli.lookup(["--all"])
        assert len(data["results"]) == 3 and data["meta"]["skipped"] == ["Interstate"]
        assert cli.lookup(["Interstate"])["error"]["code"] == 6


def check_locations():
    with patch.object(cli, "fetch", return_value=PAGE):
        data = cli.lookup(["--all", "--json"])
        assert data["meta"]["returned"] == data["meta"]["total"] == 4
        assert {r["donor_location"] for r in data["results"]} == {"Sydney", "Albury", "Clarence", "Interstate"}
        assert cli.lookup(["Sydney", "--all"])["error"]["code"] == 2
        assert cli.lookup([])["error"]["code"] == 2
        out = StringIO()
        with redirect_stdout(out):
            assert cli.main(["--all"]) == 0
        assert "212 donations, AUD 598274.76" in out.getvalue()
        assert "Clarence 0 donations, AUD 0.00 average AUD 0.00 (map only)" in out.getvalue()
        assert "Interstate 41 donations, AUD 103488.12 average AUD unknown (table only)" in out.getvalue()
    for bad in (PAGE.replace("463.57", ""), PAGE.replace("463.57", "490.00"),
                PAGE.replace("Donations: 14", "Donations: " + "9" * 5000)):
        with patch.object(cli, "fetch", return_value=bad):
            data = cli.lookup(["Sydney"])
            assert data["meta"]["skipped"] == ["Albury"] and data["meta"]["skipped_count"] == 1
            assert cli.lookup(["Albury"])["error"]["code"] == 6
    variant = PAGE.replace("Sydney", "Hāwke’s–Bay", 1).replace("Sydney", "Hawkes Bay")
    with patch.object(cli, "fetch", return_value=variant):
        row, = cli.lookup(["Hawke's Bay"])["results"]
        assert row["donor_location"] == "Hāwke’s–Bay" and row["in_table"] and row["on_map"]


if __name__ == "__main__":
    check_paging()
    check_interstate()
    check_malformed_amount()
    check_locations()
    check_redirects()
    assert cli.plain("Hawke’s  Bāy 2026–27") == cli.plain("Hawke's Bay 2026-27") == "hawkes bay 2026 27"
    assert cli.plain(" ’ ") == ""
    result = audit_skill(Path(__file__).resolve().parents[1])
    fixtures()
    print(json.dumps(result))
    raise SystemExit(0 if result["ok"] else 1)
