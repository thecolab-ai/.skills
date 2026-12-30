#!/usr/bin/env python3
"""Check both fixtures, then fetch one pass with exclusions."""
from contextlib import redirect_stdout
from datetime import datetime, timezone
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests/fixtures"
STAMP = "2026-04-24T15:41:29+12:00"


def invoke(kind, args=()):
    with redirect_stdout(io.StringIO()) as output:
        code = cli.main([kind, *args, "--json"])
    data = json.loads(output.getvalue())
    assert data["meta"]["source_url"].startswith("https://www.doc.govt.nz/")
    assert data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and data["results"] == []
    return code, data


def sample(kind):
    url = cli.PAGES[kind]
    excluded = url + ("campsite-pass" if kind == "campsite" else "backcountry-hut-pass") + "-exclusions/"
    index = "<urlset>" + "".join(f"<url><loc>{u}</loc><lastmod>{STAMP}</lastmod></url>"
                                  for u in (url, excluded)) + "</urlset>"
    return [index, *( (FIXTURES / f"{kind}{suffix}.html").read_text(encoding="utf-8")
                      for suffix in ("", "-exclusions"))]


def run(kind, pages, expected, redirect=None, args=()):
    replies = iter(pages)

    def download(url, **options):
        body = next(replies)
        if isinstance(body, Exception):
            raise body
        final = redirect(url) if redirect else url
        return body.encode(), "text/html", final

    with patch.object(cli, "datetime", wraps=datetime) as clock, patch.object(
            cli.nzfetch, "fetch_bytes", side_effect=download):
        clock.now.return_value = datetime(2026, 12, 23, tzinfo=timezone.utc)
        code, data = invoke(kind, args)
        assert code == expected, data.get("error")
        return data


def fixtures():
    for kind in cli.PAGES:
        data = run(kind, sample(kind), 0)
        row, = data["results"]
        ex = row["exclusions"]
        assert data["meta"]["latest_data"] == ex["latest_data"] == STAMP
        assert data["meta"]["paging_complete"] and ex["source_url"].endswith("-exclusions/")
        if kind == "campsite":
            assert list(row["prices_nzd"].values()) == ["$295.00", "$147.50", "Free"]
            assert any("$3 fee per pass user per night" in line for line in row["conditions"])
            assert any(line.startswith("The Pass can be used for a maximum of seven nights")
                       for line in row["conditions"])
            fee, = [line for line in row["conditions"] if "$10 booking fee" in line]
            assert fee.startswith("For bookable campsites")
            assert any(line.startswith("For non-bookable/self-registration campsites")
                       and "On arrival" in line for line in row["conditions"])
            assert ex["listed_entries"] == 25
            groups = ex["sections"]["Individual campsite exclusions"]
            assert {"region": "Nelson Lakes", "entries": [
                "Kerr Bay Campsite excluded 19 October to 30 April inclusive"]} in groups
            assert groups[-1]["entries"] == ["Twelve Mile Delta Campsite"]
        else:
            assert list(row["prices_nzd"].values()) == ["$140", "$70", "Free"]
            assert "non-bookable" in row["introduction"]
            private = ex["sections"][cli.HEADINGS[kind][2]]
            assert private[1] == {"region": "Bay of Plenty", "entries": ["Te Whare Okioki", "Te Rereatukahia Hut"]}
            walks = ex["sections"][cli.HEADINGS[kind][-2]]
            assert "Routeburn Track: 1 November to 30 April inclusive" in walks[0]["entries"]
            assert ex["sections"][cli.HEADINGS[kind][0]][0]["entries"][0] == "Cape Brett Hut"


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture prices, conditions and exclusions")
    code, data = invoke("hut")
    if code in (4, 5):
        print("[SKIP] live", data["error"]["message"])
    elif code:
        print("[FAIL] live", data["error"]["message"])
        raise SystemExit(code)
    else:
        row, = data["results"]
        assert row["prices_nzd"] and row["exclusions"]["listed_entries"] > 0
        print("[PASS] live hut pass", data["meta"]["latest_data"], row["exclusions"]["listed_entries"])
