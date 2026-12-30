#!/usr/bin/env python3
"""Offline command and source contracts."""
import json
import sys
from pathlib import Path

import smoke_test

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import audit_skill  # noqa: E402


def check_search():
    import cli
    from unittest.mock import patch
    sample = json.loads((Path(__file__).parents[1] / "tests/fixtures/source-sample.json").read_text())
    first, second = sample["results"]
    first["facilities"] += ", Outdoor 50m pool"
    second["facilities"] += ", Indoor 25m pool"
    meta = {"metas": {"default": {"records_count": 2}, "custom": {
        "last-updated-custom": "2026-11-26", "update-due-custom": "2027-09-24"}}}

    def names(*args):
        with patch.object(cli, "fetch", side_effect=[meta, sample]):
            code, data = smoke_test.run(*args)
        assert code == 0, data
        return [r["name"] for r in data["results"]]

    assert names("--facility", "Water—play", "--facility", "indoor") == [first["name"]]
    assert names("--search", "Mount Gravatt East") == [second["name"]]
    assert names("--search", "375 Hāmilton Rd.") == [first["name"]]
    for query in ("50 m", "50–metre", "50 metres"):
        assert names("--facility", query) == [first["name"]]
    with patch.object(cli, "fetch", side_effect=[meta, sample]):
        assert smoke_test.run("--facility", "5m")[0] == 2
    first["facilities"] += ", Heated 25 metre pool"
    second["facilities"] += ", Outdoor 50mm tiles, 12.5m pool"
    assert names("--facility", "metre pool") == [first["name"]]
    assert names("--facility", "50 metres") == [first["name"]]
    assert names("--facility", "Outdoor 50m") == [first["name"]]
    with patch.object(cli, "fetch", side_effect=[meta, sample]):
        assert smoke_test.run("--facility", "2.5 metres")[0] == 2
    assert names("--facility", "25m") == [first["name"], second["name"]]
    with patch.object(cli, "fetch", side_effect=[meta, dict(sample, error="offline")]):
        assert smoke_test.run("--search", "Chermside")[0] == 6
    with patch.object(cli, "fetch") as fetch:
        assert smoke_test.run("--facility", " ’ ", "--facility", "pool")[0] == 2
        fetch.assert_not_called()


def check_empty():
    import cli
    from contextlib import redirect_stdout
    import io
    from unittest.mock import patch
    sample = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())
    meta = {"metas": {"default": {"records_count": 0}, "custom": {
        "last-updated-custom": "2026-11-26", "update-due-custom": "2027-09-24"}}}
    empty = json.loads((Path(__file__).parents[1] / "tests/fixtures/empty.json").read_text())
    with patch.object(cli, "fetch", side_effect=[meta, dict(empty, error="offline")]):
        assert smoke_test.run("--search", "Chermside")[0] == 6
    for flags in (["--json"], []):
        args = ['--search', 'Chermside'] + flags
        out = io.StringIO()
        with (patch.object(cli, "fetch", side_effect=[meta, empty]),
              redirect_stdout(out)):
            assert cli.main(args) == 0, out.getvalue()
        text = out.getvalue()
        if flags:
            data = json.loads(text)
            assert data["results"] == [] and data["meta"]["source_url"]
        assert "No pools listed" in text
    meta["metas"]["default"]["records_count"] = 2
    with patch.object(cli, "fetch", side_effect=[meta, dict(sample, results=[sample["results"][0], {}])]):
        assert smoke_test.run("--search", "unknown")[0] == 6


def check_redirects():
    import cli
    from unittest.mock import patch
    from unittest import TestCase

    url = cli.URL + "/records?limit=100&order_by=name"
    body = (Path(__file__).parents[1] / "tests/fixtures/empty.json").read_bytes()
    with patch.object(cli.nzfetch, "fetch_bytes") as get:
        get.return_value = body, "application/json", url.replace("?", "/?").replace("+", "%20")
        assert cli.fetch(url) == json.loads(body)
        get.return_value = body, "application/json", url.partition("?")[0]
        with TestCase().assertRaisesRegex(ValueError, "Redirect"):
            cli.fetch(url)


if __name__ == "__main__":
    check_search()
    check_redirects()
    check_empty()
    from cli import plain
    assert plain("Hawke’s Bay – Café") == plain("Hawkes Bay-cafe") == "hawkes bay cafe"
    assert not plain(" ’ ")
    result = audit_skill(Path(__file__).resolve().parents[1])
    if result["ok"]:
        smoke_test.fixtures()
        result["checks"].append("pool_fixtures")
    print(json.dumps(result))
    sys.exit(0 if result["ok"] else 1)
