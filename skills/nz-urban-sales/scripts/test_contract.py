#!/usr/bin/env python3
"""Exercise the CLI without any live requests."""
from contextlib import redirect_stdout
from copy import deepcopy
from io import StringIO
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import check_fixture, fixture

ROOT = Path(__file__).resolve().parents[1]


def run(args, responses, code):
    output = StringIO()
    with patch.object(cli, "fetch", side_effect=responses), redirect_stdout(output):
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
    search = ["search", "sofa"]
    product = ["product", "sample-sofa"]
    assert run(search, [sample["search"]], 0)["meta"]["paging_complete"] is False
    page = (ROOT / "tests/fixtures/furniture.html").read_text()
    with patch.object(cli, "read_source", return_value=page):
        result = run(product, [sample["detail"]], 0)
        assert result["meta"]["latest_data"] is None and "update unknown" in result["meta"]["scope"]
        assert result["results"][0]["sku"] == "12345"
        with patch.object(cli, "fetch", return_value=sample["detail"]), redirect_stdout(StringIO()) as out:
            assert cli.main(product) == 0
            assert "110cm" in out.getvalue()
        for field, value in (("price_currency", "AUD"), ("price", "1299"), ("sku", "wrong")):
            bad = deepcopy(sample["detail"])
            bad["product"]["variants"][0][field] = value
            run(product, [bad], 6)
        bad = deepcopy(sample["detail"])
        bad["product"]["variants"] *= 2
        run(product, [bad], 2)
    width, = [line for line in page.splitlines() if "Product Width" in line]
    heading = '<h4 class="prd-specification__category">Table</h4>'
    grouped = page.replace(width, heading + width + heading.replace("Table", "Chair")
                           + width.replace("200cm", "45cm"))
    with patch.object(cli, "read_source", return_value=grouped):
        dims = run(product, [sample["detail"]], 0)["results"][0]["dimensions"]
        assert [(d["category"], d["value"]) for d in dims] == [("Table", "200cm"), ("Chair", "45cm")]
        with patch.object(cli, "fetch", return_value=sample["detail"]), redirect_stdout(StringIO()) as out:
            assert cli.main(product) == 0
            assert "Table" in out.getvalue() and "Chair" in out.getvalue()
    eta = "Pre-Order Now, ETA: 10-12 Weeks"
    tooltip = '<div class="tooltip--wrapper"><svg></svg><span>Details</span></div>'
    nested = page.replace("In Stock, dispatches in 2-4 business days", eta + " " + tooltip)
    with patch.object(cli, "read_source", return_value=nested):
        assert run(product, [sample["detail"]], 0)["results"][0]["dispatch"] == eta
    short = page.replace("Package Quantity", "Package Qty")
    with patch.object(cli, "read_source", return_value=short):
        assert run(product, [sample["detail"]], 0)["results"] == result["results"]
    line, = [line for line in short.splitlines() if "Package Qty" in line]
    duplicate = short.replace(line, line + line.replace("Package Qty", "Package Quantity"))
    with patch.object(cli, "read_source", return_value=duplicate):
        run(product, [sample["detail"]], 6)
    for token in ("Package Quantity", "12345", "110cm", "Length", "</html>"):
        with patch.object(cli, "read_source", return_value=page.replace(token, "")):
            run(product, [sample["detail"]], 6)
    with patch.object(cli, "read_source", return_value=page.replace("product__inventory-text", "unrecognised")):
        assert run(product, [sample["detail"]], 0)["results"][0]["stock_message"] is None
    run(["product", "../wrong"], [], 2)
    run(["search", " "], [], 2)
    run(["search", "test", "--page", "2"], [], 2)
    run(search, [{}], 6)
    run(product, [cli.nzfetch.UnexpectedReply("HTTP 404")], 6)
    run(product, [cli.nzfetch.FetchError("timeout")], 5)
    run(search, [cli.nzfetch.Blocked("blocked")], 4)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="20")
    assert run(search, [limited], 4)["error"]["retry_after"] == "20"


def check_partial():
    sample = fixture()
    data = sample["search"]
    items = data["resources"]["results"]["products"]
    other = dict(items[0], title="Other", handle="other")
    items.extend([None, dict(other, price_max="1.00"), dict(other, handle="bad/handle")])
    result = run(["search", "“Sōfa”–bed’s"], [data], 0)
    m = result["meta"]
    assert "q=sofa+beds&" in m["source_url"] and m["partial"] and m["skipped_count"] == 3
    assert len(result["results"]) == 1 and "Other" in m["skipped"][1]
    items[1:] = [other, other]
    assert run(["search", "bed"], [data], 0)["meta"]["skipped_count"] == 2
    run(["search", "bed"], [dict(data, error="unavailable")], 6)
    del items[0]
    run(["search", "bed"], [data], 6)
    run(["search", "’—"], [], 2)

    page = (ROOT / "tests/fixtures/furniture.html").read_text()
    detail = page.replace("</html>", """
        <div id="collapsible-container-key_details">
        <h4 class="prd-specification__title">Maximum Load:</h4><span class="prd-specification__value">80kg</span>
        <h4 class="prd-specification__title">Colour:</h4><span class="prd-specification__value"></span></div>
        <div id="collapsible-container-product_materials">
        <h4 class="prd-specification__title">Legs:</h4><div class="prd-specification__value">Wood<br/> Steel</div></div>
        <div id="collapsible-container-warranty">
        <h4 class="prd-specification__title">Warranty Period:</h4><span class="prd-specification__value">1 Year</span></div>
        </html>""")
    product = ["product", "sample-sofa"]
    with patch.object(cli, "read_source", return_value=detail):
        response = run(product, [sample["detail"]], 0)
        row = response["results"][0]
        assert row["key_details"][0]["value"] == "80kg" and row["product_materials"][0]["value"] == "Wood, Steel"
        assert row["warranty"][0]["value"] == "1 Year" and response["meta"]["skipped"] == ["key_details (Colour)"]
        with patch.object(cli, "fetch", return_value=sample["detail"]), redirect_stdout(StringIO()) as out:
            assert cli.main(product) == 0
            assert "Wood, Steel" in out.getvalue() and "Skipped 1" in out.getvalue()
    with patch.object(cli, "read_source", return_value=detail.replace("1 Year", "<s>old</s>")):
        assert "warranty (Warranty Period)" in run(product, [sample["detail"]], 0)["meta"]["skipped"]
    width, = [line for line in page.splitlines() if "Product Width" in line]
    broken = width.replace("Product Width", "Seat Depth").split("<span")[0]
    with patch.object(cli, "read_source", return_value=page.replace(width, broken + width)):
        result = run(product, [sample["detail"]], 0)
        assert result["meta"]["skipped"] == ["product_dimensions (Seat Depth)"]
        assert result["results"][0]["dimensions"][0]["value"] == "200cm"


def check_query_and_empty_values():
    sample = fixture()
    for term in ("3-seater", "kids' bed", "Off-White"):
        response = run(["search", term], [sample["search"]], 0)
        assert dict(cli.parse_qsl(cli.urlsplit(response["meta"]["source_url"]).query))["q"] == term
    literal = run(["search", "Vēva", "--literal"], [sample["search"]], 0)
    assert "q=V%C4%93va&" in literal["meta"]["source_url"]
    page = (ROOT / "tests/fixtures/furniture.html").read_text()
    with patch.object(cli, "read_source", return_value=page.replace("110cm", "<br />&nbsp;<br>")):
        run(["product", "sample-sofa"], [sample["detail"]], 6)
    with patch.object(cli, "read_source", return_value=page.replace("200cm", "<br />200cm<br>")):
        row, = run(["product", "sample-sofa"], [sample["detail"]], 0)["results"]
        assert row["dimensions"][0]["value"] == "200cm"


def check_empty_listing():
    import io
    empty = json.loads((ROOT / "tests/fixtures/empty.json").read_text())

    def invoke(source, options):
        output = io.StringIO()
        with patch.object(cli, "fetch", return_value=source), redirect_stdout(output):
            code = cli.main(['search', 'zzqxwkplm'] + options)
        return code, output.getvalue()

    code, raw = invoke(empty, ["--json"])
    assert code == 0, raw
    data = json.loads(raw)
    assert data["results"] == [] and "No suggestions listed" in raw
    code, text = invoke(empty, [])
    assert code == 0 and "No suggestions listed" in text
    for bad in ({"resources": {"results": {}}}, dict(empty, error="maintenance"), dict(empty, next="page2")):
        assert invoke(bad, ["--json"])[0] == 6


def check_redirects():
    body = (ROOT / "tests/fixtures/empty.json").read_bytes()

    def read(destination, payload=body):
        def reply(url, **kwargs):
            return payload, "application/json", destination(url)

        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=reply):
            data = cli.lookup(["search", "zzqxwkplm"])
        return data.get("error", {}).get("code", 0)

    def equivalent(url):
        path, query = url.split("?")
        return path + "/?" + "&".join(reversed(query.split("&")))

    assert read(equivalent) == 0
    assert read(lambda url: url.split("?")[0]) == 6
    assert read(lambda url: url.split("&")[0]) == 6
    assert read(lambda url: url, b"") == 6
    assert read(lambda url: url.replace("q=zzqxwkplm", "q=other")) == 6


if __name__ == "__main__":
    check_query_and_empty_values()
    check_partial()
    check_redirects()
    check_empty_listing()
    report = audit_skill(ROOT)
    if report["ok"]:
        check_cli()
        report["checks"].extend(["furniture", "suggestions", "errors"])
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
