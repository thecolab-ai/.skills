#!/usr/bin/env python3
"""Offline guide format, inputs and access failures."""
import contextlib
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import sample, check_fixture
from contract_test import audit_skill


def invoke(*args, expected=0, page=None, failure=None):
    with patch.object(cli.nzfetch, "fetch_text", return_value=page, side_effect=failure) as fetch:
        with contextlib.redirect_stdout(io.StringIO()) as out:
            code = cli.main(["2027", *args, "--json"])
        if expected == 2:
            fetch.assert_not_called()
    data = json.loads(out.getvalue())
    assert code == expected, data
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"]
    if expected:
        assert data["error"]["code"] == expected and data["results"] == []
    return data


def main():
    audit = audit_skill(Path(__file__).resolve().parents[1])
    assert audit["ok"], audit
    check_fixture()
    page = sample()
    match = invoke("--state", "qld", "--date", "2027-08-11", page=page)
    assert len(match["results"]) == 1 and match["meta"]["paging_complete"]
    empty = invoke("--date", "2027-01-02", page=page)
    assert empty["results"] == [] and empty["meta"]["warning"] and empty["meta"]["unconfirmed"]
    for field, value in [("--state", "NZ"), ("--date", "2027-02-29"), ("--date", "2026-01-01")]:
        invoke(field, value, expected=2)
    for old, new in [("2026-12", "2022-12"), ("Queensland", "Other"), ("</html>", ""),
                     ("Friday 1", "Tuesday 1"), ("<li>", "<td>"), ("Day", "Day*"),
                     ("</ul>", "</ul><ul></ul>")]:
        invoke(expected=6, page=page.replace(old, new, 1))
    invoke(expected=6, page="")
    invoke(expected=4, failure=cli.nzfetch.Blocked("blocked"))
    invoke(expected=5, failure=cli.nzfetch.FetchError("unavailable"))
    limit = invoke(expected=4, failure=cli.nzfetch.RateLimited("429", retry_after="40"))
    assert limit["error"]["retry_after"] == "40"
    print(json.dumps(audit))


if __name__ == "__main__":
    main()
