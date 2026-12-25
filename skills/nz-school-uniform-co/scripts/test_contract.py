#!/usr/bin/env python3
"""Test school selection, completeness and exact option matching offline."""
from contextlib import redirect_stdout
from copy import deepcopy
from io import StringIO
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import DATA, PAGE, SHOP, check_fixture

# Use a unique number for the live page substitute.
SCHOOL = ["School 17"]
COLLECTION = PAGE.replace("example-1", "example-17")


def run(args, code, page=COLLECTION, data=DATA, shop=SHOP):
    output = StringIO()
    with patch.object(cli.nzfetch, "fetch_text", side_effect=[shop, page]), \
            patch.object(cli.nzfetch, "fetch_json", return_value=data), redirect_stdout(output):
        assert cli.main([*args, "--json"]) == code
    result = json.loads(output.getvalue())
    assert result["meta"]["source_url"].startswith(cli.BASE)
    assert result["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert result["results"] == [] and result["error"]["code"] == code
    return result


def check_cli():
    check_fixture()
    assert run([], 0)["meta"]["total"] == 17
    match = run([*SCHOOL, "--size", "04", "--item", "pOLo"], 0)
    assert match["meta"]["total"] == 2 and match["meta"]["returned"] == 1
    assert match["results"][0]["price_nzd"] == "25.00"
    for args in (["school"], ["missing"], ["--size", "04"], [*SCHOOL, "--size", "4"],
                 [*SCHOOL, "--item", "unknown"], [" "]):
        run(args, 2)
    notice = "<p>Sorry, there are no products in this collection</p>"
    empty = COLLECTION.replace('<a href="/products/example-shirt">MORE INFO</a>', f'<main id="MainContent">{notice}</main>')
    app = "\n<script>var version = 1;</script>\n<!-- End App Snippet (v1.2.1) -->"
    for page in (empty, empty + app):
        data = run(SCHOOL, 0, page, {"products": []})
        assert data["results"] == [] and "lists no products" in data["meta"]["note"]
    run(SCHOOL, 6, empty + "<p>Unable to load products</p>", {"products": []})
    run(SCHOOL, 6, empty)
    for old, new in (
            (notice, f"<!-- {notice} -->"), (notice, f"<template>{notice}</template>"), (notice, ""),
            (notice, f"<div hidden>{notice}</div>"), (notice, f"<details><summary>More</summary>{notice}</details>"),
            (notice, notice + "<div>"), (notice, notice + "<div hidden/>"),
            (notice, notice + "<p>The search is still loading</p>"), (notice, notice + "<p>Unable to load products</p>"),
            (notice, notice + '<button data-href="?p=2">Next</button>'), ("<main", "<div"),
            ("<main", "<style>#MainContent p {display: none}</style><main"),
            ("</html>", "<a href='?p=2' class='next'>2</a></html>")):
        assert old in empty
        run(SCHOOL, 6, empty.replace(old, new), {"products": []})
    run(SCHOOL, 6, COLLECTION.replace("</html>", '<a href="?p=2"><span>Next</span></a></html>'))
    run([], 6, shop=SHOP.replace("example-2", "example-1"))
    for bad in ("", PAGE, COLLECTION.replace("NZD", "AUD"), COLLECTION.replace("MORE INFO", ""),
                COLLECTION.replace("shirt", "jacket"), COLLECTION.replace("</html>", ""),
                COLLECTION.replace("<html>", '<a rel="next">')):
        run(SCHOOL, 6, bad)
    undated = deepcopy(DATA)
    del undated["products"][0]["variants"][0]["updated_at"]
    rows = run(SCHOOL, 0, data=undated)["results"]
    assert len(rows) == 2 and rows[0]["variant_updated_at"] is None
    for key, value in (("available", 1), ("price", "0.00"), ("option1", "05"), ("id", 22),
                       ("updated_at", "2099-12-01T17:00:00Z"), ("product_id", 9)):
        data = deepcopy(DATA)
        data["products"][0]["variants"][0][key] = value
        run(SCHOOL, 6, data=data)
    run(SCHOOL, 6, data={"products": []})
    run(SCHOOL, 5, cli.nzfetch.FetchError("down"))
    run(SCHOOL, 4, cli.nzfetch.Blocked("challenge"))
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="60")
    assert run(SCHOOL, 4, limited)["error"]["retry_after"] == "60"


if __name__ == "__main__":
    assert cli.plain("Hawke’s  Bay–Ōtaki") == cli.plain("Hawkes Bay-Otaki") == "hawkes bay otaki"
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        check_cli()
        report["checks"].extend(["school directory", "exact size", "errors"])
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
