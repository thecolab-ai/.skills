#!/usr/bin/env python3
"""Offline command and source contracts."""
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
ZERO = json.loads((FIXTURES / "empty-count.json").read_text())


def check_empty_results():
    layer = {"editingInfo": {"dataLastEditDate": 1796598450733}}
    responses = [layer, ZERO, EMPTY]
    for bad in ({"features": []}, dict(EMPTY, nextPage=2), dict(EMPTY, spatialReference={"wkid": 3857})):
        with patch.object(cli, "fetch_json", side_effect=[layer, ZERO, bad]):
            assert smoke_test.run("--asset", "ZZXQ")[0] == 6
    for flags in (["--json"], []):
        with patch.object(cli, "fetch_json", side_effect=responses), redirect_stdout(io.StringIO()) as out:
            assert cli.main(["--suburb", "Kaleen", *flags]) == 0
        if flags:
            data = json.loads(out.getvalue())
            assert data["results"] == []
            assert data["meta"]["source_url"] and data["meta"]["retrieved_at"]
        assert "No matching trees listed" in out.getvalue()


def check_redirects():
    layer = cli.URL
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


def check_spelling_and_missing_ids():
    source = json.loads((FIXTURES / "source-sample.json").read_text())
    first = source["features"][0]
    layer = {"editingInfo": {"dataLastEditDate": 1796598450733}}
    details = dict(ADDRESS="Example", OWNERSHIP="City", MAINTAINED_BY="Depot",
                   REGISTERED_TREE="NOT REGISTERED", HERITAGE_LISTED="HERITAGE LISTED")
    for term, location in [("O’Keefe", "OKEEFE"), ("Okeefe", "O'KEEFE"), ("Tenisōn–Woods", "TENISON-WOODS"),
                           ("Private Road – Majura", "PRIVATE ROAD - MAJURA")]:
        args = cli.arguments(["--suburb", "O’Connor", "--location", term])
        where = cli.filters(args)["where"]
        assert "O''CONNOR" in where
        if location in ("OKEEFE", "O'KEEFE"):
            assert "OKEEFE" in where and "O[''’]KEEFE" in where
        else:
            assert location.replace(" ", "-") in where.replace("[ ‐‑‒–—―−-]", "-")
        attrs = dict(first["attributes"], SUBURB="O'CONNOR", LOCATION=location, **details)
        page = dict(source, features=[dict(first, attributes=attrs), dict(attributes={"ASSET_ID": "TREE78"}), None])
        with patch.object(cli, "fetch", side_effect=[layer, {"count": 3}, page]):
            rows, m = cli.lookup(args)
        assert len(rows) == 1 and all(rows[0][key.lower()] == val for key, val in details.items())
        assert m["skipped_count"] == 2 and m["skipped"] == ["row 2 (TREE78)", "row 3"]
        assert m["unreadable_records"] and m["partial"]
        with redirect_stdout(io.StringIO()) as out:
            cli.display(rows, m)
        assert "Skipped 2" in out.getvalue() and "TREE78" in out.getvalue() and "maintained by Depot" in out.getvalue()
    quoted = cli.arguments(["--location", "‘Shannon’"])
    assert "LIKE '%SHANNON%'" in cli.filters(quoted)["where"]
    for location in ("Mulgara Loop Urban Pond 'Central'", "O'Reilly Place,O'Reilly Street"):
        args = cli.arguments(["--location", location])
        where = cli.filters(args)["where"].replace("[ ‐‑‒–—―−-]", " ")
        assert location.upper().replace("'", "''") in where, where
    assert cli.arguments(["--suburb", "OMalley"]).suburb == "O'MALLEY"
    assert cli.arguments(["--asset", "tree–1206"]).asset == "TREE1206"


if __name__ == "__main__":
    check_redirects()
    check_spelling_and_missing_ids()
    for status, expected in ((503, 5), (403, 4), (400, 6)):
        with patch.object(cli, "fetch_json", return_value={"error": {"code": status}}):
            assert smoke_test.run("--asset", "TREE1206")[0] == expected, status
    check_empty_results()
    assert "Stale" in cli.age_warning(367) and not cli.age_warning(366)
    result = audit_skill(Path(__file__).resolve().parents[1])
    if result["ok"]:
        smoke_test.fixtures()
        result["checks"].append("act_tree_fixtures")
    print(json.dumps(result))
    sys.exit(0 if result["ok"] else 1)
