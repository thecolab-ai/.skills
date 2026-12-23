#!/usr/bin/env python3
"""Check both trimmed exports and one live supplier search."""
import csv
import io
import json
from datetime import date
from pathlib import Path
from unittest.mock import patch

import cli

SAMPLE = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())
TODAY = date(2026, 12, 23)


def encoded(cmd, rows):
    out = io.StringIO()
    writer = csv.DictWriter(out, fieldnames=cli.COLUMNS[cmd])
    writer.writeheader()
    writer.writerows(rows)
    return out.getvalue().encode()


def fixture(cmd, *args, rows=None, blob=None):
    if blob is None:
        blob = encoded(cmd, SAMPLE[cmd] if rows is None else rows)
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(blob, "text/csv", "")):
        return cli.read([cmd, *args], TODAY)


def check_fixture():
    data = fixture("certificates", "--certificate", "fjc-221013-255")
    assert data["results"][0]["ExpiryDate"] == "2028-10-11"
    assert data["results"][0]["IssueDate"] == "2026-10-12"
    item = fixture("applications", "--name", "Queensland")["results"][0]
    assert item["DateReceived"] == "2026-09-17" and "Status" not in item


if __name__ == "__main__":
    check_fixture()
    print("[PASS] fixture certificate and application dates")
    data = cli.read(["certificates", "--name", "University", "--limit", "2"])
    if "error" in data:
        if data["error"]["code"] in (4, 5):
            print("[SKIP] network error", data["error"])
        else:
            raise SystemExit(data["error"])
    else:
        assert data["meta"]["truncated"] and len(data["results"]) == 2
        print("[PASS] live certificates", data["meta"]["register_rows"], "matches", data["meta"]["matched"])
