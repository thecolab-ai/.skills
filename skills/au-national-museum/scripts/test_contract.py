#!/usr/bin/env python3
"""Offline object parser and paging checks."""
from contextlib import redirect_stdout
from copy import deepcopy
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import SAMPLE, check_fixture
from contract_test import audit_skill


def invoke(*args, expected=0, feed=SAMPLE, failure=None, final=None):
    def reply(url, **kwargs):
        if failure:
            raise failure
        return json.dumps(feed).encode(), "application/json", final or url

    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=reply), redirect_stdout(io.StringIO()) as out:
        code = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert code == expected, data
    assert data["meta"]["source_url"] and data["meta"]["retrieved_at"].endswith("Z")
    if expected:
        assert data["error"]["code"] == expected and not data["results"]
    return data


def main():
    audit = audit_skill(Path(__file__).resolve().parents[1])
    assert audit["ok"], audit
    check_fixture()
    query = ["--query", "bicycle", "--limit", "1", "--media"]
    last = invoke(*query, "--offset", "19", feed={**SAMPLE, "links": {}})
    assert last["meta"]["next_offset"] is None and not last["meta"]["paging_complete"]
    invoke(*query, expected=6, feed={**SAMPLE, "links": {}})
    invoke(*query, "--offset", "1", expected=6)
    invoke(*query, expected=6, feed={**SAMPLE, "data": []})
    invoke(*query, "--offset", "1", expected=2, feed={"meta": {"results": 0}, "data": []})
    invoke("--id", "123", expected=6, feed={"data": SAMPLE["data"]})
    for args in [("--query", " "), ("--id", "no"), (*query, "--limit", "0")]:
        invoke(*args, expected=2)
    for key in ["identifier", "hasVersion", "_meta"]:
        broken = deepcopy(SAMPLE)
        del broken["data"][0][key]
        invoke(*query, expected=6, feed=broken)
    # NMA 71164 publishes dimensions without any stated unit.
    item = deepcopy(SAMPLE["data"][0])
    for dates in (None, "bad", [None, {"title": "1931"}]):
        feed = {"data": [dict(item, temporal=dates)]}
        record = invoke("--id", "107894", feed=feed)
        assert record["results"][0]["accession"] == item["identifier"]
        assert record["results"][0]["dates"] == ([{"title": "1931"}] if isinstance(dates, list) else [])
        if dates is not None:
            assert record["meta"]["partial"] and "107894" in record["meta"]["notice"]
            assert record["meta"]["skipped_count"] == 0
    item["id"] = "71164"
    item["_meta"]["hasFormat"] = "https://collectionsearch.nma.gov.au/s/hw/EMU.EMUIRN/71164"
    item["extent"] = {"type": "Measurement", "length": 360, "width": 290, "depth": 6}
    solo = invoke("--id", "71164", feed={"data": [item]})
    assert solo["results"][0]["extent"] == {**item["extent"], "unitText": None}
    mixed = invoke("--query", "Tasmania", feed={"data": [item, *SAMPLE["data"]], "meta": {"results": 2}})
    assert [r["extent"]["unitText"] for r in mixed["results"]] == [None, "mm"]
    assert mixed["meta"]["paging_complete"]
    for field in ("identifier", "title"):
        unreadable = deepcopy(item)
        del unreadable[field]
        page = {"meta": {"results": 6}, "links": {"next": "object?text=test&limit=2&offset=4"},
                "data": [unreadable, *SAMPLE["data"]]}
        result = invoke("--query", "test", "--offset", "2", "--limit", "2", feed=page)
        meta = result["meta"]
        assert meta["returned"] == 1 and meta["partial"] and meta["skipped_count"] == 1
        assert meta["skipped_ids"] == ["71164"] and meta["next_offset"] == 4
        assert not meta["paging_complete"] and result["results"][0]["id"] == "107894"
        invoke("--id", "71164", feed={"data": [unreadable]}, expected=6)
    page["data"][0] = None
    meta = invoke("--query", "test", "--offset", "2", "--limit", "2", feed=page)["meta"]
    assert meta["skipped_ids"] == ["unknown at offset 2"]
    item["extent"] = "unexpected"
    invoke("--id", "71164", feed={"data": [item]}, expected=6)
    broken = deepcopy(SAMPLE)
    media = broken["data"][0]["hasVersion"][0]
    del media["rights"], media["rightsTitle"]
    assert invoke(*query, feed=broken)["results"][0]["media"][0]["rights_url"] is None
    broken["data"][0]["_meta"]["modified"] = "2999-01-01"
    invoke(*query, expected=6, feed=broken)
    invoke(*query, expected=4, failure=cli.nzfetch.Blocked("blocked"))
    invoke(*query, expected=5, failure=cli.nzfetch.FetchError("unavailable"))
    limit = invoke(*query, expected=4, failure=cli.nzfetch.RateLimited("429", retry_after="40"))
    assert limit["error"]["retry_after"] == "40"
    missing = cli.nzfetch.FetchError("HTTP 404")
    missing.status = 404
    invoke("--id", "999999999", failure=missing, expected=2)
    missing.retry_after = "30"
    assert invoke("--id", "999999999", failure=missing, expected=5)["error"]["retry_after"] == "30"
    print(json.dumps(audit))


@patch("time.sleep")
def check_alternate(delay):
    empty = {"data": [], "meta": {"results": 0}}
    sample = deepcopy(SAMPLE)
    event = {"title": "1931", "roleName": "Date of work", "startDate": "1931"}
    sample["data"][0].update(temporal=[event], description="Context", physicalDescription="Paint on board")
    sample["links"]["next"] = "object?text=Maori+Cook%27s&media=%2A&limit=1&offset=3"

    def reply(url, **kwargs):
        feed = sample if "text=Maori+Cook%27s" in url else empty
        return json.dumps(feed).encode(), "application/json", url

    args = ["--query", "Māori–Cook’s", "--media", "--limit", "1", "--offset", "2", "--json"]
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=reply) as get, redirect_stdout(io.StringIO()) as out:
        assert cli.main(args) == 0
    data = json.loads(out.getvalue())
    meta = data["meta"]
    assert meta["alternate_query"] == "Maori Cook's" and meta["original_query"] == args[1]
    assert get.call_count == 2 and meta["source_url"] == meta["alternate_url"] == get.call_args.args[0]
    assert "M%C4%81ori" in meta["original_url"] and meta["next_offset"] == 3
    assert "media=%2A&limit=1&offset=2" in meta["source_url"]
    delay.assert_called_once_with(1)
    row, = data["results"]
    assert row["dates"] == [event] and row["description"] == "Context"
    assert row["physical_description"] == "Paint on board"
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=reply), redirect_stdout(io.StringIO()) as out:
        assert cli.main(args[:-1]) == 0
    assert "Date of work 1931" in out.getvalue() and "Paint on board" in out.getvalue()
    assert "Also searched" in out.getvalue() and "Context" in out.getvalue()
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=[
            reply(meta["original_url"]), cli.nzfetch.FetchError("timeout")
    ]), redirect_stdout(io.StringIO()) as out:
        assert cli.main(args) == 5
    failed = json.loads(out.getvalue())
    assert failed["meta"]["original_url"] == meta["original_url"]
    assert failed["meta"]["alternate_url"] == meta["alternate_url"]
    assert "No matches for" in failed["error"]["message"] and "timeout" in failed["error"]["message"]
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=[
            reply(meta["original_url"]), (json.dumps(empty).encode(), "application/json", cli.API)
    ]), redirect_stdout(io.StringIO()):
        # Both endpoints have to preserve their query parameters.
        assert cli.main(args) == 6
    assert cli.alternate_text("“Tēst–word”") == '"Test word"'
    delay.reset_mock()
    invoke("--query", "Māori", feed=dict(empty, message="maintenance"), expected=6)
    invoke("--query", "Māori", feed=dict(empty, meta={"results": False}), expected=6)
    invoke("--query", "Māori", feed=dict(empty, meta={"results": 1}, data=sample["data"]))
    delay.assert_not_called()
    duplicate = dict(data=sample["data"] * 2, meta={"results": 2})
    result = invoke("--query", "test", feed=duplicate)
    assert result["meta"]["skipped_ids"] == ["107894"] and len(result["results"]) == 1


@patch("time.sleep")
def check_empty_listing(delay):
    empty = json.loads((Path(__file__).parents[1] / "tests/fixtures/empty.json").read_text())
    query = ["--query", "zzzxqnomatch389274"]
    data = invoke(*query, feed=empty, final=cli.API + "/?offset=0&limit=5&text=zzzxqnomatch389274")
    assert data["results"] == [] and "No objects listed" in data["meta"]["notice"]
    assert invoke(*query, feed=dict(empty, links={}))["results"] == []
    assert "M%C4%81ori" in invoke("--query", "Māori", feed=empty)["meta"]["source_url"]
    invoke("--id", "107894", expected=6, feed=dict(SAMPLE, links={}, error="unavailable"))
    reply = (json.dumps(empty).encode(), "application/json", data["meta"]["source_url"])
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=reply), redirect_stdout(io.StringIO()) as out:
        assert cli.main(query) == 0 and "No objects listed" in out.getvalue()
    for bad in ({}, dict(empty, links=SAMPLE["links"]), dict(empty, error="maintenance")):
        invoke(*query, expected=6, feed=bad)
    url = data["meta"]["source_url"]
    for final in (cli.API, url.replace(query[1], "other"), url.replace("/object", "/objects")):
        invoke(*query, expected=6, feed=empty, final=final)
    invoke(*query, "--media", expected=6, feed=empty, final=data["meta"]["source_url"])
    invoke("--query", "bicycle", "--limit", "1", "--media", expected=6,
           feed=dict(SAMPLE, links={"next": "object?limit=1&offset=1"}))


if __name__ == "__main__":
    check_alternate()
    check_empty_listing()
    main()
