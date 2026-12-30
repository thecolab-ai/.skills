#!/usr/bin/env python3
"""Check plan fields and unavailable states without network access."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "tests/fixtures/cards.html").read_text(encoding="utf-8")


def run(*args, page=PAGE, code=0, final=cli.URL):
    reply = page if isinstance(page, Exception) else (page.encode(), "text/html", final)
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=[reply]) as fetch:
        data = cli.lookup([*args, "--json"])
    assert data.get("error", {}).get("code", 0) == code, data
    assert data["meta"]["source_url"] == cli.URL and data["meta"]["retrieved_at"].endswith("Z")
    if code == 2:
        fetch.assert_not_called()
    if code:
        assert data["results"] == []
    return data


def check_fixtures():
    data = run()
    meta = data["meta"]
    assert meta["paging_complete"] and meta["returned"] == meta["total"] == 3 and meta["latest_data"] is None
    year, four, week = data["results"]
    assert year["price_nzd"] == "450" and year["allocation_period"] == "28 days"
    assert year["inclusions"][0] == "12GB NZ Data" and "reduced speeds" in year["inclusions"][1]
    assert "12GB BONUS" in year["bonus"] and "Double Data" in year["badge"]
    assert four["price_nzd"] == "9" and four["inclusions"][0] == "350MB NZ Data"
    assert week["price_nzd"] == "6" and "Skinny to Skinny" in week["inclusions"][-1]
    assert run("--period", "4-week")["results"] == [four]
    assert run("--period", "7-day")["results"] == [week]
    assert run("--period", "52-week")["results"] == [year]
    run("--period", "monthly", code=2)
    run("--page", "2", code=2)
    assert year["heading"] == "156GB Endless Data"
    assert run("--period", "“4–Wēek”")["results"] == [four]
    run(final=cli.URL + "/maintenance", code=6)
    run("--period", "52-week", page=PAGE.replace("156GB", "130GB"), code=6)
    run(page=PAGE.replace("12GB NZ Data", "12.0GB NZ Data"))
    assert run(page=PAGE.replace("12GB NZ Data", "12000MB NZ Data"))["meta"]["returned"] == 3
    mismatch = PAGE.replace("12GB NZ Data", "120MB NZ Data")
    assert run(page=mismatch)["meta"]["skipped_names"] == ["52-week card #50"]
    run("--period", "52-week", page=mismatch, code=6)
    for page in (PAGE.replace("156GB", "130GB"), PAGE.replace("$450", "$499", 1),
                 PAGE.replace("data-combo-id", "id", 1),
                 PAGE.replace("7-day", "daily"), PAGE.replace("reduced speeds", ""),
                 PAGE.replace("Free Voicemail", "", 1), PAGE.replace("12GB NZ Data", "0GB NZ Data"),
                 PAGE.replace("28 days:", "4 days:"), PAGE.replace("combo_block_footer", "lost", 1),
                 PAGE.replace("combo-block-header", "lost", 1), PAGE.replace("to NZ and AU", "to NZ only", 1)):
        result = run(page=page)
        meta = result["meta"]
        assert meta["partial"] and meta["skipped"] == 1 and meta["total"] == 3 and meta["returned"] == 2
        assert meta["skipped_names"] in (["52-week card #50"], ["7-day card #11"])
    for page in ("", PAGE[:-10], PAGE.replace("New mobile", "All mobile"), PAGE + '<div class="combo_block_footer">',
                 PAGE.replace("combo_block_footer", "lost"), PAGE + '<a rel="next">',
                 PAGE + '<a href="?page=2" rel="nofollow next">Next</a>'):
        run(page=page, code=6)
    dup = PAGE[PAGE.index('<div class="combo_block '):PAGE.index('<div class="combo_block ', PAGE.index('data-combo-id'))]
    assert run(page=PAGE.replace("</html>", dup + "</html>"))["meta"]["skipped_names"] == ["52-week card #50"]
    terms = (ROOT / "tests/fixtures/terms.html").read_text(encoding="utf-8")
    assert "Boxing Day" not in " ".join(run(page=PAGE + "<!--" + terms + "-->")["meta"]["notes"])
    page = PAGE.replace("</html>", terms + "</html>")
    notes = " ".join(run("--period", "52-week", page=page)["meta"]["notes"])
    assert "Existing Skinny credit" in notes and "Standard rates" in notes and "summer only" in notes
    assert "Boxing Day" not in notes
    notes = " ".join(run("--period", "4-week", page=page)["meta"]["notes"])
    assert "8 January, 5pm" in notes and "$13 and $17" in notes and "eligible $17" in notes and "auto-renew" in notes
    assert "52-week" not in notes
    assert "auto-renew" in " ".join(run("--period", "7-day", page=page)["meta"]["notes"])
    endless = ('25GB NZ Data</p></div></div><div class="combo_block_item"><div class="combo_block_detail">'
               '<p class="combo_block_detail_title">Endless NZ Data</p>'
               '<p class="combo_block_detail_subtitle">at reduced speeds')
    for amount in ("600MB", "350MB"):
        page = page.replace(amount + "<span>", "Endless<span>").replace(amount + " NZ Data", endless)
    annual, four, week = run(page=page)["results"]
    output = io.StringIO()
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(page.encode(), "text/html", cli.URL)), redirect_stdout(output):
        assert cli.main([]) == 0
    assert "156GB Endless Data" in output.getvalue() and "Reduced speed maximum 1.2 Mbps" in output.getvalue()
    assert annual["reduced_speed_max_mbps"] is None
    assert four["reduced_speed_max_mbps"] == 1.5 and week["reduced_speed_max_mbps"] == 1.2
    assert run(page=page.replace("of 25GB", "of 30GB"))["results"][-1]["reduced_speed_max_mbps"] is None
    run(page=cli.nzfetch.Blocked("challenge"), code=4)
    run(page=cli.nzfetch.FetchError("timeout"), code=5)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
    assert run(page=limited, code=4)["error"]["retry_after"] == "120"


if __name__ == "__main__":
    report = audit_skill(ROOT)
    check_fixtures()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
