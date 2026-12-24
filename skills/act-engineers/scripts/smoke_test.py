#!/usr/bin/env python3
"""Check register search offline and verify the full download live."""
from datetime import datetime, timezone
import json
from pathlib import Path
from unittest.mock import patch

import cli

NOW = datetime(2026, 12, 23, 16, tzinfo=timezone.utc)


def offline(*args, change=None):
    rows = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())
    columns = [dict(fieldName=k, cachedContents={"non_null": str(sum(k in r for r in rows)),
                    "null": str(sum(k not in r for r in rows))}) for k in cli.FIELDS]
    view = dict(id=cli.DATASET, attribution="Access Canberra", columns=columns, rowsUpdatedAt=1798038268)
    if change:
        change(view, rows)
    with patch.object(cli, "fetch", side_effect=[view, rows]), patch.object(cli.time, "sleep"):
        return cli.lookup(args, NOW)


def check_fixtures():
    data = offline("--name", "person", "--class", "CIVIL")
    a, b = data["results"]
    assert a["identifier"] != b["identifier"] and a["name"] == b["name"]
    assert a["license_condition"].startswith("Not able") and b["license_condition"] is None
    assert a["periodend"] == "2028-05-29" and a["verification_status"] == "Authorized"
    assert offline("--number", "00000000001")["results"] == [a]
    assert offline("--class", "STRUCTURAL")["results"] == [a]
    triple, = offline("--class", "Fire  Safety")["results"]
    assert triple["license_class"] == "Mechanical;Fire Safety;Electrical"
    for args in [(), ("--name", " "), ("--name", "nobody"), ("--class", "Fire"), ("--number", "1"),
                 ("--number", "00000000001", "--name", "Tester")]:
        assert offline(*args)["error"]["code"] == 2
    for change in (lambda v, r: r.clear(), lambda v, r: r.pop(), lambda v, r: v["columns"].pop(),
                   lambda v, r: v.update(rowsUpdatedAt=1900000000)):
        assert offline("--name", "Example", change=change)["error"]["code"] == 6
    for change in (lambda v, r: r[0].update(identifier=r[1]["identifier"]),
                   lambda v, r: r[0].update(periodend="2026-12-23T00:00:00.000"),
                   lambda v, r: r[0].update(periodstart="2027-01-01T00:00:00.000"),
                   lambda v, r: r[0].update(license_condition="\ufffd"),
                   lambda v, r: r[0].pop("status")):
        d = offline("--name", "Person", change=change)
        assert d["results"] == [b] and d["meta"]["partial"]
        assert d["meta"]["skipped_count"] in (1, 2)
        assert offline("--class", "Structural", change=change)["error"]["code"] == 6
    for exc, code in [(cli.nzfetch.RateLimited("429", retry_after="30"), 4),
                      (cli.nzfetch.Blocked("blocked"), 4), (cli.nzfetch.FetchError("timeout"), 5)]:
        with patch.object(cli, "fetch", side_effect=exc):
            failure = cli.lookup(["--class", "Civil"])
            assert failure["error"]["code"] == code and not failure["results"]


def main():
    check_fixtures()
    print("[PASS] fixture: names, identifiers, classes, conditions, dates, partial and outages")
    data = cli.lookup(["--class", "Civil"])
    if "error" in data:
        if data["error"]["code"] in (4, 5):
            print("[SKIP] live", data["error"]["message"])
            return 0
        print("[FAIL] live", data["error"])
        return 1
    m = data["meta"]
    assert m["paging_complete"] and all("Civil" in r["license_class"].split(";") for r in data["results"])
    print("[PASS] live", m["returned"], "Civil of", m["total"], "skipped", m["skipped_count"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
