#!/usr/bin/env python3
"""Exercise paging, individual option prices and partial results offline."""
import cli
from contextlib import redirect_stdout
import io
import json
from unittest.mock import patch

from smoke_test import ROOT, SAMPLE, cli, fixture
from contract_test import audit_skill


def pages(sample=SAMPLE):
    return [dict(body=[item], status=200, headers={"X-WP-Total": 2, "X-WP-TotalPages": 2})
            for item in json.loads(sample)]


def check(responses, expected, *args):
    with patch.object(cli, "SIZE", 1), patch.object(cli, "fetch", side_effect=responses) as fetch:
        with redirect_stdout(io.StringIO()) as out:
            code = cli.main([*args, "--json"])
        data = json.loads(out.getvalue())
        assert code == expected, data
        assert data["meta"]["source_url"] == cli.URL and data["meta"]["retrieved_at"].endswith("Z")
        assert fetch.call_count == len(responses)
        if expected:
            assert data["error"]["code"] == code and not data["results"]
        return data


def search_checks():
    sizes = SAMPLE.replace("Sample cut", "Sample pork (1.5kg – 3.0kg)").replace(
        "Size: Half", "Size Options: 1.5 kg").replace("Size: Whole", "Size Options: 3.0 kg")
    for query in ("Size Options: 1.5 kg", "pork 1.5 kg", "1.5kg"):
        assert [r["variation_id"] for r in check(pages(sizes), 0, query)["results"]] == [201]
    assert len(check(pages(sizes), 0, "Sample pork (1.5kg – 3.0kg)")["results"]) == 2
    racks = SAMPLE.replace("Sample cut", "Pork loin rack 450g – 2 kg").replace(
        "Size: Half", "Number of bones: 2 Bones").replace("Size: Whole", "Number of bones: 6 Bones")
    assert [r["variation_id"] for r in check(pages(racks), 0, "pork loin rack 2 bones")["results"]] == [201]
    ribs = SAMPLE.replace("Sample cut", "Bone in ribeye up to 6 bones").replace(
        "Size: Half", "Bone In: Single, Age: Up to 29 days").replace("Size: Whole", "Bone In: 6, Age: Up to 29 days")
    for query in ("ribeye 6 bones", "bone in ribeye 6", "6 bones"):
        assert [r["variation_id"] for r in check(pages(ribs), 0, query)["results"]] == [202]
    assert len(check(pages(ribs), 0, "ribeye 29 days")["results"]) == 2
    for query in ("rib e", "200g ea", "rīb eye 200 g ea"):
        assert len(check(pages(SAMPLE.replace("Sample cut", "Rib Eye 200g each")), 0, query)["results"]) == 2
    check(pages(SAMPLE.replace("Size: Half", "Size: 3.5")), 2, "3")
    assert check(pages(), 0, "cut whole")["results"][0]["variation_id"] == 202
    check(pages(), 2, "half whole")
    for spelling in ("Ribeye", "Rib Eye", "Rib–Eye"):
        sample = SAMPLE.replace("Sample cut", spelling + " racks 500g")
        for query in ("rib eye", "ribeye", "rib-eye rack half", "500 g half"):
            result = check(pages(sample), 0, query)
            ids = [r["variation_id"] for r in result["results"]]
            assert ids == ([201] if "half" in query else [201, 202])
    by_unit = SAMPLE.replace("/ pack", "/ 500 g")
    assert check(pages(by_unit), 0, "pack 500g")["results"][0]["product_id"] == 102
    for weight, query in (("1500g", "500g"), ("1.1 kg", "1kg")):
        check(pages(SAMPLE.replace("Sample cut", weight)), 2, query)
    sample = pages()
    parent = sample[0]["body"][0]
    parent["short_description"] = "<p>A &amp; B</p><script>hidden</script><li>Two steaks</li>"
    details = check(sample, 0, "--details")
    assert all(("short_description" in url) == ("type=variation" not in url)
               for url in details["meta"]["source_pages"])
    assert [r["product_description"] for r in details["results"]] == ["A & B\nTwo steaks"] * 2 + [None]
    with patch.object(cli, "SIZE", 1), patch.object(cli, "fetch", side_effect=sample), redirect_stdout(io.StringIO()) as out:
        assert cli.main(["--details"]) == 0
    assert out.getvalue().count("A & B\nTwo steaks") == 1
    assert "product_description" not in check(sample, 0)["results"][0]
    parent["short_description"] = ["bad"]
    damaged = check(sample, 0, "--details", "cut")
    assert len(damaged["results"]) == 2 and damaged["meta"]["skipped"] == ["Sample cut (description)"]


def checks():
    fixture()
    search_checks()
    check([], 2, " ")
    check(pages(), 2, "missing")
    check(pages(), 2, "&amp;#39;")
    responses = iter(pages())

    def repeated_page(url, **kwargs):
        return json.dumps(next(responses)).encode(), "application/json", url.replace("&page=2", "&page=1")

    with patch.object(cli, "SIZE", 1), patch.object(cli.nzfetch, "fetch_bytes", side_effect=repeated_page) as request:
        assert cli.lookup([])["error"]["code"] == 6 and request.call_count == 2
    data = check(pages(), 0, "wHOle")
    assert data["results"][0]["price_nzd"] == "18.99"
    meta = data["meta"]
    assert meta["total"] == 3 and meta["returned"] == 1 and not meta["partial"]
    assert "page=2" in meta["source_pages"][3] and "type=variation" in meta["source_pages"][3]
    for old, new in (('"905"', '""'), ('"parent": 101', '"parent": 109'),
                     ('"variation": "Size: Half"', '"variation": null'), ("9.05", "0.05")):
        bad = SAMPLE.replace(old, new, 1)
        good = check(pages(bad), 0)
        assert len(good["results"]) == 2
        for doc in (good, check(pages(bad), 6, "Half")):
            assert doc["meta"]["partial"] and doc["meta"]["skipped"] == ["Sample cut (option 1)"]
    struck = SAMPLE.replace("<span>&#036;18.99</span>", "<del>&#036;18.99</del>")
    data = check(pages(struck), 0)
    assert data["meta"]["partial"] and len(data["results"]) == 2
    assert all(r["price_nzd"] != "18.99" for r in data["results"])
    for invalid_link in (None, 42, [], "https://wellhung.nz/product/other/"):
        responses = pages()
        responses[2]["body"][0]["permalink"] = invalid_link
        data = check(responses, 0)
        assert data["meta"]["partial"] and data["meta"]["skipped"] == ["Sample cut (option 1)"]
        assert [r["price_nzd"] for r in data["results"]] == ["18.99", "12.00"]
    for change in (SAMPLE.replace('"id": 202', '"id": 201', 1),
                   SAMPLE.replace('"id": 201,', '"id": 202,')):
        data = check(pages(change), 0)
        assert data["meta"]["partial"] and data["meta"]["total"] == 1
    for status, expected in ((429, 4), (403, 4), (503, 5)):
        check([{"status": status, "body": {"message": "Unavailable"}}], expected)
    check([pages()[0], dict(pages()[1], status=429)], 4)
    for changes in ({"body": []}, {"headers": {}},
                    {"headers": {"X-WP-Total": 3, "X-WP-TotalPages": 3}}):
        responses = pages()[:2]
        responses[1].update(changes)
        check(responses, 6)
    check(pages(SAMPLE.replace("NZD", "AUD")), 6)
    check([cli.nzfetch.Blocked("403")], 4)
    check([cli.nzfetch.FetchError("timeout")], 5)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="45")
    assert check([pages()[0], limited], 4)["error"]["retry_after"] == "45"


assert cli.plain("Hawke's Bay 2026-27") == cli.plain("Hawke’s Bay 2026–27")
assert cli.plain("Turkiye") == cli.plain("Türkiye")
assert not cli.plain(" ’ ")


def check_empty():
    empty = json.loads((ROOT / "tests/fixtures/empty.json").read_text())
    check([dict(empty, headers=dict(empty["headers"], Link='<page2>; rel="next"'))], 6)
    check([dict(empty, error="maintenance")], 6)
    check([dict(empty, headers=dict(empty["headers"], link='<page2>; rel="next"'))], 6)
    for old, new, code in (("order=asc", "order=%61sc", 0), ("&type=variation", "", 6),
                           ("page=1&", "page=2&", 6), ("products?", "categories?", 6)):
        def reply(url, **kwargs):
            return json.dumps(empty).encode(), "application/json", url.replace(old, new)

        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=reply):
            assert cli.lookup([]).get("error", {}).get("code", 0) == code
    args = []
    for flags in (["--json"], []):
        out = io.StringIO()
        with patch.object(cli, "fetch", side_effect=[empty, empty]), redirect_stdout(out):
            assert cli.main([*args, *flags]) == 0, out.getvalue()[:300]
        text = out.getvalue()
        assert "no products listed" in text.lower(), text[:300]
        if flags:
            data = json.loads(text)
            assert data["results"] == [] and data["meta"]["retrieved_at"] and data["meta"]["source_url"]
    check([empty, *pages()[2:]], 6)


if __name__ == "__main__":
    check_empty()
    report = audit_skill(ROOT)
    checks()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
