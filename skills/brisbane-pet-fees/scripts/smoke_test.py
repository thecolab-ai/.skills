#!/usr/bin/env python3
"""Check the council's current fee schedules."""
import cli
from test_contract import fixtures

fixtures()
for topic in cli.URL:
    data = cli.lookup([topic])
    if "error" in data:
        if data["error"]["code"] in (4, 5):
            print("[SKIP]", topic, data["error"]["message"])
            continue
        raise SystemExit(data["error"]["message"])
    m = data["meta"]
    assert m["returned"] + m["skipped_count"] == m["total"] > 0
    assert m["conditions"] and m["latest_data"] and all(r["amount_aud"] for r in data["results"])
    print("[PASS]", topic, m["returned"], "of", m["total"], m["latest_data"])
