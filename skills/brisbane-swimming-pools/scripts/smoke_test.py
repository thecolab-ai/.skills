#!/usr/bin/env python3
"""Check pool search and one live page."""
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
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"].startswith(cli.URL)
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return code, data


def fixtures():
    sample = json.loads((Path(__file__).parents[1] / "tests/fixtures/source-sample.json").read_text())
    first, second = sample["results"]
    meta = {"metas": {"default": {"records_count": 2}, "custom": {
        "last-updated-custom": "2026-11-26", "update-due-custom": "2027-09-24"}}}
    query = ("--search", "chermside", "--facility", "Water   Play")
    with patch.object(cli, "datetime", wraps=datetime) as clock, patch.object(cli, "fetch") as fetch:
        clock.now.return_value = datetime.fromisoformat("2026-12-23T09:00:00+10:00")
        for args in (("--search", " "), ("--facility", " "), ("--bbox", "2,3,1,1"), ("--page", "2")):
            assert run(*args)[0] == 2
        fetch.assert_not_called()
        fetch.side_effect = [meta, sample]
        code, result = run(*query)
        assert code == 0 and result["meta"]["total_count"] == 1
        hours = result["results"][0]["opening_hours"]
        assert "Christmas Day and Good Friday" in hours and "Waterpark open in Summer only" in hours
        modified = dict(sample, results=[dict(first, disability_access="No"), second])
        fetch.side_effect = [meta, modified]
        code, result = run(*query, "--disability-parking", "--format", "geojson")
        assert code == 0 and result["features"][0]["geometry"]["coordinates"] == [153.036226, -27.385804]
        for args in (("--search", "unknown"), (*query, "--accessible"), ("--facility", "unknown")):
            fetch.side_effect = [meta, modified]
            assert run(*args)[0] == 2
        missing = dict(first, disability_access="unknown", phone_no=None, facilities=" ", opening_hours=None)
        fetch.side_effect = [meta, dict(sample, results=[missing, second])]
        code, result = run()
        assert code == 0 and result["meta"]["partial"] and len(result["results"]) == 2
        assert first["name"] in result["meta"]["warning"]
        assert all(result["results"][0][k] is None for k in ("phone_no", "facilities", "opening_hours", "disability_access"))
        for flag in ("--accessible", "--facility"):
            fetch.side_effect = [meta, dict(sample, results=[missing, second])]
            args = ["--search", "Chermside", flag] + (["water"] if flag == "--facility" else [])
            code, result = run(*args)
            assert code == 2 and "unknown" in result["error"]["message"]
        fetch.side_effect = [meta, dict(sample, results=[first, {}])]
        code, result = run(*query, "--format", "geojson")
        assert code == 0 and result["meta"]["skipped_count"] == 1 and len(result["features"]) == 1
        for bad in (dict(sample, results=[]), dict(sample, results=[first]), dict(sample, results=[{}, {}])):
            fetch.side_effect = [meta, bad]
            assert run(*query)[0] == 6
        clock.now.return_value = datetime.fromisoformat("2027-09-25T00:00:00+10:00")
        fetch.side_effect = [meta, sample]
        code, result = run()
        assert code == 0 and len(result["results"]) == 2
        assert "overdue" in result["meta"]["warning"] and "2027-09-24" in result["meta"]["warning"]
        clock.now.return_value = datetime.fromisoformat("2026-11-25T23:59:00+10:00")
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
    print("[PASS] fixture facilities, access, holiday notes, map point and incomplete response")
    code, result = run("--search", "Chermside")
    if code in (4, 5):
        print("[SKIP] live", result["error"]["message"])
        return
    assert code == 0 and "Chermside" in result["results"][0]["address"]
    print("[PASS] live pool inventory and address")


if __name__ == "__main__":
    main()
