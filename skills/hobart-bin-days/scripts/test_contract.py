#!/usr/bin/env python3
"""Offline command and source contracts."""
from datetime import datetime, timezone
from contextlib import redirect_stdout
import io
import json
from unittest.mock import patch
import unittest
import sys
from pathlib import Path

import cli
import smoke_test

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import audit_skill  # noqa: E402

FIXTURES = Path(__file__).resolve().parents[1] / "tests/fixtures"
EMPTY = json.loads((FIXTURES / "empty.json").read_text())


def check_empty_results():
    layers = {"layers": [dict(id=i, name=label, editingInfo=dict(dataLastEditDate=1797752999461))
                         for i, label in enumerate(cli.LAYERS)]}
    responses = [layers, EMPTY, EMPTY, EMPTY]
    for bad in ({"features": []}, dict(EMPTY, nextPage=2), dict(EMPTY, count=1)):
        with patch.object(cli, "fetch_json", side_effect=[layers, EMPTY, EMPTY, bad]):
            assert smoke_test.run("--point", "147.95,-43.1")[0] == 6
    for flags in (["--json"], []):
        with patch.object(cli, "fetch_json", side_effect=responses), redirect_stdout(io.StringIO()) as out:
            assert cli.main(["--point", "147.316,-42.855", *flags]) == 0
        if flags:
            data = json.loads(out.getvalue())
            assert data["results"] == []
            assert data["meta"]["source_url"] and data["meta"]["retrieved_at"]
        assert "No collection zones listed" in out.getvalue()


def check_redirects():
    layer = cli.URL + "/0"
    url = layer + "/query?f=json&where=1%3D0"
    canonical = layer + "/query/?where=1=0&f=json"
    body = (FIXTURES / "empty.json").read_bytes()
    with patch.object(cli.nzfetch, "fetch_bytes") as fetch:
        fetch.return_value = body, "application/json", canonical
        assert cli.fetch_json(url) == EMPTY
        for final in (layer + "/query", layer + "/query?f=json", url.replace("1%3D0", "1%3D1"),
                      url.replace("/query", "/other"), url + "&where=1%3D1"):
            fetch.return_value = body, "application/json", final
            with unittest.TestCase().assertRaisesRegex(ValueError, "Redirect"):
                cli.fetch_json(url)
        for bad in (b"", b"Maintenance", b'{"nextPage":2}'):
            fetch.return_value = bad, "application/json", url
            with unittest.TestCase().assertRaises(ValueError):
                cli.fetch_json(url)


def check_zone_identity_and_damage():
    samples = json.loads((FIXTURES / "source-sample.json").read_text())
    layers = {"layers": [dict(id=i, name=label, editingInfo=dict(dataLastEditDate=1797752999461))
                         for i, label in enumerate(cli.LAYERS)]}
    attrs = samples[0]["features"][0]["attributes"]
    bad = dict(attributes=dict(attrs, OBJECTID=99, Collection_Day="Monday"))
    garbage = dict(features=[*samples[0]["features"], bad])
    with patch.object(cli, "datetime", wraps=datetime) as clock, patch.object(cli, "fetch_json") as fetch:
        clock.now.return_value = datetime.fromisoformat("2026-12-24T11:00:00+11:00")
        fetch.side_effect = [layers, garbage, dict(features=[{}]), samples[2]]
        code, data = smoke_test.run("--point", "147.316,-42.855")
        assert code == 0 and [r["zone_id"] for r in data["results"]] == [12, 17]
        m = data["meta"]
        assert m["skipped"] == ["Garbage Collection OBJECTID 99", "Recycling Collection row 1"]
        assert m["partial"] and m["skipped_count"] == 2 and m["returned"] == 2 and m["total_count"] == 4
        assert m["ambiguous_layers"] == [cli.LAYERS[0]] and m["missing_layers"] == []
        assert "Saturday 26" in data["results"][0]["listed_next"]["exception"]
        with redirect_stdout(io.StringIO()) as out:
            cli.display(data["results"], m)
        assert "skipped 2 zones" in out.getvalue() and "OBJECTID 99" in out.getvalue() and "zone 12" in out.getvalue()
        fetch.side_effect = [layers, dict(features=[bad]), EMPTY, EMPTY]
        assert smoke_test.run("--point", "147.316,-42.855")[0] == 6


if __name__ == "__main__":
    check_redirects()
    for status, expected in ((503, 5), (403, 4), (400, 6)):
        with patch.object(cli, "fetch_json", return_value={"error": {"code": status}}):
            assert smoke_test.run("--point", "147.316,-42.855")[0] == expected, status
    check_empty_results()
    check_zone_identity_and_damage()
    now = datetime(2027, 1, 25, tzinfo=timezone.utc)
    row = cli.schedule(dict(Collection_Day="Friday", Next_Collection_Date=1798156800000,
                            Forward_Collection_Date=1798761600000), 0, now, now)
    assert row["listed_forward"]["relative_to_today"] == "past"
    result = audit_skill(Path(__file__).resolve().parents[1])
    if result["ok"]:
        smoke_test.fixtures()
        result["checks"].append("hobart_fixtures")
    print(json.dumps(result))
    sys.exit(0 if result["ok"] else 1)
