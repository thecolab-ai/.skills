#!/usr/bin/env python3
"""Offline market, filtering, completeness and error checks."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import run_contract_test

SKILL = Path(__file__).resolve().parents[1]
PAGE = (SKILL / "tests/fixtures/stalls.html").read_text(encoding="utf-8")


def invoke(reply, *args):
    out = io.StringIO()
    with patch.object(cli.nzfetch, "fetch_text", side_effect=[reply]), redirect_stdout(out):
        code = cli.main(["hastings", *args, "--json"])
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"] == cli.SOURCE_URL and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return code, data


def check_fixture():
    code, data = invoke(PAGE, "--category", "dairy-eggs")
    assert code == 0 and data["meta"]["partial"] and data["meta"]["listing_date"] is None
    assert data["meta"]["total"] == 2 and data["meta"]["returned"] == 1
    row, = data["results"]
    assert row["name"] == "Origin Earth" and row["categories"] == ["Dairy & Eggs"]
    assert row["profile_url"].endswith("/origin-earth/")
    assert invoke(PAGE, "--name", "aVO")[1]["results"][0]["categories"] == ["Fruit & Vegetables"]
    multiple = PAGE.replace("wrapper fruit", "wrapper baked fruit")
    assert invoke(multiple, "--category", "baked")[1]["results"][0]["categories"] == ["Baked", "Fruit & Vegetables"]
    for args in (("--name", " "), ("--name", "coffee"), ("--category", "fish"), ("--category", "baked")):
        assert invoke(PAGE, *args)[0] == 2
    for old in ("</html>", "Explore more", "114 Avocados", "Baked", "hastings-stallholders",
                "uael-post__title", "114-avocados", "modified_time", "wrapper dairy-eggs"):
        assert invoke(PAGE.replace(old, "", 1))[0] == 6, old
    for bad in (PAGE.replace("</html>", '<!--<script>--><a href="/two">Next</a><!--</script>--></html>'),
                "", PAGE + '<a rel="next">Next</a>', PAGE.replace("</html>", "<a rel='next' href='?p=2'>2</a></html>"),
                PAGE.replace("2024", "2099"),
                PAGE.replace("origin-earth", "114-avocados"), PAGE.replace("hastings", "napier"),
                PAGE.replace("nz/origin-earth/", "nz.example.org/origin-earth/")):
        assert invoke(bad)[0] == 6
    assert invoke(cli.nzfetch.Blocked("challenge"))[0] == 4
    code, data = invoke(cli.nzfetch.RateLimited("HTTP 429", retry_after="30"))
    assert code == 4 and data["error"]["retry_after"] == "30"
    assert invoke(cli.nzfetch.FetchError("timeout"))[0] == 5


if __name__ == "__main__":
    from cli import plain
    assert plain("Hawkes Bay 2026-27") == plain("Hawke’s Bāy 2026–27")
    assert plain("Turkiye") == plain("Türkiye") and not plain(" ’ ")
    check_fixture()
    raise SystemExit(run_contract_test(SKILL))
