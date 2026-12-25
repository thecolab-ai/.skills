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
    from datetime import timedelta
    with patch(__name__ + ".NOW", NOW + timedelta(days=10)):
        assert "hours old" in invoke("--licence", "13009254")["meta"]["notice"]
    from cli import plain
    assert plain("Hawke’s Bay 2026–27") == plain("Hawkes Bay 2026-27")
    assert plain("Türkiye") == plain("Turkiye") and not plain(" ’ ")
    audit = audit_skill(Path(__file__).resolve().parents[1])
    assert audit["ok"], audit
    check_fixture()
    result = invoke("--name", " bar   outro ")
    meta = result["meta"]
    assert meta["matched"] == 2 and meta["register_total"] == 4 and meta["unique_numbers"] == 1
    assert meta["paging_complete"] and meta["missing_suburbs"] == 1 and meta["latest_data"] == VIEW[0]["max_updated_at"]
    assert invoke("--licence", "13009254")["results"] == result["results"]
    assert invoke("--licence", "13000092926")["results"][0]["suburb"] == "Kingston"
    assert invoke("--suburb", "braddon")["meta"]["matched"] == 1
    assert all(x not in cli.URL for x in ("licensees", "address", "licenseeorg"))
    for args in ([], ["--name", ""], ["--licence", "1234"], ["--suburb", "unknown"], ["--name", "nowhere"],
                 ["--licence", "00000000x"], ["--name", "X", "--suburb", "Y"]):
        invoke(*args, expected=2)
    for data in ([], SAMPLE[:-1], SAMPLE + SAMPLE, {"next": 2}):
        invoke("--name", "bar", sample=data, expected=6)
    for key, bad in [("licencenumber", "X"), ("licencecode", None), (":id", SAMPLE[1][":id"]), ("tradingnames", ""),
                     (":updated_at", "2026-12-23T07:30:38Z"), ("postcode", "abcd"),
                     ("dateexpiry", "2013-01-11T00:00:00.000"), ("dateissued", "2027-02-29T00:00:00.000")]:
        invoke("--name", "bar", sample=[{**SAMPLE[0], key: bad}, *SAMPLE[1:]], expected=6)
    for changes in ({"count": "5"}, {"count_suburb": "1"}, {"max_updated_at": "2026-12-12T10:00:00Z"}):
        invoke("--name", "bar", view=[{**VIEW[0], **changes}], expected=6)
    invoke("--name", "bar", view=cli.nzfetch.Blocked("blocked"), expected=4)
    invoke("--name", "bar", sample=cli.nzfetch.FetchError("timeout"), expected=5)
    limited = invoke("--name", "bar", sample=cli.nzfetch.RateLimited("429", retry_after="120"), expected=4)
    assert limited["error"]["retry_after"] == "120"
    print(json.dumps(audit))


import io
import json
from contextlib import redirect_stdout
from unittest.mock import patch

import cli
from smoke_test import SAMPLE, VIEW

def check_empty_source():
    published = SAMPLE
    total = dict(VIEW[0], count="0", count_suburb="0", count_state="0", count_postcode="0")
    total.pop("max_updated_at")
    with patch.object(cli, "fetch", side_effect=[[total], published[:0]]), patch.object(cli.time, "sleep"), redirect_stdout(io.StringIO()) as out:
        assert cli.main(['--suburb', 'Kingston', '--json']) == 0
    data = json.loads(out.getvalue())
    assert data["results"] == [] and data["meta"]["retrieved_at"]
    assert "No licences listed" in data["meta"]["notice"]

if __name__ == "__main__":
    check_empty_source()
    raise SystemExit(main())
