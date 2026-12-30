#!/usr/bin/env python3
"""Offline command and source contracts."""
from contextlib import redirect_stdout
from io import StringIO
import json
import sys
from pathlib import Path
from unittest.mock import patch

import cli
import smoke_test

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import audit_skill  # noqa: E402


def check_empty():
    empty = (Path(__file__).parents[1] / "tests/fixtures/empty.json").read_bytes()
    info = dict(records_count=0, publisher=cli.OWNER, data_processed="2026-11-23T23:42:13+00:00")
    catalog = dict(dataset_id=cli.SLUG, metas={"default": info})
    args = ["--name", "sweet"]

    def reply(url, **kwargs):
        raw = json.dumps(catalog).encode() if url == cli.URL else empty
        return raw, "application/json", url.replace("?", "/?").replace("%2C", ",")

    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=reply):
        for flags in ([], ["--json"]):
            with redirect_stdout(StringIO()) as out:
                assert cli.main(args + flags) == 0, out.getvalue()
            assert "None listed" in out.getvalue()
            if flags:
                assert json.loads(out.getvalue())["results"] == []
        assert smoke_test.run("--zone", "Moolap Plains")[0] == 0
        assert smoke_test.run(*args, "--offset", "1")[0] == 2
        for key, value in (("error", "unavailable"), ("data_visible", False), ("data_visible", "false"),
                           ("status", "maintenance"), ("has_records", True)):
            with patch.dict(catalog, {key: value}):
                assert smoke_test.run(*args)[0] == 6
    first = reply(cli.URL)
    conflicting = first[0].replace(b'"records_count": 0', b'"records_count": 295, "records_count": 0')
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(conflicting, "application/json", cli.URL)):
        assert smoke_test.run(*args)[0] == 6
    with patch.object(cli, "fetch", side_effect=[catalog, {"error": "unavailable"}]):
        assert smoke_test.run(*args)[0] == 6
    for final in (cli.URL, cli.URL + "/exports/json", cli.URL + "/exports/json?select=zone"):
        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=[first, (empty, "application/json", final)]):
            assert smoke_test.run(*args)[0] == 6


def check_details():
    a, b = json.loads((Path(__file__).parents[1] / "tests/fixtures/source-sample.json").read_text())
    a.update(place_to_plant=["Nature strip zone A"], category_plant_type_detail="Ground cover",
             height_x_width_as_listed="Prostrate x 2m")
    b.update(category_plant_type="Tree", place_to_plant=["Nature strip zone A"])

    def run(records, *args):
        info = dict(records_count=len(records), publisher=cli.OWNER, data_processed="2026-11-23T23:42:13+00:00")
        catalog = dict(dataset_id=cli.SLUG, metas={"default": info})
        with patch.object(cli, "MIN_PLANTS", 2), patch.object(cli, "fetch", side_effect=[catalog, records]) as get:
            result = smoke_test.run(*args)
            assert get.call_count == 2, result
            for key in ("place_to_plant", "category_plant_type_detail", "height_x_width_as_listed"):
                assert key in get.call_args.args[0]
            return result

    code, data = run([a, b], "--type", "“Shrūb”", "--place", "Nature–strip zone A")
    assert code == 0 and data["results"] == [a]
    assert "differ" in data["meta"]["warning"]
    with redirect_stdout(StringIO()) as out:
        cli.display(data["results"], data["meta"])
    assert all(value in out.getvalue() for value in ("Ground cover", "Prostrate x 2m", "Nature strip zone A"))
    assert run([a, b], "--place", "nature strip")[0] == 2
    assert run([a, b], "--type", "ground cover")[0] == 2
    for bad, names in (([{}], ["record 2"]), ([dict(b, characteristics="lost")], [b["botanical_name"]]),
                       ([b, b], [b["botanical_name"]] * 2),
                       ([b, dict(b, zone=None)], [b["botanical_name"]] * 2),
                       ([dict(b, zone=None), b], [b["botanical_name"]] * 2)):
        code, data = run([a] + bad, "--name", "marsh")
        m = data["meta"]
        assert not code and data["results"] == [a] and m["partial"] and m["total_count"] == 1
        assert m["skipped_count"] == len(names) and m["skipped"] == names and m["catalogue_rows"] == 1 + len(names)
        assert run([a] + bad, "--name", "sweet")[0] == 6


if __name__ == "__main__":
    check_details()
    check_empty()
    assert not cli.age_warning(366)
    assert "This plant dataset is over 366 days old" in cli.age_warning(367)
    assert cli.plain("Hawke’s Bay – Café") == cli.plain("Hawkes Bay - Cafe")
    assert cli.plain(" ’ ") == ""
    result = audit_skill(Path(__file__).resolve().parents[1])
    if result["ok"]:
        smoke_test.fixtures()
        result["checks"].append("sample_fixtures")
    print(json.dumps(result))
    sys.exit(0 if result["ok"] else 1)
