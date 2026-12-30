#!/usr/bin/env python3
"""Check row spans and one live fee schedule."""
import json
from pathlib import Path

import cli

SAMPLE = json.loads((Path(__file__).parents[1] / "tests/fixtures/source-sample.json").read_text())


def fixtures():
    assert cli.prices(SAMPLE["split"], 2)["per_item"] == ["Households - FREE*", "Commercial - $38"]
    assert cli.prices(SAMPLE["tonne"], 1)["minimum"] == "$26"
    assert cli.prices(SAMPLE["item"], 2)["per_item"] == ["$52"]
    assert "optional" in cli.prices(SAMPLE["secure"], 3)["charge"]


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture unit, split, weight and secure charges")
    doc = cli.lookup([])
    if doc.get("error", {}).get("code") in (4, 5):
        print("[SKIP] live", doc["error"]["message"])
    else:
        assert doc["results"], doc.get("error")
        m = doc["meta"]
        assert m["returned"] + m["skipped_count"] == m["total"]
        assert m["latest_data"] and m["conditions"] and m["paging_complete"]
        print("[PASS] live", m["returned"], "entries", m["skipped"], m["missing_or_renamed"])
