#!/usr/bin/env python3
"""Check exact map coverage, shared points and published page timestamps."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch
from urllib.parse import urlunsplit

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
FIX = ROOT / "tests/fixtures"
PAGE = (FIX / "map.html").read_text(encoding="utf-8")
XML = (FIX / "sitemap.xml").read_text(encoding="utf-8")


def run(*args, code=0, page=PAGE, xml=XML):
    output = io.StringIO()
    argv = list(args) if "--format" in args else [*args, "--json"]
    with patch.object(cli, "fetch_text", side_effect=[page, xml]), redirect_stdout(output):
        assert cli.main(argv) == code
    data = json.loads(output.getvalue())
    assert data["meta"]["source_url"] == cli.URL and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and not data["results"]
    else:
        assert data["meta"]["directory_total"] == 2 and data["meta"]["paging_complete"]
    return data


def checks():
    a, = run("--find", "ota")["results"]
    assert a["name"] == "Ōta Sample Library" and a["page_modified"].endswith("+12:00")
    assert a["geometry"]["coordinates"] == [174.1, -39.25]
    data = run("--find", "example st", "--bbox", "174.1,-40,176,-39", "--format", "geojson")
    assert data["type"] == "FeatureCollection" and data["meta"]["total"] == len(data["features"]) == 2
    assert data["meta"]["latest_data"] == "2025-03-05T11:00:00+13:00"
    page = PAGE.replace("Sample Library", "Sample Library & Centre")
    assert run("--find", "“Ōta–Sample Library and Centre”", page=page)["results"][0]["library_id"] == 101
    for query in ("&", "Library &", "& Centre"):
        assert run("--find", query, page=page)["results"][0]["library_id"] == 101
    words = page.replace(" & Centre", " and Centre")
    assert run("--find", "Library & Centre", page=words)["results"][0]["library_id"] == 101
    run("--find", "&", page=words, code=2)
    link = urlunsplit(("https", "www.google.com", "/maps/dir/", "api=1&destination=-39.25%2C174.1", ""))
    page = PAGE.replace("{&quot;id", "{&quot;directions_link&quot;:&quot;" + link + "&quot;,&quot;id", 1)
    assert run(page=page)["results"][0]["directions_link"] == link
    out = io.StringIO()
    with patch.object(cli, "fetch_text", side_effect=[page.replace("102", "101"), XML]), redirect_stdout(out):
        assert cli.main([]) == 0
    assert link in out.getvalue() and "Skipped | 1 | Sample Mobile Library" in out.getvalue()
    for wrong in (link + "&extra=1", link.replace("174.1", "175"), link.replace("google", "example")):
        assert "directions_link" not in run(page=page.replace(link, wrong))["results"][0]
    for damaged in (PAGE.replace("102", "101"), PAGE.replace("-39.25", "0", 1),
                    PAGE.replace("lng", "lon", 1), PAGE.replace("address", "unknown", 1),
                    PAGE.replace("link", "unknown", 1)):
        data = run(page=damaged)
        assert data["meta"]["partial"] and data["meta"]["skipped_count"] == 1
        assert data["meta"]["skipped"] == ["Sample Mobile Library" if "102" not in damaged else "Ōta Sample Library"]
        assert len(data["results"]) == data["meta"]["total"] == 1
    bad_date = XML.replace("2025-05-01", "unknown")
    data = run("--format", "geojson", xml=bad_date)
    assert data["meta"]["skipped"] == ["Ōta Sample Library"]
    assert data["features"][0]["properties"]["library_id"] == 102
    assert run("--find", "ota", xml=bad_date, code=6)["meta"]["skipped_count"] == 1
    for opt, query in (("--bbox", "172,-42,173,-41"), ("--find", "absent"),
                       ("--find", " "), ("--bbox", "181,-40,180,-39")):
        run(opt, query, code=2)
    run(code=6, page='<a href="?p=2" rel="nofollow NEXT">More</a>' + PAGE)
    run(code=6, page='<a href="?sort=name&amp;page=2">Next</a>' + PAGE)
    for bad in ("", PAGE[:-11], PAGE.replace("-39.25", "0"),
                PAGE.replace("lng", "lon"), PAGE.replace("mobile", "ota"),
                PAGE.replace("</html>", '<a rel="next"></a></html>')):
        run(code=6, page=bad)
    for bad in ("", XML[:-12], XML.replace("/ota", "/other"), XML.replace("2025", "2999"),
                XML.replace("</urlset>", "<url><loc>" + cli.URL + "/missing</loc></url></urlset>")):
        run(code=6, xml=bad)
    run(code=4, page=cli.nzfetch.Blocked("403"))
    run(code=5, xml=cli.nzfetch.FetchError("timeout"))
    assert run(code=4, xml=cli.nzfetch.RateLimited("429", retry_after="30"))["error"]["retry_after"] == "30"


def check_empty():
    empty = PAGE.split("[")[0] + "[]" + PAGE.split("]")[1]
    xml = XML.split("</url>")[0] + "</url></urlset>"
    run(code=6, page=empty, xml=xml)
    run("--format", "geojson", code=6, page=empty, xml=xml)
    run(code=6, page=empty)
    run(code=6, page=PAGE, xml=xml)
    run(code=6, page=empty.replace("</div>", "Unable to load</div>"), xml=xml)


def check_redirects():
    url = cli.URL
    canonical = url[:-1] if url.endswith("/") else url + "/"
    with patch.object(cli.nzfetch, "fetch_bytes") as fetch:
        fetch.return_value = b"sample", "text/plain", canonical
        assert cli.fetch_text(url) == "sample"
        for wrong in (url + "/other", url + "?page=2"):
            fetch.return_value = b"sample", "text/plain", wrong
            with TestCase().assertRaisesRegex(ValueError, "Redirect"):
                cli.fetch_text(url)


if __name__ == "__main__":
    check_redirects()
    check_empty()
    assert cli.plain("Hawke’s Bāy 2026–27") == cli.plain("Hawkes Bay 2026-27") == "hawkes bay 2026 27"
    assert not cli.plain(" ’ ")
    checks()
    report = audit_skill(ROOT)
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
