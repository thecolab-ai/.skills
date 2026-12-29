#!/usr/bin/env python3
"""Offline NSW consultation and CLI checks."""
import io
import json
from contextlib import redirect_stdout
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

import cli
import smoke_test
from contract_test import audit_skill


class Clock(datetime):
    @classmethod
    def now(cls, tz=None):
        return cls(2026, 12, 23, tzinfo=timezone.utc)


def invoke(argv, body="", failure=None, expected=0):
    out = io.StringIO()
    with patch.object(cli, "datetime", Clock), redirect_stdout(out), patch.object(
            cli, "fetch_index", return_value=body, side_effect=failure):
        code = cli.main(["find", *argv, "--json"])
    data = json.loads(out.getvalue())
    assert code == expected, data
    assert data["meta"]["source_url"] == cli.URL and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return data


def check_index():
    smoke_test.check_fixture()
    sample = smoke_test.SAMPLE.read_text(encoding="utf-8")
    page = json.loads(sample)
    sample_title = json.loads(sample.replace("Great Western Highway", "Cameron’s Corner – road"))
    assert invoke(["Cameron's Corner - road"], sample_title)["meta"]["returned"] == 1
    with patch.object(cli, "datetime", Clock), patch.object(
            cli.nzfetch, "fetch_bytes") as fetch:
        for status, expected in ((429, 4), (403, 4), (503, 5)):
            error = {"status": status, "error": {"reason": "unavailable"}}
            fetch.return_value = (json.dumps(error).encode(), "", cli.ENDPOINT)
            assert cli.run(["find"])["error"]["code"] == expected
        live = json.loads(sample)
        live["aggregations"] = {"consultation_scope": {"doc_count": 3}}
        fetch.return_value = (json.dumps(live).encode(), "", cli.ENDPOINT)
        assert cli.run(["find"])["meta"]["returned"] == 3
        fetch.return_value = (sample.encode(), "", cli.ENDPOINT)
        assert cli.run(["find"])["error"]["code"] == 6
        live["aggregations"]["consultation_scope"]["doc_count"] = 2
        fetch.return_value = (json.dumps(live).encode(), "", cli.ENDPOINT)
        assert cli.run(["find"])["error"]["code"] == 6
        assert fetch.call_args.args == (cli.ENDPOINT,)
        assert json.loads(fetch.call_args.kwargs["data"]) == cli.QUERY
    assert invoke(["--region", "Sydney"], page)["meta"]["returned"] == 3
    data = invoke(["--region", "Western Sydney", "--topic", "Transport"], page)
    assert data["meta"]["total"] == 3 and data["meta"]["returned"] == 1
    assert data["results"][0]["title"] == "Great Western Highway"
    assert invoke(["--region", "wēstern–SYDNEY", "--topic", "transport"], page)["results"] == data["results"]
    assert invoke(["--agency", "reconstruction", "--region", "Illawarra–Shoalhaven"], page)["results"] == data["results"]
    invoke(["--agency", " ’ "], expected=2)
    duplicate = json.loads(sample.replace("great-western-highway", "woollahra-station-activation"))
    partial = invoke([], duplicate)
    assert partial["meta"]["skipped"] == 1 and len(partial["results"]) == 2
    assert "Great Western Highway" in partial["warnings"][0]
    assert len(invoke(["STATION"], page)["results"]) == 1
    miss = invoke(["ImpossibleProjectXYZ"], page)
    assert miss["results"] == [] and miss["meta"]["returned"] == 0
    assert miss["meta"]["total"] == 3 and miss["meta"]["paging_complete"]
    assert "No matches" in miss["meta"]["note"] and "unknown" in miss["meta"]["note"]
    assert "No matches" not in data["meta"]["note"]
    invoke([], dict(page, next="page2"), expected=6)
    invoke([], dict(page, hits=dict(page["hits"], next="page2")), expected=6)
    for argv in (["--topic", "Law"], ["--region", "NSW"], [" "], ["--page", "2"]):
        invoke(argv, expected=2)
    damaged = json.loads(sample)
    damaged["hits"]["hits"][0]["_source"]["agency_name"] = []
    invoke(["--agency", "missing"], damaged, expected=6)
    partial = invoke([], damaged)
    assert partial["warnings"] and sum(not row["agencies"] for row in partial["results"]) == 1
    for old, new in (("1798117140", "1796320000"), ("1796248800", "1896248800"), ("Sydney", "Unknown")):
        partial = invoke([], json.loads(sample.replace(old, new, 1)))
        assert partial["meta"]["skipped"] == 1 and len(partial["results"]) == 2
    for old, new in (('"eq"', '"gte"'), ('"value": 3', '"value": 4'), ('"failed": 0', '"failed": 1'),
                     ('"timed_out": false', '"timed_out": true'),
                     ("/have-your-say/", "https://example.org/")):
        assert old in sample
        invoke(["--topic", "Planning"], json.loads(sample.replace(old, new)), expected=6)
    invoke([], failure=cli.nzfetch.Blocked("403"), expected=4)
    invoke([], failure=cli.nzfetch.FetchError("unavailable"), expected=5)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="45")
    assert invoke([], failure=limited, expected=4)["error"]["retry_after"] == "45"


def check_empty_listing():
    raw = (Path(__file__).parents[1] / "tests/fixtures/empty.json").read_bytes()
    empty = json.loads(raw)
    url = cli.ENDPOINT
    args = ["find"]
    for flags in (["--json"], []):
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(raw, "", url)), redirect_stdout(io.StringIO()) as out:
            assert cli.main(args + flags) == 0, out.getvalue()
        if flags:
            data = json.loads(out.getvalue())
            assert data["results"] == [] and "error" not in data
            assert data["meta"]["source_url"] and data["meta"]["retrieved_at"]
        assert "listed" in out.getvalue().lower()

    for reply in ({k: v for k, v in empty.items() if k != "aggregations"},
                  dict(empty, timed_out=True), dict(empty, terminated_early=True),
                  dict(empty, _shards=dict(empty["_shards"], failed=1)),
                  dict(empty, _shards=dict(empty["_shards"], failed=False)),
                  dict(empty, _shards=dict(empty["_shards"], skipped=6)),
                  dict(empty, _shards=dict(empty["_shards"], skipped=-1)),
                  dict(empty, hits=dict(empty["hits"], max_score=1)), dict(empty, next="page2"),
                  dict(empty, message="maintenance"), {"message": "maintenance"}):
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(json.dumps(reply).encode(), "", url)):
            assert cli.run(args)["error"]["code"] == 6
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(raw, "", cli.URL)):
        assert cli.run(args)["error"]["code"] == 6
    canonical = url + "/"
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=[
            (b"", "", canonical), (raw, "", canonical)]) as fetch:
        result = cli.run(args)
        assert "error" not in result and result["results"] == [] and fetch.call_count == 2
        first, second = fetch.call_args_list
        assert second.args == (canonical,) and first.kwargs["data"] == second.kwargs["data"]
    for bad in ((raw, "", url), (b"{}", "", canonical)):
        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=[(raw, "", canonical), bad]):
            assert cli.run(args)["error"]["code"] == 6
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(raw, "", url + "/unrelated")):
        assert cli.run(args)["error"]["code"] == 6


if __name__ == "__main__":
    check_empty_listing()
    assert cli.plain("Hawke’s Bāy 2026–27") == cli.plain("Hawkes Bay 2026-27") == "hawkes bay 2026 27"
    assert not cli.plain(" ’ ")
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        check_index()
        report["checks"].append("statewide and regional filters, incomplete data, dates and outages")
    print(json.dumps(report, indent=2))
    raise SystemExit(0 if report["ok"] else 1)
