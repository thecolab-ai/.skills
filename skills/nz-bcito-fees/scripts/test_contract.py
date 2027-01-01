#!/usr/bin/env python3
"""Offline BCITO table checks."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import INDEX, PAGE, fixture


def invoke(code, args=("example",), index=INDEX, page=PAGE, final=None):
    replies = iter((index, page))

    def response(url, **kwargs):
        value = next(replies)
        if isinstance(value, Exception):
            raise value
        return value.encode(), "text/html", (final or url) if url == cli.URL else url

    out = io.StringIO()
    with redirect_stdout(out), patch.object(cli.nzfetch, "fetch_bytes", side_effect=response):
        assert cli.main([*args, "--json"]) == code, out.getvalue()
    doc = json.loads(out.getvalue())
    assert doc["meta"]["source_url"].startswith(cli.URL) and doc["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert doc["error"]["code"] == code and not doc["results"]
    return doc


def check():
    fixture()
    invoke(6, final=cli.URL + "another/")
    invoke(0, final=cli.URL.rstrip("/"))
    assert invoke(0, [])["results"][0]["slug"] == "example"
    result = invoke(0)
    assert result["meta"]["total"] == 3 and result["results"][0]["first_year"] == "$1,200"
    assert result["meta"]["qualification"] == "Level 2"
    assert invoke(0, page=PAGE.replace(r'\"Level 2\"', 'null'))["meta"]["qualification"] is None
    named = INDEX.replace("Example", "Frame &amp; Truss")
    page = PAGE.replace(">Example</h1>", ">Frame and Truss</h1>")
    for query in ("“Frame” & Trūss", "frame–and–truss"):
        assert invoke(0, [query], named, page)["meta"]["source_url"].endswith("/example/")
    page = PAGE.replace("Additional strands", "Additional strands<ul><li>Roof truss</li><li>Wall frame</li></ul>")
    assert invoke(0, page=page)["results"][1]["list_items"] == ["Roof truss", "Wall frame"]
    with patch.object(cli, "get", side_effect=[INDEX, page]), redirect_stdout(io.StringIO()) as out:
        assert cli.main(["example"]) == 0
    assert "Level 2" in out.getvalue() and "• Roof truss" in out.getvalue()
    paragraphs = PAGE.replace("Additional strands", "Additional strands<p>• Roof truss</p><p>• Wall frame</p>")
    strand = invoke(0, page=paragraphs)["results"][1]
    assert strand["list_items"] == ["Roof truss", "Wall frame"]
    assert strand["subject"] == "Additional strands • Roof truss • Wall frame"
    broken = PAGE.replace(r'\"content_rows\":[', r'\"content_rows\":[null,{},', 1)
    mixed = invoke(0, page=broken)
    assert mixed["results"] == result["results"] and mixed["meta"]["partial"]
    assert mixed["meta"]["skipped_count"] == 2 and "Table 1 row 2" in mixed["meta"]["skipped"][1]
    directory = INDEX.replace("</body>", '<a href="/find-a-trade/other/">Other</a></body>')
    for args in ([], ["example"]):
        mixed = invoke(0, args, index=directory)
        assert mixed["meta"]["partial"] and mixed["meta"]["skipped_count"] == 1
        assert "other" in mixed["meta"]["skipped"][0] and mixed["results"]
    invoke(6, ["other"], index=directory)
    orphan = INDEX.replace('self.__next_f.push(', r'self.__next_f.push([1,"{\"trade_page\":\"/find-a-trade/other/\"}"]);self.__next_f.push(')
    assert "other" in invoke(0, [], index=orphan)["meta"]["skipped"][0]
    duplicate = INDEX.replace("</body>", INDEX.split("<body>")[1])
    invoke(6, [], index=duplicate)
    for old, new in (("$400", "$405"), ("$1,200", "$1,300"), ("$123 each", "")):
        doc = invoke(0, page=PAGE.replace(old, new, 1))
        assert doc["meta"]["partial"] and doc["meta"]["issues"]
    blank = PAGE.replace(r'\"<p></p>\"', "null")
    assert invoke(0, page=blank)["results"] == result["results"]
    for raw in ("null", "false", "{}", "[]", "123"):
        page = PAGE.replace(r'\"<p>No extra charge</p>\"', raw)
        data = invoke(0, page=page)
        assert data["meta"]["partial"] and "Table 2 row 1" in data["meta"]["issues"][0]
        assert data["results"][0] == result["results"][0] and data["results"][2]["charge"] is None
    invoke(6, page=PAGE.replace(r'\"<p>$400</p>\"', "null"))
    invoke(6, page=PAGE.replace(r'\"<h5>Example course</h5>\"', "null"))
    for args in (["unknown"], ["--page", "2"], [""]):
        invoke(2, args)
    for index in ("", INDEX.replace("trade_page", "old"), INDEX.replace("</html>", '<a rel="next"></a></html>')):
        invoke(6, index=index)
    for old, new in (("Subject", "Changed"), ("Example", "Another"), ("</html>", ""), ("table_content", "missing"),
                     ("Remaining Years", "Weekly"), ("1 - 2 years", "Week 1")):
        invoke(6, page=PAGE.replace(old, new, 1))
    for extra in ('<link rel = "alternate NEXT" href="?p=2"></html>', '<a rel=next href="?p=2"></a></html>'):
        invoke(6, index=INDEX.replace("</html>", extra))
    next_page = '<a href="/find-a-trade/?page=2">2</a></body>'
    invoke(6, index=INDEX.replace("</body>", next_page))
    invoke(6, page=PAGE.replace("</body>", '<a href="?page=2">2</a></body>'))
    invoke(0, index=INDEX.replace("</body>", '<a href="/news/?page=2">News</a></body>'))
    invoke(4, index=cli.nzfetch.Blocked("challenge"))
    limited = invoke(4, page=cli.nzfetch.RateLimited("HTTP 429", retry_after="25"))
    assert limited["error"]["retry_after"] == "25"
    invoke(5, page=cli.nzfetch.FetchError("timeout"))


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    check()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
