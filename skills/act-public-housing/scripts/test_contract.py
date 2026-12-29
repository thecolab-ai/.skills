#!/usr/bin/env python3
"""Check waiting list integrity, calendar dates and access errors offline."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import NOW, PAGE, check_fixture


class Clock(datetime):
    @classmethod
    def now(cls, tz=None):
        return NOW.astimezone(tz)


def invoke(*args, page=PAGE, expected=0, final=cli.URL):
    reply = page if isinstance(page, Exception) else (page.encode(), "text/html", final)
    with patch.object(cli, "datetime", Clock), patch.object(
            cli.nzfetch, "fetch_bytes", side_effect=[reply]), redirect_stdout(io.StringIO()) as out:
        code = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert code == expected, data
    assert data["meta"]["source_url"] == cli.URL and data["meta"]["retrieved_at"].endswith("Z")
    if expected:
        assert data["error"]["code"] == expected and not data["results"]
    return data


def main():
    audit = audit_skill(Path(__file__).resolve().parents[1])
    assert audit["ok"], audit
    check_fixture()
    data = invoke("--category", "high-needs")
    assert data["meta"]["paging_complete"] and data["meta"]["total"] == 6 and data["meta"]["matched"] == 2
    assert data["meta"]["applications_all_categories"]["transfer"] == 1102
    assert [r["average_days"] for r in data["results"]] == [1263, 1110]
    assert invoke(page=PAGE.replace("2026", "2024"))["meta"]["stale"]
    for value in ("", " ", "N/A"):
        page = PAGE.replace("207", value)
        partial = invoke(page=page)
        assert partial["results"][0]["average_days"] is None
        assert partial["results"][0]["approved_applications"] == 167
        selected = invoke("--category", "standard", page=page)
        assert selected["meta"]["partial"] and "Priority housing" in selected["meta"]["notice"]
        assert [r["average_days"] for r in selected["results"]] == [1882, 1618]
    assert invoke(page=PAGE.replace("207", "0"))["results"][0]["average_days"] == 0
    invoke("--category", "missing", expected=2)
    for spelling in ("High needs", "‘Hīgh–needs’", "HIGH-NEEDS"):
        assert invoke("--category", spelling)["results"] == data["results"]
    assert invoke("--category", "‘PRIORITY’")["results"][0]["approved_applications"] == 167
    invoke("--category", "’", expected=2)
    renamed = PAGE.replace("High needs housing", "Hīgh–needs housing")
    assert invoke("--category", "high-needs", page=renamed)["results"][0]["category"] == "high-needs"
    for final in (cli.URL + "?archived=1", "https://www.act.gov.au/"):
        invoke(final=final, expected=6)
    for old, new, skipped in (("1,535", "1,53", 1), ("Standard transfer", "Priority transfer", 2),
                              ("<td>", "", 1), ("Standard housing", "Unknown housing", 1)):
        damaged = invoke(page=PAGE.replace(old, new, 1))
        meta = damaged["meta"]
        assert meta["partial"] and meta["skipped_count"] == len(meta["skipped"]) == skipped
        assert meta["total"] == 6 and meta["matched"] == len(damaged["results"]) == 6 - skipped
        assert "row" in meta["notice"] and "reconciliation" in meta["notice"]
    bad = PAGE.replace("1,535", "N/A")
    partial = invoke("--category", "standard", page=bad)
    assert [r["label"] for r in partial["results"]] == ["Standard transfer"]
    assert "Standard housing" in partial["meta"]["skipped"][0]
    invoke("--category", "standard", page=bad.replace("290", "N/A"), expected=6)
    invoke(page=bad.replace("3,642", "100"), expected=6)
    # A bad label must not hide a contradiction when all counts are legible.
    unknown = PAGE.replace("Standard housing", "Unknown housing")
    for wrong_total in ("3,641", "3,643"):
        invoke("--category", "priority", page=unknown.replace("3,642", wrong_total), expected=6)
    invoke(page=PAGE.replace("Standard transfer", "Priority transfer").replace("290", "291"), expected=6)
    invoke(page=PAGE.replace("</html>", '<link rel="prev"></html>'), expected=6)
    for old, new in (("3,642", "3,641"), ("1,102", "1,002"), ("(days)", "(months)"),
                     ("2026", "2027"), ("30 September", "30 November"),
                     ("</html>", '<a rel="next"></a></html>')):
        invoke(page=PAGE.replace(old, new, 1), expected=6)
    commented = PAGE.replace("<table", "<!--<table", 1).replace("</table>", "</table>-->", 1)
    for page in ("", PAGE[:-20], PAGE + PAGE, commented, PAGE + "<link rel = 'next'>"):
        invoke(page=page, expected=6)
    invoke(page=cli.nzfetch.Blocked("403"), expected=4)
    invoke(page=cli.nzfetch.FetchError("timeout"), expected=5)
    limited = invoke(page=cli.nzfetch.RateLimited("429", retry_after="120"), expected=4)
    assert limited["error"]["retry_after"] == "120"
    print(json.dumps(audit))


if __name__ == "__main__":
    raise SystemExit(main())
