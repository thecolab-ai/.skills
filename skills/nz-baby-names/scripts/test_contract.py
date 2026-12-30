#!/usr/bin/env python3
"""Offline checks for registration years, scope and catalogue errors."""
from datetime import datetime
from unittest.mock import patch

import cli
from smoke_test import RAW, ROOT, fixtures, page
from contract_test import run_contract_test


class Fixed(datetime):
    @classmethod
    def now(cls, tz=None):
        return cls(2026, 12, 23, tzinfo=tz)


def check(code, *args, html=None, raw=RAW, redirect=lambda url: url):
    def fetch(url, **kwargs):
        if url == cli.URL:
            if isinstance(html, Exception):
                raise html
            doc = page(len(raw)) if html is None else html
            return doc.encode(), "text/html", redirect(url)
        return raw, "text/csv", redirect(url)

    with patch.object(cli, "datetime", Fixed), patch.object(cli.time, "sleep"), \
            patch.object(cli.nzfetch, "fetch_bytes", side_effect=fetch):
        data = cli.lookup([*args, "--json"])
    assert data.get("error", {}).get("code", 0) == code, data.get("error")
    assert data["meta"]["retrieved_at"].endswith("Z") and "status" not in data
    if code:
        assert data["results"] == []
    return data


def checks():
    fixtures()
    with patch.object(Fixed, "now", return_value=datetime(2027, 5, 1, tzinfo=cli.NZ)):
        assert "over a year" in check(0)["meta"]["warning"]
    check(0, redirect=lambda url: url + "/")
    check(6, redirect=lambda url: url + "/other" if url == cli.URL else url)
    check(6, redirect=lambda url: url.replace(".csv", ".html"))
    data = check(0)
    assert data["meta"]["partial"] and data["meta"]["skipped_count"] == 1
    assert data["meta"]["latest_data"] == "2025-12-31" and data["meta"]["paging_complete"]
    assert [r["registrations"] for r in data["results"]] == [244, 179, 54, 34]
    assert [r["registrations"] for r in check(0, "--name", "noah", "--sex", "M")["results"]] == [244, 251, 269]
    variants = check(0, "--name", "MACKENZIE", "--year", "2023")
    assert [r["registrations"] for r in variants["results"]] == [79, 10]
    check(6, "--name", "unknown")
    for args in (("--name", " "), ("--year", "1899"), ("--year", "2026"),
                 ("--sex", "other"), ("--page", "2")):
        check(2, *args)
    for html in ("", page()[:-10], page().replace("2025", "2027"),
                 page().replace("CSV", "JSON"), page().replace("by/4.0", "by-nc/4.0")):
        check(6, html=html)
    check(6, raw=RAW[:-1], html=page())
    check(6, raw=RAW.replace(b"Year", b"Born"))
    check(6, raw=RAW.replace(b"1999", b"1998"))
    check(6, raw=b"Year,Sex,Name,Count")
    for damaged in (b"Isla,9", b"Isla,", b"Isl\x82,179", b"Isla,-1"):
        changed = check(0, raw=RAW.replace(b"Isla,179", damaged, 1))
        assert changed["meta"]["skipped_count"] == 2 and len(changed["results"]) == 3
    assert check(0, raw=RAW + b"2025,F,Isla,179\n")["meta"]["skipped_count"] == 3
    check(4, html=cli.nzfetch.Blocked("403"))
    assert check(4, html=cli.nzfetch.RateLimited("429", retry_after="15"))["error"]["retry_after"] == "15"
    check(5, html=cli.nzfetch.FetchError("timeout"))


def check_empty():
    check(6, raw=b"")
    check(6, raw=RAW.splitlines(keepends=True)[0])
    check(6, "--name", "unknown", raw=RAW + b"2024,F,,22\n")


if __name__ == "__main__":
    check_empty()
    assert cli.plain("Hawke’s Bay – Café") == cli.plain("Hawkes Bay - Cafe")
    assert cli.plain(" ’ ") == ""
    checks()
    raise SystemExit(run_contract_test(ROOT))
