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
CSV = (FIXTURES / "scada.csv").read_text()
GEN = (FIXTURES / "generators.csv").read_text()
END = datetime(2026, 12, 23, 21, 35, tzinfo=cli.AEST)


def fixture(*args, listing=LISTING, data=CSV, gen=GEN, now=END, error=None, code=0,
            index_url=cli.INDEX, human=False, report_url=None, mapping_url=cli.GENERATORS):
    def download(url, **kwargs):
        if url == cli.INDEX:
            if error:
                raise error
            return listing.encode(), "text/html", index_url
        if url == cli.GENERATORS:
            if isinstance(gen, Exception):
                raise gen
            return gen.encode(), "text/csv", mapping_url

        assert url.endswith("202612232135_0000000555682687.zip")
        stream = io.BytesIO()
        with zipfile.ZipFile(stream, "w") as archive:
            archive.writestr(url.split("/")[-1][:-4] + ".CSV", data)
        return stream.getvalue(), "application/zip", report_url or url

    out = io.StringIO()
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=download), \
            patch.object(cli, "now", return_value=now), redirect_stdout(out):
        actual = cli.main(list(args) if human else [*args, "--json"])
    if human:
        assert actual == code
        return out.getvalue()
    assert actual == code, out.getvalue()
    payload = json.loads(out.getvalue())
    assert payload["meta"]["retrieved_at"].endswith("Z") and payload["meta"]["publisher"] == cli.PUBLISHER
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
    fixture(data="\n".join([CSV.splitlines()[0], *headers, f"C,END OF REPORT,{len(headers) + 2}"]), code=6)
    fixture(mapping_url=cli.GENERATORS + "?offset=50", code=6)
    fixture(mapping_url=cli.INDEX, code=6)
    payload = fixture()
    meta = payload["meta"]
    assert meta["latest_data"] == "2026-12-23T21:30:00+10:00" and meta["interval_end"] == END.isoformat()
    assert meta["partial"] and meta["paging_complete"] and meta["scada_units"] == 7
    assert meta["matched_units"] == 4 and meta["unresolved_duids"]["ambiguous"] == ["MVSES1"]
    coal, = [r for r in payload["results"] if r["energy_source"] == "Brown coal"]
    assert coal["signed_mw"] == "498.9375" and coal["unit_count"] == 2
    unit = fixture("--duid", "bhb1")["results"][0]
    assert unit["signed_mw"] == "-0.504690" and unit["candidates"][0]["energy_source"] == "Battery Storage"
    unknown = fixture("--duid", "ERGT01")["results"][0]
    assert unknown["mapping"] == "unmapped" and unknown["signed_mw"] == "0"
    hybrid = fixture("--duid", "MVSES1")["results"][0]
    assert len(hybrid["candidates"]) == 2 and hybrid["mapping"] == "ambiguous"
    multiple = fixture("--duid", "MCKAY1", data=CSV.replace("BARCSF1", "MCKAY1"))["results"][0]
    assert multiple["mapping"] == "matched" and len(multiple["candidates"]) == 1
    for duid in ("", "NO-SUCH-UNIT", "  "):
        fixture("--duid", duid, code=2)
    assert fixture("--duid", " “BHB1” ")["results"] == [unit]
    dashed = fixture("--duid", "‘b–hb1’", data=CSV.replace("BHB1", "B-HB1"))
    assert dashed["results"][0]["duid"] == "B-HB1"
    station = fixture("--station", "Yāllourn–‘W’")
    assert [r["duid"] for r in station["results"]] == ["YWPS3", "YWPS4"]
    assert station["meta"]["station_duids_without_readings"] == []
    assert fixture("--station", "Maryvale")["results"] == [hybrid]
    human = fixture("--station", "Yallourn", human=True)
    assert "YWPS3 | 250.8750 MW" in human and "YWPS4 | 248.0625 MW" in human
    fixture("--station", "—’", code=2)
    fixture("--station", "not a station", code=2)
    fixture("--station", "Yallourn", "--duid", "YWPS3", code=2)
    fixture("--station", "Bogong", code=6)
    broken = CSV.replace("250.8750", "nan")
    partial = fixture("--station", "Yallourn", data=broken)
    assert partial["meta"]["station_duids_without_readings"] == ["YWPS3"]
    assert partial["meta"]["skipped_count"] == 1 and "YWPS3" in partial["meta"]["skipped"][0]
    assert [r["duid"] for r in partial["results"]] == ["YWPS4"]
    fixture("--duid", "YWPS3", data=broken, code=6)
    for bad in (broken, CSV.replace("-0.504690", ""), CSV.replace("21:35", "21:30", 1),
                CSV.replace("250.8750,", ""), CSV.replace("YWPS3", "???")):
        partial = fixture(data=bad)
        assert partial["meta"]["scada_units"] == 6 and partial["meta"]["skipped_count"] == 1
        assert sum(r["unit_count"] for r in partial["results"]) == 6
    damaged = GEN.replace("MVSESSF1,NSW1", "MVSESSF1,NSW")
    partial = fixture("--duid", "MVSES1", gen=damaged)
    assert partial["results"][0]["mapping"] == "ambiguous"
    assert partial["meta"]["skipped_count"] == 1 and "MVSES1" in partial["meta"]["skipped"][0]
    # Do not let a damaged second ID assign the entire hybrid to battery storage.
    padded = GEN.replace("MVSES1,MVSESSF1", " mvSes1 ,MVSESSF1")
    assert fixture("--duid", "MVSES1", gen=padded)["results"][0]["mapping"] == "ambiguous"
    assert fixture(gen=padded)["meta"]["matched_units"] == 4
    fixture(gen=GEN.replace("MVSES1,MVSESSF1", ",MVSESSF1"), code=6)
    for problem, status in [(cli.nzfetch.FetchError("unavailable"), 5), ("", 6)]:
        assert fixture(gen=problem, code=status)["meta"]["source_url"] == cli.GENERATORS
    fixture("--station", "unknown", gen=damaged, code=6)
    fixture(data=CSV.replace("21:35", "21:30"), code=6)
    fixture(gen=GEN.replace("NSW1", "").replace("VIC1", ""), code=6)
    for listing in ("", "<html></html>", LISTING[:-12], '<a href="?page=2">' + LISTING):
        fixture(listing=listing, code=6)
    for bad in ("", CSV[:-6], CSV.replace("SCADAVALUE", "OTHER"), CSV.replace("UNIT_SCADA,1", "UNKNOWN,1", 2),
                CSV.replace("YWPS3", "YWPS4"), CSV.replace("555682687", "0")):
        fixture(data=bad, code=6)
    for bad in ("", GEN[:-6], GEN.replace("CO2E_ENERGY_SOURCE", "OTHER")):
        fixture(gen=bad, code=6)
    fixture(now=END - timedelta(minutes=6), code=5)
    assert "Stale" in fixture(now=END + timedelta(minutes=11))["meta"]["warning"]
    assert "nine days" in fixture(gen=GEN.replace("12/23", "12/12"))["meta"]["warning"]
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
    print("[PASS] fixture unit readings, mapping, coverage, dates, input and network failures")
