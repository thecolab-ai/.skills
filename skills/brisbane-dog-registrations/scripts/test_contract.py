#!/usr/bin/env python3
"""Check Brisbane registrations, missing labels and catalogue reconciliation."""
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
ROWS = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text())


def checks():
    def lookup(*args, rows=ROWS, date="2026-10-15T06:32:24+00:00"):
        info = {"data_processed": date, "records_count": 490}
        cat = {"dataset_id": cli.DATASET, "metas": {"default": info}}
        with patch.object(cli.nzfetch, "fetch_json", side_effect=[cat, rows]):
            return cli.lookup(list(args))

    data = lookup()
    m = data["meta"]
    assert m["latest_data"] == "2026-10-15T16:32:24+10:00"
    assert m["registrations"] == m["matched"] == 489 and m["returned"] == 4
    assert m["paging_complete"] and m["partial"] and m["skipped_count"] == 0
    assert m["unknown_labels"] == {"suburb": 1, "breed": 1}
    assert {"breed": None, "registrations": 1} in data["results"]
    assert lookup("--by", "suburb", "--breed", "border collie")["results"] == [
        {"suburb": "THE GAP", "registrations": 144}, {"suburb": "BRACKEN RIDGE", "registrations": 143}]
    assert lookup("--suburb", "the gap", "--breed", "Maltese")["meta"]["matched"] == 59
    for args in (["--suburb", " "], ["--breed", "border"], ["--by", "owner"], ["--suburb", "nowhere"]):
        assert lookup(*args)["error"]["code"] == 2
    for rows in ([], ROWS[:-1], {"results": ROWS, "next": "page2"}, [dict(r, permits=0) for r in ROWS]):
        assert lookup(rows=rows)["error"]["code"] == 6
    assert lookup(date="2001-01-01T00:00:00Z")["meta"]["stale"]
    for date in (None, "2024-01-01", "2026-10-15T06:32:24+00:60", "2100-01-01T00:00:00Z"):
        assert lookup(date=date)["error"]["code"] == 6
    for bad in (dict(ROWS[0], permits=True), {"permits": 1}, ROWS[1], None):
        m = lookup(rows=[bad] + ROWS[1:])["meta"]
        assert m["partial"] and m["skipped_count"] == 1 and m["registrations"] == 488
        assert m["skipped"][0]["group_position"] in (1, 2)
    for exc, code in ((cli.nzfetch.Blocked("403"), 4), (cli.nzfetch.FetchError("503"), 5),
                      (cli.nzfetch.RateLimited("429", retry_after="40"), 4)):
        with patch.object(cli.nzfetch, "fetch_json", side_effect=exc):
            error = cli.lookup([])["error"]
            assert error["code"] == code
            if exc.retry_after:
                assert error["retry_after"] == "40"


if __name__ == "__main__":
    report = audit_skill(ROOT)
    checks()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
