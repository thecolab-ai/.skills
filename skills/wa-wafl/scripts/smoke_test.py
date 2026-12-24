#!/usr/bin/env python3
"""Check a trimmed page and one live WAFL response."""
import json
from pathlib import Path

import cli

ROOT = Path(__file__).resolve().parents[1]
DATA = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text())
PAGE = ('<html><table><tr><td></td></tr></table><table><tr><td></td></tr><tr><td></td></tr>'
        '</table><script id="__NUXT_DATA__">' + json.dumps(DATA) + '</script></html>')


def fixtures():
    year, (first, second, bye), skipped, totals = cli.parse(PAGE, 2026)
    assert year == "2027" and not skipped and totals == {"league": 1, "waflw": 2}
    assert first["start_awst"] == "2027-03-25T19:15:00+08:00" and first["home_q4_points"] is None
    assert second["competition"] == "waflw" and second["away"] == "East Perth"
    assert bye["bye"] and bye["start_awst"] is None and bye["home"] == "Swan Districts"
    print("[PASS] fixture times, competitions and bye")


def main():
    fixtures()
    data = cli.lookup([])
    if "error" in data:
        if data["error"]["code"] in (4, 5):
            print("[SKIP] network", data["error"])
            return 0
        print("[FAIL]", data["error"])
        return 1
    m = data["meta"]
    assert m["returned"] + len(m["skipped"]) == m["total"] and m["total"]
    print("[PASS] live", m["returned"], "of", m["total"], "skipped", m["skipped"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
