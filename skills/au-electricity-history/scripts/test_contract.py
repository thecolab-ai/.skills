#!/usr/bin/env python3
"""Exercise the CLI against a trimmed AEMO daily price report."""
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
CSV = (FIXTURES / "prices.csv").read_text()
ISSUED = datetime(2026, 12, 23, 4, 5, 1, tzinfo=cli.AEST)


def expand():
    # Keep two real intervals. Extend the second to the following 04:00.
    rows = []
    for line in CSV.splitlines()[:-1]:
        if "04:10:00" in line:
            for i in range(2, 289):
                stamp = datetime(2026, 12, 22, 4) + i * cli.STEP
                rows.append(line.replace("2026/12/22 04:10:00", stamp.strftime("%Y/%m/%d %H:%M:%S")))
        else:
            rows.append(line)
    return "\n".join(rows + [f"C,END OF REPORT,{len(rows)+1}"])


FULL = expand()


def fixture(*args, listing=LISTING, data=FULL, now=ISSUED, error=None, code=0):
    def download(url, **kwargs):
        assert url.endswith("202612220000_20261223040501.zip")
        stream = io.BytesIO()
        with zipfile.ZipFile(stream, "w") as archive:
            archive.writestr(url.split("/")[-1][:-4] + ".CSV", data)
        return stream.getvalue(), "application/zip", url

    out = io.StringIO()
    with patch.object(cli.nzfetch, "fetch_text", return_value=listing, side_effect=error) as index, \
            patch.object(cli.nzfetch, "fetch_bytes", side_effect=download), \
            patch.object(cli, "now", return_value=now), redirect_stdout(out):
        actual = cli.main([*args, "--json"])
    assert actual == code, out.getvalue()[:350]
    payload = json.loads(out.getvalue())
    assert payload["meta"]["retrieved_at"].endswith("Z") and payload["meta"]["publisher"] == cli.PUBLISHER
    if code == 2 and "--day" not in args:
        index.assert_not_called()
    if code:
        assert payload["error"]["code"] == code and payload["results"] == []
    return payload


def fixtures():
    payload = fixture()
    assert payload["meta"]["latest_data"] == ISSUED.isoformat()
    assert payload["meta"]["paging_complete"] and len(payload["results"]) == 5
    assert payload["results"][0]["minimum_price"]["rrp_aud_per_mwh"] == 100.87318
    assert payload["results"][1]["peak_demand"]["total_demand_mw"] == 6075.91
    row, = fixture("--region", "vic1", "--day", "2026-12-22", "--end", "04:00")["results"]
    assert row["interval_end"] == "2026-12-23T04:00:00+10:00" and row["rrp_aud_per_mwh"] == 25.13
    row, = fixture("--region", "SA1", data=FULL.replace("48.23449", "-5").replace("58.66485", "0"))["results"]
    assert row["negative_price_intervals"] == 1 and row["maximum_price"]["rrp_aud_per_mwh"] == 0
    for option, value in (("--region", "WA1"), ("--day", "2026-12-23"), ("--day", "2026-02-29"),
                          ("--end", "24:00"), ("--end", "01:02")):
        fixture(option, value, code=2)
    for listing in ("", "<html></html>", LISTING[:-12], '<a href="?page=2">' + LISTING):
        fixture(listing=listing, code=6)
    for bad in ("", CSV, FULL[:-6], FULL.replace("RRP", "NEW"), FULL.replace("5311.73", "nan"),
                FULL.replace("8.32,", "0,", 1), FULL.replace("04:10:00", "04:05:00", 1),
                FULL.replace("NSW1,1,0,", "NSW1,1,1,", 1), FULL.replace("VIC1", "SA1", 1),
                FULL.replace("04:05:01", "04:01:01", 1), FULL.replace("2026/12/22", "2026/12/21")):
        fixture("--region", "TAS1", data=bad, code=6)
    for days in (-1, 1):
        fixture(now=ISSUED + timedelta(days=days, hours=1), code=6)
    unavailable = cli.nzfetch.FetchError("HTTP 503")
    unavailable.status, unavailable.retry_after = 503, "90"
    assert fixture(error=unavailable, code=5)["error"]["retry_after"] == "90"
    fixture(error=cli.nzfetch.Blocked("403"), code=4)
    limited = fixture(error=cli.nzfetch.RateLimited("429", retry_after="90"), code=4)
    assert limited["error"]["retry_after"] == "90"


if __name__ == "__main__":
    result = audit_skill(ROOT)
    print(json.dumps(result))
    if not result["ok"]:
        sys.exit(1)
    fixtures()
    print("[PASS] fixture regional price history, coverage, dates, input and network failures")
