#!/usr/bin/env python3
"""Deterministic listing checks."""
from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import PAGE, DATA, check_fixture


def run(args, code, page=PAGE, data=DATA):
    output = StringIO()
    with patch.object(cli, "fetch_text", side_effect=[page]), patch.object(cli, "fetch_json", side_effect=[data]), redirect_stdout(output):
        assert cli.main([*args, "--json"]) == code
    result = json.loads(output.getvalue())
    assert result["meta"]["source_url"].startswith(cli.BASE)
    assert result["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert result["results"] == [] and result["error"]["code"] == code
    return result


def check_cli():
    check_fixture()
    search = ["--style", "shirt"]
    meta = run(search, 0)["meta"]
    assert meta["variants"] == 2
    assert meta["price_date"] is None and "feed timestamp" in meta["note"]
    assert run(search + ["--size", "xl", "--colour", "navy"], 0)["results"][0]["size"] == "XL"
    run(["--size", "L"], 2)
    run(["--style", " "], 2)
    run([], 2)
    for old, new in (("1 Result", "2 Results"), ("1 Result", "250 Results"), ("NZD", "AUD"), ("</html>", "")):
        run(search, 6, PAGE.replace(old, new))
    for key, value in (("id", 22), ("product_id", 9), ("option1", "Green"), ("price", "0.00"),
                       ("compare_at_price", "free"), ("option2", "S"), ("available", "true"), ("updated_at", "2099-12-01T10:00:00+13:00")):
        data = json.loads(json.dumps(DATA))
        data["products"][0]["variants"][0][key] = value
        if key == "id":  # Neither row has a unique variant URL.
            run(search, 6, data=data)
            continue
        result = run(search, 0, data=data)
        assert [row["size"] for row in result["results"]] == ["XL"]
        meta = result["meta"]
        assert meta["partial"] and not meta["paging_complete"] and meta["skipped_count"] == 1
        assert data["products"][0]["title"] in meta["skipped"][0]
    missed = run(["--size", "M"], 6, data=data)
    assert "M" in missed["meta"]["skipped"][0]
    data = json.loads(json.dumps(DATA))
    data["products"][0]["variants"].pop()
    partial = run(search, 0, data=data)
    assert partial["meta"]["returned"] == 1 and "XL (missing)" in partial["meta"]["skipped"][0]
    data["products"][0]["variants"][0] = None
    run(search, 6, data=data)
    data = json.loads(json.dumps(DATA))
    data["products"].append({"title": "Odd product"})
    partial = run(search, 0, PAGE.replace("1 Result", "2 Results"), data)
    assert partial["meta"]["skipped"] == ["Odd product"] and len(partial["results"]) == 2
    data["products"].pop()
    data["products"][0]["variants"][0] = None
    assert "variant 1" in run(search, 0, data=data)["meta"]["skipped"][0]
    run(search, 6, data={"products": []})
    run(search, 4, data=cli.nzfetch.Blocked("challenge"))
    run(search, 6, "")
    run(search, 5, cli.nzfetch.FetchError("timeout"))
    run(search, 4, cli.nzfetch.Blocked("blocked"))
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="60")
    assert run(search, 4, limited)["error"]["retry_after"] == "60"


def check_duplicate_options():
    data = json.loads(json.dumps(DATA))
    choices = data["products"][0]["variants"]
    choices.append(dict(choices[0], id=23, price="99.00", available=False))
    for _ in range(2):
        result = run(["--style", "shirt"], 0, data=data)
        assert [row["size"] for row in result["results"]] == ["XL"]
        assert result["meta"]["skipped_count"] == 2
        choices.reverse()


def check_literal_style():
    data = json.loads(json.dumps(DATA))
    product = data["products"][0]
    product["title"] = "TECH 1/4 ZIP NAVY"
    for style in ("/", "1/", "/4", "¼"):
        assert len(run(["--style", style], 0, data=data)["results"]) == 2
    product["title"] = "TEE 170 NAVY"
    run(["--style", "1/"], 2, data=data)
    product["title"] = "WOMEN'S ZIP NAVY"
    assert len(run(["--style", "women"], 0, data=data)["results"]) == 2


def check_labels():
    data = json.loads(json.dumps(DATA))
    product = data["products"][0]
    product.update(title="WMNS TECH ¼ ZIP/FRICKIN' NAVY", tags=["ONLINE ONLY"])
    product["variants"][0]["sku"] = "SKU_101"
    product["variants"][1]["price"] = None
    args = ["--style", "women’s tech 1/4 zip–frickin’", "--size", "“M”", "--colour", "nāvy"]
    row, = run(args, 0, data=data)["results"]
    assert row["sku"] == "SKU_101" and row["online_only_tag"] and row["title"] == product["title"]
    run(["--style", "/"], 2)
    assert run(["--style", "shirt"], 0)["results"][0]["sku"] is None
    assert not run(["--style", "shirt"], 0)["results"][0]["online_only_tag"]
    out = StringIO()
    with patch.object(cli, "fetch_text", return_value=PAGE), patch.object(cli, "fetch_json", return_value=data), redirect_stdout(out):
        assert cli.main(args) == 0
    assert all(t in out.getvalue() for t in ("Skipped 1", "SKU_101", "ONLINE ONLY"))
    for query, label in (("XXL", "2XL"), ("xxxl", "3XL"), ("One size", "ONE")):
        product["options"][1]["values"][0] = label
        product["variants"][0].update(title="NAVY / " + label, option2=label)
        assert run(["--size", query], 0, data=data)["results"][0]["size"] == label


def check_empty_listing():
    fixtures = Path(__file__).resolve().parents[1] / "tests/fixtures"
    snow = (fixtures / "empty-snow.html").read_text()
    feed = json.loads((fixtures / "empty.json").read_text())
    # The live empty collection was Snow. Only the title changes for the outlet test.
    page = snow.replace("Snow", "OUTLET")
    args = ["--style", "basic"]
    html = (page.encode(), "text/html", cli.COLLECTION + "/")
    raw = json.dumps(feed).encode()
    for url, code in ((cli.FEED, 0), (cli.FEED.split("?")[0], 6), (cli.FEED + "&page=2", 6)):
        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=[html, (raw, "application/json", url)]):
            assert cli.lookup(args).get("error", {}).get("code", 0) == code
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(html[0], "text/html", cli.BASE)):
        assert cli.lookup(args)["error"]["code"] == 6
    out = run(args, 0, page, feed)
    assert out["results"] == [] and "No products listed" in out["meta"]["note"]
    run(args, 6, page, DATA)
    for extra in ("<a href='/products/sample'>Sample</a>", "<a rel='nofollow next'>More</a>"):
        run(args, 6, page.replace("</html>", extra + "</html>"), feed)
    for bad in (snow, PAGE.replace("1 Result", "0 Results"), page.replace("Sorry", "Maintenance"),
                page.replace("</html>", '<a href="?page=2">More products</a></html>'),
                page.replace("</html>", '<a rel="next"></a></html>')):
        run(args, 6, bad, feed)


if __name__ == "__main__":
    check_empty_listing()
    import cli
    assert cli.plain("Hawke’s Bāy–2026") == cli.plain("Hawkes Bay 2026")
    assert cli.plain(" \u200b’ ") == ""

    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        check_cli()
        check_labels()
        check_duplicate_options()
        check_literal_style()
        report["checks"].extend(["outlet sizes", "collection coverage", "errors"])
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
