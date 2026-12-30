#!/usr/bin/env python3
"""Offline command and source contracts."""
import json
import io
from contextlib import redirect_stderr, redirect_stdout
from unittest import TestCase
from unittest.mock import patch
import sys
from pathlib import Path

import cli
import smoke_test

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import audit_skill  # noqa: E402


def check_redirects():
    url = cli.URL
    with patch.object(cli.nzfetch, "fetch_bytes") as fetch:
        fetch.return_value = (b"page", "text/html", url.rstrip("/") + "/#top")
        assert cli.read_page(url) == "page"
        fetch.return_value = (b"page", "text/html", url + "/other")
        with TestCase().assertRaisesRegex(ValueError, "redirect"):
            cli.read_page(url)


def check_map(sample, page):
    with patch.object(cli, "read_page", return_value=page) as read, patch.object(cli, "MIN_LOCATIONS", 4):
        for term, branch in (("Lāvington NSW 2641", "Lavington Library"),
                             ("15 Laman Street, Newcastle", "Newcastle City Library"),
                             ("Northpoint Tower, Griffith Road, Lavington NSW 2641", "Lavington Library"),
                             ("Zetland 2017", "Green Square Library"),
                             ("Green Square 2017", "Green Square Library"),
                             ("Green Square Library 2017", "Green Square Library"),
                             ("Echuca VIC 3564", "Moama Echuca Library")):
            code, data = smoke_test.run("--search", term)
            assert code == 0 and [r["name"] for r in data["results"]] == [branch], term
        for term in (", ", "Zetland 2018", "Echuca NSW 3564"):
            assert smoke_test.run("--search", term)[0] == 2
        # A pasted address can stop at a four-digit house number.
        read.return_value = page.replace("Ground Floor, Northpoint Tower", "St Ives Shopping Centre").replace(
            "Griffith Road", "1666 Mona Vale Road")
        code, result = smoke_test.run("--search", "St Ives Shopping Centre, 1666")
        assert code == 0 and result["results"][0]["address"].endswith("1666 Mona Vale Road")
        assert smoke_test.run("--search", "1666")[0] == 2
        for bad in (None, {}, dict(sample[0], geometry=None),
                    dict(sample[0], properties={"entity_id": "98", "description": None})):
            read.return_value = page.replace(json.dumps(sample[0]), json.dumps(bad))
            code, data = smoke_test.run("--search", "Library")
            assert code == 0 and len(data["results"]) == 3 and data["meta"]["directory_count"] == 4
            assert data["meta"]["partial"] and data["meta"]["skipped_count"] == 1
            assert data["meta"]["skipped"][0]["position"] == 1
        for damaged in (page.replace("-36.04", "27.04"), page.replace("postal-code", "missing", 1),
                        page.replace("Griffith Road", "\ufffd")):
            read.return_value = damaged
            code, geo = smoke_test.run("--search", "3564", "--format", "geojson")
            assert code == 0 and len(geo["features"]) == 1
            assert geo["meta"]["skipped"][0]["name"] == "Lavington Library"
            code, error = smoke_test.run("--search", "Lavington")
            assert code == 6 and error["meta"]["skipped_count"] == 1
            with redirect_stderr(io.StringIO()) as err:
                assert cli.main(["--search", "Lavington"]) == 6
            assert "Lavington Library" in err.getvalue() and "Skipped 1" in err.getvalue()
            with redirect_stdout(io.StringIO()) as output:
                assert cli.main(["--search", "3564"]) == 0
            assert "Lavington Library" in output.getvalue() and "Skipped 1" in output.getvalue()
        for duplicate in (sample[0], dict(sample[0], geometry=None)):
            read.return_value = page.replace(json.dumps(sample), json.dumps(sample + [duplicate]))
            code, result = smoke_test.run("--search", "Library")
            assert code == 0 and result["meta"]["skipped_count"] == 2 and len(result["results"]) == 3
            assert all(r["directory_id"] != "98" for r in result["results"])
            assert smoke_test.run("--search", "Lavington")[0] == 6


if __name__ == "__main__":
    check_redirects()
    sample = json.loads((Path(__file__).parents[1] / "tests/fixtures/source-sample.json").read_text())
    page = ('<html><meta property="article:modified_time" content="Tue, 06/30/2020 - 14:48">'
            '<script>{"features":' + json.dumps(sample) + '}</script></html>')
    check_map(sample, page)
    with patch.object(cli, "read_page", return_value=page), patch.object(cli, "MIN_LOCATIONS", 4):
        assert "two years" in smoke_test.run("--search", "Álbury–City")[1]["meta"]["warning"]
    result = audit_skill(Path(__file__).resolve().parents[1])
    if result["ok"]:
        smoke_test.fixtures()
        result["checks"].append("directory_fixtures")
    print(json.dumps(result))
    sys.exit(0 if result["ok"] else 1)
