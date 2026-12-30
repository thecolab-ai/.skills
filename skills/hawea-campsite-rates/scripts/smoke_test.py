#!/usr/bin/env python3
"""Check both site types with trimmed fixtures, then the live park pages."""
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli

ROOT = Path(__file__).resolve().parents[1]
INDEX = "<urlset>" + "".join(f"<url><loc>{url}</loc><lastmod>{year}-09-19T09:27:05+12:00</lastmod></url>"
                             for url, year in [(cli.POWER, 2026), (cli.TENT, 2026), (cli.TERMS, 2023)]) + "</urlset>"
TERMS = f"""<html><link rel="canonical" href="{cli.TERMS}" />
<h2>The camp booking policy</h2>
<ul><li>Prices may change without prior notification</li>
<li>Minimum stay periods may be enforced during peak holiday periods/weekends</li>
<li>A 2% surcharge fee applies for all payments made via card</li></ul>
<h2>Good Neighbour Policy</h2><h2>REBOOKING POLICY (SUMMER PERIOD)</h2>
<ul><li>All Powered site bookings are to be allocated as 1 Family per site</li></ul>
<h2>Damage and Missing Items</h2></html>"""
POWER, TENT = [(ROOT / "tests/fixtures" / (f + ".html")).read_text(encoding="utf-8")
               for f in ("powered", "unpowered")]


def run(expected=0, args=(), index=INDEX, terms=TERMS, power=POWER, tent=TENT):
    replies = [(body.encode(), "text/html", url) if isinstance(body, str) else body
               for url, body in zip((cli.INDEX, cli.TERMS, cli.POWER, cli.TENT), (index, terms, power, tent))]
    with patch.object(cli, "datetime", wraps=datetime) as clock, patch.object(
            cli.nzfetch, "fetch_bytes", side_effect=replies):
        clock.now.return_value = datetime(2026, 12, 24, tzinfo=cli.NZ)
        data = cli.lookup(list(args))
    assert data.get("error", {}).get("code", 0) == expected, data.get("error")
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"].startswith(cli.BASE)
    if expected:
        assert data["error"]["code"] == expected and not data["results"]
    return data


def fixture():
    doc = run()
    m = doc["meta"]
    assert m["returned"] == m["total"] == 6 and m["paging_complete"] and not m["partial"]
    assert "stale" in str(m["warnings"]) and "2%" in m["conditions"]["card"]
    r = doc["results"]
    assert r[0]["included"] == "2 adults" and r[1]["included"] == "2 people"
    assert r[1]["extra_adult_per_night"] == "$25" and "Waitangi" in r[1]["season"]
    assert r[4]["extra_adult_per_night"] == "$30" and r[5]["base_per_night"] == "$23"
    assert all(t["child_5_to_15_per_night"] == "$15" and t["under_5"] == "free" for t in r)


if __name__ == "__main__":
    fixture()
    print("[PASS] fixture")
    data = cli.lookup([])
    if data.get("error", {}).get("code") in (4, 5):
        print("[SKIP] live", data["error"]["message"])
    elif "error" in data:
        print("[FAIL] live", data["error"]["message"])
        raise SystemExit(6)
    else:
        meta = data["meta"]
        assert meta["returned"] and meta["conditions"]
        print("[PASS] live", meta["latest_data"], meta["returned"], meta["skipped"])
