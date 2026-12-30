#!/usr/bin/env python3
"""Exercise Unity's deposit sections and failures offline."""
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "tests/fixtures/rates.html").read_text()


def run(product, *extra, page=PAGE, code=0, final=cli.URL):
    response = (page.encode(), "text/html", final) if isinstance(page, str) else page
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=[response]) as request:
        data = cli.lookup([product, *extra, "--json"])
    assert data.get("error", {}).get("code", 0) == code, data
    assert data["meta"]["source_url"] == cli.URL and data["meta"]["retrieved_at"].endswith("Z")
    if code == 2:
        request.assert_not_called()
    if code:
        assert data["results"] == []
    return data


def check_tiers():
    for bad in ("Up to $,,", "Up to $9,99"):
        partial = run("savings", page=PAGE.replace("Up to $999", bad))
        assert partial["meta"]["skipped_count"] == 1 and bad in partial["meta"]["skipped"][0]
    duplicate = PAGE.replace("$20,000 and over", "$1000 to $19999")
    assert run("savings", page=duplicate)["meta"]["skipped_count"] == 2
    run("term", page=PAGE.replace("12 months", "1 months"), code=6)
    run("term", page=PAGE.replace("$500", "$,,"), code=6)
    run("term", page=PAGE.replace("$1.5 million", "$.. million"), code=6)
    marked = PAGE.replace("Online saver", "Online saver<sup>*</sup>").replace("email statements", "")
    assert run("savings", page=marked)["meta"]["skipped_count"] == 3


def check():
    data = run("savings")
    meta = data["meta"]
    assert meta["paging_complete"] and not meta["partial"] and meta["latest_data"] is None
    assert meta["total"] == meta["returned"] == 5
    rows = data["results"]
    assert [r["rate_pct_pa"] for r in rows] == ["0.00", "0.25", "0.80", "0.15", "2.15"]
    assert rows[1]["term_or_balance"] == "$1,000 to $19,999"
    assert "internet banking" in rows[0]["conditions"][0] and "existing accounts" in rows[3]["conditions"][0]
    assert "ages 0-10" in rows[-1]["product"]
    rates = run("term")["results"]
    assert [r["term_or_balance"] for r in rates] == ["1 month", "12 months"]
    assert rates[1]["rate_pct_pa"] == "4.25" and "under 18" in " ".join(rates[0]["conditions"])
    for before, after in [("0.25%", ""), ("0.25%", "25%"), ("$1,000 to $19,999", "")]:
        partial = run("savings", page=PAGE.replace(before, after))
        assert partial["meta"]["partial"] and partial["meta"]["skipped_count"] == 1
        assert partial["results"] == rows[:1] + rows[2:]
    for note in ("existing accounts only", "ages 0-10 yrs"):
        assert run("savings", page=PAGE.replace(note, ""))["meta"]["returned"] == 4
    assert run("savings", page=PAGE.replace("email statements", ""))["results"] == rows[3:]
    run("term", final=cli.URL + "archive/", code=6)
    styled = PAGE.replace("Savings accounts", "Savings–accounts").replace("0-10", "0–10")
    styled = styled.replace("Online saver", "“Ōnline–saver”").replace("Loyalty saver", "Loyalty–saver")
    result = run("savings", page=styled)
    assert result["meta"]["returned"] == 5 and "0–10" in result["results"][-1]["product"]
    assert run("savings", page=styled.replace("email statements", ""))["meta"]["skipped_count"] == 3
    assert run("savings", page=styled.replace("existing accounts only", ""))["meta"]["skipped_count"] == 1
    duplicate = run("savings", page=PAGE.replace("$20,000 and over", "Up to $999"))
    assert duplicate["results"] == [rows[1], *rows[3:]]
    assert duplicate["meta"]["skipped_count"] == 2 and duplicate["meta"]["partial"]
    assert all("Up to $999" in item for item in duplicate["meta"]["skipped"])
    run("loans", code=2)
    run("term", "--page", "2", code=2)
    for rel in ('rel = "next"', 'REL="nofollow NEXT"', 'rel=next'):
        run("term", page=PAGE.replace("</html>", f'<a {rel} href="?page=2">More</a></html>'), code=6)
    for page in ("", PAGE[:-10], PAGE.replace("Interest rate", "Fees"), PAGE.replace("12 months", "1 month"),
                 PAGE.replace("$500", ""), PAGE.replace("Maximum deposit", ""), PAGE + '<a rel="next">'):
        run("term", page=page, code=6)
    run("term", page=cli.nzfetch.Blocked("challenge"), code=4)
    run("savings", page=cli.nzfetch.FetchError("unavailable"), code=5)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="60")
    assert run("term", page=limited, code=4)["error"]["retry_after"] == "60"


if __name__ == "__main__":
    report = audit_skill(ROOT)
    check_tiers()
    check()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
