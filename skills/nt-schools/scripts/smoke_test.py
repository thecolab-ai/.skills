#!/usr/bin/env python3
"""Check published school flags and fetch a live regional sample."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli

SKILL = Path(__file__).resolve().parents[1]
CSV = (SKILL / "tests/fixtures/schools.csv").read_bytes()
REGIONS = ("Darwin", "Barkly")


def fixture():
    with patch.object(cli, "MIN_ROWS", 3), patch.object(cli, "REGIONS", REGIONS):
        (first, remote, missing), skipped = cli.parse(CSV)
    assert first["sector"] == "Government" and "0820" in first["physical_address"]
    assert remote["published_flags"]["faft"] == "Yes" and remote["ntg_remote_definition"] == "Remote Category 3"
    assert missing["sector"] is missing["region"] is missing["ntg_remote_definition"] is None
    assert missing["published_flags"]["preschool"] == "No"
    print("[PASS] fixture region, sector, stage flags and remote definition")


def main():
    fixture()
    with redirect_stdout(io.StringIO()) as out:
        code = cli.main(["--region", "Barkly", "--json"])
    data = json.loads(out.getvalue())
    if code:
        marker = "SKIP" if code in (4, 5) else "FAIL"
        print(f"[{marker}] {data['error']['message']}")
        return int(marker == "FAIL")
    meta = data["meta"]
    assert len(data["results"]) == meta["matched_entries"]
    assert all(r["region"] == "Barkly" and r["name"] for r in data["results"])
    print(f"[PASS] live Barkly {meta['matched_entries']} of {meta['total_entries']} directory entries")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
