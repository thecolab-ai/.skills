#!/usr/bin/env python3
"""Check prices, timestamps, variant identities and paging offline."""
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from datetime import datetime
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
PAGE = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text())
END = json.loads((ROOT / "tests/fixtures/empty.json").read_text())


def run(code, *args, responses=None):
    out = io.StringIO()
    with patch.object(cli, "datetime", wraps=datetime) as clock, redirect_stdout(out), \
            patch.object(cli, "fetch", side_effect=responses or [PAGE, END]) as fetch:
        clock.now.return_value = datetime.fromisoformat("2026-12-23T15:26:00+00:00")
        actual = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert actual == code, data
    assert data["meta"]["source_url"] == cli.URL and data["meta"]["retrieved_at"].endswith("Z")
    for pos, call in enumerate(fetch.call_args_list, 1):
        assert call.args[0].endswith(f"&page={pos}")
    if code:
        assert data["error"]["code"] == code and data["results"] == []
    return data


def fixtures():
    first, second = PAGE["products"]
    pages = [dict(products=[p]) for p in (first, second)] + [END]
    data = run(0, responses=pages)
    m = data["meta"]
    assert m["pages"] == 3 and m["returned"] == 4 and m["paging_complete"] and not m["partial"]
    assert m["latest_data"] is None and "page load" in m["notice"]
    a, b = run(0, "--search", "REFURBISHED")["results"]
    assert a["price_aud"] == a["compare_at_aud"] == "349.00" and a["online_available"]
    assert b["compare_at_aud"] is None and not b["online_available"]
    assert b["url"].endswith("?variant=21")
    for term in ("Part-1", " panel "):
        assert run(0, "--search", term)["meta"]["returned"] == 2
    padded = deepcopy(PAGE)
    padded["products"][0]["variants"][0]["updated_at"] += " "
    clean = run(0, responses=[padded, END])
    assert clean["results"] == data["results"] and not clean["meta"]["partial"]
    assert clean["meta"]["latest_data"] == m["latest_data"]
    for changes in ({"product_id": 7}, {"price": "12.003"}, {"price_currency": "NZD"},
                    {"updated_at": "2026-12-24T02:25:00+10:60"}, {"updated_at": "bad"}, {"updated_at": "2030-01-01T10:00:00Z"}):
        bad = deepcopy(PAGE)
        bad["products"][0]["variants"][0].update(changes)
        partial = run(0, responses=[bad, END])["meta"]
        assert partial["partial"] and partial["returned"] == 3 and partial["skipped"][0]["variant_id"] == 10
    bad = deepcopy(PAGE)
    x, y = bad["products"][0]["variants"]
    y.update(available=0, compare_at_price="bad", updated_at="2025-01-01T09:00:00Z")
    x.update(id=20)
    partial = run(0, responses=[bad, END])
    assert partial["meta"]["skipped_count"] == 2 and partial["meta"]["partial"]
    assert partial["results"][0]["unknown"] == ["compare_at_aud", "online_available", "freshness"]
    run(2, "--search", " ")
    run(2, "--search", "no such sku")
    for pages in ([dict(END, next=2)], [PAGE, PAGE], [PAGE, {}], [dict(errors=[], products=[])]):
        run(6, responses=pages)
    run(6, responses=[dict(PAGE, error="outage"), END])
    run(4, responses=[cli.nzfetch.Blocked("403")])
    run(5, responses=[PAGE, cli.nzfetch.FetchError("timeout")])
    run(6, responses=[PAGE, cli.nzfetch.UnexpectedReply("HTTP 404")])
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="60")
    assert run(4, responses=[limited])["error"]["retry_after"] == "60"


def check_sku_boundaries():
    data = deepcopy(PAGE)
    data["products"][1]["variants"][1]["sku"] = "PART-10-AU"
    data["products"][0]["variants"][1]["sku"] = "PART-1-AU"
    for query in ("PART-1-", "“Pārt 1–”"):
        rows = run(0, "--search", query, responses=[data, END])["results"]
        assert [row["sku"] for row in rows] == ["PART-1-AU"]
    run(2, "--sku", "PART-1-")
    run(2, "--sku=-PART-1")


def check_damaged_labels():
    data = deepcopy(PAGE)
    data["products"][0]["product_type"] = "Bad\ud800"
    data["products"][1]["variants"][0].update(title="Bad\ud800", price="?")
    result = run(0, responses=[data, END])
    json.dumps(result, ensure_ascii=False).encode("utf-8")
    assert result["results"][0]["product_type"] is None
    assert result["meta"]["skipped"][0]["option"] is None


def check_search():
    for term in ("“Pārt–1”", "Part 1", "PART‑1"):
        assert [r["variant_id"] for r in run(0, "--search", term)["results"]] == [11, 21]
    data = deepcopy(PAGE)
    first, second = data["products"]
    first["product_type"] = "Solar generators"
    second["variants"][1]["sku"] = "PART-1-AU"
    rows = run(0, "--sku", "Part—1", responses=[data, END])["results"]
    assert len(rows) == 1 and rows[0]["sku"] == "PART-1" and rows[0]["product_type"] == "Solar generators"
    with patch.object(cli, "datetime", wraps=datetime) as clock, redirect_stdout(io.StringIO()) as out, \
            patch.object(cli, "fetch", side_effect=[data, END]):
        clock.now.return_value = datetime.fromisoformat("2026-12-23T15:26:00+00:00")
        assert cli.main(["--sku", "Part-1"]) == 0
    assert "feed type Solar generators" in out.getvalue()
    assert len(run(0, "--sku", "PART-1")["results"]) == 2
    assert run(0, "--search", "21")["results"][0]["variant_id"] == 21
    run(2, "--sku", "PART")
    run(2, "--sku", " ’ ")
    run(2, "--sku", "PART-1", "--search", "Panel")
    first["variants"][0]["price"] = "?"
    second["handle"] = ""
    meta = run(0, responses=[data, END])["meta"]
    assert meta["returned"] == 1 and meta["skipped_count"] == 2
    bad, other = meta["skipped"]
    assert bad["product"] == first["title"] and bad["option"] == "Station"
    assert other["product"] == second["title"]
    first["variants"][1].pop("sku")
    incomplete = run(6, "--sku", "PART-1", responses=[data, END])["meta"]
    assert incomplete["skipped_count"] == 3 and incomplete["skipped"][1]["option"] == "Station + Panel"
    with patch.object(cli, "fetch", side_effect=[data, END]), redirect_stderr(io.StringIO()) as err:
        assert cli.main(["--sku", "PART-1"]) == 6
    assert "Skipped 3" in err.getvalue() and "Station + Panel" in err.getvalue()


def check_empty():
    first = cli.URL + "?limit=50&page=1"
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=[
            (json.dumps(PAGE).encode(), "application/json", first),
            (json.dumps(END).encode(), "application/json", first)]):
        assert cli.lookup([])["error"]["code"] == 6
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(b"", "application/json", first)):
        assert cli.lookup([])["error"]["code"] == 6
    for flags in (["--json"], []):
        args = flags
        out = io.StringIO()
        with (patch.object(cli, "fetch", side_effect=[END]),
              redirect_stdout(out)):
            assert cli.main(args) == 0, out.getvalue()
        text = out.getvalue()
        if flags:
            data = json.loads(text)
            assert data["results"] == [] and data["meta"]["source_url"]
        assert "No products listed" in text


if __name__ == "__main__":
    check_damaged_labels()
    check_sku_boundaries()
    check_search()
    check_empty()
    import cli
    assert cli.folded("Hawke’s Bāy–2026") == cli.folded("Hawkes Bay 2026")
    assert cli.folded(" \u200b’ ") == ""

    report = audit_skill(ROOT)
    print(json.dumps(report))
    if not report["ok"]:
        raise SystemExit(1)
    fixtures()
    print("[PASS] fixture prices, variants, stock flags, paging, freshness and errors")
