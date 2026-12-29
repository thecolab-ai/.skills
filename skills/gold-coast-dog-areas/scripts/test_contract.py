#!/usr/bin/env python3
"""Offline command and source contracts."""
import io
from contextlib import redirect_stdout
from unittest.mock import patch
import json
import sys
from pathlib import Path

import smoke_test

ROOT = Path(__file__).parents[1] / "tests/fixtures"

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import audit_skill  # noqa: E402


if __name__ == "__main__":
    from smoke_test import Path, datetime, patch, run, json, cli
    for status, expected in ((429, 4), (403, 4), (503, 5)):
        error = {"error": {"code": status}}
        with patch.object(cli, "arcgis_json", return_value=error):
            assert run("--name", "Lions")[0] == expected
    sample = json.loads((Path(__file__).parents[1] / "tests/fixtures/source-sample.json").read_text())
    meta = {"editingInfo": {"dataLastEditDate": 1797699996894}}
    rows = sample["features"]

    def query(features, name):
        replies = [meta, {"count": len(features)}, {"features": features}]
        with patch.object(cli, "arcgis_json", side_effect=replies):
            return run("--name", name)

    lion = {"attributes": dict(rows[0]["attributes"], DOG_AREA_NAME="LIONS PARK (CARRARA)")}
    code, data = query([lion, *rows[1:]], "Līons Park Carrara")
    assert code == 0 and data["results"][0]["dog_area_name"] == "LIONS PARK (CARRARA)"
    assert query(rows, "...")[0] == 2
    for edit in ({"DOG_AREA_TYPE": "Unknown"}, {"FULLY_FENCED": "?"}, {"OBJECTID": []}):
        bad = {"attributes": dict(rows[1]["attributes"], **edit)}
        features = [rows[0], bad, *rows[2:]]
        code, data = query(features, "Harry Bond")
        assert code == 0 and len(data["results"]) == 2
        assert data["meta"]["partial"] and data["meta"]["skipped_count"] == 1
        assert "BROADWATER" in data["meta"]["warning"]
        assert query(features, "Broadwater")[0] == 6
    code, data = query([rows[0], *rows[:-1]], "Harry Bond")
    assert code == 0 and data["meta"]["skipped_count"] == 2
    assert "DUX OVAL" in data["meta"]["warning"] and len(data["results"]) == 1
    assert query([rows[0], *rows[:-1]], "Dux Oval")[0] == 6
    assert query(rows[2:], "Harry Bond")[0] == 6
    replies = [meta, {"count": 5}, {"features": [*rows[:-1], {}]}]
    with patch.object(cli, "arcgis_json", side_effect=replies), redirect_stdout(io.StringIO()) as out:
        assert cli.main(["--name", "Harry Bond"]) == 0
    assert "Verified 1" in out.getvalue() and "Skipped 1" in out.getvalue()
    count = json.loads((ROOT / "empty-count.json").read_text())
    features = json.loads((ROOT / "empty-features.json").read_text())
    for flags in (["--json"], []):
        args = ["--name", "arry bond"] + flags
        with patch.object(cli, "arcgis_json", side_effect=[meta, count, features]), redirect_stdout(io.StringIO()) as out:
            assert cli.main(args) == 0, out.getvalue()
        assert "No dog areas listed" in out.getvalue(), out.getvalue()
        if flags:
            data = json.loads(out.getvalue())
            assert data["results"] == []
            assert data["meta"]["source_url"] and data["meta"]["retrieved_at"]
    for bad in (sample, {"features": []}, {}, dict(features, message="maintenance"),
                dict(features, exceededTransferLimit=True)):
        with patch.object(cli, "arcgis_json", side_effect=[meta, count, bad]):
            assert run("--name", "arry bond")[0] == 6

    def reply(url, **options):
        data = count if "returnCountOnly" in url else features if "outFields" in url else meta
        final = url.replace("?", "/?").replace("%3D", "=")
        if "where=" in url and drop:
            final = url.split("?")[0]
        return json.dumps(data).encode(), "application/json", final

    for drop in (False, True):
        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=reply):
            assert run("--name", "arry bond")[0] == (6 if drop else 0)
    with patch.object(cli, "datetime", wraps=datetime) as clock, patch.object(cli, "arcgis_json") as fetch:
        clock.now.return_value = datetime.fromisoformat("2028-12-23T09:00:00+00:00")
        fetch.side_effect = [{"editingInfo": {"dataLastEditDate": 1797699996894}}, {"count": 5}, sample]
        assert "over 60 days" in run("--name", "arry bond")[1]["meta"]["warning"]
    import cli
    assert cli.plain("Hawke’s  Bāy 2026–27") == cli.plain("Hawke's Bay 2026-27") == "hawkes bay 2026 27"
    assert cli.plain(" ’ ") == ""
    result = audit_skill(Path(__file__).resolve().parents[1])
    if result["ok"]:
        smoke_test.fixtures()
        result["checks"].append("gold_coast_dog_area_fixtures")
    print(json.dumps(result))
    sys.exit(0 if result["ok"] else 1)
