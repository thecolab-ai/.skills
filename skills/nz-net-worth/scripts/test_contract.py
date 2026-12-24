#!/usr/bin/env python3
"""Exercise Stats NZ age bands, missing survey estimates and failure envelopes."""
from unittest.mock import patch

import cli
from smoke_test import ROOT, SAMPLE, fixtures
from contract_test import run_contract_test


def check(code, *args, raw=SAMPLE, failure=None):
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=failure, return_value=(raw, "csv", cli.URL)):
        data = cli.lookup([*args, "--json"])
    assert data.get("error", {}).get("code", 0) == code, data.get("error")
    m = data["meta"]
    assert m["source_url"] == cli.URL and m["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == []
    else:
        assert m["returned"] == len(data["results"]) and m["returned"] + m["skipped_count"] == m["total"]
        assert m["latest_data"] == data["results"][0]["year_ended"]
    return data


def checks():
    fixtures()
    for year in cli.YEARS:
        meta = check(0, "--year", year)["meta"]
        assert meta["total"] == 16 and not meta["partial"] and meta["paging_complete"]
        assert meta["latest_data"] == f"{year}-06-30" and meta["revised"] == (year == "2021")
    assert [r["estimate_nzd_thousands"] for r in check(0, "--age-group", "total")["results"]] == [136, 489]
    assert check(0, "--age-group", "75+")["results"][0]["estimate_nzd_thousands"] == 590
    for args in (["--year", "2023"], ["--age-group", "75"], ["--age-group", "all"], ["--page", "2"]):
        check(2, *args)
    line = b"T7.01,W999,A15,2024,E1,4,20.9,3,5,\n"
    assert line in SAMPLE
    for replacement in (b"", line + line, line.replace(b",4,", b",6,"), line.replace(b"20.9", b"NaN"),
                        line.replace(b"E1", b"E2"), line[:-1] + b"S\n", line.replace(b",5,", b",5")):
        meta = check(0, raw=SAMPLE.replace(line, replacement))["meta"]
        assert meta["partial"] and meta["returned"] == 15 and meta["skipped_count"] == 1
        assert meta["skipped"][0]["measure"] == "median" and meta["skipped"][0]["age_group"] == "15-24"
    truncated = check(0, raw=SAMPLE[:-37])["meta"]
    assert truncated["partial"] and truncated["possible_truncation"] and not truncated["paging_complete"]
    for raw in (b"", b"blocked", b"\xff", SAMPLE.replace(b"UpperCIB", b"upper"),
                SAMPLE.replace(b"2024", b"2017"), SAMPLE[:100]):
        check(6, raw=raw)
    check(4, failure=cli.nzfetch.Blocked("403"))
    assert check(4, failure=cli.nzfetch.RateLimited("429", retry_after="15"))["error"]["retry_after"] == "15"
    check(5, failure=cli.nzfetch.FetchError("unavailable"))


if __name__ == "__main__":
    checks()
    raise SystemExit(run_contract_test(ROOT))
