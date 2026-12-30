#!/usr/bin/env python3
"""Check Green Gadgets commands against local responses."""
from contextlib import redirect_stdout
from copy import deepcopy
from io import StringIO
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import SAMPLE, check_fixture


def run(code, args, data, listing=SAMPLE):
    output = StringIO()
    with patch.object(cli, "fetch_json", side_effect=[data, listing]), redirect_stdout(output):
        assert cli.main([*args, "--json"]) == code
    result = json.loads(output.getvalue())
    assert result["meta"]["source_url"].startswith(cli.BASE)
    assert result["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert result["results"] == [] and result["error"]["code"] == code
    return result


def checks():
    check_fixture()
    query = ["suggest", "sample & phone"]
    variants = ["variants", "sample-phone"]
    info = run(0, query, SAMPLE["suggest"])["meta"]
    run(6, query, dict(SAMPLE["suggest"], error="Service unavailable"))
    run(6, variants, dict(SAMPLE["ajax"], errors=["Service unavailable"]))
    run(6, variants, SAMPLE["ajax"], dict(SAMPLE, error="Service unavailable"))
    assert "sample+%26+phone" in info["source_url"] and info["total"] is None and not info["paging_complete"]
    product = SAMPLE["ajax"]
    assert run(0, variants, product)["meta"]["total"] == 2
    run(2, ["variants", "../cart"], None)
    run(2, ["suggest", " "], None)
    run(0, query, {"resources": {"results": {"products": []}}})
    run(2, variants, cli.nzfetch.UnexpectedReply("HTTP 404"))
    # A missing cross-check after a successful product lookup is a feed failure.
    run(6, variants, product, cli.nzfetch.UnexpectedReply("HTTP 404"))
    run(6, query, {})
    duplicate = deepcopy(product)
    duplicate["variants"][0] = dict(duplicate["variants"][1], available=False)
    for order in (duplicate["variants"], duplicate["variants"][::-1]):
        run(6, variants, dict(duplicate, variants=order))
    for mutation in ({"available": "false"}, {"id": 123}, {"options": []}, {"price": None}, {"price": 12.05}):
        bad = deepcopy(product)
        bad["variants"][0].update(mutation)
        partial = run(0, variants, bad)
        assert [r["sku"] for r in partial["results"]] == ["EX2"]
        meta = partial["meta"]
        assert meta["partial"] and meta["skipped_count"] == 1 and not meta["paging_complete"]
        assert meta["total"] == 2 and meta["available_count"] == 1 and "variant 1" in meta["skipped"][0]
        run(6, variants, dict(bad, price_max=31000))
    for mutation in ({"variants": []}, {"price_min": 0}, {"available": False},
                     {"handle": "other"}, {"variants": product["variants"][1:]}):
        run(6, variants, {**product, **mutation})
    only = variants + ["--available"]
    filtered = run(0, only, product)
    assert filtered["meta"]["available_count"] == 1 and filtered["meta"]["total"] == 2
    assert filtered["results"][0]["sku"] == "EX2" and len(filtered["results"]) == 1
    assert filtered["meta"]["latest_data"] is None
    missing = deepcopy(SAMPLE["product"])
    del missing["updated_at"]
    assert run(0, variants, product, {"product": missing})["results"]
    out = deepcopy(product)
    out["available"] = out["variants"][1]["available"] = False
    run(2, only, out)
    assert run(0, variants, out)["meta"]["available_count"] == 0
    run(2, query + ["--page", "2"], None)
    for old, new in (("NZD", "AUD"), ("option3", "grade")):
        bad = json.loads(json.dumps(SAMPLE["product"]).replace(old, new))
        run(6, variants, product, {"product": bad})
    for old, new in (("340.00", "350.00"), ("EX2", "EX3"), ("Excellent", "Good")):
        bad = json.loads(json.dumps(SAMPLE["product"]).replace(old, new))
        partial = run(0, variants, product, {"product": bad})
        assert [r["sku"] for r in partial["results"]] == ["EX1"]
        assert partial["meta"]["skipped"] == ["variant 2 (ID 12)"]
        assert run(6, only, product, {"product": bad})["meta"]["skipped_count"] == 1
    broken = deepcopy(SAMPLE["product"])
    broken["variants"][0] = None
    assert run(0, variants, product, {"product": broken})["meta"]["skipped_count"] == 1
    run(6, variants, product, {"product": dict(broken, variants=[broken["variants"][1]] * 2)})
    run(4, query, cli.nzfetch.Blocked("403"))
    run(5, variants, cli.nzfetch.FetchError("timeout"))
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="60")
    assert run(4, query, limited)["error"]["retry_after"] == "60"


def check_suggestions():
    good = dict(title="Sample Phone", handle="sample-phone", price_min="90.00", price_max="110.00", available=True)
    feed = deepcopy(SAMPLE["suggest"])
    items = feed["resources"]["results"]["products"]
    items[:] = [good, None, dict(good, handle="other", price_max="80.00"), good]
    query = ["suggest", "“Sāmple–Phone”"]
    result = run(0, query, feed)
    row, = result["results"]
    assert row["available"] and row["price_min_nzd"] == "90.00" and row["price_max_nzd"] == "110.00"
    assert row["title_contains_query"] and result["meta"]["skipped_count"] == 3
    assert result["meta"]["partial"] and "other" in result["meta"]["skipped"][1]
    with patch.object(cli, "fetch_json", return_value=feed), redirect_stdout(StringIO()) as out:
        assert cli.main(query) == 0
    assert all(v in out.getvalue() for v in ("Skipped 3", "NZD 90.00 to 110.00", "Product marked available"))
    assert "None of the returned titles" in run(0, ["suggest", "not present"], feed)["meta"]["note"]
    items[:] = [good, dict(good, available=False), dict(good, handle="unique")]
    partial = run(0, query, feed)
    assert [r["handle"] for r in partial["results"]] == ["unique"]
    assert partial["meta"]["skipped_count"] == 2
    items[:] = [None]
    run(6, query, feed)


def check_empty():
    empty = (Path(__file__).resolve().parents[1] / "tests/fixtures/empty.json").read_text()
    empty = json.loads(empty)
    run(6, ["suggest", "zzqxwv89137"], dict(empty, error="Unavailable"))
    for flags in (["--json"], []):
        out = StringIO()
        with patch.object(cli, "fetch_json", return_value=empty), redirect_stdout(out):
            assert cli.main(["suggest", "zzqxwv89137", *flags]) == 0, out.getvalue()
        if flags:
            data = json.loads(out.getvalue())
            assert data["results"] == [] and data["meta"]["source_url"] and data["meta"]["retrieved_at"]
        assert "No suggestions listed" in out.getvalue()


def check_redirects():
    body = (Path(__file__).resolve().parents[1] / "tests/fixtures/empty.json").read_bytes()
    path = cli.BASE + "/search/suggest.json"
    options = "resources[limit]=10&resources[type]=product"
    args = ["suggest", "sample & test"]
    good = path + "?" + options + "&q=sample%20%26%20test"
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(body, "application/json", good)):
        assert cli.lookup(args)["meta"]["returned"] == 0
    for bad in (path + "?" + options, good + "&q=other", good.replace("suggest.json", "other.json")):
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(body, "application/json", bad)):
            assert cli.lookup(args)["error"]["code"] == 6


if __name__ == "__main__":
    check_suggestions()
    check_redirects()
    check_empty()
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        checks()
        report["checks"].extend(["product suggestions", "variant options", "errors"])
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
