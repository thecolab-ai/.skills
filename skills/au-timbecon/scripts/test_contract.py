#!/usr/bin/env python3
"""Offline Timbecon branch count checks."""
import json
import sys
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import PAGE, PRODUCT, SEARCH, fixture_checks, run

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import audit_skill  # noqa: E402


def hostile_checks():
    with patch.object(cli, "get") as fetch:
        for args in ([" "], ["a?b"], ["CPC-100", "--page", "2"]):
            assert run(*args)[0] == 2
        fetch.assert_not_called()
        fetch.side_effect = ['{"resources":{"results":{"products":[]}}}']
        assert run("unknown")[0] == 0
        fetch.side_effect = [SEARCH, PRODUCT]
        assert run("wrong")[0] == 2
        fetch.side_effect = [SEARCH, PRODUCT, PAGE.replace("<link ", "<!--<link ").replace("<meta ", "--><meta ", 1)]
        assert run("N-813219")[0] == 6
        for key in ("</html>", "N-813219", "AUD", "82.90", "true", "store-availability__qty"):
            fetch.side_effect = [SEARCH, PRODUCT, PAGE.replace(key, "changed")]
            assert run("N-813219")[0] == 6, key
        for key, branch in (("Balcatta", "Balcatta, WA"), ("10+", "Melbourne, VIC"),
                            ('data-store="M"', "Melbourne, VIC")):
            fetch.side_effect = [SEARCH, PRODUCT, PAGE.replace(key, "changed")]
            code, doc = run("N-813219")
            assert code == 0 and doc["meta"]["skipped"] == [branch]
            assert doc["meta"]["skipped_count"] == 1 and doc["meta"]["partial"]
            assert len(doc["results"]) == 2 and all(r["branch"] != branch for r in doc["results"])
        duplicate = PAGE.replace("Balcatta, WA", "Melbourne, VIC").replace('data-store="B"', 'data-store="M"')
        fetch.side_effect = [SEARCH, PRODUCT, duplicate]
        code, doc = run("N-813219")
        assert not code and doc["meta"]["skipped"] == ["Melbourne, VIC", "Balcatta, WA"]
        assert [r["branch"] for r in doc["results"]] == ["Canning Vale, WA"]
        fetch.side_effect = [SEARCH, PRODUCT, duplicate.replace("10+", "unknown")]
        code, doc = run("N-813219")
        assert not code and doc["meta"]["skipped"] == ["Melbourne, VIC", "Balcatta, WA"]
        assert [r["branch"] for r in doc["results"]] == ["Canning Vale, WA"]
        for changed in ("", "{}", PRODUCT.replace("8290", "7890"), PRODUCT.replace("true", "false"),
                        PRODUCT.replace("N-813225", "N-813219"), PRODUCT.replace("variants", "new")):
            fetch.side_effect = [SEARCH, changed, PAGE]
            assert run("N-813219")[0] == 6
        fetch.side_effect = [SEARCH, PRODUCT, PAGE]
        assert run("N-813225")[0] == 6
        fetch.side_effect = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
        code, doc = run("N-813219")
        assert code == 4 and doc["error"]["retry_after"] == "120"
        fetch.side_effect = cli.nzfetch.Blocked("HTTP 403")
        assert run("N-813219")[0] == 4
        fetch.side_effect = cli.nzfetch.FetchError("timeout")
        assert run("N-813219")[0] == 5


def check_options():
    data = json.loads(PRODUCT)
    data["variants"][0] = None
    data["variants"][1]["compare_at_price"] = 9990
    page = PAGE.replace("</html>", '<s class="price__was">$99.90\n</s></html>')
    with patch.object(cli, "get") as fetch:
        fetch.side_effect = [SEARCH, json.dumps(data), page]
        code, doc = run("“n‑813219”")
        assert not code and doc["meta"]["compare_at_aud"] == "99.90"
        assert doc["meta"]["skipped"] == ["variant 1"] and doc["meta"]["skipped_count"] == 1
        assert doc["meta"]["price_aud"] == "82.90" and len(doc["results"]) == 3
        fetch.side_effect = [SEARCH, json.dumps(data), page.replace("99.90", "90.90")]
        assert run("N-813219")[1]["meta"]["compare_at_aud"] is None
        fetch.side_effect = [SEARCH, json.dumps(data)]
        assert run("N-813207")[0] == 6
        assert cli.normalise("‘CPC—1ŌŌ’") == "CPC-1OO"
        # A near match in the feed must not hide a distinct, exact SKU.
        near = PRODUCT.replace("N-813225", "N-81'3219")
        fetch.side_effect = [SEARCH, near, PAGE]
        assert run("N-813219")[0] == 0


def check_empty():
    import io
    from contextlib import redirect_stdout, redirect_stderr
    empty = (Path(__file__).resolve().parents[1] / "tests/fixtures/empty.json").read_text()
    for flags in (["--json"], []):
        out = io.StringIO()
        with patch.object(cli, "get", return_value=empty), redirect_stdout(out), redirect_stderr(out):
            assert cli.main(["ZQXJ982734", *flags]) == 0, out.getvalue()
        if flags:
            data = json.loads(out.getvalue())
            assert data["results"] == [] and data["meta"]["source_url"] and data["meta"]["retrieved_at"]
        assert "No products suggested" in out.getvalue()


def check_redirects():
    body = (Path(__file__).resolve().parents[1] / "tests/fixtures/empty.json").read_bytes()

    def reply(url, **options):
        path, query = url.split("?")
        reordered = "&".join(reversed(query.split("&")))
        final = path + "/?" + reordered.replace("%5B", "[").replace("%5D", "]")
        return body, "application/json", final

    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=reply):
        assert run("ZQXJ982734")[0] == 0
    for target in (lambda url: url.split("?")[0], lambda url: url.replace("ZQXJ982734", "changed"),
                   lambda url: url.replace("?", "/other?")):
        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=lambda url, **kw: (body, "application/json", target(url))):
            assert run("ZQXJ982734")[0] == 6
    # A second array must not silently overwrite evidence of records.
    duplicate = body.replace(b'"products":', b'"products": [{}], "products":', 1)
    for bad in (duplicate, b"", b"<html>Maintenance</html>", json.dumps(dict(json.loads(body), error="offline")).encode()):
        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=lambda url, **kw: (bad, "application/json", url)):
            assert run("ZQXJ982734")[0] == 6


if __name__ == "__main__":
    check_options()
    check_redirects()
    check_empty()
    result = audit_skill(Path(__file__).resolve().parents[1])
    if result["ok"]:
        fixture_checks()
        hostile_checks()
        result["checks"].extend(["prices", "store labels", "failures"])
    print(json.dumps(result))
    sys.exit(0 if result["ok"] else 1)
