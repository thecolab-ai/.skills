#!/usr/bin/env python3
"""Check Logan City bin days and one live page."""
import io
import json
from contextlib import redirect_stdout
from datetime import datetime
from pathlib import Path
from urllib.parse import parse_qs, urlsplit
from unittest.mock import patch

import cli


def run(*args):
    with redirect_stdout(io.StringIO()) as output:
        code = cli.main([*args, "--json"])
    data = json.loads(output.getvalue())
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"].startswith(cli.URL)
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return code, data


def fixtures():
    sample = json.loads((Path(__file__).parents[1] / "tests/fixtures/source-sample.json").read_text())
    meta = {"editingInfo": {"dataLastEditDate": 1798008932981}}
    count = {"count": 44}
    query = ("--suburb", "Logan Central", "--street", "Albert Street")
    with patch.object(cli, "datetime", wraps=datetime) as clock, patch.object(cli.nzfetch, "fetch_json") as fetch:
        clock.now.return_value = datetime.fromisoformat("2026-12-23T09:00:00+00:00")
        for args in ((), ("--suburb", " "), ("--suburb", "A", "--number", "1"), (*query, "--number", "4-8"),
                     (*query, "--number", "1;"), (*query, "--page", "2")):
            assert run(*args)[0] == 2
        fetch.assert_not_called()
        fetch.side_effect = [meta, count, sample]
        code, result = run(*query)
        assert code == 0 and result["meta"]["total_schedules"] == 2 and result["meta"]["total_records"] == 44
        first, second = result["results"]
        assert first["green_waste_week"] is None and first["matching_records"] == 38
        assert second["collection_day"] == "WED" and second["green_waste_week"] == "Week 2"
        fetch.side_effect = [meta, {"count": 0}]
        assert run("--suburb", "Unknown")[0] == 2
        fetch.side_effect = [meta, count, sample]
        assert run(*query, "--number", "99a")[0] == 0
        filters = [parse_qs(urlsplit(c.args[0]).query)["where"][0] for c in fetch.call_args_list[-2:]]
        assert filters[0] == filters[1] and "Start_House_Number='99A'" in filters[0]
        a, b = sample["features"]
        for bad in (dict(sample, exceededTransferLimit=True), dict(sample, features=[a]), dict(sample, features=[]),
                    dict(sample, features=[a, a]), dict(sample, features=[a, {}]), {"error": {}},
                    dict(sample, features=[a, {"attributes": dict(b["attributes"], Recycling_Week="Week 3")}])):
            fetch.side_effect = [meta, count, bad]
            assert run(*query)[0] == 6
        clock.now.return_value = datetime.fromisoformat("2027-06-01T00:00:00+00:00")
        fetch.side_effect = [meta]
        assert run(*query)[0] == 6
        for error, expected in ((cli.nzfetch.Blocked("403"), 4), (cli.nzfetch.FetchError("timeout"), 5),
                                (cli.nzfetch.UnexpectedReply("bad JSON"), 6)):
            fetch.side_effect = error
            assert run(*query)[0] == expected
        fetch.side_effect = cli.nzfetch.RateLimited("HTTP 429", retry_after="60")
        code, result = run(*query)
        assert code == 4 and result["error"]["retry_after"] == "60"


def main():
    fixtures()
    print("[PASS] fixture schedule groups, exact address filters, dates and transfer limits")
    code, result = run("--suburb", "Logan Central")
    if code in (4, 5):
        print("[SKIP] live", result["error"]["message"])
        return
    assert code == 0 and result["meta"]["total_records"] > 0
    print("[PASS] live Logan Central schedules")


if __name__ == "__main__":
    main()
