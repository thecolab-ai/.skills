#!/usr/bin/env python3
"""Check tree records, missing pins and paging."""
import io
import json
from contextlib import redirect_stdout
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

import cli


def run(*args):
    with redirect_stdout(io.StringIO()) as output:
        code = cli.main([*args, "--json"])
    data = json.loads(output.getvalue())
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"].startswith(cli.BASE)
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return code, data


def fixtures():
    page = json.loads((Path(__file__).parents[1] / "tests/fixtures/source-sample.json").read_text())
    info = dict(publisher=cli.OWNER, data_processed="2026-12-20T16:11:47+00:00", license="CC BY 3")
    catalog = dict(dataset_id=cli.INVENTORY, metas={"default": info})
    query = ("--suburb", "Geelong", "--genus", "eucalyptus", "--limit", "2")
    with patch.object(cli, "datetime", wraps=datetime) as clock, patch.object(cli, "fetch") as fetch:
        clock.now.return_value = datetime(2026, 12, 23, tzinfo=timezone.utc)
        for args in ((), ("--id", "-2"), ("--genus", 'a"'), ("--bbox", "144,-38,nan,-37"), (*query, "--offset", "-1")):
            assert run(*args)[0] == 2
        fetch.assert_not_called()
        fetch.side_effect = [catalog, page]
        code, result = run(*query)
        assert not code and result["meta"]["next_offset"] == 2 and result["meta"]["total_count"] == 111
        assert result["results"][0]["plant_year"] is None and result["results"][1]["tree_id"] == 453
        a, b = page["results"]
        fetch.side_effect = [catalog, dict(page, results=[a])]
        assert run(*query, "--offset", "110")[1]["meta"]["paging_finished"]
        fetch.side_effect = [catalog, dict(total_count=0, results=[])]
        assert run("--suburb", "unknown")[0] == 0
        for rows in ([a], [{}, {}], [dict(a, suburb="X"), b], [a, dict(b, unittype="NOTREE")]):
            fetch.side_effect = [catalog, dict(page, results=rows)]
            assert run(*query)[0] == 6
        removed = [dict(r, tree_id=123, objectid=i, edit_date="2025", arch_descr=None)
                   for i, r in enumerate([a, b], 1)]
        removed[0]["geo_point_2d"] = None
        fetch.side_effect = [dict(catalog, dataset_id=cli.REMOVED), dict(total_count=2, results=removed)]
        code, data = run("--removed", "--id", "123", "--format", "geojson")
        assert not code and data["features"][0]["geometry"] is None
        assert data["features"][1]["properties"]["edit_year"] == "2025"
        clock.now.return_value = datetime(2027, 5, 1, tzinfo=timezone.utc)
        fetch.side_effect = [catalog, page]
        assert "90 days" in run(*query)[1]["meta"]["warning"]
        for error, expected in ((cli.nzfetch.Blocked("403"), 4), (cli.nzfetch.FetchError("timeout"), 5),
                                (cli.nzfetch.UnexpectedReply("bad JSON"), 6)):
            fetch.side_effect = error
            assert run(*query)[0] == expected
        fetch.side_effect = cli.nzfetch.RateLimited("HTTP 429", retry_after="60")
        code, result = run(*query)
        assert code == 4 and result["error"]["retry_after"] == "60"


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture tree fields, dates, coverage and failures")
    code, data = run("--suburb", "Geelong", "--limit", "2")
    if code in (4, 5):
        print("[SKIP] live", data["error"]["message"])
    else:
        assert code == 0 and data["results"][0]["suburb"] == "GEELONG"
        print("[PASS] live tree inventory", data["meta"]["latest_data"])
