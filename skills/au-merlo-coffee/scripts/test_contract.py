#!/usr/bin/env python3
"""Offline filters, paging, bad rows and outages."""
from copy import deepcopy
import json
import subprocess
import sys

from unittest.mock import patch

import cli
from smoke_test import sample, fixtures, PAGE, ROOT, END
from contract_test import run_contract_test


def tests():
    fixtures()
    bad = subprocess.run([sys.executable, cli.__file__, "--other", "--json"], capture_output=True, timeout=5)
    assert bad.returncode == 2 and json.loads(bad.stdout)["error"]["code"] == 2
    for args in (("  ",), ("missing",), ("--pack", "bag"), ("--grind", "unknown")):
        assert sample(*args)["error"]["code"] == 2
    empty = sample(pages=[END])
    assert "error" not in empty and empty["results"] == []
    assert "No coffee products listed" in empty["meta"]["note"]
    from contract_test import assert_empty_text
    with patch.object(cli, "lookup", return_value=empty):
        assert_empty_text(cli.main, [], "Availability is unknown")
    for pages in (({},), (PAGE, PAGE), (PAGE, None), (PAGE, {"products": [], "error": "down"})):
        assert sample(pages=pages)["error"]["code"] == 6
    other = deepcopy(PAGE)
    p = other["products"][0]
    p.update(id=102, handle="other", title="Other")
    for v in p["variants"]:
        v.update(product_id=102, id=v["id"]+10)
    m = sample("Other", pages=[PAGE, other, END])["meta"]
    assert m["total"] == 4 and m["returned"] == 2 and m["pages"] == 2
    p["options"].reverse()
    m = sample(pages=[PAGE, other, END])["meta"]
    assert m["partial"] and m["total"] is None and m["incomplete_products"] and m["returned"] == 2
    for field, value in (("price", None), ("price", "nan"), ("available", "false"), ("option2", "Different"),
                         ("id", []), ("product_id", 9)):
        damaged = deepcopy(PAGE)
        damaged["products"][0]["variants"][0][field] = value
        d = sample(pages=[damaged, END])
        assert d["meta"]["partial"] and d["meta"]["skipped_count"] == 1
        assert d["results"] == sample("--grind", "plunger")["results"]
        assert sample("--grind", "whole", pages=[damaged, END])["error"]["code"] == 6
    old = deepcopy(PAGE)
    old["products"][0]["variants"][0]["updated_at"] = "2020-01-01T10:00:00Z"
    assert sample(pages=[old, END])["meta"]["returned"] == 2
    del old["products"][0]["variants"][0]["updated_at"]
    data = sample(pages=[old, END])
    assert data["meta"]["latest_data"] is None and data["results"][0]["updated_at"] is None
    zero = deepcopy(PAGE)
    zero["products"][0]["variants"][0]["price"] = "0.00"
    assert sample(pages=[zero, END])["results"][0]["price_aud"] == "0.00"
    for exc, code in ((cli.nzfetch.Blocked("403"), 4), (cli.nzfetch.FetchError("timeout"), 5),
                      (cli.nzfetch.RateLimited("HTTP 429", retry_after="20"), 4)):
        failure = sample(pages=[PAGE, exc])
        assert failure["error"]["code"] == code and not failure["results"]
        if exc.retry_after:
            assert failure["error"]["retry_after"] == "20"


if __name__ == "__main__":
    assert cli.plain("Hawke’s  Bay–Ōtaki") == cli.plain("Hawkes Bay-Otaki") == "hawkes bay otaki"
    tests()
    raise SystemExit(run_contract_test(ROOT))
