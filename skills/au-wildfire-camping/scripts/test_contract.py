#!/usr/bin/env python3
"""Check paging, variant scope, expiry and transport errors offline."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from unittest.mock import patch

import cli
from smoke_test import PAGE, TENT, ROOT, fixture
from contract_test import run_contract_test

LIST = ["tents", "--page", "2"]
ITEM = LIST + ["--item", "example-tent"]


def run(args, code, sources):
    out = io.StringIO()
    with patch.object(cli.time, "sleep") as pause, patch.object(cli, "fetch_text", side_effect=sources), patch.object(cli, "datetime") as clock, redirect_stdout(out):
        clock.now.return_value = datetime(2026, 12, 23)
        assert cli.main([*args, "--json"]) == code, out.getvalue()
        if not code and "--item" in args:
            pause.assert_called_once_with(1)
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"].startswith(cli.ROOT) and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return data


def check_skipped_cards():
    card = PAGE[PAGE.index("<article"):PAGE.index("</html>")]
    second = card.replace("example-tent", "another-tent").replace("Example Tent", "Another Tent")
    page = PAGE.replace("25", "26").replace("</html>", second + "</html>")
    assert run(LIST, 0, [page])["meta"]["returned"] == 2
    bad = page.replace("Another Tent", "")
    for args, sources in ((LIST, [bad]), (ITEM, [bad, TENT])):
        data = run(args, 0, sources)
        row, = data["results"]
        assert row["handle"] == "example-tent"
        if args == ITEM:
            assert row["offer"]["price_aud"] == "199.00"
        info = data["meta"]
        assert info["partial"] and info["skipped_count"] == 1 and info["skipped"] == ["another-tent"]
        assert (info["total"], info["page_size"], info["returned"]) == (26, 2, 1)
    target = LIST + ["--item", "another-tent"]
    unknown = run(target, 6, [bad])
    assert "unknown" in unknown["error"]["message"] and unknown["meta"]["skipped"] == ["another-tent"]
    missing_link = page.replace(second, '<article aria-label="Product thumbnail"></article>')
    assert run(LIST, 0, [missing_link])["meta"]["skipped"] == ["card 2"]
    assert "unknown" in run(target, 6, [missing_link])["error"]["message"]
    duplicate = page.replace("another-tent", "example-tent").replace("Another Tent", "Example Tent")
    assert run(LIST, 0, [duplicate])["meta"]["skipped"] == ["example-tent"]
    single = bad.replace("26", "2").replace("pgnum=2", "pgnum=1").replace(">2</a>", ">1</a>")
    info = run(["tents"], 0, [single])["meta"]
    assert info["paging_complete"] and info["partial"]
    run(LIST, 6, [bad.replace("Example Tent", "")])
    run(LIST, 6, [bad.replace("26", "27")])



def check_card_details():
    full = "Example" + " Long" * 13 + " Wide Black"
    price = ('FROM <div class="price"><span id="convert" amount= "1088.9">'
             '$1,088.90</span><s>RRP $1,200.00</s></div>')
    page = PAGE.replace("Example Tent", full[:76]).replace('class="text-dark', f'title="{full}" class="text-dark')
    page = page.replace("</article>", price + "</article>")
    card, = run(LIST, 0, [page])["results"]
    for hidden in ("<!--" + PAGE + "-->", "<template>" + PAGE + "</template>", "<script>" + PAGE + "</script>"):
        run(LIST, 6, [hidden])
    run(ITEM, 6, [PAGE, TENT.replace("1.54kg", "\ufffd")])
    assert card["title"] == full and card["from_price_aud"] == "1088.90"
    sold = page.replace('<span id="convert"', '<span class="badge badge-danger">SOLD OUT</span>'
                        '<span class="h3"><span id="convert"').replace("</span><s>", "</span></span><s>")
    item, = run(LIST, 0, [sold])["results"]
    assert item["sold_out_badge"] and item["from_price_aud"] == "1088.90"
    assert run(LIST, 0, [PAGE])["results"][0]["from_price_aud"] is None
    for bad in (page.replace('$1,088.90', '$188.90'), page.replace("FROM", "DISCOUNT"),
                page.replace('class="price"', 'class="price" hidden'),
                page.replace('1088.9">', '1088.9" style="display:none">'),
                page.replace('class="price">', 'class="price"></div><div>'),
                page.replace('<span id="convert"', '<s><span id="convert"').replace("</span>", "</span></s>"),
                page.replace(price, price * 2)):
        assert run(LIST, 0, [bad])["results"][0]["from_price_aud"] is None
    run(ITEM, 6, [page, TENT.replace("Example Tent", full.replace("Black", "Blue"))])
    title = "Ōtaki’s All–Weather Tent"
    row, = run(ITEM, 0, [PAGE.replace("Example Tent", title),
                          TENT.replace("Example Tent", "Otakis All-Weather Tent")])["results"]
    assert row["title"] == "Otakis All-Weather Tent"
    run(ITEM, 6, [PAGE.replace("Example Tent", "Example -1C"), TENT.replace("Example Tent", "Example 1C")])
    for negative in ("Example − 1C", "Example−1C", "Example - 1C"):
        run(ITEM, 6, [PAGE.replace("Example Tent", negative), TENT.replace("Example Tent", "Example 1C")])
    second = page[page.index("<article"):page.index("</html>")].replace("example-tent", "other-tent")
    for bad in (second.replace('title="Example', 'title="Wrong'), second.replace("Black", "\ufffd")):
        mixed = page.replace("25", "26").replace("</html>", bad + "</html>")
        result = run(LIST, 0, [mixed])
        assert result["results"] == [card] and result["meta"]["skipped"] == ["other-tent"]
    out = io.StringIO()
    with patch.object(cli, "fetch_text", return_value=page), redirect_stdout(out):
        assert cli.main(LIST) == 0
    assert "From AUD 1088.90" in out.getvalue() and full in out.getvalue()


def checks():
    check_card_details()
    check_skipped_cards()
    fixture()
    info = run(LIST, 0, [PAGE])["meta"]
    assert info["partial"] and not info["paging_complete"] and info["total"] == 25 and info["returned"] == 1
    data = run(ITEM, 0, [PAGE, TENT])
    run(ITEM, 6, [PAGE, TENT.replace("<link ", "<!--<link ").replace("<h1>", "--><h1>")])
    assert data["meta"]["listing"]["source_url"].endswith("?pgnum=2")
    assert data["results"][0]["offer"]["price_valid_until"] == "2026-12-30"
    # The retailer sometimes prints a single-digit day in the offer.
    short = TENT.replace("2026-12-30", "2027-01-3")
    assert run(ITEM, 0, [PAGE, short])["results"][0]["offer"]["price_valid_until"] == "2027-01-03"
    for invalid in ("2026-12-3", "2027-02-29", "2027-01-0", "2027-01-"):
        run(ITEM, 6, [PAGE, short.replace("2027-01-3", invalid)])
    long = "A" * 76
    data = run(ITEM, 0, [PAGE.replace("Example Tent", long), TENT.replace("Example Tent", long + " Black")])
    assert data["results"][0]["title"].endswith(" Black")
    sold = PAGE.replace("</article>", "SOLD OUT</article>")
    group = TENT.replace('"Product"', '"ProductGroup","url":"' + cli.ROOT + 'example-tent","hasVariant":[{}]')
    row, = run(ITEM, 0, [sold, group])["results"]
    assert row["offer"] is None and row["sold_out_badge"]
    run(ITEM, 6, [sold, TENT])
    run(["packs"], 2, [])
    run(["tents", "--page", "0"], 2, [])
    run(["tents", "--page", "3"], 2, [PAGE])
    empty = (ROOT / "tests/fixtures/empty.html").read_text()
    past_end = ["mats", "--page", "4"]
    assert run(past_end, 2, [empty])["error"]["type"] == "invalid_input"
    run(["mats"], 0, [empty])
    run(past_end, 6, [empty.replace("sleeping-mats", "tents-hammocks")])
    run(past_end, 6, [empty.replace("This category is empty!", "")])
    run(LIST, 6, [PAGE.replace("Products&nbsp;Found", "Items")])
    run(LIST + ["--item", "missing"], 2, [PAGE])
    run(LIST + ["--item", "../other"], 2, [])
    for bad in ("", PAGE[:-10], PAGE.replace("25", "0"), PAGE.replace("25", "26"),
                PAGE.replace("pgnum=2", "pgnum=1"), PAGE.replace("Product thumbnail", "Box")):
        run(ITEM, 6, [bad])
    for bad in ("", TENT[:-10], TENT.replace("SKU", "Code"), TENT.replace("2026", "2020"),
                TENT.replace("InStock", "Unknown"), TENT.replace("199.00", "1", 1),
                TENT.replace("AUD", "USD"), TENT.replace("example-tent", "another"),
                TENT.replace("Example Tent", "Other"), TENT.replace("1.54kg", "")):
        run(ITEM, 6, [PAGE, bad])
    run(ITEM, 5, [cli.nzfetch.FetchError("timeout")])
    run(ITEM, 4, [PAGE, cli.nzfetch.Blocked("403")])
    limited = cli.nzfetch.RateLimited("429", retry_after="20")
    assert run(ITEM, 4, [PAGE, limited])["error"]["retry_after"] == "20"


def check_empty():
    empty = (ROOT / "tests/fixtures/empty.html").read_text()
    run(["mats"], 6, [empty.replace("Sleeping Mats", "Other")])
    run(["mats"], 6, [empty.replace("Please try another category", "Temporarily offline")])
    for flags in (["--json"], []):
        args = ['mats'] + flags
        out = io.StringIO()
        with (patch.object(cli, "fetch_text", side_effect=[empty]),
              redirect_stdout(out)):
            assert cli.main(args) == 0, out.getvalue()
        text = out.getvalue()
        if flags:
            data = json.loads(text)
            assert data["results"] == [] and data["meta"]["source_url"]
        assert "No products listed" in text
    run(["mats"], 6, [empty.replace("page-header", "footer")])
    run(["mats"], 6, [empty.replace("</html>", "<a href='?pgnum=2'>more</a></html>")])


def check_redirects():
    base = cli.ROOT + "gear/camping/sleeping-mats/"
    body = (ROOT / "tests/fixtures/empty.html").read_bytes()
    for final, code in ((base.rstrip("/"), 0), (base + "?pgnum=20", 6), (cli.ROOT, 6)):
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(body, "text/html", final)):
            assert cli.lookup(["mats"]).get("error", {}).get("code", 0) == code
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(body, "text/html", base)):
        assert cli.lookup(["mats", "--page", "20"])["error"]["code"] == 6


if __name__ == "__main__":
    check_redirects()
    check_empty()
    checks()
    raise SystemExit(run_contract_test(ROOT))
