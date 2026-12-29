#!/usr/bin/env python3
"""Offline Super Butcher CLI and response checks."""
from contextlib import redirect_stdout
from copy import deepcopy
from io import StringIO
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
END = json.loads((ROOT / "tests/fixtures/empty.json").read_text())


def invoke(pages, *args, code=0):
    out = StringIO()
    with patch.object(cli, "fetch_json", side_effect=pages), redirect_stdout(out):
        assert cli.main([*args, "--json"]) == code
    result = json.loads(out.getvalue())
    assert result["meta"]["retrieved_at"].endswith("Z") and result["meta"]["publisher"]
    if code:
        assert result["results"] == [] and result["error"]["code"] == code
    return result


def fixtures():
    sample = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text())
    data = invoke([sample, END], "weekly")
    sold, available = data["results"]
    assert data["meta"]["available_matches"] == 1
    assert invoke([sample, END], "weekly", "900g–1kg")["meta"]["available_matches"] == 0
    with patch.object(cli, "fetch_json", side_effect=[sample, END]), redirect_stdout(StringIO()) as out:
        assert cli.main(["weekly"]) == 0
        assert "flagged available online 1" in out.getvalue()
    assert sold["price_aud"] == "10.00" and not sold["available_online"]
    assert available["compare_at_aud"] is None and available["url"].endswith("variant=13")
    second = deepcopy(sample)
    item = second["products"][0]
    item.update(id=9, handle="sample", title="Pork", variants=[item["variants"][0]])
    item["variants"][0].update(id=14, product_id=9, title="Default Title")
    duplicate = deepcopy(second)
    duplicate["products"][0]["id"] = duplicate["products"][0]["variants"][0]["product_id"] = 8
    invoke([sample, duplicate, END], "specials", code=6)
    hit = invoke([sample, second, END], "specials", "pōrK")
    assert hit["meta"]["latest_data"] is None
    assert hit["meta"]["listed_variants"] == 3 and hit["meta"]["total"] == 1
    assert hit["results"][0]["option"] == "Default Title" and hit["meta"]["pages_checked"] == 3
    assert invoke([sample, END], "weekly", "1.25KG")["results"] == [available]
    for args in (["weekly", "missing"], ["weekly", " "], ["offers"]):
        invoke([sample, END], *args, code=2)
    empty = invoke([END], "weekly")
    url = cli.ROOT + "/collections/this-weeks-specials/products.json"
    first = (json.dumps(sample).encode(), "application/json", url + "?page=1&limit=100")
    for query, code in (("?page=2&limit=100", 0), ("?limit=100", 6), ("?page=1&limit=100", 6)):
        last = (json.dumps(END).encode(), "application/json", url + query)
        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=[first, last]):
            result = cli.lookup(["weekly"])
            assert result.get("error", {}).get("code", 0) == code
            assert bool(result["results"]) == (code == 0)
    assert empty["results"] == [] and "No products listed" in empty["meta"]["note"]
    for pages in ([sample, {}], [dict(END, error="unavailable")], [sample, sample], [sample, {"products": None}]):
        invoke(pages, "weekly", code=6)
    for key, value in (("price", None), ("available", "false"), ("updated_at", "undated"),
                       ("product_id", 1), ("updated_at", "2099-01-01T10:00:00Z")):
        bad = deepcopy(sample)
        bad["products"][0]["variants"][1][key] = value
        partial = invoke([bad, END], "weekly")
        assert partial["results"] == [sold] and partial["meta"]["skipped_count"] == 1
        assert "example-steaks" in partial["meta"]["skipped_records"][0] and "13" in partial["meta"]["note"]
        invoke([bad, END], "weekly", "1.25kg", code=6)
    malformed = {"products": [{"title": "Missing handle"}, None]}
    partial = invoke([malformed, sample, END], "weekly")
    assert partial["results"] == [sold, available] and partial["meta"]["skipped_count"] == 2
    assert "Missing handle" in partial["meta"]["note"] and "product 2" in partial["meta"]["note"]
    invoke([malformed, END], "weekly", code=6)
    labelled = deepcopy(sample)
    product = labelled["products"][0]
    product.update(vendor="Farmer’s Choice", product_type="Beef")
    assert invoke([labelled, END], "weekly", "Fārmers–Choice")["meta"]["total"] == 2
    choice, = invoke([labelled, END], "weekly", "Beef 900 g–1 kg")["results"]
    assert choice["vendor"] == "Farmer’s Choice" and choice["product_type"] == "Beef"
    assert invoke([sample, END], "weekly", "Steaks 1.25 kg")["results"] == [available]
    for query in ("25kg", "10.00kg", "1kg"):
        invoke([sample, END], "weekly", query, code=2)
    product["title"] = "Steaks 600-700g"
    assert invoke([labelled, END], "weekly", "600–700 g")["meta"]["total"] == 2
    product["title"] = "1824 Beef 600-700g Pack"
    assert invoke([labelled, END], "weekly", "Beef 600-700g Pack")["meta"]["total"] == 2
    assert invoke([labelled, END], "weekly", "1824 1.25kg")["meta"]["total"] == 1
    invoke([labelled, END], "weekly", "700g", code=2)
    product["title"] = "Steaks 600–700g | $10.00kg"
    for query in (product["title"], "600 700g", "Steaks 600 700g"):
        assert invoke([labelled, END], "weekly", query)["meta"]["total"] == 2
    # A bad field must not hide an identifier collision or a capped list.
    for bad_product in (dict(item, handle="example-steaks", title=None),
                        dict(item, id=8, title=None),
                        dict(item, variants=[dict(item["variants"][0], id=12, price=None)]),
                        dict(item, title=None, variants=[{}] * 250)):
        invoke([sample, {"products": [bad_product]}, END], "weekly", code=6)
    invoke([cli.nzfetch.Blocked("blocked")], "weekly", code=4)
    invoke([sample, cli.nzfetch.FetchError("timeout")], "weekly", code=5)
    limited = invoke([cli.nzfetch.RateLimited("429", retry_after="16")], "weekly", code=4)
    assert limited["error"]["retry_after"] == "16"


if __name__ == "__main__":
    assert cli.plain("Hawke’s Bay – Café") == cli.plain("Hawkes Bay - Cafe")
    assert cli.plain(" ’ ") == ""
    result = audit_skill(ROOT)
    if result["ok"]:
        fixtures()
        result["checks"].extend(["variants", "filters", "paging", "schema", "outages"])
        result["fixture_assertions"] = 5
    print(json.dumps(result))
    raise SystemExit(0 if result["ok"] else 1)
