#!/usr/bin/env python3
"""Source parser regression tests and one live listing."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli

FIXTURES = Path(__file__).resolve().parents[1] / "tests/fixtures"
PAGE = (FIXTURES / "listing.html").read_text(encoding="utf-8")
URLS = (FIXTURES / "list.xml").read_text(encoding="utf-8")
NS = cli.ET.fromstring(URLS).tag[1:].split("}")[0]
INDEX = f'<sitemapindex xmlns="{NS}"><sitemap><loc>{cli.MAP}</loc></sitemap></sitemapindex>'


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
    with patch.object(cli, "fetch") as fetch:
        fetch.side_effect = [INDEX, URLS]
        code, result = invoke("list", "KūroW")
        assert code == 0 and result["meta"]["total"] == 2 and result["meta"]["returned"] == 1
        assert result["results"][0]["slug"] == "kurow-holiday-park"
        fetch.side_effect = [INDEX, URLS]
        assert invoke("list", "no-such-town")[0] == 2
        fetch.side_effect = [INDEX.replace("</sitemapindex>",
                             f"<sitemap><loc>{cli.ROOT}/operator-sitemap2.xml</loc></sitemap></sitemapindex>")]
        assert invoke("list")[0] == 6
        for bad in ("", URLS[:-12], URLS.replace("loc>", "moved>"), URLS.replace("holidayparks.co.nz", "example.invalid")):
            fetch.side_effect = [INDEX, bad]
            assert invoke("list")[0] == 6
        fetch.side_effect = None
        fetch.return_value = PAGE
        assert invoke("get", "../test")[0] == 2
        code, result = invoke("get", "example-park")
        row, = result["results"]
        assert code == 0 and row["address"] == "1 Example Lane" and row["name"] == "Example Park"
        assert row["advertised_from"] == "From $12.50/night"
        assert row["features"] == ["Pets by arrangement", "Cabins & sites"]
        assert result["meta"]["latest_data"] == "2026-01-03T08:30:45+00:00"
        assert invoke("get", "different")[0] == 6
        for missing in ("", "From $0/night"):
            fetch.return_value = PAGE.replace("From $12.50/night", missing)
            assert invoke("get", "example-park")[1]["results"][0]["advertised_from"] is None
        absent = (FIXTURES / "no-features.html").read_text(encoding="utf-8")
        fetch.return_value = absent
        code, result = invoke("get", "example-estate")
        assert code == 0 and "unknown" in result["meta"]["coverage"]
        row, = result["results"]
        assert row["name"] == "Example Estate" and row["address"] == "1 Example Lane"
        assert row["features"] == [] and row["feature_count"] is None
        for marker in ('<h2 class="operator-section-heading">Park Features</h2>',
                       '<a href="#facilities">Park Features</a>',
                       '<div class="details-gadget-facilities facilities"></div>'):
            fetch.return_value = absent.replace("</body>", marker + "</body>")
            assert invoke("get", "example-estate")[0] == 6
        for broken in (PAGE[:-10], PAGE.replace("operator-address", "moved"), PAGE.replace("2026-", "2999-"),
                       PAGE.replace("/night", "/hour"), PAGE.replace("</li>", "</item>", 1)):
            fetch.return_value = broken
            assert invoke("get", "example-park")[0] == 6
        for exc, expected in [(cli.nzfetch.RateLimited("HTTP 429", retry_after="45"), 4),
                              (cli.nzfetch.Blocked("challenge"), 4),
                              (cli.nzfetch.FetchError("timeout"), 5)]:
            fetch.side_effect = exc
            code, error = invoke("get", "example-park")
            assert code == expected and error["error"].get("retry_after") == exc.retry_after


def main():
    check_fixture()
    print("[PASS] fixture: sitemap coverage, park details, prices and error handling")
    code, data = invoke("get", "glentanner-park")
    if code in (4, 5):
        print(f"[SKIP] live network error: {data['error']['message']}")
        return 0
    if code:
        print(f"[FAIL] live: {data['error']['message']}")
        return code
    row, = data["results"]
    assert "Glentanner" in row["name"] and row["address"]
    assert row["feature_count"] == len(row["features"]) > 0
    print("[PASS] live Glentanner Park name, address and features")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
