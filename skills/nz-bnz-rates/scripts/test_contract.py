#!/usr/bin/env python3
"""Exercise the CLI without contacting BNZ."""
import contextlib
import html
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

SKILL = Path(__file__).resolve().parents[1]


def fixture(command):
    tables = json.loads((SKILL / "tests/fixtures/tables.json").read_text(encoding="utf-8"))
    prefix = {"mortgages": "loans", "investments": "term", "rapid-save": "save"}[command]
    parts = []
    for key, _, _, _ in cli.TABLES[command]:
        data = tables[f"{prefix}-{key}"]
        product = "term deposit" if key == "rates-and-fees" else "BNZ Term PIE"
        data.update(bodyTextTop="Test paid per annum LVR",
                    bodyTextBottom=f"Test first $9,000,000 of total deposits. The minimum {product} amount is $2,000.")
        encoded = html.escape(json.dumps(data))
        parts.append(f'<div id="{key}" data-component="RichTextTable" data-parameters="{encoded}"></div>')
    parts.append('<div data-component="SmallPrint"><article>')
    for _, title, _, _ in cli.TABLES[command]:
        parts.extend(f"<p>{text} test.</p>" for text in cli.NOTES[title])
    page = "".join(parts) + "</article></div></html>"
    return page.replace("The Rapid Save rate test.", "The Rapid Save rate requires less than $5,000,000 of total deposits.")


def run(command, response, code=0):
    with patch.object(cli.nzfetch, "fetch_text", return_value=response,
                      side_effect=response if isinstance(response, Exception) else None) as fetch:
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            assert cli.main([command, "--json"]) == code, out.getvalue()
        assert fetch.call_count == (0 if code == 2 else 1)
    doc = json.loads(out.getvalue())
    assert doc["meta"]["retrieved_at"].endswith("Z") and doc["meta"]["publisher"]
    if code:
        assert doc["error"]["code"] == code and doc["results"] == []
    else:
        assert doc["meta"]["source_url"].endswith(cli.PATHS[command])
        assert doc["meta"]["effective_date"] is None and doc["meta"]["complete"]
    return doc


def check_fixtures():
    term = fixture("investments")
    loans = fixture("mortgages")
    save = fixture("rapid-save")
    deposit, pie = run("investments", term)["results"]
    assert deposit["row_count"] == 16 and pie["row_count"] == 15
    assert deposit["rows"][0]["Interest rate p.a."] == "1.70%"
    assert pie["rows"][0] == {"Term": "30 days", "Rate of return p.a.": "1.85%"}
    mortgage, premium = run("mortgages", loans)["results"]
    assert mortgage["rows"][1]["TotalMoney Offset"] == "n/a"
    assert mortgage["conditions"][-1].startswith("Mortgage One —")
    assert premium["rows"][-1]["Premium"] == "1.75% p.a."
    rapid = run("rapid-save", save)
    assert rapid["meta"]["total_rows"] == 3 and "$2 per withdrawal" in rapid["results"][0]["rows"][2]["Rate/Fee"]
    for bad in ("", term[:-10], term.replace("30 days", "31 days"), term.replace("1.70%", ""),
                term.replace("Interest rate", "Gross rate"), term + '<a rel="next">'):
        run("investments", bad, 6)
    run("mortgages", loans.replace("HL:MortgageOne", "Other"), 6)
    run("rapid-save", save.replace("The Rapid Save rate", "Unknown"), 6)
    for amount in ("$0", "$1", "$2"):
        for bad_fee in ("$...", "$.", "$2,", "$1,2.3.4", "$1.2", "$1,00"):
            run("rapid-save", save.replace(amount, bad_fee), 6)
    run("rapid-save", save.replace("$1", "$0").replace("$2", "$1,234.50"))
    for invalid in ("$", "$...", "$1,2.4", "$2,00", "$1.234", ""):
        for amount in ("$9,000,000", "$2,000"):
            for index in (1, 2):
                parts = term.split(amount)
                parts[index] = invalid + parts[index]
                parts[3 - index] = amount + parts[3 - index]
                run("investments", "".join(parts), 6)
        run("rapid-save", save.replace("$5,000,000", invalid), 6)
    run("unknown", None, 2)
    run("mortgages", cli.nzfetch.Blocked("challenge"), 4)
    run("rapid-save", cli.nzfetch.FetchError("timeout"), 5)
    limited = run("investments", cli.nzfetch.RateLimited("429", retry_after="90"), 4)
    assert limited["error"]["retry_after"] == "90"


if __name__ == "__main__":
    report = audit_skill(SKILL)
    check_fixtures()
    print(json.dumps(report, indent=2))
    raise SystemExit(0 if report["ok"] else 1)
