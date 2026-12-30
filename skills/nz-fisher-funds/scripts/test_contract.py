#!/usr/bin/env python3
"""Offline fund table and CLI checks."""
from contextlib import redirect_stdout
from datetime import date
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "tests/fixtures/funds.html").read_text(encoding="utf-8")


def run(*args, page=PAGE, code=0, today=date(2026, 12, 23), final=cli.URL):
    reply = (page.encode(), "text/html", final) if isinstance(page, str) else None
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=reply,
                      side_effect=page if isinstance(page, Exception) else None):
        result = cli.lookup([*args, "--json"], today)
    assert result["meta"]["retrieved_at"].endswith("Z") and result["meta"]["source_url"] == cli.URL
    assert result.get("error", {}).get("code", 0) == code, result
    if code:
        assert result["results"] == []
    return result


@patch.object(cli, "PRODUCTS", {"example": ("Example", 1)})
def check_fixtures():
    data = run()
    meta = data["meta"]
    assert meta["latest_data"] == "2026-10-31" and meta["partial"] and meta["total"] == 1
    row, = data["results"]
    assert row["name"] == "Example & Co" and row["table_inception"] == "2014-10-02"
    assert row["returns_pct"]["3 mths"] == "-0.1" and row["returns_pct"]["10 yrs*"] == "-2.0"
    assert row["returns_pct"]["6 mths"] is None and row["returns_pct"]["1 mth"] == "0.0"
    assert run("--fund", "EXAMPLE", "--product", "example")["results"] == [row]
    assert run(page=PAGE.replace("—", "\0\0—"))["results"] == [row]
    assert not run(page=PAGE.replace("—", "0.0%"))["meta"]["partial"]
    for term in ("", " ", "unknown"):
        run("--fund", term, code=2)
    run("--product", "bad", code=2)
    run(final=cli.URL + "/maintenance", code=6)
    assert run("--fund", "Example and Co")["results"] == [row]
    cash = PAGE.replace("Example &amp; Co", "CashPlus Fund")
    assert run("--fund", "“Cāsh–Plus”", page=cash)["results"][0]["name"] == "CashPlus Fund"
    run("--page", "2", code=2)
    assert "62 days" in run(today=date(2027, 1, 2))["meta"]["notice"]
    run(today=date(2026, 9, 1), code=6)
    for bad in ("", PAGE[:-10], PAGE.replace("before tax", "after tax"), PAGE.replace("after fees", "before fees"),
                PAGE.replace("0.0%", ""), PAGE.replace("0.0%", "\0\00.0%"),
                PAGE.replace("10 yrs*", "8 yrs*", 1), PAGE.replace("Example</h4>", "Other</h4>"),
                PAGE.replace("2014", "2030"), PAGE.replace("—", "nil"), PAGE + '<a rel="next">'):
        run(page=bad, code=6)
    with patch.object(cli, "PRODUCTS", {"example": ("Example", 2)}):
        run(code=6)
        good = PAGE.replace("—", "1.2%")
        block = good.split("<tbody>")[1].split("</tbody>")[0]
        # A conflicting return for the same fund cannot be resolved by row order.
        conflict = block.replace("0.0%", "9.9%")
        run(page=good.replace("</tbody>", conflict + "</tbody>"), code=6)
        for broken in (block.replace("0.0%", "bad"), block.replace("2014", "2030"),
                       block.replace("1 mth", "2 mths")):
            page = good.replace("</tbody>", broken.replace("Example &amp; Co", "Other") + "</tbody>")
            result = run(page=page)
            meta = result["meta"]
            assert meta["partial"] and meta["skipped_count"] == 1 and meta["total"] == 2
            assert meta["skipped"][0]["name"] == "Other" and meta["skipped"][0]["reason"]
            assert meta["returned"] == 1 and result["results"][0]["name"] == "Example & Co"
            assert run("--fund", "Other", page=page, code=6)["meta"]["skipped"] == meta["skipped"]
        with patch.object(cli, "lookup", return_value=result), redirect_stdout(io.StringIO()) as out:
            assert cli.main([]) == 0
        assert "Skipped 1" in out.getvalue() and "Other" in out.getvalue()
    for name in ("Cash", "Default", "CashPlus"):
        notes = f"The start date for the {name} fund, was 2 June 2014."
        assert "2 June 2014" in cli.fund_note("kiwisaver", name + " Fund", notes, "")
    history = "The Core Conservative Fund was named Example Fund prior to 1 May 2020."
    assert cli.fund_note("kiwisaver", "Core Conservative Fund", history, "") == history
    notes = "The declared interest rate for the Capital Protected Fund is 2.25% p.a. subject to review"
    note = cli.fund_note("futureplan", "Capital Protected Fund", notes, "Historic tax.")
    assert "Historic tax." in note and "2.25% p.a." in note and "subject to review" in note
    assert cli.fund_note("futureplan", "Growth Fund", notes, "Historic tax.") == "Historic tax."
    for bad in ("..", "3.0.0"):
        assert cli.fund_note("futureplan", "Capital Protected Fund",
                             notes.replace("2.25", bad), "Historic tax.") == "Historic tax."
    premium = "+ assumes reinvestment. ** Quarterly distributions stopped 26 July 2012."
    assert cli.fund_note("premium-service", "Property Fund+**", "", premium) == premium
    assert not cli.fund_note("premium-service", "Cash Fund", "", premium)
    notes = "Prior to 1 May 2020 the fund was named Example Fund. Reflects previous investment strategy."
    for product in ("investment-series", "lifesaver"):
        note = cli.fund_note(product, "Trans Tasman Equity Fund", notes, "Historic tax.")
        assert "Historic tax." in note and "Example Fund" in note and "previous strategy" in note
    with patch.object(cli, "PRODUCTS", {"kiwisaver": ("Example", 1)}):
        page = cash.replace("example-table", "kiwisaver-table").replace(
            "</html>", "The start date for the CashPlus fund was 2 June 2014.</html>")
        assert "2 June 2014" in run(page=page)["results"][0]["note"]
        with patch.object(cli, "lookup", return_value=run(page=page)), redirect_stdout(io.StringIO()) as out:
            assert cli.main([]) == 0
        assert "2 June 2014" in out.getvalue()
    assert "2008" in cli.caveat("futureplan", "net of tax and management fees until 31 March 2008 "
                               "then gross of tax and net of management fees")
    run(page=cli.nzfetch.FetchError("timeout"), code=5)
    run(page=cli.nzfetch.Blocked("challenge"), code=4)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
    assert run(page=limited, code=4)["error"]["retry_after"] == "120"


if __name__ == "__main__":
    assert cli.plain("Hawke's Bay 2026-27") == cli.plain("Hāwke’s Bay 2026–27") == "hawkes bay 2026 27"
    assert cli.plain(" ’ ") == ""
    report = audit_skill(ROOT)
    check_fixtures()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
