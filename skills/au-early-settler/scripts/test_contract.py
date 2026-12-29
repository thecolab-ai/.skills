#!/usr/bin/env python3
"""Offline Early Settler product checks."""
import json
import sys
from pathlib import Path
from datetime import date
from unittest.mock import patch

import cli
from smoke_test import ITEM, PAGE, fixture_checks, run

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import audit_skill  # noqa: E402


def hostile_checks():
    with patch.object(cli, "fetch_page", return_value=PAGE) as fetch, patch.object(cli, "datetime") as clock:
        clock.now.return_value.date.return_value = date(2026, 12, 23)
        for args in ([""], ["../" + ITEM], ["https://example.org/" + ITEM], [ITEM, "--page", "2"]):
            assert run(*args)[0] == 2
        fetch.assert_not_called()
        assert run("another")[0] == 6
        for css, span in (
            ("", '<span style="text-decoration: line-through">$1,499.00</span>'),
            ("<style>.price__row > .withdrawn {text-decoration-line: line-through}</style>",
             '<span class="withdrawn">$1,499.00</span>'),
        ):
            fetch.return_value = css + PAGE.replace("<span>$1,499.00</span>", span)
            assert run(ITEM)[0] == 6
        fetch.return_value = PAGE.replace("<span>$1,499.00</span>", "<s>$1,499.00</s>")
        assert run(ITEM)[0] == 6
        fetch.return_value = PAGE.replace("<span>$1,899.00</span>", "<del>$1,899.00</del>")
        assert run(ITEM)[0] == 0
        width = next(line for line in PAGE.splitlines() if ">Width<" in line)
        fetch.return_value = PAGE.replace(width, "<!--" + width + "-->")
        assert run(ITEM)[0] == 6
        for key in ("</html>", "Width", "AUD", "SKU", "1,499.00", "149900", "1499.0", "90025458",
                    "2027-12-18", "pdp-tabs__row"):
            fetch.return_value = PAGE.replace(key, "", 1)
            assert run(ITEM)[0] == 6, key
        for before, after in (("2027-", "2024-"), ("Carton 1", "Carton 2"), (">1</dd>", ">0</dd>")):
            fetch.return_value = PAGE.replace(before, after)
            assert run(ITEM)[0] == 6
        weight = ('<div class="pdp-tabs__row"><dt class="pdp-tabs__key">Carton weight</dt>'
                  '<dd class="pdp-tabs__value">23.2kg</dd></div>')
        distance = weight.replace("Carton weight", "Distance between legs").replace("23.2kg", "110cm")
        carton = next(line for line in PAGE.splitlines() if "Carton 1" in line)
        fetch.return_value = PAGE.replace("</dl>", distance * 2 + carton + "</dl>")
        code, doc = run(ITEM)
        assert not code and doc["meta"]["carton_rows"] == 1
        assert doc["results"].count(dict(label="Distance between legs", value="110cm")) == 1
        fetch.return_value = fetch.return_value.replace("110cm", "125cm", 1)
        assert run(ITEM)[0] == 6
        fetch.return_value = PAGE.replace("</dl>", carton.replace("W x D x L", "W x D x H") + "</dl>")
        assert run(ITEM)[0] == 6
        weighted = PAGE.replace("</dl>", weight + "</dl>")
        lamp = "\n".join(line for line in PAGE.splitlines() if "Carton 1" not in line)
        cases = (weighted, lamp, PAGE.replace(">1</dd>", ">2</dd>"))
        replies = []
        for page in cases:
            fetch.return_value = page
            replies.append(run(ITEM))
        assert [code for code, _ in replies] == [0, 0, 0], [code for code, _ in replies]
        assert replies[0][1]["results"][-1] == dict(label="Carton weight", value="23.2kg")
        assert [doc["meta"]["carton_rows"] for _, doc in replies] == [1, 0, 1]
        assert [doc["meta"]["carton_dimensions_partial"] for _, doc in replies] == [False, True, True]
        fetch.return_value = "\n".join(line for line in PAGE.splitlines()
                                       if "Number of cartons" not in line and "assembly" not in line) + "</html>"
        code, doc = run(cli.ROOT + ITEM)
        assert not code and doc["meta"]["declared_cartons"] is None and doc["meta"]["assembly_details"] is None
        assert doc["meta"]["carton_dimensions_partial"] is None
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


def answer_checks():
    with patch.object(cli, "datetime") as clock, patch.object(cli.nzfetch, "fetch_bytes") as fetch:
        clock.now.return_value.date.return_value = date(2026, 12, 23)
        url = cli.ROOT + ITEM

        def reply(page, final=url):
            fetch.return_value = page.encode(), "text/html", final

        reply(PAGE, url + "/maintenance")
        code, doc = run(ITEM)
        assert code == 6 and "redirect" in doc["error"]["message"]
        for invalid in (url + "?variant=1", url + "#info", "sofa/side", "“–”"):
            assert run(invalid)[0] == 2
        reply(PAGE.replace(url, url + "-bed").replace(">Alexis Sofa<", ">“Alēxis–Sofa”<")
              .replace(">Width<", ">Wīdth<"), url + "-bed")
        code, doc = run(cli.ROOT + "Sōfa–Bed/")
        assert not code and doc["meta"]["title"] == "“Alēxis–Sofa”"
        assert doc["results"][1]["label"] == "Wīdth" and fetch.call_args.args[0] == url + "-bed"
        assert run("“sōfa—bed”")[0] == 0

        detail = ('<div class="product-details__row"><dt class="product-details__key">Materials</dt>'
                  '<dd class="product-details__value">Oak &amp; iron</dd></div>')
        extra = ('<div class="pdp-tabs__row"><dt class="pdp-tabs__key">Seating firmness</dt>'
                 '<dd class="pdp-tabs__value">Medium</dd></div>')
        tabs = ('<div data-label="Product Details"><dl class="product-details__list">' + detail +
                '<div class="product-details__row"><dt class="product-details__key">Comfort Level</dt>'
                '<dd class="product-comfort__scale">Softer Firmer</dd></div></dl></div>'
                '<div data-label="Technical Details"><dl class="pdp-tabs__table">' + extra * 2 + '</dl></div>')
        reply(PAGE.replace("</html>", tabs + "</html>"))
        code, doc = run(ITEM)
        assert not code and doc["meta"]["regular_price_aud"] == "1899.00"
        assert doc["meta"]["price_aud"] == "1499.00" and doc["meta"]["skipped_count"] == 0
        assert doc["meta"]["details"] == [dict(label="Materials", value="Oak & iron"),
                                         dict(label="Seating firmness", value="Medium")]
        assert len(doc["results"]) == doc["meta"]["total_rows"] == 5
        reply(PAGE.replace("Regular price", "Other price"))
        assert run(ITEM)[1]["meta"]["regular_price_aud"] is None
        for before, after, label in (("244 CM x 106 CM x 75 CM", "", "Carton 1"),
                                     ("242 CM", "", "Width"), (">1</dd>", ">unknown</dd>", "Number of cartons"),
                                     ("Oak &amp; iron", "", "Materials")):
            reply(PAGE.replace("</html>", tabs + "</html>").replace(before, after))
            code, doc = run(ITEM)
            meta = doc["meta"]
            assert not code and meta["skipped_count"] == 1
            assert label in meta["skipped_rows"][0] and label in meta["note"]
            assert doc["results"][0]["value"] == "73 CM"
            if label == "Carton 1":
                assert meta["carton_dimensions_partial"] and meta["carton_rows"] == 0
            if label == "Number of cartons":
                assert meta["declared_cartons"] is None and meta["carton_dimensions_partial"] is None
        reply(PAGE.replace('class="pdp-tabs__table"', 'class="other-table"') + tabs)
        assert run(ITEM)[0] == 6

        # Optional details and extra HTML attributes must not cost us verified specs.
        reply(PAGE)
        original = run(ITEM)[1]["results"]
        for attrs in ('class="pdp-tabs__row" data-index="1"', 'data-index="1" class="pdp-tabs__row"'):
            reply(PAGE.replace('class="pdp-tabs__row"', attrs))
            assert run(ITEM)[1]["results"] == original
        other = tabs.replace('<dl class="pdp-tabs__table">' + extra * 2 + '</dl>', '<p>Unavailable</p>')
        reply(PAGE.replace("</html>", other + "</html>"))
        code, doc = run(ITEM)
        assert not code and doc["results"] == original
        assert doc["meta"]["details"] == [dict(label="Materials", value="Oak & iron")]
        assert doc["meta"]["skipped_count"] == 1 and "Technical Details" in doc["meta"]["note"]
        for malformed in ("1,89,9.00", ",.00"):
            reply(PAGE.replace("1,899.00", malformed))
            code, doc = run(ITEM)
            assert not code and doc["meta"]["regular_price_aud"] is None
            assert doc["meta"]["price_aud"] == "1499.00"
        for number in ("0", "2"):
            reply(PAGE.replace("244 CM x 106 CM x 75 CM", "").replace("Carton 1", "Carton " + number))
            assert run(ITEM)[0] == 6
        reply(PAGE.replace("Carton 1 (W x D x L)", "Carton 1"))
        assert run(ITEM)[1]["meta"]["carton_rows"] == 1


if __name__ == "__main__":
    result = audit_skill(Path(__file__).resolve().parents[1])
    if result["ok"]:
        fixture_checks()
        hostile_checks()
        answer_checks()
        result["checks"].extend(["cartons", "prices", "failures", "product_details", "partial_rows", "redirects"])
    print(json.dumps(result))
    sys.exit(0 if result["ok"] else 1)
