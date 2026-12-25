#!/usr/bin/env python3
"""Contract and failure cases with no live requests."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import SAMPLE, GROUPS, NOW, check_fixture, view
from contract_test import audit_skill


class Clock(datetime):
    @classmethod
    def now(cls, tz=None):
        return NOW.astimezone(tz)


JOBS = SAMPLE["jobs"]
DIRECTORY = SAMPLE["directory"]
SUBURB = ["--suburb", "Majura"]
COMPANY = ["--company", "Example"]


def check(args=SUBURB, code=0, data=JOBS, groups=GROUPS, metadata=None):
    ds = cli.PEOPLE if "--company" in args or "--number" in args else cli.JOBS
    replies = [metadata or view(ds)] + ([groups] if ds == cli.JOBS else []) + [data]
    with patch.object(cli, "datetime", Clock), patch.object(cli.time, "sleep"), patch.object(
            cli.nzfetch, "fetch_json", side_effect=replies), redirect_stdout(io.StringIO()) as out:
        actual = cli.main([*args, "--json"])
    result = json.loads(out.getvalue())
    assert code == actual, result
    meta = result["meta"]
    assert meta["source_url"] and meta["publisher"] and meta["retrieved_at"].endswith("Z")
    if code:
        assert result["error"]["code"] == code and not result["results"]
    else:
        assert meta["paging_complete"] and meta["returned"] == len(result["results"])
        assert meta["latest_data"] == "2026-12-21T19:31:53Z"
    return result


def main():
    from datetime import timedelta
    with patch(__name__ + ".NOW", NOW + timedelta(days=50)):
        assert "days old" in check()["meta"]["notice"]
    from cli import plain
    assert plain("Hawke’s Bay 2026–27") == plain("Hawkes Bay 2026-27")
    assert plain("Türkiye") == plain("Turkiye") and not plain(" ’ ")
    check_fixture()
    result = check([*SUBURB, "--address", " SAMPLE  road "])
    assert result["meta"]["rows_without_suburb"] == 1 and result["meta"]["suburb_rows"] == 2
    assert result["results"][0]["prepared_before_inspection"] and len(result["results"]) == 1
    assert check(["--number", "000"], data=DIRECTORY)["meta"]["returned"] == 2
    assert check(["--company", "inspectors"], data=DIRECTORY)["meta"]["returned"] == 1
    assert cli.suburb_query([{"suburb": "O'Connor", "n": "2"}], "o'connor", 2,
                            {"suburb": 2})[0] == "suburb in ('O''Connor')"
    for args in ([], ["--suburb", "NoSuch"], [*SUBURB, "--address", "Unknown"], ["--number", "1a"],
                 [*COMPANY, "--address", "Road"], ["--company", " "]):
        check(args, 2)
    check(["--number", "99"], 2, DIRECTORY)
    for groups in ([], GROUPS[:-1], GROUPS * 2, GROUPS * 400):
        check(code=6, groups=groups)
    for data in ([], JOBS[:-1], JOBS * 2, JOBS[:1] * 2, {"next": 1}):
        check(code=6, data=data)
    for changes in ({"suburb": "Other"}, {"address": ""}, {"inspection_type": None},
                    {":updated_at": "2027-01-01T10:00:00Z"}, {"date_prepared": "2026-02-29T00:00:00.000"}):
        check(code=6, data=[{**JOBS[0], **changes}, JOBS[1]])
    check(COMPANY, 6, [{**DIRECTORY[0], "last_name": None}, DIRECTORY[1]])
    for changes in ({"rowsUpdatedAt": 1}, {"columns": []}, {"id": "test"}):
        check(code=6, metadata={**view(cli.JOBS), **changes})
    check(code=4, metadata=cli.nzfetch.Blocked("403"))
    check(code=5, groups=cli.nzfetch.FetchError("timeout"))
    assert check(code=4, data=cli.nzfetch.RateLimited("429", retry_after="20"))["error"]["retry_after"] == "20"
    report = audit_skill(Path(__file__).resolve().parents[1])
    print(json.dumps(report))
    return 0 if report["ok"] else 1


import io
import json
from contextlib import redirect_stdout
from unittest.mock import patch

import cli
from smoke_test import SAMPLE, view

def check_empty_source():
    for dataset, key, args in (
        (cli.JOBS, "jobs", ["--suburb", "Majura"]),
        (cli.PEOPLE, "directory", ["--company", "Example"]),
    ):
        metadata = view(dataset)
        for column in metadata["columns"]:
            column["cachedContents"].update(non_null="0", null="0")
        with patch.object(cli, "fetch", side_effect=[metadata, SAMPLE[key][:0]]), patch.object(cli.time, "sleep"), redirect_stdout(io.StringIO()) as out:
            assert cli.main([*args, "--json"]) == 0
        data = json.loads(out.getvalue())
        assert data["results"] == [] and data["meta"]["latest_data"]
        assert "No entries listed" in data["meta"]["notice"]

if __name__ == "__main__":
    check_empty_source()
    raise SystemExit(main())
