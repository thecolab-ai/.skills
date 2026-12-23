#!/usr/bin/env python3
"""Exercise the CLI against a trimmed AEMO solar report."""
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
CSV = (FIXTURES / "solar.csv").read_text()
END = datetime(2026, 12, 23, 12, 0, tzinfo=cli.AEST)


def fixture(*args, listing=LISTING, data=CSV, now=END, error=None, code=0):
    def download(url, **kwargs):
        assert url.endswith("20261223123000_0000000555610349.zip")
        stream = io.BytesIO()
        with zipfile.ZipFile(stream, "w") as archive:
            archive.writestr(url.split("/")[-1][:-4] + ".csv", data)
        return stream.getvalue(), "application/zip", url

    out = io.StringIO()
    with patch.object(cli.nzfetch, "fetch_text", return_value=listing, side_effect=error) as index, \
            patch.object(cli.nzfetch, "fetch_bytes", side_effect=download), \
            patch.object(cli, "now", return_value=now), redirect_stdout(out):
        actual = cli.main([*args, "--json"])
    assert actual == code, out.getvalue()
    payload = json.loads(out.getvalue())
    assert payload["meta"]["retrieved_at"].endswith("Z") and payload["meta"]["publisher"] == cli.PUBLISHER
    if code == 2 and "2026-12-22T12:00" not in args:
        index.assert_not_called()
    if code:
        assert payload["error"]["code"] == code and payload["results"] == []
    return payload


def fixtures():
    payload = fixture()
    assert payload["meta"]["latest_data"] == END.isoformat()
    assert payload["meta"]["complete"] and len(payload["results"]) == 5
    assert payload["results"][0]["estimated_rooftop_mw"] == 4845.61
    assert payload["results"][2]["qi"] == 1
    selected = fixture("--region", "tas1", "--end", "2026-12-23T12:00", now=END + timedelta(days=1))
    assert selected["meta"]["returned"] == 1 and selected["results"][0]["estimated_rooftop_mw"] == 72.098
    fixture("--region", "WA1", code=2)
    fixture("--end", "2026-12-23T12:15", code=2)
    fixture("--end", "2026-12-22T12:00", code=2)
    for listing in ("", "<html></html>", LISTING[:-12], '<a href="?page=2">' + LISTING):
        fixture(listing=listing, code=6)
    for bad in ("", CSV[:-6], CSV.replace("POWER", "NEW"), CSV.replace("4845.61", "nan"),
                CSV.replace("72.098", ""), CSV.replace("12:00", "12:30", 1),
                CSV.replace("MEASUREMENT", "SATELLITE"), CSV.replace("VIC1", "SA1", 1)):
        fixture("--region", "TAS1", data=bad, code=6)
    for minutes in (-1, 71):
        fixture(now=END + timedelta(minutes=minutes), code=5)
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
    print("[PASS] fixture solar reports, coverage, dates, input and network failures")
