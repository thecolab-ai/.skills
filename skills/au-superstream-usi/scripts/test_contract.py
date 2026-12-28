#!/usr/bin/env python3
"""Check daily Super Fund Lookup extracts without network access."""
from datetime import date
import json
from pathlib import Path
import sys
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
LINES = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text())
SAMPLE = "\r\n".join(LINES) + "\r\n \r\n"
TODAY = date(2026, 12, 23)


def run(*args, text=SAMPLE, today=TODAY):
    result = text if isinstance(text, Exception) else (text.encode(), "application/octet-stream", cli.URL)
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=[result]) as fetch:
        data = cli.run([*args, "--json"], today)
        if fetch.called:
            assert fetch.call_args.args[0] == cli.URL
            assert fetch.call_args.kwargs["allowed_hosts"] == {"superfundlookup.gov.au"}
        return data


def fixtures():
    query = ["--name", "example super"]
    first = run(*query, "--limit", "1")
    assert first["meta"]["total"] == 2 and first["meta"]["next_offset"] == 1
    assert first["meta"]["latest_data"] == "2026-12-23" and first["meta"]["report_zone"] is None
    row, = first["results"]
    assert row["to_date"] == "9999-12-31" and row["contribution_restrictions"] == "Y"
    assert run("--usi", "exa0001au")["results"] == [row]
    # Unicode uppercasing can turn a different character into a real USI.
    changed = SAMPLE.replace("EXA0001AU", "ESA0001AU")
    assert run("--usi", "EſA0001AU", text=changed)["error"]["code"] == 2
    assert run("--name", "pension")["results"] == [row]
    assert run("--abn", "00\u00a0000\u202f000 001")["meta"]["total"] == 2
    assert run("--name", "ExāmpleSuper")["meta"]["total"] == 2
    joined = SAMPLE.replace("Example Super ", "ExampleSuper  ")
    assert run("--name", "Example–Super", text=joined)["meta"]["total"] == 2
    assert run("--name", "Example–Super", text=joined.replace("ExampleSuper  ", "ExampleSuperb "))["error"]["code"] == 2
    multiple = SAMPLE.replace("00000000001 Example", "00000000002 Example", 1)
    assert "multiple fund ABNs" in run(*query, "--limit", "1", text=multiple)["meta"]["warning"]
    print("[PASS] fixture case-insensitive USI, product and fund matching")

    page = run("--abn", "00 000 000 001", "--offset", "1")
    row, = page["results"]
    assert row["usi"] == "00000000001002" and row["contribution_restrictions"] == "N"
    assert row["from_date"] == "2014-12-01" and row["to_date"] == "2027-06-30"
    assert page["meta"]["next_offset"] is None and page["meta"]["paging_finished"]
    print("[PASS] fixture full ABN, numeric USI, leading zeros and second page")

    for args in (["--name", " "], ["--usi", "EXA"], ["--abn", "1"], ["--name", "unknown"],
                 query + ["--offset", "2"], query + ["--limit", "0"], query + ["--usi", "EXA0001AU"]):
        assert run(*args)["error"]["code"] == 2
    print("[PASS] fixture invalid search or absent match")

    for old, new in (("ABN", "ABX"), ("USI", "ABC"), ("ProductName", "ProductNames"), ("2 rows", "1 rows"),
                     ("00000000001002", "EXA0001AU     "), ("This Report", "Other Label")):
        assert old in SAMPLE
        assert run(*query, text=SAMPLE.replace(old, new))["error"]["code"] == 6, old
    for text in ("", SAMPLE[:-15], SAMPLE.replace(LINES[2] + "\r\n", "")):
        assert run(*query, text=text)["error"]["code"] == 6
    for old, new in ((" N  ", " X  "), ("2014-12-01", "2029-12-01"), ("Saver ", "Saver"),
                     ("2014-07-01", "2014-07-32"), (LINES[2], "")):
        broken = SAMPLE.replace(old, new)
        result = run(*query, text=broken)
        meta = result["meta"]
        assert meta["report_rows"] == 2 and meta["total"] == 1 and len(result["results"]) == 1
        assert meta["skipped_count"] == 1 and meta["skipped_records"][0] in meta["warning"]
        assert run("--name", "unknown", text=broken)["error"]["code"] == 6
    assert "00000000001002" in run(*query, text=SAMPLE.replace("Saver ", "Saver"))["meta"]["warning"]
    assert run(*query, text=SAMPLE.replace("2014-", "XXXX-"))["error"]["code"] == 6
    duplicate = SAMPLE.replace("00000000001002", "EXA0001AU     ").replace(" N  ", " X  ")
    assert run("--usi", "EXA0001AU", text=duplicate)["error"]["code"] == 6
    for invalid in ("20141201  ", "2014-W49-1"):
        broken = SAMPLE.replace("2014-12-01", invalid)
        assert run(*query, text=broken)["meta"]["skipped_count"] == 1
    assert run(*query, today=date(2026, 12, 20))["error"]["code"] == 6
    old = run("--name", "pénsion", today=date(2027, 1, 1))
    assert old["results"] and "two days old" in old["meta"]["warning"]
    print("[PASS] fixture changed layout, stale dates, duplicate USI and truncation")

    assert run(*query, text=cli.nzfetch.Blocked("403"))["error"]["code"] == 4
    assert run(*query, text=cli.nzfetch.FetchError("timeout"))["error"]["code"] == 5
    error = run(*query, text=cli.nzfetch.RateLimited("HTTP 429", retry_after="45"))["error"]
    assert error["code"] == 4 and error["retry_after"] == "45"
    print("[PASS] fixture block, timeout and retry delay")


def check_empty():
    empty = "\r\n".join(LINES[:2] + ["", "(0 rows affected)", LINES[-1]])
    result = run("--name", "example", text=empty)
    assert result["results"] == [] and result["meta"]["report_rows"] == 0
    assert result["meta"]["paging_finished"] and "unknown" in result["meta"]["warning"]
    assert run("--name", "example", "--offset", "1", text=empty)["error"]["code"] == 2
    assert run("--name", "example", text=empty.replace("(0 rows", "(1 rows"))["error"]["code"] == 6
    for url, code in ((cli.SOURCE, 6), (cli.SOURCE + "/?download=usi", 0)):
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(SAMPLE.encode(), "", url)):
            data = cli.run(["--name", "example"], TODAY)
            assert data.get("error", {}).get("code", 0) == code


if __name__ == "__main__":
    check_empty()
    audit = audit_skill(ROOT)
    print(json.dumps(audit))
    if not audit["ok"]:
        sys.exit(1)
    fixtures()
