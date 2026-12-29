#!/usr/bin/env python3
"""Offline repository and NSW election worker pay contracts."""
import json
from datetime import date
from unittest import TestCase
from unittest.mock import patch
import sys
from pathlib import Path

import cli
from smoke_test import PAGE, fixtures

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import audit_skill  # noqa: E402


def check_redirects():
    url = cli.PAGE
    with patch.object(cli.nzfetch, "fetch_bytes") as fetch:
        fetch.return_value = (b"page", "text/html", url.rstrip("/") + "/#top")
        assert cli.read_page(url) == "page"
        fetch.return_value = (b"page", "text/html", url + "/other")
        with TestCase().assertRaisesRegex(ValueError, "redirect"):
            cli.read_page(url)


def check_paging():
    page = PAGE.replace("</html>", '<a href="?page=2" rel = "nofollow next">More</a></html>')
    with patch.object(cli, "read_page", return_value=page):
        assert cli.lookup(["--role", "official"])["error"]["code"] == 6


def check_role_labels():
    for value in ("$42.20", "—", "&#8203;"):
        page = PAGE.replace("Election Official Early Voting", value)
        with patch.object(cli, "read_page", return_value=page):
            data = cli.lookup(["early"])
            assert len(data["results"]) == 1
            assert data["meta"]["skipped"][0]["role"] is None
            assert cli.lookup(["early", "--role", "official"])["error"]["code"] == 6


def check_roles():
    def search(*args, page=PAGE):
        with patch.object(cli, "read_page", return_value=page):
            return cli.lookup(list(args), today=date(2026, 12, 23))

    both = search("--role", "“Elēction–Official”")["results"]
    assert [r["section"] for r in both] == [cli.GROUPS["early"], cli.GROUPS["day"]]
    assert both[0]["package_conditions"] is None and "training fee" in both[1]["package_conditions"]
    assert search("DAY", "--role", "official")["results"] == both[1:]
    levels = PAGE.replace(">Election Official</p>", ">Voting Centre Manager 1</p>")
    row, = search("day", "--role", "Manager 1", page=levels)["results"]
    assert row["role"] == "Voting Centre Manager 1"
    levels = levels.replace("Manager 1</p>", "Manager 2-3</p>")
    assert search("--role", "Manager 2–3", page=levels)["results"][0]["role"].endswith("2-3")
    assert search("office", "--role", "official")["error"]["code"] == 2
    with patch.object(cli, "read_page") as read:
        assert cli.lookup(["--role", " “ ” "])["error"]["code"] == 2
        read.assert_not_called()
    broken = PAGE.replace("$42.20", "unknown", 1)
    remaining = search("--role", "official", page=broken)
    assert remaining["results"] == both[1:] and remaining["meta"]["skipped"][0]["role"] == both[0]["role"]
    assert search("early", "--role", "official", page=broken)["error"]["code"] == 6
    duplicate = PAGE.replace("Early Voting Centre Manager", "Election Official Early–Vōting")
    assert search(page=duplicate)["meta"]["skipped_count"] == 2


if __name__ == "__main__":
    check_paging()
    check_role_labels()
    check_roles()
    check_redirects()
    result = audit_skill(Path(__file__).resolve().parents[1])
    fixtures()
    print(json.dumps(result))
    raise SystemExit(0 if result["ok"] else 1)
