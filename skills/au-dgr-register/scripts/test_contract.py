#!/usr/bin/env python3
"""Check both trimmed DGR formats with synthetic names and identifiers."""
from datetime import date
import json
from pathlib import Path
import sys
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
SAMPLES = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text())
TODAY = date(2026, 12, 23)
SEARCH = ["--name", "example"]


def text(mode):
    s = SAMPLES[mode]
    return "\r\n".join(s["header"] + s["records"] + s["footer"]) + "\r\n"


def run(mode, *args, data=None, today=TODAY, final=None):
    data = text(mode) if data is None else data
    url = cli.URLS[mode]
    result = data if isinstance(data, Exception) else (data.encode(), "application/octet-stream", final or url)
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=[result]) as fetch:
        out = cli.run([mode, *args, "--json"], today)
        if fetch.called:
            assert fetch.call_args.args[0] == url
            assert fetch.call_args.kwargs["allowed_hosts"] == {"abr.business.gov.au"}
        return out


def fixtures():
    data = run("entities", "--abn", "00 000 000 001")
    assert data["meta"]["total"] == 2 and data["meta"]["latest_data"] == "2026-12-23"
    first, second = data["results"]
    assert first["item_type"] == "Endorsed DGR" and first["postcode"] == "0800"
    assert second["state"] is None and second["postcode"] is None and "fund_name" not in second
    assert second["abn_status"] == "Cancelled" and second["dgr_status_date"] == "2027-01-28"
    print("[PASS] fixture wrapped entities, multiple items, blank location and cancelled ABN")

    data = run("funds", *SEARCH, "--limit", "1")
    assert data["meta"]["next_offset"] == 1 and data["meta"]["missing_fund_names_in_file"] == 1
    assert data["results"] == run("funds", "--name", "library")["results"]
    row, = data["results"]
    assert row["entity_name"] == "Example Entity" and row["fund_name"] == "Library Fund"
    last = run("funds", *SEARCH, "--offset", "1")
    row, = last["results"]
    assert row["item"] == "Items 1 & 4" and row["fund_name"] is None and "item_type" not in row
    assert last["meta"]["paging_finished"] and last["meta"]["next_offset"] is None
    print("[PASS] fixture fund and operator, missing fund name and second page")

    for args in (["--name", " "], ["--abn", "1"], ["--name", "missing"], SEARCH + ["--offset", "2"],
                 SEARCH + ["--limit", "0"], SEARCH + ["--abn", "00000000001"]):
        assert run("entities", *args)["error"]["code"] == 2
    assert cli.run(["invalid", *SEARCH])["error"]["code"] == 2
    print("[PASS] fixture missing match and invalid inputs")

    for mode in SAMPLES:
        raw = text(mode)
        for old, new in (("2 rows", "1 rows"), ("ABN Status", "GST Status"),
                         ("Entity Name", "Other Label"), ("Example", "Example!")):
            assert run(mode, *SEARCH, data=raw.replace(old, new))["error"]["code"] == 6
        for old, new in (("Active", "ACTIVE"), ("2000-07-01", "2000-17-01"), ("Example", "Example!")):
            broken = raw.replace(old, new, 1)
            partial = run(mode, *SEARCH, data=broken)
            assert partial["results"] == [run(mode, *SEARCH)["results"][1]]
            meta = partial["meta"]
            assert meta["skipped_count"] == 1 and meta["report_rows"] == 2 and meta["total"] == 1
            assert meta["skipped_records"] == ["row 1 (ABN 00000000001)"] and "row 1" in meta["warning"]
            assert run(mode, "--name", "absent", data=broken)["error"]["code"] == 6
        assert run(mode, "--abn", "00\u00a0000\u202f000 001")["meta"]["total"] == 2
        for bad in ("", raw[:-28], text("entities" if mode == "funds" else "funds")):
            assert run(mode, *SEARCH, data=bad)["error"]["code"] == 6
        assert "two days old" in run(mode, *SEARCH, today=date(2026, 12, 27))["meta"]["warning"]
    assert run("entities", *SEARCH, data=text("entities").replace("\r\n-\r\n", "\r\n"))["error"]["code"] == 6
    lines = text("entities").splitlines()
    lines[5] = "x"
    wrap = "\r\n".join(lines)
    assert run("entities", *SEARCH, data=wrap)["meta"]["skipped_count"] == 1
    named = text("entities").replace("Example Entity", "St. Mary's_ABC")
    assert run("entities", "--name", "St Māry’s–ABC", data=named)["meta"]["total"] == 2
    tight = text("funds").replace("Example Entity", "St.Philip's AB")
    for name in ("St Philip’s AB", "St.Philip's AB", "StPhilips AB"):
        assert run("funds", "--name", name, data=tight)["meta"]["total"] == 2
    spaced = tight.replace("St.Philip's AB", "St Philip's AB")
    assert run("funds", "--name", "St.Philip's AB", data=spaced)["meta"]["total"] == 2
    fund = text("funds").replace("Library Fund", "Library_Fund")
    assert run("funds", "--name", "library fund", data=fund)["results"][0]["fund_name"] == "Library_Fund"
    print("[PASS] fixture stale, truncated, shifted, wrong list and changed data")

    assert run("funds", *SEARCH, data=cli.nzfetch.Blocked("403"))["error"]["code"] == 4
    assert run("funds", *SEARCH, data=cli.nzfetch.FetchError("timeout"))["error"]["code"] == 5
    error = run("entities", *SEARCH, data=cli.nzfetch.RateLimited("HTTP 429", retry_after="45"))["error"]
    assert error["code"] == 4 and error["retry_after"] == "45"
    print("[PASS] fixture access block, timeout and retry delay")


def check_empty():
    for mode, sample in SAMPLES.items():
        lines = sample["header"] + sample["footer"]
        lines[-3] = "(0 rows affected)"
        assert run(mode, *SEARCH, data="\r\n".join(lines))["error"]["code"] == 6
        assert run(mode, *SEARCH, final=cli.SOURCE)["error"]["code"] == 6


if __name__ == "__main__":
    check_empty()
    assert cli.plain("Hawke’s Bay 2026–27") == cli.plain("Hawke's Bay 2026-27")
    assert cli.plain("Türkiye") == "turkiye" and not cli.plain(" ’ ")
    audit = audit_skill(ROOT)
    print(json.dumps(audit))
    if not audit["ok"]:
        sys.exit(1)
    fixtures()
