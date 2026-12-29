#!/usr/bin/env python3
"""Offline Lighting Illusions Australia checks."""
from contextlib import redirect_stdout
import io
import json
import sys
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import ITEM, PAGE, fixture_checks, run

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import audit_skill  # noqa: E402


def hostile_checks():
    with patch.object(cli, "fetch_text", return_value=PAGE) as fetch:
        for args in ([""], ["../" + ITEM], ["https://example.org/" + ITEM], [ITEM, "--page", "2"]):
            assert run(*args)[0] == 2
        fetch.assert_not_called()
        assert run("another-123")[0] == 6
        assert run(cli.ROOT + ITEM)[0] == 0
        streamed = PAGE.replace("<html>", '<html><template id="B:0"></template><div hidden id="S:0">')
        streamed = streamed.replace("</html>", '</div><script type="abcd-text/javascript">$RC("B:0","S:0")</script></html>')
        fetch.return_value = streamed
        assert run(ITEM)[0] == 6
        loader = ('<script src="/cdn-cgi/scripts/1234/cloudflare-static/rocket-loader.min.js" '
                  'data-cf-settings="abcd-|49" defer></script>')
        fetch.return_value = streamed.replace("</html>", loader + "</html>")
        assert run(ITEM)[0] == 0
        for key in ("</html>", "123456", "399.00", "AUD", "dimensionData", "specsData", "performanceSpecsData", "sku", "productID", "Fan |"):
            fetch.return_value = PAGE.replace(key, "changed", 1)
            assert run(ITEM)[0] == 6, key
        for value in ("", "$L10", "�"):
            fetch.return_value = PAGE.replace("262 RPM", value)
            code, data = run(ITEM)
            meta = data["meta"]
            assert code == 0 and meta["partial"] and meta["skipped_count"] == 1
            assert meta["skipped"] == ["performance row 1 / RPM High"]
            assert meta["counts"]["performance"] == 0 and meta["total"] == len(data["results"]) == 2
        fetch.return_value = PAGE.replace("262 RPM", "").replace("340mm", "").replace("Yes", "")
        assert run(ITEM)[0] == 6
        fetch.return_value = "<html><title>Not Found</title></html>"
        assert run("unknown-999999999")[0] == 2
        fetch.return_value = "<html><title>Not Found</title>"
        assert run(ITEM)[0] == 6
        fetch.return_value = ""
        assert run(ITEM)[0] == 6
        fetch.side_effect = cli.nzfetch.FetchError("not found")
        fetch.side_effect.status = 404
        assert run(ITEM)[0] == 2
        fetch.side_effect = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
        code, doc = run(ITEM)
        assert code == 4 and doc["error"]["retry_after"] == "120"
        fetch.side_effect = cli.nzfetch.Blocked("HTTP 403")
        assert run(ITEM)[0] == 4
        fetch.side_effect = cli.nzfetch.FetchError("timeout")
        assert run(ITEM)[0] == 5


def check_option():
    page = PAGE.replace("Fan | White", "Fān’s — White").replace("Fan - White", "Fans - White")
    page = page.replace('"mpn":', '"brand":{"name":"Sample"},"gtin13":"0123456789012","mpn":')
    with patch.object(cli, "fetch_text", return_value=page) as fetch:
        code, data = run(" " + cli.ROOT + ITEM + "/ ")
        assert code == 0 and fetch.call_args.args[0] == cli.ROOT + ITEM
        assert data["meta"]["brand"] == "Sample" and data["meta"]["gtin13"] == "0123456789012"
        assert data["meta"]["name"] == "Fans - White"
        fetch.return_value = page.replace("262 RPM", "")
        with redirect_stdout(io.StringIO()) as out:
            assert cli.main([ITEM]) == 0
            assert all(x in out.getvalue() for x in ("Sample", "0123456789012", "Skipped 1", "RPM High"))
        fetch.return_value = page.replace("0123456789012", "unknown")
        assert run(ITEM)[1]["meta"]["gtin13"] is None

    # Live tables sit inside product and can cross script boundaries.
    prefix, raw = PAGE.split("self.__next_f.push(")
    payload = json.loads(raw.split(")</script>")[0])[1]
    obj = json.loads(payload)
    product = obj.pop("product")
    product.update(obj)
    product["dimensionData"].insert(0, None)
    encoded = json.dumps({"product": product}, separators=(",", ":"))
    split = encoded.index("Remote Included") + 3

    def chunk(value):
        return "self.__next_f.push(" + json.dumps([1, value]) + ")</script>"

    # Additional component properties used to be harmless. A duplicate
    # field must never silently select another product or SKU.
    for data in (payload, encoded):
        for layout in (1, {"label": "{", "options": [{"colour": "white"}]}):
            extra = '{"layout":' + json.dumps(layout) + ',' + data[1:]
            with patch.object(cli, "fetch_text", return_value=prefix + chunk(extra) + "</html>"):
                assert run(ITEM)[0] == 0
        for duplicate in ('"id":456', '"sku":"999999"'):
            changed = data.replace('"sku":"123456"', '"sku":"123456",' + duplicate)
            with patch.object(cli, "fetch_text", return_value=prefix + chunk(changed) + "</html>"):
                assert run(ITEM)[0] == 6

    page = prefix + chunk(encoded[:split]) + "<script>" + chunk(encoded[split:]) + "</html>"
    with patch.object(cli, "fetch_text", return_value=page) as fetch:
        code, doc = run(ITEM)
        assert code == 0 and doc["meta"]["skipped"] == ["dimensions row 1 / unnamed field"]
        assert len(doc["results"]) == 3 and doc["results"][1]["value"] == "340mm"
        fetch.return_value = page.replace("</html>", "<script>" + chunk(encoded) + "</html>")
        assert run(ITEM)[0] == 6


def check_redirects():
    url = cli.ROOT + ITEM
    equivalent = url + "/"
    body = PAGE.replace(url, equivalent)
    for final, code in ((equivalent, 0), (cli.ROOT, 6)):
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(body.encode(), "text/html", final)):
            assert run(ITEM)[0] == code


if __name__ == "__main__":
    check_option()
    check_redirects()
    result = audit_skill(Path(__file__).resolve().parents[1])
    if result["ok"]:
        fixture_checks()
        hostile_checks()
        result["checks"].extend(["fan specifications", "failures"])
    print(json.dumps(result))
    sys.exit(0 if result["ok"] else 1)
