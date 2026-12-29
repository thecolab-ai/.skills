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
from smoke_test import NOW, REGISTER, CATEGORIES, check_fixture


class Clock(datetime):
    @classmethod
    def now(cls, tz=None):
        return NOW.astimezone(tz)


def summary(rows):
    return [{"count": str(len(rows)), "max_updated_at": rows[0][":updated_at"]}]


def invoke(*args, register=REGISTER, categories=CATEGORIES, expected=0, counts=None):
    responses = [summary(REGISTER), register, counts or summary(CATEGORIES), categories]
    with patch.object(cli, "datetime", Clock), patch.object(cli.time, "sleep"), patch.object(
            cli.nzfetch, "fetch_json", side_effect=responses), redirect_stdout(io.StringIO()) as out:
        code = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert code == expected, data
    assert data["meta"]["source_url"] == cli.REGISTER and data["meta"]["retrieved_at"].endswith("Z")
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
    data = invoke("--number", "r0322")
    meta = data["meta"]
    assert meta["stale"] and meta["paging_complete"] and meta["without_categories"] == 1
    assert meta["categories_url"] == cli.CATEGORIES and data["results"][0]["categories"] is None
    assert invoke("--name", "Mitchell")["results"][0]["expiry"] == "2031-03-24"
    result = invoke("--category", "timber", "--kind", "transporter")["results"][0]
    assert result["categories"] == ["Organics - Timber - Other timber"]
    missing = [dict(r) for r in CATEGORIES]
    del missing[-1]["associated_waste_category"]
    partial = invoke("--number", missing[-1]["license_reg"], categories=missing)
    assert partial["meta"]["blank_category_rows"] == partial["results"][0]["blank_category_rows"] == 1
    for args in ([], ["--number", "R00"], ["--category", " "], ["--name", "unknown"],
                 ["--category", "unknown"], ["--kind", "truck", "--number", "R0005"]):
        invoke(*args, expected=2)
    query = ["--name", "Mitchell"]
    invoke(*query, categories=[], counts=[{"count": False}], expected=6)
    for rows in ([], REGISTER[:-1], [REGISTER[0]] * len(REGISTER)):
        invoke(*query, register=rows, expected=6)
    for rows in ([], CATEGORIES[:-1], [CATEGORIES[0]] * len(CATEGORIES)):
        invoke(*query, categories=rows, expected=6)
    for field in ("license_reg", "type", "entity_name", "trading_name", ":updated_at"):
        invoke(*query, categories=[{**CATEGORIES[0], field: "changed"}, *CATEGORIES[1:]], expected=6)
    older = [{**r, ":updated_at": "2026-11-23T01:00:00Z"} for r in CATEGORIES]
    invoke(*query, categories=older, counts=summary(older), expected=6)
    invoke(*query, register=cli.nzfetch.Blocked("403"), expected=4)
    invoke(*query, categories=cli.nzfetch.FetchError("timeout"), expected=5)
    limited = invoke(*query, categories=cli.nzfetch.RateLimited("429", retry_after="120"), expected=4)
    assert limited["error"]["retry_after"] == "120"
    print(json.dumps(audit))


import io
import json
from contextlib import redirect_stdout
from unittest.mock import patch

import cli
from smoke_test import REGISTER, CATEGORIES

def check_empty_source():
    total = dict(count=str(len(REGISTER)), max_updated_at=REGISTER[0][":updated_at"])
    with patch.object(cli, "fetch", side_effect=[[total], REGISTER, [{"count": "0"}], CATEGORIES[:0]]), patch.object(
            cli.time, "sleep"), redirect_stdout(io.StringIO()) as out:
        assert cli.main(["--number", REGISTER[0]["license_reg"], "--json"]) == 0
    data = json.loads(out.getvalue())
    row, = data["results"]
    assert row["license_reg"] == REGISTER[0]["license_reg"] and row["categories"] is None
    assert "Waste categories are unknown" in data["meta"]["notice"]
    # An emptied table says nothing about who is licensed, or for which waste.
    none = [{"count": "0"}]
    for replies, args in (([none, [], none, []], ["--name", "unknown"]), ([none, [], none, []], ["--category", "timber"]),
                          ([[total], REGISTER, none, []], ["--category", "timber"])):
        with patch.object(cli, "fetch", side_effect=replies), patch.object(cli.time, "sleep"), redirect_stdout(
                io.StringIO()) as out:
            assert cli.main([*args, "--json"]) == 6, out.getvalue()
        assert json.loads(out.getvalue())["results"] == []

if __name__ == "__main__":
    check_empty_source()
    raise SystemExit(main())
