#!/usr/bin/env python3
"""Exercise Stats NZ age bands, missing survey estimates and failure envelopes."""
from unittest.mock import patch

import cli
from smoke_test import ROOT, SAMPLE, fixtures
from contract_test import run_contract_test


def check(code, *args, raw=SAMPLE, failure=None, final=cli.URL):
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=failure, return_value=(raw, "csv", final)):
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
    for alias, label in (("“35–44”", "35-44"), (" 55 to 64 ", "55-64"), ("75 and over", "75+"),
                         ("Tōtal", "Total"), ("25‑34", "25-34")):
        rows = check(0, "--age-group", alias)["results"]
        assert len(rows) == 2 and all(r["age_group"] == label for r in rows)
    recent = check(0, "--age-group", "35–44")
    assert recent["meta"]["previous_survey_year"] == "2021"
    assert recent["results"][0]["change_from_previous"] == dict(
        percent=9.2, sampling_error_pp=4.5, lower_ci_percent=4.8, upper_ci_percent=13.7)
    early = check(0, "--year", "2018")
    assert early["results"][1]["change_from_previous"]["percent"] == -28.5
    assert early["results"][2]["change_from_previous"]["percent"] == 0
    assert check(0, "--year", "2015")["meta"]["previous_survey_year"] is None
    change = b"T7.01,W999,A15,2024,E2,27,8.4,18.7,35.4,\n"
    # The five identifying fields still reveal a duplicate even if its value is damaged.
    for record in (line, change):
        prefix = record.split(b",", 5)[:5]
        for suffix in (b"\xff,0,0,0,\n", b'"broken\n', b"1,2\n"):
            duplicate = b",".join(prefix) + b"," + suffix
            result = check(0, raw=SAMPLE.replace(record, record + duplicate))
            meta = result["meta"]
            assert meta["malformed_line_count"] == 1
            if record == line:
                assert meta["returned"] == 15 and meta["skipped"][0]["measure"] == "median"
            else:
                assert meta["returned"] == 16 and meta["skipped_change_count"] == 1
                assert result["results"][0]["change_from_previous"] is None
    for bad in (b"", change + change, change.replace(b"8.4", b"-8.4"), change.replace(b"35.4", b"10"),
                change[:-1] + b"S\n", change.replace(b"27,", b"NaN,")):
        result = check(0, raw=SAMPLE.replace(change, bad))
        meta = result["meta"]
        assert meta["partial"] and meta["returned"] == 16 and meta["skipped_change_count"] == 1
        assert meta["skipped_changes"] == [dict(age_group="15-24", measure="median")]
        assert result["results"][0]["change_from_previous"] is None
    for bad in (b'"broken\n', b'\xff\n'):
        meta = check(0, raw=SAMPLE.replace(line, bad))["meta"]
        assert meta["malformed_line_count"] == 1 and meta["paging_complete"]
        assert meta["malformed_lines"] == [SAMPLE[:SAMPLE.index(line)].count(b"\n") + 1]
        assert meta["returned"] == 15 and meta["skipped"][0]["age_group"] == "15-24"
    truncated = check(0, raw=SAMPLE[:-37])["meta"]
    assert truncated["partial"] and truncated["possible_truncation"] and not truncated["paging_complete"]
    for raw in (b"", b"blocked", b"\xff", SAMPLE.replace(b"UpperCIB", b"upper"),
                SAMPLE.replace(b"2024", b"2017"), SAMPLE[:100]):
        check(6, raw=raw)
    check(4, failure=cli.nzfetch.Blocked("403"))
    assert check(4, failure=cli.nzfetch.RateLimited("429", retry_after="15"))["error"]["retry_after"] == "15"
    check(5, failure=cli.nzfetch.FetchError("unavailable"))


if __name__ == "__main__":
    check(6, raw=SAMPLE.splitlines(keepends=True)[0])
    check(6, final=cli.RELEASE)
    check(0, final=cli.URL + "#download")
    checks()
    raise SystemExit(run_contract_test(ROOT))
