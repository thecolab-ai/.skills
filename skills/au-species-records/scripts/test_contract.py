#!/usr/bin/env python3
"""Offline tests for Atlas aggregate integrity and error envelopes."""
from contextlib import redirect_stdout
from copy import deepcopy
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import SAMPLE, NAME, check_fixture
from contract_test import audit_skill


def invoke(name=NAME, year="1900", expected=0, feed=SAMPLE, failure=None):
    with patch.object(cli.nzfetch, "fetch_json", return_value=feed, side_effect=failure):
        with redirect_stdout(io.StringIO()) as out:
            code = cli.main([name, "--year", year, "--json"])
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
    meta = invoke()["meta"]
    assert meta["returned"] == 3 and meta["paging_complete"]
    invoke(name="koala", expected=2)
    invoke(year="9999", expected=2)
    invoke(year="1901", expected=6)
    invoke(name="Unknown species", expected=2, feed=SAMPLE | {
        "query": SAMPLE["query"].replace("Phascolarctos%20cinereus", "Unknown%20species"),
        "totalRecords": 0, "facetResults": []})
    for change in [{"facetResults": []}, {"next": "page2"}, {"totalRecords": 33}, {"status": "ERROR"}]:
        invoke(expected=6, feed=SAMPLE | change)
    broken = deepcopy(SAMPLE)
    del broken["facetResults"][0]["fieldResult"][0]["count"]
    invoke(expected=6, feed=broken)
    invoke(expected=4, failure=cli.nzfetch.Blocked("blocked"))
    invoke(expected=5, failure=cli.nzfetch.FetchError("unavailable"))
    limit = invoke(expected=4, failure=cli.nzfetch.RateLimited("429", retry_after="40"))
    assert limit["error"]["retry_after"] == "40"
    print(json.dumps(audit))


if __name__ == "__main__":
    main()
