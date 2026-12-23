#!/usr/bin/env python3
"""Source parser regression tests and one live listing."""
import io
import json
import re
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli

FIXTURES = Path(__file__).resolve().parents[1] / "tests/fixtures"
PAGE = (FIXTURES / "listing.html").read_text(encoding="utf-8")
URLS = (FIXTURES / "list.xml").read_text(encoding="utf-8")
NS = cli.ET.fromstring(URLS).tag[1:].split("}")[0]
INDEX = f'<sitemapindex xmlns="{NS}"><sitemap><loc>{cli.MAPS}1</loc></sitemap></sitemapindex>'


def invoke(*args):
    output = io.StringIO()
    with redirect_stdout(output):
        code = cli.main([*args, "--json"])
    data = json.loads(output.getvalue())
    assert data["meta"]["source_url"] and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return code, data


def check_fixture():
    with patch.object(cli.nzfetch, "fetch_text") as fetch:
        fetch.side_effect = [INDEX, URLS]
        code, result = invoke("list", "NāpiER isite")
        assert code == 0 and result["meta"]["total"] == 2 and result["meta"]["returned"] == 1
        assert result["results"][0]["slug"] == "napier-i-site-visitor-information-centre"
        fetch.side_effect = [INDEX, URLS]
        assert invoke("list", "no-such-town")[0] == 2
        fetch.side_effect = [INDEX.replace("</sitemapindex>",
                             f"<sitemap><loc>{cli.MAPS}2</loc></sitemap></sitemapindex>")]
        assert invoke("list")[0] == 6
        for bad in ("", URLS[:-12], URLS.replace("loc>", "moved>"), URLS.replace("www.isite.nz", "example.invalid")):
            fetch.side_effect = [INDEX, bad]
            assert invoke("list")[0] == 6
        fetch.side_effect = None
        fetch.return_value = PAGE
        assert invoke("get", "../test")[0] == 2
        code, result = invoke("get", "example-isite")
        row, = result["results"]
        assert code == 0 and row["address"] == "1 Example Road\nTown" and row["phone"] == "000 000"
        assert row["opening_times"] == "Weekdays 8am–4pm\nTest Day Closed"
        assert result["meta"]["freshness"] == "unknown"
        assert invoke("get", "different")[0] == 6
        no_hours = re.sub(r'<div class="details-box listing-hours">.*?</div>', "", PAGE, flags=re.S)
        fetch.return_value = no_hours
        assert invoke("get", "example-isite")[1]["results"][0]["opening_times"] is None
        fetch.return_value = no_hours.replace("</main>", '<div class="typography"><p>Hours: <br>Winter only</p></div></main>')
        assert invoke("get", "example-isite")[1]["results"][0]["opening_times"] == "Hours:\nWinter only"
        for broken in (PAGE[:-10], PAGE.replace("Physical Address", "Moved"), PAGE.replace("listing-hours", "changed")):
            fetch.return_value = broken
            assert invoke("get", "example-isite")[0] == 6
        for exc, expected in [(cli.nzfetch.RateLimited("HTTP 429", retry_after="45"), 4),
                              (cli.nzfetch.Blocked("challenge"), 4),
                              (cli.nzfetch.FetchError("timeout"), 5)]:
            fetch.side_effect = exc
            code, error = invoke("get", "example-isite")
            assert code == expected and error["error"].get("retry_after") == exc.retry_after


def main():
    check_fixture()
    print("[PASS] fixture: sitemap coverage, centre details, alternative hours and error handling")
    code, data = invoke("get", "napier-i-site-visitor-information-centre")
    if code in (4, 5):
        print(f"[SKIP] live network error: {data['error']['message']}")
        return 0
    if code:
        print(f"[FAIL] live: {data['error']['message']}")
        return code
    row, = data["results"]
    assert "Napier" in row["name"] and row["address"]
    assert row["phone"] and row["opening_times"]
    print("[PASS] live Napier visitor centre address, phone and opening hours")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
