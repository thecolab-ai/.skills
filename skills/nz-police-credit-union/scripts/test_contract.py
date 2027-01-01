#!/usr/bin/env python3
"""Exercise Police Credit Union rate sections and failures offline."""
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "tests/fixtures/rates.html").read_text()
NOTES = (ROOT / "tests/fixtures/conditions.html").read_text()


def run(product, *extra, page=PAGE, code=0, notes=NOTES, final=cli.URL, detail_url=None):
    replies = [page if isinstance(page, Exception) else (page.encode(), "text/html", final),
               notes if isinstance(notes, Exception) else (notes.encode(), "text/html", detail_url or cli.DETAIL.get(product))]
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=replies) as request:
        data = cli.lookup([product, *extra, "--json"])
    assert data.get("error", {}).get("code", 0) == code, data
    assert data["meta"]["source_url"] == cli.URL and data["meta"]["retrieved_at"].endswith("Z")
    if code == 2:
        request.assert_not_called()
    if code:
        assert data["results"] == []
    return data


def check():
    run("home", code=6, page="")
    run("home", code=6, final=cli.DETAIL["accounts"])
    run("home", final=cli.URL.rstrip("/"))
    assert run("accounts", detail_url=cli.URL)["meta"]["warnings"]
    home = run("home")
    m = home["meta"]
    assert m["total"] == m["returned"] == 6 and m["paging_complete"] and m["latest_data"] is None
    assert "20%" in m["conditions"][0] and "0.60%" in m["conditions"][0]
    assert home["results"][1]["product"] == "Standard*" and home["results"][3]["product"] == "First Home TOGETHER"
    assert home["results"][-1]["rate_kind"] == "default margin"
    personal = run("personal")["results"]
    assert [r["rate_kind"] for r in personal] == ["from", "range", "listed", "listed"]
    assert personal[1]["rate_text"].endswith("14.75%") and personal[3]["term_security_or_tier"].endswith("$1,000.01+")
    accounts = run("accounts")
    assert accounts["results"][3]["rate_text"] == "0.00% p.a."
    assert "$20" in accounts["meta"]["conditions"][0] and "under 20" in accounts["meta"]["conditions"][2]
    assert "$250,000" in run("term")["meta"]["conditions"][0]
    assert run("“Hōme–Loans”")["results"] == home["results"]
    assert run("Personal Loans and Overdrafts")["results"] == personal
    tier = run("accounts", page=PAGE.replace("$0 - ", "$0–"))["results"]
    assert tier[3]["term_security_or_tier"] == "$0–$2,000" and tier[4] == accounts["results"][4]
    original = cli.grid(PAGE, "accounts")[0][3]
    duplicate = original.replace("$0 - ", "$0–").replace("0.00%", "9.99%")
    conflict = run("accounts", page=PAGE.replace(original, original + duplicate))
    assert conflict["meta"]["skipped_count"] == 2
    assert conflict["results"] == tier[:3] + tier[4:]
    terms = NOTES.replace("</html>", """<p>Interest on term deposits 15 months or longer can be compounded
        quarterly or annually, which means extra interest.</p>
        <p>On maturity term deposits can be reinvested or paid out.</p></html>""")
    meta = run("Term–Deposits", notes=terms, detail_url=cli.DETAIL["term"])["meta"]
    assert not meta["warnings"] and "15 months" in meta["conditions"][1]
    assert meta["conditions"][1].endswith("quarterly or annually") and "reinvested" in meta["conditions"][2]
    missing = run("term", notes=terms.replace("minimum investment", "minimum"))["meta"]
    assert missing["partial"] and missing["conditions"] == meta["conditions"][1:]
    assert "limits" in missing["warnings"][0]
    withdrawn = terms.replace("<p>On maturity", "<p><del>On maturity").replace("out.</p>", "out.</del></p>")
    changed = run("term", notes=withdrawn)["meta"]
    assert changed["conditions"] == meta["conditions"][:2] and "maturity" in changed["warnings"][0]
    assert len(run("term")["meta"]["warnings"]) == 2
    card = NOTES.replace("<h3>Future saver", "<p>For members aged between 12 and 19 years of age.</p><h3>Future saver")
    meta = run("accounts", notes=card)["meta"]
    assert "under 20" in meta["conditions"][2] and "12 and 19" in meta["conditions"][3]
    assert meta["partial"] and "differs" in meta["warnings"][0]
    assert "incomplete" in accounts["meta"]["warnings"][0]
    meta = run("accounts", notes=card.replace("no withdrawals", "withdrawals", 1))["meta"]
    assert "Bonus Saver" in meta["warnings"][0] and meta["conditions"][0].startswith("Future Saver")
    assert len(meta["conditions"]) == 3
    for view, prefix in (("home", "<td>First Home TOGETHER"), ("personal", "<td>Overdraft"),
                         ("term", "<td>13 months"), ("accounts", "<td>Bonus Saver")):
        before = run(view)["results"]
        for style in ('style="text-decoration:line-through"', 'hidden', 'style="display:none"'):
            damaged = PAGE.replace("<tr>" + prefix, f"<tr {style}>" + prefix)
            result = run(view, page=damaged)
            assert result["meta"]["partial"] and result["meta"]["skipped_count"] == 1
            index = 2 if view in ("home", "personal") else 1 if view == "term" else 0
            assert result["results"] == before[:index] + before[index+1:]
    for view in cli.PRODUCTS:
        rows, _, _ = cli.parse(PAGE, view)
        records, _ = cli.grid(PAGE, view)
        for i, record in enumerate(records):
            for bad in ("", "TBC", "<del>4.10% p.a.</del>"):
                broken = record.rsplit("<td>", 1)[0] + "<td>" + bad + "</td></tr>"
                result = run(view, page=PAGE.replace(record, broken, 1))
                assert result["meta"]["partial"] and result["meta"]["skipped_count"] == 1
                assert result["results"] == rows[:i] + rows[i+1:]
    for bad in (PAGE.replace("First Home TOGETHER", ""),
                PAGE.replace(cli.grid(PAGE, "home")[0][2], "")):
        partial = run("home", page=bad)
        assert partial["meta"]["partial"] and all("5.39" not in r["rate_text"] for r in partial["results"])
    repeated = cli.grid(PAGE, "term")[0][1]
    assert run("term", page=PAGE.replace(repeated, repeated * 2))["meta"]["skipped_count"] == 2
    for bad in ("", cli.nzfetch.Blocked("403"), NOTES.replace("no withdrawals", "withdrawals")):
        m = run("accounts", notes=bad)["meta"]
        assert m["partial"] and m["warnings"] and m["returned"] == 5
    for page in ("", PAGE[:-10], PAGE.replace("Term</td>", "Fee</td>"),
                 PAGE.replace("20% deposit", "30% deposit"), PAGE + '<a rel="next">'):
        run("home", page=page, code=6)
    run("term", page=PAGE.replace("% p.a.", ""), code=6)
    run("unknown", code=2)
    run("term", "--page", "2", code=2)
    run("home", page=cli.nzfetch.Blocked("403"), code=4)
    run("personal", page=cli.nzfetch.FetchError("timeout"), code=5)
    run("term", page=PAGE.replace("</html>", '<a href="?page=2">Next</a></html>'), code=6)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
    assert run("term", page=limited, code=4)["error"]["retry_after"] == "120"


if __name__ == "__main__":
    report = audit_skill(ROOT)
    check()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
