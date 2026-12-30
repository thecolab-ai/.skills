#!/usr/bin/env python3
"""Test incomplete flags, filtering, omitted fields and source errors offline."""
from contextlib import redirect_stdout
import io
import json
from unittest.mock import patch

import cli
from contract_test import run_contract_test
from smoke_test import CSV, REGIONS, SKILL, fixture


def invoke(*args, raw=CSV, failure=None, code=0):
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=failure,
                      return_value=(raw, "text/csv", cli.SOURCE)), redirect_stdout(io.StringIO()) as out:
        assert cli.main([*args, "--json"]) == code
    data = json.loads(out.getvalue())
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"] == cli.SOURCE
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return data


@patch.object(cli, "MIN_ROWS", 3)
@patch.object(cli, "REGIONS", REGIONS)
def checks():
    fixture()
    data = invoke("--address", "0820")
    assert len(data["results"]) == data["meta"]["matched_entries"] == 2
    assert data["meta"]["total_entries"] == 3 and data["meta"]["entries_without_region"] == 1
    assert "latest_data" not in data["meta"] and data["meta"]["paging_complete"]
    assert invoke("--name", "ALPHA", "--region", "darwin")["results"] == data["results"][:1]
    assert invoke("--name", "Ālpha")["results"] == data["results"][:1]
    assert invoke("--name", "preschool")["results"][0]["name"] == "Zed Pre School"
    assert invoke("--name", "St. Māry’s", raw=CSV.replace(b"Alpha", b"St Mary's"))["results"][0]["region"] == "Darwin"
    saints = CSV.replace(b"Alpha", b"St Mary's").replace(b"Example", b"Forrest")
    assert [r["name"] for r in invoke("--name", "St.", raw=saints)["results"]] == ["St Mary's School"]
    assert len(invoke("--name", "st", raw=saints)["results"]) == 2
    for option in ("--name", "--address"):
        invoke(option, "&amp;apos;", code=2)
    # A broken trailing row cannot establish that the alphabetical export reached Z.
    invoke(raw=CSV.replace(b"Zed Pre School", b"Zed,extra,columns"), code=6)
    assert invoke("--address", "Test Street")["results"] == data["results"][:1]
    assert invoke("--address", "Test Rd.")["results"] == data["results"][1:]
    assert invoke("--stage", "pre–school", "--sector", "Government")["meta"]["matched_entries"] == 2
    assert invoke("--stage", "FaFT")["results"][0]["name"] == "Example School"
    invoke("--name", "preschool", "--stage", "preschool", code=2)
    invoke("--stage", "unknown", code=2)
    invoke("--sector", "unknown", code=2)
    broken = CSV.replace(b"Zed Pre School", b"wrong,columns,OMITTED\nZed Pre School")
    partial = invoke(raw=broken)
    assert partial["meta"]["skipped_records"] == ["4"] and len(partial["results"]) == 3
    assert "OMITTED" not in json.dumps(partial)
    invoke("--name", "missing", raw=broken, code=6)
    partial = invoke(raw=CSV.replace(b"Yes", b"?", 1))["meta"]
    assert partial["skipped_count"] == 1 and partial["skipped_records"] == ["2 (Alpha School)"]
    for value in (b"Unknown", b"bad\xff"):
        partial = invoke(raw=CSV.replace(b",n/a,", b"," + value + b",", 1))
        assert partial["meta"]["skipped_records"] == ["4 (Zed Pre School)"]
    inserted = CSV.replace(b",,Urban", b",OMITTED,Urban").replace(b",Darwin,,,,,", b",Darwin,,OMITTED,,,")
    assert "OMITTED" not in json.dumps(invoke(raw=inserted))
    invoke("--name", "missing", code=2)
    invoke("--region", "unknown", code=2)
    invoke("--address", " ", code=2)
    invoke("--address", "0820", "--region", "Barkly", code=2)
    for raw in (b"", b"<html>blocked</html>", CSV[:60], CSV[:-2], CSV.replace(b"Region", b"Area"),
                CSV.replace(b"Barkly", b""), CSV.replace(b"Zed", b"Other"),
                CSV.replace(b"No,", b"")):
        invoke(raw=raw, code=6)
    for raw in (CSV.replace(b"Yes", b"", 1), CSV.replace(b"Alpha School", b"")):
        invoke("--name", "missing", raw=raw, code=6)
        partial = invoke(raw=raw)
        assert partial["meta"]["partial"]
        assert len(partial["results"]) == 2 and "lines 2" in partial["meta"]["note"]
    invoke(failure=cli.nzfetch.Blocked("403"), code=4)
    invoke(failure=cli.nzfetch.FetchError("timeout"), code=5)
    limited = invoke(failure=cli.nzfetch.RateLimited("429", retry_after="30"), code=4)
    assert limited["error"]["retry_after"] == "30"


if __name__ == "__main__":
    header = CSV.splitlines(keepends=True)[0]
    empty = invoke(raw=header)
    assert empty["results"] == [] and "No schools listed" in empty["meta"]["note"]
    invoke(raw=header.rstrip(), code=6)
    invoke(raw=header[5:], code=6)
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(header, "text/csv", cli.SOURCE + "?region=Darwin")):
        with redirect_stdout(io.StringIO()):
            assert cli.main(["--json"]) == 6
    assert cli.plain("Hawke’s Bay – Café") == cli.plain("Hawkes Bay-Cafe")
    assert cli.plain("2026–27") == cli.plain("2026-27")
    assert not cli.plain(" ’ ")
    checks()
    invoke(code=6)
    raise SystemExit(run_contract_test(SKILL))
