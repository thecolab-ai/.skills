#!/usr/bin/env python3
"""Exercise shade fields and one small live playground search."""
import json
from pathlib import Path

import cli

ROOT = Path(__file__).resolve().parents[1]
LAYER, IDS, DATA = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text())


def fixtures():
    assert cli.layer_time(LAYER).date().isoformat() == "2026-07-07"
    ids, total = cli.page_ids(IDS, 1)
    assert total == 2
    rows = cli.parse(DATA, ids, "Address", "DUNEDIN", 2026)
    assert rows[0]["photo_year"] == 2020 and rows[0]["shade_notes"] is None
    assert rows[0]["play_equipment_shade"] == "2 Some"
    assert rows[0]["spectator_shade"] == "3 Good or excellent"
    assert rows[1]["address"].endswith("(opposite)")


def main():
    fixtures()
    print("[PASS] fixture dates, shade and address")
    data = cli.lookup(["--name", "Wellington Botanic", "--json"])
    if "error" in data:
        print("[SKIP]" if data["error"]["code"] in (4, 5) else "[FAIL]", data["error"]["message"])
        return 0 if data["error"]["code"] in (4, 5) else 1
    assert data["results"] and all("wellington botanic" in r["playground"].lower() for r in data["results"])
    assert any(r["shade_notes"] and r["equipment"] for r in data["results"])
    print("[PASS] live playgrounds", data["meta"]["total"], data["meta"]["latest_data"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
