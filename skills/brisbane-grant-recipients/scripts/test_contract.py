#!/usr/bin/env python3
"""Test register completeness and local selection offline."""
import json
from copy import deepcopy
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import CATALOGUE, CSV, fixtures, invoke


def main():
    report = audit_skill(Path(__file__).resolve().parents[1])
    assert report["ok"], report
    fixtures()
    check_filters_and_skips()
    row, = invoke("--grant", "Lord Mayor’s Community Fund - Wynnum Manly",
                  "--recipient", "Alliance Francaise", csv=CSV.replace(b"Red Cross", "Alliance Française".encode()))["results"]
    assert row["organisation_recipient"] == "Alliance Française Wynnum"
    args = ["--round", "2024-25", "--recipient", "red cross"]
    assert invoke(*args)["results"][0]["amount_approved"] == "454.54"
    assert not invoke(*args, "--grant", "historical")["results"]
    assert invoke(*args, csv=CSV.replace(b"454.54", b""))["results"][0]["amount_approved"] is None
    assert invoke("--grant", "Historical Organisations")["meta"]["returned"] == 1
    partial = invoke(*args, csv=CSV.replace(b"Trauma Teddies toy-making supplies", b""))
    assert partial["results"][0]["project"] is None and partial["meta"]["partial"]
    assert "11992" in partial["meta"]["warnings"][-1]
    for broken in (CSV.replace(b"Councillor grants", b""), CSV.replace(b"2024-25,Red", b"2024-26,Red"),
                   CSV.replace(b"2024-25,Red", b"2025-26,Red")):
        good = invoke("--round", "2024-25", csv=broken)
        assert good["meta"]["total"] == 2 and good["meta"]["skipped_count"] == 1
        assert good["results"][0]["index"] == "12030" and "11992" in good["meta"]["warnings"][-1]
        assert "11992" in invoke(*args, csv=broken, expected=6)["error"]["message"]
    for invalid in ([], ["--round", "2025-25"], ["--round", "2015-16"], ["--recipient", " "],
                    ["--grant", "arts", "--invalid"]):
        invoke(*invalid, expected=2)
    for broken in (b"", CSV[:120], CSV.replace(b"11992", b"12030"), CSV.replace(b"amount_", b"fee_"),
                   CSV.replace(b"2024-25", b"2024-26"), CSV.replace(b"454.54", b"454,54")):
        invoke(*args, csv=broken, expected=6)
    invoke(*args, catalogue={**CATALOGUE, "fields": []}, expected=6)
    invoke(*args, failure=cli.nzfetch.Blocked("403"), expected=4)
    invoke(*args, failure=cli.nzfetch.FetchError("timeout"), expected=5)
    limited = invoke(*args, failure=cli.nzfetch.RateLimited("429", retry_after="12"), expected=4)
    assert limited["error"]["retry_after"] == "12"
    print(json.dumps(report))


def check_filters_and_skips():
    sample = CSV.replace(b"454.54,,", b"454.54,12345678901,")
    for period in ("2024–25", "2024/25", " 2024 — 2025 "):
        data = invoke("--round", period, "--project", "Tēddies toy–making",
                      "--abn", "12 345 678 901", csv=sample)
        row, = data["results"]
        assert row["index"] == "11992" and row["grant_round"] == "2024-25"
        assert row["abn"] == "12345678901"
    assert not invoke("--project", "Trauma", "--abn", "12345678902", csv=sample)["results"]
    assert not invoke("--project", "Historical Organisations")["results"]
    missing = CSV.replace(b"Trauma Teddies toy-making supplies", b"")
    invoke("--project", "Trauma", csv=missing, expected=6)
    assert "11992" in invoke("--recipient", "Guild", csv=missing)["meta"]["warnings"][-1]
    # The only row with an unknown project is excluded by the recipient filter.
    assert not invoke("--recipient", "Guild", "--project", "Trauma", csv=missing)["results"]
    invoke("--recipient", "Red Cross", "--project", "Trauma", csv=missing, expected=6)
    for period in ("2024//25", "2024-/25", "20’24-25"):
        invoke("--round", period, expected=2)
    for flag, value in (("--round", "2024/1925"), ("--round", "2024–26"), ("--project", "’"),
                        ("--abn", "1234567890"), ("--abn", "1234567890x")):
        invoke(flag, value, expected=2)
    for bad in (CSV.replace(b"11992", b""), CSV.replace(b"11992", b"bad"),
                CSV.replace(b"454.54", b"454,54")):
        result = invoke("--round", "2024-25", csv=bad)
        assert [r["index"] for r in result["results"]] == ["12030"]
        assert result["meta"]["skipped_count"] == 1 and "record 2" in result["meta"]["skipped"][0]
        invoke("--recipient", "Red Cross", csv=bad, expected=6)
    info = deepcopy(CATALOGUE)
    info["metas"]["default"]["records_count"] = 3
    result = invoke("--round", "2024-25", csv=CSV.rstrip() + b"\n" + CSV.splitlines()[-1], catalogue=info)
    assert result["meta"]["skipped_count"] == 2 and result["meta"]["returned"] == 1
    assert all("11992" in gap for gap in result["meta"]["skipped"])
    sample = CSV.replace(b"2024-25", b"2023-24", 1).replace(b"11992", b"")
    assert "Latest round" in invoke("--round", "2023-24", csv=sample)["meta"]["warnings"][-1]
    invoke("--round", "2023-24", csv=CSV.replace(b"2024-25", b"2023-24"), expected=6)


def check_empty():
    import io
    from contextlib import redirect_stdout

    info = deepcopy(CATALOGUE)
    info["metas"]["default"]["records_count"] = 0
    header = (Path(__file__).resolve().parents[1] / "tests/fixtures/empty.csv").read_bytes()
    for flags in (["--json"], []):
        with redirect_stdout(io.StringIO()) as out, \
                patch.object(cli, "fetch_json", return_value=info), \
                patch.object(cli.nzfetch, "fetch_bytes", return_value=(header, None, cli.DOWNLOAD.replace("%2C", ","))):
            assert cli.main(["--round", "2024-25"] + flags) == 0, out.getvalue()
        if flags:
            data = json.loads(out.getvalue())
            assert data["results"] == [] and data["meta"]["source_url"]
        assert "listed" in out.getvalue()
    invoke("--round", "2024-25", catalogue=info, expected=6)
    with patch.object(cli, "fetch_json", return_value=info), patch.object(
            cli.nzfetch, "fetch_bytes", return_value=(header, None, cli.DOWNLOAD.split("?")[0])):
        assert cli.lookup(["--round", "2024-25"])["error"]["code"] == 6


def check_catalogue_flags():
    url = cli.URL
    for flags in ({"links": {"next": "page2"}}, {"links": [{"rel": "next", "href": "page2"}]},
                  {"data_visible": "false"}):
        body = json.dumps(dict(flags, metas={"default": {"records_count": 0}})).encode()
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(body, "application/json", url)):
            with TestCase().assertRaises(ValueError):
                cli.fetch_json(url)


if __name__ == "__main__":
    check_catalogue_flags()
    check_empty()
    from cli import plain
    assert plain("Hawke’s Bay – Café") == plain("Hawkes Bay-cafe") == "hawkes bay cafe"
    assert not plain(" ’ ")
    main()
