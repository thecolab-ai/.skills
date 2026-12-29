#!/usr/bin/env python3
"""Offline command and source contracts."""
import json
import sys
from pathlib import Path

import smoke_test

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import audit_skill  # noqa: E402


def check_empty():
    import cli
    import io
    from contextlib import redirect_stdout
    from unittest.mock import patch

    empty = (Path(__file__).parents[1] / "tests/fixtures/empty.json").read_bytes()
    info = dict(publisher=cli.OWNER, data_processed="2026-12-20T16:11:47+00:00", license="CC BY 4.0")
    catalog = dict(dataset_id=cli.INVENTORY, metas={"default": info})
    args = ["--id", "2147483647"]

    def reply(url, **kwargs):
        if url == cli.URL:
            return json.dumps(catalog).encode(), "application/json", url
        base, query = url.split("?")
        final = base + "/?" + "&".join(reversed(query.replace("+", "%20").split("&")))
        return empty, "application/json", final

    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=reply):
        for flags in (["--json"], []):
            with redirect_stdout(io.StringIO()) as out:
                assert cli.main(args + flags) == 0, out.getvalue()
            if flags:
                data = json.loads(out.getvalue())
                assert data["results"] == [] and data["meta"]["source_url"]
            assert "listed" in out.getvalue()
        assert smoke_test.run(*args, "--offset", "1")[0] == 2
        for key, value in (("data_visible", "false"), ("status", "maintenance")):
            with patch.dict(catalog, {key: value}):
                assert smoke_test.run(*args)[0] == 6
    page = json.loads(empty)
    for bad in (dict(page, links={"next": "page2"}), dict(page, error="unavailable"),
                dict(page, status="maintenance"), dict(page, total_count=1)):
        with patch.object(cli, "fetch", side_effect=[catalog, bad]):
            assert smoke_test.run(*args)[0] == 6
    url = cli.URL + "/records?" + cli.urlencode(cli.parameters(cli.arguments(args)))
    for raw in (b"", b'{"total_count":9,"total_count":0,"results":[]}'):
        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=[reply(cli.URL), (raw, "application/json", url)]):
            assert smoke_test.run(*args)[0] == 6
    for final in (url.split("?")[0], url.replace(args[1], "1"), url.replace("offset=0", "offset=1"),
                  url.replace(cli.INVENTORY, cli.REMOVED), url + "&where="):
        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=[reply(cli.URL), (empty, "application/json", final)]):
            assert smoke_test.run(*args)[0] == 6


def check_tree_answers():
    import cli
    import io
    from contextlib import redirect_stdout
    from unittest.mock import patch

    sample = json.loads((Path(__file__).parents[1] / "tests/fixtures/source-sample.json").read_text())
    first, second = sample["results"]
    info = dict(publisher=cli.OWNER, data_processed="2026-12-20T16:11:47+00:00", license="CC BY 3")
    catalog = dict(dataset_id=cli.INVENTORY, metas={"default": info})

    def run(args, page, *labels, code=0):
        with patch.object(cli, "fetch", side_effect=[catalog, *labels, page]) as fetch:
            status, data = smoke_test.run(*args)
        assert status == code, data
        url = fetch.call_args.args[0]
        where = cli.parse_qs(cli.urlsplit(url).query)["where"][0]
        return data, where

    query = ["--genus", "‘Eūcalyptus’", "--limit", "2"]
    data, where = run(query, dict(sample, total_count=37182))
    assert 'genus="EUCALYPTUS"' in where
    assert data["meta"]["window_limited"] and data["meta"]["next_offset"] == 2
    assert data["results"][0]["address"] is None
    assert data["results"][1]["address"] == "154-160 Little Malop Street"
    assert data["results"][1]["structure"] == "Fair"
    data, _ = run(query + ["--offset", "9998"], dict(sample, total_count=37182))
    assert data["meta"]["next_offset"] is None and not data["meta"]["paging_finished"]
    assert "10,000" in data["meta"]["warning"]
    with redirect_stdout(io.StringIO()) as out:
        cli.display(data["results"], data["meta"])
    assert "next window limit" in out.getvalue() and "structure Fair" in out.getvalue()
    assert "154-160 Little Malop Street" in out.getvalue()

    row = dict(first, common="CUT-LEAF BANKSIA", suburb="OCEAN GROVE", genus="BANKSIA")
    labels = [dict(common="CUT-LEAF BANKSIA", n=4), dict(common="OTHER", n=1)]
    args = ["--common", "Cut–Leaf Banksia", "--suburb", "“Ōcean—Grove”"]
    data, where = run(args, dict(total_count=1, results=[row]), labels)
    assert 'common in ("CUT-LEAF BANKSIA")' in where and 'suburb="OCEAN GROVE"' in where
    assert data["results"][0]["common"] == row["common"]
    run(args, dict(total_count=1, results=[dict(row, common="OTHER")]), labels, code=6)
    run(args, sample, [], code=6)
    mixed = dict(first, genus="NATIVES - MIXED")
    _, where = run(["--genus", "Natives–Mixed"], dict(total_count=1, results=[mixed]),
                   [dict(genus=mixed["genus"], n=1)])
    assert 'genus in ("NATIVES - MIXED")' in where

    for bad in ({}, dict(first, tree_id=float("nan")), dict(first, plant_year="yesterday"),
                dict(first, geo_point_2d={"lat": 0})):
        data, _ = run(query + ["--format", "geojson"], dict(sample, results=[bad, second]))
        assert data["meta"]["skipped_count"] == 1 and data["meta"]["next_offset"] == 2
        assert data["meta"]["skipped"][0]["name"] == bad.get("common", "Row 1")
        json.dumps(data, allow_nan=False)
        assert data["features"][0]["properties"]["tree_id"] == 453
    run(query, dict(sample, results=[{}, {}]), code=6)
    run(query, dict(sample, results=[dict(first, genus="BANKSIA"), second]), code=6)
    # A bad year must not hide a dropped filter or a repeated removal record.
    run(query, dict(sample, results=[dict(first, genus="BANKSIA", plant_year="bad"), second]), code=6)
    removed = dict(first, objectid=123, edit_date="2025", arch_descr=None)
    page = dict(total_count=2, results=[removed, dict(removed, edit_date="bad")])
    with patch.object(cli, "fetch", side_effect=[dict(catalog, dataset_id=cli.REMOVED), page]):
        assert smoke_test.run("--removed", "--id", str(first["tree_id"]))[0] == 6


if __name__ == "__main__":
    check_tree_answers()
    check_empty()
    import cli
    assert not cli.age_warning(90)
    assert "The tree layer is over 90 days old" in cli.age_warning(91)
    result = audit_skill(Path(__file__).resolve().parents[1])
    if result["ok"]:
        smoke_test.fixtures()
        result["checks"].append("sample_fixtures")
    print(json.dumps(result))
    sys.exit(0 if result["ok"] else 1)
