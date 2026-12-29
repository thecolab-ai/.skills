#!/usr/bin/env python3
"""Check a trimmed rotation before making one live request."""
from datetime import date
from pathlib import Path

import cli

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "tests/fixtures/rotation.html").read_text(encoding="utf-8")
TODAY = date(2026, 12, 24)


def fixtures():
    payload = cli.parse(PAGE, TODAY)
    meta = payload["meta"]
    assert meta["latest_data"] == "2026-12-01/2027-01-05"
    assert meta["total"] == meta["returned"] == 2 and not meta["partial"]
    first, second = payload["results"]
    assert first["components"] == ["Italian Brioche Gelato"] and not first["made_to_order_label"]
    assert second["name"] == "SAMPLE & CO" and second["components"] == ["Milk Gelato", "Pretzel"]
    assert second["made_to_order_label"] and second["notes"] == ["Counter only."]


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture: cross-year rotation and counter notes")
    data = cli.lookup([])
    if "error" in data:
        if data["error"]["code"] in (4, 5):
            print("[SKIP]", data["error"]["message"])
        else:
            print("[FAIL]", data["error"]["message"])
            raise SystemExit(1)
    else:
        m = data["meta"]
        assert m["returned"] == len(data["results"])
        assert m["returned"] + m["skipped_count"] == m["total"]
        assert all(r["name"] and r["components"] for r in data["results"])
        print("[PASS] live", m["latest_data"], m["returned"], "of", m["total"])
