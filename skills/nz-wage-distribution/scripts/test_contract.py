#!/usr/bin/env python3
"""Offline release, workbook, selection and failure checks."""
from datetime import datetime
from unittest.mock import patch

import cli
from smoke_test import ROOT, PAGE, TABLE, fixtures, book
from contract_test import run_contract_test

SHORT = PAGE.replace("2026 March year", "2002 March year").replace("26 Aug 2026", "26 Aug 2002")


class Fixed(datetime):
    @classmethod
    def now(cls, tz=None):
        return cls(2002, 12, 1, tzinfo=tz)


def check(code, table=TABLE, *args, page=SHORT):
    raw = book(table) if isinstance(table, str) else table
    def fetch(url, **kwargs):
        if url == cli.URL:
            if isinstance(page, Exception):
                raise page
            return page.encode(), "text/html", url
        return raw, "xlsx", url

    with patch.object(cli, "datetime", Fixed), \
            patch.object(cli.nzfetch, "fetch_bytes", side_effect=fetch):
        data = cli.lookup([*args, "--json"])
    assert data.get("error", {}).get("code", 0) == code, data
    assert data["meta"]["source_url"].startswith(cli.BASE) and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == []
    return data


def check_listing():
    for more in ("<a rel='next' href='?page=2'>More</a>", '<link rel=NEXT>', '<a rel="external Next">More</a>'):
        check(6, page=SHORT.replace("</html>", more + "</html>"))


def check_withdrawn():
    check(6, page=SHORT.replace("<a ", "<a hidden "))
    for start, end in (('<div style="display:none">', "</div>"), ("<del>", "</del>")):
        check(6, page=SHORT.replace("<a ", start + "<a ").replace("</a>", "</a>" + end))


def check_negative():
    for label in ("over -21000", "−20000 to 21000", "$20,000 to -21000"):
        check(2, TABLE, "--band", label)


def check_order():
    raw = (ROOT / "tests/fixtures/quantiles.xlsx").read_bytes()
    table = cli.workbook(raw)
    with patch.object(Fixed, "now", return_value=datetime(2026, 12, 27)), \
            patch.object(cli, "workbook", return_value=table):
        table[270][54] = "1000"  # Percentile 91 below decile 9
        check(6, raw, "--quantiles", page=PAGE)


def check_sums():
    raw = (ROOT / "tests/fixtures/quantiles.xlsx").read_bytes()
    table = cli.workbook(raw)
    with patch.object(Fixed, "now", return_value=datetime(2026, 12, 27)), \
            patch.object(cli, "workbook", return_value=table):
        table[264][55] = "1"
        meta = check(0, raw, "--quantiles", page=PAGE)["meta"]
        assert meta["partial"] and len(meta["warnings"]) == 2


def checks():
    check_listing()
    check_withdrawn()
    check_negative()
    check_order()
    check_sums()
    for step in (0, 1):
        responses = [(SHORT.encode(), "text/html", cli.URL),
                     (book(), "xlsx", cli.URL + "/redirect")]
        if step == 0:
            responses[0] = (SHORT.encode(), "text/html", cli.URL + "/redirect")
        with patch.object(cli, "datetime", Fixed), \
                patch.object(cli.nzfetch, "fetch_bytes", side_effect=responses) as fetch:
            result = cli.lookup(["--json"])
        assert fetch.call_count == step + 1
        assert result.get("error", {}).get("code") == 6 and "redirect" in result["error"]["message"]
    with patch.object(Fixed, "now", return_value=datetime(2028, 1, 1)):
        assert "600 days" in check(0)["meta"]["note"]
    fixtures()
    assert check(0, TABLE, "--band", "20k–21k")["results"][0]["band"] == "$20,000 - $21,000"
    assert check(0, TABLE, "--band", "over 21k")["results"][0]["band"] == "Over $21,000"
    assert cli.band_key("Over $1 million") == cli.band_key("Over 1000000")
    assert cli.band_key("Over $150k") == cli.band_key("Over $150,000")
    check(2, TABLE, "--band", "20k–22k")
    check(2, TABLE, "--band", "over 21k", "--quantiles")
    check(2, TABLE, "--quantiles")
    for label in ("$21,000 - $20,000", "unreadable"):
        table = cli.workbook(book())
        table[8][4] = label
        with patch.object(cli, "workbook", return_value=table):
            bad = check(0)["meta"]
            assert bad["returned"] == 2 and bad["skipped_count"] == 1 and label in bad["skipped"][0]
    table = cli.workbook(book())
    table[8][4] = "$20,000–$21,000"
    with patch.object(cli, "workbook", return_value=table):
        assert check(0, TABLE, "--band", "20000 to 21000")["results"][0]["individuals"] == 70
    bad_count = check(0, TABLE.replace(">70<", ">123456789012<"))["meta"]
    assert bad_count["skipped"] == ["$20,000 - $21,000"]
    raw = (ROOT / "tests/fixtures/quantiles.xlsx").read_bytes()
    with patch.object(Fixed, "now", return_value=datetime(2026, 12, 27)):
        data = check(0, raw, "--quantiles", page=PAGE)
        assert data["meta"]["returned"] == data["meta"]["total"] == 20
        assert data["results"][4]["upper_boundary_nzd"] == 61957.92
        assert data["results"][9]["upper_boundary_nzd"] is None
        assert data["results"][-1] == dict(group="percentile", number=100, upper_boundary_nzd=None,
                                           wage_salary_income_nzd_millions=13137.48487996)
        old = check(0, raw, "--quantiles", "--year", "2025", page=PAGE)
        assert old["results"][4]["upper_boundary_nzd"] == 59917.41
        table = cli.workbook(raw)
        with patch.object(cli, "workbook", return_value=table):
            table[242][54] = None
            unavailable = check(0, raw, "--quantiles", page=PAGE)["meta"]
            assert unavailable["published_total"] is None and unavailable["warnings"] and unavailable["partial"]
            table[259][54] = "NaN"
            bad = check(0, raw, "--quantiles", page=PAGE)["meta"]
            assert bad["returned"] == 19 and bad["skipped"] == ["decile 5"] and bad["partial"]
            table[251][54] = "2024"
            check(6, raw, "--quantiles", page=PAGE)
    with patch.object(cli, "bands", return_value=([{"band": "A–B"}, {"band": "A-B"}], {}, [], [], [])):
        assert len(check(0, TABLE, "--band", "A-B")["results"]) == 2
    result = check(0)
    assert result["meta"]["total"] == 3 and not result["meta"]["partial"]
    assert check(0, TABLE, "--year", "2001")["meta"]["total"] == 2
    assert check(0, TABLE, "--band", "over $21,000")["results"] == result["results"][-1:]
    for args in (("--year", "2003"), ("--year", "0"), ("--band", ""), ("--band", "unknown"), ("--page", "2")):
        check(2, TABLE, *args)
    for page in ("", PAGE, SHORT.replace("2002", "2000"), SHORT[:-10], SHORT.replace(".xlsx", ".csv"),
                 SHORT.replace("<body>", '<body><a rel="next">')):
        check(6, page=page)
    check(6, b"")
    check(6, b"PK")
    for old, new in (("E4", "G4"), ("F4", "E4"), ("D3", "G3"), ("D10", "G10"),
                     ("2002", "2001"), ("</worksheet>", "")):
        check(6, TABLE.replace(old, new))
    for value in ("", "NaN", "withheld", "-3"):
        bad = TABLE.replace(">1.45<", f">{value}<")
        partial = check(0, bad)
        assert partial["meta"]["partial"] and partial["meta"]["skipped"] == ["$20,000 - $21,000"]
        assert len(partial["results"]) == 2
        check(6, bad, "--band", "$20,000 - $21,000")
    changed = check(0, TABLE.replace(">1.45<", ">0<"))
    assert changed["meta"]["partial"] and changed["meta"]["warnings"]
    assert changed["results"][1]["wage_salary_income_nzd_millions"] == 0
    assert changed["meta"]["published_total"]["wage_salary_income_nzd_millions"] == 4.2
    check(4, page=cli.nzfetch.Blocked("403"))
    assert check(4, page=cli.nzfetch.RateLimited("429", retry_after="15"))["error"]["retry_after"] == "15"
    check(5, page=cli.nzfetch.FetchError("timeout"))


if __name__ == "__main__":
    assert cli.plain("Hawke's Bay 2026-27") == cli.plain("Hāwke’s Bay 2026–27") == "hawkes bay 2026 27"
    assert cli.plain(" ’ ") == ""
    checks()
    raise SystemExit(run_contract_test(ROOT))
