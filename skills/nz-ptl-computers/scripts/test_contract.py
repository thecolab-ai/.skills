#!/usr/bin/env python3
"""Deterministic listing checks."""
from contextlib import redirect_stdout, redirect_stderr
from io import StringIO
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import PAGE, check_fixture


def run(args, code, page=PAGE, final=None):
    output = StringIO()

    def fetch(url, **kwargs):
        if isinstance(page, Exception):
            raise page
        return page.encode(), "text/html", url if final is None else final

    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=fetch), redirect_stdout(output):
        assert cli.main([*args, "--json"]) == code
    result = json.loads(output.getvalue())
    assert result["meta"]["source_url"].startswith(cli.BASE)
    assert result["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert result["results"] == [] and result["error"]["code"] == code
    return result


def listing_checks():
    search = ["adapter", "--page", "2"]
    specs = """<table><td style="width: 50%;"><strong>Processor Speed:</strong> 2.4GHz</td>
        <td><strong>Processor:</strong> Core i5</td><td><strong>Optical Drive:</strong> None</td>
        <td><strong>Screen Size:</strong> 15.6</td><td><strong>Web Cam?:</strong> YES</td></table>"""
    run(search, 6, PAGE.replace("28.69", "<del>28.69</del>"))
    run(search, 6, PAGE.replace("</html>", "<link rel='next' href='?per_page=3'></html>"))
    good = PAGE.replace("</li>", specs + "</li>")
    row, = run(search + ["--model", "“sku–xyz”"], 0, good)["results"]
    assert row["specifications"] == {"Processor Speed": "2.4GHz", "Processor": "Core i5",
                                     "Optical Drive": "None", "Screen Size": "15.6", "Web Cam?": "YES"}
    assert run(search, 0, good.replace(" 15.6", ""))["results"][0]["specifications"].get("Screen Size") is None
    run(search + ["--model", "SKU-X"], 2, good)
    extra = PAGE[PAGE.index("<li"):PAGE.index("</html>")].replace("SKU-XYZ", "SKU-ABC").replace("A42", "B88")
    repeated = good.replace("</html>", extra * 2 + "</html>").replace("21 - 21 of 21", "21 - 23 of 23")
    data = run(search, 0, repeated)
    assert data["results"] == [row] and data["meta"]["skipped_count"] == 2
    assert all("SKU-ABC" in entry for entry in data["meta"]["skipped"])
    # A bad stock field does not make the other price for this SKU unambiguous.
    damaged = repeated.replace(extra, extra.replace("28.69", "49.99").replace("30+", "?"), 1)
    mixed = run(search, 0, damaged)
    assert mixed["results"] == [row] and mixed["meta"]["skipped_count"] == 2
    run(search + ["--model", "SKU-ABC"], 6, damaged)
    run(search, 6, good.replace("</html>", "EStore SKU: SKU-OUTSIDE</html>"))
    run(search, 6, good.replace("</li>", "EStore SKU: ?</li>"))
    for marker in ("EStore SKU:", "+GST", "Stock:", "28.69"):
        bad = extra.replace(marker, "?")
        mixed = good.replace("</html>", bad + "</html>").replace("21 - 21 of 21", "21 - 22 of 22")
        out = run(search, 0, mixed)
        assert out["results"] == [row] and out["meta"]["partial"]
        assert out["meta"]["skipped"] == ["listing 22 (SKU-ABC)"] and out["meta"]["skipped_count"] == 1
        assert run(search + ["--model", "B88"], 6, mixed)["meta"]["skipped_count"] == 1
    url = cli.SEARCH + "Power+Adapter&per_page=2"
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(mixed.encode(), "", url)), \
            redirect_stdout(StringIO()) as out, redirect_stderr(StringIO()) as err:
        assert cli.main(search) == 0
        assert "Processor: Core i5" in out.getvalue() and "Skipped 1 listing 22 (SKU-ABC)" in err.getvalue()


def check_cli():
    sample = (Path(__file__).resolve().parents[1] / "tests/fixtures/empty.html").read_text()
    assert cli.parse(sample, "zzqxxvvq", 1, "")[0] == []
    empty = sample.replace("zzqxxvvq", "Power Adapter")
    result = run(["adapter"], 0, empty, final=cli.SEARCH + "Power+Adapter")
    assert result["results"] == [] and "No products listed" in result["meta"]["note"]
    reply = (empty.encode(), "text/html", cli.SEARCH + "Power%20Adapter")
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=reply), redirect_stdout(StringIO()) as out:
        assert cli.main(["adapter"]) == 0 and "No products listed" in out.getvalue()
    run(["adapter", "--page", "2"], 6, empty)
    run(["adapter", "--page", "2"], 2, empty.replace("1 - 0", "21 - 0"))
    run(["adapter"], 6, empty, final=cli.SEARCH + "Laptop")
    run(["adapter", "--page", "2"], 6, final=cli.SEARCH + "Power%20Adapter")
    for bad in (empty.replace("1 - 0", "0 - 0"), empty.replace("</ul>", "Offline</ul>"),
                empty.replace("<ul ", "<div "), empty.replace("</html>", "<a rel='next'></a></html>"),
                PAGE.replace("21 - 21 of 21", "1 - 0 of 0")):
        run(["adapter"], 6, bad)
    check_fixture()
    search = ["adapter", "--page", "2"]
    assert run(search, 0)["meta"]["category_total"] == 21
    run(["adapter"], 6)
    run(["adapter", "--page", "0"], 2)
    run(["adapter", "--page", "3"], 2)
    run(["invalid"], 2)
    run(search + ["--model", "X99"], 2)
    run(search + ["--model", " "], 2)
    rows = run(search, 0, PAGE.replace("30+", "0"))["results"]
    assert rows[0]["stock_label"] == "0"
    extra = PAGE[PAGE.index("<li"):PAGE.index("</html>")]
    duplicate = PAGE.replace("</html>", extra + "</html>").replace("21 - 21 of 21", "21 - 22 of 22")
    run(search, 6, duplicate)
    for old, new in (("Stock:", "Quantity:"), ("30+", "?"), ("+GST", "inc GST"), ("28.69", "TBC"),
                     ("</html>", ""), ("21 of 21", "22 of 22"), ("Power Adapter", "Monitor"),
                     ("SKU: SKU-XYZ", "SKU: SKU-WRONG")):
        run(search, 6, PAGE.replace(old, new))
    run(search, 6, "")
    run(search, 5, cli.nzfetch.FetchError("timeout"))
    run(search, 4, cli.nzfetch.Blocked("blocked"))
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="60")
    assert run(search, 4, limited)["error"]["retry_after"] == "60"


if __name__ == "__main__":
    assert cli.plain("Hawke’s Bay – Café") == cli.plain("Hawkes Bay - Cafe")
    assert cli.plain(" ’ ") == ""
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        listing_checks()
        check_cli()
        report["checks"].extend(["stock labels and tax", "page coverage", "errors"])
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
