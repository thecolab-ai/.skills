#!/usr/bin/env python3
"""Check the Kogan plan cards without network access."""
import io
import json
from contextlib import redirect_stdout
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "tests/fixtures/cards.html").read_text(encoding="utf-8")


def invoke(*args, expected=0, page=PAGE, failure=None):
    out = io.StringIO()
    with patch.object(cli, "datetime", wraps=datetime) as clock, redirect_stdout(out), \
            patch.object(cli, "fetch_page", return_value=page, side_effect=failure):
        clock.now.return_value = datetime(2026, 12, 24, tzinfo=cli.NZ)
        code = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert code == expected, data
    assert data["meta"]["source_url"] == cli.SOURCE_URL and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return data


def check_fixture():
    meta = invoke()["meta"]
    assert meta["price_date"] is None and meta["timezone"] == "Pacific/Auckland"
    assert meta["paging_complete"] and meta["total"] == meta["returned"] == 7
    monthly = invoke("--term", "monthly")["results"]
    assert len(monthly) == 4 and monthly[0]["price_nzd"] == 10
    assert monthly[2]["offer"]["buy_before"] == "2027-01-15T23:59:00+13:00"
    assert monthly[2]["was_nzd"] == 20 and "two years" in monthly[2]["offer"]["renewal"]
    annual = invoke("--term", "365")["results"]
    assert len(annual) == 3 and annual[2]["data_gb_for_period"] == 36
    assert annual[2]["advertised_monthly_gb_option"] == 3
    assert annual[2]["offer"]["voucher_expiry"] == "2027-02-01T23:59:00+13:00"
    invoke("--term", "30", expected=2)
    invoke("--page", "2", expected=2)
    old = invoke(page=PAGE.replace("2027", "2024"))
    assert "historical" in old["meta"]["notice"] and len(old["results"]) == 7
    assert "Expired" in old["results"][2]["offer"]["audience"]
    assert "New and existing" in old["results"][2]["offer"]["audience"]
    assert invoke("--term", "Mōnthly")["results"] == monthly
    assert invoke("--term", "“365–Dāys”")["results"] == annual
    assert meta["plan_conditions"] == [] and not meta["partial"]
    extras = PAGE.replace("1GB data per month 2", "1GB data per month 2 That's equivalent to $5.01 per month")
    extras = extras.replace("After 365 days", "Vouchers do not stack. After 365 days")
    extras = extras.replace("</html>", """
        The full amount of each Plan must be paid upon activation, renewal or purchase of a voucher.
        Unlimited refers to calls and texts to standard New Zealand and Australian numbers,
        landlines and mobiles, placed while in New Zealand.
        Unused data expires on next renewal, the next monthly data allocation date or expiry
        date of the renewal, whichever is earlier.</html>""")
    data = invoke(page=extras)
    assert data["results"][4]["advertised_monthly_equivalent_nzd"] == 5.01
    ambiguous = extras.replace("$5.01 per month", "$5.01 per month or equivalent to $6 per month")
    assert "advertised_monthly_equivalent_nzd" not in invoke(page=ambiguous)["results"][4]
    nested = PAGE.replace("Bigger</h3>50% OFF +", "Bigger <span>50% OFF +</span></h3>")
    assert invoke(page=nested)["results"] == monthly + annual
    assert "advertised_monthly_equivalent_nzd" not in annual[0]
    assert data["results"][6]["offer"]["vouchers_stack"] is False
    assert "vouchers_stack" not in data["results"][2]["offer"]
    payment, calling, expiry = data["meta"]["plan_conditions"]
    assert "Full payment" in payment and "from NZ" in calling and "next allocation" in expiry
    with patch.object(cli, "fetch_page", return_value=extras.replace("Was $20", "")), redirect_stdout(io.StringIO()) as out:
        assert cli.main(["--term", "365"]) == 0
    for phrase in ("Skipped 1 Monthly card 3 (Bigger)", "5.01/month", "cannot be stacked", payment):
        assert phrase in out.getvalue()
    for page in (PAGE.replace("Was $20", ""), PAGE.replace("up to two years", "other"),
                 PAGE.replace("<p>", "<!--<p>", 1).replace("</p>", "</p>-->", 1),
                 PAGE.replace("| 50% OFF", "| 10.50% OFF", 1),
                 PAGE.replace("| 50% OFF", "| 20% OFF or 50% OFF", 1),
                 PAGE.replace("50% OFF +", "5% OFF +").replace("| 50% OFF", "| 15% OFF", 1)):
        partial = invoke(page=page)
        assert partial["results"] == monthly[:2] + monthly[3:] + annual
        assert partial["meta"]["partial"] and partial["meta"]["total"] == 7
        assert partial["meta"]["skipped"] == ["Monthly card 3 (Bigger)"]
    for old_text, new_text, count in (("NZDT", "NZST", 2), ("Biggest", "Big", 4),
                                      ("GB /month", "GB /day", 4), ("10 for", "0 for", 2)):
        changed = PAGE.replace(old_text, new_text)
        data = invoke(page=changed)
        assert data["meta"]["skipped_count"] == count and len(data["results"]) == 7 - count
    invoke("--term", "monthly", page=PAGE.replace("GB /month", "GB /day"), expected=6)
    assert invoke(page=PAGE.replace("Buy now", "", 1))["results"] == monthly[1:] + annual
    for page in ("", PAGE[:-20], PAGE + PAGE, PAGE.replace("Unlimited", "Other"),
                 PAGE.replace("NZD", "AUD"), PAGE.replace("365 Days", "30 Days"),
                 PAGE.replace("<h3>Standard</h3>", ""), PAGE + '<a rel="next">Next</a>'):
        invoke(page=page, expected=6)
    invoke(failure=cli.nzfetch.Blocked("blocked"), expected=4)
    invoke(page=PAGE.replace("</html>", '<a REL = "nofollow NeXt" href="/more">2</a></html>'), expected=6)
    invoke(failure=cli.nzfetch.FetchError("timeout"), expected=5)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="60")
    assert invoke(failure=limited, expected=4)["error"]["retry_after"] == "60"


def check_redirects():
    url, sample = cli.SOURCE_URL, PAGE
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
    report = audit_skill(ROOT)
    check_fixture()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
