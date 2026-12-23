#!/usr/bin/env python3
"""Offline tests for monthly report selection and lookup."""
from datetime import date
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import PAGE, TODAY, XML, book, check_fixture
from contract_test import run_contract_test


def query(*args, page=PAGE, data=None, today=TODAY):
    with patch.object(cli.nzfetch, "fetch_text", side_effect=[page]), \
            patch.object(cli.nzfetch, "fetch_bytes", return_value=(data or book(), "", "")), \
            patch.object(cli.time, "sleep"):
        return cli.read(args, today)


def checks():
    result = query("--venue", "golf club", "--suburb", "Ballarat", "--postcode", "3350", "--limit", "1")
    assert result["meta"]["latest_data"] == "2026-11-30"
    assert result["meta"]["truncated"] and result["meta"]["matched"] == 2
    assert result["meta"]["total"] == 3 and result["meta"]["returned"] == 1
    assert result["results"][0]["licence_number"] == "32101276"
    hit = query("--number", "32288531")
    assert hit["results"][0]["trading_as"] == "MELBOURNE CRICKET GROUND"
    assert set(hit["results"][0]) == {k for k, _ in cli.FIELDS.values()}
    for args in ([], ["--postcode", "99999"], ["--venue", "  "], ["--number", "xxx"],
                 ["--suburb", "nowhere"], ["--venue", "ballarat", "--postcode", "3002"]):
        assert query(*args)["error"]["code"] == 2
    for page in ("", PAGE[:-20], PAGE.replace(".xlsx", ".csv", 1), PAGE + '<a rel="next">'):
        assert query("--venue", "ballarat", page=page)["error"]["code"] == 6
    for today in (date(2027, 3, 1), date(2026, 11, 25)):
        assert query("--venue", "ballarat", today=today)["error"]["code"] == 6
    for payload in (b"not an xlsx", book()[:-50], book(XML[:-40]),
                    book(XML.replace(b"30/11/2026", b"31/10/2026")),
                    book(XML.replace(b"Trading Hours", b"Trading Days")),
                    book(XML.replace(b"36114328", b"32101276")),
                    book(XML.replace(b'<row r="9" />', b"")),
                    book(XML.replace(b'<row r="8">', b'<row r="10">'))):
        data = query("--postcode", "3350", "--limit", "1", data=payload)
        assert data["error"]["code"] == 6 and not data["results"]
    for exc, code in ((cli.nzfetch.RateLimited("HTTP 429", retry_after="45"), 4),
                      (cli.nzfetch.Blocked("challenge"), 4), (cli.nzfetch.FetchError("timeout"), 5)):
        data = query("--venue", "golf", page=exc)
        assert data["error"]["code"] == code and data["results"] == []
        if isinstance(exc, cli.nzfetch.RateLimited):
            assert data["error"]["retry_after"] == "45"


if __name__ == "__main__":
    check_fixture()
    checks()
    print("[PASS] Victorian licence snapshot, exact filters, duplicate and incomplete reports")
    raise SystemExit(run_contract_test(Path(__file__).resolve().parents[1]))
