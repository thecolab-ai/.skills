#!/usr/bin/env python3
"""Check operator filters, partial records and the complete live list."""
from datetime import datetime, timezone
import json
from pathlib import Path
from unittest.mock import patch

import cli

NOW = datetime(2026, 12, 23, 16, tzinfo=timezone.utc)


def offline(*args, change=None):
    rows = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())
    summary = dict(count=str(len(rows)), max_updated_at=rows[0][":updated_at"])
    if change:
        change(summary, rows)
    with patch.object(cli, "fetch", side_effect=[[summary], rows]), patch.object(cli.time, "sleep"):
        return cli.lookup(args, NOW)


def check_fixtures():
    data = offline()
    a, b, c = data["results"]
    assert a["operation"] == "Pest Conrol" and not data["meta"]["partial"]
    assert b["business_name"] == c["business_name"] and b["auth_number"] != c["auth_number"]
    assert offline("--operation", "pEST")["results"] == [a, c]
    assert offline("--operation", "Aerial  weed", "--business", "operator")["results"] == [b]
    assert offline("--number", "3")["results"] == [c]
    assert set(a) == set(cli.FIELDS) and "contact_details" not in cli.URL
    for args in [("--business", " "), ("--operation", "unknown"), ("--number", "1a"),
                 ("--number", "1", "--operation", "weed")]:
        assert offline(*args)["error"]["code"] == 2
    for change in (lambda s, r: r.clear(), lambda s, r: r.pop(), lambda s, r: s.update(count="1002"),
                   lambda s, r: s.update(max_updated_at="2027-01-01T00:00:00Z"),
                   lambda s, r: s.update(max_updated_at="2026-10-01T00:00:00Z")):
        assert offline(change=change)["error"]["code"] == 6
    for change in (lambda s, r: r[0].update(auth_number="2"), lambda s, r: r[0].pop("operation"),
                   lambda s, r: r[0].update(business_name="\ufffd"),
                   lambda s, r: r[0].update(jurisdiction="NZ")):
        result = offline("--operation", "pest", change=change)
        assert result["meta"]["partial"] and result["results"] == [c]
        assert result["meta"]["skipped_count"] in (1, 2)
        assert offline("--number", "1", change=change)["error"]["code"] == 6
    for exc, code in [(cli.nzfetch.RateLimited("429", retry_after="30"), 4),
                      (cli.nzfetch.Blocked("blocked"), 4), (cli.nzfetch.FetchError("timeout"), 5)]:
        with patch.object(cli, "fetch", side_effect=exc):
            failure = cli.lookup([])
            assert failure["error"]["code"] == code and not failure["results"]


def main():
    check_fixtures()
    print("[PASS] fixture: names, labels, duplicates, partial, truncation and outages")
    data = cli.lookup([])
    if "error" in data:
        if data["error"]["code"] in (4, 5):
            print("[SKIP] live", data["error"]["message"])
            return 0
        print("[FAIL] live", data["error"])
        return 1
    m = data["meta"]
    assert m["paging_complete"] and len(data["results"]) + m["skipped_count"] == m["total"]
    print("[PASS] live", m["returned"], "authorisations, skipped", m["skipped_count"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
