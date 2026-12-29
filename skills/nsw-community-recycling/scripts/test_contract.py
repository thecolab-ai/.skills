#!/usr/bin/env python3
"""Offline command and source contracts."""
import json
import sys
from pathlib import Path

from unittest.mock import patch

import cli
import smoke_test

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import audit_skill  # noqa: E402


def check_redirects():
    url = cli.URL
    alternate = url[:-1] if url.endswith("/") else url + "/"
    with patch.object(cli.nzfetch, "fetch_bytes") as fetch:
        fetch.return_value = (b"sample", "text/plain", alternate)
        assert cli.fetch_page(url) == "sample"
        for final in (url + "/other", url + "?page=2"):
            fetch.return_value = (b"sample", "text/plain", final)
            try:
                cli.fetch_page(url)
            except ValueError as exc:
                assert "Redirect" in str(exc)
            else:
                raise AssertionError("Accepted a different source")


def check_listings():
    import html
    from contextlib import redirect_stdout
    from io import StringIO

    first, other = json.loads((Path(__file__).parents[1] / "tests/fixtures/source-sample.json").read_text())
    directions = cli.urlsplit(cli.URL)._replace(netloc="maps.app.goo.gl", path="/Example123").geturl()
    first["get_directions"] = {"uri": directions}
    other["get_directions"] = {"uri": directions + "?other"}
    other["description"] = '<p>Not an Embedded Battery Site<br><a href="tel:0200000000">002 0000 0000</a></p>'

    def directory(*pins):
        return (f'<div data-crc-pins="{html.escape(json.dumps(pins))}"></div>'
                '<time datetime="2026-06-19">Updated 19 June 2026</time></html>')

    with patch.object(cli, "fetch_page", return_value=directory(first, other)) as get:
        for term in ("‘car–bāttery’", "gas bottle", "fire extinguisher", "aerosol", "household battery",
                     "smoke detector", "motor oil", "other oil"):
            assert smoke_test.run("--item", term)[1]["meta"]["total_count"] == 2
        for term in ("embedded battery", "embedded batteries", "Embedded Battery Site"):
            doc = smoke_test.run("--item", term, "--format", "geojson")[1]
            assert doc["meta"]["total_count"] == 1 and "marker" in doc["meta"]["warning"]
            props = doc["features"][0]["properties"]
            assert props["directions_url"] == directions and props["warnings"] == []
        second = smoke_test.run("--place", "Wollongong")[1]["results"][0]
        assert second["directions_url"] is None and "002 0000 0000" in second["site_notes"]
        assert "0200000000" in second["warnings"][0] and "unverified" in second["warnings"][0]
        with redirect_stdout(StringIO()) as out:
            assert cli.main([]) == 0
        assert directions in out.getvalue() and "unverified" in out.getvalue()
        icon = '<p>Artarmon<br><a href="tel:0200000000"><span></span></a>Closed Sundays</p>'
        get.return_value = directory(dict(first, description=icon), other)
        code, result = smoke_test.run("--place", "Artarmon")
        assert code == 0 and result["results"][0]["site_notes"] == "Artarmon\nClosed Sundays"
        assert not result["meta"]["partial"]
        get.return_value = directory(dict(other, description=other["description"].replace("href=", "href = ")))
        assert smoke_test.run()[1]["results"][0]["warnings"]
        get.return_value = directory(dict(other, description=None))
        assert smoke_test.run("--item", "embedded batteries")[0] == 6
        get.return_value = directory(first, other).replace(
            "&quot;lat&quot;:", "&quot;lat&quot;: 0, &quot;lat&quot;:", 1)
        doc = smoke_test.run()[1]
        assert [r["id"] for r in doc["results"]] == [other["id"]]
        assert doc["meta"]["skipped"][0]["reason"] == "Duplicate JSON field"
        get.return_value = directory(first, dict(other, location=None))
        meta = smoke_test.run()[1]["meta"]
        assert meta["skipped_count"] == 1 and meta["skipped"][0]["name"] == other["title"]
        assert other["title"] in meta["warning"] and meta["returned"] == 1


if __name__ == "__main__":
    check_listings()
    check_redirects()
    sample = json.loads((Path(__file__).parents[1] / "tests/fixtures/source-sample.json").read_text())
    page = f'<div data-crc-pins="{json.dumps(sample[:0])}"></div><time datetime="2026-06-19">Updated 19 June 2026</time></html>'
    with patch.object(cli, "fetch_page", return_value=page):
        assert smoke_test.run()[0] == 6
    import html
    broken = page.replace("[]", html.escape(json.dumps([sample[0], {}])))
    with patch.object(cli, "fetch_page", return_value=broken):
        assert smoke_test.run("--place", "unmatched")[0] == 6
    assert cli.plain("Hawke’s Bay – Café") == cli.plain("Hawkes Bay - Cafe")
    assert cli.plain("  ’ ") == ""
    result = audit_skill(Path(__file__).resolve().parents[1])
    if result["ok"]:
        smoke_test.fixtures()
        result["checks"].append("recycling_directory_fixtures")
    print(json.dumps(result))
    sys.exit(0 if result["ok"] else 1)
