#!/usr/bin/env python3
"""Offline AEC and CLI checks."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli
import smoke_test
from contract_test import audit_skill



def invoke(argv, body="", failure=None, expected=0):
    out = io.StringIO()
    with redirect_stdout(out), patch.object(
            cli.nzfetch, "fetch_bytes", return_value=(body, "application/zip", cli.URL), side_effect=failure):
        code = cli.main([*argv, "--json"])
    data = json.loads(out.getvalue())
    assert code == expected, data
    assert data["meta"]["source_url"] == cli.URL and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return data


def check_index():
    smoke_test.check_fixture()
    sample = smoke_test.SAMPLE.read_text(encoding="utf-8")
    archive = smoke_test.archive
    args = ["2024-25"]
    data = invoke(["2024-2025", "--group", "the greens", "--name", "south"], archive(sample))
    assert data["meta"]["total"] == 4 and data["meta"]["returned"] == 1
    assert data["results"][0]["csv_row"] == 4 and data["results"][0]["debts_aud"] == 11172
    for invalid in (["2023-24"], ["2024-26"], [], args + ["--name", " "],
                    args + ["--group", "absent"], args + ["--name", "absent"]):
        invoke(invalid, archive(sample), expected=2)
    duplicate = sample + sample.splitlines()[1] + "\n"
    old = archive(duplicate.replace("2024-25", "1999-2000"))
    records = invoke(["1999-00"], old)
    assert records["meta"]["end_date"] == "2000-06-30"
    assert records["results"][-1]["same_name_records_in_year"] == 2
    assert "Repeated" in records["meta"]["note"]
    for bad in (b"<html>", archive(sample)[:-16], archive(sample, "Other.csv"),
                archive(""), archive(sample.replace("Total Debts", "Debts")),
                archive(sample.replace("2024-25", "2022-23", 1))):
        invoke(args, bad, expected=6)
    invoke(args, failure=cli.nzfetch.Blocked("403"), expected=4)
    invoke(args, failure=cli.nzfetch.FetchError("unavailable"), expected=5)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="45")
    assert invoke(args, failure=limited, expected=4)["error"]["retry_after"] == "45"


def check_empty():
    sample = smoke_test.SAMPLE.read_text()
    header = sample.splitlines(keepends=True)[0]
    empty = smoke_test.archive(header)
    result = invoke(["2024-25", "--group", "Liberal"], empty)
    assert result["results"] == [] and result["meta"]["latest_year_ending"] is None
    assert result["meta"]["file_rows"] == 0 and "No returns listed" in result["meta"]["note"]
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(empty, "", cli.URL)), redirect_stdout(io.StringIO()) as out:
        assert cli.main(["2024-25"]) == 0
    assert "No returns listed" in out.getvalue() and cli.URL in out.getvalue()
    for bad in (header + "Unavailable", header.replace("Total Debts", "Debts")):
        invoke(["2024-25"], smoke_test.archive(bad), expected=6)
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(smoke_test.archive(sample), "", cli.URL + "Other")):
        assert cli.run(["2024-25"])["error"]["code"] == 6


def check_answers():
    sample = smoke_test.SAMPLE.read_text()
    for year in ("2024–25", " 2024 / 2025 "):
        data = invoke([year, "--name", "“Grēens”"], smoke_test.archive(sample))
        assert len(data["results"]) == 2 and data["meta"]["party_groups"] == ["Liberal", "The Greens"]
    miss = invoke(["2024-25", "--group", "Liberal Party"], smoke_test.archive(sample), expected=2)
    assert "Liberal, The Greens" in miss["error"]["message"]
    for field, value, name in (("603309", "", "Australian Greens"), ("1215394", "-1", "Animal Justice Party"),
                               ("2024-25", "bad", "Animal Justice Party")):
        body = smoke_test.archive(sample.replace(field, value, 1))
        data = invoke(["2024-25"], body)
        meta = data["meta"]
        assert meta["returned"] == 3 and meta["file_rows"] == 4 and not meta["paging_complete"]
        assert meta["skipped_count"] == 1 and name in meta["skipped"][0]
        invoke(["2024-25", "--name", "absent"], body, expected=6)
        invoke(["2024-25", "--group", "other"], body, expected=6)
    invoke(["2024-25"], smoke_test.archive(sample.replace("2024-25", "?")), expected=6)
    # A damaged 2025 row cannot account for an absent 2023 return.
    outside = sample.splitlines()[1].replace("2024-25", "2025-26").replace("1215394", "")
    gap = sample.replace("2024-25", "2022-23", 1) + outside + "\n"
    invoke(["2024-25"], smoke_test.archive(gap), expected=6)
    invoke(["2024-25"], smoke_test.archive(sample.replace("2024-25", "2022-23", 1) + "\n"), expected=6)
    gap = sample.replace("2024-25", "2022-23", 1).replace("603309", "")
    invoke(["2024-25"], smoke_test.archive(gap), expected=6)


if __name__ == "__main__":
    check_answers()
    check_empty()
    import cli
    assert cli.plain("Hawke’s Bāy–2026") == cli.plain("Hawkes Bay 2026")
    assert cli.plain(" \u200b’ ") == ""

    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        check_index()
        report["checks"].append("Annual ZIP, duplicate returns, financial years and errors")
    print(json.dumps(report, indent=2))
    raise SystemExit(0 if report["ok"] else 1)
