#!/usr/bin/env python3
"""Check Aqwest fees without storing or asserting any live tariff."""
import json
from pathlib import Path
import cli

ROOT = Path(__file__).resolve().parents[1]
F = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text())
PAGE = F["start"] + "".join(
    f"<h2>{heading} </h2>" + F["table"] + rows + "</tbody></table></div></div>"
    for heading, rows in F["sections"]
) + F["end"]


def fixtures():
    rows, m = cli.parse(PAGE, cli.datetime(2026, 7, 1, tzinfo=cli.PERTH))
    assert m["total"] == 7 and not m["partial"] and m["latest_data"] == "2026/2027"
    assert rows[0]["charge"] == "$0.10 per KL" and rows[5]["charge"] == "$1,020.30"
    assert rows[-1]["tax"] == "GST free"
    print("[PASS] fixture bands, GST and sizes")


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
    assert m["latest_data"] and m["currency"] == "AUD"
    assert 0 < m["returned"] == m["verified"] <= m["total"]
    print("[PASS] live", m["latest_data"], m["returned"], "of", m["total"], m["skipped"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
