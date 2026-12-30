#!/usr/bin/env python3
"""Exercise the WooCommerce search offline."""
from contextlib import redirect_stdout
from copy import deepcopy
from io import StringIO
import json
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import SAMPLE, fixture
from contract_test import audit_skill


def run(expected, source=SAMPLE, args=("salt & pepper", "--page", "2")):
    with patch.object(cli, "fetch_reply", side_effect=[source]), redirect_stdout(StringIO()) as out:
        assert cli.main([*args, "--json"]) == expected
    doc = json.loads(out.getvalue())
    assert doc["meta"]["retrieved_at"].endswith("Z") and doc["meta"]["source_url"].startswith(cli.API)
    if expected:
        assert not doc["results"] and doc["error"]["code"] == expected
    return doc


def checks():
    fixture()
    empty = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/empty.json").read_text())
    first = ("zzqxv94726",)
    result = run(0, empty, first)
    info = result["meta"]
    assert result["results"] == [] and info["total"] == info["pages"] == info["returned"] == 0
    assert info["paging_complete"] and info["next_page"] is None and not info["partial"]
    with patch.object(cli, "fetch_reply", return_value=empty), redirect_stdout(StringIO()) as out:
        assert cli.main(first) == 0
    assert "No matching listings" in out.getvalue() and "1/0" not in out.getvalue()
    run(6, dict(SAMPLE, headers=dict(SAMPLE["headers"], Link='</other>; rel="next"')))
    beyond = run(2, empty, (*first, "--page", "2"))
    assert "No matching listings" in beyond["error"]["message"]
    run(6, dict(empty, body=[{}]), first)
    run(6, dict(empty, headers={"X-WP-Total": 0, "X-WP-TotalPages": 1}), first)
    run(6, {"body": []}, first)
    run(6, dict(empty, error="Maintenance"), first)
    for conflict in ({"link": '</other>; rel="next"'}, {"x-wp-total": 5}, {"X-WP-TOTALPAGES": 1}):
        run(6, dict(empty, headers={**empty["headers"], **conflict}), first)
    run(6, dict(empty, headers=dict(empty["headers"], Link='</other>; rel="next"')), first)
    data = run(0)
    assert "salt+%26+pepper" in data["meta"]["source_url"]
    assert data["meta"]["catalogue_last_modified"] == "2026-12-14T10:20:00+00:00"
    assert data["results"][0]["title"] == "Sample salt & pepper set"
    no_sku = deepcopy(SAMPLE)
    no_sku["body"][1]["sku"] = None
    assert run(0, no_sku)["results"][1]["sku"] is None
    no_sku["body"][1].pop("sku")
    assert not run(0, no_sku)["meta"]["partial"]
    broken = deepcopy(SAMPLE)
    broken["body"][1]["stock_availability"]["class"] = "in-stock"
    partial = run(0, broken)
    assert partial["results"] == data["results"][:1]
    assert partial["meta"]["partial"] and partial["meta"]["skipped_count"] == 1
    assert partial["meta"]["skipped"] == ["Sample apron"]
    with patch.object(cli, "fetch_reply", return_value=broken), redirect_stdout(StringIO()) as out:
        assert cli.main(["salt", "--page", "2"]) == 0
    assert "Partial" in out.getvalue() and "Sample apron" in out.getvalue()
    assert run(0, args=("salt", "--page", "2", "--sale"))["meta"]["partial"]
    for args in (("",), ("pan", "--page", "0"), ("pan", "--brand", "none")):
        run(2, args=args)
    run(2, dict(SAMPLE, body=[]), ("pan", "--page", "3"))
    run(2, dict(SAMPLE, body=[], headers={"X-WP-Total": 0, "X-WP-TotalPages": 0}))
    run(6, dict(SAMPLE, body=[]))
    assert run(0, dict(SAMPLE, body=SAMPLE["body"][:1] * 2))["meta"]["partial"]
    run(6, {})
    for old, new in (("X-WP-TotalPages", "pages"), ("NZD", "AUD"), ("stock_availability", "labels"),
                     ("14 Dec", "99 Dec"), ("www.", "untrusted.")):
        run(6, json.loads(json.dumps(SAMPLE).replace(old, new)))
    changed = deepcopy(SAMPLE)
    changed["body"][0]["price_html"] = "<del>$120.00</del>"
    assert run(0, changed)["results"][0]["price_nzd"] is None
    changed["body"][0]["price_html"] = '<div class="diccounted_rate"><b>50</b>% OFF</div><del>$10.00</del><ins>$5.00</ins>'
    assert run(0, changed)["results"][0]["price_nzd"] == "$5.00"
    run(4, cli.nzfetch.Blocked("403"))
    run(5, cli.nzfetch.FetchError("timeout"))
    run(5, {"status": 503})
    run(4, {"status": 403})
    for limited in (cli.nzfetch.RateLimited("HTTP 429", retry_after="60"),
                    {"status": 429, "headers": {"Retry-After": "60"}}):
        assert run(4, limited)["error"]["retry_after"] == "60"


def check_search_and_details():
    for phrase, encoded in (("“Chēf’s  knife”", "Chef%27s+knife"),
                            ("'non‑stick'", "non-stick"), ("non–stick", "non-stick"),
                            ("Crème\u00a0brûlée", "Creme+brulee"), ("chef&#8217;s knife", "chef%27s+knife")):
        result = run(0, args=(phrase, "--sale", "--page", "2"))
        assert f"?search={encoded}&per_page=5&page=2&on_sale=true" in result["meta"]["source_url"]
    for empty in ("‘’", " “ ” ", "&#8217;"):
        with patch.object(cli, "fetch_reply") as fetch:
            assert cli.lookup([empty])["error"]["code"] == 2
            fetch.assert_not_called()
    page = deepcopy(SAMPLE)
    page["body"][1].update(has_options=True, attributes=[
        {"name": "Colour:", "has_variations": True, "terms": [{"name": "Grey"}, {"name": "Black &amp; white"}]},
        {"name": "Material:", "has_variations": False, "terms": [{"name": "Cotton"}]}])
    first, second = run(0, page)["results"]
    assert first["attributes"] == []
    assert second["attributes"] == [
        {"name": "Colour", "values": ["Grey", "Black & white"], "has_variations": True},
        {"name": "Material", "values": ["Cotton"], "has_variations": False}]
    with patch.object(cli, "fetch_reply", return_value=page), redirect_stdout(StringIO()) as out:
        assert cli.main(["salt", "--page", "2"]) == 0
    assert "Colour • Grey, Black & white" in out.getvalue()
    page["body"][1]["attributes"][0]["terms"] = [None]
    # Malformed optional data must not discard a verified price or stock status.
    for bad in (page["body"][1]["attributes"], None, {}, "bad"):
        page["body"][1]["attributes"] = bad
        result = run(0, page)
        assert result["results"] == [first, dict(second, attributes=None)]
        assert not result["meta"]["skipped"]
    page["body"][0]["attributes"] = [None]
    assert all(r["attributes"] is None for r in run(0, page)["results"])
    with patch.object(cli, "fetch_reply", return_value=page), redirect_stdout(StringIO()) as out:
        assert cli.main(["salt", "--page", "2"]) == 0
    assert "attributes unknown" in out.getvalue() and "$95.00" in out.getvalue()


def check_redirects():
    body = (Path(__file__).resolve().parents[1] / "tests/fixtures/empty.json").read_bytes()
    args = ["salt & pepper", "--sale"]

    def redirected(url, **kwargs):
        path, query = url.split("?")
        pairs = reversed(query.replace("+", "%20").split("&"))
        return body, "application/json", path + "/?" + "&".join(pairs)

    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=redirected) as fetch:
        reply = cli.lookup(args)
        assert "error" not in reply and reply["results"] == []
        url = fetch.call_args.args[0]
    for final in (url.split("?")[0], url.replace("search=", "other="),
                  url.replace("on_sale=true", ""), url + "&search=other"):
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(body, "application/json", final)):
            error = cli.lookup(args)["error"]
            assert error["code"] == 6 and "Redirect" in error["message"]

    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=lambda url, **kw: (body, "text/html", url)):
        assert cli.lookup(args)["error"]["code"] == 6


if __name__ == "__main__":
    check_search_and_details()
    check_redirects()
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        checks()
        report["checks"].extend(["prices", "paging", "errors"])
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
