#!/usr/bin/env python3
"""Check fee and rate boundaries offline."""
import json
from pathlib import Path
import re
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "tests/fixtures/fees.html").read_text()


def run(card, *extra, page=PAGE, code=0, final=cli.URL):
    reply = page if isinstance(page, Exception) else (page.encode(), "text/html", final)
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=[reply]) as request:
        data = cli.lookup([card, *extra, "--json"])
    assert data.get("error", {}).get("code", 0) == code, data.get("error")
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"] == cli.URL
    if code == 2:
        request.assert_not_called()
    if code:
        assert data["results"] == []
    return data


def check():
    for card, count in (("mastercard", 14), ("card", 10)):
        data = run(card)
        info, rows = data["meta"], data["results"]
        assert info["total"] == info["returned"] == count and info["latest_data"] is None
        assert info["paging_complete"] and not info["partial"]
        fees = {r["label"]: r["quoted_amounts"] for r in rows}
        assert fees["Account Fee"] == ["$50", "$25"] and fees["Standard Interest Rate"] == ["28.95%"]
        if card == "mastercard":
            assert fees["Cash Advance Interest Rate"] == ["29.50%"]
            assert fees["Cash Advance Fee (International)"] == ["$3", "$6.50"]
            assert fees["International Transaction Fee"] == ["1.4%"]
        else:
            assert fees["Fixed Instalment Plan Prepayment Fee"] == ["$0"]
            assert "Cash Advance Interest Rate" not in fees
        section = PAGE.split(cli.SECTIONS[card][0])[1].split(cli.SECTIONS[card][2])[0]
        parts = re.findall(r'<div class="fees-row">.*?</p></div></div>', section, re.S)
        assert len(parts) == count
        for pos, part in enumerate(parts):
            token = rows[pos]["quoted_amounts"][-1]
            for wrapped in ("<!--" + part + "-->", "<template>" + part + "</template>"):
                result = run(card, page=PAGE.replace(section, section.replace(part, wrapped, 1)))
                assert result["meta"]["partial"] and result["meta"]["missing_labels"] == [rows[pos]["label"]]
                assert result["results"] == rows[:pos] + rows[pos + 1:]
            for outer in ("<del>", "<div hidden>", '<div style="display:none">',
                          '<div style="visibility: hidden">', '<div aria-hidden="true">'):
                wrapped = outer + part + ("</del>" if outer == "<del>" else "</div>")
                result = run(card, page=PAGE.replace(section, section.replace(part, wrapped, 1)))
                assert result["meta"]["partial"] and result["meta"]["skipped_count"] == 1
                assert result["results"] == rows[:pos] + rows[pos + 1:]
            for bad in ("", part + part, part.replace(token, ""), part.replace(token, "<del>" + token + "</del>"),
                        part.replace('class="fees-row"', 'class="fees-row" hidden')):
                result = run(card, page=PAGE.replace(section, section.replace(part, bad, 1)))
                assert result["meta"]["partial"]
                assert result["results"] == rows[:pos] + rows[pos + 1:]
                if not bad:
                    assert result["meta"]["missing_labels"] == [rows[pos]["label"]]
                else:
                    assert result["meta"]["skipped_count"] == (2 if bad == part + part else 1)
    for page in ("", PAGE[:-10], PAGE.replace("Q Card Interest rates", "Other"),
                 PAGE.replace('class="fees-container"', 'class="fees-container" hidden'),
                 PAGE + '<a rel="next">', PAGE.replace("canonical", "wrong")):
        run("card", page=page, code=6)
    for sign in ("-", "−", "– ", "&minus;", "+"):
        bad = PAGE.replace("28.95%", sign + "28.95%")
        result = run("card", page=bad)
        assert result["meta"]["partial"] and result["meta"]["returned"] == 9
        assert all(r["kind"] == "credit-fee" for r in result["results"])
    for bad in ("$6.501", "$6,500", "$-6.50", "TBC", "6.50", "$6&thinsp;500", "$6. 50", "$6 .50"):
        data = run("mastercard", page=PAGE.replace("$6.50", bad))
        assert data["meta"]["partial"] and data["meta"]["skipped_count"] == 1, bad
        assert all(r["label"] != "Cash Advance Fee (International)" for r in data["results"])
    assert run("card", page=PAGE.replace("p.a.", "monthly"))["meta"]["partial"]
    run("card", page=PAGE.replace("</html>", '<link rel="alternate next" href="/2"></html>'), code=6)
    run("card", final=cli.URL.rstrip("/"))
    run("card", final=cli.URL + "?page=2", code=6)
    run("unknown", code=2)
    run("card", "--page", "2", code=2)
    run("card", page=cli.nzfetch.Blocked("challenge"), code=4)
    run("mastercard", page=cli.nzfetch.FetchError("unavailable"), code=5)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
    assert run("card", page=limited, code=4)["error"]["retry_after"] == "120"


if __name__ == "__main__":
    report = audit_skill(ROOT)
    check()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
