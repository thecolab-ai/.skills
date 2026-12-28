#!/usr/bin/env python3
"""Exercise the accepted undertakings parser, then make one live request."""
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

import cli


def fixtures():
    page = (Path(__file__).resolve().parents[1] / "tests/fixtures/accepted.html").read_text(encoding="utf-8")
    now = datetime(2026, 12, 23, tzinfo=timezone.utc)

    def query(name, body=page, at=now):
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(body.encode(), "text/html", cli.URL)):
            return cli.run([name, "--json"], at)

    data = query("spintel")
    assert data["meta"]["latest_data"] == "2026-12-16T05:50:01+11:00"
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_entries"] == 7
    assert data["meta"]["paging_finished"] and not data["meta"]["partial"]
    assert [(r["act"], r["listed_month"]) for r in data["results"]] == [
        ("Spam Act 2003", "2026-10"), ("Telecommunications Act 1997", "2026-01")]
    assert query("Southern  Phone")["results"][0]["note"] == "(as varied)"
    assert query("TPG Internet")["results"][0]["listed_month"] == "2020-07"
    assert query("no such listing")["error"]["code"] == 2
    assert query("  ")["error"]["code"] == 2
    for old, new in (("<li>", "<li hidden>"), ("<ul>", '<ul style="display: none">'),
                     ("<ul>", "<ul hidden>"), ("SpinTel Pty Ltd", "<del>SpinTel Pty Ltd</del>"),
                     ("<a href=", '<a aria-hidden="true" href=')):
        changed = query("SpinTel", page.replace(old, new, 1))
        assert changed["meta"]["partial"] and changed["meta"]["skipped_count"] == 1
        assert [r["listed_month"] for r in changed["results"]] == ["2026-01"]
    assert query("SpinTel", page.replace("+11:00", "+10:60"))["error"]["code"] == 6
    for replacement in ("SpinTel \ufffd Ltd", "SpinTel &#65533; Ltd"):
        damaged = page.replace("SpinTel Pty Ltd", replacement, 1)
        result = query("SpinTel", damaged)
        assert [r["listed_month"] for r in result["results"]] == ["2026-01"]
        assert result["meta"]["partial"] and result["meta"]["skipped"][0].startswith("Spam Act 2003 #1")
        assert query("Southern Phone", damaged)["meta"]["partial"]
    assert query("SpinTel", page.replace("Spam Act", "Spam \ufffd"))["error"]["code"] == 6
    broken = page.replace("/node/6347", "//invalid.example/")
    partial = query("SpinTel", broken)
    assert partial["meta"]["partial"] and partial["meta"]["skipped_count"] == 1
    assert "SpinTel" in partial["meta"]["skipped"][0] and partial["meta"]["total"] == 1
    assert query("unknown", broken)["error"]["code"] == 6
    for bad in ("", page[:-10], page.replace("Spam Act", "New Act"), page + '<a rel="next">',
                page.replace("</li>", "", 1), page.replace("16 December", "15 December")):
        assert query("SpinTel", bad)["error"]["code"] == 6
    assert query("SpinTel", at=now + timedelta(days=367))["meta"]["warning"]
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="45")
    for failure, code in [(limited, 4), (cli.nzfetch.Blocked("blocked"), 4), (cli.nzfetch.FetchError("down"), 5)]:
        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=failure):
            result = cli.run(["SpinTel"])
        assert result["error"]["code"] == code and not result["results"]
        if failure is limited:
            assert result["error"]["retry_after"] == "45"


def main():
    fixtures()
    print("[PASS] fixture ACMA list, partial data, provenance and failures")
    data = cli.run(["Telstra"])
    if "error" in data:
        error = data["error"]
        skip = error["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", error["message"])
        return 0 if skip else 1
    assert data["results"] and data["meta"]["total"] == len(data["results"])
    assert all("Telstra" in r["name"] and r["publication_url"].startswith("https://www.acma.gov.au/")
               for r in data["results"])
    print("[PASS] live", data["meta"]["total"], "matches,", data["meta"]["skipped_count"], "skipped")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
