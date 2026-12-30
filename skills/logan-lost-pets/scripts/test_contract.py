#!/usr/bin/env python3
"""Verify impound table fields, date order and incomplete replies."""
from copy import deepcopy
from datetime import datetime, timezone
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]


def fixtures():
    sample = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text())
    stamp = int(datetime.now(timezone.utc).timestamp() * 1000)

    def check(data, *args, count=2, edited=stamp):
        layer = {"name": "pet_vwAnimalsImpounded", "editingInfo": {"dataLastEditDate": edited}}
        replies = iter([layer, {"count": count}, data])

        def response(url, **options):
            return json.dumps(next(replies)).encode(), "application/json", url

        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=response):
            return cli.lookup(list(args))

    d = check(sample)
    for status, expected in ((429, 4), (403, 4), (503, 5)):
        error = {"error": {"code": status}}
        assert check(error)["error"]["code"] == expected
    assert d["meta"]["total"] == d["meta"]["returned"] == 2 and not d["meta"]["partial"]
    assert d["results"][0]["colour"] is None
    assert [r["date_impounded"] for r in d["results"]] == ["2025-03-01", "2025-02-09"]
    for term in ("k000001", "cat", "black", "example 4000", "4000"):
        data = check(sample, "--find", term)
        assert data["meta"]["returned"] == 1 and data["results"][0]["sex"] == "Unknown"
    for term in ("  ", "ZZZ"):
        assert check(sample, "--find", term)["error"]["code"] == 2
    full_schema = dict(sample, features=[])
    assert check(full_schema, count=0)["meta"]["returned"] == 0
    with_ids = dict(json.loads((ROOT / "tests/fixtures/empty.json").read_text()), **full_schema)
    assert check(with_ids, count=0)["meta"]["returned"] == 0
    assert check(dict(with_ids, objectIdFieldName="other"), count=0)["error"]["code"] == 6
    for bad in (dict(full_schema, fields=[]), dict(full_schema, status="down"),
                {"features": []}, {}, {"features": [], "error": {}}):
        assert check(bad, count=0)["error"]["code"] in (5, 6)
    for field, value in (("date_impounded", "31/02/2025"), ("date_impounded", "31/12/9999"),
                         ("animal_type", None), ("colour", 19)):
        damaged = deepcopy(sample)
        damaged["features"][0]["attributes"][field] = value
        d = check(damaged)
        assert d["meta"]["partial"] and d["meta"]["skipped"][0]["kennel_number"] == "K000001"
        assert d["meta"]["returned"] == 1 and d["results"][0]["animal_type"] == "Livestock"
    for bad in (dict(sample, exceededTransferLimit=True), dict(sample, features=[]),
                dict(sample, fields=sample["fields"][:-1]), {}):
        assert check(bad)["error"]["code"] == 6
    assert "seven days" in check(sample, edited=stamp - 8 * 86400000)["meta"]["note"]
    for date in (0, stamp + 86400000):
        assert check(sample, edited=date)["error"]["code"] == 6
    assert check(sample, "--page", "2")["error"]["code"] == 2
    for exc, code in ((cli.nzfetch.Blocked("403"), 4), (cli.nzfetch.RateLimited("429", retry_after="25"), 4),
                      (cli.nzfetch.FetchError("unavailable"), 5)):
        with patch.object(cli, "fetch", side_effect=exc):
            assert cli.lookup([])["error"]["code"] == code


def check_empty_listing():
    from contextlib import redirect_stdout
    from io import StringIO
    empty = json.loads((ROOT / "tests/fixtures/empty.json").read_text())
    summary = json.loads((ROOT / "tests/fixtures/empty-count.json").read_text())
    layer = {"name": "pet_vwAnimalsImpounded", "editingInfo": {"dataLastEditDate": 1797466191000}}
    replies = [layer, summary, empty]
    args = []
    for flags in (["--json"], []):
        with (patch.object(cli, "fetch", side_effect=replies),
              redirect_stdout(StringIO()) as out):
            assert cli.main(args + flags) == 0, out.getvalue()
        if flags:
            data = json.loads(out.getvalue())
            assert data["results"] == [] and "error" not in data
            assert data["meta"]["source_url"] and data["meta"]["retrieved_at"]
            assert "listed" in str(data["meta"]).lower()
        else:
            assert "listed" in out.getvalue().lower()
    for replies in ([layer, {"count": 1}, empty], [layer, summary, dict(empty, globalIdFieldName="changed")],
                    [layer, {"count": False}, empty], [layer, dict(summary, status="down"), empty]):
        with (patch.object(cli, "fetch", side_effect=replies),
              redirect_stdout(StringIO())):
            assert cli.main(args + ["--json"]) == 6


def check_redirects():
    equivalent = cli.SOURCE.replace("+", "%20").replace(",", "%2C")
    layer = {"name": "pet_vwAnimalsImpounded", "editingInfo": {"dataLastEditDate": 1797466191000}}
    for final, code in ((equivalent, 0), (cli.SOURCE.split("?")[0], 6), (equivalent + "&where=1", 6)):
        replies = [(json.dumps(layer).encode(), "", cli.LAYER + "?f=json"),
                   ((ROOT / "tests/fixtures/empty-count.json").read_bytes(), "", cli.QUERY + "returnCountOnly=true&f=json"),
                   ((ROOT / "tests/fixtures/empty.json").read_bytes(), "", final)]
        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=replies):
            data = cli.lookup([])
            assert data.get("error", {}).get("code", 0) == code
            assert not data["results"]


def search_checks():
    sample = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text())
    sample["features"][0]["attributes"]["sex"] = "Male"
    layer = {"name": "pet_vwAnimalsImpounded", "editingInfo": {"dataLastEditDate": 1700000000000}}
    for term, kennel in (("“k000001”", "K000001"), ("male", "K000001"),
                         ("black and white cat", "K000001"), ("white & black 4000", "K000001"),
                         ("female livestock", "K000002"), ("Exāmple–male cat", "K000001"),
                         ("female cat", None), ("male livestock", None), ("and &", None)):
        with patch.object(cli, "fetch", side_effect=[layer, {"count": 2}, sample]):
            result = cli.lookup(["--find", term])
        if kennel:
            assert [r["kennel_number"] for r in result["results"]] == [kennel], term
        else:
            assert result["error"]["code"] == 2, term
    animal = sample["features"][0]["attributes"]
    for colour, sex in (("Black&White", "Male"), ("Black/White", "Male"), ("Black White", "Male (entire)")):
        animal.update(colour=colour, sex=sex)
        with patch.object(cli, "fetch", side_effect=[layer, {"count": 2}, sample]):
            data = cli.lookup(["--find", "black and white male cat"])
        assert [r["kennel_number"] for r in data["results"]] == ["K000001"], (colour, sex)


if __name__ == "__main__":
    search_checks()
    check_redirects()
    check_empty_listing()
    from cli import plain
    assert plain("Hawkes Bay 2026-27") == plain("Hawke’s Bāy 2026–27")
    assert plain("Turkiye") == plain("Türkiye") and not plain(" ’ ")
    result = audit_skill(ROOT)
    if result["ok"]:
        fixtures()
    print(json.dumps(result))
    raise SystemExit(0 if result["ok"] else 1)
