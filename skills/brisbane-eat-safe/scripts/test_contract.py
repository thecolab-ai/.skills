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
    from contextlib import redirect_stdout
    import io
    from unittest.mock import patch
    empty = json.loads((Path(__file__).parents[1] / "tests/fixtures/empty.json").read_text())
    meta = {"metas": {"default": {"records_count": 0, "data_processed": "2026-12-22T20:23:26+00:00"}}}
    for flags in (["--json"], []):
        args = ['--name', 'Woolworths'] + flags
        out = io.StringIO()
        with (patch.object(cli, "fetch", side_effect=[meta, empty]),
              redirect_stdout(out)):
            assert cli.main(args) == 0, out.getvalue()
        text = out.getvalue()
        if flags:
            data = json.loads(text)
            assert data["results"] == [] and data["meta"]["source_url"]
        assert "No permits listed" in text


def check_redirects():
    import cli
    from unittest.mock import patch
    from unittest import TestCase

    url = cli.arguments(["--name", "Unknown"])[1]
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
    with patch.object(cli, "fetch") as fetch:
        assert smoke_test.run("--name", "&nbsp;")[0] == 2
        fetch.assert_not_called()
    a, b = sample["results"]
    catalog = {"metas": {"default": {"records_count": 2, "data_processed": "2026-12-22T20:23:26Z"}}}
    good = dict(a, business_address_suburb="South Brisbane", business_address_line_1="O'Neil Centre",
                business_address_line_2="15 North Street")
    query = ["--address", "O’Neil–Centre", "--suburb", "Sōuth\u00a0Brisbane"]
    for address in ("north street", "O’Neil–Centre"):
        with patch.object(cli, "fetch", side_effect=[catalog, [good, b]]):
            code, data = smoke_test.run("--address", address)
            assert code == 0 and data["meta"]["total_count"] == 1 and data["results"][0]["published_stars"] == 4
    for bad in (None, {}, dict(good, eat_safe_rating="0"), dict(good, permit_name="changed"),
                dict(good, business_name=None)):
        with patch.object(cli, "fetch", side_effect=[catalog, [bad, good]]):
            code, data = smoke_test.run(*query, "--limit", "1")
            assert code == 0 and data["meta"]["skipped_count"] == 1 and data["meta"]["partial"]
            assert "row 1" in data["meta"]["skipped"][0] and data["meta"]["next_offset"] is None
            assert data["results"][0]["address_lines"] == ["O'Neil Centre", "15 North Street"]
    bad = dict(good, business_name="Other", eat_safe_rating="9")
    with patch.object(cli, "fetch", side_effect=[catalog, [bad, good]]), redirect_stdout(io.StringIO()) as out:
        assert cli.main(query) == 0 and "Other" in out.getvalue() and "Skipped 1" in out.getvalue()
    with patch.object(cli, "fetch", side_effect=[catalog, [bad, b]]):
        assert smoke_test.run(*query)[0] == 6

if __name__ == "__main__":
    check_answers()
    check_redirects()
    check_empty()
    from cli import plain
    assert plain("Hawke’s Bay – Café") == plain("Hawkes Bay-cafe") == "hawkes bay cafe"
    assert not plain(" ’ ")
    result = audit_skill(Path(__file__).resolve().parents[1])
    if result["ok"]:
        assert "Stale" in smoke_test.fixtures()["meta"]["warning"]
        result["checks"].append("permit_fixtures")
    print(json.dumps(result))
    sys.exit(0 if result["ok"] else 1)
