#!/usr/bin/env python3
"""Check ALDI Mobile plan prices, speed data and live lookup."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch
from zoneinfo import ZoneInfoNotFoundError

import cli


def run(*args):
    with redirect_stdout(io.StringIO()) as buf:
        code = cli.main([*args, "--json"])
    data = json.loads(buf.getvalue())
    assert data["meta"]["source_url"] == cli.URL and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return code, data


def sample_page():
    sample = Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json"
    data = json.loads(sample.read_text())
    card = (data["start"] + "+ Unlimited data rollover 30 day expiry Physical SIM or eSIM 22GB data with rollover "
            "5G enabled, speed caps apply Unlimited standard calls & SMS Included calls & SMS to selected "
            'international destinations <a href="/products/31-5g-mobile-plan">Buy now</a> Learn more '
            'Full plan inclusion & call definitions within the <a href="https://m3.aldimobile.com.au/docs/'
            'critical_information_summary_-_aldimobile_mobile_plans.pdf">Critical Information Summary</a> '
            'See inclusions Data 22GB Standard calls Unlimited Standard SMS Unlimited Standard MMS 1,000 '
            'International calls & SMS to 10 select destinations Unlimited International calls & SMS to 25 select '
            'destinations 80 mins 10 SMS ' + data["speed"] + 'Auto Recharge Available</div></div></div>')
    family = (card.replace("31", "77").replace("mobile-plan", "family-plan").replace("mobile_plans", "family_plans")
              .replace("Mobile Plan", "Family Plan").replace("22GB data</span>", "22GB shared data</span>")
              .replace("expiry", "expiry, up to 3 services").replace("International calls", "International shared calls")
              .replace('promo ">', 'promo ">Double Data on first 2 eligible recharges')
              .replace('5G enabled', 'Bonus 22GB on first 2 recharges 5G enabled'))
    page = (card + family + "Data Plans 365 day expiry "
            "same Family Plan is added within 24 hours of previous plan expiry "
            "same Mobile Plan is added within 24 hours of previous plan expiry "
            "move to a higher value plan data rollover may apply depending on eligibility criteria "
            "New services activated on selected 5G plans between 2 April 2021 and 9 July 2021 "
            "will receive Double Data on their first 2 eligible recharges "
            "Customer Plan Plan Data Allowance Bonus Data $77 5G Family Plan 22GB 22GB How do I claim my Double Data "
            "within 24 hours of the expiration of any previous recharge Must occur consecutively "
            "Double Data starts on activation Double Data is added to the data rollover balance "
            "lower value plan than your current plan, you will lose your current data rollover balance "
            "move from an eligible plan to an ineligible plan, you will no longer receive the Double Data</html>")
    return page, card


def fixtures():
    page, card = sample_page()
    with patch.object(cli, "fetch_text") as fetch:
        assert run("--unknown")[0] == run("--price", "0")[0] == 2
        with patch.object(cli, "ZoneInfo", side_effect=ZoneInfoNotFoundError("Australia/Sydney")):
            assert run()[0] == 3
        fetch.assert_not_called()
        fetch.return_value = page
        assert run("--price", "111")[0] == 2
        code, result = run("--price", "77")
        assert not code and result["meta"]["total"] == 2 and result["meta"]["double_data"]["warning"]
        row, = result["results"]
        assert row["shared"] and row["max_services"] == 3 and row["international_minutes"] == 80
        assert row["base_gb"] == row["bonus_gb"] == 22 and row["speed_cap_mbps"] == 110
        rows, _, offer = cli.parse(page, cli.date(2021, 7, 9))
        assert not offer["warning"] and rows[0]["bonus_gb"] is None
        for bad in ("", page[:-10],
                    '<a href="?p=2" rel="nofollow NEXT">More</a>' + page,
                    '<a href="?page=2">Next</a>' + page,
                    page.replace("22GB 22GB", "22GB ???"), page.replace("Data Plans", ""),
                    page.replace("Speed cap", "Speed"), page.replace("9 July 2021", "9 July 2020"),
                    page.replace(card, ""), page.replace("24 hours", "36 hours"), page.replace(card, card * 2),
                    page.replace("110Mbps", ""), page.replace("</html>", '<a rel = "next"></html>')):
            fetch.return_value = bad
            assert run()[0] == 6
        fetch.side_effect = cli.nzfetch.RateLimited("HTTP 429", retry_after="60")
        code, data = run()
        assert code == 4 and data["error"]["retry_after"] == "60"
        fetch.side_effect = cli.nzfetch.Blocked("HTTP 403")
        assert run()[0] == 4
        fetch.side_effect = cli.nzfetch.FetchError("timeout")
        assert run()[0] == 5


def main():
    fixtures()
    print("[PASS] fixture plans, conditions, dates and errors")
    code, data = run()
    if code:
        skip = code in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", data["error"]["message"])
        return 0 if skip else 1
    assert len(data["results"]) == data["meta"]["total"] and data["meta"]["rollover"]
    print("[PASS] live ALDI Mobile plans", data["meta"]["total"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
