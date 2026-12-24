#!/usr/bin/env python3
"""Offline register lookup, coverage and failure tests."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import NOW, SAMPLE, VIEW, check_fixture


class Clock(datetime):
    @classmethod
    def now(cls, tz=None):
        return NOW.astimezone(tz)


def invoke(*args, sample=SAMPLE, view=VIEW, expected=0):
    with patch.object(cli, "datetime", Clock), patch.object(cli.time, "sleep"), patch.object(
            cli.nzfetch, "fetch_json", side_effect=[view, sample]
    ), redirect_stdout(io.StringIO()) as out:
        code = cli.main([*args, "--json"])
    payload = json.loads(out.getvalue())
    assert code == expected, payload
    meta = payload["meta"]
    assert meta["retrieved_at"].endswith("Z") and meta["source_url"] == cli.URL and meta["publisher"]
    if expected:
        assert payload["error"]["code"] == expected and not payload["results"]
    return payload


def main():
    expired = [dict(SAMPLE[0], term_of_licence="2026-12-22"), *SAMPLE[1:]]
    assert "Past expiry" in invoke("--licence", "00000000001", sample=expired)["meta"]["notice"]
    from datetime import timedelta
    with patch(__name__ + ".NOW", NOW + timedelta(days=10)):
        assert "hours old" in invoke("--name", "Sámple group")["meta"]["notice"]
    from cli import plain
    assert plain("Hawke’s Bay 2026–27") == plain("Hawkes Bay 2026-27")
    assert plain("Türkiye") == plain("Turkiye") and not plain(" ’ ")
    audit = audit_skill(Path(__file__).resolve().parents[1])
    assert audit["ok"], audit
    check_fixture()
    result = invoke("--name", " EXAMPLE  ")
    assert result["meta"]["matched"] == 2 and result["meta"]["register_total"] == 2
    assert result["meta"]["paging_complete"] and result["meta"]["latest_data"] == "2026-12-23T06:35:46Z"
    assert invoke("--name", "Sample  group")["results"][0]["licence_number"] == "00000000001"
    assert invoke("--licence", "00000000004")["results"][0]["conditions"] is None
    assert invoke("--acn", "000 000 003")["results"][0]["status"] == "Active"
    assert invoke("--abn", "00 000 000 002")["results"][0]["conditions"] == SAMPLE[0]["conditions"]
    assert all(x not in cli.URL for x in ("directors", "address", "associated_entities"))
    for args in ([], ["--name", ""], ["--licence", "11111111111"], ["--abn", "1234"], ["--name", "nowhere"],
                 ["--acn", "00000000x"]):
        invoke(*args, expected=2)
    for data in ([], SAMPLE[:-1], SAMPLE + SAMPLE, [{**SAMPLE[0], ":id": "row-b"}, SAMPLE[1]], {"next": 2}):
        invoke("--name", "example", sample=data, expected=6)
    for key, bad in [("licence_number", "00000000004"), ("abn", 12), (":id", ""), ("conditions", ""),
                     (":updated_at", "2026-12-23T07:30:38Z"), ("status", None), ("acn", "abcd"),
                     ("term_of_licence", "2027-02-29")]:
        invoke("--name", "example", sample=[{**SAMPLE[0], key: bad}, SAMPLE[1]], expected=6)
    invoke("--name", "example", sample=[SAMPLE[0], {**SAMPLE[1], "regulatory_action": None}], expected=6)
    for changes in ({"columns": []}, {"id": "other"}, {"rowsUpdatedAt": 1}, {"attribution": "other"}):
        invoke("--name", "example", view={**VIEW, **changes}, expected=6)
    invoke("--name", "example", view=cli.nzfetch.Blocked("blocked"), expected=4)
    invoke("--name", "example", sample=cli.nzfetch.FetchError("timeout"), expected=5)
    limited = invoke("--name", "example", sample=cli.nzfetch.RateLimited("429", retry_after="120"), expected=4)
    assert limited["error"]["retry_after"] == "120"
    print(json.dumps(audit))


import io
import json
from contextlib import redirect_stdout
from copy import deepcopy
from unittest.mock import patch

import cli
from smoke_test import SAMPLE, VIEW

def check_empty_source():
    rows = SAMPLE[:0]
    view = deepcopy(VIEW)
    for column in view["columns"]:
        column["cachedContents"].update(non_null="0", null="0")
    with patch.object(cli, "fetch", side_effect=[view, rows]), patch.object(cli.time, "sleep"), redirect_stdout(io.StringIO()) as out:
        assert cli.main(['--name', 'example', '--json']) == 0
    data = json.loads(out.getvalue())
    assert data["results"] == [] and data["meta"]["latest_data"]
    assert "No licences listed. Current licensing status is unknown." in data["meta"]["notice"]

if __name__ == "__main__":
    check_empty_source()
    raise SystemExit(main())
