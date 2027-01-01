#!/usr/bin/env python3
"""Check source structure before making one live request."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli

SAMPLE = (Path(__file__).resolve().parents[1] / "tests/fixtures/tier.html").read_text(encoding="utf-8")


def invoke(topic):
    output = io.StringIO()
    with redirect_stdout(output):
        code = cli.main([topic, "--json"])
    data = json.loads(output.getvalue())
    assert data["meta"]["source_url"].startswith("https://www.mthutt.co.nz/") and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return code, data


def fixture_page():
    page = ('<!-- Last Published: Mon Dec 21 2026 20:18:01 GMT+0000 (Coordinated Universal Time) -->'
            '<html><link href="https://www.mthutt.co.nz/shop-all/mt-hutt-season-pass" rel="canonical"/>'
            '<h1>Mt Hutt Season Pass</h1>Unlimited skiing - From 9am at Mt Hutt No holiday blackouts '
            'Student Passes Eligibility Requirements To be eligible test prior to use.'
            '<div id="pricing-table" data-scroll="mid" class="pricing-tabs">')
    for group in ("adult", "child", "student", "senior", "junior"):
        page += f'<div data-panel="{group}" class="promo-accordion-wrap pricing">{group}'
        if group == "junior":
            page += '<div class="pricing-tab__item-wrap w-condition-invisible"></div>'
        else:
            for tier in ("Renewal", "Super Earlybird", "Earlybird", "In-Season"):
                page += SAMPLE.replace("Earlybird", tier)
        page += "</div>"
    page += '</div><div id="pricing-by-day"></div></html>'
    return page


def check_fixture():
    with patch.object(cli, "fetch_text", return_value=SAMPLE) as fetch:
        assert invoke("unknown")[0] == 2 and not fetch.called
        page = fixture_page()
        fetch.return_value = page
        code, data = invoke("mt-hutt")
        assert not code and data["meta"]["latest_data"] == "2026-12-21T20:18:01+00:00"
        assert data["meta"]["total"] == 16 and data["meta"]["paging_complete"]
        assert data["results"][2]["pass_dollars"] == 1025
        assert data["results"][2]["first_tracks_add_on_dollars"] == 260
        assert invoke("3-peak")[0] == 6
        fetch.return_value = page.replace("2026", "2020")
        _, data = invoke("mt-hutt")
        assert "unknown" in data["meta"]["scope"] and "2020" in data["meta"]["site_published"]
        for broken in ("", page[:-15], page * 2, page + '<a rel="next">', page + '<a rel = next>',
                       page.replace("2026", "2999"), page.replace('tiny">1025', 'tiny">10'),
                       page.replace("1025", ""), page.replace("260", ""), page.replace("senior", "missing"),
                       page.replace("Renewal", "Unknown"), page.replace("First Tracks", "Fares")):
            fetch.return_value = broken
            assert invoke("mt-hutt")[0] == 6
        for exc, expected in [(cli.nzfetch.RateLimited("HTTP 429", retry_after="45"), 4),
                              (cli.nzfetch.Blocked("challenge"), 4),
                              (cli.nzfetch.FetchError("timeout"), 5)]:
            fetch.side_effect = exc
            code, error = invoke("3-peak")
            assert code == expected and error["error"].get("retry_after") == exc.retry_after

    for final, expected in ((cli.URL + cli.PAGES["mt-hutt"] + "/", 0), (cli.URL + cli.PAGES["3-peak"], 6)):
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(page.encode(), "text/html", final)):
            assert invoke("mt-hutt")[0] == expected


def main():
    check_fixture()
    print("[PASS] fixture: source shape, values and errors")
    code, data = invoke("3-peak")
    if code in (4, 5):
        print(f"[SKIP] live: {data['error']['message']}")
        return 0
    if code:
        print(f"[FAIL] live: {data['error']['message']}")
        return code
    assert set(r["group"] for r in data["results"]) == cli.GROUPS
    print("[PASS] live NZSki tier labels")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
