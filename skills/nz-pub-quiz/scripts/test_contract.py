#!/usr/bin/env python3
"""Offline repository and pub quiz contracts."""
from contextlib import redirect_stdout
import io
from unittest.mock import patch
import json
import sys
from pathlib import Path

import cli
from smoke_test import fixtures, run

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import audit_skill  # noqa: E402


def regional_checks(sample):
    page = sample["index"].replace(">Auckland<", ">Manawatu/Wanganui/Central North Island<")
    rows = [dict(sample["rows"][0], Name="Duffy?s Bar", Suburb="Wanganui"),
            dict(sample["rows"][1], Name="Test Club", Suburb="Levin")]
    with patch.object(cli, "fetch_text", return_value=page), patch.object(cli, "fetch_json", return_value=rows):
        for region in ("Whanganui", "Manawatū / Whanganui / Central North Island", "Wanganui"):
            code, data = run("--region", region, "--day", "Tue", "--search", "Duffy’s Bar")
            assert code == 0 and data["meta"]["region"] == "Manawatu/Wanganui/Central North Island"
            assert [r["venue"] for r in data["results"]] == ["Duffy?s Bar"]
            assert "?" in data["meta"]["warning"]
        row, = run("--region", "Manawatū", "--search", "Whanganui")[1]["results"]
        assert row["suburb"] == "Wanganui"
        assert run("--region", "Whanganui", "--search", "DuffyXs")[0] == 2
        assert run("--region", "Whanganui", "--day", "T")[0] == 2
        code, data = run("--region", "Central North Island", "--day", "wed")
        assert code == 0 and data["results"][0]["days"] == ["Tuesday", "Wednesday"]
        assert "?" not in data["meta"]["warning"]


def damaged_rows(sample):
    args = ("--region", "Auckland")
    good = sample["rows"][0]
    broken = dict(good, Name="Sample Hall", Datetime="Tuesday, unknown")
    rows = [broken, good, None, dict(good, Name="&nbsp;", Suburb="Hilltown"), dict(good, Name="Club", Extra=True)]
    with patch.object(cli, "fetch_text", return_value=sample["index"]), patch.object(cli, "fetch_json", return_value=rows):
        code, data = run(*args, "--search", "shortland")
        assert code == 0 and [r["venue"] for r in data["results"]] == [good["Name"]]
        meta = data["meta"]
        assert meta["partial"] and meta["skipped_count"] == 4 and len(meta["skipped"]) == 4
        assert meta["listed"] == 5 and meta["returned"] == 1
        assert all(t in meta["warning"] for t in ("Sample Hall", "row 3", "Hilltown", "Club", "Auckland"))
        with redirect_stdout(io.StringIO()) as buf:
            assert cli.main(args) == 0
        assert "Skipped 4" in buf.getvalue() and "Sample Hall" in buf.getvalue()
        for filters in (("--search", "Sample Hall"), ("--day", "Monday")):
            code, data = run(*args, *filters)
            assert code == 6 and "Sample Hall" in data["error"]["message"]
        rows.pop(1)
        code, data = run(*args)
        assert code == 6 and data["meta"]["skipped_count"] == 4


def odd_fields(sample):
    good = sample["rows"][0]
    rows = [good, dict(good, Datetime="Tuesday, 17:05pm"),
            dict(good, Datetime="Tuesday, 7pm and Wednesday, 99pm"),
            dict(good, Name="Broken\ud800"), dict(good, Name="\u200b")]
    with patch.object(cli, "fetch_text", return_value=sample["index"]), patch.object(cli, "fetch_json", return_value=rows):
        code, result = run("--region", "Auckland")
        assert code == 0 and result["meta"]["skipped_count"] == 4 and len(result["results"]) == 1
        assert run("--region", "Auckland", "--day", "Wed")[0] == 6


def paging(sample):
    for attr in ("REL = 'next'", 'rel="nofollow next"', "rel=next"):
        page = sample["index"].replace("</html>", f'<a {attr} href="?page=2">More</a></html>')
        with patch.object(cli, "fetch_text", return_value=page):
            assert run("--regions")[0] == 6


def regional_failure(sample, page):
    for failure in (cli.nzfetch.FetchError("timeout"), {"next": 2}):
        for replies in ([sample["rows"], failure], [failure, sample["rows"]]):
            with patch.object(cli, "fetch_text", return_value=page), patch.object(
                    cli, "fetch_json", side_effect=replies * 2):
                code, result = run("--region", "Auckland")
                assert code == 0 and len(result["results"]) == 3 and result["meta"]["partial"]
                failed = "Auckland" if replies[0] is failure else "Auck’land"
                assert failed in result["meta"]["warning"] and "unverified" in result["meta"]["warning"].lower()
                assert run("--region", "Auckland", "--search", "absent")[0] == 6
    with patch.object(cli, "fetch_text", return_value=page), patch.object(
            cli, "fetch_json", side_effect=cli.nzfetch.FetchError("timeout")):
        assert run("--region", "Auckland")[0] == 5
    with patch.object(cli, "fetch_text", return_value=page), patch.object(
            cli, "fetch_json", side_effect=cli.nzfetch.RateLimited("429", retry_after="60")) as feed:
        code, result = run("--region", "Auckland")
        assert code == 4 and result["error"]["retry_after"] == "60" and feed.call_count == 1


if __name__ == "__main__":
    assert cli.plain("Hawke’s Bay 2026–27") == cli.plain("Hawke's Bay 2026-27")
    assert cli.plain("TÜRKİYE") == "turkiye" and not cli.plain(" ’ ")
    sample = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())
    regional_checks(sample)
    damaged_rows(sample)
    odd_fields(sample)
    paging(sample)
    first = sample["index"]
    second = first.replace(">Auckland<", ">Auck’land<").replace("North_Island", "South_Island").replace("auckland", "south")
    page = first.replace("</html>", "") + second
    regional_failure(sample, page)
    with patch.object(cli, "fetch_text", return_value=page), patch.object(
            cli, "fetch_json", side_effect=[[dict(sample["rows"][0], Datetime="unknown")], sample["rows"]]):
        code, result = run("--region", "Auckland", "--search", "Birkenhead")
        assert code == 0 and result["meta"]["listed"] == 4 and result["meta"]["skipped_count"] == 1
        assert "Skipped 1 listing. Auckland row 1 (The Alcott)" in result["meta"]["warning"]
        assert result["results"][0]["region"] == "Auck’land"
    with patch.object(cli, "fetch_text", return_value=page), patch.object(
            cli, "fetch_json", return_value=sample["rows"]):
        code, result = run("--region", "Auckland", "--search", "Bírkenhead")
        assert code == 0 and result["meta"]["listed"] == 6
        assert [row["region"] for row in result["results"]] == ["Auckland", "Auck’land"]
    with patch.object(cli, "fetch_text", return_value=first), patch.object(cli, "fetch_json", return_value=[]):
        code, result = run("--region", "Auckland")
        assert code == 0 and not result["results"]
        with redirect_stdout(io.StringIO()) as out:
            assert cli.main(["--region", "Auckland"]) == 0 and "No quizzes listed for Auckland" in out.getvalue()
    for replies in ([sample["rows"], []], [[], sample["rows"]]):
        with patch.object(cli, "fetch_text", return_value=page), patch.object(
                cli, "fetch_json", side_effect=replies * 2):
            code, result = run("--region", "Auckland")
            assert code == 0 and len(result["results"]) == 3 and result["meta"]["partial"]
            assert "No quizzes listed for" in result["meta"]["warning"]
            assert run("--region", "Auckland", "--search", "absent")[0] == 2
    url = cli.regions(first)[0]["url"]
    for final, code in ((url, 0), (url.replace("Auckland", "Northland"), 6), (url + "/", 6)):
        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=[
                (first.encode(), "", cli.INDEX), (json.dumps(sample["rows"]).encode(), "", final)]):
            assert run("--region", "Auckland")[0] == code
    report = audit_skill(Path(__file__).resolve().parents[1])
    fixtures()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
