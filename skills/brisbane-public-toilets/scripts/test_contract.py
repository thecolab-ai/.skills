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

    page = json.loads((Path(__file__).parents[1] / "tests/fixtures/empty.json").read_text())
    info = dict(publisher=cli.OWNER, data_processed="2026-12-20T16:11:47+00:00", license="CC BY 4.0")
    catalog = dict(metas={"default": info})
    assert cli.arguments(["--suburb", "Ma\u0304ngere"])[1] == cli.arguments(["--suburb", "Māngere"])[1]
    for flags in (["--json"], []):
        with redirect_stdout(io.StringIO()) as out, \
                patch.object(cli, "fetch", side_effect=[catalog, page]):
            assert cli.main(["--suburb", "Unknown"] + flags) == 0, out.getvalue()
        if flags:
            data = json.loads(out.getvalue())
            assert data["results"] == [] and data["meta"]["source_url"]
        assert "listed" in out.getvalue()
    for bad in (dict(page, links={"next": "page2"}), dict(page, error="unavailable"), dict(page, status="offline")):
        with patch.object(cli, "fetch", side_effect=[catalog, bad]):
            assert smoke_test.run("--suburb", "Unknown")[0] == 6
    with patch.object(cli, "fetch", side_effect=[catalog, page]):
        assert smoke_test.run("--suburb", "Unknown", "--offset", "1")[0] == 2


def check_redirects():
    import cli
    from unittest.mock import patch
    from unittest import TestCase

    url = cli.arguments(["--suburb", "Unknown"])[1]
    body = (Path(__file__).parents[1] / "tests/fixtures/empty.json").read_bytes()
    with patch.object(cli.nzfetch, "fetch_bytes") as get:
        get.return_value = body, "application/json", url.replace("?", "/?").replace("+", "%20")
        assert cli.fetch(url) == json.loads(body)
        get.return_value = body, "application/json", url.partition("?")[0]
        with TestCase().assertRaisesRegex(ValueError, "Redirect"):
            cli.fetch(url)


def check_answers():
    import cli
    import io
    from contextlib import redirect_stdout
    from unittest.mock import patch

    sample = json.loads((Path(__file__).parents[1] / "tests/fixtures/source-sample.json").read_text())
    from urllib.parse import parse_qs, urlsplit
    catalog = dict(metas={"default": {"data_processed": "2026-12-22T22:03:38Z"}})
    good = dict(sample["results"][0], name="Boat ramp", town="Mount Coot-tha", dumppoint="True",
                dpwashout="False", dpafterhours="True", dumppointnote="At gate",
                accessible="False", male="False", female="False")
    query = ["--suburb", "“Mōunt  Coot–tha”", "--limit", "2"]
    for bad in (None, {}, dict(good, name="West", keyrequired="N"), good):
        page = dict(total_count=4, results=[good, bad])
        with patch.object(cli, "fetch", side_effect=[catalog, page]) as fetch:
            code, result = smoke_test.run(*query)
            assert code == 0 and result["meta"]["next_offset"] == 2 and result["meta"]["returned"] == 1
            assert parse_qs(urlsplit(fetch.call_args.args[0]).query)["where"] == ['lower(town)="mount coot-tha"']
            assert result["meta"]["skipped_count"] == 1 and "row 2" in result["meta"]["skipped"][0]
            if bad:
                assert bad["name"] in result["meta"]["skipped"][0]
            assert "Boat ramp" in result["meta"]["warning"] and "no toilet type" in result["meta"]["warning"]
            item = result["results"][0]
            assert item["dumppoint"] and not item["dpwashout"] and item["dpafterhours"]
            assert item["dumppointnote"] == "At gate"
    # QUT B Block has Changing Places and no listed toilet type or dump point.
    change = dict(good, name="QUT, B Block", town="Kelvin Grove", changingplaces="True",
                  adultchange="True", dumppoint="False", dumppointnote=None)
    with patch.object(cli, "fetch", side_effect=[catalog, dict(sample, results=[change])]):
        code, result = smoke_test.run("--suburb", "Kelvin Grove", "--changing-places")
        warning = result["meta"]["warning"]
        assert code == 0 and result["results"][0]["changingplaces"]
        assert "QUT, B Block" in warning and "no toilet type" in warning and "dump point" not in warning
    other = dict(good, changingplaces="True", byosling="True", accessible="True", lhtransfer="True")
    with patch.object(cli, "fetch", side_effect=[catalog, dict(page, results=[other, {}])]), redirect_stdout(io.StringIO()) as out:
        assert cli.main(query) == 0 and "byosling yes" in out.getvalue() and "lhtransfer yes" in out.getvalue()
        assert "At gate" in out.getvalue() and "Skipped 1" in out.getvalue() and "no toilet type" not in out.getvalue()
    for broken in (dict(page, status="offline"), dict(page, results=[good, dict(good, town="Wrong")])):
        with patch.object(cli, "fetch", side_effect=[catalog, broken]):
            assert smoke_test.run(*query)[0] == 6

if __name__ == "__main__":
    check_answers()
    check_redirects()
    check_empty()
    result = audit_skill(Path(__file__).resolve().parents[1])
    if result["ok"]:
        assert "Stale" in smoke_test.fixtures()["meta"]["warning"]
        result["checks"].append("toilet_fixtures")
    print(json.dumps(result))
    sys.exit(0 if result["ok"] else 1)
