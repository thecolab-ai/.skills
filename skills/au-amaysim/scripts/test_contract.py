#!/usr/bin/env python3
"""Offline repository and amaysim prepaid plan contracts."""
import json
import sys
from pathlib import Path

from smoke_test import fixtures

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import audit_skill  # noqa: E402


if __name__ == "__main__":
    import cli
    from smoke_test import card, run
    from unittest.mock import patch
    sample = Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json"
    cards = "".join(map(card, json.loads(sample.read_text()))).replace("6th January.", "6th January. Activate by 01/01/2020.")
    page = (cards + '"repo:modifyDate":"2026-01-03T08:40:38Z","xdm:text":"&lt;p>New online services only. All for use'
            '<p>New online services only. All for use in Australia. Personal use only.</p></html>')
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(page.encode(), "text/html", cli.URL)):
        result = run()[1]
        assert len(result["results"]) == 2 and "deadline passed" in result["meta"]["warning"]
        assert result["results"][0]["activate_by"] == "2020-01-01" and not result["meta"]["partial"]
        assert run("--kind", "“Dāta–only”")[1]["results"] == result["results"][1:]
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(page.encode(), "text/html", cli.URL + "/archive")):
        assert run()[0] == 6
    for bad in (page.replace('data-base-data="95"', 'data-base-data="95" data-base-price="99"'),
                page.replace("200Mbps", "0Mbps"), page.replace("28 day renewal", "-28 day renewal", 1),
                page.replace("01/01/2020", "31/02/2026"), page.replace("95GB", "100GB"),
                page.replace("three renewals", ""), page.replace("data-mp-price>", "price>", 1),
                page.replace("200Mbps", "2�0Mbps"), page.replace("Unlimited std national", "Unknown"),
                page.replace("data-base-data=\"95\"", 'data-base-data="95" data-plan-id="9999"')):
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(bad.encode(), "text/html", cli.URL)):
            code, partial = run()
            assert code == 0 and partial["results"] == result["results"][1:]
            meta = partial["meta"]
            assert meta["partial"] and meta["skipped_count"] == 1 and meta["total"] == 2
            assert meta["skipped"][0]["plan_id"] == "14095" and meta["skipped"][0]["positions"] == [1]
            assert run("--kind", "mobile")[0] == 6
    duplicate = card(json.loads(sample.read_text())[1]).replace("150Mbps", "100Mbps")
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=((duplicate + page).encode(), "text/html", cli.URL)):
        code, partial = run()
        assert code == 0 and partial["results"] == result["results"][:1]
        assert partial["meta"]["skipped"][0]["positions"] == [1, 3]
        assert partial["meta"]["skipped"][0]["plan_id"] == "17200"
    info = "/sim-plans/28-day-sim-plans/unlimited-95gb"
    summary = "/terms-policies/critical-information-summaries#28d"
    linked = page.replace("Critical Information Summary", f'<a href="{summary}"><u>Critical Information Summary</u></a>', 1)
    linked = linked.replace("</article>", f'<a href="{info}" class="secondary">View plan info</a></article>', 1)
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(linked.encode(), "text/html", cli.URL)):
        mobile, data = run()[1]["results"]
        assert mobile["plan_url"] == "https://" + cli.HOST + info
        assert mobile["summary_url"] == "https://" + cli.HOST + summary
        assert data["plan_url"] is None and data["summary_url"] is None
    result = audit_skill(Path(__file__).resolve().parents[1])
    fixtures()
    print(json.dumps(result))
    raise SystemExit(0 if result["ok"] else 1)
