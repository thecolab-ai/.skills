#!/usr/bin/env python3
"""Offline checks for rate disclosure, labels, dimensions and errors."""
from copy import deepcopy
from contextlib import redirect_stdout
import io
from unittest.mock import patch

import cli
from smoke_test import ROOT, SAMPLE, main as smoke, book
from contract_test import run_contract_test


def check(code, *args, raw=book(), year="2023", final=cli.URL):
    with patch.object(cli.nzfetch, "fetch_bytes") as fetch:
        if isinstance(raw, Exception):
            fetch.side_effect = raw
        else:
            fetch.return_value = raw, "xlsx", final
        data = cli.lookup(["--year", year, *args, "--json"])
    assert data.get("error", {}).get("code", 0) == code, data.get("error")
    assert data["meta"]["source_url"] == cli.URL and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == []
    return data


def check_totals():
    tail = ["Number", "Rate", "Pop count", "Lower interval", "Upper interval"]
    nz = [["Year", "Grouping variable", "Grouping value", *tail],
          ["2023", "Overview", "Total", "29719", "349.3", "5246700", "347.6", "351.0"],
          ["2023", "Sex", "Female", "13914", "330.9", "2635930", "328.6", "333.3"],
          ["2023", "Sex", "Male", "15805", "372.6", "2610680", "370.2", "375.1"],
          ["2023", "DHB", "West Coast", "234", "336.3", "34260", "313.5", "360.1"]]
    raw = book(nz, name="Registrations_all nz")
    total = check(0, "--cancer", "all cancers", "--district", "NZ", raw=raw)
    assert total["meta"]["worksheet"] == "Registrations_all nz" and not total["meta"]["partial"]
    assert {r["sex"]: r["registrations"] for r in total["results"]} == {
        "AllSex": 29719, "Female": 13914, "Male": 15805}
    overall, = check(0, "--cancer", "all", "--sex", "all", raw=raw)["results"]
    assert overall["cancer"] == "All cancers" and overall["rate_per_100000"] == 349.3
    check(6, "--cancer", "all", raw=book())
    check(6, "--cancer", "all", raw=book([["Year", "Sex", "District", *tail], *nz[1:]], name="Registrations_all nz"))
    nz[2][3] = "?"
    broken = book(nz, name="Registrations_all nz")
    data = check(0, "--cancer", "all", raw=broken)
    assert data["meta"]["partial"] and data["meta"]["skipped"][0]["row"] == 3
    check(6, "--cancer", "all", "--sex", "female", raw=broken)
    districts = [["Year", "Sex", "District", *tail],
                 ["2023", "AllSex", *nz[4][2:]],
                 ["2023", "Female", "West Coast", "110", "351.7", "16740", "320.0", "385.4"],
                 ["2023", "Male", "West Coast", "124", "311.6", "17620", "279.7", "345.7"],
                 ["2023", "Male", "All New Zealand", "15788", "372.2", "2610680", "369.7", "374.7"]]
    data = check(0, "--cancer", "all", "--district", "West Coast", "--sex", "female",
                 raw=book(districts, name="Registrations_by_District"))
    assert not data["meta"]["partial"] and data["results"][0]["registrations"] == 110
    assert data["meta"]["worksheet"] == "Registrations_by_District"
    # Aliases accepted by the filter must not bypass duplicate detection.
    districts[2][2] = "Capital & Coast"
    duplicate = ["2023", "Female", "Capital and Coast", "111", *districts[2][4:]]
    conflict = book([*districts, duplicate], name=cli.DISTRICT)
    check(6, "--cancer", "all", "--district", "Capital & Coast", "--sex", "female", raw=conflict)


def checks():
    out = io.StringIO()
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(book(), "xlsx", cli.URL)), redirect_stdout(out):
        assert smoke() == 0
    assert "[PASS] fixture" in out.getvalue() and "[PASS] live" in out.getvalue()
    check(6, final=cli.TABLE)
    national = check(0)
    assert national["meta"]["returned"] == 4 and not national["meta"]["partial"]
    assert check(0, "--cancer", "Lung", "--sex", "all")["results"][0]["registrations"] == 2590
    assert len(check(0, "--cancer", "lung (c33-c34)")["results"]) == 3
    assert len(check(0, "--cancer", "C33–C34", "--district", "New Zealand")["results"]) == 3
    check(2, "--cancer", "C33")
    rows = deepcopy(SAMPLE)
    for row in rows[1:]:
        if row[2] == "West Coast":
            row[2] = "Capital & Coast"
    assert len(check(0, "--cancer", "lung cancer", "--district", "Capital and Coast", raw=book(rows))["results"]) == 3
    check_totals()
    district = check(0, "--district", " west  COAST ", "--cancer", "bladder", year="2022")
    assert district["meta"]["partial"] and district["meta"]["unavailable_rates"] == 1
    assert district["results"][0]["rate_per_100000"] is None
    assert district["meta"]["year"] == 2022 and district["meta"]["latest_data"] == "2023"
    for args in (("--cancer", "unknown"), ("--sex", "unknown"), ("--cancer", "bladder", "--sex", "all"),
                 ("--district", "zzz"), ("--page", "2"), ("--district", " ")):
        check(2, *args)
    check(2, year="2024")
    for raw in (b"", book()[:-40], book(SAMPLE[:1]), book(dimension="A1:I99"),
                book([["Date", *SAMPLE[0][1:]], *SAMPLE[1:]])):
        check(6, raw=raw)
    for col, damaged in ((0, "9999"), (3, "-1"), (4, "S"), (5, "0"), (6, "2000"), (8, "unknown")):
        rows = deepcopy(SAMPLE)
        rows[-1][col] = damaged
        r = check(0, raw=book(rows))["meta"]
        assert r["partial"] and r["skipped_count"] == 1 and r["uneven_coverage"]
        check(6, "--district", "West Coast", "--sex", "all", raw=book(rows))
    rows = deepcopy(SAMPLE)
    for row in rows[1:]:
        if row[2] == "West Coast":
            row[3] = "?"
    check(6, "--district", "West Coast", raw=book(rows))
    rows = deepcopy(SAMPLE)
    for row in rows[1:]:
        if row[0] == "2023":
            row[3] = "?"
    check(6, year="2023", raw=book(rows))
    rows = deepcopy(SAMPLE)
    rows[2][3] = "0"
    zero = check(0, "--district", "West Coast", "--cancer", "bladder", year="2022", raw=book(rows))
    assert zero["results"][0]["registrations"] == 0 and zero["results"][0]["rate_marker"] == "S"
    assert check(0, raw=book([*SAMPLE, SAMPLE[-1]]))["meta"]["skipped_count"] == 2
    clash = list(SAMPLE[-1])
    clash[1:4] = ["LUNG (C33-C34)", "West  Coast", "27"]
    conflict = book([*SAMPLE, clash])
    assert check(0, raw=conflict)["meta"]["skipped_count"] == 2
    check(6, "--district", "West Coast", "--sex", "all", raw=conflict)
    check(4, raw=cli.nzfetch.Blocked("403"))
    assert check(4, raw=cli.nzfetch.RateLimited("429", retry_after="20"))["error"]["retry_after"] == "20"
    check(5, raw=cli.nzfetch.FetchError("timeout"))


if __name__ == "__main__":
    assert cli.plain("Hawke’s Bay 2026–27") == cli.plain("Hawke's Bay 2026-27")
    assert cli.plain("Türkiye") == "turkiye" and not cli.plain(" ’ ")
    checks()
    raise SystemExit(run_contract_test(ROOT))
