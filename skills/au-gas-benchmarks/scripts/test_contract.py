#!/usr/bin/env python3
"""Exercise the CLI against a trimmed AEMO benchmark report."""
import io
import json
import sys
import zipfile
from contextlib import redirect_stdout
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests" / "fixtures"
LISTING = (FIXTURES / "listing.html").read_text()
CSV = (FIXTURES / "bench.csv").read_text()
END = datetime(2026, 12, 23, 21, 25, tzinfo=cli.AEST)


def fixture(*args, listing=LISTING, data=CSV, now=END, error=None, code=0):
    def download(url, **kwargs):
        assert url.endswith("20261223_0000000555667452.zip")
        stream = io.BytesIO()
        with zipfile.ZipFile(stream, "w") as archive:
            archive.writestr(url.split("/")[-1][:-4] + ".CSV", data)
        return stream.getvalue(), "application/zip", url

    out = io.StringIO()
    with patch.object(cli.nzfetch, "fetch_text", return_value=listing, side_effect=error), \
            patch.object(cli.nzfetch, "fetch_bytes", side_effect=download), \
            patch.object(cli, "now", return_value=now), redirect_stdout(out):
        actual = cli.main([*args, "--json"])
    assert actual == code, out.getvalue()
    payload = json.loads(out.getvalue())
    assert payload["meta"]["retrieved_at"].endswith("Z") and payload["meta"]["publisher"] == cli.PUBLISHER
    if code:
        assert payload["error"]["code"] == code and payload["results"] == []
    return payload


@patch.object(cli, "WINDOW", 2)
def fixtures():
    payload = fixture()
    assert payload["meta"]["latest_data"] == "2026-12-24"
    assert payload["meta"]["issued_at"] == "2026-12-23T19:30:02+10:00"
    assert payload["meta"]["complete"] and len(payload["results"]) == 5
    assert payload["results"][1]["benchmark_aud_per_gj"] == "12.10"
    selected = fixture("--location", "wal", "--day", "2026-12-23")
    assert selected["meta"]["returned"] == 1 and selected["results"][0]["benchmark_aud_per_gj"] == "12.15"
    fixture("--location", "BRI", code=2)
    fixture("--day", "2026-12-25", code=2)
    for listing in ("", "<html></html>", LISTING[:-12], '<a href="?page=2">' + LISTING):
        fixture(listing=listing, code=6)
    for bad in ("", CSV[:-6], CSV.replace("IS_FIRM", "NEW"), CSV.replace("12.10", "nan"),
                CSV.replace("12.05", ""), CSV.replace("SEQ", "WAL", 1), CSV.replace("CUL", "NEW"),
                CSV.replace("10.90,1", "10.90,0", 1), CSV.replace("19:30:01", "19:30:05", 1),
                CSV.replace("2026/12/24", "2026/12/22", 1), CSV.replace("DA Days", "Prompt")):
        fixture("--location", "WAL", data=bad, code=6)
    for hours in (-3, 25):
        fixture(now=END + timedelta(hours=hours), code=6)
    fixture(error=cli.nzfetch.FetchError("unavailable"), code=5)
    fixture(error=cli.nzfetch.Blocked("403"), code=4)
    limited = fixture(error=cli.nzfetch.RateLimited("429", retry_after="90"), code=4)
    assert limited["error"]["retry_after"] == "90"


if __name__ == "__main__":
    result = audit_skill(ROOT)
    print(json.dumps(result))
    if not result["ok"]:
        sys.exit(1)
    fixtures()
    print("[PASS] fixture benchmark reports, coverage, dates, input and network failures")
