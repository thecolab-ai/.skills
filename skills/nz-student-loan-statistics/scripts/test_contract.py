#!/usr/bin/env python3
"""Offline quarter selection, table damage and error handling."""
from datetime import datetime
import io
from unittest.mock import patch
import zipfile

import cli
from smoke_test import ROOT, PAGE, RAW, fixtures
from contract_test import run_contract_test


class Fixed(datetime):
    @classmethod
    def now(cls, tz=None):
        return cls(2026, 12, 23, tzinfo=tz)


def change(part, old, new):
    modified = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(RAW)) as src, zipfile.ZipFile(modified, "w") as out:
        for path in src.namelist():
            content = src.read(path)
            if path.endswith(part + ".xml"):
                assert old in content
                content = content.replace(old, new)
            out.writestr(path, content)
    return modified.getvalue()


def check(code, *args, page=PAGE, raw=RAW):
    def fetch(url, **kwargs):
        if url == cli.URL:
            if isinstance(page, Exception):
                raise page
            return page.encode(), "text/html", url
        return raw, "xlsx", url

    with patch.object(cli, "datetime", Fixed), \
            patch.object(cli.nzfetch, "fetch_bytes", side_effect=fetch):
        data = cli.lookup([*args, "--json"])
    assert data.get("error", {}).get("code", 0) == code, data.get("error")
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"].startswith(cli.BASE)
    if code:
        assert data["results"] == []
    return data


def check_listing():
    for more in ("<a rel='next' href='?page=2'>More</a>", '<link rel=NEXT>', '<a rel="external Next">More</a>'):
        check(6, page=PAGE.replace("</html>", more + "</html>"))


def check_withdrawn():
    check(6, page=PAGE.replace("<a ", "<a hidden "))
    for start, end in (('<div style="display:none">', "</div>"), ("<del>", "</del>")):
        check(6, page=PAGE.replace("<a ", start + "<a ").replace("</a>", "</a>" + end))


def check_precision():
    raw = change("sheet6", b"0.95799999999999996", b"0.9585")
    assert check(0, "--details", raw=raw)["results"][-2]["nz_based"] == 95.9


def checks():
    check_listing()
    check_withdrawn()
    check_precision()
    for step in (0, 1):
        responses = [(PAGE.encode(), "text/html", cli.URL),
                     (RAW, "xlsx", cli.URL + "/redirect")]
        if step == 0:
            responses[0] = (PAGE.encode(), "text/html", cli.URL + "/redirect")
        with patch.object(cli, "datetime", Fixed), \
                patch.object(cli.nzfetch, "fetch_bytes", side_effect=responses) as fetch:
            result = cli.lookup(["--json"])
        assert fetch.call_count == step + 1
        assert result.get("error", {}).get("code") == 6 and "redirect" in result["error"]["message"]
    with patch.object(Fixed, "now", return_value=datetime(2028, 1, 1)):
        assert "200 days" in check(0)["meta"]["note"]
    fixtures()
    details = check(0, "--details")
    assert details["meta"]["returned"] == details["meta"]["total"] == 8 and not details["meta"]["partial"]
    rate, overdue = details["results"][-2:]
    assert rate == dict(measure="compliance", unit="percent", nz_based=95.8, overseas_based=24.4, all=82.8)
    assert overdue["unit"] == "NZD" and overdue["overseas_based"]["assessed"] == 1333741574.47
    assert overdue["all"] == dict(assessed=1435181226.87, penalties_and_interest=1315832889.95, total=2751014116.82)
    march = check(0, "--details", "--quarter", "2024-03-31")
    assert march["results"][-2]["all"] == 82.7 and march["results"][-1]["all"]["total"] == 2307923818
    assert any("overdue_detail" in w for w in march["meta"]["warnings"])
    for part, old, new, key in [
            ("sheet6", b"0.95799999999999996", b"1.2", "compliance"),
            ("styles", b"0.0%", b"0", "compliance"),
            ("styles", b"0.00,,,", b"0.00", "overdue_detail"),
            ("sharedStrings", b"Combined ($b)", b"Combined ($m)", "overdue_detail")]:
        broken = check(0, "--details", raw=change(part, old, new))["meta"]
        assert broken["returned"] == 7 and broken["skipped_count"] == 1 and broken["skipped"][0]["measure"] == key
    changed = check(0, "--details", raw=change("sheet9", b"2751014116", b"2751014117"))
    assert any("between tables" in w for w in changed["meta"]["warnings"])
    assert not check(0)["meta"]["partial"]
    old = check(0, "--quarter", "2024-03-31")
    assert old["meta"]["quarter_ended"] == "2024-03-31" and old["meta"]["latest_data"] == "2026-09-30"
    assert old["meta"]["partial"] and len(old["meta"]["warnings"]) == 2
    for q in ("", "unknown", "2026-07-31", "2026-06-01", "2026-12-31", "2012-06-30"):
        check(2, "--quarter", q)
    check(2, "--page", "2")
    check(6, "--quarter", "2025-03-31")
    for p in ("", PAGE[:-10], PAGE.replace("2026", "2024"), PAGE.replace("2026", "2027"),
              PAGE.replace(".xlsx", ".csv"), PAGE.replace("30 September", "29 September")):
        check(6, page=p)
    check(6, raw=RAW[:-30])
    check(6, raw=b"")
    check(6, raw=change("workbook", b"<sheets>", b'<workbookPr date1904="1"/><sheets>'))
    for part, old, new, key in [
            ("sheet2", b"508023", b"bad", "borrowers"),
            ("sheet2", b"B63", b"E63", "borrowers"),
            ("sheet2", b"46266", b"45352", "borrowers"),
            ("sheet2", b'<row r="63"', b'<row hidden="1" r="63"', "borrowers"),
            ("sheet4", b"18831.23", b"-10", "median_balance"),
            ("sheet3", b"12318251885.77", b"", "nominal_balance"),
            ("sharedStrings", b"Total repayments directly", b"Changed", "repayments")]:
        result = check(0, raw=change(part, old, new))
        assert result["meta"]["partial"] and result["meta"]["returned"] == 5
        assert result["meta"]["skipped"][0]["measure"] == key
    assert check(0, raw=change("styles", b"0.0,,", b"0.0"))["meta"]["skipped"][0]["measure"] == "repayments"
    check(4, page=cli.nzfetch.Blocked("403"))
    assert check(4, page=cli.nzfetch.RateLimited("429", retry_after="15"))["error"]["retry_after"] == "15"
    check(5, page=cli.nzfetch.FetchError("timeout"))


if __name__ == "__main__":
    checks()
    raise SystemExit(run_contract_test(ROOT))
