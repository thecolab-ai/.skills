#!/usr/bin/env python3
"""Check stock badges, contradictory weights, card coverage and access failures."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import fixture


def check(page, expected, *args):
    with patch.object(cli.nzfetch, "fetch_text", side_effect=[page]) as fetch:
        with redirect_stdout(io.StringIO()) as output:
            assert cli.main([*args, "--json"]) == expected, output.getvalue()[:300]
        data = json.loads(output.getvalue())
        assert data["meta"]["source_url"].startswith(cli.ROOT) and data["meta"]["retrieved_at"].endswith("Z")
        if expected:
            assert data["error"]["code"] == expected and not data["results"]
        assert fetch.call_count == (page is not None)
        return data


def checks():
    page = fixture()
    check(None, 2, " ")
    check(None, 2, "--unknown")
    check(page, 2, "absent")
    data = check(page, 0)
    meta = data["meta"]
    assert meta["listed"] == meta["total"] == 3 and meta["paging_complete"]
    assert meta["latest_data"] is None and "unknown" in meta["warning"]
    a, b, c = data["results"]
    assert a["stock_label"] is None and a["pack"] == "Minimum 250g per unit" and a["price_nzd"] == "19.30"
    assert a["name"] == "Sample Hāpuku & Herbs" and a["product_url"].endswith("/product/test-fish")
    assert b["stock_label"] == "Out of Stock" and "unknown" in b["warning"] and b["price_nzd"] == "17.25"
    assert c["stock_label"] is None and c["warning"] is None
    assert check(page, 0, "HAPUKU")["results"] == [a]
    assert check(page, 0, "sample")["results"] == [a, b]
    for before, after in (("19.30", "1.9.30"), ("17.25", ""), ("other-fish", "test-fish"),
                          ("1kg bag", ""), ("Out of Stock", "Low Stock"), ("translate-z-100", "weight"),
                          ("Back to the top", "More"), ("gpu perspective", "new"), ("example-shellfish", "../other"),
                          ("<button>", "<button>Load more")):
        assert before in page
        check(page.replace(before, after, 1), 6, "Shellfish")
    for bad in ("", page[:-10], page + page, page.replace("</html>", '<a rel="next">Next</a></html>'),
                page.replace("</html>", "<a class='next' href='/buy-fish-and-seafood/2'>&rarr;</a></html>")):
        check(bad, 6)
    check(cli.nzfetch.Blocked("403"), 4)
    check(cli.nzfetch.FetchError("timeout"), 5)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
    assert check(limited, 4)["error"]["retry_after"] == "120"
if __name__ == "__main__":
    assert cli.plain("Hawke’s Bay – Café") == cli.plain("Hawkes Bay - Cafe")
    assert not cli.plain(" ’ ")
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        checks()
        report["checks"].extend(["weights","stock","coverage","outages"])
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
