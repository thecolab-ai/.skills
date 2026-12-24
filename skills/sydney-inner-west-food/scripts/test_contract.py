#!/usr/bin/env python3
"""Check council accordion parsing without network access."""
from datetime import date
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]


def fixtures():
    sample = (ROOT / "tests/fixtures/supports.html").read_text(encoding="utf-8")

    def invoke(response, *args, code=0):
        with patch.object(cli.nzfetch, "fetch_text", side_effect=[response]):
            data = cli.lookup(["services", *args, "--json"], today=date(2026, 12, 24))
        assert data["meta"]["retrieved_at"].endswith("Z")
        if code:
            assert data["results"] == [] and data["error"]["code"] == code
        return data

    old = invoke(sample.replace("2026", "2025"), "sámple–hall")
    assert old["results"] and "183 days" in old["meta"]["note"]
    listing = invoke(sample)
    assert listing["meta"]["latest_data"] == "2026-10-03"
    first, second = listing["results"]
    assert first["details"][-1] == "Bring a bag. $4 per parcel." and first["service_url"] is None
    assert second["service"] == "Bread & Soup" and second["service_url"] == "https://example.org/"
    assert second["details"][1:] == ["Lunch on Monday", "Dinner on Wednesday"]
    assert invoke(sample, "SAMPLE HALL")["results"] == [first]
    assert invoke(sample, "wednesday")["results"] == [second]
    for query in ("Bill support", "Special lunch", " ", "unknown"):
        invoke(sample, query, code=2)
    for page in (sample[:-10], sample.replace("2026", "2027"),
                 sample.replace("Food Supports", "Other"), sample.replace("ac-trigger", "new", 1),
                 sample.replace("Bread &amp; Soup", "Example Pantry"), sample.replace("<p>", "<table>"),
                 sample.replace("</html>", '<a rel="next">More</a></html>'),
                 sample.replace("</html>", '<a class="next" href="/more">2</a></html>')):
        invoke(page, code=6)
    invoke(cli.nzfetch.Blocked("blocked"), code=4)
    invoke(cli.nzfetch.FetchError("timeout"), code=5)
    limited = invoke(cli.nzfetch.RateLimited("429", retry_after="15"), code=4)
    assert limited["error"]["retry_after"] == "15"


if __name__ == "__main__":
    result = audit_skill(ROOT)
    if result["ok"]:
        fixtures()
        result["checks"].extend(["panels", "multi_service", "filters", "freshness", "outages"])
        result["fixture_assertions"] = 5
    print(json.dumps(result))
    raise SystemExit(0 if result["ok"] else 1)
