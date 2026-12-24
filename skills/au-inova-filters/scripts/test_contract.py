#!/usr/bin/env python3
"""Offline collection integrity, optional fields and network checks."""
import json
import sys

import cli
from smoke_test import DATA, PAGE, ROOT, fixture_checks, run
from contract_test import audit_skill


def checks():
    fixture_checks()
    run("e9", expected=2)
    run("e7", "--page", "2", expected=2)
    for page in ("", PAGE[:-12], PAGE + '<link rel="next">', PAGE.replace("AUD", "USD"),
                 PAGE.replace("E8 Replacement", "E7 Replacement"), PAGE.replace("price-item", "other")):
        run("e8", page=page, expected=6)
    start = PAGE.index('<ul id="product-grid">') + len('<ul id="product-grid">')
    empty = PAGE[:start] + PAGE[PAGE.index("</ul>", start):]
    doc = run("e8", page=empty, data={"products": []})
    assert doc["results"] == [] and doc["meta"]["total"] == 0
    for payload in ({}, {"products": []}, {"products": [1]}):
        run("e8", data=payload, expected=6)
    for page in (PAGE.replace("195.00", "325.00"), PAGE.replace("HEPA", "Carbon"),
                 PAGE.replace("e8-h13", "e7-h13")):
        doc = run("e8", page=page)
        assert doc["meta"]["partial"] and doc["meta"]["skipped_positions"] == [1]
        assert doc["results"][0]["sku"] == "E8_FILTER_BUNDLE"
    payload = json.loads(DATA)
    second = payload["products"][1]
    second["updated_at"] = "2099-01-01T12:00:00+10:00"
    doc = run("e8", data=payload)
    assert len(doc["results"]) == 2 and doc["meta"]["latest_data"] is None
    assert all(row["updated_at"] is None for row in doc["results"])
    second["updated_at"] = "2010-01-01T12:00:00+10:00"
    variant = second["variants"][0]
    variant["available"] = False
    doc = run("e8", data=payload)
    assert "over a year" not in doc["meta"]["note"] and doc["results"][1]["online_available"] is False
    variant.update(available="false", sku="")
    doc = run("e8", data=payload)
    assert doc["meta"]["partial"] and doc["meta"]["unknown_field_positions"] == [2]
    assert doc["results"][1]["online_available"] is None and doc["results"][1]["sku"] is None
    run("e8", expected=4, failure=cli.nzfetch.Blocked("403"))
    run("e8", expected=5, failure=cli.nzfetch.FetchError("timeout"))
    doc = run("e8", expected=4, failure=cli.nzfetch.RateLimited("429", retry_after="45"))
    assert doc["error"]["retry_after"] == "45"


if __name__ == "__main__":
    report = audit_skill(ROOT)
    checks()
    print(json.dumps(report))
    sys.exit(0 if report["ok"] else 1)
