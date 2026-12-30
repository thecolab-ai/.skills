#!/usr/bin/env python3
"""Exercise shade prices and availability offline."""
from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
from unittest.mock import patch
import cli
from smoke_test import PAGE, URL, check_fixture
from contract_test import audit_skill


def run(args, code, data=PAGE, final=None):
    out = StringIO()

    def fetch(url, **kwargs):
        if isinstance(data, Exception):
            raise data
        return data.encode(), "text/html", url if final is None else final

    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=fetch), redirect_stdout(out):
        assert cli.main([*args, "--json"]) == code
    result = json.loads(out.getvalue())
    assert result["meta"]["source_url"].startswith(cli.BASE)
    assert result["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert result["error"]["code"] == code and not result["results"]
    return result


def checks():
    check_fixture()
    query = [URL]
    assert run([URL, "--find", "test-2"], 0)["results"][0]["in_stock"] is False
    assert run([URL, "--find", "Tēst–2"], 0)["results"][0]["sku"] == "TEST-2"
    marked = PAGE.replace('"sku": "TEST-1"', '"sku": "TEST-1", "gtin": "012345678901"')
    single = run([URL, "--find", "012345678901"], 0, marked)["results"]
    assert len(single) == 1 and single[0]["gtin"] == "012345678901"
    assert run([URL + "?optionid=1"], 0, marked)["results"] == single
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(marked.encode(), "", URL)) as fetch, \
            redirect_stdout(StringIO()) as text:
        assert cli.main([URL + "?optionid=1"]) == 0
    assert fetch.call_args.args == (URL,) and "GTIN 012345678901" in text.getvalue()
    assert "Green" not in text.getvalue()
    run([URL + "?optionid=1", "--find", "green"], 2)
    run([URL + "?optionid=3"], 2)
    run([URL + "?optionid=1&optionid=2"], 2)
    run([URL, "--find", "012345"], 2, marked)
    for malformed in ("012345678901-", "0123'45678901", "01234567890¹"):
        run([URL, "--find", malformed], 2, marked)
    assert run(query, 0, marked.replace("012345678901", "odd"))["results"][0]["gtin"] is None
    assert run([URL, "--find", "cream"], 0)["meta"]["returned"] == 1
    for args in ([URL + "?key=2"], [URL, "--find", " "], [URL, "--find", "purple"],
                 [URL, "--page", "2"], [URL.replace(cli.HOST, "example.org")]):
        run(args, 2)
    for page in ("", PAGE[:-10], PAGE.replace("productData", "unknown"), PAGE.replace("NZD", "AUD"),
                 PAGE.replace('ID": "12"', 'ID": "34"'), PAGE.replace("inStock", "missing"),
                 PAGE.replace("priceCurrency", "validThrough"), PAGE.replace("EACH", "")):
        run(query, 6, page)
    for old, new in (("3.9", "8.0"), ("3.9", "0"), ("OutOfStock", "InStock"), ("NZD", "AUD"),
                     ("TEST-2", "TEST-3"), ('"priceCurrency"', '"validThrough": "2000-01-01", "priceCurrency"'),
                     ('"inStock": false', '"inStock": null')):
        bad = PAGE.replace(old, new, 1)
        data = run(query, 0, bad)
        assert data["meta"]["partial"] and data["meta"]["skipped"] == ["optionid=2"]
        assert data["results"][0]["sku"] == "TEST-1"
    assert run([URL, "--find", "Green"], 6, bad)["meta"]["skipped"] == ["optionid=2"]
    raw = PAGE.split("var productData = ")[1].split(";")[0]
    record = json.loads(raw)
    variants = PAGE.split('type="application/ld+json">')[1].split("</script>")[0]
    one_sided = PAGE.replace(raw, json.dumps(dict(record, options=[])))
    run(query, 6, one_sided)
    empty = one_sided.replace(variants, json.dumps(dict(json.loads(variants), hasVariant=[])))
    run(query, 6, empty)
    run(query, 6, final=cli.BASE + "/")
    record["options"].append(record["options"][0])
    dup = run(query, 0, PAGE.replace(raw, json.dumps(record)))
    assert dup["meta"]["skipped_count"] == 2 and dup["meta"]["returned"] == 1
    record["options"] = record["options"][1:2]
    missing = run(query, 0, PAGE.replace(raw, json.dumps(record)))
    assert missing["meta"]["partial"] and missing["meta"]["skipped_count"] == 1
    run(query, 4, cli.nzfetch.Blocked("403"))
    run(query, 5, cli.nzfetch.FetchError("timeout"))
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="30")
    assert run(query, 4, limited)["error"]["retry_after"] == "30"
    out = StringIO()
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(bad.encode(), "", URL)), redirect_stdout(out):
        assert cli.main(query) == 0
    assert "Partial" in out.getvalue() and "optionid=2" in out.getvalue()


if __name__ == "__main__":
    import cli
    assert cli.plain("Hawke’s  Bāy 2026–27") == cli.plain("Hawke's Bay 2026-27") == "hawkes bay 2026 27"
    assert cli.plain(" ’ ") == ""
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        checks()
        report["checks"].extend(["product options", "NZD and stock", "filters", "errors"])
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
