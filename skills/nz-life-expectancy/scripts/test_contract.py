#!/usr/bin/env python3
"""Exercise Stats NZ age labels, missing percentiles and failure envelopes."""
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
        assert m["latest_data"] == "2022-2024"
    return data


def checks():
    fixtures()
    full = check(0)
    assert full["meta"]["total"] == 12 and not full["meta"]["partial"] and full["meta"]["paging_complete"]
    assert [r["estimate_years"] for r in full["results"][:2]] == [83.45, 80.12]
    assert check(0, "--age", "65", "--sex", "MALE", "--population", "non-Māori")["results"][0]["estimate_years"] == 19.81
    for age, count in (("100", 2), ("100+", 10), ("105+", 2)):
        rows = check(0, "--age", age)["results"]
        assert len(rows) == count and all(r["age_label"] == age for r in rows)
    for args in (["--age", "100", "--population", "Asian"], ["--age", "105"], ["--age", "0+"],
                 ["--population", "NZ"], ["--population", ""], ["--sex", "none"], ["--page", "2"]):
        check(2, *args)
    line = b"ex,50%,2022-2024,Female,0,83.45,NZ total\n"
    assert line in SAMPLE
    number = SAMPLE.splitlines().index(line.strip()) + 1
    # A corrupt value still belongs to the same population and percentile.
    corrupt = line.replace(b"83.45", b"8\xff.17")
    for duplicate in (line + corrupt, corrupt + line):
        data = check(0, raw=SAMPLE.replace(line, duplicate))
        assert data["meta"]["malformed_line_count"] == 1
        assert data["results"] == full["results"][1:]
    for bad in (line.replace(b"83.45", b'"83.45'), line.replace(b"83.45", b"\xff"),
                line.replace(b"2022-2024", b"2017-2019")):
        raw = SAMPLE.replace(line, bad)
        data = check(0, raw=raw)
        meta = data["meta"]
        assert meta["partial"] and meta["malformed_lines"] == [number] and meta["malformed_line_count"] == 1
        assert meta["skipped_count"] == 1 and meta["skipped"][0]["sex"] == "Female"
        assert meta["skipped"][0]["population"] == "NZ total" and data["results"] == full["results"][1:]
        check(6, "--population", "NZ total", "--sex", "Female", raw=raw)
    for replacement in (b"", line + line, line.replace(b"83.45", b"86"), line.replace(b"83.45", b"NaN"),
                        line.replace(b"50%", b"5%"), line.replace(b",NZ total", b"")):
        raw = SAMPLE.replace(line, replacement)
        meta = check(0, raw=raw)["meta"]
        assert meta["partial"] and meta["returned"] == 11 and meta["skipped"][0]["population"] == "NZ total"
        check(6, "--population", "NZ total", "--sex", "Female", raw=raw)
    truncated = check(0, raw=SAMPLE[:-70])["meta"]
    assert truncated["partial"] and truncated["possible_truncation"] and not truncated["paging_complete"]
    missing_bound = SAMPLE.replace(b"100+,2.14,European or Other", b"100+,,European or Other")
    assert check(0, raw=missing_bound)["meta"]["possible_truncation"]
    for raw in (b"", b"blocked", b"\xff", SAMPLE.replace(b"quantile", b"value"),
                SAMPLE.replace(b"2022-2024", b"2017-2019"), SAMPLE[:100]):
        check(6, raw=raw)
    check(4, failure=cli.nzfetch.Blocked("403"))
    assert check(4, failure=cli.nzfetch.RateLimited("429", retry_after="15"))["error"]["retry_after"] == "15"
    check(5, failure=cli.nzfetch.FetchError("unavailable"))


def check_empty():
    header = SAMPLE.splitlines()[0]
    check(6, raw=header)
    check(6, raw=header + b"\n")
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(SAMPLE, "csv", cli.RELEASE)):
        assert cli.lookup([])["error"]["code"] == 6
    check(6, raw=header + b"\ninvalid")


if __name__ == "__main__":
    check_empty()
    from cli import plain
    assert plain("Hawke’s Bay – Café") == plain("Hawkes Bay-cafe") == "hawkes bay cafe"
    assert not plain(" ’ ")
    checks()
    raise SystemExit(run_contract_test(ROOT))
