#!/usr/bin/env python3
"""Check register search offline and verify the full download live."""
from datetime import datetime, timezone
import json
from pathlib import Path
from unittest.mock import patch

import cli

NOW = datetime(2026, 12, 23, 16, tzinfo=timezone.utc)


def offline(*args, change=None, total=None):
    rows = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())
    # The metadata totals lag a daily update, so they must not decide the answer.
    columns = [dict(fieldName=k, cachedContents={"non_null": "999", "null": "0"}) for k in cli.FIELDS]
    count = [{"count": str(len(rows) if total is None else total)}]
    view = dict(id=cli.DATASET, attribution="Access Canberra", columns=columns, rowsUpdatedAt=1798038268)
    if change:
        change(view, rows)
    with patch.object(cli, "fetch", side_effect=[view, rows, count]), patch.object(cli.time, "sleep"):
        return cli.lookup(args, NOW)


def check_fixtures():
    data = offline("--name", "example")
    a, b, c = data["results"]
    assert a["business_location"] is None and data["meta"]["missing_locations"] == 1
    assert b["expiry_iso"] == "2027-07-16" and c["business_location"] == "KINGSTON ACT 2604"
    assert offline("--number", "990")["results"] == [a]
    assert offline("--name", "first   test example")["results"] == [a]
    found = offline("--location", "O'Connor")
    assert found["results"] == [b] and found["meta"]["partial"]
    assert not offline("--number", "991", "--location", "ACT")["meta"]["partial"]
    past = offline("--number", "990", change=lambda v, r: r[0].update(expiry_date="23 DECEMBER 2026"))
    assert past["meta"]["partial"] and past["results"][0]["past_expiry"]
    today = offline("--number", "990", change=lambda v, r: r[0].update(expiry_date="24 DECEMBER 2026"))
    assert not today["meta"]["partial"] and not today["results"][0]["past_expiry"]
    for args in [(), ("--name", " "), ("--name", "nobody"), ("--location", "zzz"), ("--number", "1a"),
                 ("--number", "991", "--name", "First")]:
        assert offline(*args)["error"]["code"] == 2
    for change in (lambda v, r: r.clear(), lambda v, r: r.pop(), lambda v, r: v["columns"].pop(),
                   lambda v, r: v.update(rowsUpdatedAt=1900000000)):
        assert offline("--name", "Example", change=change)["error"]["code"] == 6
    for change in (lambda v, r: r[0].update(registration_number=r[1]["registration_number"]),
                   lambda v, r: r[0].update(expiry_date="31 FEBRUARY 2027"),
                   lambda v, r: r[0].update(surname="\ufffd"),
                   lambda v, r: r[0].pop("given_names")):
        d = offline("--name", "example", change=change)
        assert c in d["results"] and d["meta"]["partial"] and a not in d["results"]
        assert d["meta"]["skipped_count"] in (1, 2)
        assert offline("--number", "990", change=change)["error"]["code"] == 6
    for exc, code in [(cli.nzfetch.RateLimited("429", retry_after="30"), 4),
                      (cli.nzfetch.Blocked("blocked"), 4), (cli.nzfetch.FetchError("timeout"), 5)]:
        with patch.object(cli, "fetch", side_effect=exc):
            failure = cli.lookup(["--location", "ACT"])
            assert failure["error"]["code"] == code and not failure["results"]


def main():
    check_fixtures()
    print("[PASS] fixture: names, identifiers, expiry, locations, dates, partial and outages")
    data = cli.lookup(["--location", "ACT"])
    if "error" in data:
        if data["error"]["code"] in (4, 5):
            print("[SKIP] live", data["error"]["message"])
            return 0
        print("[FAIL] live", data["error"])
        return 1
    m = data["meta"]
    assert m["paging_complete"] and all("act" in r["business_location"].casefold() for r in data["results"])
    print("[PASS] live", m["returned"], "ACT location matches of", m["total"], "skipped", m["skipped_count"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
