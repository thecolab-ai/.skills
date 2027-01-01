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


def run(*args, page=PAGE, code=0, today=date(2026, 12, 23)):
    with patch.object(cli, "fetch_page", return_value=page,
                      side_effect=page if isinstance(page, Exception) else None):
        result = cli.lookup([*args, "--json"], today)
    assert result["meta"]["retrieved_at"].endswith("Z") and result["meta"]["source_url"] == cli.URL
    assert result.get("error", {}).get("code", 0) == code, result
    if code:
        assert result["results"] == []
    return result


def check_fixtures():
    data = run()
    meta = data["meta"]
    assert meta["latest_data"] == "2026-10-31" and meta["partial"] and meta["total"] == 2
    first, second = data["results"]
    assert first["name"] == "Sample & Co" and first["inception"] == "2018-06-13"
    assert first["three_months_pct"] == "-0.44" and first["five_years_pa_pct"] == "3.12"
    assert first["management_fee_pa_pct"] == "0.22" and not first["partial"]
    assert second["three_months_pct"] == "0.00" and second["one_year_pct"] is None
    assert run("--fund", "HEDGED")["results"] == [second]
    assert run("--fund", "sample")["meta"]["returned"] == 2
    for term in ("", " ", "unknown"):
        run("--fund", term, code=2)
    run("--page", "2", code=2)
    assert "Stale" in run(today=date(2027, 1, 2))["meta"]["notice"]
    run(today=date(2026, 9, 1), code=6)
    for bad in ("", PAGE[:-10], PAGE.replace("0% PIR", "28% PIR"), PAGE.replace("after fees", "before fees"),
                PAGE.replace("5Y", "7Y"), PAGE.replace("%", "xxx"), PAGE + '<a rel="next">'):
        run(page=bad, code=6)
    for damaged, good, label in (
            (PAGE.replace("1.00%", ""), second, "Sample & Co"),
            (PAGE.replace("0.22%", "-0.22%"), second, "Sample & Co"),
            (PAGE.replace('href="/funds/sample"', 'href="/funds/second"', 1), second, "Sample & Co"),
            (PAGE.replace("Sample &amp;", "Other &amp;", 1), second, "Sample & Co"),
            (PAGE.replace("Inception date: <!-- -->11 July 2026</p></button>", "</p></button>"), first, "Sample Hedged"),
            (PAGE.replace("N/A", "NIL"), first, "Sample Hedged")):
        partial = run(page=damaged)
        assert partial["results"] == [good] and partial["meta"]["partial"]
        assert partial["meta"]["total"] == 2 and partial["meta"]["skipped_count"] == 1
        assert label in partial["meta"]["skipped"][0] and label in partial["meta"]["notice"]
        assert run("--fund", label, page=damaged, code=6)["meta"]["skipped_count"] == 1
    duplicate = PAGE.replace("/funds/second", "/funds/sample")
    conflict = run(page=duplicate, code=6)
    assert conflict["meta"]["skipped_count"] == 2
    assert all("Duplicate fund link" in label for label in conflict["meta"]["skipped"])
    run("--fund", "Sample & Co", page=duplicate, code=6)
    run(page=PAGE.replace("</table>", "</table><p>Inception date: 1 June 2020</p>"), code=6)
    variants = PAGE.replace("Sample &amp; Co", "Example (Unhedged)").replace(
        "Sample Hedged", "Example (NZD Hedged)").replace("2018</p></td>", "2018</p><p>Bonds &amp; cash.</p></td>")
    unhedged, hedged = run("--fund", "Kernel Example Fund", page=variants)["results"]
    assert unhedged["description"] == "Bonds & cash."
    assert run("--fund", "Hedged", page=variants)["results"] == [hedged]
    assert run("--fund", "un–hedged", page=variants)["results"] == [unhedged]
    assert run("--fund", "‘Exāmple–NZD Hedged’", page=variants)["results"] == [hedged]
    sp = variants.replace("Example", "S&amp;P 500")
    assert run("--fund", "S&P500 hedged", page=sp)["results"] == [dict(hedged, name="S&P 500 (NZD Hedged)")]
    assert run("--fund", "S and P 500", page=sp)["meta"]["returned"] == 2
    assert run("--fund", "Example (Unhedged)", page=variants)["results"] == [unhedged]
    with patch.object(cli, "fetch_page", return_value=variants), redirect_stdout(io.StringIO()) as out:
        assert cli.main(["--fund", "Unhedged"]) == 0
    assert unhedged["fund_url"] in out.getvalue() and unhedged["description"] in out.getvalue()
    run("--fund", "()", code=2)
    run(page=PAGE.replace("</html>", '<a REL = "nofollow NeXt" href="/more">2</a></html>'), code=6)
    run(page=cli.nzfetch.FetchError("timeout"), code=5)
    run(page=cli.nzfetch.Blocked("challenge"), code=4)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
    assert run(page=limited, code=4)["error"]["retry_after"] == "120"


def check_redirects():
    url, sample = cli.URL, PAGE
    body = sample.encode()
    canonical = url[:-1] if url.endswith("/") else url + "/"
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(body, "text/html", canonical)):
        assert cli.fetch_page(url) == sample
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(body, "text/html", url + "/archive")):
        try:
            cli.fetch_page(url)
        except ValueError as exc:
            assert "Redirect" in str(exc)
        else:
            raise AssertionError("Accepted a different source page")


if __name__ == "__main__":
    check_redirects()
    from cli import plain
    assert plain("Hawke’s Bay – Café") == plain("Hawkes Bay-cafe") == "hawkes bay cafe"
    assert not plain(" ’ ")
    report = audit_skill(ROOT)
    check_fixtures()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
