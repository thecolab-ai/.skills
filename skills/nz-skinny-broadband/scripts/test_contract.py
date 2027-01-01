#!/usr/bin/env python3
"""Check the Skinny broadband cards without network access."""
import io
import json
from contextlib import redirect_stdout
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "tests/fixtures/plans.html").read_text(encoding="utf-8")


def invoke(*args, expected=0, page=PAGE, failure=None, final=cli.SOURCE_URL, image=b"changed"):
    out = io.StringIO()
    with patch.object(cli, "datetime", wraps=datetime) as clock, redirect_stdout(out), \
            patch.object(cli.nzfetch, "fetch_bytes", side_effect=[
                failure or (page.encode(), "text/html", final),
                image if isinstance(image, Exception) else (image, "image/jpeg", "https://www.skinny.co.nz/assets/ADSL-v2.jpg")]):
        clock.now.return_value = datetime(2026, 12, 24, tzinfo=cli.NZ)
        code = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert code == expected, data
    assert data["meta"]["source_url"] == cli.SOURCE_URL and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return data


def check_fixture():
    data = invoke()
    meta = data["meta"]
    assert meta["total"] == meta["returned"] == 7 and meta["partial"] and meta["paging_complete"]
    assert meta["price_date"] is None and meta["freshness_unknown"]
    wireless = invoke("--service", "wireless")["results"]
    assert len(wireless) == 3 and all(r["period"] == "30 days" for r in wireless)
    assert wireless[0]["usual_nzd"] == 48 and wireless[0]["discounted_nzd"] == 38
    assert wireless[1]["average_download_mbps"] == 63 and wireless[1]["mbnz_month"] == "2026-10"
    fibre = invoke("--service", "fibre")["results"]
    assert len(fibre) == 2 and fibre[0]["from_price"] and fibre[0]["period"] == "month"
    assert fibre[1]["usual_nzd"] == 111 and fibre[1]["average_download_mbps"] == 886
    assert invoke("--service", "copper")["results"][-1]["average_download_mbps"] is None
    invoke(final=cli.SOURCE_URL + "/maintenance", expected=6)
    assert invoke("--service", "“Fībre”")["results"] == fibre
    with patch.object(cli, "ADSL_IMAGE", cli.hashlib.sha256(b"verified").hexdigest()):
        assert invoke(image=b"verified")["results"][-1]["average_download_mbps"] == 10
        assert invoke(image=cli.nzfetch.FetchError("unavailable"))["results"][-1]["average_download_mbps"] is None
    fees = ("<p>Free modem on a 12- month term</p><p>$199 if on open term. "
            "<span>$1</span><span>0</span> shipping fee applies</p>")
    sample = PAGE.replace("No installation required.", fees + " Zero cost install No hidden install costs")
    sample = sample.replace("Usually $96</div>", "Usually $96</div>" + fees +
                            " Zero cost standard install on a 12-month term $49 standard install on open term")
    warning = "Contact us to apply the discount. The discount cannot be backdated. fee is pro-rated. first 6 months or"
    assert "No backdating" not in invoke(page=sample + "<!--" + warning + "-->")["meta"]["conditions"]
    sample = sample.replace("</html>", warning + "</html>")
    plans = invoke(page=sample)
    assert "No backdating" in plans["meta"]["conditions"] and "schedules differ" in plans["meta"]["conditions"]
    assert plans["results"][0]["fees_nzd"] == dict(
        open_term_modem=199, modem_shipping=10, open_term_standard_install=0,
        twelve_month_modem=0, twelve_month_standard_install=0)
    assert plans["results"][3]["fees_nzd"]["open_term_standard_install"] == 49
    conditional = sample.replace("Zero cost install No hidden install costs",
                                 "Zero cost install on a 12-month term $49 standard install on open term", 1)
    assert invoke(page=conditional)["results"][0]["fees_nzd"]["open_term_standard_install"] == 49
    unclear = sample.replace("Zero cost install No hidden install costs", "Zero cost install on a 12-month term")
    assert invoke(page=unclear)["results"][0]["fees_nzd"] is None
    output = io.StringIO()
    with patch.object(cli, "lookup", return_value=plans), redirect_stdout(output):
        assert cli.main([]) == 0
    assert "standard install $49" in output.getvalue() and "modem shipping $10" in output.getvalue()
    assert invoke()["results"][0]["fees_nzd"] is None
    invoke("--service", "unknown", expected=2)
    invoke("--page", "2", expected=2)
    invoke(page=PAGE + '<a href="?page=2" rel="nofollow next">Next</a>', expected=6)
    assert "210 days" in invoke(page=PAGE.replace("2026", "2024"))["meta"]["conditions"]
    for page in ("", PAGE[:-20], PAGE + PAGE, PAGE.replace("2026", "2027"),
                 PAGE.replace("Usually", "Weekly"), PAGE.replace("4-weekly", "weekly"), PAGE + '<a rel="next">Next</a>'):
        invoke("--service", "fibre", page=page, expected=6)
    for bad in (PAGE.replace("30 days", "month", 1), PAGE.replace("Usually $48", "Usually $47"),
                PAGE.replace("Fibre-Max", "Fibre-500"), PAGE.replace("Fair use applies.", "")):
        result = invoke(page=bad)
        assert result["meta"]["skipped"] == 1 and len(result["results"]) == 6
        assert result["meta"]["catalogue_total"] == 7 and result["meta"]["partial"]
        assert "card #" in result["meta"]["skipped_names"][0]
    bad = PAGE.replace("63Mbps", "63kbps")
    assert invoke("--service", "fibre", page=bad)["meta"]["skipped"] == 3
    invoke("--service", "wireless", page=bad, expected=6)
    invoke(failure=cli.nzfetch.Blocked("blocked"), expected=4)
    invoke(failure=cli.nzfetch.FetchError("timeout"), expected=5)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="60")
    assert invoke(failure=limited, expected=4)["error"]["retry_after"] == "60"


if __name__ == "__main__":
    report = audit_skill(ROOT)
    check_fixture()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
