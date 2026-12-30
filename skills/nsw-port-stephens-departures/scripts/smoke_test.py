#!/usr/bin/env python3
"""Exercise the departure board offline, then one live GET."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from pathlib import Path

import cli

SAMPLE = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())
NOW = datetime.fromisoformat("2026-01-31T00:01:00+00:00")


def fixture():
    listing = {"@type": "ItemList", "url": cli.URL, "numberOfItems": 2,
               "itemListElement": SAMPLE["itemListElement"]}
    return f'''<!-- live-departures:start --><table>
<caption>Last Updated: <time datetime="{SAMPLE['time']}">Local</time></caption>
<thead><tr><th>Operator</th><th>Cruise / Vessel</th><th>Duration</th><th>Key Features</th>
<th>Pricing (AUD)</th><th>Today's Departure Times</th><th>Next Scheduled Departures</th></tr></thead>
<tbody><tr><td>Example Ferry</td><td>Island &amp; Bay · Example <a href="#">Book</a></td>
<td>Not listed</td><td>Info</td><td>Fare</td>
<td>{SAMPLE['current']}</td><td>{SAMPLE['upcoming']}</td></tr></tbody></table>
<!-- live-departures:end -->
<script type="application/ld+json" id="json-ld-departures">{json.dumps(listing)}</script>'''


def check_fixture():
    stamp, rows = cli.parse(fixture(), NOW)
    assert stamp == SAMPLE["time"] and len(rows) == 2
    assert rows[0]["service"] == "Island & Bay" and rows[1]["departure"].startswith("2026-02-01")
    print("[PASS] fixture times and month change")


def main():
    check_fixture()
    with redirect_stdout(io.StringIO()) as out:
        code = cli.main(["--json"])
    data = json.loads(out.getvalue())
    if code in (4, 5):
        print(f"[SKIP] live board exit {code}: {data['error']['message']}")
        return 0
    if code:
        print("[FAIL]", data["error"]["message"])
        return 1
    assert data["meta"]["total"] == len(data["results"])
    assert all(r["operator"] and r["service"] and r["departure"] for r in data["results"])
    print("[PASS] live scheduled departures", len(data["results"]), data["meta"]["board_updated"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
