#!/usr/bin/env python3
"""Check Beds4U commands against local responses."""
from contextlib import redirect_stdout
from copy import deepcopy
from io import StringIO
from datetime import datetime
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import SAMPLE, check_fixture


def run(code, args, data, listing=SAMPLE):
    output = StringIO()
    with patch.object(cli.nzfetch, "fetch_json", side_effect=[data, listing]), redirect_stdout(output):
        assert cli.main([*args, "--json"]) == code
    result = json.loads(output.getvalue())
    assert result["meta"]["source_url"].startswith(cli.BASE)
    assert result["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert result["results"] == [] and result["error"]["code"] == code
    return result


@patch.object(cli, "datetime", wraps=datetime)
def checks(clock):
    clock.now.return_value = datetime.fromisoformat("2026-03-01T10:20:30+13:00")
    check_fixture()
    query = ["suggest", "sample & bed"]
    variants = ["variants", "test-bed"]
    info = run(0, query, SAMPLE["suggest"])["meta"]
    assert "sample+%26+bed" in info["source_url"] and info["total"] is None and not info["paging_complete"]
    product = SAMPLE["ajax"]
    assert run(0, variants, product)["meta"]["total"] == 2
    future = deepcopy(SAMPLE)
    future["product"]["updated_at"] = "2099-01-03T00:00:00Z"
    run(6, variants, product, future)
    future["product"]["updated_at"] = "2026-03-01T10:24:30+13:00"
    assert not run(0, variants, product, future)["meta"]["stale"]
    old = deepcopy(SAMPLE)
    old["product"]["updated_at"] = "2001-02-01T10:00:00+12:00"
    meta = run(0, variants, product, old)["meta"]
    assert meta["partial"] and meta["stale"] and "30 days" in meta["note"]
    run(2, ["variants", "../cart"], None)
    run(2, ["suggest", " "], None)
    nothing = {"resources": {"results": {"products": []}}}
    assert "unknown" in run(0, query, nothing)["meta"]["note"].lower()
    run(6, query, dict(nothing, error={"message": "Service unavailable"}))
    run(6, query, dict(nothing, errors=["Service unavailable"]))
    run(6, query, {"resources": {"results": {"products": [], "message": "Try later"}}})
    run(2, variants, cli.nzfetch.UnexpectedReply("HTTP 404"))
    run(6, query, {})
    for mutation in ({"available": "false"}, {"id": 12}, {"options": []}, {"price": None}, {"price": 12.05}):
        bad = deepcopy(product)
        bad["variants"][0].update(mutation)
        partial = run(0, variants, bad)
        assert partial["meta"]["partial"] and partial["meta"]["skipped_count"] == 1
        assert not partial["meta"]["paging_complete"] and len(partial["results"]) == 1
    for mutation in ({"variants": []}, {"price_min": 0}, {"available": False},
                     {"handle": "other"}, {"variants": product["variants"][1:]}):
        run(6, variants, {**product, **mutation})
    only = variants + ["--size", "king SINGLE"]
    filtered = run(0, only, product)
    assert filtered["meta"]["total"] == 2 and not filtered["meta"]["partial"]
    assert filtered["results"][0]["sku"] == "EX2" and len(filtered["results"]) == 1
    assert filtered["meta"]["latest_data"] is None
    run(2, variants + ["--size", " "], None)
    run(2, query + ["--page", "2"], None)
    single = json.loads(json.dumps(SAMPLE).replace("King Single", "Single"))
    run(2, only, single["ajax"], single)
    for old, new in (("NZD", "AUD"), ("option2", "bundle"), ("+13:00", ""), ("updated_at", "deleted")):
        bad = json.loads(json.dumps(SAMPLE["product"]).replace(old, new))
        run(6, variants, product, {"product": bad})
    listing = deepcopy(SAMPLE)
    listing["product"]["variants"][0]["price"] = "350.00"
    meta = run(0, variants, product, listing)["meta"]
    assert meta["skipped"] == ["variant #2 (ID 12)"] and meta["returned"] == 1
    run(6, only, product, listing)
    batch = deepcopy(SAMPLE["suggest"])
    suggestions = batch["resources"]["results"]["products"]
    suggestions.extend([suggestions[0], {}])
    assert run(0, query, batch)["meta"]["skipped_count"] == 2
    output = StringIO()
    with patch.object(cli.nzfetch, "fetch_json", return_value=batch), redirect_stdout(output):
        assert cli.main(query) == 0
    assert "Partial, skipped 2" in output.getvalue() and "suggestion #3" in output.getvalue()
    run(4, query, cli.nzfetch.Blocked("403"))
    run(5, variants, cli.nzfetch.FetchError("timeout"))
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="60")
    assert run(4, query, limited)["error"]["retry_after"] == "60"


if __name__ == "__main__":
    assert cli.plain("Hawke’s  Bay – Türkiye") == cli.plain("Hawkes Bay-Turkiye") == "hawkes bay turkiye"
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        checks()
        report["checks"].extend(["product suggestions", "variant options", "errors"])
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
