#!/usr/bin/env python3
"""Read summer visitor sections."""
import cli


def live():
    doc = cli.lookup([])
    if doc.get("error", {}).get("code") in (4, 5):
        print("[SKIP] live network error:", doc["error"]["message"])
        raise SystemExit(0)
    if "error" in doc:
        print(doc["error"])
        raise SystemExit(doc["error"]["code"])
    m = doc["meta"]
    assert m["total"] == m["returned"] == len(doc["results"]) > 0
    assert m["paging_complete"] and not m["partial"], m
    assert all(r["topic"] and r["details"] for r in doc["results"])
    print("[PASS] live", m["total"], "topics through", m["latest_data"])


if __name__ == "__main__":
    from test_contract import fixtures

    fixtures()
    print("[PASS] fixture summer dates and visitor sections")
    live()
