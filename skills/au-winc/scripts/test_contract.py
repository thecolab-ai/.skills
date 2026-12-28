#!/usr/bin/env python3
"""Offline Winc product checks."""
import json
import sys
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import ITEM, PAGE, fixture_checks, run

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import audit_skill  # noqa: E402


def missing_stock_check():
    ticks = '<div class="pdp_ticks"><span class="pdp_tick ">1011 in stock</span></div>'
    with patch.object(cli, "fetch_page", return_value=PAGE.replace(ticks, "<div ><span ></span></div>")) as fetch:
        code, doc = run(ITEM)
        assert not code and doc["meta"]["guest_stock_label"] is None
        assert doc["results"][2]["value"] == "12 mm x 7 M"
        fetch.return_value = fetch.return_value.replace("pdpp_etd_stock__postcode_stock", "unknown")
        assert run(ITEM)[0] == 6
        for target, tag in (("1011 in stock", "del"), (ticks, "s"), (ticks, "div hidden")):
            fetch.return_value = PAGE.replace(target, f"<{tag}>{target}</{tag.split()[0]}>")
            code, doc = run(ITEM)
            assert not code and doc["meta"]["guest_stock_label"] is None
            assert doc["results"][0]["value"] == "86548040"
        for name in ("pdpp_etd_stock", "pdpp_etd_stock__postcode_stock", "pdp_ticks", "pdp_tick "):
            key = f'class="{name}"'
            for attr in ("hidden", 'style="display: none"', 'aria-hidden="true"', 'style="visibility:hidden"'):
                for attrs in (f"{attr} {key}", f"{key} {attr}"):
                    fetch.return_value = PAGE.replace(key, attrs)
                    code, doc = run(ITEM)
                    assert not code and doc["meta"]["guest_stock_label"] is None, attrs
                    assert doc["results"][0]["value"] == "86548040"
        fetch.return_value = PAGE.replace(ticks, ticks * 2)
        assert run(ITEM)[0] == 6


def hostile_checks():
    with patch.object(cli.nzfetch, "fetch_bytes") as get:
        product = cli.ROOT + ITEM
        get.return_value = PAGE.replace(product, product + "/").encode(), "text/html", product + "/"
        assert run(ITEM)[0] == 0
        get.return_value = PAGE.encode(), "text/html", cli.ROOT
        assert run(ITEM)[0] == 6
    with patch.object(cli, "fetch_page", return_value=PAGE) as fetch:
        for args in (["86548040"], ["../" + ITEM], ["https://example.org/" + ITEM], [ITEM, "--page", "2"]):
            assert run(*args)[0] == 2
        fetch.assert_not_called()
        assert run("tape/86548041")[0] == 6
        brand = '<div class="pdpp_header__brand"\n>Dymo</div><Meta itemprop="brand" content="Dymo" />'
        fetch.return_value = PAGE.replace("<h1", brand + "<h1")
        assert run(cli.ROOT + ITEM + "/")[1]["meta"]["brand"] == "Dymo"
        branded = fetch.return_value
        fetch.return_value = branded.replace('<div class="pdpp_header__brand"', '<div hidden class="pdpp_header__brand"')
        assert run(ITEM)[1]["meta"]["brand"] is None
        fetch.return_value = branded.replace('content="Dymo"', 'content="Other"')
        assert run(ITEM)[1]["meta"]["brand"] is None
        # The live Winc layout puts product identity and stock after specifications.
        start = PAGE.index("<h1")
        end = PAGE.index('<div class="pdpp_prodinfo_spectable">')
        reordered = PAGE[:start] + PAGE[end:].replace("</html>", PAGE[start:end] + "</html>")
        for token in ("D1 Label", "each", "1011", "S0720530"):
            fetch.return_value = reordered.replace(token, "\ufffd")
            assert run(ITEM)[0] == 6, token
        fetch.return_value = PAGE.replace('<p>12 mm x 7 M</p>', '<p hidden>12 mm x 7 M</p>')
        assert run(ITEM)[1]["meta"]["skipped_count"] == 1
        for bad in ("<del>12 mm x 7 M</del>", "", "\ufffd"):
            fetch.return_value = PAGE.replace("12 mm x 7 M", bad)
            code, doc = run(ITEM)
            assert not code and doc["meta"]["partial"] and doc["meta"]["skipped_count"] == 1
            assert "Dimensions" in doc["meta"]["skipped"][0] and len(doc["results"]) == 2
            assert doc["meta"]["compatible_models"] == ["2174612", "S0784480"]
        fetch.return_value = PAGE.replace('<div class="pdpp_prodinfo_spectable__row">', "", 1)
        assert run(ITEM)[0] == 6
        fetch.return_value = PAGE.replace("2174612", "")
        code, doc = run(ITEM)
        assert not code and doc["meta"]["compatible_models"] is None and len(doc["results"]) == 3
        assert "Compatible models row 1" in doc["meta"]["skipped"][0]
        for key in ("</html>", "1011 in stock", "Product Code", "Manufacturer Code", "row-val",
                    "each", "Product Information", "S0720530", "Enter a postcode"):
            fetch.return_value = PAGE.replace(key, "", 1)
            assert run(ITEM)[0] == 6, key
        sections = PAGE.split('<div class="pdpp_prodinfo_spectable">')[:-1]
        fetch.return_value = '<div class="pdpp_prodinfo_spectable">'.join(sections) + (
            '<Meta itemprop="mpn" content="different" /></html>')
        code, doc = run(cli.ROOT + ITEM)
        assert not code and doc["meta"]["compatible_models"] is None
        assert doc["results"][1]["value"] == "S0720530"
        fetch.return_value = sections[0] + '<div class="pdpp_prodinfo_spectable">' + sections[1] + "</html>"
        code, doc = run(ITEM)
        assert not code and doc["meta"]["total_specifications"] == 2
        assert [row["label"] for row in doc["results"]] == ["Product Code", "Manufacturer Code"]
        missing = Path(__file__).resolve().parents[1] / "tests/fixtures/not-found.html"
        fetch.return_value = missing.read_text()
        assert run(ITEM)[0] == 6
        fetch.return_value = ""
        assert run(ITEM)[0] == 6
        fetch.side_effect = cli.nzfetch.FetchError("not found")
        fetch.side_effect.status = 404
        assert run(ITEM)[0] == 2
        fetch.side_effect = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
        code, doc = run(ITEM)
        assert code == 4 and doc["error"]["retry_after"] == "120"
        fetch.side_effect = cli.nzfetch.Blocked("HTTP 403")
        assert run(ITEM)[0] == 4
        fetch.side_effect = cli.nzfetch.FetchError("timeout")
        assert run(ITEM)[0] == 5


if __name__ == "__main__":
    result = audit_skill(Path(__file__).resolve().parents[1])
    if result["ok"]:
        fixture_checks()
        missing_stock_check()
        hostile_checks()
        result["checks"].extend(["specifications", "guest stock", "failures"])
    print(json.dumps(result))
    sys.exit(0 if result["ok"] else 1)
