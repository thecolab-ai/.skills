#!/usr/bin/env python3
"""Exercise the CLI against a trimmed AEMO short-term PASA report."""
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
LISTING = """<html>
<A HREF="/Reports/CURRENT/Short_Term_PASA_Reports/PUBLIC_STPASA_202612232200_0000000555688226.zip">22</A>
<A HREF="/Reports/CURRENT/Short_Term_PASA_Reports/PUBLIC_STPASA_202612232300_0000000555695267.zip">23</A>
</html>"""
CSV = (FIXTURES / "region.csv").read_text()
ISSUED = datetime(2026, 12, 23, 23, 12, 56, tzinfo=cli.AEST)


def expand():
    # Repeat the first half hour over six trading days with synthetic timestamps.
    rows = CSV.splitlines()[:-1]
    first = datetime(2026, 12, 25, 4, 30)
    for i in range(1, 288):
        stamp = (first + i * cli.STEP).strftime(cli.FORMAT)
        rows.extend(line.replace(first.strftime(cli.FORMAT), stamp) for line in CSV.splitlines()[2:-1])
    return "\n".join(rows + [f"C,END OF REPORT,{len(rows)+1}"])


FULL = expand()


def fixture(*args, listing=LISTING, data=FULL, now=ISSUED, error=None, code=0,
            index_url=cli.INDEX, human=False, report_url=None):
    def download(url, **kwargs):
        if url == cli.INDEX:
            if error:
                raise error
            return listing.encode(), "text/html", index_url

        assert url.endswith("202612232300_0000000555695267.zip")
        stream = io.BytesIO()
        with zipfile.ZipFile(stream, "w") as archive:
            archive.writestr(url.split("/")[-1][:-4] + ".CSV", data)
        return stream.getvalue(), "application/zip", report_url or url

    out = io.StringIO()
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=download) as fetch, \
            patch.object(cli, "now", return_value=now), redirect_stdout(out):
        actual = cli.main(list(args) if human else [*args, "--json"])
    if human:
        assert actual == code
        return out.getvalue()
    assert actual == code, out.getvalue()[:350]
    payload = json.loads(out.getvalue())
    assert payload["meta"]["retrieved_at"].endswith("Z") and payload["meta"]["publisher"] == cli.PUBLISHER
    if code == 2:
        fetch.assert_not_called()
    if code:
        assert payload["error"]["code"] == code and payload["results"] == []
    return payload


def fixtures():
    fixture(index_url="https://nemweb.com.au/Reports/Current/", code=6)
    fixture(index_url=cli.INDEX + "?page=2", code=6)
    fixture(index_url=cli.INDEX + "?maintenance=true", code=6)
    fixture(report_url=cli.INDEX, code=6)
    url = cli.latest(LISTING)[0]
    fixture(report_url=url + "?page=2", code=6)
    fixture(listing='<link rel="alternate next" href="?page=2">' + LISTING, code=6)
    fixture(listing='<link rel="prev" href="?page=1">' + LISTING, code=6)
    fixture(index_url=cli.INDEX.rstrip("/"), report_url=url.replace("/CURRENT/", "/Current/"))
    fixture(listing='<link rel="next" href="?page=2">' + LISTING, code=6)
    headers = [line for line in CSV.splitlines() if line.startswith("I,")]
    report_header = "\n".join([CSV.splitlines()[0], *headers, f"C,END OF REPORT,{len(headers) + 2}"])
    empty = fixture(data=report_header)
    assert empty["results"] == [] and empty["meta"]["total"] == 0
    assert empty["meta"]["first_end"] is None and "No intervals listed" in empty["meta"]["warning"]
    fixture(data=report_header[:-1], code=6)
    fixture(data=report_header.replace("REGIONID", "OTHER"), code=6)
    payload = fixture()
    assert payload["meta"]["latest_data"] == ISSUED.isoformat()
    assert payload["meta"]["complete"] and len(payload["results"]) == 30
    assert payload["meta"]["last_end"] == "2026-12-31T04:00:00+10:00"
    assert payload["results"][0]["surplus_reserve_mw"] == 5626.12
    assert payload["results"][0]["interval_end"] == "2026-12-25T04:30:00+10:00"
    rows = fixture("--region", "vic1", "--day", "6")["results"]
    assert len(rows) == 48 and rows[0]["calculated_lor2_mw"] == 671.919
    changed = FULL.replace("4119.74,0", "800,1", 1).replace("4119.74,0", "-2.50,3", 1)
    summary = fixture("--region", "QLD1", data=changed)["results"][0]
    assert summary["nonzero_lor_intervals_in_day"] == 2 and summary["lor_condition"] == 3
    assert summary["surplus_reserve_mw"] == -2.5 and "05:00:00" in summary["interval_end"]
    for label, region in [("“New–South Wāles”", "NSW1"), ("ACT", "NSW1"), ("Australian Capital Territory", "NSW1"),
                          ("SA", "SA1"), ("Victoria", "VIC1"), ("Queensland", "QLD1"), ("Tasmania", "TAS1")]:
        result = fixture("--region", label)["results"]
        assert {r["region"] for r in result} == {region}
    fixture("--region", "WA1", code=2)
    fixture("--day", "7", code=2)
    extended = "\n".join(line + (",DEMAND10,DEMAND50,DEMAND90" if line.startswith("I,") else ",7200,6825,6400")
                         if ",REGIONSOLUTION," in line else line for line in FULL.splitlines())
    row = fixture(data=extended)["results"][0]
    assert [row[f"demand_poe{n}_mw"] for n in (10, 50, 90)] == [7200, 6825, 6400]
    assert row["valid_intervals_in_day"] == 48 and payload["results"][0]["demand_poe50_mw"] is None
    assert "7200.0/6825.0/6400.0" in fixture(data=extended, human=True)
    # Malformed optional demand must not hide a low reserve or nonzero LOR code.
    damaged = extended.replace("4119.74,0", "-2,3", 1).replace(",6825,", ",bad,", 1)
    result = fixture("--region", "QLD1", data=damaged)
    low = result["results"][0]
    assert low["surplus_reserve_mw"] == -2 and low["nonzero_lor_intervals_in_day"] == 1
    assert low["valid_intervals_in_day"] == 48 and low["demand_poe50_mw"] is None
    assert low["demand_poe10_mw"] == 7200 and result["meta"]["total"] == 1440
    assert not result["meta"]["complete"] and "DEMAND50" in result["meta"]["warning"]
    fixture(data=FULL.replace("QLD1,LOR,", "???,LRC,", 1), code=6)
    for bad in (FULL.replace("4119.74", "nan", 1), FULL.replace("4119.74,0", "4119.74,4", 1),
                FULL.replace("4119.74,", "", 1), FULL.replace("4119.74", "", 1)):
        partial = fixture("--region", "QLD1", data=bad)
        meta = partial["meta"]
        assert meta["total"] == 1439 and not meta["complete"] and "valid intervals only" in meta["warning"]
        assert meta["skipped_count"] == 1 and "QLD1 2026-12-25T04:30" in meta["skipped"][0]
        assert partial["results"][0]["valid_intervals_in_day"] == 47
        assert partial["results"][0]["interval_end"] == "2026-12-25T05:00:00+10:00"
        assert partial["results"][1]["valid_intervals_in_day"] == 48
        assert len(fixture("--region", "QLD1", "--day", "1", data=bad)["results"]) == 47
    for bad in (FULL.replace("QLD1", "???", 1), FULL.replace("04:30", "bad", 1)):
        meta = fixture(data=bad)["meta"]
        assert meta["total"] == 1439 and meta["skipped_count"] == 1 and "row 3" in meta["skipped"][0]
    fixture("--region", "TAS1", data=FULL.replace("1352.53", ""), code=6)
    for listing in ("", "<html></html>", LISTING[:-12], '<a href="?page=2">' + LISTING):
        fixture(listing=listing, code=6)
    for bad in ("", CSV, FULL[:-6], FULL.replace("SURPLUSRESERVE", "NEW"), FULL.replace("04:30", "04:00", 1),
                FULL.replace("VIC1", "SA1", 1),
                FULL.replace("0000000555695267", "0000000555695268", 1), FULL.replace("23:12", "22:01", 1),
                FULL.replace(",LOR,", ",LRC,", 1)):
        fixture("--region", "TAS1", data=bad, code=6)
    fixture(now=ISSUED - timedelta(minutes=6), code=5)
    assert "Stale" in fixture(now=ISSUED + timedelta(minutes=91))["meta"]["warning"]
    unavailable = cli.nzfetch.FetchError("unavailable")
    unavailable.retry_after = "120"
    assert fixture(error=unavailable, code=5)["error"]["retry_after"] == "120"
    fixture(error=cli.nzfetch.Blocked("403"), code=4)
    limited = fixture(error=cli.nzfetch.RateLimited("429", retry_after="90"), code=4)
    assert limited["error"]["retry_after"] == "90"


if __name__ == "__main__":
    result = audit_skill(ROOT)
    print(json.dumps(result))
    if not result["ok"]:
        sys.exit(1)
    fixtures()
    print("[PASS] fixture regional forecasts, coverage, dates, input and network failures")
