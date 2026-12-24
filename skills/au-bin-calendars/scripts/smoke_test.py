#!/usr/bin/env python3
"""Calendar contract checks and one public library address."""
import io
import json
from contextlib import redirect_stdout
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli


def run(*args):
    with redirect_stdout(io.StringIO()) as output:
        code = cli.main([*args, "--json"])
    data = json.loads(output.getvalue())
    assert data["meta"]["retrieved_at"].endswith("Z") and "Example Street" not in output.getvalue()
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return code, data


def fixtures():
    sample = json.loads((Path(__file__).parents[1] / "tests/fixtures/source-sample.json").read_text())
    match = dict(id=1, address="1 Example Street Sample")
    similar = dict(id=2, address="11 Example Street Sample")
    query = ("--council", "south-burnett", "--address", "1 EXAMPLE STREET, SAMPLE")
    with patch.object(cli, "datetime", wraps=datetime) as clock, patch.object(cli.nzfetch, "fetch_json") as fetch:
        clock.now.return_value = datetime.fromisoformat("2026-12-23T12:00:00+10:00")
        for args in ((), (*query, "--month", "2024-01"), (*query, "--month", "2026-13"),
                     (*query, "--page", "2"), (*query[:3], "Street"), ("--council", "other")):
            assert run(*args)[0] == 2
        for council, slug in [("qprc", "qprc"), ("south-burnett", "sbrc"),
                              ("redland", "redland"), ("ku-ring-gai", "ku-ring-gai")]:
            for args in (("--address", "bad"), (*query[2:], "--month", "2025-12")):
                code, error = run("--council", council, *args)
                assert code == 2 and error["meta"]["source_url"].endswith("/" + slug + "/calendar"), council
        assert run("--council", "other")[1]["meta"]["source_url"] == cli.PROVIDER
        fetch.assert_not_called()
        for bad in ([], [similar], [match, match]):
            fetch.side_effect = [bad]
            assert run(*query)[0] == 2
        fetch.side_effect = [[similar, match], sample]
        code, data = run(*query)
        assert not code and "/properties/1.json?" in fetch.call_args.args[0]
        assert data["meta"]["month"] == "2026-12" and data["meta"]["paging_complete"]
        weekly, dated = data["results"]
        assert weekly["weekday"] == "Thursday" and dated["dates"] == ["2026-12-10", "2026-12-24"]
        events = sample["events"]
        for bad in ({}, dict(sample, property=dict(sample["property"], address=similar["address"])),
                    dict(sample, events=events[:-1]), dict(sample, events=events[:5] + events[6:]),
                    dict(sample, events=events + events[-1:]), dict(sample, events=events[1:]),
                    dict(sample, events=[dict(events[0], daysOfWeek=[1])] + events[1:]),
                    dict(sample, events=events + [dict(event_type="changed")])):
            fetch.side_effect = [[match], bad]
            assert run(*query)[0] == 6
        fetch.side_effect = [[match], sample]
        assert run(*query, "--month", "2027-01")[0] == 6
        for error, expected in ((cli.nzfetch.Blocked("403"), 4), (cli.nzfetch.FetchError("timeout"), 5),
                                (cli.nzfetch.RateLimited("HTTP 429", retry_after="60"), 4)):
            fetch.side_effect = error
            assert run(*query)[0] == expected


def main():
    fixtures()
    print("[PASS] fixture calendar series, ambiguous matches and error handling")
    code, data = run("--council", "ku-ring-gai", "--address", "5 Ray Street Turramurra")
    if code in (4, 5):
        print("[SKIP] live", data["error"]["message"])
        return
    assert code == 0 and {r["bin"] for r in data["results"]} == {"waste", "organic", "recycle", "paper"}
    print("[PASS] live Turramurra calendar")


if __name__ == "__main__":
    main()
