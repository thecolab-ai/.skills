#!/usr/bin/env python3
"""Check plan fields and unavailable states without network access."""
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "tests/fixtures/cards.html").read_text(encoding="utf-8")
INDEX = (ROOT / "tests/fixtures/index.html").read_text(encoding="utf-8")


def run(*args, page=PAGE, index=INDEX, code=0):
    with patch.object(cli, "fetch", side_effect=[page, index]) as fetch:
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
    assert meta["paging_complete"] and meta["returned"] == meta["total"] == 2 and meta["latest_data"] is None
    year, month = data["results"]
    revised = PAGE.replace("AU)^", "AU)*").replace("strong>*", "strong>^").replace(
        "DATA</strong>^", "DATA</strong>").replace("(no extra cost)", "(no extra cost) §")
    assert run(page=PAGE.replace("That's", "That’s"))["results"] == [year, month]
    assert run(page=revised)["results"] == [year, month]
    assert year["price_nzd"] == "390.00" and year["plan"] == "Example" and "20GB" in year["hotspot"]
    assert "15Mbps" in year["mobile_data"] and "NZ & AU" in year["calls_texts"]
    assert month["price_nzd"] == "20.00" and "6GB" in month["mobile_data"] and "🚀" not in month["mobile_data"] and "plan data" in month["hotspot"]
    assert run("--period", "365-day")["results"] == [year]
    assert run("--period", "monthly")["results"] == [month]
    run("--period", "annual", code=2)
    run("--page", "2", code=2)
    assert run("--period", "“365–dāy”")["results"] == [year]
    assert year["video"] == "Good for 720p, HD" and "hotspot_after_cap" not in month
    extra = ("<p>§ High-speed hotspot is up to 20GB a month on Example, then 1.2Mbps for the rest of the month.</p>"
             "<p>To standard numbers, excludes short codes and premium numbers.</p>")
    decorated = PAGE.replace("<h2>Example", "<div>Buy 1 Get 1 Free</div><h2>Example").replace("</html>", extra + "</html>")
    data = run(page=decorated, index=INDEX.replace("EXAMPLE -", "“EXĀMPLE” –"))
    card = data["results"][0]
    assert card["hotspot_period"] == "monthly" and card["hotspot_after_cap"] == "1.2Mbps"
    assert card["offer_label"] == "Buy 1 Get 1 Free" and "offer_label" not in data["results"][1]
    assert "premium numbers" in data["meta"]["notice"]
    multi = decorated.replace("20GB a month on Example,", "5GB a month on Mini, 20GB on Example and 50GB on Max,")
    assert run(page=multi)["results"][0] == card
    for bad in (PAGE.replace("$390.00", "$300.00"), PAGE.replace("365 Days", "mth"),
                PAGE.replace("15Mbps", ""), PAGE.replace("20GB", "0GB"),
                decorated.replace("on Example,", "on Example Plus,"),
                decorated.replace("on Example,", "on Example and 10GB on Example,"),
                multi.replace("20GB on Example", "1.20GB on Example"),
                decorated.replace("20GB a month", "15GB a month"), PAGE.replace("Price:", "Other:", 1)):
        data = run(page=bad)
        assert data["results"] == [month] and data["meta"]["total"] == 2
        assert data["meta"]["skipped_rows"] == ["EXAMPLE 365-day"] and data["meta"]["skipped"] == 1
        assert not data["meta"]["paging_complete"] and "EXAMPLE" in data["meta"]["notice"]
        run("--period", "365-day", page=bad, code=6)
    assert run(page=PAGE.replace("Buy Basic", "Buy Example"))["results"] == [year]
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=[
            (PAGE.encode(), "text/html", cli.URL), (INDEX.encode(), "text/html", cli.URL)]):
        assert cli.lookup([])["error"]["code"] == 6
    for bad in ("", PAGE[:-10], PAGE.replace("swiper-slide", "other", 1), PAGE.replace("Standard", "Selected"),
                PAGE.replace("NZD", "AUD"), PAGE + '<a rel="next">', PAGE + '<a rel = "next">'):
        run(page=bad, code=6)
    for bad in ("", INDEX[:-10], INDEX.replace("BASIC", "OTHER"),
                INDEX.replace("</html>", "<div>OTHER - Monthly Prepay Plan</div></html>")):
        run(index=bad, code=6)
    run(index=INDEX.replace("BASIC&nbsp;- Monthly", "BASIC - 365 Days"), code=6)
    run(index=cli.nzfetch.FetchError("timeout"), code=5)
    run(page=cli.nzfetch.Blocked("challenge"), code=4)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
    assert run(index=limited, code=4)["error"]["retry_after"] == "120"


if __name__ == "__main__":
    report = audit_skill(ROOT)
    check_fixtures()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
