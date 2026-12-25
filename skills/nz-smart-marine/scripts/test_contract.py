#!/usr/bin/env python3
"""Validate Smart Marine branch and variation handling offline."""
from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import URL, PAGE, fixture
from contract_test import audit_skill


def run(expected, *args, url=URL, page=PAGE):
    with patch.object(cli.nzfetch, "fetch_text", side_effect=[page]) as fetch, redirect_stdout(StringIO()) as out:
        assert cli.main([url, *args, "--json"]) == expected
        if url != URL:
            fetch.assert_not_called()
    data = json.loads(out.getvalue())
    assert data["meta"]["retrieved_at"].endswith("Z") and "latest_data" not in data["meta"]
    if expected:
        assert data["error"]["code"] == expected and not data["results"]
    else:
        assert data["meta"]["source_url"] == url
    return data


def checks():
    fixture()
    selected = run(0, "--store", "sámple–bay")
    assert selected["meta"]["returned"] == 2 and selected["meta"]["total"] == 4
    assert selected["results"][1] == dict(store="Sample Bay", variation="Med", availability="Out of Stock")
    run(2, "--store", "Warehouse")
    run(2, "--store", "Nowhere")
    run(2, "--page", "2")
    for url in (URL + "?a=1", URL + "/../cart", URL.replace("www.", "other.")):
        run(2, url=url)
    run(2, page=PAGE.replace('"package":false', '"package":true'))
    for before, after in (("1000", "9000"), ("branchAvailability", "changed"),
                          ("</html>", ""), ("b.lowStock === true", "b.normal"), ("productData", "oldData")):
        run(6, page=PAGE.replace(before, after, 1))
    run(6, page=PAGE.replace('"lowStock"', '"stock"'))
    for before, after in (('"lowStock":false', '"lowStock":null'), ('"inStock":true', '"inStock":1'),
                          ('"Sample Bay"', '"Sample Point"')):
        partial = run(0, page=PAGE.replace(before, after, 1))
        assert partial["meta"]["partial"] and partial["meta"]["skipped_count"] == 1
        assert partial["meta"]["skipped"][0].startswith("Sml / ") and len(partial["results"]) == 3
        run(6, "--store", "Nowhere", page=PAGE.replace(before, after, 1))
    bad = PAGE.replace('"branchAvailability":', '"missing":', 1)
    assert run(0, page=bad)["meta"]["skipped"] == ["Sml"]
    run(6, page=PAGE.replace('"package":false', '"package":false,"error":"Stock service failed"'))
    run(6, page="")
    run(4, page=cli.nzfetch.Blocked("403"))
    run(5, page=cli.nzfetch.FetchError("timeout"))
    assert run(4, page=cli.nzfetch.RateLimited("HTTP 429", retry_after="30"))["error"]["retry_after"] == "30"


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        checks()
        report["checks"].extend(["branch labels", "partial results", "errors"])
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
