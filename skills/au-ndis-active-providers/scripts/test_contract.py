#!/usr/bin/env python3
"""Offline tests for NDIA provider counts and failures."""
import json
from datetime import date
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import DATA, SAMPLE, check, fixture
from contract_test import run_contract_test


def tests():
    header = DATA.splitlines(keepends=True)[0]
    index = SAMPLE["index"].replace("3.9MB", f"{len(header)/1048576:.8f}MB")
    assert fixture(page=index, body=header)["error"]["code"] == 6
    assert fixture(body=header)["error"]["code"] == 6
    assert fixture(page=index + "<a rel='next'>", body=header)["error"]["code"] == 6
    check()
    for argv in [("--quarter", "2026-10"), ("--quarter", "2026-06"), ("--age", " "),
                 ("--state", "missing"), ("--support", "allx"), ("--page", "2")]:
        result = fixture(*argv)
        assert not result["results"] and result["error"]["code"] == 2
    assert fixture("--quarter", "2026-09", today=date(2027, 5, 1))["results"]
    assert "183 days" in fixture(today=date(2027, 5, 1))["meta"]["warning"]
    for day in (date(2026, 9, 29),):
        assert fixture(today=day)["error"]["code"] == 6
    page = SAMPLE["index"]
    paged = page.replace("</html>", '<a href="?page=2" rel = "next">More</a></html>')
    assert fixture(page=paged)["error"]["code"] == 6
    for html in ("", page[:-10], page + '<a rel="next">', page.replace("4621", "abc"),
                 page.replace("September", "June", 1), page.replace("3.9MB", "4MB")):
        assert fixture(page=html)["error"]["code"] == 6
    for data in (b"", DATA[:-1], DATA.replace(b"PrvdrCnt", b"Count"), DATA.replace(b"SEP", b"JUN", 1),
                 DATA.replace(b"11083", b"00000"), DATA.replace(b"11083", b"1")):
        assert fixture(body=data)["error"]["code"] == 6
    # Truncate on a row boundary inside the file size tolerance.
    body = DATA[:DATA.rfind(b"30SEP2026")]
    assert len(body) > 0.9 * len(DATA) and body.endswith(b"\n")
    assert fixture("--state", "WA", body=body)["error"]["code"] == 6
    assert fixture("--state", "WA", "--district", "Wheat Belt", "--disability", "Visual Impairment",
                   "--age", "65+", "--support", "Capital", body=body)["error"]["code"] == 6
    result = fixture("--state", "SA", "--district", "Wheat Belt")
    assert result["error"]["code"] == 2 and "unknown" in result["error"]["message"]
    for exc, code in [(cli.nzfetch.RateLimited("HTTP 429", retry_after="20"), 4),
                      (cli.nzfetch.Blocked("403"), 4), (cli.nzfetch.FetchError("timeout"), 5)]:
        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=exc):
            reply = cli.lookup([])
        assert reply["error"]["code"] == code and not reply["results"]
        if exc.retry_after:
            assert reply["error"]["retry_after"] == "20"


def check_national():
    for bad in (DATA.replace(b"11083", b"00000"), DATA.replace(b"SEP", b"JUN", 1)):
        assert fixture("--state", "WA", body=bad).get("error", {}).get("code") == 6


def check_blank_tail():
    truncated = DATA[:DATA.rfind(b"30SEP2026")] + b"\n"
    assert fixture("--state", "WA", body=truncated).get("error", {}).get("code") == 6


def check_page_two():
    paged = SAMPLE["index"].replace("</html>", '<a href="?page=2" rel="nofollow next">More</a></html>')
    assert fixture(page=paged).get("error", {}).get("code") == 6


def check_groups():
    for age in ("35–44", "35 - 44", "35‑44"):
        row, = fixture("--age", age, "--state", "Sōuth Australia")["results"]
        assert row["age"] == "35 to 44" and row["active_providers"] == 79
    rows = fixture("--breakdown", "support")["results"]
    assert [(r["support"], r["active_providers"]) for r in rows] == [("Core", 79), ("Capital", 11004)]
    assert all(r["age"] == r["state"] == "ALL" for r in rows)
    row, = fixture("--state", "WA", "--breakdown", "district")["results"]
    assert row["district"] == "Wheat Belt" and row["age"] == "ALL"
    assert fixture("--support", "Core", "--breakdown", "support")["error"]["code"] == 2
    assert fixture("--support", " ’ ")["error"]["message"] == "Supply nonblank filters"


def check_partial():
    last = DATA.splitlines(keepends=True)[-1]
    exact = ("--state", "WA", "--district", "Wheat Belt", "--disability", "Visual Impairment",
             "--age", "65+", "--support", "Capital")
    for body, n in [(DATA.replace(last, last.replace(b"11004", b"n/a")), 1),
                    (DATA + last.replace(b"11004", b"13"), 2)]:
        result = fixture("--state", "SA", body=body)
        assert result["results"][0]["active_providers"] == 79
        assert result["meta"]["skipped_count"] == n
        assert "Wheat Belt" in result["meta"]["skipped_records"][0]
        assert "Wheat Belt" in result["meta"]["warning"]
        assert fixture(*exact, body=body)["error"]["code"] == 6
    malformed_copy = fixture(*exact, body=DATA + last.replace(b"11004", b"?"))
    assert malformed_copy["results"][0]["active_providers"] == 11004
    assert malformed_copy["meta"]["skipped_count"] == 1
    repeat = fixture(*exact, body=DATA + last)
    assert repeat["meta"]["skipped_count"] == 1 and len(repeat["results"]) == 1
    assert fixture(body=DATA.replace(last, b'"broken\n'))["meta"]["skipped_count"] == 1
    # Damage to an unrelated group cannot excuse missing coverage in WA.
    bad = DATA[:-len(last)].replace(b",79\n", b",??\n", 1)
    assert fixture(body=bad)["error"]["code"] == 6


def check_redirects():
    page = SAMPLE["index"].replace("3.9MB", f"{len(DATA)/1048576:.8f}MB").encode()
    listing = page, "", cli.SOURCE + "/"
    path = cli.ROOT + "/media/4621/download"
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=[listing, (DATA, "", path + "?attachment=")]):
        assert cli.lookup([])["results"][0]["active_providers"] == 11083
    for final in (path, path.replace("4621", "4576") + "?attachment"):
        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=[listing, (DATA, "", final)]):
            assert cli.lookup([])["error"]["code"] == 6


if __name__ == "__main__":
    check_national()
    check_blank_tail()
    check_page_two()
    check_redirects()
    check_groups()
    check_partial()
    assert cli.plain("Hawke’s Bay 2026–27") == cli.plain("Hawke's Bay 2026-27")
    assert cli.plain("Türkiye") == "turkiye" and not cli.plain(" ’ ")
    tests()
    print("[PASS] exact counts, dates, missing groups, invalid schema, network failures")
    raise SystemExit(run_contract_test(Path(__file__).resolve().parents[1]))
