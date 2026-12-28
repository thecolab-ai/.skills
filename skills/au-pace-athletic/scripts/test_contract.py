#!/usr/bin/env python3
"""Exercise the CLI without any live requests."""
import io
from contextlib import redirect_stdout
from copy import deepcopy
from io import StringIO
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import check_fixture, fixture, page

ROOT = Path(__file__).resolve().parents[1]


def run(args, responses, code, body=None):
    output = StringIO()
    with (patch.object(cli, "fetch", side_effect=responses), redirect_stdout(output),
          patch.object(cli, "read", side_effect=[body] if body else [])):
        assert cli.main([*args, "--json"]) == code
    result = json.loads(output.getvalue())
    assert result["meta"]["retrieved_at"].endswith("Z")
    assert result["meta"]["source_url"].startswith(cli.BASE + "/")
    if code:
        assert result["results"] == [] and result["error"]["code"] == code
    return result


def check_cli():
    check_fixture()
    sample = fixture()
    search = ["search", "shoe"]
    sizes = ["sizes", "sample-shoe"]
    pickup = ["pickup", "sample-shoe", "12"]
    detail = sample["detail"]
    assert run(search, [sample["search"]], 0)["meta"]["paging_complete"] is False
    result = run(sizes, [detail], 0)
    assert result["meta"]["latest_data"] is None
    assert all(r["updated_at"] is None for r in result["results"])
    assert result["meta"]["total"] == 2
    result = run(pickup, [detail], 0, page())
    assert result["meta"]["variant"]["sku"] == "TEST-8"
    assert result["meta"]["total"] is None and "latest_data" not in result["meta"]
    default_detail = deepcopy(detail)
    default_detail["product"]["variants"] = [
        dict(default_detail["product"]["variants"][0], title="Default Title", sku=None),
        dict(default_detail["product"]["variants"][1], sku=""),
    ]
    sized = run(sizes, [default_detail], 0)
    assert [r["sku"] for r in sized["results"]] == [None, None]
    default_page = page().replace('<p class="text-subdued text-sm"> Blue / US 8 </p>', "")
    picked = run(pickup, [default_detail], 0, default_page)
    assert picked["meta"]["variant"]["sku"] is None and len(picked["results"]) == 2
    run(["sizes", "../wrong"], [], 2)
    run(["search", " "], [], 2)
    run(["search", "test", "--page", "2"], [], 2)
    run(["pickup", "sample-shoe", "15"], [detail], 2)
    run(search, [{"resources": {"results": {"products": None}}}], 6)
    run(search, [{}], 6)
    run(sizes, [dict(detail, errors=["product unavailable"])], 6)
    run(sizes, [{"product": None}], 6)
    run(sizes, [dict(detail, next_page=2)], 6)
    run(sizes, [{"product": dict(detail["product"], next_page=2)}], 6)
    run(sizes, [cli.nzfetch.UnexpectedReply("HTTP 404")], 6)
    run(pickup, [detail], 5, cli.nzfetch.FetchError("timeout"))
    run(search, [cli.nzfetch.Blocked("blocked")], 4)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="20")
    assert run(pickup, [detail], 4, limited)["error"]["retry_after"] == "20"
    for old, new in (("US 8", "US 9"), ("-12", "-13"), ("Sample North", "Sample South"),
                     ("</html>", ""), ("</x-drawer>", ""), ("pickup-location", "changed")):
        run(pickup, [detail], 6, page().replace(old, new))
    bad = deepcopy(detail)
    bad["product"]["variants"][0]["id"] = 13
    run(sizes, [bad], 6)
    detail["product"]["variants"] = []
    run(sizes, [detail], 6)


def check_empty():
    empty = (ROOT / "tests/fixtures/no-results.json").read_bytes()
    args = ["search", "zzqxzzqx"]
    url = cli.BASE + "/search/suggest.json?q=zzqxzzqx&resources%5Btype%5D=product&resources%5Blimit%5D=5"
    for final in (cli.BASE + "/", url.split("?")[0], url.replace("zzqxzzqx", "other"), url + "&q=extra"):
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(empty, "application/json", final)):
            assert cli.lookup(args)["error"]["code"] == 6
    for bad in (b"", b"<html>maintenance</html>", b'{"error":"offline",' + empty[1:],
                empty.replace(b'"products"', b'"products":[{}],"products"'),
                empty.replace(b'"products"', b'"next":2,"products"')):
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(bad, "application/json", url)):
            assert cli.lookup(args)["error"]["code"] == 6
    with patch.object(cli, "fetch", return_value=fixture()["detail"]), patch.object(
            cli.nzfetch, "fetch_bytes", return_value=(page().encode(), "", cli.BASE + "/products/sample-shoe")):
        assert cli.lookup(["pickup", "sample-shoe", "12"])["error"]["code"] == 6
    url = url.replace("%5B", "[").replace("%5D", "]")
    for flags in (["--json"], []):
        out = io.StringIO()
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(empty, "application/json", url)), redirect_stdout(out):
            assert cli.main([*args, *flags]) == 0, out.getvalue()[:300]
        text = out.getvalue()
        assert "no suggestions listed" in text.lower(), text[:300]
        if flags:
            data = json.loads(text)
            assert data["results"] == [] and data["meta"]["retrieved_at"] and data["meta"]["source_url"]


def check_answers():
    # A bad sibling still makes its shared identity ambiguous.
    detail = fixture()["detail"]
    variants = detail["product"]["variants"]
    variants.append(dict(variants[0], title=""))
    doc = run(["sizes", "sample-shoe"], [detail], 0)
    assert [row["variant_id"] for row in doc["results"]] == ["13"]
    assert doc["meta"]["skipped_count"] == 2 and doc["meta"]["total"] == 3
    run(["pickup", "sample-shoe", "12"], [detail], 6)
    search = fixture()["search"]
    search["resources"]["results"]["products"].extend([
        dict(handle="sample-shoe", title=None), dict(handle="other", title="Other")])
    assert [r["handle"] for r in run(["search", "shoe"], [search], 0)["results"]] == ["other"]
    duplicate = page().split('<div class="pickup-location">')[-1].split('</x-drawer>')[0]
    broken = '<div class="pickup-location">' + duplicate.replace("IN STOCK", "UNKNOWN")
    doc = run(["pickup", "sample-shoe", "12"], [fixture()["detail"]], 0,
              page().replace("</x-drawer>", broken + "</x-drawer>"))
    assert [r["branch"] for r in doc["results"]] == ["Sample North"]
    assert doc["meta"]["skipped_count"] == 2

    sample = fixture()
    search = sample["search"]
    products = search["resources"]["results"]["products"]
    products.append(dict(title="Other", handle="../wrong"))
    doc = run(["search", "Womēn’s Gel–Shoe"], [search], 0)
    assert "q=womens+gel+shoe&" in doc["meta"]["source_url"]
    assert doc["meta"]["skipped_count"] == 1 and "Other" in doc["meta"]["skipped"][0]
    assert len(doc["results"]) == 1
    products[1:] = [dict(title="Other", handle="another")] * 2
    doc = run(["search", "shoe"], [search], 0)
    assert doc["meta"]["skipped_count"] == 2 and len(doc["results"]) == 1
    run(["search", "’"], [], 2)
    product = sample["detail"]
    sizes = ["sizes", "sample-shoe"]
    pickup = ["pickup", "sample-shoe", "12"]
    product["product"]["variants"][0]["product_id"] = 9
    doc = run(sizes, [product], 0)
    assert not doc["meta"]["paging_complete"] and doc["meta"]["total"] == 2
    assert doc["results"][0]["variant_id"] == "13" and "US 8" in doc["meta"]["skipped"][0]
    run(pickup, [product], 6)
    product = fixture()["detail"]
    ready = page().replace("<p>South", "<div>Usually ready within 4 hours</div><p>South")
    rows = run(pickup, [product], 0, ready)["results"]
    assert rows[0]["pickup_estimate"] is None and rows[1]["pickup_estimate"] == "Usually ready within 4 hours"
    for old, new in (("__available", "__unknown"), ("IN STOCK", "OUT OF STOCK"), ("2001<br>Australia", "2001")):
        bad = page().replace(old, new)
        doc = run(pickup, [product], 0, bad)
        assert doc["meta"]["skipped"] == ["branch 2 (Sample South)"]
        assert len(doc["results"]) == 1 and doc["results"][0]["branch"] == "Sample North"
    run(pickup, [product], 6, page().replace("Australia", ""))


if __name__ == "__main__":
    check_answers()
    check_empty()
    report = audit_skill(ROOT)
    if report["ok"]:
        check_cli()
        report["checks"].extend(["variants", "pickup", "suggestions", "errors"])
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
