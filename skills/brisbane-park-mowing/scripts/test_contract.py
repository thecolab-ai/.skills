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

    empty = json.loads((Path(__file__).parents[1] / "tests/fixtures/empty.json").read_text())
    for bad in (dict(empty, next="page2"), dict(empty, error="unavailable"), dict(empty, total_count=1)):
        with patch.object(cli, "fetch_json", return_value=bad):
            assert smoke_test.run("--park", "unknown")[0] == 6
    from urllib.parse import parse_qs, urlsplit
    for name in ("Māngere", "Ma\u0304ngere"):
        with patch.object(cli, "fetch_json", return_value=empty) as get:
            assert smoke_test.run("--suburb", name)[0] == 0
            assert parse_qs(urlsplit(get.call_args.args[0]).query)["where"] == ['suburb="MANGERE"']
    for flags in ([], ["--json"]):
        with patch.object(cli, "fetch_json", return_value=empty), redirect_stdout(io.StringIO()) as out:
            assert cli.main(["--park", "unknown", *flags]) == 0, out.getvalue()
        assert "None listed" in out.getvalue()
        if flags:
            data = json.loads(out.getvalue())
            assert data["results"] == []
            assert data["meta"]["source_url"] and data["meta"]["retrieved_at"]


def check_redirects():
    import cli
    from unittest.mock import patch
    from unittest import TestCase

    url = cli.URL + '/records?where=suburb%3D%22UNKNOWN%22&limit=20&offset=0'
    body = (Path(__file__).parents[1] / "tests/fixtures/empty.json").read_bytes()
    with patch.object(cli.nzfetch, "fetch_bytes") as get:
        get.return_value = body, "application/json", url.replace("?", "/?").replace("+", "%20")
        assert cli.fetch_json(url) == json.loads(body)
        get.return_value = body, "application/json", url.partition("?")[0]
        with TestCase().assertRaisesRegex(ValueError, "Redirect"):
            cli.fetch_json(url)


def check_answers():
    import cli
    import io
    from contextlib import redirect_stdout
    from unittest.mock import patch

    sample = json.loads((Path(__file__).parents[1] / "tests/fixtures/source-sample.json").read_text())
    from urllib.parse import parse_qs, urlsplit
    a, b = sample["results"]
    park = "BOWIE'S FLAT PARK"
    good = dict(a, park_name=park, locationofgrasscutting=park, siteissues=["Wet areas"],
                safetyissues=["People on site"], workplannedorunplanned="Unplanned",
                reasonforunplannedwork="Wet Weather - unserviceable area")
    bad = dict(b, park_name=park, locationofgrasscutting="East", percentserviced=101)
    page = dict(sample, results=[bad, good])
    query = ["--park", "Bōwie’s  Flat–Park", "--limit", "2"]
    with patch.object(cli, "fetch_json", return_value=page) as fetch:
        code, result = smoke_test.run(*query)
        assert code == 0 and result["meta"]["next_offset"] == 2 and result["meta"]["returned"] == 1
        assert result["meta"]["skipped_count"] == 1 and "East" in result["meta"]["skipped"][0]
        params = parse_qs(urlsplit(fetch.call_args.args[0]).query)
        assert "siteissues" in params["select"][0] and "BOWIE'S FLAT-PARK" in params["where"][0]
        item = result["results"][0]
        assert item["site_issues"] == ["Wet areas"] and item["safety_issues"] == ["People on site"]
        assert item["work_status"] == "Unplanned" and item["unplanned_reason"] == good["reasonforunplannedwork"]
    with patch.object(cli, "fetch_json", return_value=page), redirect_stdout(io.StringIO()) as out:
        assert cli.main(query) == 0 and "Wet areas" in out.getvalue() and "Skipped 1" in out.getvalue()
    empty = dict(total_count=0, results=[])
    index = [dict(park_name=None, locationofgrasscutting=park)]
    with patch.object(cli, "fetch_json", side_effect=[empty, index, page]) as fetch:
        assert smoke_test.run("--park", "Bowies Flat Park", "--limit", "2")[0] == 0
        assert park in parse_qs(urlsplit(fetch.call_args.args[0]).query)["where"][0]
    with patch.object(cli, "fetch_json", side_effect=[empty, [dict(park_name="West"), *index], page]):
        code, result = smoke_test.run("--park", "Bowies–Flat–Park", "--limit", "2")
        assert code == 0 and result["meta"]["skipped_count"] == 2 and result["meta"]["next_offset"] == 2
        assert "West" in result["meta"]["warning"]
    with patch.object(cli, "fetch_json", return_value=dict(page, results=[dict(bad, locationofgrasscutting=None), good])):
        assert park in smoke_test.run(*query)[1]["meta"]["skipped"][0]
    for replies in ([empty, {"error": "offline"}], [empty, []], [empty, index, empty]):
        with patch.object(cli, "fetch_json", side_effect=replies):
            assert smoke_test.run("--park", "Bowies Flat Park")[0] == 6
    with patch.object(cli, "fetch_json", side_effect=[empty, index]):
        assert smoke_test.run("--park", park)[0] == 6
    with patch.object(cli, "fetch_json", side_effect=[empty, index]):
        assert smoke_test.run("--park", "Unknown Park")[0] == 0
    with patch.object(cli, "fetch_json", return_value=dict(page, error="offline")):
        assert smoke_test.run(*query)[0] == 6
    assert cli.arguments(["--suburb", "Mōunt Coot–tha"]).term == "MOUNT COOT-THA"
    assert cli.arguments(["--park", "Mt Coot–tha Reserve"]).term == "MT COOT-THA RESERVE"

if __name__ == "__main__":
    check_answers()
    check_redirects()
    check_empty()
    result = audit_skill(Path(__file__).resolve().parents[1])
    if result["ok"]:
        assert "Stale" in smoke_test.fixtures()["meta"]["warning"]
        result["checks"].append("sample_fixtures")
    print(json.dumps(result))
    sys.exit(0 if result["ok"] else 1)
