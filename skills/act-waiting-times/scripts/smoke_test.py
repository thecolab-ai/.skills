#!/usr/bin/env python3
"""Exercise the captured listing and a single live request."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from pathlib import Path

import cli

SAMPLE = (Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "source-sample.html").read_text()
NOW = datetime.fromisoformat("2026-12-23T21:45:00+11:00")


def check_fixture():
    rows = cli.parse(SAMPLE, NOW)
    assert len(rows) == 7
    by_name = {r["facility"]: r for r in rows}
    ed = by_name["Canberra Hospital Emergency Department"]
    assert ed["patients_waiting"] == 5 and ed["wait_h_mm"] == "1:58"
    assert ed["measure"] == cli.MEASURES["ED"]
    centre = by_name["Gungahlin Walk-in Centre"]
    assert centre["patients_waiting"] == 0 and centre["wait_h_mm"] == "0:59"
    assert centre["measure"] == cli.MEASURES["WIC"]
    print("[PASS] fixture ED estimate, walk-in average and published zero queue")


def main():
    check_fixture()
    with redirect_stdout(io.StringIO()) as out:
        code = cli.main(["--json"])
    data = json.loads(out.getvalue())
    if code in (4, 5):
        print(f"[SKIP] live wait times exit code {code}: {data['error']['message']}")
        return 0
    if code:
        print(f"[FAIL] live wait times exit code {code}: {data['error']['message']}")
        return 1
    assert len(data["results"]) == 7 and data["meta"]["paging_complete"]
    assert all(r["updated_at"] and r["wait_h_mm"] and r["patients_waiting"] >= 0
               for r in data["results"] if r["reading_state"] == "reported")
    if not data["meta"]["reported"]:
        print("[SKIP] live source has no fresh readings")
    else:
        print(f"[PASS] live {data['meta']['reported']} dated readings across seven facilities")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
