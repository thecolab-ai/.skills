#!/usr/bin/env python3
"""Check open record fields, page counts and a live catalogue phrase."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli


def run(*args):
    with redirect_stdout(io.StringIO()) as buf:
        code = cli.main([*args, "--json"])
    data = json.loads(buf.getvalue())
    assert data["meta"]["source_url"].startswith(cli.API) and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return code, data


def fixtures():
    sample = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())
    header = dict(status=0, params=dict(q=cli.query("railway")))
    page = dict(numFound=11, start=10, docs=[sample])
    args = ("railway", "--page", "2")
    with patch.object(cli.nzfetch, "fetch_json") as fetch:
        for bad in (("",), ("*",), ('" OR *:*',), ("town", "--page", "0")):
            assert run(*bad)[0] == 2
        fetch.assert_not_called()
        fetch.return_value = dict(responseHeader=header, response=page)
        code, data = run(*args)
        assert not code and data["meta"]["total"] == 11 and "start=10" in data["meta"]["source_url"]
        assert not data["meta"]["paging_complete"] and not data["meta"]["has_more"]
        assert data["results"][0]["date_ranges"] is None
        dated = dict(sample, date_range=["[1910 TO 1912]"])
        del dated["date_range.not_described"]
        assert cli.record(dated)["date_ranges"] == ["[1910 TO 1912]"]
        for change in (dict(numFound=12), dict(start=0), dict(numFoundExact=False),
                       dict(numFound=12, docs=[sample] * 2), dict(docs=[dict(sample, title=None)]),
                       dict(docs=[dict(sample, access_restriction="Yes")]), dict(docs=[{}])):
            fetch.return_value = dict(responseHeader=header, response={**page, **change})
            assert run(*args)[0] == 6
        fetch.return_value = dict(responseHeader=dict(header, partialResults=True), response=page)
        assert run(*args)[0] == 6
        fetch.return_value = dict(responseHeader=header, response=dict(numFound=0, docs=[], start=0))
        code, empty = run("railway")
        assert code == 0 and empty["results"] == [] and empty["meta"]["total"] == 0
        fetch.return_value["error"] = {"msg": "Service unavailable"}
        assert run("railway")[0] == 6
        fetch.return_value = dict(responseHeader=header, response=dict(numFound=0, docs=[], start=10))
        assert run(*args)[0] == 0 and run(*args)[1]["results"] == []
        fetch.return_value = dict(responseHeader=header, response=dict(numFound=9, docs=[], start=10))
        assert run(*args)[0] == 2
        fetch.side_effect = cli.nzfetch.RateLimited("HTTP 429", retry_after="60")
        code, data = run(*args)
        assert code == 4 and data["error"]["retry_after"] == "60"
        fetch.side_effect = cli.nzfetch.Blocked("HTTP 403")
        assert run(*args)[0] == 4
        fetch.side_effect = cli.nzfetch.FetchError("timeout")
        assert run(*args)[0] == 5


def main():
    fixtures()
    print("[PASS] fixture archive dates, paging, access and network failures")
    code, data = run("Great Ocean Road")
    if code:
        skip = code in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", data["error"]["message"])
        return 0 if skip else 1
    assert data["results"] and data["meta"]["total"] >= len(data["results"])
    print("[PASS] live Great Ocean Road", data["meta"]["total"], "matches")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
