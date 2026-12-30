#!/usr/bin/env python3
"""Offline command and source contracts."""
import json
import sys
from pathlib import Path

import smoke_test

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import audit_skill  # noqa: E402


def check_empty():
    import cli
    from contextlib import redirect_stdout
    import io
    from unittest.mock import patch
    fixtures = Path(__file__).resolve().parents[1] / "tests/fixtures"
    for filename, args in (("empty.json", ["--cdc", "CDC-999999999"]),
                           ("empty-dates.json", ["--from", "2019-01-01", "--to", "2019-01-01"])):
        body = (fixtures / filename).read_bytes()
        conflict = b'{"TotalCount":1,' + body[1:]
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(conflict, "application/json", cli.URL)):
            assert smoke_test.run(*args)[0] == 6
        for flags in (["--json"], []):
            with (patch.object(cli.nzfetch, "fetch_bytes", return_value=(body, "", cli.URL + "/")),
                  redirect_stdout(io.StringIO()) as out):
                assert cli.main(args + flags) == 0, out.getvalue()
            if flags:
                data = json.loads(out.getvalue())
                assert data["results"] == [] and data["meta"]["paging_finished"]
            assert "No applications listed" in out.getvalue()
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(body, "", cli.URL + "/other")):
            assert smoke_test.run(*args)[0] == 6
        empty = json.loads(body)
        for changes in (dict(Application=None), dict(error="maintenance"), dict(TotalCount=1, TotalPages=1)):
            with patch.object(cli, "fetch_json", return_value=dict(empty, **changes)):
                assert smoke_test.run(*args)[0] == 6


def check_variants():
    import cli
    for name in ("Canterbury Bankstown Council", "Cānterbury–Bankstown Council"):
        filters, _, _ = cli.arguments([*smoke_test.DATES, "--council", name], cli.date(2026, 12, 2))
        assert "canterbury-bankstown council" in [n.casefold() for n in filters["CouncilName"]]


def check_damaged():
    import cli
    from unittest.mock import patch
    sample = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())
    first, second, third = sample["Application"]
    with patch.object(cli, "fetch_json") as fetch:
        fetch.return_value = dict(sample, Application=[dict(first, CostOfDevelopment="AUD"), first, third])
        assert smoke_test.run(*smoke_test.QUERY)[0] == 6


def check_optional():
    import cli
    from unittest.mock import patch
    sample = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())
    first = dict(sample["Application"][0], SubmissionDate="unknown", CDCAcceptedDisplay={})
    page = dict(sample, PageSize=1, TotalCount=1, TotalPages=1, Application=[first])
    with patch.object(cli, "fetch_json", return_value=page):
        code, result = smoke_test.run("--cdc", "CDC-396117")
        assert not code and result["meta"]["partial"]
        row, = result["results"]
        assert row["application_status"] == "Under Assessment"
        assert row["submission_date"] is None and row["acceptance_label"] is None
        assert "SubmissionDate" in result["meta"]["warning"] and "CDCAcceptedDisplay" in result["meta"]["warning"]


def check_records():
    import cli
    import io
    from contextlib import redirect_stdout
    from unittest.mock import patch
    sample = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())
    first, second, third = sample["Application"]
    first["SubmissionDate"] = "2026-11-12"
    with patch.object(cli, "fetch_json", return_value=sample) as fetch:
        code, result = smoke_test.run(*smoke_test.DATES, "--council", "“Pēnrith–City Council”", "--size", "3")
        assert not code and result["meta"]["filters"]["CouncilName"] == ["penrith-city council", "penrith city council"]
        row = result["results"][0]
        assert row["submission_date"] == "2026-11-12" and row["acceptance_label"] == "CDC Accepted"
        assert row["application_status"] == "Under Assessment" and row["determination_date"] is None
        assert result["results"][1]["submission_date"] is None
        with redirect_stdout(io.StringIO()) as out:
            assert cli.main(list(smoke_test.QUERY)) == 0
        assert "Submitted 2026-11-12 | acceptance label CDC Accepted" in out.getvalue()
        fetch.return_value = dict(sample, maintenance=True)
        assert smoke_test.run(*smoke_test.QUERY)[0] == 6
        fetch.return_value = dict(sample, PageSize=1, TotalCount=1, TotalPages=1, Application=[first])
        assert smoke_test.run("--cdc", " cdc–396117 ")[0] == 0
        assert smoke_test.run(*smoke_test.DATES, "--council", " ’ ")[0] == 2
        for bad in ({}, dict(first, CostOfDevelopment="AUD"), dict(first, LodgementDate="2026-12-01"),
                    dict(first, DateLastUpdated="bad"), dict(first, BuildingCodeClass=[{}]),
                    dict(first, PlanningPortalApplicationNumber="bad")):
            fetch.return_value = dict(sample, Application=[bad, second, third], TotalCount=3, TotalPages=1)
            code, result = smoke_test.run(*smoke_test.QUERY)
            meta = result["meta"]
            assert not code and meta["partial"] and meta["skipped_count"] == 1 and meta["returned"] == 2
            assert meta["skipped"] == (["CDC-396117"] if bad.get("PlanningPortalApplicationNumber") == "CDC-396117" else ["row 1"])
            assert meta["skipped"][0] in meta["warning"] and meta["latest_data"] == third["DateLastUpdated"]
        fetch.return_value = dict(sample, Application=[{}, None, {}])
        assert smoke_test.run(*smoke_test.QUERY)[0] == 6


if __name__ == "__main__":
    check_variants()
    check_damaged()
    check_optional()
    check_records()
    check_empty()
    result = audit_skill(Path(__file__).resolve().parents[1])
    if result["ok"]:
        smoke_test.fixtures()
        result["checks"].append("application_fixtures")
    print(json.dumps(result))
    sys.exit(0 if result["ok"] else 1)
