#!/usr/bin/env python3
"""Offline Bathware Direct checks."""
from contextlib import redirect_stdout
import io
import json
import sys
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import PAGE, fixture_checks, run

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import audit_skill  # noqa: E402


def hostile_checks():
    original = (Path(__file__).parents[1] / "tests/fixtures/empty.html").read_text()
    with patch.object(cli, "fetch", return_value=original):
        assert run()[0] == 6
    empty = original.replace("tap-holes__0-tap-hole", "sale").replace("0-tap-hole", "Sale")
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(empty.encode(), "text/html", cli.ROOT)):
        assert run("--page", "2")[0] == 6
    with patch.object(cli, "fetch", return_value=empty.replace("This collection is empty", "Unavailable")):
        assert run()[0] == 6
    counted = PAGE.split('<div class="product-item ')[0].replace("1 - 1 of 1", "0 - 0 of 0") + "</main></html>"
    hidden = counted.replace("<main", "<!--<main").replace("</main>", "</main>--><p>Service unavailable</p>")
    with patch.object(cli, "fetch", return_value=hidden):
        assert run()[0] == 6
    with patch.object(cli, "fetch", return_value=counted):
        code, result = run()
        assert code == 0 and result["results"] == [] and result["meta"]["total"] == 0
    for extra in ("Maintenance", '<a href="/products/test">Test</a>', '<link rel="next">'):
        with patch.object(cli, "fetch", return_value=counted.replace("</main>", extra + "</main>")):
            assert run()[0] == 6
    for wrapper, end in (("<template>", "</template>"), ("<div hidden>", "</div>")):
        hidden = empty.replace('<div class="collection">', wrapper + '<div class="collection">')
        with patch.object(cli, "fetch", return_value=hidden.replace("</main>", end + "</main>")):
            assert run()[0] == 6
    # The live collection has hidden sidebar filters and a separate closed drawer.
    sidebar = '<div class="layout__section hidden-pocket"><div style="display:none"></div></div>'
    drawer = '<div class="drawer" aria-hidden="true"><a>Sale</a></div>'
    full = empty.replace('<div class="collection">', sidebar + '<div class="collection">')
    with patch.object(cli, "fetch", return_value=full.replace("</main>", drawer + "</main>")):
        assert run()[0] == 0
    for flags in (["--json"], []):
        with patch.object(cli, "fetch", return_value=empty), \
                redirect_stdout(io.StringIO()) as out:
            assert cli.main([] + flags) == 0, out.getvalue()
        assert "No sale products listed" in out.getvalue(), out.getvalue()
        if flags:
            data = json.loads(out.getvalue())
            assert data["results"] == [] and data["meta"]["source_url"] and data["meta"]["retrieved_at"]
    for extra in ("Unavailable", "<a rel='next'>Next</a>", '<div class="product-item">'):
        with patch.object(cli, "fetch", return_value=empty.replace("</main>", extra + "</main>")):
            assert run()[0] == 6
    with patch.object(cli, "fetch", return_value=PAGE) as fetch:
        for args in (["--page", "0"], ["--page", "-1"], ["--category", "unknown"]):
            assert run(*args)[0] == 2
        fetch.assert_not_called()
        assert run("--page", "2")[0] == 6
        for key in ("</html>", "AUD", "product-item__title", "inventory", "Regular price",
                    "339.00", "From", "Showing", "canonical"):
            fetch.return_value = PAGE.replace(key, "changed", 1)
            assert run()[0] == 6, key
        for bad in ("34,5.00", "0.00", "750.00", "339.00 – $400.00", "<del>339.00</del>"):
            fetch.return_value = PAGE.replace("339.00", bad)
            assert run()[0] == 6
        last = PAGE.replace('sale">', 'sale?page=2">').replace("1 - 1 of 1", "25 - 25 of 25")
        fetch.return_value = last.replace("From $339", "$4,900").replace("$616", "$6,825").replace(
            "In stock", "Special Order")
        code, doc = run("--page", "2")
        row, = doc["results"]
        assert not code and not row["from_price"] and row["price_aud"] == "4900.00"
        assert row["stock_label"] == "Special Order" and doc["meta"]["paging_finished"]
        assert not doc["meta"]["all_results_returned"] and doc["meta"]["next_page"] is None
        prefix, cards = PAGE.split('<div class="product-item ')
        card = '<div class="product-item ' + cards.split("</main>")[0]
        first = prefix.replace("1 - 1 of 1", "1 - 24 of 25") + "".join(
            card.replace("nero-900", f"nero-{i}") for i in range(24)) + "</main></html>"
        fetch.return_value = first
        assert run()[0] == 6
        link = '<link rel="next" href="/collections/sale?page=2">'
        fetch.return_value = first.replace("<main>", link + "<main>")
        assert run()[1]["meta"]["next_page"] == 2
        complete = fetch.return_value
        badge = '<span class="product-label product-label--on-sale">Save 45%</span>'
        fetch.return_value = complete.replace('<div class="product-item__price-list', badge + '<div class="product-item__price-list', 1)
        first_row, second_row = run()[1]["results"][:2]
        assert first_row["saving_label"] == "Save 45%" and second_row["saving_label"] is None
        # A separate promotion below the last card doesn't belong to the product.
        fetch.return_value = PAGE.replace("</main>", "<aside>" + badge + "</aside></main>")
        assert run()[1]["results"][0]["saving_label"] is None
        orphan = '<span class="product-item__inventory inventory">In stock</span>'
        fetch.return_value = PAGE.replace("inventory", "unknown", 1).replace("</main>", orphan + "</main>")
        assert run()[0] == 6
        for field in ("product-item__title", "inventory"):
            fetch.return_value = complete.replace(field, "changed", 1)
            code, doc = run()
            meta = doc["meta"]
            assert not code and meta["partial"] and meta["skipped_count"] == 1 and meta["returned"] == 23
            assert meta["next_page"] == 2 and "nero" in meta["skipped"][0].lower()
        fetch.return_value = complete.replace("nero-1mm-", "nero-0mm-")
        assert run()[1]["meta"]["skipped_count"] == 1
        fetch.return_value = ""
        assert run()[0] == 6
        fetch.side_effect = cli.nzfetch.FetchError("not found")
        fetch.side_effect.status = 404
        assert run()[0] == 2
        fetch.side_effect = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
        code, doc = run()
        assert code == 4 and doc["error"]["retry_after"] == "120"
        fetch.side_effect = cli.nzfetch.Blocked("HTTP 403")
        assert run()[0] == 4
        fetch.side_effect = cli.nzfetch.FetchError("timeout")
        assert run()[0] == 5


if __name__ == "__main__":
    result = audit_skill(Path(__file__).resolve().parents[1])
    if result["ok"]:
        fixture_checks()
        hostile_checks()
        result["checks"].extend(["sale prices and paging", "failures"])
    print(json.dumps(result))
    sys.exit(0 if result["ok"] else 1)
