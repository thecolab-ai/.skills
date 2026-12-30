#!/usr/bin/env python3
"""Exercise delivery, swap, rental and surcharge checks offline."""
import io
import json
import re
from contextlib import redirect_stdout
from datetime import datetime
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

import cli
from contract_test import run_contract_test

ROOT = Path(__file__).resolve().parents[1]
FAQ, TERMS = [(ROOT / f"tests/fixtures/{f}.html").read_text() for f in ("prices", "terms")]


def invoke(*args, page=FAQ, terms=TERMS, code=0, today="2025-08-20"):
    out = io.StringIO()
    with patch.object(cli, "datetime", wraps=datetime) as clock, redirect_stdout(out), \
            patch.object(cli, "fetch_text", side_effect=[page, terms]):
        clock.now.return_value = datetime.fromisoformat(today)
        status = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert status == code, data
    assert data["meta"]["source_url"] == cli.URL and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and data["results"] == []
    return data


def check():
    assert "Exact end date" in invoke(today="2026-03-01")["meta"]["notice"]
    assert "window has ended" in invoke(today="2026-04-01")["meta"]["notice"]
    data = invoke()
    meta = data["meta"]
    assert meta["paging_complete"] and not meta["partial"] and meta["returned"] == meta["total"] == 4
    assert (meta["latest_data"], meta["fixed_until_month"]) == ("2025-03-01", "2026-03")
    assert meta["surcharge_since"] == "2025-05-01" and meta["surcharge_nzd"] is None
    assert [r["nzd_incl_gst"] for r in data["results"]] == ["140.00", "32.00", "48.00", "4.50"]
    assert data["results"][1]["note"] == "Only with 45kg delivery"
    assert data["results"][-1]["published_year_total_nzd"] == "54.00"
    assert "after the first 12 months" in data["results"][-1]["note"]
    assert "Includes delivery. Christchurch metropolitan" in data["results"][0]["note"]
    assert all("differ by agreement" in r["note"] for r in data["results"][2:])
    assert invoke(page=FAQ.replace("&#39;", "’"), terms=TERMS.replace("non-", "non‑"))["results"] == data["results"]
    extra = (" From the second year of rental, any rental paid in advance for an unused period after rental ends "
             "will be refunded on a pro rata basis. Rental continues until LPG4U-owned Equipment is collected "
             "or returned, unless collection is delayed by LPG4U.")
    terms = TERMS.replace("agreed with you.", "agreed with you." + extra)
    terms = terms.replace("<p>6.2", "<p>3.9 Out-of-schedule, urgent or special call-outs may incur an additional charge.</p><p>6.2")
    page = FAQ.replace("</body>", "<p>LPG4U doesn’t provide after hours call–outs but does offer an urgent delivery "
                                  "during normal hours. An urgent delivery fee will apply.</p></body>")
    rows = invoke(page=page, terms=terms)["results"]
    assert "Urgent delivery" in rows[0]["note"] and "pro rata" in rows[2]["note"]
    assert all("unless LPG4U delays" in r["note"] for r in rows[2:])
    # Clause 2.5 applies to any advance rental, including a partial list with only monthly verified.
    monthly_only = invoke(page=page, terms=terms.replace("$48.00", "$46.00"))
    assert monthly_only["meta"]["skipped"] == ["annual rental"]
    assert "pro rata" in monthly_only["results"][-1]["note"]
    assert "Urgent delivery" not in invoke(page=page)["results"][0]["note"]
    assert "pro rata" not in data["results"][2]["note"]
    for total in ("$66", "$54.01", "$53.99"):
        mismatch = invoke(page=FAQ.replace("total $54", "total " + total))
        assert mismatch["meta"]["partial"] and mismatch["meta"]["skipped"] == ["monthly rental"]
        assert mismatch["results"] == data["results"][:3]
    for token, service in (("$32", "swap"), ("$140", "delivery"), ("$48", "annual rental"),
                           ("$4.50", "monthly rental"), ("$54", "monthly rental")):
        for bad in ("", "-"+token, "<s>"+token+"</s>", '<span style="display:none">'+token+'</span>', "$77"):
            if token == "$32" and bad == "$77":
                continue
            partial = invoke(page=FAQ.replace(token, bad, 1))
            assert partial["meta"]["partial"] and partial["meta"]["skipped"] == [service]
            assert partial["results"] == [r for r in data["results"] if r["service"] != service]
    for altered in (TERMS.replace("payable in full", "waived"), TERMS.replace("<p>2.5", "<p hidden>2.5"),
                    TERMS.replace("After the first", "During the first")):
        assert invoke(terms=altered)["meta"]["skipped"] == ["annual rental", "monthly rental"]
    sentence = re.search(r"For 45 kg cylinders,.*?agreed with you\.", TERMS)[0]
    other = sentence.replace("45 kg", "9 kg")
    different = sentence.replace("$48.00", "$58.00").replace("$4.50", "$5.50")
    for altered in (TERMS.replace(sentence, other + " " + different),
                    TERMS.replace(sentence, sentence + " " + different),
                    TERMS.replace("is payable", "for 9 kg cylinders only is payable")):
        result = invoke(terms=altered)
        assert result["meta"]["skipped"] == ["annual rental", "monthly rental"], result["meta"]
        assert result["results"] == data["results"][:2]
    distinct = different.replace("45 kg", "9 kg") + " " + sentence
    assert invoke(terms=TERMS.replace(sentence, distinct))["results"] == data["results"]
    assert invoke(terms=TERMS.replace("$48.00", "$46.00"))["meta"]["skipped"] == ["annual rental"]
    assert invoke(page=FAQ.replace("$32", "<b>$32</b>"))["results"] == data["results"]
    for page in ("", FAQ[:-10], FAQ.replace("variable", "fixed"), FAQ.replace("March 2026", "March 2027", 1),
                 FAQ.replace("include delivery", "exclude delivery"), FAQ.replace("<body>", '<body hidden>'),
                 FAQ.replace("</body>", '<a rel = "next">Next</a></body>')):
        invoke(page=page, code=6)
    for today in ("2025-02-28", "2025-04-15"):
        invoke(today=today, code=6)
    invoke(terms='<a href="?p=2" rel="nofollow NEXT">More</a>' + TERMS, code=6)
    invoke(terms='<a href="?page=2">Next</a>' + TERMS, code=6)
    invoke("--address", "unknown", code=2)
    invoke(terms=cli.nzfetch.FetchError("timeout"), code=5)
    invoke(page=cli.nzfetch.Blocked("403"), code=4)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="60")
    assert invoke(page=limited, code=4)["error"]["retry_after"] == "60"


def check_redirects():
    url = cli.URL
    canonical = url[:-1] if url.endswith("/") else url + "/"
    with patch.object(cli.nzfetch, "fetch_bytes") as fetch:
        fetch.return_value = b"sample", "text/plain", canonical
        assert cli.fetch_text(url) == "sample"
        for wrong in (url + "/other", url + "?page=2"):
            fetch.return_value = b"sample", "text/plain", wrong
            with TestCase().assertRaisesRegex(ValueError, "Redirect"):
                cli.fetch_text(url)


if __name__ == "__main__":
    check_redirects()
    check()
    print("[PASS] visibility, expiry, surcharge, price, term and network checks")
    raise SystemExit(run_contract_test(ROOT))
