#!/usr/bin/env python3
"""Check missing bands, dates, tariff labels and transport errors offline."""
from datetime import datetime
import json
import re
from unittest.mock import patch

import cli
from smoke_test import ROOT, PAGE, fixture
from contract_test import audit_skill


def check(code=0, args=(), page=PAGE):
    with patch.object(cli, "fetch_page", side_effect=[page]):
        data = cli.run(["all-day", "base", *args, "--json"])
    assert data.get("error", {}).get("code", 0) == code, data
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"].startswith(cli.ROOT)
    if code:
        assert not data["results"]
    return data


def tests():
    fixture()
    for band in ("80–99", "80%—99%", "80–99%", "‘80% to 99% certificated teachers’"):
        assert check(args=["--band", band])["results"][0]["band"] == "80-99"
    assert check(args=["--band", "100%"])["results"][0]["band"] == "100"
    with patch.object(cli, "fetch_page", return_value=PAGE.replace("Base funding", "Full parity funding")):
        result = cli.run(["“All–dāy”", "Full parity", "--band", "50% to 79%"])
        assert result["results"][0]["band"] == "50-79"
    check(2, ["--band", "80–90%"])
    check(2, ["--band", "−100%"])
    check(2, ["--band", "－100%"])
    data = check(args=["--effective", "2026-07-01", "--band", "50-79"])
    assert data["meta"]["returned"] == 1 and not data["meta"]["partial"]
    assert data["results"][0]["rates_nzd"]["Under 2 (excluding GST)"] == "$13.00"
    for args in (["--effective", "2026-12-01"], ["--band", "50"], ["--page", "2"]):
        check(2, args)
    check(6, page='<a href="?page=2" rel="nofollow NEXT">More</a>' + PAGE)
    check(0, page='<div data-rel="next"></div>' + PAGE)
    check(6, page="")
    for old, new in (("including GST", "excluding GST"), ("</html>", ""), ("all-day", "sessional"),
                     ("funded child hour", "day"), ("</html>", '<link rel="next"></html>'),
                     ("November 2026", "November 2027"), ('<a href="#rates-from-', '<a href="#other-')):
        check(6, page=PAGE.replace(old, new, 1))
    assert check(page=PAGE.replace("November 2026", "November 2024"))["meta"]["partial"]
    row, = re.findall(r"<tr><td>100%.*?</tr>", PAGE)
    check(6, ["--band", "100"], PAGE.replace(row, "<!--" + row + "-->"))
    check(6, page=PAGE.replace("<th>Under 2", "<td>Extra</td><th>Under 2", 1))
    shifted = row.replace("<td>$1.00", "<th>$99.00</th><td>$1.00")
    assert check(page=PAGE.replace(row, shifted))["meta"]["skipped_count"] == 1
    check(6, ["--band", "100"], PAGE.replace(row, shifted))
    extra = check(page=PAGE.replace(row, row+"<tr><td>Other tier</td></tr>"))
    assert extra["meta"]["unexpected_count"] == 1 and "Other tier" in extra["meta"]["issues"][0]
    for odd in (row.replace("<td>", '<td colspan="2">', 1), re.sub(r"\$\d+\.00", "TBC", row)):
        partial = check(page=PAGE.replace(row, odd))
        assert partial["meta"]["skipped_count"] == 1 and "100%" in partial["meta"]["issues"][0]
        assert [r["band"] for r in partial["results"]] == list(cli.BANDS)[1:]
    check(6, page=PAGE.replace("<td>", '<td rowspan="2">', 1))
    for replacement in ("", row*2, row.replace("<td>$1.00</td>", "")):
        page = PAGE.replace(row, replacement)
        data = check(page=page)
        assert data["meta"]["partial"] and data["meta"]["skipped_count"] == 1 and len(data["results"]) == 4
        check(6, ["--band", "100"], page)
    data = check(page=PAGE.replace("$1.00", "TBC"))
    assert data["meta"]["partial"] and data["results"][0]["rates_nzd"]["Under 2 (excluding GST)"] is None
    assert data["results"][0]["rates_nzd"]["2 and over (including GST)"] == "$2.00"
    check(4, page=cli.nzfetch.Blocked("challenge"))
    limited = check(4, page=cli.nzfetch.RateLimited("HTTP 429", retry_after="25"))
    assert limited["error"]["retry_after"] == "25"
    check(5, page=cli.nzfetch.FetchError("timeout"))


def check_redirects():
    url = cli.ROOT + "/" + cli.heading("all-day", "base").lower().replace(" ", "-")
    alternate = url[:-1] if url.endswith("/") else url + "/"
    with patch.object(cli.nzfetch, "fetch_bytes") as fetch:
        fetch.return_value = (b"sample", "text/plain", alternate)
        assert cli.fetch_page(url) == "sample"
        for final in (url + "/other", url + "?page=2"):
            fetch.return_value = (b"sample", "text/plain", final)
            try:
                cli.fetch_page(url)
            except ValueError as exc:
                assert "Redirect" in str(exc)
            else:
                raise AssertionError("Accepted a different source")


if __name__ == "__main__":
    check_redirects()
    import nztime
    assert cli.NZ is nztime.NZ
    report = audit_skill(ROOT)
    with patch.object(cli, "datetime", wraps=datetime) as clock:
        clock.now.return_value = datetime(2026, 12, 23)
        tests()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
