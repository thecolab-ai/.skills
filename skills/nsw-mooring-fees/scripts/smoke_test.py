#!/usr/bin/env python3
"""Check NSW mooring fee areas and charge labels offline and live."""
from datetime import date
from pathlib import Path
from unittest.mock import patch

import cli


def check_fixtures():
    page = (Path(__file__).resolve().parents[1] / "tests/fixtures/moorings.html").read_text()
    now = date(2026, 12, 23)
    rows, m = cli.parse(page, now)
    assert m["latest_data"] == "2026-07-01" and not m["partial"]
    assert "nearest dollar" in m["private_renewal_notes"][-1]
    assert rows[0]["fees"][cli.AREAS[0]] == "$664" and rows[0]["item"] == "To & incl. 7m"
    assert rows[1]["fees"][cli.AREAS[2]] == "+ $113"
    assert rows[2]["table"] == "wait-list" and rows[2]["fees"][cli.AREAS[1]] == "$426"
    assert rows[4]["item"] == "Priority wait list" and rows[4]["fees"]["Amount"] == "$294"
    assert rows[5]["table"] == "commercial" and "vessels <5m" in rows[5]["item"]
    assert rows[-1]["fees"]["Amount"] == "$31"
    assert "stale" in cli.parse(page, date(2027, 8, 1))[1]["warning"]
    damaged = page.replace("Replacement mooring licence", "Replacement mooring lic\ufffdnc\ufffd")
    with patch.object(cli.nzfetch, "fetch_text", return_value=damaged):
        data = cli.lookup([])
        assert data["results"] == rows[:-1] and data["meta"]["partial"]
        assert data["meta"]["skipped_count"] == 1 and "other row 2" in data["meta"]["skipped"][0]
        assert cli.lookup(["private"])["results"] == rows[:2]
    for bad in (page.replace("applicable", "applic\ufffdble"), page.replace("High rate", "High r\ufffdte"),
                "", page[:-14], page.replace("Low rate area", "High rate area", 1),
                page.replace("Commercial mooring fees", "Other mooring fees"),
                page.replace("2026-07-01", "2099-01-01"), page.replace("GST", ""),
                page.replace("<main>", '<main rel="next">'), page.replace("</table>", "", 1)):
        try:
            cli.parse(bad, now)
        except ValueError:
            continue
        raise AssertionError("Damaged schedule accepted")
    assert cli.lookup(["invalid"])["error"]["code"] == 2
    for bad in (page.replace("+ $113", "$113"), page.replace("+ $113", ""),
                page.replace("<td>+ $113</td>", "")):
        parsed, info = cli.parse(bad, now)
        assert info["partial"] and info["skipped_count"] == 1 and parsed == rows[:1] + rows[2:]
    with patch.object(cli.nzfetch, "fetch_text", return_value=page.replace("$664", "")):
        assert cli.lookup(["wait-list"])["error"]["code"] == 6
        assert cli.lookup(["other"])["meta"]["skipped_count"] == 2
    for exc, code in [(cli.nzfetch.RateLimited("429", retry_after="30"), 4),
                      (cli.nzfetch.Blocked("403"), 4), (cli.nzfetch.FetchError("timeout"), 5)]:
        with patch.object(cli.nzfetch, "fetch_text", side_effect=exc):
            failure = cli.lookup([])
            assert failure["error"]["code"] == code and not failure["results"]
            if isinstance(exc, cli.nzfetch.RateLimited):
                assert failure["error"]["retry_after"] == "30"


def main():
    check_fixtures()
    print("[PASS] fixture: areas, wait lists, conditions, dates and outages")
    data = cli.lookup([])
    if "error" in data:
        if data["error"]["code"] in (4, 5):
            print("[SKIP] live", data["error"]["message"])
            return 0
        print("[FAIL] live", data["error"])
        return 1
    m = data["meta"]
    assert m["paging_complete"] and data["results"]
    print("[PASS] live", m["latest_data"], m["returned"], "items", m["skipped"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
