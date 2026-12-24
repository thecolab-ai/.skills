#!/usr/bin/env python3
"""Check both NSW fisheries pages and their offline excerpts."""
from datetime import date
from pathlib import Path
from unittest.mock import patch

import cli


def check_fixtures():
    fixtures = Path(__file__).resolve().parents[1] / "tests/fixtures"
    fees, rules = [(fixtures / (k + ".html")).read_text() for k in cli.PAGES]
    today = date(2026, 12, 23)
    schedule = cli.parse(fees, "fees", today)
    assert schedule["fees_aud"] == {"three days": "7", "one month": "14", "one year": "35", "three years": "85"}
    assert "$8" in schedule["sections"]["Replace a lost or stolen receipt"][0]
    assert "not issued for three-day" in schedule["sections"]["Carry proof of payment"][-1]
    result = cli.parse(rules, "exemptions", today)
    assert result["page_modified"] == "2026-12-21" and not result["warning"]
    assert "Health Care Cards" in result["sections"]["Cards that do not qualify"][0]
    assert "Boat Harbour Bridge" in result["sections"]["Tweed concession area"]
    assert result["sections"]["Tweed concession area"][-1].endswith("in the concession area.")
    assert cli.parse(fees, "fees", date(2028, 1, 1))["warning"]
    for bad in ("", fees[:-20], fees.replace("$14", ""), fees.replace("one year", "three days"),
                fees.replace("<main>", '<main><a rel="next">'), fees.replace("<ul>", "<table>"),
                fees.replace("2026-12-21", "2099-01-01"), fees.replace("</li>", "", 1),
                rules.replace("Fingal Head", ""), rules.replace("Cards that do not qualify", "Cards")):
        try:
            cli.parse(bad, "exemptions" if "/exemptions" in bad else "fees", today)
        except ValueError:
            continue
        raise AssertionError("Damaged fisheries page accepted")
    assert cli.lookup(["unknown"])["error"]["code"] == 2
    for exc, code in [(cli.nzfetch.RateLimited("429", retry_after="30"), 4),
                      (cli.nzfetch.Blocked("403"), 4), (cli.nzfetch.FetchError("timeout"), 5)]:
        with patch.object(cli.nzfetch, "fetch_text", side_effect=[fees, exc]):
            failure = cli.lookup([])
            assert failure["error"]["code"] == code and not failure["results"]
            assert failure["meta"]["source_url"] == cli.PAGES["exemptions"]
            if isinstance(exc, cli.nzfetch.RateLimited):
                assert failure["error"]["retry_after"] == "30"


def main():
    check_fixtures()
    print("[PASS] fixture: fees, proof, exemptions, dates and outages")
    data = cli.lookup([])
    if "error" in data:
        if data["error"]["code"] in (4, 5):
            print("[SKIP] live", data["error"]["message"])
            return 0
        print("[FAIL] live", data["error"])
        return 1
    assert data["meta"]["paging_complete"] and len(data["results"]) == len(cli.PAGES)
    print("[PASS] live", [(r["topic"], r["page_modified"], len(r["sections"])) for r in data["results"]])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
