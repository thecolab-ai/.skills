#!/usr/bin/env python3
"""Verify fee context, mixed row failures and access errors."""
import json
from unittest.mock import patch
import subprocess
import sys

import cli
from smoke_test import PAGE, ROOT, fixtures, sample
from contract_test import run_contract_test


def tests():
    fixtures()
    proc = subprocess.run([sys.executable, cli.__file__, "estimate", "--json"],
                          capture_output=True, timeout=5)
    assert proc.returncode == 2 and json.loads(proc.stdout)["error"]["code"] == 2
    paged = PAGE.replace('</html>', '<a href="/more" rel = "nofollow next">Next</a></html>')
    assert sample("consultations", paged)["error"]["code"] == 6
    for bad in ("", "denied", PAGE[:-10], PAGE.replace("gst", "tax"), PAGE.replace("Doctor consults", ""),
                PAGE.replace("refund", "price"), '<a rel="next">' + PAGE):
        assert sample("consultations", bad)["error"]["code"] == 6
    i = PAGE.rindex("<tr", 0, PAGE.index("$300"))
    j = PAGE.index("</tr>", i) + 5
    hidden = PAGE[:i] + "<!--" + PAGE[i:j] + "-->" + PAGE[j:]
    data = sample("consultations", hidden)
    assert data["meta"]["total"] == 2 and "Sample visit" not in str(data)
    assert data["results"][-1]["cells"] == ["Sample review", "$180"]
    for attr in ("hidden", 'style="text-decoration:line-through"', 'style="display:none"',
                 'style="DISPLAY: none !important"', 'style="visibility: hidden"'):
        for page in (PAGE.replace('<tr><td width=', f'<tr {attr}><td width=', 1),
                     PAGE.replace("$300</p>", f"<span {attr}>$300</span></p>")):
            data = sample("consultations", page)
            assert data["meta"]["partial"] and data["meta"]["returned"] == 2
            assert "Sample visit" in data["meta"]["skipped"][0]
            assert data["results"][-1]["cells"] == ["Sample review", "$180"]
    for value in ("", "$2000.0", "$-300", "$300 plus $100", "<del>$300</del>", "$1,20", "$ 3 00"):
        data = sample("consultations", PAGE.replace("$300</p>", value + "</p>"))
        assert data["meta"]["partial"] and data["meta"]["skipped_count"] == 1
        assert "Sample visit" in data["meta"]["skipped"][0]
        assert data["results"][-1]["cells"] == ["Sample review", "$180"]
    for change in (PAGE.replace("<td>$0 to $300</td>", ""), PAGE.replace("$0 to $300", ""),
                   PAGE.replace("$0 to $300", "N/A")):
        data = sample("non-ivf", change)
        assert data["meta"]["skipped_count"] == 1 and data["meta"]["returned"] == 12
    assert sample("non-ivf", PAGE.replace("Estimated medication costs", "Total"))["error"]["code"] == 6
    assert sample("non-ivf", PAGE.replace("Scanning:", "Extra:"))["error"]["code"] == 6
    assert sample("tests", PAGE.replace("from $1,200", ""))["meta"]["skipped_count"] == 1
    assert sample("tests", PAGE + "Copyright 2020")["meta"]["updated_date"] is None
    # Stage base fee headings can themselves carry a price.
    base = "<td><h4>Stage 2 base fee:</h4></td><td></td><td>$8,000</td>"
    assert cli.read_cells(base, 3, "ivf", "Stage 2 base fee:", "")[-1] == "$8,000"
    for bad in (base.replace("$8,000", ""), base.replace("<td></td>", ""), base.replace("$8,000", "$-5")):
        try:
            cli.read_cells(bad, 3, "ivf", "Stage 2 base fee:", "")
        except ValueError:
            continue
        raise AssertionError("Invalid base fee accepted")
    for exc, code in ((cli.nzfetch.Blocked("403"), 4), (cli.nzfetch.FetchError("timeout"), 5),
                      (cli.nzfetch.RateLimited("HTTP 429", retry_after="15"), 4)):
        failure = sample("tests", exc)
        assert failure["error"]["code"] == code and not failure["results"]
        if exc.retry_after:
            assert failure["error"]["retry_after"] == "15"


def check_fee_context():
    refund = "<tr><td><strong>Refund</strong>, if stopped early</td><td>$123</td><td></td></tr>"
    page = PAGE.replace("$30 to $70", "$30 – $70")
    page = page.replace("<tr><td>Extra", refund + "<tr><td>Extra")
    data = sample("“Nōn–IVF”", page)
    assert data["meta"]["group"] == "non-ivf" and not data["meta"]["partial"]
    assert data["results"][2]["cells"][2] == "$30 – $70"
    row, = [r for r in data["results"] if "$123" in r["cells"]]
    assert row["heading"] == "Refund" and row["context"] == "Monitored ovulation cycle"
    assert data["results"][row["row"]]["heading"] == "Not included:"
    bad = PAGE.replace("Sample visit", "<h4>Odd</h4><h4>row</h4>")
    data = sample("consultations", bad)
    assert data["meta"]["skipped_count"] == 1 and "Odd row" in data["meta"]["skipped"][0]
    assert data["results"][-1]["heading"] == "Doctor consults"
    hidden = PAGE.replace("<tr><td><h4>Not included:", "<tr hidden><td><h4>Not included:")
    data = sample("non-ivf", hidden)
    assert data["meta"]["skipped_count"] == 2 and "Extra" in data["meta"]["skipped"][1]
    assert not any("Extra" in row["cells"] for row in data["results"])


def check_storage():
    from contextlib import redirect_stdout
    import io

    data = sample("storage")
    meta = data["meta"]
    assert meta["source_url"].endswith("#frozen-storage-fees") and meta["returned"] == 8
    assert "prepaid" in meta["conditions"][0] and "refund" in meta["conditions"][0]
    assert "Prices are subject" in meta["conditions"][1]
    rows = data["results"]
    assert rows[3]["cells"] == ["7 years", "$300 per six months"]
    assert rows[1]["heading"] != rows[5]["heading"] == "Storage of ovarian tissue"
    assert rows[6]["cells"] == ["Payment", "Example invoice timing"]
    for bad in (PAGE.replace("*The 5 years", "Changed"), PAGE.replace("Transportation", "Other"),
                PAGE.replace("Storage of ovarian tissue", "Other storage")):
        assert sample("storage", bad)["error"]["code"] == 6
    data = sample("storage", PAGE.replace("per six months", "per day"))
    assert data["meta"]["skipped_count"] == 1 and "7 years" in data["meta"]["skipped"][0]
    assert data["meta"]["returned"] == 7
    with patch.object(cli, "fetch_text", return_value=PAGE), redirect_stdout(io.StringIO()) as out:
        assert cli.main(["storage"]) == 0
    assert out.getvalue().count("Storage of ovarian tissue") == 1
    assert "$300 per six months" in out.getvalue() and "refund condition" in out.getvalue()
    for bad in (PAGE.replace("$300 per six months", "$300"),
                PAGE.replace("5 years (prepaid)*", "5 years"),
                PAGE.replace("6 months", "unknown", 1),
                PAGE.replace("$1,500</td>", "$1,500 per six months</td>")):
        assert sample("storage", bad)["meta"]["skipped_count"] == 1
    changed = PAGE.replace("5 years (prepaid)*", "<h4>Other heading</h4>").replace("$1,500", "")
    assert sample("storage", changed)["error"]["code"] == 6
    hidden = PAGE.replace("<tr><td><h4>Storage of ovarian", "<tr hidden><td><h4>Storage of ovarian")
    assert sample("storage", hidden)["error"]["code"] == 6
    assert sample("storage", PAGE.replace("Payment</td>", "Payment changed</td>"))["error"]["code"] == 6


def check_redirects():
    body = PAGE.encode()
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(body, "text/html", cli.URL + "/")):
        assert cli.lookup(["consultations"])["results"]
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(body, "text/html", cli.URL.rstrip("/") + "/other")):
        assert cli.lookup(["consultations"])["error"]["code"] == 6


if __name__ == "__main__":
    check_redirects()
    check_fee_context()
    check_storage()
    tests()
    raise SystemExit(run_contract_test(ROOT))
