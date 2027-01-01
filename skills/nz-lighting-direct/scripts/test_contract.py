#!/usr/bin/env python3
"""Exercise showroom responses offline."""
from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
from unittest.mock import patch
import cli
from smoke_test import PAGE, check_fixture
from contract_test import audit_skill


def run(code, args, data):
    out = StringIO()
    with patch.object(cli, "fetch_text", side_effect=[data]), redirect_stdout(out):
        assert cli.main([*args, "--json"]) == code
    result = json.loads(out.getvalue())
    assert result["meta"]["source_url"].startswith(cli.BASE)
    assert result["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert result["error"]["code"] == code and not result["results"]
    return result


def checks():
    check_fixture()
    query = ["sample"]
    assert run(0, query + ["--store", "Nór’th"], PAGE)["results"][0]["location_id"] == "111"
    assert run(0, query + ["--store", "nORTH"], PAGE)["results"][0]["location_id"] == "111"
    for args in (["../cart"], ["sample?variant=15"], query + ["--store", " "],
                 query + ["--store", "unknown"], query + ["--page", "2"]):
        run(2, args, PAGE)
    for page in ("", PAGE[:-10], PAGE.replace("15", "99", 1), PAGE.replace("/sample", "/wrong", 1),
                 PAGE.replace("Our other showrooms", "Other"), PAGE.replace("data-no-results", "changed"),
                 PAGE.replace("card-status", "missing"), PAGE.replace("</html>", '<a rel="next"></html>')):
        run(6, query, page)
    for old, new in (("Out of stock", "In stock"), ("card-name", "unreadable"),
                     ("1 Test Road", "Something else"), ('data-click-collect="true"', 'data-click-collect="false"'),
                     ("Out of stock", "<s>Out of stock</s>"), ("data-available", "unknown")):
        bad = PAGE.replace(old, new, 1)
        d = run(0, query, bad)
        assert d["meta"]["partial"] and d["meta"]["skipped"] == ["card 1 (North)"]
        assert d["meta"]["returned"] == 2 and d["meta"]["skipped_count"] == 1
        run(6, query + ["--store", "north"], bad)
    dup = run(0, query, PAGE.replace("112", "111"))
    assert dup["meta"]["skipped_count"] == 2 and dup["results"][0]["showroom"] == "East"
    run(4, query, cli.nzfetch.Blocked("403"))
    run(5, query, cli.nzfetch.FetchError("timeout"))
    missing = cli.nzfetch.UnexpectedReply("HTTP 404")
    missing.status = 404
    result = run(2, query, missing)
    assert "handle" in result["error"]["message"] and "404" in result["error"]["message"]
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="30")
    assert run(4, query, limited)["error"]["retry_after"] == "30"
    out = StringIO()
    with patch.object(cli, "fetch_text", return_value=bad), redirect_stdout(out):
        assert cli.main(query) == 0
    assert "Partial" in out.getvalue() and "card 1 (North)" in out.getvalue()


def check_empty():
    import re
    empty = re.sub(r"(<ul[^>]*>).*?</ul>", r"\1</ul>", PAGE, flags=re.S)
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(PAGE.encode(), "text/html", cli.BASE)):
        assert cli.lookup(["sample"])["error"]["code"] == 6
    run(6, ["sample"], empty)
    run(6, ["sample"], PAGE.replace("<ul ", "<!--<ul ").replace("</ul>", "</ul>-->"))
    run(6, ["sample"], PAGE.replace("</html>", "<a rel = next>Next</a></html>"))
    mixed = re.sub(r"(<ul[^>]*>).*?</ul>", r"\1</ul>", PAGE, count=1, flags=re.S)
    data = run(0, ["sample"], mixed)
    assert data["results"] and "Click & Collect" in data["meta"]["note"]
    assert data["meta"]["partial"] and not data["meta"]["paging_complete"]
    assert data["meta"]["total"] is None
    run(6, ["sample", "--store", "North"], mixed)
    run(6, ["sample"], empty.replace("</ul>", "Unavailable</ul>"))
    run(6, ["sample"], PAGE.replace("<li ", "<card "))


def check_locations():
    url = cli.BASE + "/products/sample"
    raw = PAGE.encode().replace(b"1 Test", b"1 T\xffst")
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(raw, "text/html", url)):
        m = cli.lookup(["sample"])["meta"]
        assert m["returned"] == 2 and m["skipped"] == ["card 1 (North)"]
    run(6, ["sample"], PAGE.replace("Example light", "Bad \ufffd"))
    assert run(0, ["sample"], PAGE.replace(">123<", ">1\ufffd3<"))["meta"]["sku"] is None
    duplicate = PAGE.replace("112", "111").replace("1 Test Road", "Changed", 1)
    assert [r["location_id"] for r in run(0, ["sample"], duplicate)["results"]] == ["113"]
    run(6, ["sample", "--store", "West"], duplicate)
    page = PAGE.replace("1 Test Road", "1 Test Road, Whangarei 0110").replace(
        "2 Test Road", "2 Test Road, Whangarei 0112").replace("3 Test Road", "3 Whangarei Road, Napier 4110")
    for query, names in (("Whāngārei", ["North", "West"]), ("0110", ["North"]),
                         ("Whangarei–0112", ["West"]), ("Napier", ["East"])):
        rows = run(0, ["sample", "--store", query], page)["results"]
        assert [r["showroom"] for r in rows] == names
    run(2, ["sample", "--store", "011"], page)
    assert run(0, ["sample"], PAGE)["meta"]["collect_only"] is None
    message = "This oversized item is available for in-store collection only."
    restricted = page.replace('data-variant-id="15">', 'data-variant-id="15" data-collect-only="true">'
                              f'<div class="ld-sa__delivery rte"><p>{message}</p></div>')
    result = run(0, ["sample", "--store", "East"], restricted)
    assert result["meta"]["collect_only"] is True and "collection only" in result["meta"]["note"]
    assert not result["results"][0]["supports_click_collect"]
    conflict = restricted.replace('collect-only="true"', 'collect-only="false"')
    assert run(0, ["sample"], conflict)["meta"]["collect_only"] is None
    normal = conflict.replace(message, "Free shipping on online orders over $200*")
    assert run(0, ["sample"], normal)["meta"]["collect_only"] is False
    for notice in ("Shipping unavailable", "No shipping", "Free shipping on online orders \ufffd"):
        assert run(0, ["sample"], conflict.replace(message, notice))["meta"]["collect_only"] is None
    negated = restricted.replace("is available", "is not available")
    assert run(0, ["sample"], negated)["meta"]["collect_only"] is None


if __name__ == "__main__":
    check_locations()
    check_empty()
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        checks()
        report["checks"].extend(["showrooms", "stock labels", "collection flags", "errors"])
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
