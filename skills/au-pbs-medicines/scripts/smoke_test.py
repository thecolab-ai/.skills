#!/usr/bin/env python3
"""Check PBS layouts and one live quantity table."""
from pathlib import Path
from unittest.mock import patch

import cli

FIXTURES = Path(__file__).resolve().parents[1] / "tests" / "fixtures"


def check_nil():
    item = (FIXTURES / "item.html").read_text()
    nil = item.replace("General Patient Charge: </span>$12.34", "General Patient Charge: </span>Nil")
    assert cli.item(nil, "123X")["item_prices"]["general_patient_charge_aud"] == "Nil"
    nil = item.replace("Max safety net: </span>$12.34", "Max safety net: </span>Nil")
    assert cli.item(nil, "123X")["item_prices"]["max_safety_net_aud"] == "Nil"
    for broken in (item.replace("$12.34", "Nil", 1), item.replace("$12.34", "")):
        try:
            cli.item(broken, "123X")
        except ValueError:
            continue
        raise AssertionError("Invalid DPMQ or missing amount accepted")


def check_empty():
    page = (FIXTURES / "no-results.html").read_text()
    url = cli.SITE + "/search?term=zzqxzzqx"
    for text, code in [(page.replace("No results!", ""), 6),
                       (page.replace("zzqxzzqx", "other"), 6), (page[:-10], 6),
                       (page.replace("</html>", '<div class="search-results__item"></div></html>'), 6)]:
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(text.encode(), "", url)):
            result = cli.run(["search", "zzqxzzqx"])
            assert result["error"]["code"] == code and not result["results"]


def check_fractional_packs():
    source = (FIXTURES / "item.html").read_text()
    item = source.replace("packs: </span>3", "packs: </span>0.84")
    row = cli.item(item, "123X")
    assert row["max_packs"] == "0.84" and row["max_units"] == 120
    assert row["item_prices"]["dpmq_aud"] == "12.34"
    assert cli.item(source, "123X")["max_packs"] == 3
    for bad in ["0..84", "-1", "3 packs", "0.", ""]:
        try:
            cli.item(item.replace("0.84", bad), "123X")
        except ValueError:
            continue
        raise AssertionError("Invalid pack count accepted")


def check_dpma():
    source = (FIXTURES / "item.html").read_text()
    first = source.index('<td class="au-table__cell col-max-qty-packs">')
    last = source.index('<td class="au-table__cell col-n-of-repeats">')
    item = (source[:first] + '<td><span class="cell-label">Max amount: </span>200 mg</td>'
            + source[last:]).replace("DPMQ", "DPMA").replace("$12.34", "$1,234.56", 1)
    row = cli.item(item, "123X")
    assert row["max_amount"] == "200 mg" and row["max_repeats"] == 5
    assert row["max_packs"] is None and row["max_units"] is None
    assert row["item_prices"]["dpma_aud"] == "1234.56" and "dpmq_aud" not in row["item_prices"]
    for bad in [item.replace("DPMA", "DPMQ"), item.replace("200 mg", ""),
                item.replace("200 mg", "200"), item.replace("$1,234.56", "Nil")]:
        try:
            cli.item(bad, "123X")
        except ValueError:
            continue
        raise AssertionError("Invalid amount or price accepted")


def check_fixtures():
    check_fractional_packs()
    check_dpma()
    check_nil()
    check_empty()
    search = (FIXTURES / "search.html").read_text()
    item = (FIXTURES / "item.html").read_text()
    brand = (FIXTURES / "brand.html").read_text()
    assert cli.search(search)[0]["presentations"][0]["item_codes"] == ["123X", "456Y"]
    assert cli.item(item, "123X")["item_prices"]["general_patient_charge_aud"] == "12.34"
    result = cli.item(brand, "123X")
    assert result["item_prices"] is None and result["brands"][0]["dpmq_aud"] == "12.34"
    for broken in (item[:-12], item.replace("DPMQ", "Cost"), item.replace("123X", "456Y"),
                   brand.replace("$12.34", "-"), ""):
        try:
            cli.item(broken, "123X")
        except ValueError:
            continue
        raise AssertionError("Invalid item accepted")
    url = cli.SITE + "/search?term=test"
    search = ('<div class="search-subheading">You searched for <b>test</b></div>'
              '<div class="search-results__wrapper">' + search + '</div>')
    valid = search + '<pagination :total-pages="1" :page="1"></pagination></html>'
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(valid.encode(), "", url)):
        assert cli.run(["search", "test"])["results"][0]["medicine"] == "Example"
    for extra in ("<a rel = 'next' href='?page=2'>Next</a>", '<pagination :total-pages="2" :page="2"></pagination>'):
        paged = valid.replace("</html>", extra + "</html>")
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(paged.encode(), "", url)):
            assert cli.run(["search", "test"]).get("error", {}).get("code") == 6
    for bad in (search.replace("123X-456Y", "123X", 1), search.replace("<b>1", "<b>2"), ""):
        data = (bad + '<pagination :total-pages="1" :page="1"></pagination></html>').encode()
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(data, "", url)):
            assert cli.run(["search", "test"])["error"]["code"] == 6
    multi = search + '<pagination :total-pages="2" :page="1"></pagination></html>'
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(multi.encode(), "", url)):
        assert cli.run(["search", "test"])["error"]["code"] == 6
    for exc, code in ((cli.nzfetch.Blocked("blocked"), 4),
                      (cli.nzfetch.RateLimited("429", retry_after="20"), 4),
                      (cli.nzfetch.FetchError("timeout"), 5)):
        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=exc):
            failure = cli.run(["search", "test"])
            assert failure["error"]["code"] == code and not failure["results"]
            if isinstance(exc, cli.nzfetch.RateLimited):
                assert failure["error"]["retry_after"] == "20"


def main():
    check_fixtures()
    print("[PASS] fixture: PBS search, item and brand prices, errors")
    result = cli.run(["item", "13992K"])
    if "error" in result:
        error = result["error"]
        if error["code"] in (4, 5):
            print("[SKIP] live", error["message"])
            return 0
        print("[FAIL] live", error)
        return 1
    row, = result["results"]
    assert row["item_code"] == "13992K" and row["brands"]
    print("[PASS] live PBS item", row["item_code"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
