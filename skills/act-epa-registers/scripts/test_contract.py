#!/usr/bin/env python3
"""Offline EPA register and failure checks."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import NOW, SAMPLE, check_fixture, summary


class Clock(datetime):
    @classmethod
    def now(cls, tz=None):
        return NOW.astimezone(tz)


def invoke(*args, kind=cli.AUTH, rows=None, counts=None, expected=0):
    responses = [[counts or summary(SAMPLE[kind])], SAMPLE[kind] if rows is None else rows]
    with patch.object(cli, "datetime", Clock), patch.object(cli.time, "sleep"), patch.object(
            cli.nzfetch, "fetch_json", side_effect=responses), redirect_stdout(io.StringIO()) as out:
        code = cli.main([kind, *args, "--json"])
    data = json.loads(out.getvalue())
    assert code == expected, data
    assert data["meta"]["source_url"] == cli.URLS[kind] and data["meta"]["retrieved_at"].endswith("Z")
    if expected:
        assert data["error"]["code"] == expected and not data["results"]
    return data


def main():
    from cli import plain
    assert plain("Hawke’s Bay 2026–27") == plain("Hawkes Bay 2026-27")
    assert plain("Türkiye") == plain("Turkiye") and not plain(" ’ ")
    audit = audit_skill(Path(__file__).resolve().parents[1])
    assert audit["ok"], audit
    check_fixture()
    data = invoke("--number", "1021")
    assert data["meta"]["paging_complete"] and data["meta"]["missing_suburb"] == 2
    assert {r["suburb"] for r in data["results"]} == {None, "FYSHWICK"}
    assert invoke("--suburb", "hume")["meta"]["matched"] == 2
    assert invoke("--party", "icon  water")["results"][0]["number"] == "0306"
    assert invoke("--activity", "wastewater", kind=cli.AGREE)["results"][0]["end_date"] == "2018-12-16"
    past = invoke("--number", "2021-032", kind=cli.AGREE)["results"][0]
    assert past["status_text"] == "Current" and past["warnings"]
    for args in ([], ["--number", "306"], ["--party", "  "], ["--party", "unknown"],
                 ["--suburb", "unknown"], ["--activity", "missing"]):
        invoke(*args, expected=2)
    invoke("--suburb", "Hume", kind=cli.AGREE, expected=2)
    auth = SAMPLE[cli.AUTH]
    query = ["--number", "0306"]
    for rows in ([], auth[:-1], [auth[0]] * len(auth)):
        invoke(*query, rows=rows, expected=6)
    for field in ("partyname", "activity", "status", "date", "suburb", ":updated_at"):
        row = dict(auth[0])
        del row[field]
        invoke(*query, rows=[row, *auth[1:]], expected=6)
    unclear = [{**auth[0], "status": "soil"}, *auth[1:]]
    assert "Unclear" in invoke(*query, rows=unclear)["results"][0]["warnings"][0]
    old = [{**r, ":updated_at": "2026-05-01T10:00:00Z"} for r in auth]
    assert invoke(*query, rows=old, counts=summary(old))["meta"]["stale"]
    invoke(*query, rows=cli.nzfetch.Blocked("403"), expected=4)
    invoke(*query, rows=cli.nzfetch.FetchError("timeout"), expected=5)
    limited = invoke(*query, rows=cli.nzfetch.RateLimited("429", retry_after="120"), expected=4)
    assert limited["error"]["retry_after"] == "120"
    print(json.dumps(audit))


import io
import json
from contextlib import redirect_stdout
from unittest.mock import patch

import cli
from smoke_test import SAMPLE, summary

def check_empty_source():
    published = SAMPLE[cli.AUTH]
    total = summary(published)
    total.pop("max_updated_at")
    total["count"] = "0"
    with patch.object(cli, "fetch", side_effect=[[total], published[:0]]), patch.object(cli.time, "sleep"), redirect_stdout(io.StringIO()) as out:
        assert cli.main(['authorisations', '--suburb', 'Kingston', '--json']) == 0
    data = json.loads(out.getvalue())
    assert data["results"] == [] and data["meta"]["retrieved_at"]
    assert "No entries listed" in data["meta"]["notice"]

if __name__ == "__main__":
    check_empty_source()
    raise SystemExit(main())
