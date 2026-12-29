#!/usr/bin/env python3
"""Exercise the CLI against a trimmed AEMO dispatch report."""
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
CSV = (FIXTURES / "flows.csv").read_text()
END = datetime(2026, 12, 23, 22, 10, tzinfo=cli.AEST)


def fixture(*args, listing=LISTING, data=CSV, now=END, error=None, code=0,
            index_url=cli.INDEX, report_url=None, human=False):
    def download(url, **kwargs):
        if url == cli.INDEX:
            if error:
                raise error
            return listing.encode(), "text/html", index_url

        assert url.endswith("202612232210_0000000555687017.zip")
        stream = io.BytesIO()
        with zipfile.ZipFile(stream, "w") as archive:
            archive.writestr(url.split("/")[-1][:-4] + ".CSV", data)
        return stream.getvalue(), "application/zip", report_url or url

    out = io.StringIO()
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=download) as fetch, \
            patch.object(cli, "now", return_value=now), redirect_stdout(out):
        actual = cli.main(list(args) if human else [*args, "--json"])
    assert actual == code, out.getvalue()
    if human:
        return out.getvalue()
    payload = json.loads(out.getvalue())
    assert payload["meta"]["retrieved_at"].endswith("Z") and payload["meta"]["publisher"] == cli.PUBLISHER
    if code == 2:
        fetch.assert_not_called()
    if code:
        assert payload["error"]["code"] == code and payload["results"] == []
    return payload


def fixtures():
    human = fixture("--link", "Basslink", human=True)
    assert "export limit -202.0114 | import limit -389.81342" in human
    fixture(index_url="https://nemweb.com.au/Reports/Current/", code=6)
    fixture(index_url=cli.INDEX + "?page=2", code=6)
    fixture(report_url=cli.INDEX, code=6)
    url = cli.latest(LISTING)[0]
    fixture(report_url=url + "?page=2", code=6)
    fixture(report_url=url + "?maintenance=true", code=6)
    fixture(listing='<link rel="prev" href="?page=1">' + LISTING, code=6)
    fixture(index_url=cli.INDEX.rstrip("/"), report_url=url.replace("/CURRENT/", "/Current/"))
    fixture(listing='<link rel="next" href="?page=2">' + LISTING, code=6)
    headers = [line for line in CSV.splitlines() if line.startswith("I,")]
    fixture(data="\n".join([CSV.splitlines()[0], *headers, f"C,END OF REPORT,{len(headers) + 2}"]), code=6)
    payload = fixture()
    assert payload["meta"]["latest_data"] == END.isoformat()
    assert payload["meta"]["complete"] and len(payload["results"]) == 7
    assert payload["results"][1]["metered_mw"] == 548.29688
    assert payload["results"][2]["cleared_direction"] == "SA to NSW"
    assert payload["results"][4]["metered_direction"] == "zero"
    selected = fixture("--link", "basslink")
    row = selected["results"][0]
    assert selected["meta"]["returned"] == 1 and row["metered_mw"] == -323.5
    assert row["cleared_direction"] == "VIC to TAS" and row["losses_at_cleared_flow_mw"] == 4.06665
    assert row["export_limit_mw"] == -202.0114 and row["import_limit_mw"] == -389.81342
    assert fixture("--link", "“Bāss–link”")["results"] == [row]
    assert fixture("--link", "“NSW1–QLD1”")["results"] == payload["results"][1:2]
    assert payload["results"][4]["export_limit_mw"] == -0.00002
    assert payload["results"][4]["import_limit_mw"] == 0
    missing = fixture("--link", "Basslink", data=CSV.replace("-202.0114,-389.81342", ",nan"))
    assert missing["results"] == [dict(row, export_limit_mw=None, import_limit_mw=None)]
    for bad in (CSV.replace("22.8999", ""), CSV.replace("22.8999,", ""), CSV.replace("22.8999", "inf")):
        partial = fixture(data=bad)
        assert partial["results"] == payload["results"][1:] and not partial["meta"]["complete"]
        assert partial["meta"]["skipped"] == 1 and partial["meta"]["skipped_rows"] == ["N-Q-MNSP1"]
        assert fixture("--link", "QNI", data=bad)["results"] == payload["results"][1:2]
    duplicate = fixture(data=CSV.replace("V-SA", "NSW1-SA1", 1))
    assert duplicate["meta"]["skipped"] == 2 and duplicate["meta"]["missing"] == ["NSW1-SA1", "V-SA"]
    assert fixture(data=CSV.replace("V-SA", "NEW"))["meta"]["skipped_rows"] == ["NEW"]
    short = CSV.replace("22.8999,", "", 1)
    for bad in (short.replace("218,0,", "218,1,", 1), short.replace("22:10", "22:15", 1),
                short.replace('00",1,N-Q', '00",2,N-Q', 1)):
        fixture(data=bad, code=6)
    for bad in (short.replace("N-Q-MNSP1", "NSW1-QLD1"),
                CSV.replace("548.29688,", "").replace("NSW1-QLD1", "N-Q-MNSP1")):
        assert fixture(data=bad)["meta"]["missing"] == ["N-Q-MNSP1", "NSW1-QLD1"]
    # Older readers could return verified flows even without the pair of limit columns.
    lines = CSV.splitlines()
    for i in range(1, len(lines) - 1):
        fields = lines[i].split(",")
        del fields[15:17]
        lines[i] = ",".join(fields)
    legacy = fixture("--link", "Basslink", data="\n".join(lines))
    assert legacy["results"] == [dict(row, export_limit_mw=None, import_limit_mw=None)]
    reverse = fixture("--link", "T-V-MNSP1", data=CSV.replace("-323.5", "323.5"))["results"][0]
    assert reverse["metered_direction"] == "TAS to VIC" and reverse["cleared_direction"] == "VIC to TAS"
    fixture("--link", "WA1", code=2)
    for listing in ("", "<html></html>", LISTING[:-12], '<a href="?page=2">' + LISTING):
        fixture(listing=listing, code=6)
    for bad in ("", CSV[:-6], CSV.replace("MWLOSSES", "NEW"), CSV.replace("548.29688", "nan"),
                CSV.replace("EXPORTLIMIT", "NEW"), CSV.replace("22:10", "22:15", 1),
                CSV.replace("218,0,", "218,1,", 1),
                CSV.replace("D,DISPATCH,INTERCONNECTORRES", "D,DISPATCH,OTHER", 1)):
        fixture("--link", "QNI", data=bad, code=6)
    fixture(now=END - timedelta(minutes=6), code=5)
    assert "Stale" in fixture(now=END + timedelta(minutes=11))["meta"]["warning"]
    fixture(error=cli.nzfetch.FetchError("unavailable"), code=5)
    fixture(error=cli.nzfetch.Blocked("403"), code=4)
    limited = fixture(error=cli.nzfetch.RateLimited("429", retry_after="90"), code=4)
    assert limited["error"]["retry_after"] == "90"


if __name__ == "__main__":
    assert cli.plain("Hawke’s Bay – Café") == cli.plain("Hawkes Bay - Cafe")
    assert cli.plain("  ’ ") == ""
    result = audit_skill(ROOT)
    print(json.dumps(result))
    if not result["ok"]:
        sys.exit(1)
    fixtures()
    print("[PASS] fixture dispatch reports, coverage, dates, input and network failures")
