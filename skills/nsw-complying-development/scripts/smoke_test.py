#!/usr/bin/env python3
"""Check NSW portal contracts and one small historical query."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli

DATES = ("--from", "2026-12-01", "--to", "2026-12-01")
QUERY = (*DATES, "--council", "Penrith City Council", "--size", "3")


def run(*args):
    with redirect_stdout(io.StringIO()) as output:
        code = cli.main([*args, "--json"])
    data = json.loads(output.getvalue())
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"] == cli.URL
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return code, data


def fixtures():
    sample = json.loads((Path(__file__).parents[1] / "tests/fixtures/source-sample.json").read_text())
    first, second, third = sample["Application"]
    first["Location"][0]["FullAddress"] = "excluded"
    with patch.object(cli, "fetch_json", return_value=sample) as fetch:
        for bad in ((), ("--cdc", "PAN-33"), (*DATES, "--cdc", "CDC-1"), (*DATES, "--page", "0"), (*DATES, "--council", " "),
                    ("--from", "2026-01-01", "--to", "2026-02-01"),
                    ("--from", "2017-01-01", "--to", "2017-01-02"),
                    ("--from", "2026-02-29", "--to", "2026-03-01")):
            assert run(*bad)[0] == 2
        fetch.assert_not_called()
        code, result = run(*QUERY)
        assert code == 0 and result["meta"]["next_page"] == 2
        assert result["meta"]["latest_data"] == third["DateLastUpdated"]
        assert result["results"][0]["cost_aud"] is None
        assert result["results"][0]["suburbs"] == ["EMU PLAINS"] and "excluded" not in str(result)
        assert result["results"][1]["new_dwellings"] is None
        assert result["results"][0]["building_classes"] is None
        assert result["results"][2]["building_classes"] == ["Class 1a"]
        assert result["results"][2]["new_dwellings"] == 0 and result["results"][2]["cost_aud"] == 11500
        headers = fetch.call_args.kwargs["headers"]
        assert json.loads(headers["filters"])["filters"]["CouncilName"] == ["Penrith City Council"]
        fetch.return_value = dict(sample, PageNumber=2, TotalCount=4, TotalPages=2, Application=[second])
        code, result = run(*QUERY, "--page", "2")
        assert code == 0 and result["meta"]["paging_finished"] and result["meta"]["partial"]
        assert fetch.call_args.kwargs["headers"]["PageNumber"] == "2"
        fetch.return_value = dict(sample, PageSize=1, TotalCount=1, TotalPages=1, Application=[third])
        assert run("--cdc", "cdc-396348")[0] == 0
        assert run("--cdc", "CDC-396121")[0] == 6
        fetch.return_value = dict(sample, TotalCount=0, TotalPages=0, Application=[])
        code, result = run(*QUERY)
        assert code == 0 and result["results"] == [] and result["meta"]["paging_finished"]
        fetch.return_value = dict(sample, TotalCount=0, TotalPages=0, Application=[first])
        assert run(*QUERY)[0] == 6
        for changes in (dict(PageNumber=2), dict(TotalPages=1), dict(Application=[first]),
                        dict(Application=[first, first, third])):
            fetch.return_value = dict(sample, **changes)
            assert run(*QUERY)[0] == 6
        for changes in (dict(Council={"CouncilName": "Another Council"}), dict(LodgementDate="2020-12-02T10:00:00")):
            fetch.return_value = dict(sample, Application=[dict(first, **changes), second, third])
            assert run(*QUERY)[0] == 6
        for error, expected in ((cli.nzfetch.Blocked("403"), 4), (cli.nzfetch.FetchError("timeout"), 5),
                                (cli.nzfetch.UnexpectedReply("bad JSON"), 6)):
            fetch.side_effect = error
            assert run(*QUERY)[0] == expected
        fetch.side_effect = cli.nzfetch.RateLimited("HTTP 429", retry_after="60")
        code, result = run(*QUERY)
        assert code == 4 and result["error"]["retry_after"] == "60"


def main():
    fixtures()
    print("[PASS] fixture portal records, filters, dates, pagination and errors")
    code, result = run("--from", "2025-11-03", "--to", "2025-11-03", "--size", "1")
    if code in (4, 5):
        print("[SKIP] live", result["error"]["message"])
        return
    assert code == 0, result.get("error")
    assert result["meta"]["total_count"] > 0 and len(result["results"]) == 1
    assert result["results"][0]["lodged"].startswith("2025-11-03T")
    print("[PASS] live NSW statewide lodgement page")


if __name__ == "__main__":
    main()
