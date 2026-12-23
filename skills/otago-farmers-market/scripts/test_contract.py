#!/usr/bin/env python3
"""Offline market directory and pagination checks."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import PAGE, BATCH, check_fixture
from contract_test import audit_skill


def invoke(*batches, category="plant based", expected=0, page=PAGE):
    output = io.StringIO()
    args = [] if category is None else ["--category", category]
    with redirect_stdout(output), patch.object(cli.nzfetch, "fetch_text", return_value=page), \
            patch.object(cli.nzfetch, "fetch_json", side_effect=batches) as fetch:
        result = cli.main([*args, "--json"])
    data = json.loads(output.getvalue())
    assert result == expected and "status" not in data, data
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"].startswith(cli.URL)
    assert fetch.call_count == len(batches)
    if expected:
        assert data["error"]["code"] == result and not data["results"]
    if len(batches) == 2:
        assert fetch.call_args.args[0] == cli.URL + "/filterVendors?tags=63&start=9"
    return data


def checks():
    check_fixture()
    assert invoke(category=None)["meta"]["total"] == 2
    assert invoke(BATCH)["meta"]["category"] == "Plant Based"
    for category in ("", "plant", "fake"):
        invoke(category=category, expected=2)
    for page in ("", PAGE[:-12], PAGE.replace("tag-10", "tag-63"), PAGE.replace("value=10", "value=11")):
        invoke(page=page, expected=6)
    body = BATCH["html"]
    for bad in (body[:-10], body.replace("Meet Us", "More"), body.replace("group", "tile"),
                body.replace("/vendors/", "//example.com/"), body.replace("Example &amp; Orchard", "")):
        invoke(dict(BATCH, html=bad), expected=6)
    for bad in (None, {}, {"html": "No Vendor Found", "PaginationLinks": {"Total": 0}},
                dict(BATCH, PaginationLinks={"Total": 13})):
        invoke(bad, expected=6)
    cards, nav = body.split("\n<div class=\"mt-32")
    first = {"html": "".join(cards.replace("example-orchard", f"example-{i}") for i in range(9))
             + '<div class="mt-32' + nav.replace("</span>", "</span><a>Next</a>"),
             "PaginationLinks": {"NextLink": "/vendors?tags=63&start=9", "Total": 2}}
    last = {"html": body.replace(">1</span>", ">2</span>"),
            "PaginationLinks": {"PrevLink": "/vendors?tags=63&start=0", "Total": 2}}
    meta = invoke(first, last)["meta"]
    assert meta["pages"] == 2 and meta["total"] == 10 and meta["paging_complete"]
    invoke(first, dict(last, html=last["html"].replace("example-orchard", "example-2")), expected=6)
    invoke(first, dict(last, PaginationLinks={"Total": 1}), expected=6)
    invoke(first, first, expected=6)
    invoke(dict(first, PaginationLinks={"Total": 2}), expected=6)
    invoke(cli.nzfetch.Blocked("403"), expected=4)
    invoke(first, cli.nzfetch.FetchError("timeout"), expected=5)
    limited = invoke(first, cli.nzfetch.RateLimited("429", retry_after="60"), expected=4)
    assert limited["error"]["retry_after"] == "60"


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        checks()
        report["checks"].append("market categories, filters, profile links, paging and failures")
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
