#!/usr/bin/env python3
"""Check a trimmed quarterly sample and the live listing."""
import json
from datetime import date
from pathlib import Path

import cli

SAMPLE = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())
PAGE = "<html>" + "".join(f'<a href="{u}" aria-label="{label}"></a>' for label, u in SAMPLE["links"]) + "</html>"
TODAY = date(2026, 12, 23)


def check_fixture():
    end, url = cli.discover(PAGE, TODAY)
    assert end == date(2026, 3, 31) and "Q3_Mar_2026" in url
    label, count, value = SAMPLE["rows"]["311"]
    assert cli.amounts((label, int(count), int(value))) == {"infringements": 5213, "fines_aud": 1585051}


if __name__ == "__main__":
    check_fixture()
    print("[PASS] fixture quarter and Chadstone values")
    data = cli.read(["systems", "--limit", "500"])
    if "error" in data:
        if data["error"]["code"] in (4, 5):
            print("[SKIP] network error", data["error"])
        else:
            raise SystemExit(data["error"])
    else:
        meta = data["meta"]
        assert len(data["results"]) == meta["systems"] > 2
        print("[PASS] live quarter", meta["period_end"], meta["site_rows"], "site rows", meta["statewide_total"])
