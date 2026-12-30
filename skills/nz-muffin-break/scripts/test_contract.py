#!/usr/bin/env python3
"""Exercise locator, dates and sitemap agreement offline."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]


def check_fixtures():
    directory = ROOT / "tests/fixtures"
    stores = json.loads((directory / "stores.json").read_text(encoding="utf-8"))
    index = (directory / "stores.xml").read_text(encoding="utf-8")

    def run(query="Sample", code=0, data=stores, page=index):
        output = io.StringIO()
        with patch.object(cli, "fetch_json", side_effect=[data]), \
                patch.object(cli, "fetch_text", side_effect=[page]), redirect_stdout(output):
            actual = cli.main([query, "--json"])
        data = json.loads(output.getvalue())
        assert actual == code, data
        info = data["meta"]
        assert info["source_url"] == cli.SOURCE and info["retrieved_at"].endswith("Z")
        if code:
            assert not data["results"] and data["error"]["code"] == code
            return data["error"]
        assert info["total"] == len(data["results"]) and info["listed"] == 2
        assert info["paging_complete"] and info["latest_data"] is None and info["warning"]
        return data["results"]
    root_only = index.split("</url>")[0] + "</url></urlset>"
    run(code=6, data=[], page=root_only)
    replies = [(json.dumps(stores).encode(), "application/json", cli.SOURCE), (index.encode(), "text/xml", cli.ROOT)]
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=replies):
        assert cli.lookup(["Sample"])["error"]["code"] == 6
    first, second = run()
    assert first["phone"] is None and first["page_modified"].startswith("2026")
    assert run("taone") == [first] and first["latitude"] == -37.75
    assert run("town") == [second] and second["page_modified"].startswith("2017")
    assert second["longitude"] == 174.7 and second["phone"] == "(00) 000 0000"
    run(" ", 2)
    run("unknown", 2)
    assert run("Mall – Taone 3200") == [first]
    assert run("Example 1 Sample") == [second]
    joined = dict(stores[0], locname="Muffin Break SampleMall", address="Central")
    assert run("sample mall", data=[joined, stores[1]])[0]["branch"] == joined["locname"]
    for data in ([], stores[:1], stores[:1] * 2, {"next": 2, "items": stores}):
        run(code=6, data=data)

    def lookup(args, data=stores, xml=index, detail=None):
        with patch.object(cli, "fetch_json", return_value=data), \
                patch.object(cli, "fetch_text", side_effect=[xml, detail]):
            return cli.lookup(args)

    for fields in ({"lat": "nan"}, {"address": ""}, {"phone": 0}, {"web": cli.ROOT}, {"lng": -170},
                   {"locname": "Muffin Break  "}):
        data = [dict(stores[0], **fields), stores[1]]
        response = lookup(["sample"], data)
        assert response["results"] == [second]
        assert response["meta"]["skipped_count"] == 1 and "row 1" in response["meta"]["skipped"][0]
        run("Tāone", code=6, data=data)
    extra = lookup(["Sample"], stores + [None])
    assert extra["results"] == [first, second] and extra["meta"]["skipped_count"] == 1
    duplicate = lookup(["Sample"], stores + [dict(stores[0], address="Somewhere else")])
    assert duplicate["results"] == [second] and duplicate["meta"]["skipped_count"] == 2
    orphan = '<url><loc>' + cli.ROOT + 'muffin-break-old/</loc><lastmod/></url>'
    mixed = lookup(["Sample"], xml=index.replace("</urlset>", orphan + "</urlset>"))
    assert mixed["results"] == [first, second] and mixed["meta"]["listed"] == 2
    assert mixed["meta"]["skipped"] == ["muffin-break-old (sitemap)"]
    damaged = lookup(["Sample"], xml=index.replace("2017", "2099"))
    assert damaged["results"] == [first] and damaged["meta"]["skipped"] == ["Muffin Break Example (locator row 2)"]
    run("Town", code=6, page=index.replace("2017", "2099"))
    for old, new in (("</urlset>", ""), ("lastmod", "date"), ("-example/", "-sample/"),
                     ("</urlset>", "<next/></urlset>")):
        run(code=6, page=index.replace(old, new, 1))

    page = (f'<html><link rel="canonical" href="{first["page_url"]}">'
            '<h1 class="page-hero__title">Muffin Break Sample</h1>'
            '<span itemprop="streetAddress">Centre &amp; Main</span>'
            '<span itemprop="telephone"></span><h1>Other stories</h1></html>')
    result, = lookup(["Taone", "--details"], detail=page)["results"]
    assert result["address"] == "Sample Mall" and result["page_address"] == "Centre & Main"
    assert result["page_phone"] is None
    assert lookup(["Sample", "--details"])["error"]["code"] == 2
    with_phone = page.replace('telephone"></span>', 'telephone">03 123 4567</span>')
    assert lookup(["Taone", "--details"], detail=with_phone)["results"][0]["page_phone"] == "03 123 4567"
    for bad in (page.replace("-sample/", "-other/"), page.replace("Sample", "Other"), "unavailable",
                page.replace("Centre &amp; Main", "&nbsp;"),
                page.replace("</html>", '<a rel="next" href="?page=2">More</a></html>'),
                with_phone.replace("03 123 4567", "unavailable")):
        assert lookup(["Taone", "--details"], detail=bad)["error"]["code"] == 6
    run(code=4, data=cli.nzfetch.Blocked("challenge"))
    run(code=5, page=cli.nzfetch.FetchError("timeout"))
    assert run(code=4, page=cli.nzfetch.RateLimited("HTTP 429", retry_after="25"))["retry_after"] == "25"


def check_api_errors():
    from io import StringIO

    def response(url, **options):
        body = {"code": "rest_error", "message": "Service error", "data": {"status": status}}
        return json.dumps(body).encode(), "application/json", url

    for status, expected in ((429, 4), (403, 4), (503, 5), (400, 6)):
        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=response), redirect_stdout(StringIO()) as out:
            assert cli.main(["Auckland", "--json"]) == expected, out.getvalue()
        assert json.loads(out.getvalue())["error"]["code"] == expected


if __name__ == "__main__":
    check_api_errors()
    import cli
    assert cli.plain("Hawke’s  Bāy 2026–27") == cli.plain("Hawke's Bay 2026-27") == "hawkes bay 2026 27"
    assert cli.plain(" ’ ") == ""
    report = audit_skill(ROOT)
    check_fixtures()
    report["checks"].append("location_cards")
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
