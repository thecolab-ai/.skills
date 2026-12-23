#!/usr/bin/env python3
"""Offline catalogue parser, page and error handling."""
from contextlib import redirect_stdout
from copy import deepcopy
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import SAMPLE, check_fixture
from contract_test import audit_skill


def invoke(*args, expected=0, feed=SAMPLE, failure=None):
    with patch.object(cli.nzfetch, "fetch_json", return_value=feed, side_effect=failure):
        with redirect_stdout(io.StringIO()) as out:
            code = cli.main(["--query", "museum", *args, "--json"])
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
    page = deepcopy(SAMPLE)
    page["headers"].update(totalPages=2, link='rel="prev"')
    page["response"] = page["response"][2:]
    last = invoke("--page", "2", "--per-page", "2", feed=page)
    assert last["meta"]["next_page"] is None and not last["meta"]["paging_complete"]
    page["headers"]["link"] = 'rel="next"'
    page["response"] = SAMPLE["response"][:2]
    first = invoke("--per-page", "2", feed=page)
    assert first["meta"]["next_page"] == 2 and first["meta"]["total_matches"] == 3
    invoke("--per-page", "2", expected=6, feed=page | {"response": page["response"][:1]})
    for args in [("--type", "unknown"), ("--page", "0"), ("--per-page", "0")]:
        invoke(*args, expected=2)
    invoke(feed={"headers": {"totalResults": 0, "totalPages": 0}, "response": [], "status": 200}, expected=2)
    invoke(expected=6, feed=SAMPLE | {"response": []})
    broken = deepcopy(SAMPLE)
    del broken["response"][0]["dateModified"]
    invoke(expected=6, feed=broken)
    invoke(expected=4, failure=cli.nzfetch.Blocked("blocked"))
    invoke(expected=5, failure=cli.nzfetch.FetchError("unavailable"))
    limit = invoke(expected=4, failure=cli.nzfetch.RateLimited("429", retry_after="40"))
    assert limit["error"]["retry_after"] == "40"
    print(json.dumps(audit))


if __name__ == "__main__":
    main()
