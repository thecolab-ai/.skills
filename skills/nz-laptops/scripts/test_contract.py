#!/usr/bin/env python3
"""Deterministic listing checks."""
from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import SALE, PRODUCT, check_fixture


def run(args, code, page=SALE):
    output = StringIO()
    with patch.object(cli, "fetch_text", side_effect=[page]), redirect_stdout(output):
        assert cli.main([*args, "--json"]) == code
    result = json.loads(output.getvalue())
    assert result["meta"]["source_url"].startswith(cli.BASE)
    assert result["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert result["results"] == [] and result["error"]["code"] == code
    return result


def check_cli():
    check_fixture()
    search = ["sale"]
    empty = SALE.split("<div")[0] + "</html>"
    run(search, 6, empty)
    run(search, 6, SALE.replace("<div", "<!--<div", 1).replace("</html>", "--></html>"))
    run(search, 6, SALE.replace("</html>", "<a rel = next>Next</a></html>"))
    run(search, 6, SALE.replace("WS_PLItem", "changed"))
    run(search, 6, empty.replace("</html>", "Unavailable</html>"))
    run(search, 6, empty.replace("</html>", "<a rel='next'></a></html>"))
    product = ["product", "12345"]
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(PRODUCT.encode(), "text/html", cli.BASE)):
        assert cli.lookup(product)["error"]["code"] == 6
    assert run(search, 0)["meta"]["paging_complete"]
    run(["product", "../wrong"], 2)
    run(search + ["--page", "2"], 2)
    run(search, 6, SALE + SALE)
    run(search, 6, SALE.replace("</html>", '<a rel="next"></a></html>'))
    item = run(product, 0, PRODUCT.replace("Condition:", "Grade:").replace("Warranty:", "Cover:"))
    assert item["results"][0]["condition"] is None and item["results"][0]["warranty"] is None
    item = run(product, 0, PRODUCT.replace("<strike>$1,595.00</strike>&nbsp;", "").replace("Stock: 1", "Stock: 0"))
    assert item["results"][0]["struck_nzd"] is None and item["results"][0]["stock_units"] == 0
    for old, new in (("Stock: 1", "Stock: TBC"), ("493", "492"), ("$1,495.00", "POA"),
                     ("</html>", ""), ("12345", "54321"), ("503", "505")):
        run(product, 6, PRODUCT.replace(old, new))
    run(search, 6, "")
    run(search, 5, cli.nzfetch.FetchError("timeout"))
    run(search, 4, cli.nzfetch.Blocked("blocked"))
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="60")
    assert run(search, 4, limited)["error"]["retry_after"] == "60"


def regressions():
    extra = SALE[SALE.index("<div"):].replace("12345", "54321")
    for bad in (extra.replace("Stock: 1", "Stock: ?"), extra.replace("1,495.00", "POA"),
                extra.replace("WS_PLItem_248", "unknown"), extra.replace("54321", "12345")):
        data = run(["sale"], 0, SALE.replace("</html>", bad))
        assert [r["product_id"] for r in data["results"]] == ["12345"]
        meta = data["meta"]
        assert meta["returned"] == meta["skipped_count"] == 1 and meta["total"] == 2
        assert meta["skipped"] == ["card 2 (ID " + ("54321" if "54321" in bad else "12345") + ")"]
        assert "Skipped 1" in meta["note"]
    broken = extra.replace("/Product.aspx?ID=", "/changed/")
    assert run(["sale"], 0, SALE.replace("</html>", broken))["meta"]["skipped"] == ["card 2"]
    # A link after the card must never be attached to a different computer.
    outside = broken.replace("</html>", '<a href="/Product.aspx?ID=55555">Other</a></html>')
    partial = run(["sale"], 0, SALE.replace("</html>", outside))
    assert [r["product_id"] for r in partial["results"]] == ["12345"]
    assert partial["meta"]["skipped"] == ["card 2"]
    run(["sale"], 6, SALE.replace("</a></div>", "</a>"))
    ambiguous = extra.replace("</a>", '</a><a href="/Product.aspx?ID=55555"></a>')
    assert run(["sale"], 0, SALE.replace("</html>", ambiguous))["meta"]["skipped"] == ["card 2"]
    run(["sale"], 6, SALE.replace("Stock: 1", "Stock: ?"))
    fields = ["Model: Example", "Operating–System : Example OS", "In the Box: Charger",
              "Battery: Unknown", "Nōte: Trackpad fault"]
    page = PRODUCT.replace("Trackpad fault", "<br>".join(fields))
    row, = run(["product", "12345"], 0, page)["results"]
    assert [row[k] for k in ("model", "operating_system", "in_the_box", "battery", "note")] == fields
    assert row["seller_text"][1:-1] == fields
    repeated = page.replace("Model: Example", "Model: First<br>Model: Second")
    assert run(["product", "12345"], 0, repeated)["results"][0]["model"] is None


if __name__ == "__main__":
    regressions()
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        check_cli()
        report["checks"].extend(["grade and notes", "sale coverage", "errors"])
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
