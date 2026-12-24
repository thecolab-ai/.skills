#!/usr/bin/env python3
"""Exercise the CLI against a trimmed AEMO transaction report."""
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
CSV = (FIXTURES / "trades.csv").read_text()
END = datetime(2026, 12, 23, 21, 25, tzinfo=cli.AEST)


def fixture(*args, listing=LISTING, data=CSV, now=END, error=None, code=0):
    def download(url, **kwargs):
        assert url.endswith("20261223_0000000555668039.zip")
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


def fixtures():
    payload = fixture()
    assert payload["meta"]["latest_data"] == "2026-12-23T19:35:01+10:00"
    assert payload["meta"]["total"] == len(payload["results"]) == 3
    assert payload["results"][0]["vwap_aud_per_gj"] == "11.49"
    selected = fixture("--location", "wal")
    row, = selected["results"]
    assert row["trades"] == 6 and row["total_quantity_gj"] == "27000"
    assert row["from_gas_date"] == "2026-12-24" and row["close_aud_per_gj"] == "12.10"
    fixture("--location", "BRI", code=2)
    for listing in ("", "<html></html>", LISTING[:-12], '<a href="?page=2">' + LISTING):
        fixture(listing=listing, code=6)
    for bad in ("", CSV[:-6], CSV.replace("HIGH_PRICE", "NEW"), CSV.replace("12.10", "nan"),
                CSV.replace("27000", ""), CSV.replace("11.49", "11.88"), CSV.replace("DA Days NNt", "DA Days"),
                CSV.replace("2026/12/23 19:35:01", "2026/12/23 19:35:05", 1),
                CSV.replace("2026/12/24", "2026/12/25", 1), CSV.replace("Gas - NG", "Unknown"),
                "\n".join(CSV.splitlines()[:2]) + "\nC,END OF REPORT,3\n"):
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
    print("[PASS] fixture transaction reports, coverage, dates, input and network failures")
