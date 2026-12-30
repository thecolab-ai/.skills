#!/usr/bin/env python3
"""Offline search and public detail checks."""
import io
from contextlib import redirect_stdout
from datetime import datetime
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import run_contract_test

SKILL = Path(__file__).resolve().parents[1]
SEARCH, ENTRY = [json.loads((SKILL / f"tests/fixtures/{key}.json").read_text(encoding="utf-8"))
                 for key in ("search", "lookup")]
ROW = SEARCH["details"]["results"][0]
OTHER = {"id": 999998, "fullname": "Second Sample"}
MULTI = {"status": "ok", "details": {"results": [OTHER, ROW]}}


def replies(values, redirect=lambda url: url):
    items = iter(values)

    def fetch(url, **kwargs):
        value = next(items)
        if isinstance(value, Exception):
            raise value
        body = value if isinstance(value, bytes) else json.dumps(value).encode()
        return body, "application/json", redirect(url)

    return fetch


def read(first=SEARCH, second=ENTRY, args=("--name", "Sample"), redirect=lambda url: url):
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=replies([first, second], redirect)) as fetch, \
            patch.object(cli.nztime, "now", return_value=datetime(2026, 12, 23)):
        result = cli.run([*args, "--json"])
        if fetch.call_count > 1:
            assert fetch.call_args.args[0].endswith("/lookup?id=999999")
        return result


def detail(**changes):
    return dict(ENTRY, details=dict(ENTRY["details"], **changes))


def fixtures():
    out = read(second=detail(hpi="omit", workaddress="omit"))
    item, = out["results"]
    assert item["registration_date"] == "2018-09-23" and item["number"] == "999999"
    assert item["conditions"] == "N/A" and "omit" not in str(out)
    assert read(second=detail(conditions=" "))["results"][0]["conditions"] is None
    many = read(MULTI, AssertionError("Unexpected lookup"))
    assert not many["meta"]["details_included"] and many["meta"]["returned"] == 2
    assert many["meta"]["total"] is None and many["meta"]["paging_complete"] is None
    assert read(MULTI, args=["--number", "999999"])["results"] == [item]


def variations():
    empty = dict(SEARCH, details={"results": []})
    for query, spelling in [("Sāmple", "Sample"), ("“Sample”", "Sample"), ("Some Name", "Some Name"), ("O’Sample", "O'Sample"),
                            ("OSample", "O'Sample"), ("Some–Name", "Some-Name")]:
        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=replies([empty, MULTI])) as fetch:
            data = cli.run(["--name", query])
            assert data["meta"]["matched_spelling"] == spelling and data["results"]
            assert fetch.call_args.args[0].endswith(cli.urlencode({"query": spelling}))
            assert spelling in data["meta"]["notice"]
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=replies([empty, empty, MULTI])):
        assert cli.run(["--name", "Some–Name"])["meta"]["matched_spelling"] == "some name"
    record, = read(second=detail(fullname="Exāmple–Sample", region="Test Region",
                                 quals="Sample qualification"))["results"]
    assert record["region"] == "Test Region" and record["qualifications"] == "Sample qualification"
    assert read(second=detail(reg_num="999998"))["error"]["code"] == 6
    assert read(redirect=lambda u: u.replace("https:", "http:"))["error"]["code"] == 6
    for bad in ([dict(OTHER, fullname="")], [None], [OTHER, OTHER]):
        partial = dict(SEARCH, details={"results": [ROW, *bad]})
        result = read(partial, AssertionError("Ambiguous name should not trigger lookup"))
        meta = result["meta"]
        assert meta["returned"] == 1 and not meta["details_included"] and meta["partial"]
        assert meta["skipped_count"] == len(bad) and "row 2" in meta["skipped"][0]
        if bad[0]:
            assert "#999998" in meta["skipped"][0]
        assert read(partial, args=["--number", "999999"])["meta"]["details_included"]


def hostile():
    for args in ([], ["--number", "x"], ["--number", "999997"], ["--name", "X"], ["--name", "123"]):
        assert read(args=args)["error"]["code"] == 2
    blank = json.loads((SKILL / "tests/fixtures/empty.json").read_text())
    redirected = read(blank, redirect=lambda url: url.replace("search?", "search/?") + "&utm_source=test")
    assert "error" not in redirected and redirected["results"] == []
    assert read(redirect=lambda u: u.replace(cli.HOST, "other.invalid"))["error"]["code"] == 6
    assert read(redirect=lambda u: u.replace("search?", "search/?"))["results"] == read()["results"]
    for bad in (b"", b"<html>Maintenance</html>", dict(blank, details={"results": [], "next": 2})):
        assert read(bad)["error"]["code"] == 6
    for change in (lambda url: url.split("?")[0], lambda url: url.replace("Sample", "X"),
                   lambda url: url.replace("/search?", "/?"), lambda url: url + "&query=X",
                   lambda url: url + "&page=2"):
        assert read(blank, redirect=change)["error"]["code"] == 6
    assert read(redirect=lambda url: url.split("?id=")[0])["error"]["code"] == 6
    for flags in (["--json"], []):
        args = ["--name", "Zzqxxyy"] + flags
        with (patch.object(cli.nzfetch, "fetch_bytes", side_effect=replies([blank])),
              redirect_stdout(io.StringIO()) as out):
            assert cli.main(args) == 0, out.getvalue()
        assert "No entries listed" in out.getvalue(), out.getvalue()
        if flags:
            data = json.loads(out.getvalue())
            assert data["results"] == []
            assert data["meta"]["source_url"] and data["meta"]["retrieved_at"]
    assert "Multiple entries" not in out.getvalue()
    for bad in ({}, dict(SEARCH, status="failed"), dict(SEARCH, details={"results": [ROW, ROW]}),
                dict(SEARCH, details={"results": [ROW], "next": 2}), dict(SEARCH, details={"results": [{}]})):
        assert read(bad)["error"]["code"] == 6
    for bad in (detail(id=123456), detail(fullname="Changed"), detail(regdate="20/02/2027"),
                detail(regdate="31/02/2018"), detail(status=""), detail(scopeofpractice=None), {}):
        out = read(second=bad)
        assert not out["results"] and out["error"]["code"] == 6
    for exc, code in ((cli.nzfetch.Blocked("blocked"), 4), (cli.nzfetch.FetchError("timeout"), 5),
                      (cli.nzfetch.RateLimited("429", retry_after="45"), 4)):
        failure = read(second=exc)
        assert failure["error"]["code"] == code
        if isinstance(exc, cli.nzfetch.RateLimited):
            assert failure["error"]["retry_after"] == "45"


def check_optional():
    for field, key in [("quals", "qualifications"), ("region", "region")]:
        data = read(second=detail(**{field: ["unexpected"]}))
        assert data["results"] and data["results"][0]["listed_status"] == ENTRY["details"]["status"]
        assert data["results"][0][key] is None
        assert data["meta"]["partial"] and key in str(data["meta"]["skipped"])
        assert data["meta"]["skipped_count"] == 0


if __name__ == "__main__":
    check_optional()
    fixtures()
    variations()
    hostile()
    raise SystemExit(run_contract_test(SKILL))
