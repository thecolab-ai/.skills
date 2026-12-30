#!/usr/bin/env python3
"""Check boundary ambiguity and a live council lookup."""
import json
from pathlib import Path

import cli

SAMPLE = json.loads((Path(__file__).parents[1] / "tests/fixtures/source-sample.json").read_text())


def fixtures():
    rows, skipped, unknown = cli.select(SAMPLE, [6, 1], (138.61, -34.995))
    assert not skipped and not unknown and len(rows) == 2 and all(r["on_boundary"] for r in rows)
    assert rows[0]["green_waste"] == "Alternate Mondays Week 2"
    assert rows[1]["recycling"] == "Alternate Tuesdays Week 1"


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture adjoining waste areas")
    doc = cli.lookup(["--point", "138.611", "-34.977"])
    if doc.get("error", {}).get("code") in (4, 5):
        print("[SKIP] live", doc["error"]["message"])
    elif doc["meta"].get("total") == 0:
        assert "error" not in doc and "No collection areas listed" in doc["meta"]["scope"]
        print("[PASS] live: no collection areas listed")
    else:
        assert doc["results"], doc.get("error")
        print("[PASS] live", doc["meta"]["returned"], "of", doc["meta"]["total"])
